#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""A made-up phone in $FAKE/phone.json. Called as "ssh" or "fastboot" it answers desk.sh and charging.sh; what belongs to run.sh goes on to the
made-up phone of tests/river-x16-voice. It runs the real look.sh and the real rules of nap.py. person.py uses hands(). No socket, no USB."""
import fcntl
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import uuid

F = Path(os.environ["FAKE"])
ROOT = F / "root"               # what look.sh sees as /
USB, WIFI = "172.16.42.1", "10.9.8.7"
X12, X15, X16 = "7.1.3-riverX12-g91c551eeacd7", "7.1.3-riverX15-gdfd7223a42f1", "7.1.3-riverX16"
SOON = 0.4                      # s until a charge starts
NEW = dict(mode="up", release=X15, reason=0, ready=0, boot_id="first", boot_seen="first", n={}, faults={}, state=[], enable="00", jobs={}, units=[], module="Y", awake=True,
           unplugged=0, asleep=0, switch="on", fault="", count_temp=250, temp=260, mv=3950, full=0, charge_at=0, driver_unit="active", guard="active", controller="active", check="inactive",
           lowbatt="active", journal=["charger at the start: 1042: 00 1061: 14 ", "driver loaded and armed, charging off, 31 s after the start of the phone"], before="reboot",
           nap=None, cut_charging=0, buzzes=[], drain=0,
           # what goes wrong or otherwise in a case
           hold="works", menu="works", sleeps="own", wakes="cable", after_cut="00", stuck=0, off_start="00", off_loads=0, x12="works", x12_enable="00", on_fails=0, crash_loads=0, sticky=0, lasts=999, hand=True,
           late=0, later=None, heats=0, sleeper="gsd-power")     # late: so many s after the driver's line the controller starts and its fault is there


class State:
    """with State() as p: the phone, for one caller at a time; written back at the end."""

    def __enter__(self):
        self.lock = open(F / "fake.lock", "w")
        fcntl.flock(self.lock, fcntl.LOCK_EX)
        self.p = json.loads((F / "phone.json").read_text())
        settle(self.p)
        return self.p

    def __exit__(self, *_):
        (F / "phone.json.new").write_text(json.dumps(self.p))
        os.replace(F / "phone.json.new", F / "phone.json")
        self.lock.close()


def log(text):
    with open(F / "calls", "a") as f:
        f.write(text.replace("\n", " ")[:1500] + "\n")


def settle(p):
    """What the units do at a start of the phone, and what the controller does by now."""
    now = time.time()
    if p["boot_id"] != p["boot_seen"] and p["mode"] == "up":
        p.update(boot_seen=p["boot_id"], asleep=0, nap=None, awake=False, driver_unit="inactive", guard="inactive", controller="inactive", check="inactive", enable="00", module="", drain=0)
        shutil.rmtree(ROOT / "tmp", ignore_errors=True)
        cut = p["before"] == "cut" and p["cut_charging"]
        found = p["after_cut"] if cut else "00"
        if p["release"] == X12:
            found = p["x12_enable"]
        elif p["switch"] == "off" and not cut and p["release"] == X15:
            found = p["off_start"]
        said = [f"charger at the start: 1042: {found} 1061: 14 "]
        if found != "00":
            p.update(fault="charge enable was on at the start of the phone", enable=found if p["stuck"] else "00")
            said += ["FAULT: charge enable was on at the start of the phone"]
        elif cut:
            p["fault"] = "the last charge did not end in an orderly way"
        if p["release"] != X15:
            p["check"] = "active"
            said += [f"charge enable is off; no automatic charge on {p['release']}"]
        elif p["switch"] == "off" and not p["off_loads"]:
            p["driver_unit"] = "active"
            said += ["driver not loaded: switched off (river-charging on)"]
        elif p["fault"] and not (cut and p["crash_loads"]):
            p["driver_unit"] = "active"
            said += [f"driver not loaded: {p['fault']}", f"FAULT: {p['fault']}"]
        else:
            go(p)
            said += ["driver loaded and armed, charging off, 31 s after the start of the phone"]
        p.update(journal=said, cut_charging=0, later=None)
        if p["late"] and found == "00":
            p["later"] = [now + p["late"], {k: p[k] for k in ("fault", "guard", "controller", "check")}, [x for x in said if x.startswith("FAULT")]]
            p.update(fault="", guard="inactive", controller="inactive", check="activating", journal=[x for x in said if not x.startswith("FAULT")])
    if p["later"] and now >= p["later"][0]:
        p["journal"] += p["later"][2]
        p.update(p["later"][1], later=None)
    if p["mode"] == "up" and p["module"] and p["controller"] == "active":
        p["enable"] = "01" if not p["unplugged"] and not p["full"] and not p["asleep"] and 0 <= now - p["charge_at"] < p["lasts"] else "00"
    p["state"] = (["module qcom_smbx Y"] if p["module"] else []) + (["charging river-charge-driver"] if p["driver_unit"] == "active" else []) + (["charging switched-on"] if p["switch"] == "on" else [])


def go(p):
    p.update(module="Y", driver_unit="active", guard="active", controller="active", charge_at=time.time() + SOON)


def start(p, how, mode="up"):
    """The phone goes down in this way and starts again from its storage."""
    p.update(before=how, cut_charging=int(how == "cut" and p["enable"] != "00"), mode=mode, release=X15, reason=0, boot_id=str(uuid.uuid4()), ready=time.time() + 0.4, jobs={}, units=[], module="", awake=False, asleep=0)


def hands(action):
    with State() as p:
        if action == "cable out":
            p["unplugged"] = 1
            p["asleep"] = int(bool(p["nap"]) and p["sleeps"] != "none")
        elif action == "cable in":
            p["unplugged"] = 0
            p["charge_at"] = time.time() + SOON
            if p["asleep"] and p["wakes"] == "cable":
                p["asleep"] = 0
        elif action == "menu":                      # Power Off in the menu
            if p["menu"] == "rare hang":
                p["menu"] = "works"
                start(p, "poweroff")
            elif p["menu"] == "reboot":
                start(p, "reboot", "off")
            else:
                start(p, "poweroff", "off")
        elif action == "power":
            if p["mode"] == "off":
                p.update(mode="up", ready=time.time() + 0.4)
            p["asleep"] = 0
        elif action == "falls asleep":
            p["asleep"] = 1
        elif action == "hold":
            how = p["hold"]
            if how == "menu":                       # his finger met Power Off: an orderly end; with the cable in it starts again
                start(p, "poweroff")
            elif how == "dark":
                start(p, "cut", "off")
            elif how == "gone":
                start(p, "cut", "gone")
            elif how == "fastboot":
                start(p, "cut", "fastboot")
            elif how == "lost":
                p["ready"] = time.time() + 2
            elif how == "after the end":            # the charge reaches its end while he holds
                p["enable"] = "00"
                start(p, "cut")
            elif how == "works":
                start(p, "cut")
            elif how == "second":                   # the first time he lets go too early
                p["hold"] = "works"
            elif how == "the charge ends":
                p["charge_at"] = time.time() + 999
        elif action == "off":
            start(p, "cut", "off")
        elif action == "kernel":                    # riverX16 has crashed outside: the usual system from its storage
            start(p, "cut")
        else:
            p["hand"] = action


class Nap:
    """The real rules of nap.py with a clock of its own; times as on 2026-12-26: cable out after 5 s, in after 1330 s, Power 90 s later."""

    def __init__(self, p, first, order):
        self.p, self.first, self.order = p, first, order
        self.t = self.slept = 0.0
        self.said, self.by = [], ""
        self.n = {"cable": 3, "alarm": 1, "key": 2}

    def cable(self):
        return self.order or self.t < 5 or self.t >= 1330

    def look(self):
        return N.Look(self.t, self.slept, bool(self.cable()), bool(self.cable() and (self.t > 1450 or self.order)), dict(self.n))

    def fall(self, until, kind):
        self.slept += until - self.t
        self.t = until
        self.n[kind] += 1

    def nap(self, seconds):
        if not self.order and self.p["sleeps"] == "own" and not self.slept and self.t >= 900:
            self.by = self.p["sleeper"]
            self.fall(1331 if self.p["wakes"] == "cable" else 1420, "cable" if self.p["wakes"] == "cable" else "key")
        if not self.slept and self.t < 1330 <= self.t + seconds:
            self.n["cable"] += 1
        self.t += seconds

    def suspend(self, alarm=0):
        if self.p["sleeps"] == "none":
            return
        self.by = "this test"
        self.fall(self.t + alarm if alarm else 1331 if self.p["wakes"] == "cable" else 1420, "alarm" if alarm else "cable" if self.p["wakes"] == "cable" else "key")

    def guard_again(self):
        pass

    def blockers(self):
        return "none"

    def asked_by(self):
        return self.by

    def say(self, text):
        self.said.append(f"{1000 + self.t:.0f} {text}")


def file(name, text):
    (ROOT / name).parent.mkdir(parents=True, exist_ok=True)
    (ROOT / name).write_text(text)


def tree(p):
    """The files that look.sh reads."""
    for name in ("var", "sys", "run", "proc"):
        shutil.rmtree(ROOT / name, ignore_errors=True)
    file("proc/sys/kernel/random/boot_id", p["boot_id"] + "\n")
    file("proc/sys/kernel/osrelease", p["release"] + "\n")
    file("proc/uptime", "500.12 1.0\n")
    file("var/lib/river-charge/count", f"sec=100 mah=9 temp={p['count_temp']} x=1\n" if p["count_temp"] else "")
    if p["switch"] == "off":
        file("var/lib/river-charging/off", "off\n")
    if p["fault"]:
        file("var/lib/river-charge/fault", p["fault"] + "\n")
    if p["module"]:
        file("sys/module/qcom_smbx/x", "")
    registers = bytearray(9 * 0x1100)
    registers[9 * 0x1042:9 * 0x1043] = f"1042: {p['enable']}\n".encode()
    file("sys/kernel/debug/regmap/0-02/registers", "")
    (ROOT / "sys/kernel/debug/regmap/0-02/registers").write_bytes(registers)
    chip = "".join(f"{a:04x}: {a & 0xff:02x}\n" for a in range(0x900))
    file("sys/kernel/debug/regmap/0-00/registers", chip)
    file("sys/class/power_supply/qcom-qg/temp", f"{p['temp']}\n")
    state, why = ("fault", p["fault"]) if p["fault"] else ("hold", "battery at 4090 mV at rest, starts below 4080") if p["full"] else ("charging", "since 3950 mV") if p["enable"] != "00" else ("wait", "the cable is in, 10 s")
    if p["controller"] == "active":
        file("run/river-charge/status", f"state={state}\nwhy={why}\nlast_end=none\nat=1\nbattery={p['mv']} mV, 0 mA, 26.0 C\nrest={p['mv']} mV\n")
    lit = p["hand"] == "torch on"
    file("sys/class/leds/white:flash/brightness", f"{int(lit)}\n")
    file("proc/bus/input/devices", "I: Bus=0005 Vendor=1\nH: Handlers=sysrq kbd event9\n\n" if p["hand"] == "keyboard" else "I: Bus=0019 Vendor=1\nH: Handlers=kbd event0\n\n")
    if p["hand"] == "radio":
        file("sys/module/radio_wcnss_fm/x", "")
    for hand, name in (("photo", "Pictures/a.jpg"), ("recording", ".local/share/org.gnome.SoundRecorder/Recording 1")):
        if p["hand"] == hand:
            file(f"home/user/{name}", "x")
            os.utime(ROOT / f"home/user/{name}", (time.time() + 5,) * 2)
    (F / "units").write_text("".join(f"{u} {s}\n" for u, s in {
        "river-charge-driver.service": p["driver_unit"], "river-charge-guard.service": p["guard"], "river-charge.service": p["controller"], "river-charge-check.service": p["check"],
        "river-lowbatt.timer": p["lowbatt"], "river-usb-awake.service": "active" if p["awake"] else "inactive", "river-desk-nap.service": "active" if p["nap"] else "inactive"}.items()))
    (F / "journal.0").write_text("".join(x + "\n" for x in p["journal"]))
    (F / "journal.1").write_text({"poweroff": "Reached target System Power Off.\nShutting down.\n", "reboot": "Reached target System Reboot.\nShutting down.\n", "cut": "one line\nanother\n"}[p["before"]])
    (F / "sinks").write_text({"headphones": "9 bluez_output.x RUNNING\n", "video": "9 bluez_output.x RUNNING\n", "radio": "1 alsa_output.x RUNNING\n"}.get(p["hand"], "1 alsa_output.x SUSPENDED\n"))


def answer(p, cmd, sudo):
    """(exit code, text), or None: not for this file."""
    if cmd == "true":
        return 0, ""
    if "for a in 1006 1042" in cmd:
        on = p["enable"] != "00"
        return 0, (f"1006: {'43' if on else '47'}\n1042: {p['enable']}\n1061: 06\n1107: 0a\n1310: {'00' if p['unplugged'] else '10'}\nvoltage_now {p['mv'] * 1000}\ncurrent_now {290000 if on else 0}\n"
                   f"temp {p['temp']}\nuptime 500\nboot {p['boot_id']}\nrelease {p['release']}\n")
    if cmd.startswith("cut -d. -f1 /proc/uptime"):
        return 0, "500\n"
    if "/river-charging " in cmd and "switch-exit" in cmd:
        word = re.findall(r"/river-charging (\S+?);", cmd)[-1]
        if word == "off":
            p.update(switch="off", module="", driver_unit="inactive", guard="inactive", controller="inactive")
            if p["sticky"]:
                p["module"] = "Y"
            if not p["stuck"]:
                p["enable"] = "00"
            return 0, "charging is off\n" + f"switch-exit {int(bool(p['stuck']))}\n"
        if p["fault"]:
            return 0, f"NOT switched on, a fault stands: {p['fault']}\nswitch-exit 1\n"
        if p["on_fails"]:
            return 0, "it did not start:\nswitch-exit 1\n"
        p["switch"] = "on"
        p["journal"].append("driver loaded and armed, charging off, 200 s after the start of the phone")
        go(p)
        if p["heats"]:
            p.update(temp=430, charge_at=time.time() + 999)
        return 0, "driver: loaded\nswitch-exit 0\n"
    if "river-charge faults clear" in cmd:
        p["fault"] = ""
        return 0, ""
    if "mkdir -p /tmp/river-desk" in cmd:
        (ROOT / "tmp/river-desk").mkdir(parents=True, exist_ok=True)
        return 0, ""
    if m := re.match(r"cat > (/tmp/river-desk/\S+) ", cmd):
        data = sys.stdin.buffer.read()
        if not (ROOT / "tmp/river-desk").is_dir():
            return 1, ""
        (ROOT / m[1][1:]).write_bytes(data)
        return 0, hashlib.sha256(data).hexdigest() + "  -\n"
    if m := re.match(r"python3 -I (/tmp/river-desk/buzz.py) (\d)$", cmd):
        if not (ROOT / m[1][1:]).exists():
            return 2, ""
        p["buzzes"].append(int(m[2]))
        return 0, "1.0\n"
    if m := re.match(r"sh (/tmp/river-desk/look.sh) (\w+)$", cmd):
        if not (ROOT / m[1][1:]).exists():
            return 2, ""
        tree(p)
        q = subprocess.run(["/usr/bin/busybox", "ash", ROOT / m[1][1:], m[2]], capture_output=True, text=True, env={"PATH": f"{F}/phonebin:/usr/bin:/bin", "RIVER_ROOT": str(ROOT), "FAKE": str(F)})
        return q.returncode, q.stdout
    if cmd == "cat /tmp/river-desk/nap.txt":
        nap = p["nap"] or p.get("nap_was")
        if not nap:
            return 1, ""
        spec = importlib.util.spec_from_file_location("nap", ROOT / "tmp/river-desk/nap.py")
        sys.dont_write_bytecode = True
        global N
        N = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(N)
        sim = Nap(p, nap[1], nap[0] == "order")
        N.watch(sim, nap[0], nap[1], 3000)
        return 0, "\n".join(sim.said) + "\n"
    if m := re.match(r"systemd-run .*--unit=river-desk-nap -p RuntimeMaxSec=\d+ python3 -I (/tmp/river-desk/nap.py) (\w+) (\d+) (\d+)$", cmd):
        if not (ROOT / m[1][1:]).exists():
            return 1, ""
        p["nap"] = [m[2], int(m[3])]
        return 0, ""
    if re.match(r"systemd-run .*--unit=river-desk-alone --on-active=\d+ systemctl reboot$", cmd):
        return 0, ""
    if cmd == "systemctl stop river-desk-nap.service":
        p.update(nap_was=p["nap"], nap=None)
        return 0, ""
    if cmd == "systemctl stop river-usb-awake.service":
        p["awake"] = False
        return 0, ""
    if cmd == "sync":
        return 0, ""
    if "echo b > /proc/sysrq-trigger" in cmd and sudo:
        start(p, "cut")
        return 255, ""
    if cmd == "systemctl reboot" and sudo:
        if p["module"]:
            log("FORBIDDEN restart with a charger module")
        start(p, "reboot")
        return 255, ""
    if cmd == "systemctl poweroff" and sudo:
        if not p["unplugged"]:
            log("FORBIDDEN power-off with the cable in: the phone would start again")
        start(p, "poweroff", "off")
        return 255, ""
    return None


def pass_on(name):
    os.execv(sys.executable, [sys.executable, "-S", str(F / "x16" / name), *sys.argv[1:]])


def main():
    name = os.path.basename(sys.argv[0])
    with State() as p:
        reachable = p["mode"] == "up" and time.time() >= p["ready"] and not p["asleep"]
        if name == "fastboot":
            boot = sys.argv[1:2] == ["boot"] and sys.argv[2].endswith(f"/ramboot-{X12}.img")
            if p["unplugged"]:
                sys.exit(0 if sys.argv[1:] == ["devices"] else 1)
            if boot and p["mode"] == "lk2nd" and time.time() >= p["ready"]:
                log(f"fastboot boot {os.path.basename(sys.argv[2])}")
                start(p, "reboot")
                if p["x12"] == "works":
                    p.update(release=X12, reason=1)
                sys.exit(0)
        else:
            i = next(i for i, a in enumerate(sys.argv) if a.startswith("user@"))
            host, cmd = sys.argv[i][5:], " ".join(sys.argv[i + 1:])
            if not reachable or host == USB and p["unplugged"] or host not in (USB, WIFI):
                log(f"no answer: {cmd[:60]}")
                sys.exit(255)
            sudo = cmd.startswith("sudo ")
            bare = cmd.split('"" ', 1)[1] if sudo else cmd
            if p["module"] and re.match(r"reboot( bootloader)?$", bare):
                log("FORBIDDEN restart with a charger module")
            p["before"] = "reboot" if re.match(r"reboot", bare) else p["before"]
            mine = answer(p, bare, sudo)
            if mine:
                log(f"ssh {bare}")
                sys.stdout.write(mine[1])
                sys.stdout.flush()
                sys.exit(mine[0])
            assert host == USB, cmd
    pass_on(name)


if __name__ == "__main__":
    main()
