#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The automatic charge at a wall charger: controller, guard and driver step of build/riverX18-wall on a made-up River. Contacts no phone.
With a rule taken out, its test must no longer pass (class Broken). What a PC gives is checked by the unchanged tests of the installed set."""
import errno
import importlib.machinery
import importlib.util
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
KIT = Path(os.environ.get("WALL_KIT", REPO / "build/riverX18-wall"))
if not (KIT / "phone").exists():
    sys.exit(print("skipped: the kit is not part of the repository"))
os.environ.update(RIVER_CHARGE=str(KIT / "charge"), X15C_PHONE=str(KIT / "phone"), X15C_CHARGE=str(KIT / "charge"))
sys.path[:0] = [str(REPO / "tests/river-x18-92"), str(REPO / "tests/river-charge-controller")]
import test_92                                                          # noqa: E402
import test_guard                                                       # noqa: E402
from sim import ocv, rc                                                 # noqa: E402

STEPS = [0, 500, 1000, 1500, 2000]


class Wall(test_92.Sim92):
    """A Dell: type 02, the 3 A offer, nobody on the data lines. The driver's steps, its falls and refusals."""
    MAH = 2400

    def __init__(self, *a, code=0x02, offer=0x02, **kw):
        self.ma, self.code, self.offer, self.qc, self.inp, self.steps = 0, code, offer, 0x08, 0x10, True
        self.refuse, self.gives, self.zones, self.climbed = None, 0.98, dict.fromkeys(("chg", "msm", "pa", "xo", "quiet"), 30000), []
        super().__init__(*a, **kw)
        self.host, self.detected, self.ohm, self.slow_ohm = None, (0x01, code), 0.19, 0.07
        self.show()

    def ua(self):
        if not self.cable:
            return -250000 - self.load_ua
        if not self.flows():
            return 0
        if self.dip is not None:
            return self.dip
        return int(min((self.ma or 300) * 1000 * self.gives, (self.hold_uv - ocv(self.percent) - self.slow_uv) / self.ohm))

    def show(self):
        if not self.enable:
            self.ma = 0
        super().show()
        for i, (name, value) in enumerate(self.zones.items()):
            z = self.sys / f"class/thermal/thermal_zone{i}"
            z.mkdir(parents=True, exist_ok=True)
            (z / "type").write_text(f"{name}-thermal\n")
            (z / "temp").write_text(f"{value}\n")
        with open(self.sys / "kernel/debug/regmap/0-02/registers", "r+b") as f:
            for a, v in ((0x1362, self.qc), (0x1506, self.offer), (0x1310, self.inp if self.cable else 0), (0x1308, self.code)):
                f.seek(9 * a)
                f.write(b"XXXXXXXXX" if f"reg:{a:04x}" in self.broken else f"{a:04x}: {v:02x}\n".encode())
        path = self.control.parent / "river_current"
        if self.steps and self.loaded:
            path.write_text(f"step={self.ma} max=2000 fcc=06\n")
        else:
            path.unlink(missing_ok=True)

    def set_step(self, ma):
        assert self.drv_charging and ma in STEPS and self.cable
        assert STEPS.index(ma) <= STEPS.index(self.ma) + 1, "one step up at a time"
        if self.refuse:
            raise OSError(self.refuse, os.strerror(self.refuse))
        self.ma = ma
        self.climbed.append(ma)
        self.show()


class Case(test_92.Case):
    def phone(self, **kw):
        self.p = Wall(self.t, **kw)
        self.c = rc.Controller(self.p)
        self.c.begin()
        return self.p

    def up(self, **kw):
        """Charging at the highest step."""
        p = self.charging(**{"percent": 20, **kw})
        self.go(150)
        self.assertEqual(p.ma, 2000, self.log)
        return p


class Controller(Case):
    def test_whole_charge(self):
        for percent in (5, 20, 50, 80):
            with self.subTest(percent=percent):
                self.setUp()
                p = self.phone(percent=percent)
                self.until("hold", 6 * 3600)
                self.assertRegex(self.c.last_end, r"^down to 1[12]\d mA at 435\d mV$")
                self.assertTrue(test_92.guard.OWN_STOP.fullmatch(self.c.last_end))
                self.assertTrue(89 <= p.percent <= 97, p.percent)      # the made-up battery's resistance is lower at the end than River's
                self.assertEqual((len(p.starts), p.enable, p.ma), (1, 0, 0))
                self.assertFalse(p.latched or (p.keep / "fault").exists(), self.log)
                self.assertFalse(p.blocked)
                self.assertEqual(p.climbed, sorted(p.climbed))
                self.assertGreaterEqual(max(p.climbed), 1000)
                n = len(p.starts)
                self.go(3600)
                self.assertEqual((len(p.starts), self.c.state), (n, "hold"))

    def test_it_climbs_in_about_two_minutes(self):
        p = self.charging(percent=20)
        since = p.starts[0][0]
        while p.ma < 2000 and p.t < since + 300:
            self.go(5)
        self.assertEqual(p.climbed, STEPS[1:])
        self.assertTrue(80 <= p.t - since <= 140, p.t - since)
        self.assertIn("wall charger, 2000 mA step", self.c.why)

    def test_the_voltage_ends_the_climb(self):
        p = self.phone(percent=70); p.ohm, p.slow_ohm = 0.3, 0.1
        self.go(900)
        self.assertLess(max(p.climbed), 2000)
        self.assertEqual(self.c.state, "charging")

    def test_other_wall_chargers(self):
        """A plain one gives 300 mA; type 02 without the offer may be a PC; one on Quick Charge or above 5 V is left alone."""
        self.charging(percent=30, code=0x08, offer=0x08)
        self.go(600)
        self.assertEqual((self.p.climbed, self.p.enable), ([], 1))
        self.setUp(); self.up(code=0x08)
        for kw in ({"offer": 0x08}, {"offer": 0x04}, {"code": 0x28}, {"code": 0x48}, {"code": 0x10}, {"code": 0x00}):
            self.setUp(); self.phone(percent=30, **kw); self.go(600)
            self.assertEqual((self.p.starts, self.c.state), ([], "wait"), kw)
        for name, value in (("qc", 0x0C), ("qc", 0x28), ("inp", 0x18)):
            self.setUp(); p = self.phone(percent=30); setattr(p, name, value); p.show(); self.go(600)
            self.assertEqual(p.starts, [], name)
        for a in ("reg:1506", "reg:1362"):
            self.setUp(); p = self.phone(percent=30); p.broken.add(a); p.show(); self.go(600)
            self.assertEqual(p.starts, [], a)

    def test_a_pc_that_reads_like_a_wall_charger(self):
        for host in ("awake", "asleep"):
            self.setUp(); p = self.phone(percent=30); p.host = host; p.show(); self.go(600)
            self.assertEqual(p.climbed, [])
            self.assertEqual(len(p.starts), int(host == "awake"))      # awake: a PC port as before, 300 mA

    def test_a_driver_without_steps(self):
        p = self.phone(percent=30); p.steps = False; p.show(); self.go(600)
        self.assertEqual((p.climbed, p.enable, self.c.state), ([], 1, "charging"))

    def test_one_odd_look_does_not_end_it_two_do(self):
        p = self.up()
        p.code = 0x00; p.show(); self.go(5); p.code = 0x02; p.show(); self.go(60)
        self.assertEqual((p.enable, len(p.starts)), (1, 1))
        p.offer = 0x08; p.show(); self.go(15)
        self.assertEqual(p.enable, 0)
        self.assertIn("not the same wall charger", self.c.last_end)
        self.assertFalse((p.keep / "fault").exists())

    def test_unplugged_and_in_again(self):
        p = self.up(); self.go(120)
        p.cable = False; p.show(); self.go(10)
        self.assertEqual(p.enable, 0)
        self.go(60)
        p.cable = True; p.show(); self.go(400)
        self.assertEqual((p.ma, len(p.starts)), (2000, 2))
        self.assertFalse((p.keep / "fault").exists(), self.log)

    def test_from_the_wall_to_the_pc(self):
        p = self.up()
        p.cable = False; p.show(); self.go(10)
        p.cable, p.host, p.code, p.offer = True, "awake", 0x01, 0x08; p.detected = (0x11, 0x01); p.climbed.clear(); p.show()
        self.go(400)
        self.assertEqual((p.enable, p.ma, p.climbed), (1, 0, []))
        self.assertFalse((p.keep / "fault").exists(), self.log)

    def test_a_weak_charger_gets_less_after_a_break(self):
        p = self.up()
        p.pause("no USB input"); p.show()
        self.go(400)
        self.assertEqual((p.enable, p.ma, self.c.cap), (1, 1500, 1500))
        self.go(120); p.cable = False; p.show(); self.go(20); p.cable = True; p.show(); self.go(400)
        self.assertEqual(p.ma, 2000)

    def test_the_driver_goes_down_by_itself(self):
        p = self.up()
        p.ma = 0; p.show(); self.go(10)
        self.assertEqual(p.enable, 1)
        self.go(200)
        self.assertEqual(p.ma, 2000)

    def test_refused_steps(self):
        p = self.phone(percent=20); p.refuse = errno.EBUSY; self.go(600)
        self.assertEqual((p.enable, p.ma, self.c.cap), (1, 0, 0))
        self.assertFalse((p.keep / "fault").exists())

    def test_warm(self):
        p = self.up()
        p.temp = 409; p.show(); self.go(120)
        self.assertEqual(p.ma, 2000)
        p.temp = 410; p.show(); self.go(200)
        self.assertEqual((p.ma, p.enable), (500, 1))        # step by step, and it goes on
        p.temp = 385; p.show(); self.go(200)
        self.assertEqual(p.ma, 2000)
        p.temp = 431; p.show(); self.go(10)
        self.assertEqual(p.enable, 0)
        self.assertFalse((p.keep / "fault").exists())
        p.temp = 380; p.show(); self.go(900)
        self.assertEqual(p.enable, 1)                       # goes on by itself

    def test_cold_is_a_pause_before_the_driver_stops_for_good(self):
        p = self.up(); p.temp = 160; p.show(); self.go(20)
        self.assertEqual(p.enable, 1)
        p.temp = 159; p.show(); self.go(5)
        self.assertEqual((p.enable, (p.keep / "fault").exists()), (0, False))

    def test_the_input_limit_follows_late(self):
        """EBUSY early in a step: half a minute at the Dell, more than a minute here."""
        p = self.phone(percent=20)
        plain = p.set_step
        def late(ma):
            if p.climbed and p.t - self.c.tried < 80:
                raise OSError(errno.EBUSY, "busy")
            plain(ma)
        p.set_step = late
        self.go(600)
        self.assertEqual((p.ma, self.c.cap), (2000, 2000), self.log)

    def test_a_charger_that_gives_up_at_a_high_step(self):
        p = self.charging(percent=20)
        while p.ma < 2000:
            self.go(5)
        self.go(30)
        p.cable = False; p.show(); self.go(10); p.cable = True; p.show(); self.go(500)
        self.assertEqual((p.enable, p.ma), (1, 1500))
        self.go(200)
        p.cable = False; p.show(); self.go(90); p.cable = True; p.show(); self.go(500)      # pulled by hand, much later
        self.assertEqual(p.ma, 2000)

    def test_a_pc_that_the_guard_sees_first(self):
        p = self.up()
        p.host, p.code, p.offer, p.detected, p.ma = "awake", 0x01, 0x08, (0x11, 0x01), 0
        p.pause("river_confirm 0"); p.show(); self.go(300)
        self.assertEqual((p.enable, p.ma), (1, 0), self.log)        # not ten minutes off as for warmth

    def test_used_in_a_pause(self):
        p = self.up(); self.go(600)
        before = self.c.total_uas
        p.temp = 435; p.show(); self.go(10); self.assertEqual(p.enable, 0)
        plain, p.ua = p.ua, lambda: -500_000
        p.show(); self.go(300)
        self.assertLess(self.c.total_uas, before - 100_000_000)
        p.ua = plain

    def test_too_hot_is_a_fault(self):
        p = self.up(); p.temp = 451; p.show(); self.go(5)
        self.assertEqual(p.enable, 0)
        self.assertTrue((p.keep / "fault").exists())

    def test_a_warm_board(self):
        p = self.up()
        p.zones["chg"] = 50000; p.show(); self.go(35)
        self.assertLess(p.ma, 2000)
        p.zones["chg"] = None; p.show(); self.go(5)
        self.setUp(); p = self.phone(percent=20); p.zones.pop("xo"); shutil.rmtree(p.sys / "class/thermal"); p.show(); self.go(400)
        self.assertEqual((p.enable, p.climbed), (1, []))    # a sensor missing: no step

    def test_warm_from_use(self):
        """A phone in use: 38 C at the start, 41 C later. At a PC that would be too warm."""
        p = self.phone(percent=30); p.temp = 380; p.show(); self.go(400)
        self.assertEqual(p.ma, 2000)

    def test_too_much_current(self):
        p = self.up()
        p.dip = 2_290_000; p.dip_uv = False; p.show(); self.go(10)
        self.assertEqual(p.enable, 1)
        p.dip = 2_310_000; p.show(); self.go(5)
        self.assertEqual(p.enable, 0)
        self.assertTrue((p.keep / "fault").exists())

    def test_killed_and_stopped(self):
        p = self.up()
        rc.off_with_file(p, p.keep / "stopped", "stopped\n"); self.go(5)
        self.assertEqual((p.enable, self.c.state), (0, "wait"))
        self.go(60)
        self.assertEqual((p.enable, self.c.state), (0, "stopped"))


class Guard(test_guard.Rules):
    """Its rules at a wall charger. The parent's tests are for a PC and run elsewhere."""
    def step(self, ma=2000, **values):
        d = self.g.STEP
        d.parent.mkdir(parents=True, exist_ok=True)
        d.write_text(f"step={ma} max=2000 fcc=28\n")
        (self.r.root / "sys/class/udc/x/state").write_text("not attached\n")
        limits = {"1061": ma // 50, "1370": (ma + 200) // 50} if ma else {"1061": 6, "1370": 0x0A}
        self.set(**{"1070": 0x49, "1308": 2, "1310": 0x10, "1506": 2, "1362": 8, **limits, "uv": 4_200_000, "ua": 2_000_000 if ma else 290_000, "temp": 300, **values})

    def long(self, n):
        """Many looks, with board sensors that move a little as real ones do."""
        found = []
        for i in range(n):
            for kind in self.g.ZONES:
                self.r.chip.zone(kind, 33_000 + i % 5 * 47)
            found += self.looks(1)
        return found

    def test_fine_at_every_step(self):
        for ma in STEPS:
            self.step(ma, ua=ma * 1000 or 290_000)
            self.assertEqual(self.looks(20), [None] * 20)

    def test_warm_from_charging(self):
        self.step(); self.looks(3)
        self.set(temp=434)
        for kind in self.g.ZONES:
            self.r.chip.zone(kind, 54_000)
        self.assertEqual(self.looks(10), [None] * 10)
        self.set(temp=436)
        self.assertEqual(self.looks(2)[1], ("pause", "battery at 43.6 C"))
        self.set(temp=400); self.r.chip.zone("chg-thermal", 55_001)
        self.assertEqual(self.looks(2)[1], ("pause", "chg-thermal at 55.001 C"))

    def test_back_at_the_pc_its_own_limits_count(self):
        self.step(0); (self.r.root / "sys/class/udc/x/state").write_text("configured\n")
        self.set(temp=390, **{"1308": 1, "1506": 8})
        self.assertEqual(self.looks(2)[1][0], "pause")

    def test_settings(self):
        for register in ("1061", "1370"):
            self.step(); self.assertIsNone(self.looks(1)[0])
            self.set(**{register: 0x3C})
            self.assertEqual(self.looks(1)[0][0], "fault", register)
        self.step(0, **{"1061": 0x28, "1370": 0x2C})        # high limits, and the driver does not say so
        self.assertEqual(self.looks(1)[0][0], "fault")
        self.step(3000)
        self.assertEqual(self.looks(1)[0][0], "fault")

    def test_current(self):
        self.step(); self.set(ua=2_340_000)
        self.assertEqual(self.looks(3), [None] * 3)
        self.set(ua=2_360_000)
        self.assertEqual(self.looks(2)[1][0], "fault")
        self.step(500, ua=710_000)
        self.assertEqual(self.looks(2)[1][0], "fault")

    def test_a_step_without_the_right_charger(self):
        for values in ({"1506": 8}, {"1308": 1}, {"1362": 0x0C}):
            self.step(); self.looks(2); self.set(**values)
            self.assertIsNone(self.looks(1)[0])
            self.assertEqual(self.looks(1)[0][0], "pause", values)
            self.again()
        self.step(); (self.r.root / "sys/class/udc/x/state").write_text("configured\n")
        self.assertEqual(self.looks(2)[1][0], "pause")

    def test_voltage(self):
        self.step(uv=4_360_000); self.r.chip.uv = 4_300_000; self.set()
        self.r.chip.uv = 4_380_000; self.set()
        self.assertEqual(self.looks(2)[1][0], "fault")

    def test_one_charge_has_its_mah(self):
        self.step(); self.set(ua=2_000_000)
        found = self.long(1200)                            # 100 min at 2 A: 3300 mAh
        self.assertEqual(next(f for f in found if f)[0], "limit")
        self.assertGreater(self.guard.count.mah, 2990)

    def test_a_current_that_swings_counts_as_its_mean(self):
        self.step()
        for i in range(400):
            self.r.chip.zone("chg-thermal", 33_000 + i % 5 * 47)
            self.set(ua=1_000_000 + i % 2 * 1_000_000)
            self.looks(1)
        self.assertAlmostEqual(self.guard.count.mah, 1500 * 400 * 5 / 3600, delta=15)

    def test_a_pause_waits_for_the_confirmation(self):
        import fcntl
        import time
        done = []
        with open(self.status.with_name("lock"), "w") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            t = time.monotonic(); self.g.between_confirmations(lambda: done.append(1)); held = time.monotonic() - t
        t = time.monotonic(); self.g.between_confirmations(lambda: done.append(1)); free = time.monotonic() - t
        self.assertEqual(done, [1, 1])
        self.assertTrue(held > 0.9 and free < 0.2, (held, free))

    def test_most_of_a_charge_is_above_4_2_v(self):
        self.step(); self.r.chip.uv = 4_200_000; self.set(ua=1_500_000)
        self.assertEqual([f for f in self.long(900) if f], [])     # 1900 mAh there: at a PC 900 are the limit
        (self.r.root / "sys/class/udc/x/state").write_text("configured\n")
        self.g.STEP.write_text("step=0 max=2000\n")
        self.set(ua=290_000, **{"1061": 6, "1370": 0x0A, "1308": 1, "1506": 8})
        self.assertEqual(self.long(20), [None] * 20)                # and going on at the PC is no fault

    def test_unreadable_step(self):
        self.step(); self.g.STEP.write_text("rubbish\n")
        self.assertEqual(self.looks(2)[1][0], "fault")


for name in [n for n in dir(test_guard.Rules) if n.startswith("test_") and n not in Guard.__dict__]:
    setattr(Guard, name, None)              # the parent's own tests


BROKEN = [      # file, rule, what stands there instead, the test that must notice
    ("charge/river-charge.py", "if r.temp >= WALL", None, None),
    ("charge/river-charge.py", "(WALL_FAULT if wall else WARM_FAULT)", "999", "Controller.test_too_hot_is_a_fault"),
    ("charge/river-charge.py", "warm = WALL_WARM if wall else min", "warm = 999 if wall else min", "Controller.test_warm"),
    ("charge/river-charge.py", "r.temp >= WALL_EASE or", "", "Controller.test_warm"),
    ("charge/river-charge.py", "or hot >= BOARD_EASE)", ")", "Controller.test_a_warm_board"),
    ("charge/river-charge.py", "if self.astray >= 2:", "if False:", "Controller.test_one_odd_look_does_not_end_it_two_do"),
    ("charge/river-charge.py", "if self.astray >= 2:", "if self.astray >= 1:", "Controller.test_one_odd_look_does_not_end_it_two_do"),
    ("charge/river-charge.py", '"configured", "addressed", "default"', '"none"', "Controller.test_a_pc_that_reads_like_a_wall_charger"),
    ("charge/river-charge.py", "self.reg(0x1310) & 0x18 != 0x10 or self.reg(0x1362) & 0x64", "False", "Controller.test_other_wall_chargers"),
    ("charge/river-charge.py", 'return "slow" if code == 0x08 else None', 'return "slow"', "Controller.test_other_wall_chargers"),
    ("charge/river-charge.py", "if broken and self.step > 500:", "if False:", "Controller.test_a_weak_charger_gets_less_after_a_break"),
    ("charge/river-charge.py", "(most * 1100 + 100_000 if most else MAX_UA)", "9_999_999", "Controller.test_too_much_current"),
    ("charge/river-charge.py", "(COLD + 10 if wall else COLD)", "0", "Controller.test_cold_is_a_pause_before_the_driver_stops_for_good"),
    ("charge/river-charge.py", "e.errno != errno.EBUSY or", "True or", "Controller.test_the_input_limit_follows_late"),
    ("charge/river-charge.py", "soon = self.step > 500 and", "soon = False and", "Controller.test_a_charger_that_gives_up_at_a_high_step"),
    ("charge/river-charge.py", "== GUARD_PAUSE and self.source == self.from_source", "== GUARD_PAUSE", "Controller.test_a_pc_that_the_guard_sees_first"),
    ("phone/river-charge-guard", "(ua + self.last[2]) / 2 if known and on and self.last[1] else ", "", "Guard.test_a_current_that_swings_counts_as_its_mean"),
    ("phone/river-charge-guard", "(WALL_BATTERY if wall else BATTERY_MAX)", "999", "Guard.test_warm_from_charging"),
    ("phone/river-charge-guard", "(WALL_BOARD if wall else BOARD_MAX)", "99_999", "Guard.test_warm_from_charging"),
    ("phone/river-charge-guard", "(step * 1100 + 150_000 if step else MAX_UA)", "9_999_999", "Guard.test_current"),
    ("phone/river-charge-guard", 'step and wall != "fast"', "False", "Guard.test_a_step_without_the_right_charger"),
    ("phone/river-charge-guard", "if step and step not in WALL_STEPS:", "if False:", "Guard.test_settings"),
    ("phone/river-charge-guard", "{0x1061: step // 50, 0x1370: (step + 200) // 50}", "{}", "Guard.test_settings"),
    ("phone/river-charge-guard", "high and not wall)      #", "high)      #", "Guard.test_most_of_a_charge_is_above_4_2_v"),
][1:]


class Copies(unittest.TestCase):
    def test_the_repository_shows_what_is_installed(self):
        here = REPO / "devices/river/fixes/charging"
        names = sorted(f.name for f in here.iterdir())
        self.assertEqual(len(names), 12)
        for name in names:
            kit = next(p for p in (KIT / "charge" / name, KIT / "phone" / name) if p.exists())
            self.assertEqual((here / name).read_bytes(), kit.read_bytes(), name)


class Broken(unittest.TestCase):
    def test_each_rule_has_a_test_that_needs_it(self):
        import subprocess
        jobs = []
        for file, rule, instead, test in BROKEN:
            t = Path(tempfile.mkdtemp(prefix="wall-broken-"))
            self.addCleanup(shutil.rmtree, t, ignore_errors=True)
            for d in ("charge", "phone"):
                shutil.copytree(KIT / d, t / d)
            text = (t / file).read_text()
            self.assertEqual(text.count(rule), 1, rule)
            (t / file).write_text(text.replace(rule, instead))
            jobs.append((rule, test, subprocess.Popen([sys.executable, "-B", __file__, test], env={**os.environ, "WALL_KIT": str(t)}, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)))
        whole_kit = Path(tempfile.mkdtemp(prefix="wall-whole-"))
        self.addCleanup(shutil.rmtree, whole_kit, ignore_errors=True)
        for d in ("charge", "phone"):
            shutil.copytree(KIT / d, whole_kit / d)
        whole = subprocess.run([sys.executable, "-B", __file__, *sorted({test for *_, test in BROKEN})], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
                               env={**os.environ, "WALL_KIT": str(whole_kit)})
        self.assertEqual(whole.returncode, 0, whole.stderr[-800:])      # with every rule in place they pass
        for rule, test, p in jobs:
            err = p.communicate()[1]
            self.assertIn("Ran 1 test", err, err[-500:])
            self.assertNotEqual(p.returncode, 0, f"{test} still passes without: {rule}")


if __name__ == "__main__":
    unittest.main()
