#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""river-charge-driver alone, in dash and BusyBox ash, on a made-up phone: every reason not to load, crashes, the way out."""
import shutil
import subprocess
import threading
import time
import unittest

from rig import OK, X12, X15, Rig

SHELLS = [s for s in (["dash"], ["busybox", "ash"]) if shutil.which(s[0])]


class Driver(unittest.TestCase):
    def each(self):
        for shell in SHELLS:
            with self.subTest(shell=shell[0]):
                r = Rig(self)
                (r.root / "x/sbin").mkdir(parents=True)
                (r.root / "x/lib/river-charge").mkdir(parents=True)
                self.prog = shutil.copy(r.staged / "river-charge-driver", r.root / "x/sbin")
                with open(self.prog, "w") as f:
                    f.write(r.full_paths(r.staged.joinpath("river-charge-driver").read_text()))
                for f in ("qcom_smbx-float.ko", "river_pmi632_off.ko", "river_pmi632_off-x15.ko", "river_pmi632_off-x12.ko"):
                    shutil.copy(r.staged / f, r.root / "x/lib/river-charge")
                for d in (r.own(""), r.ctrl("")):
                    d.mkdir(parents=True)
                self.shell = shell
                yield r

    def do(self, r, word, rc=0, says="", **env):
        p = subprocess.run([*self.shell, self.prog, word], env={**r.env, **env}, capture_output=True, text=True, timeout=60)
        self.assertEqual(p.returncode, rc, p.stdout + p.stderr)
        self.assertIn(says, p.stdout, p.stderr)
        self.assertFalse([c for c in r.calls() if "FORBIDDEN" in c])
        return p.stdout

    def loads(self, r):
        return sum("qcom_smbx" in c for c in r.calls() if c.startswith("insmod"))

    def test_load_and_unload(self):
        for r in self.each():
            out = self.do(r, "load", says="driver loaded and armed, charging off")
            self.assertIn("charger at the start: 1042: 00 ", out)
            call, = [c for c in r.calls() if c.startswith("insmod")]
            self.assertTrue(call.rstrip().endswith("qcom_smbx.ko river_arm=1 river_hw_deadman=1"), call)
            self.assertEqual(r.own("loaded").read_text(), "0\n")
            self.assertFalse(r.own("loading").exists() or r.ctrl("fault").exists())
            self.do(r, "load", rc=1, says="loaded already")
            self.do(r, "unload", says="driver unloaded, charging off, settings as before")
            self.assertFalse(r.own("loaded").exists() or r.chip.sup.exists())
            self.do(r, "unload", says="no driver to unload")
            self.do(r, "load", says="loaded and armed")
            self.assertEqual(r.chip.loads, 2)

    def test_92_percent(self):
        """The other driver, with the voltage, and only on riverX18 with the word 92 on disk."""
        for r in self.each():
            r.own("limit").write_text("92\n")
            out = self.do(r, "load", says="driver loaded and armed, charging off")
            self.assertIn("charges up to about 92 %", out)
            call, = [c for c in r.calls() if c.startswith("insmod")]
            self.assertTrue(call.endswith("qcom_smbx-float.ko river_arm=1 river_hw_deadman=1 river_float_mv=4330"), call)
            self.assertEqual(r.chip.regs[0x1070], 0x49)
            self.do(r, "unload", says="driver unloaded, charging off, settings as before")
            self.assertEqual(r.chip.regs[0x1070], 0x3C)

    def test_everything_else_is_75_percent(self):
        for word, kernel in ((None, None), ("75", None), ("100", None), ("", None), ("92", X15)):
            for r in self.each():
                if word is not None:
                    r.own("limit").write_text(word + "\n")
                if kernel:
                    (r.root / "proc/sys/kernel/osrelease").write_text(kernel + "\n")
                self.assertIn("charges up to about 75 %", self.do(r, "load", says="driver loaded and armed"))
                call, = [c for c in r.calls() if c.startswith("insmod")]
                self.assertTrue(call.rstrip().endswith("/qcom_smbx.ko river_arm=1 river_hw_deadman=1"), call)
                self.assertEqual(r.chip.regs[0x1070], 0x3C)

    def test_another_voltage_than_asked_for(self):
        for word, fv in (("92", 0x3C), ("92", 0x50), ("75", 0x49)):
            for r in self.each():
                r.own("limit").write_text(word + "\n")
                r.chip.fv = fv
                self.do(r, "load", rc=1, says=f"the voltage setting reads {fv:02x} after loading the driver")
                self.assertTrue(r.ctrl("fault").exists())
                self.assertFalse((r.root / "sys/module/qcom_smbx").exists())

    def test_the_other_driver_is_the_recorded_one(self):
        for r in self.each():
            r.own("limit").write_text("92\n")
            (r.root / "x/lib/river-charge/qcom_smbx-float.ko").write_text("other\n")
            self.do(r, "load", rc=1, says="the driver is missing or not the recorded one")
            self.assertEqual(self.loads(r), 0)

    def test_voltage_left_by_an_unclean_end(self):
        for r in self.each():
            r.chip.regs[0x1070] = 0x49
            r.chip.show()
            self.do(r, "check", says="the higher voltage was left in the chip")

    def test_reasons_not_to_load(self):
        for name, file in (("off", "own"), ("stopped", "ctrl"), ("fault", "ctrl"), ("session", "ctrl")):
            for r in self.each():
                getattr(r, file)(name).write_text("x\n")
                self.do(r, "load", says="driver not loaded: ")
                self.assertEqual(self.loads(r), 0, name)
                self.do(r, "unload")
                self.assertTrue(getattr(r, file)(name).exists(), name)

    def test_refusals(self):
        def change(path, text):
            return lambda r: (r.root / path).write_text(text)
        for name, spoil in (("kernel", change("proc/sys/kernel/osrelease", "7.1.3-riverX12-g91c551eeacd7\n")),
                            ("panic_on_oops", change("proc/sys/kernel/panic_on_oops", "0\n")),
                            ("not the recorded one", change("usr/lib/modules/7.1.3-riverX18/kernel/drivers/power/supply/qcom_smbx.ko", "x")),
                            ("cannot write to the disk", lambda r: r.own("").chmod(0o555)),
                            ):
            for r in self.each():
                spoil(r)
                self.addCleanup(r.own("").chmod, 0o755)
                self.do(r, "load", rc=1, says="NOT LOADED")
                self.assertEqual(self.loads(r), 0, name)

    def test_crash_while_loading_is_not_repeated(self):
        for r in self.each():
            r.own("loading").write_text("x\n")
            self.do(r, "load", says="went down while the driver was being loaded")
            self.do(r, "load", says="a fault stands")
            self.assertEqual(self.loads(r), 0)
            r.ctrl("fault").unlink()                # river-charge faults clear
            self.do(r, "load", says="loaded and armed")

    def test_unclean_ends_in_a_row(self):
        for r in self.each():
            for n, loaded in ((1, True), (2, True), (3, False), (4, False)):
                r.own("loaded").write_text(f"{n - 1}\n") if n < 4 else None
                out = self.do(r, "load")
                self.assertEqual("loaded and armed" in out, loaded, out)
                if loaded:
                    self.assertEqual(r.own("loaded").read_text(), f"{n}\n")
                    (r.root / "sys/module/qcom_smbx").rmdir()       # the phone goes down
                    self.assertTrue(r.wait(lambda: r.chip.kept is None))
            self.assertIn("3 starts in a row", r.ctrl("fault").read_text())
        for r in self.each():
            r.own("loaded").write_text("rubbish\n")
            self.do(r, "load", says="in a row")
            self.assertEqual(self.loads(r), 0)

    def test_clean_end_resets_the_count(self):
        for r in self.each():
            r.own("loaded").write_text("1\n")
            self.do(r, "load", says="2 in a row")
            self.do(r, "unload")
            self.do(r, "load")
            self.assertEqual(r.own("loaded").read_text(), "0\n")

    def test_charge_enable_on_at_the_start(self):
        for r in self.each():
            r.chip.regs[0x1042] = 1
            time.sleep(0.1)
            r.own("off").write_text("off\n")        # also when switched off
            self.do(r, "load", says="charging off verified: the switch-off module")
            self.assertEqual((self.loads(r), r.chip.regs[0x1042]), (0, 0))
            self.assertIn("was on at the start", r.ctrl("fault").read_text())
        for r in self.each():
            r.chip.stuck.add("module")
            r.chip.regs[0x1042] = 1
            time.sleep(0.1)
            self.do(r, "load", rc=1, says="PULL THE CABLE")
            self.assertEqual(self.loads(r), 0)

    def test_driver_refuses(self):
        for r in self.each():
            r.chip.refuse = True
            self.do(r, "load", rc=1, says="did not arm: qcom-smbx-charger charger@1000: made up reason")
            self.assertFalse((r.root / "sys/module/qcom_smbx").exists() or r.own("loading").exists())
            self.do(r, "load", says="a fault stands")
            self.assertEqual(self.loads(r), 1)
        for r in self.each():
            (r.root / "insmod-fails").touch()
            self.do(r, "load", rc=1, says="did not arm")
        for r in self.each():
            r.chip.state = OK.replace("20000", "60000")
            self.do(r, "load", rc=1, says="unexpected state")
            self.assertFalse((r.root / "sys/module/qcom_smbx").exists())

    def test_start_cut_short(self):
        """systemd ends a start and runs "unload": because it took too long, or because of a restart or "off" meanwhile."""
        for result, says, fault in (("timeout", "FAULT: loading the driver took too long", True), ("signal", "was cut short; charging off, driver out", False),
                                    ("success", "was cut short; charging off, driver out", False)):
            for r in self.each():
                self.do(r, "load")
                r.own("loading").write_text("x\n")
                self.do(r, "unload", says=says, SERVICE_RESULT=result)
                self.assertFalse(r.own("loading").exists() or r.own("loaded").exists())
                self.assertEqual(r.ctrl("fault").exists(), fault)
        for r in self.each():               # driver out, but something was not in order: still a fault
            self.do(r, "load")
            r.own("loading").write_text("x\n")
            (r.root / "rmmod-fails").touch()
            self.do(r, "unload", rc=1, says="could not be unloaded", SERVICE_RESULT="signal")
            self.assertTrue(r.own("loading").exists() and r.ctrl("fault").exists())

    def test_late_parts(self):
        """The ADC driver and the gauge are modules that udev loads."""
        for late in ("sys/bus/iio/devices/iio:device1/name", "sys/class/power_supply/qcom-qg"):
            for r in self.each():
                r.chip.end()
                path, away = r.root / late, r.root / "away"
                path.rename(away)
                self.do(r, "load", rc=1, says="NOT LOADED: the ADC or the battery gauge did not come within 60 s")
                self.assertEqual(self.loads(r), 0)
                self.assertFalse(r.ctrl("fault").exists() or r.own("loading").exists())      # nothing was tried: no fault
        for r in self.each():
            name = r.root / "sys/bus/iio/devices/iio:device1/name"
            text = name.read_text()
            name.unlink()
            t = threading.Timer(0.5, name.write_text, [text])
            t.start()
            out = self.do(r, "load", says="s for the ADC and the battery gauge")
            self.assertRegex(out, r"driver loaded and armed, charging off, \d+ s after the start of the phone")

    def test_check_on_other_kernels(self):
        for r in self.each():
            r.kernel(X12)
            self.do(r, "check", says="charge enable is off; no automatic charge on 7.1.3-riverX12")
            self.assertEqual((r.calls(), r.ctrl("fault").exists()), ([], False))
            r.chip.regs[0x1042] = 1                 # a charge outlived a hard reset
            time.sleep(0.1)
            self.do(r, "check", says="charging off verified: the switch-off module")
            self.assertEqual((self.loads(r), r.chip.regs[0x1042], r.chip.events), (0, 0, ["off by module"]))
            self.assertIn("was on at the start", r.ctrl("fault").read_text())
            r.kernel("7.1.3-riverX18")
            self.do(r, "load", says="a fault stands")
        for r in self.each():
            r.kernel(X12)
            r.own("").chmod(0o555)                  # a full or read-only disk does not keep it from switching off
            r.ctrl("").chmod(0o555)
            self.addCleanup(r.own("").chmod, 0o755)
            self.addCleanup(r.ctrl("").chmod, 0o755)
            r.chip.regs[0x1042] = 1
            time.sleep(0.1)
            self.do(r, "check", says="the fault could not be written to disk")
            self.assertEqual(r.chip.regs[0x1042], 0)
        for r in self.each():                       # Nura's own kernel: no module fits
            r.kernel("7.1.3")
            r.chip.regs[0x1042] = 1
            time.sleep(0.1)
            out = self.do(r, "check", rc=1, says="no switch-off module for 7.1.3")
            self.assertIn("PULL THE CABLE", out)
            self.assertEqual(r.calls(), [])
            self.assertIn("PULL THE CABLE", r.ctrl("fault").read_text())
        for r in self.each():
            r.chip.end()
            r.chip.map.unlink()
            self.do(r, "check", rc=1, says="NOT CHECKED: ")

    def test_the_way_back_riverX15(self):
        """The same installation on riverX15: its own driver, its own switch-off module, never those of riverX18."""
        for r in self.each():
            r.kernel(X15)
            self.do(r, "load", says="driver loaded and armed")
            self.assertIn(f"/{X15}/", r.calls()[0])
            self.do(r, "unload", says="settings as before")
        for r in self.each():
            r.kernel(X15)
            r.chip.regs[0x1042] = 1
            time.sleep(0.1)
            self.do(r, "load", says="charging off verified: the switch-off module")
            self.assertIn("off-x15.ko", r.calls()[0])
            self.assertEqual((r.chip.regs[0x1042], [x for x in r.calls() if "FORBIDDEN" in x]), (0, []))
        for r in self.each():
            r.kernel(X15)
            (r.root / f"usr/lib/modules/{X15}/kernel/drivers/power/supply/qcom_smbx.ko").write_text("x")
            self.do(r, "load", rc=1, says="not the recorded one")
            self.assertEqual(self.loads(r), 0)

    def test_registers_unreadable(self):
        for r in self.each():
            r.chip.end()
            r.chip.map.unlink()
            self.do(r, "load", rc=1, says="cannot be read")
            self.assertEqual(self.loads(r), 0)

    def test_unload_problems(self):
        for r in self.each():
            r.chip.spoil = {0x1370: 0x30}
            self.do(r, "load")
            self.do(r, "unload", says="settings differ")
        for r in self.each():
            self.do(r, "load")
            (r.root / "rmmod-fails").touch()
            self.do(r, "unload", rc=1, says="could not be unloaded")
            self.assertEqual(r.own("loaded").read_text(), "0\n")

    def charging(self, r):
        self.do(r, "load")
        r.chip.asked("1")
        self.assertTrue(r.wait(lambda: r.chip.map.read_bytes()[9 * 0x1042:][:9] == b"1042: 01\n"))

    def test_unload_ends_a_charge(self):
        for r in self.each():
            self.charging(r)
            self.do(r, "unload", says="settings as before")
            self.assertEqual(r.chip.events[-2:], ["off by zero", "unload"])

    def test_way_out(self):
        for stuck, says in ((set(), "0 to the driver"), ({"zero"}, "the driver's own stop"), ({"zero", "stop"}, "driver unloaded"),
                            ({"zero", "stop", "rmmod"}, "the switch-off module"), ({"zero", "stop", "rmmod", "module"}, None)):
            for r in self.each():
                r.chip.stuck = stuck
                r.chip.DEADLINE = 0.7
                self.charging(r)
                self.do(r, "out", rc=0 if says else 1, says=f"charging off verified: {says}" if says else "COULD NOT VERIFY CHARGING OFF: PULL THE CABLE")


if __name__ == "__main__":
    unittest.main()
