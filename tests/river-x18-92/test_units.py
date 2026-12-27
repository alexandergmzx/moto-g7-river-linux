#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The whole chain as units: driver step, guard, the unchanged controller, the switch, and the trial of "charging.sh try".

The PC's own user systemd runs renamed copies (fake_systemctl.py) on a made-up phone about 50 times as fast. No phone is
contacted: the programs only see files below a temporary folder, insmod and rmmod are stand-ins.
"""
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading
import time
import unittest

from rig import PHONE, REL, X12, X15, Rig, script

HERE = Path(__file__).resolve().parent
UNITS = Path(f"/run/user/{os.getuid()}/systemd/user")


class Units(unittest.TestCase):
    count = 0
    shell = ["sh"]

    def setUp(self):
        Units.count += 1
        self.pre = f"x15c-{os.getpid()}-{Units.count}-"
        r = self.r = Rig(self)
        script(r.bin / "systemctl-rig", f'#!/bin/sh\nexec {sys.executable} -B "{HERE}/fake_systemctl.py" "$@"\n')
        r.env.update(SYSTEMCTL=str(r.bin / "systemctl-rig"), RIG_PREFIX=self.pre, XDG_RUNTIME_DIR=f"/run/user/{os.getuid()}",
                     DBUS_SESSION_BUS_ADDRESS=os.environ.get("DBUS_SESSION_BUS_ADDRESS", f"unix:path=/run/user/{os.getuid()}/bus"))
        self.addCleanup(self.clean)
        self.sbin = r.root / "run/river-charging-try/sbin"

    def clean(self):
        names = [self.pre + n for n in ("river-charge.service", "river-charge-guard.service", "river-charge-driver.service", "river-charge-sleep.service", "river-charge-check.service")]
        subprocess.run(["systemctl", "--user", "stop", self.pre + "river-charging-trial.service"], capture_output=True)
        self.r.chip.stuck.clear()
        subprocess.run(["systemctl", "--user", "stop", *names], capture_output=True)
        for f in UNITS.glob(self.pre + "*"):
            for g in ([f] if f.is_file() else [*f.iterdir()]):
                g.unlink()
            if f.is_dir():
                f.rmdir()
        subprocess.run(["systemctl", "--user", "daemon-reload"], capture_output=True)
        subprocess.run(["systemctl", "--user", "reset-failed", *names], capture_output=True)

    def sh(self, *args, rc=0, says=""):
        p = subprocess.run([str(a) for a in args], env=self.r.env, capture_output=True, text=True, timeout=200)
        self.assertEqual(p.returncode, rc, p.stdout + p.stderr + self.journal())
        self.assertIn(says, p.stdout, p.stderr)
        return p.stdout

    def ctl(self, *args):
        return subprocess.run([self.r.env["SYSTEMCTL"], *args], env=self.r.env, capture_output=True, text=True)

    def journal(self):
        try:
            return (self.r.root / "journal").read_text()
        except FileNotFoundError:
            return "no journal"

    def active(self, name):
        return self.ctl("is-active", name + ".service").stdout.strip()

    def place(self, how="try"):
        self.sh(*self.shell, self.r.staged / "place.sh", how, says="PLACED, switched off")
        self.assertTrue(self.r.own("off").exists())
        if how == "install":
            self.sbin = self.r.root / "usr/local/sbin"

    def switch(self, *words, **k):
        return self.sh(self.sbin / "river-charging", *words, **k)

    def on(self):
        self.switch("on", says="river-charge.service: active")

    def charges(self, seconds=15):
        self.assertTrue(self.r.wait(lambda: self.r.chip.regs[0x1042] == 1, seconds), self.journal())

    def pid(self, name):
        return int(subprocess.run(["systemctl", "--user", "show", "-p", "MainPID", "--value", self.pre + name + ".service"], capture_output=True, text=True).stdout)

    def loads(self):
        return sum("qcom_smbx" in c for c in self.r.calls() if c.startswith("insmod"))

    def nothing_forbidden(self):
        self.assertFalse([c for c in self.r.calls() if "FORBIDDEN" in c])

    # ---------------------------------------------------------------------------------------------

    def standins(self):
        """Shorter waits and a made-up sleep for the trial. The controller on the phone measures for a minute before its first charge; here it
        would be done before the trial has read "off" on a busy PC, so the battery is too cold for a start until then."""
        def warm():
            self.r.wait(lambda: "PASS on" in self.trial_log() or self.r.chip.ending, 90)
            self.r.chip.temp = 270
        self.r.chip.temp = 160
        threading.Thread(target=warm, daemon=True).start()
        script(self.r.bin / "nap", '#!/bin/sh\nexec sleep $(awk "BEGIN { print $1 / 10 }")\n')
        script(self.r.bin / "sleeper", f'#!/bin/sh\n"$SYSTEMCTL" start river-charge-sleep.service || exit 1\ngrep -q charging=0 "{self.r.chip.sup}/device/river_confirm" && '
               f'echo "0 to sleep" >> "{self.r.root}/calls"\necho 60 > "{self.r.root}/slept"\n"$SYSTEMCTL" stop river-charge-sleep.service\n')
        return {**self.r.env, "NAP": str(self.r.bin / "nap"), "SLEEPER": str(self.r.bin / "sleeper")}

    def trial(self):
        self.place()
        env = self.standins()
        p = subprocess.run([*self.shell, self.r.staged / "trial.sh", "run"], env=env, capture_output=True, text=True, timeout=300)
        q = subprocess.run([*self.shell, self.r.staged / "trial.sh", "after"], env=env, capture_output=True, text=True, timeout=300)
        return p, q

    def test_whole_trial_and_remove(self):
        p, q = self.trial()
        log = (self.r.root / "run/river-charging-trial.log").read_text()
        self.assertEqual(p.returncode, 0, log + p.stderr + self.journal())
        self.assertEqual(p.stdout.count("PASS "), 13, p.stdout)
        self.assertTrue(log.endswith("TRIAL END\n") and "TRIAL PASSED" in log and "charge enable off at the end" in log, log)
        self.assertIn("0 to sleep", self.r.calls())
        self.assertNotIn("latched", self.r.chip.events)
        self.assertEqual(self.r.chip.events[-1], "unload")
        (self.r.root / "run/river-charging-try/trial.sh").write_text("x")       # as charging.sh puts it there
        self.switch("remove", says="removed; charging is off")
        self.assertFalse((self.r.root / "run/river-charging-try").exists())     # else the install that follows would refuse
        left = [f for d in ("run/river-charging-try", "run/systemd/system", "var/lib", "etc") for f in (self.r.root / d).rglob("*") if f.is_file()]
        self.assertEqual(left, [])
        self.assertEqual(list(UNITS.glob(self.pre + "*")), [])
        self.nothing_forbidden()

    def trial_as_a_unit(self):
        """As charging.sh starts it, so that "off" finds a unit to end."""
        env, trial = self.standins(), self.r.staged / "trial.sh"
        log = f"append:{self.r.root}/journal"
        subprocess.run(["/usr/bin/systemd-run", "--user", "--quiet", "--collect", f"--unit={self.pre}river-charging-trial", *(f"--setenv={k}={v}" for k, v in env.items()),
                        "-p", "RuntimeMaxSec=600", "-p", "TimeoutStopSec=300", "-p", f"ExecStopPost=/bin/sh {trial} after", "-p", f"StandardOutput={log}",
                        "-p", f"StandardError={log}", "/bin/sh", str(trial), "run"], check=True, capture_output=True, env={**os.environ, **{k: env[k] for k in ("XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS")}})

    def trial_log(self):
        try:
            return (self.r.root / "run/river-charging-trial.log").read_text()
        except FileNotFoundError:
            return ""

    def stays_off(self, n):
        """Nothing was switched on after event N, now or later; the switch is somebody's, not the trial's."""
        self.assertNotIn(self.active("river-charging-trial"), ("active", "activating", "deactivating"))
        time.sleep(3)
        self.assertEqual([e for e in self.r.chip.events[n:] if e in ("on", "load")], [], self.trial_log())
        self.assertEqual((self.r.chip.regs[0x1042], self.r.own("off").read_text()), (0, "off\n"))
        self.assertFalse((self.r.root / "sys/module/qcom_smbx").exists())
        self.assertNotIn("TRIAL PASSED", self.trial_log())

    def test_off_during_a_trial(self):
        """In a charge and in every wait: "off" ends the trial, and nothing switches on again."""
        def waits_after(text, unit=None):
            return lambda: text in self.trial_log() and self.r.chip.regs[0x1042] == 0 and (not unit or self.active(unit) != "active")
        for name, reached in (("the first charge", lambda: "PASS on" in self.trial_log() and self.r.chip.regs[0x1042] == 1),
                              ("the controller was killed", lambda: "PASS controller killed" in self.trial_log() and self.r.ctrl("fault").exists()),
                              ("the guard was killed", waits_after("PASS charge, after the fault", "river-charge-guard")),
                              ("after the sleep", waits_after("PASS sleep"))):
            with self.subTest(during=name):
                self.place()
                self.trial_as_a_unit()
                self.assertTrue(self.r.wait(reached, 90), self.trial_log())
                self.switch("on", rc=1, says="a trial is running")
                self.switch("status", says="A TRIAL IS RUNNING")
                out = self.switch("off", says="it stays off over restarts")
                n = len(self.r.chip.events)
                self.assertIn("a trial is running: ending it first", out, self.trial_log())
                self.stays_off(n)
                self.assertIn("TRIAL FAILED", self.trial_log())
                self.assertTrue(self.trial_log().endswith("TRIAL END\n"), self.trial_log())
                if name == "the guard was killed":
                    self.on(); self.charges()               # by hand it goes on again
                self.switch("remove", says="removed; charging is off")
                (self.r.root / "run/river-charging-trial.log").unlink()
        self.nothing_forbidden()

    def test_remove_during_a_trial(self):
        self.place()
        self.trial_as_a_unit()
        self.charges()
        self.switch("remove", says="removed; charging is off")
        n = len(self.r.chip.events)
        time.sleep(3)
        self.assertEqual((self.r.chip.events[n:], self.r.chip.regs[0x1042], (self.sbin / "river-charging").exists()), ([], 0, False))

    def test_a_trial_that_cannot_be_ended_switches_nothing_on(self):
        """The second line, for when systemd does not end the trial in time: here it is no unit at all, so "off" does not find it."""
        for word in ("off", "stop"):                        # river-charging off, or the controller's own river-charge stop
            with self.subTest(word=word):
                self.place()
                p = subprocess.Popen(["sh", self.r.staged / "trial.sh", "run"], env=self.standins(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                self.addCleanup(p.wait)
                self.addCleanup(p.kill)
                self.assertTrue(self.r.wait(lambda: "PASS charge, after the fault" in self.trial_log() and self.active("river-charge-guard") != "active", 90), self.trial_log())
                self.assertTrue(self.r.wait(lambda: self.r.chip.regs[0x1042] == 0))
                time.sleep(0.5)
                if word == "off":
                    self.switch("off", says="it stays off over restarts")
                else:
                    self.sh(self.sbin / "river-charge", "stop", says="charging is off")
                n = len(self.r.chip.events)
                self.assertEqual(p.wait(timeout=60), 1)
                self.assertNotIn("on", self.r.chip.events[n:])
                self.assertIn("TRIAL FAILED: ", self.trial_log())
                self.assertIn("somebody has switched", self.trial_log())
                self.switch("remove", says="removed; charging is off")
                (self.r.root / "run/river-charging-trial.log").unlink()

    def test_kit_on_after_somebodys_off(self):
        """charging.sh crash switches on again after the restart, but not against an "off" in between."""
        self.place("install")
        self.sh(self.sbin / "river-charging", "kit-on", says="river-charge.service: active"); self.charges()
        self.switch("off")
        self.switch("kit-on", rc=1, says="somebody has switched it off")
        self.assertEqual((self.r.chip.regs[0x1042], self.loads(), self.r.own("off").exists()), (0, 1, True))

    def test_the_same_units_charge_on_riverX15(self):
        """Installed on riverX18, then riverX15 is started: the same units find it, with its own driver; a restart later riverX18 again."""
        self.place("install")
        for kernel in (X15, REL):
            self.r.kernel(kernel)
            self.ctl("daemon-reload")
            self.sh(self.sbin / "river-charging", "on", says="river-charge.service: active"); self.charges()
            self.assertEqual([self.active(u) for u in ("river-charge-check", "river-charge-driver", "river-charge-guard", "river-charge")], ["inactive"] + ["active"] * 3)
            self.assertIn("river_float_mv=4330" if kernel == REL else f"/{kernel}/", [x for x in self.r.calls() if x.startswith("insmod") and "smbx" in x][-1])
            self.switch("off")
            self.ctl("start", "river-charge-check.service")
            self.assertEqual(self.active("river-charge-check"), "inactive")
        self.assertEqual([x for x in self.r.calls() if "FORBIDDEN" in x], [])

    def test_way_back_on_riverx12(self):
        """The installed units on another kernel: the check runs, nothing else does."""
        self.place("install")
        self.r.own("off").unlink()
        self.ctl("start", "river-charge-check.service")
        self.assertEqual(self.active("river-charge-check"), "inactive")         # on riverX18 the driver step looks
        self.r.kernel(X12)
        self.ctl("daemon-reload")
        self.r.chip.regs[0x1042] = 1
        time.sleep(0.1)
        self.ctl("start", "river-charge-check.service", "river-charge-driver.service", "river-charge.service")
        self.assertEqual((self.r.chip.events, self.r.chip.regs[0x1042]), (["off by module"], 0), self.journal())
        self.assertEqual([self.active(u) for u in ("river-charge-check", "river-charge-driver", "river-charge-guard", "river-charge")], ["active"] + ["inactive"] * 3)
        self.assertIn("was on at the start", self.r.ctrl("fault").read_text())
        self.r.chip.regs[0x1042] = 1                                            # and the switch has a last step there too
        time.sleep(0.1)
        self.switch("off", rc=1, says="charging is off")                        # off, but the controller's own stop had no driver to ask
        self.assertEqual((self.r.chip.events, self.loads()), (["off by module"] * 2, 0))
        self.switch("remove", says="removed; charging is off")
        self.assertEqual(list(UNITS.glob(self.pre + "*")), [])
        self.nothing_forbidden()

    def test_stop_while_loading_is_no_fault(self):
        self.place("install")
        self.r.own("off").unlink()
        self.r.chip.refuse = True                                               # stays in its waiting loop
        text = (self.sbin / "river-charge-driver").read_text()
        (self.sbin / "river-charge-driver").write_text(text.replace("[ $n -ge 20 ]", "[ $n -ge 2000 ]"))
        self.ctl("start", "--no-block", "river-charge.service")
        self.assertTrue(self.r.wait(lambda: self.loads() == 1 and self.r.own("loading").exists()))
        self.ctl("stop", "river-charge.service", "river-charge-guard.service", "river-charge-driver.service")
        self.assertIn("loading the driver was cut short; charging off, driver out", self.journal())
        self.assertFalse(self.r.ctrl("fault").exists() or self.r.own("loading").exists() or (self.r.root / "sys/module/qcom_smbx").exists(), self.journal())
        self.r.chip.refuse = False                                              # the next start of the phone
        self.ctl("start", "river-charge.service"); self.charges()

    def test_loading_that_hangs_is_a_fault(self):
        unit = self.r.staged / "river-charge-driver.service"
        unit.write_text(unit.read_text().replace("TimeoutStartSec=300", "TimeoutStartSec=2"))
        self.r.edit("river-charge-driver", [(r"\[ \$n -ge 20 \]", "[ $n -ge 2000 ]")])
        self.r.sums()
        self.r.chip.refuse = True
        self.place("install")
        self.switch("on", rc=1, says="it did not start")
        self.assertIn("took too long", self.r.ctrl("fault").read_text())
        self.assertEqual((self.loads(), (self.r.root / "sys/module/qcom_smbx").exists()), (1, False))

    def test_whole_trial_in_busybox(self):
        self.shell = ["busybox", "ash"]
        self.r.busybox()
        self.test_whole_trial_and_remove()

    def test_trial_fails_and_still_ends_off(self):
        self.r.chip.ua = 40_000                 # a weak port
        p, q = self.trial()
        self.assertEqual(p.returncode, 1)
        self.assertIn("TRIAL FAILED: too little current", p.stdout)
        self.assertIn("charge enable off at the end", q.stdout)
        self.assertEqual((self.r.chip.regs[0x1042], self.loads()), (0, 1))
        self.assertTrue(self.r.own("off").exists() and not (self.r.root / "sys/module/qcom_smbx").exists())

    def test_shutdown_order_and_the_next_start(self):
        """A shutdown stops all units in one go: the controller ends the charge, only then the driver goes."""
        text = (self.r.staged / "river-charge-off").read_text()     # slow, so that the order is not right by luck
        (self.r.staged / "river-charge-off").write_text(text.replace("\nn=0\n", "\nn=0; sleep 1\n", 1))
        self.r.sums()
        self.place("install")
        self.assertEqual(len((self.r.root / "enabled").read_text().split()), 4)
        self.on(); self.charges()
        self.ctl("stop", "river-charge-driver.service", "river-charge-guard.service", "river-charge.service")
        text = self.journal()
        self.assertLess(text.index("charging off: the program ends"), text.index("charging off verified"))
        self.assertLess(text.index("charging off verified"), text.index("driver unloaded, charging off, settings as before"))
        self.assertEqual(self.r.chip.events[-2:], ["off by zero", "unload"])
        self.assertFalse(self.r.own("loaded").exists() or self.r.ctrl("session").exists() or self.r.ctrl("fault").exists())
        self.ctl("start", "river-charge.service")       # what multi-user.target does
        self.assertEqual((self.active("river-charge"), self.loads()), ("active", 2))
        self.charges()

    def test_off_holds_over_a_restart(self):
        self.place("install"); self.on(); self.charges()
        self.switch("off", says="it stays off over restarts")
        self.assertEqual(self.r.chip.regs[0x1042], 0)
        for _ in range(2):
            self.ctl("start", "river-charge-driver.service", "river-charge.service")
            self.assertEqual((self.active("river-charge"), self.active("river-charge-guard"), self.loads()), ("inactive", "inactive", 1))
            self.ctl("stop", "river-charge-driver.service")
        self.switch("status", says="SWITCHED OFF")
        self.on(); self.charges()
        self.assertEqual(self.loads(), 2)

    def test_start_after_a_crash_while_charging(self):
        self.place("install")
        self.r.own("off").unlink()
        self.r.ctrl("").mkdir(exist_ok=True)
        self.r.ctrl("session").write_text("charging\n")
        self.r.own("loaded").write_text("0\n")
        self.ctl("start", "river-charge.service")
        self.assertTrue(self.r.wait(lambda: self.r.ctrl("fault").exists()), self.journal())
        time.sleep(1.5)
        self.assertEqual((self.loads(), self.active("river-charge")), (0, "active"))
        self.switch("on", rc=1, says="NOT switched on, a fault stands: the last charge did not end in an orderly way")
        self.sh(self.sbin / "river-charge", "faults", "clear")
        self.on(); self.charges()

    def test_warm_board_pauses(self):
        self.place(); self.on(); self.charges()
        self.r.chip.zone("chg-thermal", 45000)
        self.assertTrue(self.r.wait(lambda: self.r.chip.regs[0x1042] == 0))
        self.r.chip.zone("chg-thermal", 35000)
        self.assertIn("pause: chg-thermal at 45.0 C", self.journal())
        self.charges()
        self.assertEqual((self.active("river-charge-guard"), self.r.ctrl("fault").exists(), self.loads()), ("active", False, 1))

    def test_warm_board_for_long_tries_again_and_again(self):
        """Off within two looks each time, a wait in between, never a fault, and it charges by itself once the board is cool."""
        self.place(); self.on(); self.charges()
        self.r.chip.zone("chg-thermal", 45000)
        self.assertTrue(self.r.wait(lambda: self.journal().count("pause: chg-thermal at 45.0 C") >= 5, 90), self.journal())
        self.assertNotIn("interruptions within", self.journal())
        self.assertIn("next try in", self.journal())
        self.r.chip.zone("chg-thermal", 35000)
        time.sleep(1)
        self.charges()
        self.assertFalse(self.r.ctrl("fault").exists())

    def test_the_switch_between_92_and_75(self):
        self.place("install"); self.switch("limit", says="92")
        self.on(); self.charges()
        self.assertEqual(self.r.chip.regs[0x1070], 0x49)
        self.switch("limit", "80", rc=2, says="75 or 92")
        self.assertEqual(self.r.chip.regs[0x1070], 0x49)
        self.switch("limit", "75", says="charges up to about 75 %")
        self.charges()
        self.assertEqual((self.r.chip.regs[0x1070], self.active("river-charge"), self.r.ctrl("fault").exists()), (0x3C, "active", False), self.journal())
        self.switch("off")
        self.switch("limit", "92", says="charges up to about 92 %")      # switched off stays off
        time.sleep(1)
        self.assertEqual((self.active("river-charge"), self.r.chip.regs[0x1042], (self.r.root / "sys/module/qcom_smbx").exists()), ("inactive", 0, False))
        self.on(); self.charges()
        self.assertEqual(self.r.chip.regs[0x1070], 0x49)

    def test_the_limit_switches_nothing_on(self):
        """After "river-charge stop", with a fault, and while the driver is being loaded."""
        self.place("install"); self.on(); self.charges()
        self.r.ctrl("stopped").write_text("x\n"); self.off_now()
        self.switch("limit", "75", says="not switched on by this")
        time.sleep(2)
        self.assertEqual((self.r.chip.regs[0x1042], self.r.ctrl("stopped").exists(), self.active("river-charge")), (0, True, "inactive"))
        self.on(); self.charges()
        self.assertEqual(self.r.chip.regs[0x1070], 0x3C)
        self.r.ctrl("fault").write_text("made up\n"); self.off_now()
        self.switch("limit", "92", says="not switched on by this")
        time.sleep(1)
        self.assertEqual((self.r.chip.regs[0x1042], self.r.ctrl("fault").exists()), (0, True))

    def test_the_limit_while_the_driver_is_loading(self):
        self.place("install")
        adc = self.r.root / "sys/bus/iio/devices/iio:device1"
        adc.rename(adc.with_name("late"))
        self.r.own("off").unlink()
        t = threading.Thread(target=lambda: self.ctl("start", "river-charge-driver.service"))
        t.start(); time.sleep(0.7)
        self.assertFalse((self.r.root / "sys/module/qcom_smbx").exists())
        self.r.own("limit").write_text("75\n")                  # by hand: the driver step reads it after its wait
        adc.with_name("late").rename(adc)
        t.join()
        self.assertTrue(self.r.wait(lambda: self.r.chip.regs[0x1070] == 0x3C and self.r.chip.kept is not None))
        self.assertFalse(any("float" in c for c in self.r.calls()), self.r.calls())

    def test_a_limit_that_is_not_the_loaded_one(self):
        self.place("install"); self.on(); self.charges()
        self.r.own("limit").write_text("75\n")
        self.off_now()
        self.assertTrue(self.r.wait(self.r.ctrl("fault").exists))
        self.assertIn("the limit is not 92", self.r.ctrl("fault").read_text())

    def tally(self):
        try:
            return dict(w.split("=") for w in self.r.ctrl("count").read_text().split())
        except FileNotFoundError:
            return None

    def off_now(self, seconds=15):
        self.assertTrue(self.r.wait(lambda: self.r.chip.regs[0x1042] == 0, seconds), self.journal())

    def test_count_with_the_real_controller(self):
        """Its own stop closes the count; a cable out and in, a killed guard and a restart of all units do not."""
        self.r.edit("river-charge-guard", [(r"^WRITE_S = 60 ", "WRITE_S = 0.5 ")])
        self.r.sums()
        self.place("install"); self.on(); self.charges()
        self.assertTrue(self.r.wait(lambda: float((self.tally() or {"s": 0})["s"]) >= 2), self.journal())
        self.r.chip.regs[0x1310] = 0
        self.off_now()
        self.assertTrue(self.r.wait(lambda: self.tally()["on"] == "0"))
        self.r.chip.regs[0x1310] = 0x10
        self.charges()
        self.assertGreaterEqual(float(self.tally()["s"]), 2)
        self.ctl("stop", "river-charge-driver.service", "river-charge-guard.service", "river-charge.service")
        self.ctl("start", "river-charge.service"); self.charges()
        self.assertIn("the count goes on", self.journal())
        self.assertGreaterEqual(float(self.tally()["s"]), 2)
        self.assertTrue(self.r.wait(lambda: self.tally()["on"] == "1"))
        self.ctl("kill", "-s", "KILL", "river-charge-guard.service")
        self.off_now()
        self.on(); self.charges()
        self.assertTrue(self.r.wait(lambda: self.tally()["on"] == "1" and float(self.tally()["s"]) >= 200), self.journal())
        self.switch("status", says="the guard's count for this charge")
        self.r.chip.uv, self.r.chip.ua, self.r.chip.state_on = 4_281_000, 117_000, 0x44     # 4.356 V while charging, the current has fallen
        self.off_now()
        self.assertTrue(self.r.wait(lambda: self.tally() is None), self.journal())
        self.assertIn("the controller has ended the charge by itself", self.journal())
        self.r.chip.uv = 3_950_000
        self.charges()
        self.assertTrue(self.r.wait(lambda: self.tally() is not None))
        self.assertLess(float(self.tally()["s"]), 5)
        self.assertFalse(self.r.ctrl("fault").exists())

    def test_strict_limit_ends_charging_until_somebody_looks(self):
        self.r.edit("river-charge-guard", [(r"0x49: Set\(24 \* 3600, 3000,", "0x49: Set(24 * 3600, 0.2,")])
        self.r.sums()
        self.place("install"); self.on(); self.charges()
        self.assertTrue(self.r.wait(lambda: self.active("river-charge") == "inactive"), self.journal())
        self.assertEqual((self.r.chip.regs[0x1042], self.tally()["ended"]), (0, "1"))
        self.assertIn("without the controller's own stop", self.r.ctrl("fault").read_text())
        starts = self.r.chip.events.count("on")
        for word in ("on", "kit-on"):
            self.switch(word, rc=1, says="a fault stands: this charge has had its time")
        self.ctl("stop", "river-charge-driver.service")         # a restart of the phone
        self.ctl("start", "river-charge-driver.service", "river-charge.service")
        time.sleep(3)
        self.assertEqual(self.r.chip.events.count("on"), starts)
        self.sh(self.sbin / "river-charge", "faults", "clear")
        self.on(); self.charges()
        time.sleep(1)
        self.assertEqual((self.r.chip.regs[0x1042], self.tally()["ended"]), (1, "0"), self.journal())

    def test_test_off(self):
        """charging.sh's "off" after a test that did not pass: holds over a restart, "kit-on" undoes it, but not against a person or a fault."""
        self.place("install"); self.on(); self.charges()
        self.switch("test-off", says="it stays off over restarts")
        self.assertEqual((self.r.chip.regs[0x1042], self.r.own("off").read_text(), self.r.ctrl("stopped").exists()), (0, "test\n", False))
        self.assertFalse((self.r.root / "sys/module/qcom_smbx").exists() or self.r.ctrl("fault").exists())
        self.ctl("start", "river-charge-driver.service", "river-charge.service")
        self.assertEqual((self.active("river-charge"), self.loads()), ("inactive", 1))
        self.ctl("stop", "river-charge-driver.service")
        self.r.ctrl("fault").write_text("made up\n")
        self.switch("kit-on", rc=1, says="a fault stands: made up")
        self.r.ctrl("fault").unlink()
        self.switch("kit-on", says="river-charge.service: active"); self.charges()
        self.switch("off")
        self.switch("test-off", says="it stays off over restarts")
        self.assertEqual(self.r.own("off").read_text(), "off\n")
        self.switch("kit-on", rc=1, says="somebody has switched it off")
        self.on()
        self.sh(self.sbin / "river-charge", "stop", says="charging is off")
        self.switch("test-off", says="it stays off over restarts")
        self.switch("kit-on", rc=1, says="somebody has switched it off")

    def test_guard_finds_a_fault(self):
        self.place(); self.on(); self.charges()
        self.r.chip.regs[0x1370] = 0x30
        self.assertTrue(self.r.wait(lambda: self.active("river-charge") == "inactive"), self.journal())
        self.assertEqual((self.r.chip.regs[0x1042], self.active("river-charge-guard")), (0, "failed"))
        self.assertIn("setting 1370", self.r.ctrl("fault").read_text())
        time.sleep(1.5)
        self.assertEqual((self.active("river-charge"), self.loads()), ("inactive", 1))

    def test_hangs(self):
        """systemd ends a hung guard and a hung controller; the made-up driver's own stop comes later."""
        self.r.chip.DEADLINE = 8
        for name in ("river-charge-guard", "river-charge"):
            with self.subTest(name=name):
                if name == "river-charge-guard":
                    self.place()
                self.on(); self.charges()
                os.kill(self.pid(name), signal.SIGSTOP)
                self.assertTrue(self.r.wait(lambda: self.r.chip.regs[0x1042] == 0, 7), self.journal())
                self.assertNotIn("latched", self.r.chip.events)

    def test_driver_refuses_once(self):
        self.r.chip.refuse = True
        self.place()
        self.switch("on", rc=1, says="it did not start")
        self.assertEqual((self.active("river-charge"), self.active("river-charge-driver"), self.loads()), ("inactive", "failed", 1))
        for _ in range(3):                      # other starts, or a restart of the phone
            self.ctl("start", "river-charge.service")
        time.sleep(1.5)
        self.assertEqual(self.loads(), 1)
        self.switch("on", rc=1, says="a fault stands: the driver did not arm")

    def test_driver_stops_for_good(self):
        self.place(); self.on(); self.charges()
        self.r.chip.regs[0x1042] = 0
        self.r.chip.latched, self.r.chip.charging = 1, 0
        self.assertTrue(self.r.wait(lambda: self.r.ctrl("fault").exists()), self.journal())
        time.sleep(3)
        self.assertEqual((self.loads(), self.r.chip.events.count("on")), (1, 1))
        self.sh(self.sbin / "river-charge", "faults", "clear")
        time.sleep(2)
        self.assertEqual((self.loads(), self.r.chip.events.count("on")), (1, 1))     # clearing alone does not load it again
        self.on(); self.charges()
        self.assertEqual(self.loads(), 2)

    def test_off_when_the_driver_does_not_listen(self):
        self.r.chip.stuck = {"zero", "stop"}
        self.place(); self.on(); self.charges()
        out = self.switch("off", rc=1, says="charging is off")
        self.assertEqual(self.r.chip.regs[0x1042], 0, out + self.journal())
        self.assertTrue(self.r.own("off").exists() and self.r.ctrl("fault").exists())
        self.assertIn("rmmod qcom_smbx", self.r.calls())

    def test_off_that_cannot_be_verified_says_so(self):
        self.r.chip.stuck = {"zero", "stop", "rmmod", "module"}
        self.place(); self.on(); self.charges()
        self.switch("off", rc=1, says="COULD NOT VERIFY CHARGING OFF: PULL THE CABLE")
        self.switch("remove", rc=1, says="NOT removed")
        self.assertTrue((self.sbin / "river-charge-driver").exists())

    def test_place_refuses(self):
        r = self.r
        def refused(how, says):
            self.sh("sh", r.staged / "place.sh", how, rc=1, says="REFUSED: " + says)
            self.assertFalse(self.loads())
        (r.root / "sys/module/qcom_smbx").mkdir()
        refused("try", "a charger module is loaded")
        (r.root / "sys/module/qcom_smbx").rmdir()
        time.sleep(0.2)
        r.chip.regs[0x1042] = 1
        time.sleep(0.1)
        refused("install", "charge enable does not read off")
        r.chip.regs[0x1042] = 0
        time.sleep(0.1)
        r.kernel(X12)
        refused("install", "the phone does not run")
        r.kernel(REL)
        with open(r.staged / "river-charge", "a") as f:
            f.write("#\n")
        refused("install", "a copied file is not as recorded")
        r.sums()
        self.place("install")
        refused("try", "it is installed already")


class Text(unittest.TestCase):
    def test_verify(self):
        """systemd-analyze on the units exactly as installed; only the programs are missing on this PC."""
        import shutil, tempfile
        t = Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree, t)
        for f in (*PHONE.glob("*.service"), *(PHONE.parent / "charge").glob("*.service")):
            shutil.copy(f, t)
        for a, b in (("river-charge.conf", "river-charge"), ("river-charge-sleep.conf", "river-charge-sleep")):
            (t / f"{b}.service.d").mkdir()
            shutil.copy(PHONE / a, t / f"{b}.service.d/10-kernels.conf")
        out = subprocess.run(["systemd-analyze", "verify", "--man=no", *map(str, sorted(t.glob("*.service")))], capture_output=True, text=True).stderr
        lines = [x for x in out.splitlines() if str(t) in x or "river-charge" in x]
        self.assertTrue(lines)
        self.assertEqual([x for x in lines if "is not executable: No such file or directory" not in x], [])

    def test_never(self):
        for f in PHONE.iterdir():
            text = f.read_text()
            for word in ("set_active", "0x4809", "usb_in", "modprobe", "in_voltage", "persist", "modemst", "rm -r", "gmtime"):
                self.assertNotIn(word, text, f.name)
        load = [x.strip() for x in (PHONE / "river-charge-driver").read_text().splitlines() if "insmod" in x]
        self.assertEqual(load, ['timeout 20 insmod "$off_ko" || say "the switch-off module failed"', 'timeout 30 insmod "$KO" river_arm=1 river_hw_deadman=1 $FLOAT_MV'])
        for name in ("river-charge-guard", "river-charge-driver", "river-charging"):       # only the controller confirms
            self.assertNotRegex((PHONE / name).read_text(), r'echo 1|b"1"')
        for name in ("river-charge-driver.service", "river-charge-guard.service", "river-charge-check.service"):
            self.assertIn("\nRestart=no\n", (PHONE / name).read_text())


if __name__ == "__main__":
    unittest.main()
