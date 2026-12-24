#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The phone's side of build/lowbatt-install: install, remove and the trial, whole, with the real guard, in BusyBox."""
import re
import subprocess
import unittest

from rig import REPO, Phone, sandbox

GUARD = "usr/local/sbin/river-lowbatt"


class Install(unittest.TestCase):
    def test_in_and_out(self):
        for charging in (0, 1):
            p = Phone(self, enable=charging)
            before, pid = p.tree(), p.w["pid"]
            self.assertEqual(p.sh("job", "install"), 0, p.out)
            log = p.text("run/river-lowbatt-job.log")
            self.assertRegex(log, r"first check: ok: V_est=\d+ .* USB=in threshold=3750000 dry=0")
            self.assertRegex(log, r" INSTALLED; the charging was not touched")
            self.assertTrue(log.endswith(" JOB END 0\n"), log)
            for name, path, mode in (("river-lowbatt", GUARD, 0o755), ("river-lowbatt.conf", "etc/river-lowbatt.conf", 0o644),
                                     ("suspend-resumed.conf", "etc/systemd/system/systemd-suspend.service.d/suspend-resumed.conf", 0o644),
                                     *((u, "etc/systemd/system/" + u, 0o644) for u in ("river-lowbatt.service", "river-lowbatt-sleep.service", "river-lowbatt.timer"))):
                self.assertEqual((p.root / path).read_text(), (p.staged / name).read_text())
                self.assertEqual((p.root / path).stat().st_mode & 0o777, mode, path)
            self.assertTrue((p.root / "etc/systemd/system/timers.target.wants/river-lowbatt.timer").is_symlink())
            self.assertEqual((p.w["pid"], p.w["sleeps"], p.w["broken"], p.w["enable"]), (pid, 0, 0, 1))
            self.assertEqual(p.sh("install"), 0, p.out)                 # once more over itself
            self.assertEqual(p.sh("job", "remove"), 0, p.out)
            self.assertIn(" REMOVED, nothing left\n", p.text("run/river-lowbatt-job.log"))
            self.assertEqual((p.tree(), p.w["timers"], p.w["hooks"], p.w["pid"]), (before, {}, [], pid))
            self.assertEqual(p.sh("remove"), 0, p.out)                  # nothing there is no error

    def test_the_threshold(self):
        """Above 20 % on the ATL table from 0 to 50 C, and the guard takes it."""
        uv = int(re.search(r"(?m)^LOWBATT_UV=(\d+)$", (Phone(self).staged / "river-lowbatt.conf").read_text())[1])
        table = (REPO / "devices/river/fixes/dt/river-battery-jg30-atl-ocv.dtsi").read_text()
        for n in range(1, 6):
            body = re.search(rf"ocv-capacity-table-{n} = (.*?);", table, re.S)[1]
            self.assertGreater(uv, {int(b): int(a) for a, b in re.findall(r"<(\d+) (\d+)>", body)}[20])
        self.assertLessEqual(uv, 3_760_000)

    def test_refusals(self):
        for change, says in ((dict(kernel="7.1.3-riverX12-g91c551eeacd7"), "does not run"), (dict(t=80.0), "up for less"), (dict(plugged=0), "no USB power"),
                             (dict(uv=3_799_000), "needs 3.80 V"), (dict(uv=3_799_000, enable=1), "needs 3.80 V"), (dict(temp=430), "above 42 C")):
            p = Phone(self, **change)
            before = p.tree()
            self.assertEqual(p.sh("install"), 1, says)
            self.assertIn("REFUSED: ", p.out); self.assertIn(says, p.out)
            self.assertEqual(p.tree(), before)
        for path, text, says in (("var/lib/river-charge/fault", "made up\n", "fault stands: made up"), ("run/river-lowbatt.hold", "a test\n", "standing down: hold file: a test"),
                                 ("run/river-lowbatt-try/x", "", "a trial runs"), ("tmp/river-lowbatt-install/river-lowbatt.timer", "x", "not as recorded")):
            p = Phone(self)
            (p.root / path).parent.mkdir(exist_ok=True); (p.root / path).write_text(text)
            before = p.tree()
            self.assertEqual(p.sh("install"), 1, says)
            self.assertIn(says, p.out)
            self.assertEqual(p.tree(), before)

    def test_a_step_fails(self):
        """Then nothing stays."""
        for change, says in ((dict(no_reload=1), "does not take the lines"), (dict(no_guard_log=1), "no first check"), (dict(unplug_at=1050.0), "no first check in the log: ok: V_est=")):
            p = Phone(self, **change)
            before = p.tree()
            self.assertEqual(p.sh("install"), 1)
            self.assertIn("FAILED: ", p.out); self.assertIn(says, p.out); self.assertIn("REMOVED", p.out)
            self.assertEqual((p.tree(), p.w["timers"]), (before, {}))
        p = Phone(self, fault_at=1060.0)            # not the guard's doing, but it must be said
        self.assertEqual(p.sh("install"), 1)
        self.assertIn("INSTALLED, BUT the charging is not as before", p.out)


class Guard(unittest.TestCase):
    """The installed guard with this kit's limit."""
    def test_low(self):
        for plugged, off in ((1, False), (0, True)):
            p = Phone(self)
            self.assertEqual(p.sh("install"), 0, p.out)
            p.set(uv=3_600_000, plugged=plugged, ctl=0, enable=0)
            p.tool("nap", "1900")
            self.assertEqual("poweroff" in p.text("calls"), off, p.text("journal"))
            self.assertIn("LOW" if off else "low, USB present", p.text("journal"))


class Tried(unittest.TestCase):
    def installed(self, **values):
        p = Phone(self)
        self.assertEqual(p.sh("install"), 0, p.out)
        p.set(**values)
        return p

    def log(self, p):
        return p.text("run/river-lowbatt-trial.log")

    def back(self, p, charges=True):
        """However it ended: awake, the normal timer, nothing of the trial left, never a power-off, the controller on."""
        w = p.w
        log = self.log(p)
        self.assertRegex(log, r" TRIAL END\n$")
        self.assertEqual((w["stuck"], w["pending"], list(w["timers"]), w["units"]["river-lowbatt.timer"]["inactive"]), (0, 0, ["river-lowbatt.timer"], 1800), log)
        self.assertEqual([f for f in p.tree() if f.startswith("run/") and ("lowbatt-" in f or "timer.d" in f) or f.endswith("lowbatt.conf") and f.startswith("run")], [])
        self.assertIn("river-lowbatt-awake.service", w["active"])
        self.assertFalse((p.root / "run/river-lowbatt.hold").exists())       # the guard works again
        self.assertEqual("river-charge.service" in w["active"], charges)
        self.assertNotIn("poweroff", p.text("calls"))


class Trial(Tried):
    def test_passes(self):
        for charging, early in ((0, 0), (1, 0), (0, 1)):
            p = self.installed(enable=charging, early_poll=early)
            t0 = p.w["t"]
            self.assertEqual(p.sh("begin"), 0, p.out)
            self.assertEqual(p.out, "STARTED\n")
            log = self.log(p)
            self.assertRegex(log, r"PASS sleep: [3-5] sleeps, [2-5] times asleep again by the guard")
            self.assertRegex(log, r"PASS check during the charge: stay awake: sleep is inhibited\n")
            self.assertIn(" TRIAL PASSED\n", log)
            self.back(p)
            self.assertEqual((p.w["enable"], p.w["broken"]), (1, 0))       # still charging, never cut off by a sleep
            self.assertLess(p.w["t"] - t0, 600)
            self.assertEqual(p.sh("begin"), 0, p.out)                      # and again, while the first one still keeps it awake
            self.assertIn(" TRIAL PASSED\n", self.log(p))
            self.assertEqual(p.sh("remove"), 0, p.out)

    def test_refusals(self):
        for change, says in ((dict(uv=3_890_000), "needs 3.90 V"), (dict(uv=3_890_000, enable=1), "needs 3.90 V"), (dict(plugged=0), "no USB power")):
            p = self.installed(**change)
            self.assertEqual(p.sh("begin"), 1)
            self.assertIn("REFUSED: ", p.out); self.assertIn(says, p.out)
            self.assertEqual(p.w["sleeps"], 0)
        p = Phone(self)
        self.assertEqual(p.sh("begin"), 1); self.assertIn("not installed", p.out)
        p = self.installed()
        (p.root / GUARD).write_text("x"); self.assertEqual(p.sh("begin"), 1); self.assertIn("not these files", p.out)
        p = self.installed()
        (p.root / "var/lib/river-charging/off").touch(); self.assertEqual(p.sh("begin"), 1); self.assertIn("does not run: sudo river-charging on", p.out)

    def test_failures_end_well(self):
        for change, says in ((dict(refuse=1), "the phone may not sleep"), (dict(foreign_blocker=1), "the phone may not sleep: somebody sleep"),
                             (dict(key_at_wake=1), "asleep 1 times, the guard's last word: "), (dict(never_charges=1), "no charge within 4 min"),
                             (dict(no_blocker=1), "no check of the guard during the charge"), (dict(check_cuts=1), "the check ended the charge")):
            with self.subTest(change=change):
                p = self.installed(**change)
                p.sh("begin")
                self.assertRegex(self.log(p), f"TRIAL FAILED: .*({says})")
                self.back(p)

    def test_charge_enable_stuck(self):
        p = self.installed(stuck_on=1, enable=1)
        p.sh("begin")
        self.assertIn("TRIAL FAILED: charge enable does not read off: PULL THE CABLE", self.log(p))
        self.assertEqual(p.w["sleeps"], 0)
        self.back(p)

    def test_the_second_timer(self):
        """The guard's own alarm is lost once the phone sleeps: the other timer wakes it and ends the trial."""
        p = self.installed(guard_sleeps_on=1)
        t0 = p.w["t"]
        p.sh("begin")
        self.assertIn("TRIAL FAILED: ", self.log(p))
        self.assertLess(p.w["t"] - t0, 13 * 60)
        p.set(guard_sleeps_on=0)
        self.back(p)

    def test_an_end_that_fails_is_tried_again(self):
        p = self.installed()
        text = (p.staged / "lowbatt-phone.sh").read_text()
        # the first daemon-reload of "end" fails
        (p.staged / "lowbatt-phone.sh").write_text(text.replace("\tbad=\n", "\tbad=\n\t[ -e \"$S/once\" ] || { : > \"$S/once\"; bad=\"made up\"; }\n").replace("|| bad=\"daemon-reload\"", "|| bad=daemon-reload"))
        p.sh("begin")
        self.assertIn("NOT CLEAN, again within a minute: made up", self.log(p))
        self.assertNotIn("TRIAL END", self.log(p))
        p.tool("nap", "700")
        self.back(p)

    def test_switched_off_meanwhile(self):
        p = self.installed()
        p.set(off_at=p.w["t"] + 400)
        p.sh("begin")
        self.assertIn("somebody has switched charging off meanwhile: left so", self.log(p))
        self.back(p, charges=False)
        self.assertEqual(p.w["enable"], 0)

    def test_a_fault_meanwhile(self):
        p = self.installed()
        p.set(fault_at=p.w["t"] + 400)
        p.sh("begin")
        self.assertIn("TRIAL FAILED: a charging fault: made up", self.log(p))
        self.back(p)

    def test_cable_out(self):
        """High battery: no power-off, back to sleep as in daily use, and the trial fails."""
        p = self.installed()
        p.set(unplug_at=p.w["t"] + 100)
        p.sh("begin")
        self.assertIn("TRIAL FAILED: ", self.log(p))
        self.back(p)

    def test_removed_in_the_middle(self):
        p = self.installed()
        go = subprocess.Popen(["busybox", "ash", str(p.staged / "lowbatt-phone.sh"), "begin"], env=p.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        while p.w["sleeps"] < 1:
            self.assertIsNone(go.poll())
        self.assertEqual(p.sh("remove"), 0, p.out)
        self.assertNotIn("river-lowbatt-trial.service", p.w["active"])
        go.wait(60)
        self.assertIn("TRIAL FAILED: ended from outside", self.log(p) + p.out + p.text("run/river-lowbatt-job.log"))
        self.assertEqual([f for f in p.tree() if "lowbatt" in f], [])
        self.assertIn("river-charge.service", p.w["active"])


class More(Tried):
    def test_full_enough(self):
        """After a finished charge none is due: the sleeps count, the controller must decide anew, and the log says what was not shown."""
        p = self.installed(uv=4_098_000, enable=0, ctl=1.0)
        self.assertEqual(p.sh("begin"), 0, p.out)
        log = self.log(p)
        self.assertRegex(log, r"PASS sleep: [3-5] sleeps(.*\n)*.*PASS charge: none is due(.*\n)*.*NOT SHOWN: a check during a charge\n.* TRIAL PASSED\n")
        self.back(p)
        self.assertEqual(p.w["enable"], 0)
        for change, says in ((dict(never_charges=1), "no charge within 4 min"), (dict(fault_at=1500.0), "a charging fault: made up")):
            p = self.installed(uv=4_098_000, enable=0, ctl=1.0, **change)      # its last word before the trial was "hold"
            p.sh("begin")
            self.assertIn("TRIAL FAILED: " + says, self.log(p))
            self.back(p)

    def test_a_sleep_is_aborted(self):
        p = self.installed(sleep_aborts=1)
        p.sh("begin")
        self.assertRegex(self.log(p), r"no sleep 15 s after the order: once more\n(.*\n)*.* TRIAL PASSED\n")
        self.back(p)
        p = self.installed(sleep_aborts=9)
        p.sh("begin")
        self.assertIn("TRIAL FAILED: asleep 0 times", self.log(p))
        self.back(p)

    def test_no_copy(self):
        """Half a copy in /run does not block the next command."""
        p = self.installed()
        before = p.tree()
        (p.staged / "x").mkdir()
        self.assertEqual(p.sh("begin"), 1)
        self.assertIn("REFUSED: cannot copy to /run", p.out)
        (p.staged / "x").rmdir()
        self.assertEqual((p.tree(), p.w["sleeps"]), (before, 0))
        self.assertEqual(p.sh("look", "trial"), 0); self.assertEqual(p.out, "")


if __name__ == "__main__":
    sandbox.enter()
    unittest.main()
