#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The controller at the 4.33 V setting: a made-up River that behaves as measured on 2026-12-27, and the readings of that charge themselves
(charge-to-92.csv, one row each 5 s). Contacts no phone."""
import csv
import errno
import importlib.machinery
import importlib.util
import os
from pathlib import Path
import sys
import unittest

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
os.environ.setdefault("RIVER_CHARGE", str(REPO / "build/riverX18-92/charge"))
sys.path.insert(0, str(REPO / "tests/river-charge-controller"))
import sim                                                              # noqa: E402
from sim import ocv, rc                                                 # noqa: E402
import test_controller as base                                          # noqa: E402

PHONE = Path(os.environ.get("X15C_PHONE", REPO / "build/riverX18-92/phone"))
loader = importlib.machinery.SourceFileLoader("guard92", str(PHONE / "river-charge-guard"))
guard = importlib.util.module_from_spec(importlib.util.spec_from_loader("guard92", loader))
sys.dont_write_bytecode = True
loader.exec_module(guard)
HIGH = rc.SETS[0x49]


class Sim92(sim.Sim):
    """The chip holds 4.356 V, ends by itself at 102 mA, and refuses a start above 4.23 V at rest."""
    fv, hold_uv, end_ua = 0x49, 4_356_000, 102_000

    def __init__(self, *a, **kw):
        self.ended = False
        super().__init__(*a, **kw)
        self.ohm, self.slow_ohm = 0.42, 0.28

    def ua(self):
        if not self.cable:
            return -250000 - self.load_ua
        if not self.flows():
            return -max(self.load_ua - 450000, 0)
        if self.dip is not None:
            return self.dip
        return int(min(293000, (self.hold_uv - ocv(self.percent) - self.slow_uv) / self.ohm, 750000 - self.load_ua))

    def show(self):
        if self.chip in (None, 3, 4) and not getattr(self, "forced", False):
            uv = ocv(self.percent) + self.slow_uv + self.ua() * self.ohm
            self.chip = 4 if self.enable and uv >= self.hold_uv - 1500 else None
        super().show()
        with open(self.sys / "kernel/debug/regmap/0-02/registers", "r+b") as f:
            f.seek(9 * 0x1070)
            f.write(f"1070: {self.fv:02x}\n".encode())

    def confirm(self, text):
        if text == "1" and not self.drv_charging and ocv(self.percent) + self.slow_uv > 4_230_000:
            self.pause("held by the chip"); self.show()
            raise OSError(errno.ECANCELED, "inhibit")
        saved, sim.ocv = sim.ocv, lambda p: min(ocv(p), 4_099_999)      # the parent's rule is about the other setting
        try:
            super().confirm(text)
        finally:
            sim.ocv = saved

    def tick(self, dt):
        saved, sim.ocv = sim.ocv, lambda p: ocv(p) - 200_000            # the same: never above 4.20 V
        try:
            super().tick(dt)
        finally:
            sim.ocv = saved
        assert ocv(self.percent) + self.slow_uv + self.ua() * self.ohm <= self.hold_uv + 1000
        if self.drv_charging and self.chip == 4 and self.ua() < self.end_ua:
            self.pause("terminated", latch=True)


class Case(base.Case):
    def phone(self, **kw):
        self.p = Sim92(self.t, **kw)
        self.c = rc.Controller(self.p)
        self.c.begin()
        return self.p


class Charge(Case):
    def test_whole_charge(self):
        for percent in (20, 50, 80, 83):
            with self.subTest(percent=percent):
                self.setUp()
                self.phone(percent=percent)
                self.until("hold", 12 * 3600)
                self.assertRegex(self.c.last_end, r"^down to 1[12]\d mA at 435\d mV$")
                self.assertTrue(guard.OWN_STOP.fullmatch(self.c.last_end))
                self.assertTrue(90 <= self.p.percent <= 94, self.p.percent)
                self.assertFalse(self.p.latched or (self.p.keep / "fault").exists(), self.log)
                self.assertLess(self.p.max_uv, HIGH.over)
                starts = len(self.p.starts)
                self.go(4 * 3600)
                self.assertEqual((len(self.p.starts), self.c.state), (starts, "hold"))

    def test_when_it_begins_again(self):
        """After a finished charge only below 4.13 V at rest, else below 4.18 V."""
        self.phone(percent=85)                                  # 4.19 V
        self.go(400)
        self.assertEqual((self.c.state, self.p.starts), ("hold", []))
        self.p.percent = 80.5                                   # 4.14 V, "full" since the cable went in
        self.go(400)
        self.assertEqual(self.p.starts, [])
        self.p.cable = False; self.p.show(); self.go(30); self.p.cable = True; self.p.show()
        self.go(400)
        self.assertEqual(len(self.p.starts), 1)

    def test_a_dip_is_not_the_end(self):
        """The phone itself draws more for less than a minute, again and again."""
        self.charging(percent=80)
        self.until_state4()
        for _ in range(20):
            self.p.dip = 110_000; self.p.show(); self.go(50)
            self.p.dip = None; self.p.show(); self.go(10)
        self.assertEqual(self.c.state, "charging", self.log)
        self.p.forced, self.p.chip, self.p.dip_uv = True, 4, False      # the voltage read a moment earlier: still high
        for _ in range(5):
            self.p.dip = 110_000; self.p.show(); self.go(30)
            self.p.dip = None; self.p.show(); self.go(90)
        self.assertEqual(self.c.state, "charging", self.log)

    def test_dips_near_the_end_do_not_leave_it_to_the_chip(self):
        for every in (50, 60, 120):
            with self.subTest(every=every):
                self.setUp()
                self.charging(percent=80)
                end = self.p.t + 4 * 3600
                while self.c.charging and self.p.t < end:
                    self.go(every - 5)
                    self.p.dip = -30_000; self.p.show(); self.go(5)
                    self.p.dip = None; self.p.show()
                self.assertRegex(self.c.last_end, r"^down to 1[01]\d mA")
                self.assertFalse(self.p.latched or (self.p.keep / "fault").exists(), self.log)

    def until_state4(self):
        end = self.p.t + 7200
        while self.p.chip != 4 and self.p.t < end:
            self.go(5)
        self.assertEqual((self.p.chip, self.c.state), (4, "charging"))

    def test_low_current_below_the_voltage_is_not_full(self):
        """A weak port: little current, but the voltage limit is not at work."""
        self.charging(percent=60)
        self.p.dip = 110_000; self.p.show()
        self.go(600)
        self.assertEqual(self.c.state, "charging", self.log)
        self.p.dip = 80_000; self.p.show()
        self.go(300)
        self.assertRegex(self.c.last_end, "^only 80 mA for 120 s")
        self.assertFalse(self.c.full)

    def test_over_voltage(self):
        self.charging(percent=80)
        show, high = self.p.show, [True]
        self.p.show = lambda: (show(), high[0] and self.p.file(self.p.gauge / "voltage_now", "voltage_now", "4371000\n"))
        self.p.show(); self.c.round(); self.assertEqual(self.c.state, "charging")    # one reading alone
        high[0] = False; self.p.show(); self.go(30); self.assertEqual(self.c.state, "charging")
        high[0] = True; self.go(15)
        self.assertEqual((self.c.state, self.p.enable), ("fault", 0))
        self.assertIn("battery voltage 4371000 uV", (self.p.keep / "faults").read_text())

    def test_the_chip_ends_it_first(self):
        """Should not come first. If it does: charging off, a fault, a person looks."""
        self.charging(percent=80)
        self.p.end_ua = 200_000
        self.until("fault", 3 * 3600)
        self.assertEqual(self.p.enable, 0)

    def test_too_long_is_a_weak_port(self):
        """Off until the cable is plugged in again, no fault; too many mAh is a fault."""
        for name, value, state in (("LONG_S", 1800, "wait"), ("LONG_MAH", 100, "fault")):
            with self.subTest(name=name), base.mock.patch.object(rc, name, value):
                self.setUp(); self.charging(percent=50)
                self.go(3000)
                self.assertEqual((self.c.state, self.p.enable, (self.p.keep / "fault").exists()), (state, 0, state == "fault"))
                self.assertIn("too long", self.c.last_end)
                if state == "wait":
                    self.p.cable = False; self.p.show(); self.go(30); self.p.cable = True; self.p.show()
                    self.until("charging", 400)

    def test_the_setting(self):
        self.phone(percent=60)
        self.p.fv = 0x50; self.p.show()
        self.go(300)
        self.assertEqual((self.c.state, self.p.starts), ("wait", []))
        self.assertIn("an unknown voltage setting, 1070 reads 50", self.c.why)
        self.p.fv = 0x49; self.p.show()
        self.until("charging", 300)
        self.p.fv = 0x3C; self.p.show()
        self.go(5)
        self.assertEqual((self.c.state, self.p.enable), ("fault", 0))
        self.assertIn("went from 49 to 3c", (self.p.keep / "faults").read_text())


class Warmth(Case):
    def test_below_the_last_part_as_before(self):
        self.phone(percent=50)
        self.p.temp = 340; self.p.show()
        self.until("charging", 300)
        self.p.temp = 390; self.go(120)                         # below 4.20 V as before: up to 40 C
        self.assertEqual(self.c.state, "charging", self.log)

    def test_warm_near_the_top_waits_and_goes_on(self):
        self.phone(percent=78)
        self.p.temp = 320; self.p.show()
        self.until("charging", 300)
        while self.p.max_uv < 4_260_000:
            self.go(5)
        self.p.temp = 350; self.go(60)
        self.assertEqual(self.c.state, "charging")
        self.p.temp = 351; self.go(10)
        self.assertEqual((self.c.state, self.p.enable), ("wait", 0))
        self.assertFalse((self.p.keep / "fault").exists())
        starts, begin = len(self.p.starts), self.p.t
        self.p.temp = 340; self.go(1500)                        # cooler, not cool enough for a start here
        self.assertEqual(len(self.p.starts), starts)
        self.p.temp = 330; self.go(900)
        self.assertEqual(len(self.p.starts), starts + 1, self.log)

    def test_the_guards_pause_is_time_to_cool(self):
        """10 min, then longer up to an hour, no fault, and it never ends in waiting for a replug. After a good charge 10 min again."""
        self.charging(percent=50)
        for i, waits in enumerate((1, 2, 4, 6, 6, 6, 1, 2)):
            if i == 6:
                self.go(rc.COOLED_S)
            starts = len(self.p.starts)
            self.p.pause("river_confirm 0"); self.p.show(); self.go(5)
            self.assertEqual(self.c.last_end, "the guard paused the charge")
            self.go(waits * rc.RETRY_S - 30)
            self.assertEqual(len(self.p.starts), starts)
            self.go(300)
            self.assertEqual((len(self.p.starts), self.c.state), (starts + 1, "charging"), self.log)
        self.assertIsNone(self.c.blocked)


    def test_a_steady_warm_battery_does_not_go_on_and_off_all_day(self):
        self.phone(percent=70)
        self.p.temp = 360; self.p.show()
        self.go(8 * 3600)
        self.assertLessEqual(len(self.p.starts), 12, self.log)     # was 40
        self.assertFalse((self.p.keep / "fault").exists())

    def test_warmer_than_at_the_start_is_a_pause(self):
        self.phone(percent=30); self.p.temp = 220; self.p.show()
        self.until("charging", 300)
        self.p.temp = 301; self.p.show(); self.go(10)
        self.assertEqual((self.c.state, self.p.enable, (self.p.keep / "fault").exists()), ("wait", 0, False))
        self.until("charging", 1000)


class Both(Case):
    """The controller and the guard, side by side on the same battery."""
    def side_by_side(self, percent, **kw):
        p = self.phone(percent=percent, **kw)
        for name, text in (("proc/sys/kernel/osrelease", "7.1.3-riverX18\n"), ("var/lib/river-charging/limit", "92\n")):
            f = Path(self.t) / name if isinstance(self.t, (str, Path)) else p.keep.parent.parent.parent / name
            f.parent.mkdir(parents=True, exist_ok=True); f.write_text(text)
            setattr(guard, "KERNEL" if "kernel" in name else "LIMIT", f)
        self.board = {}
        for kind in guard.ZONES:
            self.board[kind] = p.keep / f"zone-{kind}"
        guard.SYS, guard.GAUGE, guard.KEEP, guard.COUNT, guard.STATUS = p.sys, p.gauge, p.keep, p.keep / "count", p.run / "status"
        guard.now, guard.wall, guard.say = lambda: p.t, lambda: 1.8e9 + p.t, lambda text: None
        real = p.show

        def show():
            real()
            with open(p.sys / "kernel/debug/regmap/0-02/registers", "r+b") as f:
                for a, v in ((0x1061, 6), (0x1370, 0x0A)):
                    f.seek(9 * a); f.write(f"{a:04x}: {v:02x}\n".encode())
            for kind, path in self.board.items():
                path.write_text(f"{28_000 + int(p.t / 60) % 7 * 10}\n")
        p.show = show
        show()
        self.guard = guard.Guard(self.board)
        return p

    def both(self, seconds, until=lambda: False):
        end = self.p.t + seconds
        while self.p.t < end:
            self.p.temp = 270 + int(self.p.t / 600) % 2
            self.go(5); self.c.write_status()
            found = self.guard.look()
            self.assertIsNone(found, f"{found} at {self.p.percent:.1f} %")
            self.assertFalse((self.p.keep / "fault").exists(), self.log)
            if until():
                return True
        return False

    def test_from_empty(self):
        for percent in (4, 20):
            with self.subTest(percent=percent):
                self.setUp()
                self.side_by_side(percent)
                self.assertTrue(self.both(15 * 3600, lambda: self.c.state == "hold"), self.log)
                self.assertGreater(self.p.percent, 90)
                self.assertIsNone(self.guard.count.temp)

    def test_with_the_phone_in_use(self):
        """560 mA for the phone, of 750: slow, so perhaps not to the end, but no fault."""
        p = self.side_by_side(20)
        p.load_ua = 560_000
        self.both(17 * 3600, lambda: self.c.state == "hold")

    def test_pulled_early_every_day(self):
        for low, high in ((75, 88), (50, 80), (40, 70)):
            with self.subTest(low=low, high=high):
                self.setUp()
                p = self.side_by_side(low)
                for day in range(5):
                    self.both(9 * 3600, lambda: p.percent >= high)
                    p.cable = False; p.show()
                    self.both(30)
                    p.percent, p.slow_uv = low, 0           # used, while nobody looked
                    p.t += 8 * 3600; p.show()
                    self.both(90)
                    p.cable = True; p.show()


class Measured(Case):
    """The real readings, in the places where the programs read them."""
    def setUp(self):
        super().setUp()
        with open(HERE / "charge-to-92.csv") as f:
            self.rows = [{k: int(v) for k, v in row.items()} for row in csv.DictReader(f)]

    def play(self, change=lambda k, row: row):
        """Until one of the two ends it. The rows of the current end, the last one stays."""
        p = self.phone(percent=80)
        self.until("charging", 300)
        zones = p.sys / "class/thermal"
        board = {}
        for kind in ("chg", "msm", "pa", "xo"):
            (zones / f"thermal_zone_{kind}").mkdir(parents=True)
            board[f"{kind}-thermal"] = zones / f"thermal_zone_{kind}/temp"
        guard.SYS, guard.GAUGE, guard.KEEP, guard.COUNT, guard.STATUS = p.sys, p.gauge, p.keep, p.keep / "count", p.run / "status"
        guard.now, guard.wall, guard.say = lambda: p.t, lambda: 1.8e9 + p.t, lambda text: None
        guard.KERNEL, guard.LIMIT = p.keep / "kernel", p.keep / "limit"
        guard.KERNEL.write_text("7.1.3-riverX18\n"); guard.LIMIT.write_text("92\n")
        real, row = p.show, None

        def show():
            p.forced, p.chip = True, row["state"]
            real()
            for name, value in (("voltage_now", row["uv"]), ("current_now", row["ua"]), ("temp", row["temp"])):
                p.file(p.gauge / name, name, f"{value}\n")
            for kind, path in board.items():
                path.write_text(f"{row[kind.split('-')[0]]}\n")
            with open(p.sys / "kernel/debug/regmap/0-02/registers", "r+b") as f:
                for a, v in ((0x1061, 6), (0x1370, 0x0A)):
                    f.seek(9 * a); f.write(f"{a:04x}: {v:02x}\n".encode())
        p.tick = lambda dt: setattr(p, "t", p.t + dt)
        g = None
        for k, row in enumerate(self.rows):
            row = change(k, dict(row))
            p.show = show
            show()
            self.c.round(); self.c.write_status()
            if not self.c.charging:
                return k, "controller", self.c.last_end
            g = g or guard.Guard(board)
            found = g.look()
            if found:
                return k, *found
            p.t += 5
        return k, None, None

    def test_ends_where_the_charge_ended(self):
        k, who, why = self.play()
        self.assertEqual(who, "controller")
        self.assertRegex(why, r"^down to 11\d mA at 435\d mV$")
        self.assertGreater(k, len(self.rows) - 15)
        self.assertFalse((self.p.keep / "fault").exists())

    def test_a_frozen_sensor_in_the_real_charge(self):
        for name, value in (("temp", 267), ("chg", 28_000)):
            with self.subTest(name=name):
                self.setUp()
                k, who, why = self.play(lambda k, row: {**row, name: value})
                self.assertEqual(who, "pause"); self.assertIn("stands still", why)
                self.assertLess(k, 800)

    def test_the_guard_ends_it_when_the_controller_does_not(self):
        """The same readings, but the voltage or a temperature goes where it must not."""
        last = len(self.rows) - 60
        for name, value, word in (("temp", lambda v, n: v + 2 * n, "within 5 min|voltage|start"), ("chg", lambda v, n: 38_500, "chg-thermal at 38.5 C|do not agree"),
                                  ("uv", lambda v, n: 4_371_000, "battery voltage 4371000")):
            with self.subTest(name=name):
                self.setUp()
                k, who, why = self.play(lambda k, row: {**row, name: value(row[name], k - last)} if k >= last else row)
                self.assertRegex(why, word)
                self.assertLess(k, last + 20)


if __name__ == "__main__":
    unittest.main()
