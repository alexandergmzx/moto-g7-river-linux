#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Charge river's battery from a PC USB port by itself: start below 4.08 V at rest, stop near 80 %.

  river-charge status          what it does and why, the last readings; changes nothing
  river-charge stop            charging off now, and off until "river-charge start" (kept over restarts)
  river-charge start           undo "stop"
  river-charge faults          the faults on disk and whether one still blocks charging
  river-charge faults clear    allow charging again after a fault
  river-charge run             the controller itself (river-charge.service)
  river-charge sleep | wake    around a system sleep (river-charge-sleep.service)

NOT INSTALLED, never run on the phone. Design: docs/research/river-charge-controller-design.md.
It needs the qcom_smbx driver of branch river-charge-controller, loaded with river_arm=1 and
river_hw_deadman=1; it never loads or unloads a module. Charging goes on only while this program
confirms it every 5 s with every check passed. Everything it does not understand means "off".
It never reads the USB input voltage or current ADC: such a read can restart the charger's input.
"""
import collections
import errno
import fcntl
import os
from pathlib import Path
import signal
import socket
import statistics
import subprocess
import sys
import time

# Battery, uV at rest. The gauge's percentage is not used for any decision.
RESUME_UV = 4_080_000       # start below this (about 75 % on the 25 C table)
AGAIN_UV = 4_030_000        # ... but after a finished charge only below this (about 70 %): the battery settles for
                            # hours, on 2026-12-24 from 4.090 to 4.079 V in 11 min, which started a new charge
TARGET_UV = 4_130_000       # stop at this estimate (about 80 %)
# Stop at this reading while charging. Below the 4.20 V float, because the chip holding 4.20 V by itself
# was never seen on river: until then a charge ends at about 4.10 V at rest, 76-77 %, not at the target.
# Once a supervised charge has shown it, 4_210_000 lets the current fall and the target decide.
CEILING_UV = 4_190_000
OVER_UV = 4_220_000         # a fault while charging
LOW_UV = 3_400_000          # no charging below
# Battery, uA; positive is into the battery
MAX_UA = 450_000            # 300 mA is asked for
# Less than this for WEAK_S without a break: the port gives nothing worth charging with. Never judged on
# one sample: the current dips for a single reading now and then (seen: 292 to 145 mA, registers normal).
MIN_UA = 100_000
LEAK_UA = 50_000            # into the battery with charging off: a fault
# Battery, 0.1 C: pause outside 15-40, start only in 17-37, fault outside 12-43 or 8 C above the start
COLD, WARM, COLD_START, WARM_START, COLD_FAULT, WARM_FAULT, RISE = 150, 400, 170, 370, 120, 430, 80
# Milliohm
R_MIN, R_MAX = 100, 280     # what a charge may use for "reading minus rest"
R_LOAD = 380                # added back when the battery feeds the phone
# Times in seconds
ROUND_S = 5
GAP_S = 15                  # a longer gap between two rounds ends the charge
BOOT_S = 90                 # the first readings after a start are distorted by the load
PLUG_S = 10
SETTLE_S = 120              # after a charge, before the rest voltage counts
WINDOW = 12                 # samples of the rest voltage, one a round
SPREAD_UV = 20_000
LEARN_S = 40
WEAK_S, RETRY_S = 120, 600
MEASURE_S = 3600            # pause and measure again this often ...
MEASURE_BELOW_UV = 4_040_000    # ... while clear of the chip's 4.10 V inhibit
SHORT_S, SHORT_MAX = 600, 3     # charges that end at the top at once: wait for a replug
BREAK_S, BREAK_MAX = 1800, 6    # charges that are interrupted: the same
SLEEP_ORDER_S = 600         # awake this long after "going to sleep": the sleep did not happen
SAME_MAX = 12               # rounds with the same voltage and current: the gauge is frozen
MAX_CHARGE_S = 12 * 3600
MAX_MAH = 2700

PULL = "COULD NOT VERIFY CHARGING OFF: PULL THE CABLE"


class ReadError(Exception):
    """A reading failed or makes no sense."""


Reading = collections.namedtuple("Reading", "uv ua temp plugged enable chip pc port drv")


class Phone:
    """Everything that touches the system; the tests replace the clock and the driver's answer."""

    def __init__(self, root=""):
        self.sys = Path(root + "/sys")
        self.run = Path(root + "/run/river-charge")
        self.keep = Path(root + "/var/lib/river-charge")
        self.gauge = self.sys / "class/power_supply/qcom-qg"
        self.charger = self.sys / "class/power_supply/pmi632-charger"
        self.control = self.charger / "device/river_confirm"
        self.blocker = None

    def now(self):              # counts time asleep, and since the start of the phone
        return time.clock_gettime(time.CLOCK_BOOTTIME)

    def asleep(self):           # how much of it the phone spent asleep
        return time.clock_gettime(time.CLOCK_BOOTTIME) - time.clock_gettime(time.CLOCK_MONOTONIC)

    def sleep(self, seconds):
        time.sleep(seconds)

    def number(self, path):
        try:
            text = path.read_text().strip()
            return int(text)
        except (OSError, ValueError) as e:
            raise ReadError(f"{path.name}: {e}") from None

    def reg(self, address):
        try:
            fd = os.open(self.sys / "kernel/debug/regmap/0-02/registers", os.O_RDONLY)
            try:
                line = os.pread(fd, 9, 9 * address).decode("ascii", "replace")
            finally:
                os.close(fd)
            if len(line) != 9 or not line.startswith(f"{address:04x}: ") or line[8] != "\n":
                raise ValueError(f"got {line!r}")
            return int(line[6:8], 16)
        except (OSError, ValueError) as e:
            raise ReadError(f"register {address:04x}: {e}") from None

    def driver(self):
        """The driver's state line as a dict of numbers, or None if it is not there."""
        try:
            text = self.control.read_text()
        except FileNotFoundError:
            return None
        except OSError as e:
            raise ReadError(f"river_confirm: {e}") from None
        try:
            state = {k: int(v) for k, v in (word.split("=") for word in text.split())}
            for key in ("charging", "latched", "disable_failed"):
                state[key]
        except (ValueError, KeyError):
            raise ReadError(f"river_confirm: got {text!r}") from None
        try:
            state["last_pause"] = (self.control.parent / "river_last_pause").read_text().strip()
        except OSError:
            state["last_pause"] = None      # not the driver this program was written for
        return state

    def pc(self):
        """A host has set up the phone as a USB device and has not suspended the bus: a PC, awake.

        "state" alone stays "configured" while the PC sleeps: dwc3 never reports "suspended" there. The
        gadget's own "suspended" (composite.c, also for configfs gadgets) goes to 1 on bus suspend.
        """
        for udc in self.sys.glob("class/udc/*"):
            try:
                if (udc / "state").read_text().strip() != "configured":
                    continue
                for path in (udc / "device").glob("gadget.*/suspended"):
                    text = path.read_text().strip()
                    if text not in ("0", "1"):
                        raise ReadError(f"suspended: got {text!r}")
                    if text == "0":
                        return True
            except FileNotFoundError:
                continue                    # no gadget driver bound
            except OSError as e:
                raise ReadError(f"USB device state: {e}") from None
        return False

    def port(self):
        """The charger's own detection: "wall", "unknown" while it is not finished, else "other".

        Read from the registers, not from usb_type: that calls the results 02 and 10, both seen on
        river's PC port, a wall charger too. Only DCP and the two Quick Charge bits are one for sure.
        """
        if not self.reg(0x1307) & 0x01:
            return "unknown"
        return "wall" if self.reg(0x1308) & 0x68 else "other"

    def read(self):
        r = Reading(self.number(self.gauge / "voltage_now"), self.number(self.gauge / "current_now"),
                    self.number(self.gauge / "temp"), bool(self.reg(0x1310) & 0x10), self.reg(0x1042) & 1,
                    self.reg(0x1006) & 7, self.pc(), self.port(), self.driver())
        if not (2_500_000 <= r.uv <= 5_000_000 and abs(r.ua) <= 10_000_000 and -400 <= r.temp <= 1000):
            raise ReadError(f"not plausible: {r.uv} uV, {r.ua} uA, {r.temp} x 0.1 C")
        return r

    def confirm(self, text):
        fd = os.open(self.control, os.O_WRONLY)     # never creates a file
        try:
            os.write(fd, text.encode())
        finally:
            os.close(fd)

    def block_sleep(self):
        if self.blocker is not None and self.blocker.poll() is None:
            return True
        try:
            self.blocker = subprocess.Popen(
                ["systemd-inhibit", "--what=sleep", "--mode=block", "--who=river-charge",
                 "--why=charging from USB", "cat"], stdin=subprocess.PIPE)    # ends with this program
        except OSError:
            self.blocker = None
            return False
        self.sleep(0.5)                             # a refusal ends it at once
        return self.blocker.poll() is None

    def allow_sleep(self):
        if self.blocker is not None:
            self.blocker.terminate()
            self.blocker.stdin.close()
            try:
                self.blocker.wait(3)
            except subprocess.TimeoutExpired:
                self.blocker.kill()
            self.blocker = None

    def lock(self, wait_s=3):
        """Held around "may I?" plus the confirmation, and by stop and sleep. None: not had in time."""
        fd = os.open(self.run / "lock", os.O_RDWR | os.O_CREAT, 0o600)
        for _ in range(int(wait_s * 10)):
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return fd
            except OSError:
                time.sleep(0.1)
        os.close(fd)
        return None


def say(text):
    try:
        print(text, flush=True)
    except OSError:
        pass                    # a lost log must not end the program between two steps


def exists(path):
    """Only a clear "no such file" is a no; an unreadable folder counts as yes."""
    try:
        os.stat(path)
        return True
    except FileNotFoundError:
        return False
    except OSError:
        return True


def put(path, text, append=False):
    """Write so that it is on disk when this returns."""
    if append:
        with open(path, "a") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
    else:
        new = path.with_name(path.name + ".new")
        with open(new, "w") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(new, path)
    fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def switch_off(phone):
    """Write 0 and read charge enable back as 0. The only proof accepted is register 1042."""
    for attempt in range(5):
        if attempt:
            phone.sleep(0.2)
        try:
            phone.confirm("0")
        except OSError:
            pass                # refused after a stop for good, or no driver: the register decides
        try:
            if phone.reg(0x1042) & 1 == 0:
                return True
        except ReadError:
            pass
    return False


class Controller:
    def __init__(self, phone):
        self.p = phone
        self.charging = False
        self.unverified = False         # charge enable could not be read back as off
        self.fault = None               # a fault that has not reached the disk
        self.unlisted = collections.deque(maxlen=20)    # lines missing in the list of faults
        self.state, self.why = "wait", "starting"
        self.last = self.reading = None
        self.rest = None
        self.samples = collections.deque(maxlen=WINDOW)
        self.leaks = 0
        self.noted = set()              # faults written since this program started
        self.settled_from = None        # end of the last charge
        self.retry_from = 0
        self.last_end = "none since this program started"
        self.breaks = collections.deque(maxlen=BREAK_MAX)
        self.new_plug()

    def new_plug(self):
        self.plug_from = None
        self.blocked = None
        self.short = 0
        self.full = False               # charged, or found charged, since the cable went in
        self.fresh_budget()

    def fresh_budget(self):
        self.total_s = self.total_uas = 0

    # --- faults and files ---------------------------------------------------------------

    def files(self, name):
        return self.p.keep / name

    def set_fault(self, why):
        """Charging must already be off, or known not to go off. Stays until it is cleared."""
        why = " ".join(why.split())
        say(f"FAULT: {why}")
        r = self.reading
        detail = f"{r.uv} uV, {r.ua} uA, {r.temp / 10} C, state {r.chip}" if r else "no reading"
        if self.fault != why and (why not in self.noted or not exists(self.files("fault"))):
            self.noted.add(why)
            self.fault = why            # blocks for as long as this program runs, or until it is on disk
            self.unlisted.append(f"{time.strftime('%Y-%m-%d %H:%M:%S')} up {int(self.p.now())} s: {why} ({detail})\n")
            problem = self.store()
            if problem:
                say(f"the fault is not on disk yet: {problem}")
        self.state, self.why = "fault", why

    def store(self):
        """Bring a held fault and missing lines to the disk; tried again every round. What went wrong, or None."""
        try:
            if self.fault:
                self.p.keep.mkdir(parents=True, exist_ok=True)
                put(self.files("fault"), self.fault + "\n")
                self.fault = None
                self.drop_marker()
            if self.unlisted:
                put(self.files("faults"), "".join(self.unlisted), append=True)
                self.unlisted.clear()
        except OSError as e:
            return e

    def drop_marker(self):
        """The marker has done its work once charging is off and a fault, if any, is on disk."""
        if self.charging or self.unverified or self.fault:
            return
        try:
            self.files("session").unlink(missing_ok=True)
        except OSError as e:
            say(f"the charge marker stays: {e}")

    def drop_old_sleep(self):
        """river-charge-sleep.service removes "sleeping" after the wake, but not if its own start failed."""
        path = self.p.run / "sleeping"
        if not exists(path):
            return
        try:
            lock = self.p.lock(0.1)         # not while "river-charge sleep" writes a new one
        except OSError:
            return
        if lock is None:
            return
        try:
            then, slept = (float(word) for word in path.read_text().split())
            slept = self.p.asleep() - slept
            if slept > 0.1 or self.p.now() - then - slept > SLEEP_ORDER_S:
                path.unlink()
                say("the sleep is over")
        except (OSError, ValueError):
            pass                            # not readable: goes on forbidding
        finally:
            os.close(lock)

    def fault_text(self):
        if self.fault:
            return self.fault
        if not exists(self.files("fault")):
            return None
        try:
            return self.files("fault").read_text().strip() or "unnamed"
        except OSError as e:
            return f"the fault file cannot be read: {e}"

    def may_charge(self):
        return not (self.fault or exists(self.files("fault")) or exists(self.files("stopped")) or
                    exists(self.p.run / "sleeping"))

    # --- on and off ---------------------------------------------------------------------

    def off(self):
        ok = switch_off(self.p)
        self.charging = False
        self.unverified = not ok
        self.samples.clear()
        self.leaks = 0
        self.settled_from = self.p.now()
        return ok

    def end(self, why, fault=False, broken=False):
        now = self.p.now()
        ok = self.off()
        self.last_end = why
        say(f"charging off: {why}")
        self.state, self.why = "wait", why
        if broken:
            self.breaks.append(now)
            if len(self.breaks) == BREAK_MAX and now - self.breaks[0] <= BREAK_S:
                self.blocked = f"{BREAK_MAX} interruptions within {BREAK_S // 60} min, the last: {why}"
        if not ok:
            self.set_fault(f"{PULL} (after: {why})")
        elif fault:
            self.set_fault(why)
        else:
            try:
                drv = self.p.driver()
                if drv and drv["latched"]:
                    self.set_fault(f"the driver stopped for good (after: {why})")
            except ReadError as e:
                self.set_fault(f"driver state unreadable after a charge: {e}")
        # Last, so that a fault is on disk first. A marker that stays is a fault at the next start.
        self.drop_marker()

    def confirm(self, first):
        """One confirmation. None, or (why there was none, counts as an interruption): the caller switches off."""
        lock = self.p.lock()
        if lock is None:
            return "the lock is held by another program", False
        try:
            if not self.may_charge():
                return "stop, sleep or fault file", False
            if not first and (self.p.driver() or {}).get("charging") != 1:
                return "the driver paused the charge", True
            self.p.confirm("1")
            return None
        except OSError as e:
            if e.errno == errno.ENOLINK:
                return "the cable came out", True
            if e.errno == errno.ECANCELED:
                return "the chip holds the charge", True
            raise
        finally:
            os.close(lock)

    def start(self, r):
        now = self.p.now()
        if not self.p.block_sleep():
            self.retry_from = now + RETRY_S
            self.why = "no sleep blocker, so no charging"
            return
        try:
            put(self.files("session"), "charging\n")
        except OSError as e:
            self.retry_from = now + RETRY_S
            self.why = f"cannot write to disk, so no charging: {e}"
            return
        self.full = False               # a pause or an interruption goes on below RESUME_UV
        self.charging = True            # from here on every way out goes through off()
        self.from_s, self.rest_from, self.temp_from = now, self.rest, r.temp
        self.ohm, self.ohms = None, []
        self.recent = collections.deque(maxlen=6)
        self.same, self.weak_from, self.at = 0, None, now
        refused = self.confirm(first=True)
        if refused:
            return self.end(refused[0], broken=refused[1])
        d = self.p.driver()
        if not d or d["charging"] != 1 or d.get("wdog_armed") != 1 or not self.p.reg(0x1042) & 1:
            return self.end(f"charging did not start as it should: {d}", fault=True)
        self.state, self.why = "charging", f"from {self.rest // 1000} mV at rest"
        say(f"charging on, {self.why}, {r.temp / 10} C")

    # --- one round ----------------------------------------------------------------------

    def round(self):
        now = self.p.now()
        gap = now - self.last if self.last is not None else 0
        self.last = now
        try:
            before, self.reading = self.reading, None
            self.reading = self.p.read()
            error = None
        except ReadError as e:
            error = str(e)
        try:
            if self.charging:
                self.round_on(now, gap, before, error)
            else:
                self.round_off(now, gap, error)
        except (ReadError, OSError) as e:
            self.end(f"failed: {e}", fault=True)

    def round_on(self, now, gap, before, error):
        r = self.reading
        if error:
            return self.end(f"a reading failed: {error}", fault=True)
        if gap > GAP_S:
            return self.end(f"{gap:.0f} s without a check", broken=True)
        if not self.may_charge():
            return self.end("stop, sleep or fault file")
        if not exists(self.files("session")):
            return self.end("the charge marker is gone from the disk", fault=True)
        if not r.plugged:
            return self.end("unplugged")
        d = r.drv
        if d is None:
            return self.end("the driver is gone", fault=True)
        if d["latched"] or d["disable_failed"]:
            return self.end("the driver stopped for good, see the kernel log", fault=True)
        if d["charging"] != 1:
            return self.end(f"the driver paused the charge: {d['last_pause']}", broken=True)
        if not r.enable:
            return self.end("charge enable is off by itself", fault=True)
        if d.get("wdog_armed") != 1:
            return self.end("the chip's timer is not running", fault=True)
        if r.chip not in (1, 2, 3, 4):
            self.p.sleep(1)             # a plug on its way out looks the same
            try:
                if not self.p.reg(0x1310) & 0x10:
                    return self.end("unplugged")
            except ReadError as e:
                return self.end(f"a reading failed: {e}", fault=True)
            return self.end(f"the chip does not charge, state {r.chip}", fault=r.chip in (5, 7), broken=True)
        if not r.pc or r.port != "other":
            return self.end(f"no PC on the port, or the PC sleeps (detected: {r.port})", broken=True)

        # battery limits
        if not LOW_UV <= r.uv <= OVER_UV:
            return self.end(f"battery voltage {r.uv} uV", fault=True)
        if r.ua > MAX_UA:
            return self.end(f"charge current {r.ua} uA", fault=True)
        if not COLD_FAULT <= r.temp <= WARM_FAULT or r.temp > self.temp_from + RISE:
            return self.end(f"battery temperature {r.temp / 10} C, {self.temp_from / 10} C at the start", fault=True)
        if not COLD <= r.temp <= WARM:
            self.retry_from = now + RETRY_S
            return self.end(f"battery temperature {r.temp / 10} C")
        self.same = self.same + 1 if before and (before.uv, before.ua) == (r.uv, r.ua) else 0
        if self.same >= SAME_MAX:
            return self.end("the gauge is frozen", fault=True)
        self.total_s += gap
        self.total_uas += max(r.ua, 0) * gap
        if self.total_s > MAX_CHARGE_S or self.total_uas > MAX_MAH * 3_600_000:
            return self.end(f"too long: {self.total_s / 3600:.1f} h, {self.total_uas / 3.6e6:.0f} mAh", fault=True)

        # full enough?
        age = now - self.from_s
        if r.uv >= CEILING_UV:
            return self.top(f"{r.uv // 1000} mV while charging", age)
        if age <= LEARN_S and r.ua >= 200_000:
            self.ohms.append((r.uv - self.rest_from) * 1000 / r.ua)
        if age > LEARN_S:
            if self.ohm is None:
                self.ohm = min(max(statistics.median(self.ohms) if self.ohms else 0, R_MIN), R_MAX)
                say(f"the reading is {self.ohm:.0f} mohm x current above rest")
            self.recent.append(r.uv - r.ua * (self.ohm if r.ua > 0 else R_LOAD) / 1000)
        if len(self.recent) == self.recent.maxlen:
            self.rest = int(statistics.median(self.recent))
            if self.rest >= TARGET_UV:
                return self.top(f"about {self.rest // 1000} mV at rest", age)
            if age >= MEASURE_S and self.rest < MEASURE_BELOW_UV:
                return self.end("pause to measure the voltage at rest")
        if r.ua >= MIN_UA or age < 30:
            self.weak_from = None
        elif self.weak_from is None:
            self.weak_from = now
        elif now - self.weak_from >= WEAK_S:
            self.retry_from = now + RETRY_S
            return self.end(f"only {r.ua // 1000} mA for {WEAK_S} s")

        refused = self.confirm(first=False)
        if refused:
            return self.end(refused[0], broken=refused[1])
        self.why = f"about {self.rest // 1000} mV at rest"

    def top(self, why, age):
        self.short = self.short + 1 if age < SHORT_S else 0
        if self.short >= SHORT_MAX:
            self.blocked = f"{SHORT_MAX} charges in a row reached the top at once"
        self.full = True
        self.end(why)

    def round_off(self, now, gap, error):
        r = self.reading
        self.store()
        self.drop_old_sleep()
        if self.unverified and self.off():
            say("charge enable now reads off")
            self.drop_marker()
        if self.unverified:
            self.state, self.why = "fault", PULL
            return
        if r and r.enable:
            why = "charge enable was on while this program was not charging"
            return self.set_fault(why if self.off() else f"{PULL} ({why})")
        after = now - self.settled_from if self.settled_from is not None else 1e9
        self.leaks = self.leaks + 1 if r and r.ua > LEAK_UA and after > 30 else 0
        if self.leaks >= 2:
            self.leaks = 0
            return self.set_fault("current into the battery with charging off: PULL THE CABLE")

        self.state, self.why = self.idle(r, now, gap, error, after)
        if self.state == "ready":
            self.state = "wait"
            return self.start(r)
        if self.state == "measure":
            self.p.block_sleep()        # the phone would sleep before the charge starts
        else:
            self.p.allow_sleep()

    def idle(self, r, now, gap, error, after):
        """What keeps charging off; ("ready", ...) if nothing does."""
        if error or gap > GAP_S:
            self.samples.clear()
        if r and not r.plugged:
            self.new_plug()
            self.samples.clear()
        elif r and self.plug_from is None:
            self.plug_from = now
        fault = self.fault_text()
        if fault:
            return "fault", fault
        if exists(self.files("stopped")):
            return "stopped", 'by "river-charge stop"'
        if error:
            return "wait", f"a reading failed: {error}"
        if not r.plugged:
            return "unplugged", "no USB power"
        if exists(self.p.run / "sleeping"):
            return "wait", "going to sleep"
        if r.drv is None:
            return "wait", "the charger driver is not loaded"
        if r.drv["latched"] or r.drv["disable_failed"]:
            return "wait", "the driver stopped for good and needs a reload"
        if r.drv["last_pause"] is None or r.drv.get("hw_deadman") != 1:
            return "wait", "not the right driver, or loaded without river_hw_deadman=1"
        if r.port == "unknown":
            return "wait", "the charger type detection is not finished"
        if r.port == "wall" or not r.pc:
            return "wait", "not a PC port, or the PC sleeps"
        if self.blocked:
            return "wait", f"until the cable is plugged in again: {self.blocked}"
        if now < BOOT_S:
            return "wait", "the phone has just started"
        if now < self.retry_from:
            return "wait", f"next try in {self.retry_from - now:.0f} s, after: {self.last_end}"
        if not COLD_START <= r.temp <= WARM_START:
            return "wait", f"battery at {r.temp / 10} C, starts between {COLD_START / 10} and {WARM_START / 10} C"
        if now - self.plug_from < PLUG_S or after < SETTLE_S:
            return "measure", "the battery settles"
        if r.ua > 0:
            self.samples.clear()
        else:
            self.samples.append(r.uv - r.ua * R_LOAD / 1000)
        if len(self.samples) < WINDOW:
            return "measure", "measuring the voltage at rest"
        if max(self.samples) - min(self.samples) > SPREAD_UV:
            return "measure", "the voltage still moves"
        self.rest = int(statistics.median(self.samples))
        if self.rest >= (AGAIN_UV if self.full else RESUME_UV):
            self.full = True
            self.fresh_budget()
            return "hold", f"{self.rest // 1000} mV at rest is enough; charges again below {AGAIN_UV // 1000} mV"
        if r.uv < LOW_UV:
            return "wait", "battery below 3.40 V: charge it in Motorola's fastboot"
        return "ready", ""

    # --- the program --------------------------------------------------------------------

    def write_status(self):
        r = self.reading
        lines = [f"state={self.state}", f"why={self.why}", f"last_end={self.last_end}", f"at={self.p.now():.0f}"]
        if r:
            lines += [f"battery={r.uv // 1000} mV, {r.ua // 1000} mA, {r.temp / 10} C"]
        if self.rest:
            lines += [f"rest={self.rest // 1000} mV"]
        lines += [f"charged={self.total_uas / 3.6e6:.0f} mAh in {self.total_s / 3600:.1f} h since the last hold or plug-in"]
        if self.unverified:
            lines += [f"held={PULL}"]
        elif self.fault:
            lines += [f"held={self.fault}"]
        try:
            new = self.p.run / "status.new"
            new.write_text("\n".join(lines) + "\n")
            os.replace(new, self.p.run / "status")
        except OSError:
            pass

    def begin(self):
        """Off first, whatever was before. An unclean end of the last charge is a fault."""
        if not switch_off(self.p):
            self.unverified = True
            self.set_fault(f"{PULL} (at the start)")
        elif exists(self.files("session")):
            self.set_fault("the last charge did not end in an orderly way")

    def run(self, rounds=None):
        try:
            self.begin()
            notify("READY=1")
            shown = None
            while rounds is None or rounds > 0:
                self.round()
                self.write_status()
                if (self.state, self.why[:20]) != shown:
                    shown = (self.state, self.why[:20])
                    say(f"{self.state}: {self.why}")
                notify("WATCHDOG=1")
                self.p.sleep(ROUND_S)
                rounds = rounds - 1 if rounds is not None else None
        except Exception as e:
            # Anything not foreseen: off, a fault, and the unit ends
            self.end(f"program error: {type(e).__name__}: {e}", fault=True)
            raise
        finally:
            # Also for SIGTERM (SystemExit)
            if self.charging or self.unverified:
                self.end("the program ends")
            self.p.allow_sleep()
            self.write_status()


def notify(text):
    address = os.environ.get("NOTIFY_SOCKET")
    if not address:
        return
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as s:
            s.connect("\0" + address[1:] if address[0] == "@" else address)
            s.send(text.encode())
    except OSError:
        pass


def off_with_file(phone, path, text):
    """Leave the file that forbids charging, then switch off. The controller checks it under the same lock."""
    lock, stored = None, True
    try:
        phone.run.mkdir(parents=True, exist_ok=True)
        lock = phone.lock()
    except OSError:
        pass                        # not had, or not in time: go on, off is what matters
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        put(path, text)
    except OSError as e:
        stored = False
        say(f"could not store it, so the controller may start again: {e}")
    ok = switch_off(phone)
    if lock is not None:
        os.close(lock)
    say("charging is off" if ok else PULL)
    return 0 if ok and stored else 1


def go_to_sleep(phone):
    """Leaves the time and how much of it the phone slept, so that the controller can tell a sleep is over."""
    return off_with_file(phone, phone.run / "sleeping", f"{phone.now():.3f} {phone.asleep():.3f}\n")


def last_words(phone):
    """The controller's status file as a dict and its age."""
    values = dict(line.split("=", 1) for line in (phone.run / "status").read_text().splitlines())
    return values, phone.now() - float(values.pop("at"))


def held_fault(phone):
    """A fault the running controller could not write to disk, or None."""
    try:
        values, age = last_words(phone)
        return values.get("held") if age <= 3 * ROUND_S else None
    except (OSError, ValueError, KeyError):
        return None


def status(phone):
    try:
        values, age = last_words(phone)
        if age > 3 * ROUND_S:
            say(f"THE CONTROLLER IS NOT RUNNING (last seen {age:.0f} s ago); its last words:")
        for key, value in values.items():
            say(f"{key + ':':<10}{value}")
    except (OSError, ValueError, KeyError):
        say("the controller is not running")
    try:
        r = phone.read()
        say(f"now:      cable {'in' if r.plugged else 'out'}, charge enable {r.enable}, chip state {r.chip}, "
            f"battery {r.uv // 1000} mV, {r.ua // 1000} mA")
    except ReadError as e:
        say(f"now:      cannot read: {e}")
    return 0


def faults(phone, clear):
    held = held_fault(phone)
    try:
        if clear and held == PULL:      # the fault on disk stays too
            say(f"NOT cleared: {PULL}. Clear again once 'river-charge status' shows charge enable 0.")
            return 1
        if clear:
            (phone.keep / "fault").unlink(missing_ok=True)
            if held:
                say(f"NOT cleared: the controller could not write this fault to disk and still holds it: {held}\n"
                    f"It tries again every {ROUND_S} s. Make room on the disk, then clear again.")
                return 1
            say("cleared. A driver that stopped for good also needs a reload.")
            return 0
        listed = phone.keep / "faults"
        say(listed.read_text().rstrip() if exists(listed) else "no fault recorded")
        blocking = phone.keep / "fault"
        if held == PULL:
            say(f"blocks charging: {held}")
        elif held:
            say(f"blocks charging, held by the controller, not on disk yet: {held}")
        elif exists(blocking):
            say(f"blocks charging: {blocking.read_text().strip()}")
        else:
            say("none blocks charging now")
    except OSError as e:
        say(f"cannot reach the fault files: {e}")
        return 1
    return 0


def main(args):
    phone = Phone(os.environ.get("RIVER_ROOT", ""))
    if args == ["run"]:
        def leave(*_):
            for number in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
                signal.signal(number, signal.SIG_IGN)   # nothing may interrupt the way out
            sys.exit(0)
        for number in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
            signal.signal(number, leave)
        phone.run.mkdir(parents=True, exist_ok=True)
        phone.keep.mkdir(parents=True, exist_ok=True)
        Controller(phone).run()
    elif args == ["status"]:
        return status(phone)
    elif args == ["stop"]:
        return off_with_file(phone, phone.keep / "stopped", "stopped\n")
    elif args == ["start"]:
        (phone.keep / "stopped").unlink(missing_ok=True)
        say("charging is allowed again")
    elif args == ["sleep"]:
        return go_to_sleep(phone)
    elif args == ["wake"]:
        (phone.run / "sleeping").unlink(missing_ok=True)
    elif args in (["faults"], ["faults", "clear"]):
        return faults(phone, len(args) == 2)
    else:
        say(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
