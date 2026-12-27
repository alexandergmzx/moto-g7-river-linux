#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""river-charge-guard, its rules one by one on made-up files. Its life under systemd is in test_units.py."""
import importlib.machinery
import importlib.util
import os
import re
import subprocess
import unittest

import rig
from rig import Rig


class Rules(unittest.TestCase):
    def setUp(self):
        self.r = Rig(self)
        self.r.chip.end()                       # the files stand still
        os.environ["RIVER_ROOT"] = str(self.r.root)
        loader = importlib.machinery.SourceFileLoader("guard", str(self.r.staged / "river-charge-guard"))
        self.g = importlib.util.module_from_spec(importlib.util.spec_from_loader("guard", loader))
        loader.exec_module(self.g)
        self.g.say = lambda text: None
        self.t = 1000.0
        self.real_now = self.g.now
        self.g.now = lambda: self.t
        self.g.wall = lambda: 1.8e9 + self.t
        self.g.KEEP.mkdir()
        self.again()
        self.status = self.r.root / "run/river-charge/status"
        self.status.parent.mkdir()
        self.set(**{"1042": 1, "1061": 6})
        self.g.LIMIT.parent.mkdir(exist_ok=True); self.g.LIMIT.write_text("92\n")

    def again(self):
        """The guard, or the whole phone, starts again."""
        self.guard = self.g.Guard(self.g.zones())

    def set(self, state="charging", **values):
        for name, value in values.items():
            if name in ("uv", "ua", "temp"):
                setattr(self.r.chip, name, value)
            else:
                self.r.chip.regs[int(name, 16)] = value
        self.r.chip.show()
        if state:
            self.status.write_text(f"state={state}\nwhy=x\nat={self.t:.0f}\n")

    def looks(self, n):
        found = []
        for _ in range(n):
            self.t += 5
            if self.status.exists() and "charging" in self.status.read_text():
                self.set()
            found.append(self.guard.look())
        return found

    def test_fine(self):
        self.assertEqual(self.looks(50), [None] * 50)

    def test_off_means_nothing_to_judge(self):
        self.set(**{"1042": 0, "1061": 0x14, "temp": 600})
        self.r.chip.zone("chg-thermal", 90000)
        self.assertEqual(self.looks(20), [None] * 20)

    def test_warm(self):
        for kind in self.g.ZONES:
            self.r.chip.zone(kind, 43001)
            first, second = self.looks(2)
            self.assertIsNone(first)
            self.assertEqual(second, ("pause", f"{kind} at 43.001 C"))
            self.r.chip.zone(kind, 43000)
            self.assertEqual(self.looks(3), [None] * 3)
        self.r.chip.zone("quiet-thermal", 70000)
        self.assertEqual(self.looks(3), [None] * 3)
        self.guard.count.temp = 330
        self.set(temp=380)
        self.assertEqual(self.looks(3), [None] * 3)
        self.set(temp=381)
        self.assertEqual(self.looks(2), [None, ("pause", "battery at 38.1 C")])

    def test_cold(self):
        self.set(temp=150)
        self.assertEqual(self.looks(3), [None] * 3)
        self.set(temp=149)
        self.assertEqual(self.looks(2), [None, ("pause", "battery at 14.9 C")])

    def test_one_high_reading_is_not_enough(self):
        for _ in range(4):
            self.set(ua=460_000)
            self.assertIsNone(self.looks(1)[0])
            self.set(ua=290_000)
            self.assertIsNone(self.looks(1)[0])

    def test_faults(self):
        for values, word in (({"ua": 460_000}, "current"), ({"uv": 4_140_000}, "voltage")):
            self.set(**values)
            found = self.looks(2)
            self.assertIsNone(found[0])
            self.assertEqual(found[1][0], "fault")
            self.assertIn(word, found[1][1])
            self.set(uv=3_950_000, ua=290_000)
        for register, value in (("1061", 0x14), ("1070", 0x3D), ("1370", 0x1E)):
            before = self.r.chip.regs[int(register, 16)]
            self.set(**{register: value})
            self.assertEqual(self.looks(1)[0], ("fault", f"setting {register} is {value:02x}, not {before:02x}" if register != "1070" else "setting 1070 is 3d, not one of 3c, 49"))
            self.set(**{register: before})

    def test_fault_goes_before_pause(self):
        self.r.chip.zone("chg-thermal", 60000)
        self.set(ua=460_000)
        self.assertEqual(self.looks(2)[1][0], "fault")

    def test_nobody_charges(self):
        for state in ("wait", "fault", "hold"):
            self.guard = self.g.Guard(self.g.zones())
            self.set(state=state)
            self.assertIsNone(self.looks(1)[0])
            self.assertIn("without a controller", self.looks(3)[-1][1])
        self.guard = self.g.Guard(self.g.zones())
        self.set()
        self.g.controller_charges = lambda old=self.g.controller_charges: old()
        text = self.status.read_text()
        for i in range(6):                      # an old word: the controller hangs
            self.t += 5
            self.status.write_text(text)
            found = self.guard.look()
        self.assertIn("without a controller", found[1])

    def test_unreadable(self):
        for spoil in ("map", "gauge", "zone"):
            self.setUp()
            self.assertIsNone(self.looks(1)[0])
            if spoil == "map":
                self.r.chip.map.write_bytes(b"XXXXXXXXX" * 0x1700)
            elif spoil == "gauge":
                (self.r.chip.gauge / "current_now").write_text("")
            else:
                (self.guard.board["pa-thermal"]).unlink()
            show, self.r.chip.show = self.r.chip.show, lambda: None
            found = self.looks(2)
            self.r.chip.show = show
            self.assertIsNone(found[0], spoil)
            self.assertIn("2 looks failed in a row", found[1][1], spoil)

    def test_no_start_without_all_thermistors(self):
        self.r.chip.zone("xo-thermal", 1)
        for z in (self.r.root / "sys/class/thermal").iterdir():
            if (z / "type").read_text() == "xo-thermal\n":
                (z / "type").write_text("other\n")
        self.g.time = type("T", (), {"sleep": staticmethod(lambda s: None)})
        self.assertEqual(self.g.main(), 1)

    def test_fault_is_on_disk_in_the_controllers_words(self):
        self.assertTrue(self.g.fault("made up"))
        out = subprocess.run(["python3", str(self.r.staged / "river-charge"), "faults"], env=self.r.env, capture_output=True, text=True)
        self.assertIn("river-charge-guard: made up", out.stdout)
        self.assertIn("blocks charging: made up", out.stdout)

    # --- the strict set: one charge until the controller's own stop ------------------------------

    def disk(self):
        try:
            return dict(w.split("=") for w in self.g.COUNT.read_text().split())
        except FileNotFoundError:
            return None

    def fast(self, looks, step=5, state="charging"):
        """Many looks with the made-up files as they are, but for sensors that never quite stand still; stops at the first finding."""
        base = int((self.r.chip.gauge / "temp").read_text())
        for i in range(looks):
            if i % 100 == 50 and self.r.chip.regs[0x1070] == 0x49:
                (self.r.chip.gauge / "temp").write_text(f"{base + i // 100 % 2}\n")
                for k, kind in enumerate(sorted(self.g.ZONES)):
                    self.r.chip.zone(kind, 30_000 + i // 100 % 2)
            self.t += step
            self.status.write_text(f"state={state}\nwhy=x\nlast_end=unplugged\nat={self.t:.0f}\n")
            found = self.guard.look()
            if found:
                return found

    def rest(self, last_end, state="wait", seconds=20, at=None):
        """Charging off, and what the controller says about it."""
        self.set(state=None, **{"1042": 0})
        for _ in range(seconds // 5):
            self.t += 5
            self.status.write_text(f"state={state}\nwhy=x\nlast_end={last_end}\nat={self.t if at is None else at:.0f}\n")
            self.assertIsNone(self.guard.look())

    def begin(self):
        self.set(**{"1042": 1})
        self.assertIsNone(self.fast(1))

    def steady(self, ua):
        self.r.chip.show()
        (self.r.chip.gauge / "current_now").write_text(f"{ua}\n")

    def test_numbers(self):
        g = self.g
        self.assertEqual((g.RISE, g.BATTERY_MIN, g.BATTERY_MAX, g.BOARD_MAX, g.MAX_UA), (60, 150, 380, 43000, 450000))
        self.assertEqual(g.SETS, {0x3C: (10800, 900, 10800, 900, 4_205_000), 0x49: (86400, 3000, 28800, 900, 4_370_000)})
        self.assertEqual((g.HIGH_UV, g.BATTERY_HIGH, g.BOARD_HIGH, g.APART, g.FAST, g.FAST_S, g.JUMP), (4_200_000, 350, 38_000, 8_000, 15, 300, 20))

    def test_the_clock_goes_on_while_the_phone_sleeps(self):
        self.g.time = type("T", (), {"CLOCK_BOOTTIME": "boottime", "CLOCK_MONOTONIC": "monotonic", "clock_gettime": staticmethod(lambda clock: clock)})
        self.assertEqual(self.real_now(), "boottime")

    def test_time_limit(self):
        self.steady(100_000)
        self.assertIsNone(self.fast(3 * 720))                    # the first look only starts the clock
        found = self.fast(1)
        self.assertEqual(found[0], "limit")
        self.assertIn("180 min, 300 mAh", found[1])

    def test_mah_limit(self):
        self.steady(400_000)                                     # 900 mAh in 2.25 h
        self.assertIsNone(self.fast(1619))
        self.assertEqual(self.fast(3)[0], "limit")
        self.assertAlmostEqual(self.guard.count.s, 8100, delta=6)

    def test_real_time_not_looks(self):
        self.steady(290_000)
        self.fast(1)
        self.assertIsNone(self.fast(1, step=3600))               # a gap: nobody knows its current
        self.assertAlmostEqual(self.guard.count.s, 3600)
        self.assertAlmostEqual(self.guard.count.mah, 450)

    def test_unreadable_stretch_counts_in_full(self):
        self.steady(100_000)
        self.fast(1)
        (self.r.chip.gauge / "current_now").write_text("")
        self.assertIsNone(self.fast(1))
        self.steady(100_000)
        self.assertIsNone(self.fast(1))
        self.assertAlmostEqual(self.guard.count.s, 10)
        self.assertAlmostEqual(self.guard.count.mah, 450 * 10 / 3600)

    def test_a_night_asleep_is_not_a_charge(self):
        self.fast(1)
        self.set(state=None, **{"1042": 0})
        self.t += 8 * 3600
        self.assertIsNone(self.guard.look())
        self.assertEqual(self.guard.count.s, self.g.LOST_S)

    def test_nothing_but_the_own_stop_begins_a_new_count(self):
        self.steady(290_000)
        self.fast(121)
        for last_end, state in (("unplugged", "unplugged"), ("the driver paused the charge: 0 written", "wait"), ("pause to measure the voltage at rest", "wait"),
                                ("the program ends", "wait"), ("stop, sleep or fault file", "stopped"),
                                ("4190 mV while charging", "charging"), ("4190 mV while charging", "fault")):
            with self.subTest(last_end=last_end, state=state):
                self.set(state=None, **{"1042": 1})
                self.fast(1)
                before = self.guard.count.s
                self.assertGreaterEqual(before, 600)
                self.rest(last_end, state)
                self.assertGreaterEqual(self.guard.count.s, before)
                self.again()                                     # and the guard or the phone starts again
                self.assertGreaterEqual(self.guard.count.s, 600)
        self.set(state=None, **{"1042": 1})
        self.fast(1)
        self.rest("4190 mV while charging", at=self.t - 60)      # what it said about the charge before
        self.assertGreaterEqual(self.guard.count.s, 600)
        for last_end, state in (("4190 mV while charging", "wait"), ("about 4131 mV at rest", "wait"), ("battery temperature 35.1 C", "hold")):
            self.set(state=None, **{"1042": 1})
            self.fast(1)
            self.assertIsNotNone(self.disk())
            self.rest(last_end, state)
            self.assertEqual((self.guard.count.s, self.guard.count.mah, self.guard.count.temp, self.disk()), (0, 0, None, None))

    def test_the_words_of_the_own_stop(self):
        """They are the unchanged controller's: every way through top(), and no other end."""
        text = (rig.FIXES / "river-charge.py").read_text()
        tops = re.findall(r'self\.top\(f"(.*?)", age\)', text)
        self.assertEqual(len(tops), 3)
        self.assertEqual(text.count("self.top("), 3)
        for words in tops:
            self.assertTrue(self.g.OWN_STOP.fullmatch(re.sub(r"\{.*?\}", "4190", words)), words)
        ends = re.findall(r'self\.end\(f?"(.*?)"', text)
        self.assertGreater(len(ends), 15)
        for words in ends:
            self.assertFalse(self.g.OWN_STOP.fullmatch(re.sub(r"\{.*?\}", "4190", words)), words)

    def test_a_series_of_full_charges_is_no_fault(self):
        for _ in range(12):                                      # 12 x 2 h
            self.begin()
            self.steady(290_000)
            self.assertIsNone(self.fast(1440))
            self.rest("4190 mV while charging")

    def test_pieces_add_up(self):
        for i in range(20):                                      # 10 min each, every way to begin again in between
            self.begin()
            self.steady(100_000)
            found = self.fast(120)
            if found:
                break
            self.rest("unplugged")
            if i % 2:
                self.again()
        self.assertEqual(found[0], "limit")
        self.assertIn(i, (16, 17))

    def test_killed_in_the_middle(self):
        """What was not on disk yet, and what went on unseen, is counted with a reserve."""
        self.steady(290_000)
        self.fast(12)                                            # 55 s after the first write
        real = self.guard.count.s
        self.assertEqual((self.disk()["s"], self.disk()["on"]), ("0", "1"))
        self.again()
        self.assertGreaterEqual(self.guard.count.s, real + 137)
        self.assertEqual(self.guard.count.mah, self.g.MAX_UA * self.g.LOST_S / 3.6e6)
        self.rest("the program ends")
        after = self.guard.count.s
        self.again(); self.again()                               # with charging off it costs nothing
        self.assertEqual((self.guard.count.s, self.disk()["on"]), (after, "0"))

    def test_at_most_one_write_a_minute(self):
        writes, real = [], os.replace
        def replace(a, b):
            if str(b).endswith("/count"):
                writes.append(self.t)
            real(a, b)
        self.addCleanup(setattr, os, "replace", real)
        os.replace = replace
        self.steady(290_000)
        self.fast(1440)
        self.assertGreaterEqual(min(b - a for a, b in zip(writes, writes[1:])), 60)
        self.assertGreater(len(writes), 115)
        self.rest("unplugged", seconds=3600)
        self.assertLessEqual(len(writes), 123)

    def test_warmer_than_at_the_start(self):
        self.set(temp=200)
        self.assertEqual(self.looks(2), [None] * 2)
        self.set(temp=260)
        self.assertEqual(self.looks(3), [None] * 3)
        self.rest("unplugged"); self.again()                     # still the same charge
        self.set(**{"1042": 1, "temp": 261})
        self.assertEqual(self.looks(2), [None, ("pause", "battery at 26.1 C, 20.0 C at the start of this charge")])
        self.set(temp=261)
        self.rest("4190 mV while charging")
        self.set(**{"1042": 1})
        self.assertEqual(self.looks(3), [None] * 3)              # the next one has its own start

    def test_a_start_after_cooling_has_its_own_temperature(self):
        """The false alarm of 2026-12-26: hours later, in a warmer pocket, and "+6 C" at once."""
        for again in (False, True):
            for seconds, own in ((595, False), (605, True), (8 * 3600, True)):
                with self.subTest(again=again, seconds=seconds):
                    self.guard.count.new()
                    self.set(temp=200, **{"1042": 1})
                    self.steady(290_000)
                    self.fast(121)
                    before = self.guard.count.s
                    self.rest("unplugged", seconds=5)
                    self.t += seconds - 10
                    self.assertIsNone(self.guard.look())
                    self.t += 5
                    if again:
                        self.guard.count.store(False)
                        self.again()
                    self.set(temp=270, **{"1042": 1})
                    self.assertEqual([x and x[0] for x in self.looks(2)], [None, None if own else "pause"])
                    self.assertGreaterEqual(self.guard.count.s, before)      # time and charge still add up
                    self.set(state=None, **{"1042": 0}); self.looks(1)

    # --- the 92 % setting ---------------------------------------------------------------------

    def high(self, uv=4_350_000, **more):
        """The made-up chip shows 75 mV more than uv while charging."""
        self.set(uv=uv - 75_000, **{"1070": 0x49, "1042": 1}, **more)

    def move(self, board=30_000, temp=None):
        for kind in self.g.ZONES:
            self.r.chip.zone(kind, board)
        if temp is not None:
            self.set(state=None, temp=temp)

    def test_92_voltage(self):
        self.high(4_360_000)
        self.assertEqual(self.looks(20), [None] * 20)
        self.high(4_371_000)
        found = self.looks(2)
        self.assertEqual((found[0], found[1][0]), (None, "fault"))
        self.assertIn("voltage", found[1][1])
        self.set(**{"1070": 0x3C, "uv": 4_131_000})              # the other setting keeps its own limit
        self.guard.counts = {}
        self.assertIn("voltage", self.looks(2)[1][1])

    def test_92_count(self):
        self.high(4_100_000); self.steady(290_000)               # from empty, 3000 mAh in 10.3 h below 4.20 V
        self.assertIsNone(self.fast(int(10.3 * 720)))
        self.assertEqual(self.guard.count.high_s, 0)
        self.assertIn("high_mah=0.0", self.g.COUNT.read_text())
        found = self.fast(720)
        self.assertEqual(found[0], "limit")
        self.assertAlmostEqual(self.guard.count.mah, 3000, delta=1)
    def test_92_count_time(self):
        self.high(4_100_000); self.steady(100_000)
        self.assertIsNone(self.fast(24 * 720))
        self.assertEqual(self.fast(2)[0], "pause")               # a weak port is no fault
        self.assertAlmostEqual(self.guard.count.s, 86400, delta=6)
        self.guard.count.rest = 4_160_000
        self.use(4_000_000, -200_000, 900)
        self.assertIsNone(self.guard.count.temp)                 # used down: a new charge
        c = self.counted(s=90_000, mah=3001)
        self.assertEqual(self.fast(1)[0], "limit")

    def test_92_the_battery_sensor(self):
        """It may stand still for hours in a steady room; not while the board gets 1.5 C warmer or cooler."""
        self.high(temp=229)
        for i in range(3 * 720):
            for kind in self.g.ZONES:
                self.r.chip.zone(kind, 28_000 + i % 40)
            self.assertIsNone(self.looks(1)[0])
        for step in (1, -1):
            for again in range(3):                               # and it never becomes a fault
                self.set(state=None, **{"1042": 0}); self.looks(2); self.guard.count.new(); self.high(temp=229)
                for i in range(400):
                    for kind in self.g.ZONES:
                        self.r.chip.zone(kind, 28_000 + step * i * 5)
                    found = self.looks(1)[0]
                    if found:
                        break
                self.assertEqual((found or [None])[0], "pause"); self.assertIn("the battery sensor stands still at 22.9 C", found[1])
                self.assertTrue(299 <= i <= 302, i)

    def test_92_only_where_it_was_asked_for(self):
        for kernel, limit, fine in (("7.1.3-riverX18", "92\n", True), ("7.1.3-riverX18", "75\n", False), ("7.1.3-riverX18", None, False), (rig.X15, "92\n", False)):
            with self.subTest(kernel=kernel, limit=limit):
                self.r.kernel(kernel)
                self.g.LIMIT.write_text(limit) if limit else self.g.LIMIT.unlink()
                self.high()
                found = self.looks(1)[0]
                self.assertEqual((found or [None])[0], None if fine else "fault")
                self.set(**{"1070": 0x3C, "uv": 4_000_000})
                self.assertIsNone(self.looks(1)[0])

    def test_92_another_setting_is_another_charge(self):
        """267 min and 1280 mAh with 4.33 V, then "limit 75": no fault."""
        self.high(4_100_000); self.looks(1)
        self.guard.count.s, self.guard.count.mah = 16000, 1280
        self.rest("the program ends"); self.again()
        self.set(**{"1070": 0x3C, "1042": 1, "uv": 3_950_000})
        self.assertIsNone(self.fast(2))
        self.assertLess(self.guard.count.s, 20)
        self.guard.count.s = 10_000
        self.guard.count.ended = True; (self.g.KEEP / "fault").write_text("x")    # but not past a limit that nobody has cleared
        self.high(4_100_000); self.looks(1)
        self.assertGreaterEqual(self.guard.count.s, 10_000)

    # --- a battery that is used in between ---------------------------------------------------------

    def use(self, uv, ua, seconds):
        self.set(state=None, **{"1042": 0})
        for _ in range(seconds // 5):
            self.t += 5
            (self.r.chip.gauge / "voltage_now").write_text(f"{uv + ua * 38 // 100}\n"); (self.r.chip.gauge / "current_now").write_text(f"{ua}\n")
            self.status.write_text(f"state=unplugged\nwhy=x\nlast_end=unplugged\nat={self.t:.0f}\n")
            self.assertIsNone(self.guard.look())

    def counted(self, s=20_000, mah=1500, high_s=3000, high_mah=300):
        self.high(4_100_000); self.steady(290_000); self.fast(1)
        c = self.guard.count
        c.s, c.mah, c.high_s, c.high_mah = s, mah, high_s, high_mah
        return c

    def test_what_the_battery_gives_is_taken_off(self):
        c = self.counted()
        self.use(4_100_000, -400_000, 3600)
        self.assertAlmostEqual(c.mah, 1100, delta=3); self.assertAlmostEqual(c.s, 20_000 * 1100 / 1500, delta=50)
        self.assertEqual((c.high_s, c.high_mah), (0, 0))
        self.assertLess(float(self.disk()["mah"]), 1160)         # on disk too, at most 50 mAh behind
        c = self.counted()
        self.use(4_100_000, 0, 3600)
        self.assertGreaterEqual(c.mah, 1500)
        c = self.counted()                                       # asleep: nobody saw a current
        self.use(4_100_000, -400_000, 5); self.t += 7200; self.use(4_100_000, -400_000, 5)
        self.assertGreater(c.mah, 1498)

    def test_a_used_battery_begins_anew(self):
        for drop, wait, new in ((59_000, 900, False), (62_000, 900, True), (62_000, 200, False)):
            with self.subTest(drop=drop, wait=wait):
                self.guard.count.new()
                c = self.counted()
                self.use(4_160_000, -200_000, 200)
                self.assertAlmostEqual(c.rest, 4_160_000, delta=10)
                self.guard.count.store(False)
                if wait > 300:
                    self.t += wait - 300
                    self.again(); c = self.guard.count           # the voltage after the charge is on disk
                    self.t += 120
                self.use(4_160_000 - drop, -200_000, 100)
                self.assertEqual(c.temp is None, new)
                self.assertEqual(c.mah < 1, new)

    def test_asleep_soon_after_the_cable_is_out(self):
        """30 s awake, then hours unseen: the first looks count, with a wider margin."""
        for drop, new in ((85_000, False), (95_000, True)):
            with self.subTest(drop=drop):
                self.guard.count.new()
                c = self.counted()
                self.use(4_160_000, -200_000, 30)
                self.assertTrue(c.early); self.assertAlmostEqual(c.rest, 4_160_000, delta=10)
                self.guard.count.store(False); self.assertEqual(self.disk()["early"], "1")
                self.t += 8 * 3600
                self.use(4_160_000 - drop, -200_000, 90)
                self.assertEqual(c.temp is None, new)
        self.guard.count.new(); c = self.counted()               # awake long enough: the settled voltage replaces it
        self.use(4_160_000, -200_000, 100); self.assertTrue(c.early)
        self.use(4_130_000, -200_000, 200); self.assertFalse(c.early); self.assertAlmostEqual(c.rest, 4_130_000, delta=10)

    def test_absurd_readings_take_nothing_off(self):
        for uv, ua in ((4_100_000 + 2_147_000_000 * 38 // 100, -2_147_000_000), (4_100_000 + 3_800_000, -10_000_000), (0, -200_000), (9_000_000, -200_000)):
            c = self.counted()
            self.use(4_160_000, -200_000, 200); before = c.mah
            self.use(uv, ua, 900)
            self.assertEqual((c.mah, c.temp is None), (before, False))

    def test_a_big_load_is_no_used_battery(self):
        c = self.counted()
        self.use(4_160_000, -200_000, 200); self.use(4_000_000, -900_000, 1200)
        self.assertIsNotNone(c.temp)

    def test_a_count_at_its_limit_stays(self):
        for ended, s in ((True, 20_000), (False, self.g.FULL)):
            c = self.counted(s=s); c.ended = ended
            self.use(4_160_000, -200_000, 200); self.use(3_900_000, -200_000, 900)
            self.assertEqual((c.s >= 20_000, c.mah >= 1500, c.temp is None), (True, True, False))

    def test_pulled_early_every_day_is_no_fault(self):
        """From 50 to 80 % and from 75 to 88 %, a month long, used in between, the phone asleep most of the time."""
        for low, high, mah in ((3_860_000, 4_140_000, 890), (4_090_000, 4_220_000, 385)):
            for day in range(30):
                self.high(high); self.steady(290_000)
                self.assertIsNone(self.fast(int(mah / 290 * 720)), day)
                self.use(high - 20_000, -200_000, 300); self.t += 12 * 3600; self.use(low, -200_000, 300)
    def test_92_the_last_part_has_its_own_limits(self):
        for ua, seconds in ((100_000, 28800), (290_000, 900 / 290 * 3600)):
            with self.subTest(ua=ua):
                self.guard.count.new()
                self.set(state=None, **{"1042": 0}); self.looks(1)
                self.high(4_100_000); self.steady(ua)
                self.assertIsNone(self.fast(720))
                self.high(4_300_000); self.steady(ua)
                begin = self.t
                self.assertIsNone(self.fast(int(seconds / 5) - 3))
                self.again()                                     # over a restart, with the reserve for what nobody saw
                found = self.fast(6)
                self.assertEqual(found[0], "limit")
                self.assertAlmostEqual(self.t - begin, seconds, delta=30)

    def test_92_cooler_in_the_last_part(self):
        self.high(4_190_000)
        self.guard.count.temp = 340
        for low, high, change, word in ((350, 351, lambda x: self.set(state=None, temp=x), "battery at 35.1 C"),
                                        (38_000, 38_001, lambda x: self.r.chip.zone("chg-thermal", x), "chg-thermal at 38.001 C")):
            with self.subTest(word=word):
                self.move(33_000, 340)
                self.guard.temps.clear()
                change(high)
                self.high(4_190_000)
                self.assertEqual(self.looks(4), [None] * 4)      # not above 4.20 V
                change(low)
                self.high()
                self.assertEqual(self.looks(4), [None] * 4)
                change(high)
                self.assertEqual(self.looks(2), [None, ("pause", word)])

    def test_92_fast_warming(self):
        self.high()
        self.move(29_000, 270)
        self.assertEqual(self.looks(70), [None] * 70)
        for i in range(14):                                      # 1.4 C in 5 min: fine
            self.set(temp=271 + i)
            self.assertEqual(self.looks(4), [None] * 4)
        self.set(temp=286)
        self.assertEqual(self.looks(1)[0], ("pause", "battery went from 27.0 to 28.6 C within 5 min"))
        self.high(4_190_000)
        self.assertEqual(self.looks(2), [None] * 2)

    def test_92_slow_warming_is_fine(self):
        self.high()
        for i in range(40):                                      # 4 C in 40 min
            self.move(29_000 + 100 * i, 270 + i)
            self.assertEqual(self.looks(12), [None] * 12, i)

    def test_92_jump(self):
        for to in (249, 291):
            self.high(temp=270); self.guard.temps.clear(); self.move(28_000)
            self.assertEqual(self.looks(3), [None] * 3)
            self.set(temp=to)
            self.assertEqual(self.looks(1)[0], ("pause", f"the battery sensor jumped from 27.0 to {to / 10} C"))

    def test_92_sensors_apart(self):
        for board in (35_001, 18_999):
            self.guard.temps.clear(); self.guard.counts = {}
            self.high(temp=270)
            self.move(28_000); self.r.chip.zone("pa-thermal", 35_000 if board > 27_000 else 19_000)
            self.assertEqual(self.looks(3), [None] * 3)
            self.r.chip.zone("pa-thermal", board)
            found = self.looks(2)
            self.assertIsNone(found[0]); self.assertEqual(found[1][0], "pause"); self.assertIn("do not agree", found[1][1])
        self.high(4_190_000)
        self.assertEqual(self.looks(2), [None] * 2)

    def test_92_a_sensor_that_stands_still(self):
        """20 min with one and the same value above 4.20 V: a pause; still the same the next time: a fault."""
        for dead in sorted(self.g.ZONES):
            with self.subTest(dead=dead):
                self.set(state=None, **{"1042": 0}); self.looks(1); self.guard.count.new()
                self.guard.stood.clear()
                def go(looks, dead, uv=4_350_000):
                    for i in range(looks):
                        for kind in self.g.ZONES - {dead}:
                            self.r.chip.zone(kind, 28_001 + i % 40)
                        if dead:
                            self.r.chip.zone(dead, 28_000)
                        self.high(uv, temp=271 + i // 60 % 2)
                        found = self.looks(1)[0]
                        if found:
                            return i, found
                    return None
                self.assertIsNone(go(500, dead, 4_190_000))      # not judged there, and does not count for later
                i, found = go(300, dead)
                self.assertGreaterEqual(i, 239)
                self.assertEqual(found[0], "pause"); self.assertIn(f"the sensor {dead} stands still", found[1])
                self.set(state=None, **{"1042": 0}); self.looks(10)
                self.assertEqual(go(300, dead)[1][0], "fault")
                self.guard.stood.clear(); self.guard.still.clear()
                self.assertEqual(go(300, dead)[1][0], "pause")
                self.assertIsNone(go(200, None))                 # it moves again: forgotten
                self.assertIsNone(go(120, dead))
                self.high(4_190_000); self.assertIsNone(self.looks(1)[0])      # a dip does not hide it
                self.high(); self.assertEqual(go(130, dead)[1][0], "pause")
                self.assertIsNone(go(200, None))
                self.assertEqual(go(300, dead)[1][0], "pause")
    def test_a_count_from_before_the_92(self):
        self.g.COUNT.write_text("s=600 mah=50.0 temp=270 on=0 ended=0\n")
        self.again()
        self.set(**{"1042": 1})
        self.assertIsNone(self.fast(1))
        self.assertEqual((self.guard.count.s, self.guard.count.high_s), (600, 0))

    def limit(self):
        self.g.zero = lambda: self.set(state=None, **{"1042": 0})
        self.guard.count.s = self.g.SETS[0x3C].s
        found = self.fast(1)
        self.assertEqual(found[0], "limit")
        self.assertFalse(self.guard.act(*found))
        self.assertIn("without the controller's own stop", (self.g.KEEP / "fault").read_text())

    def test_after_a_limit_only_a_cleared_fault_begins_anew(self):
        self.limit()
        self.assertEqual((self.disk()["ended"], self.disk()["on"]), ("1", "0"))
        self.again()
        self.set(**{"1042": 1})
        self.assertEqual(self.fast(1)[0], "limit")               # the fault still stands
        self.set(state=None, **{"1042": 0})
        (self.g.KEEP / "fault").unlink()
        self.again()
        self.set(**{"1042": 1})
        self.assertIsNone(self.fast(1))
        self.assertLess(self.guard.count.s, 10)
        self.assertEqual(self.disk()["ended"], "0")

    def test_another_fault_cleared_does_not_begin_anew(self):
        self.steady(100_000)
        self.fast(121)
        self.g.zero = lambda: self.set(state=None, **{"1042": 0})
        self.guard.act("fault", "made up")
        (self.g.KEEP / "fault").unlink()
        self.again()
        self.begin()
        self.assertGreaterEqual(self.guard.count.s, 600)

    def test_limit_whose_fault_did_not_reach_the_disk(self):
        real, self.g.fault = self.g.fault, lambda why: False
        self.g.zero = lambda: self.set(state=None, **{"1042": 0})
        self.guard.count.s = self.g.SETS[0x3C].s
        self.assertFalse(self.guard.act(*self.fast(1)))
        self.g.fault = real
        self.again()
        self.set(**{"1042": 1})
        self.assertEqual(self.fast(1)[0], "limit")

    def test_spoilt_count_is_a_full_one(self):
        for text in ("", "s=1", "s=nan mah=0 temp=270 on=0 ended=0", "s=-5 mah=0 temp=270 on=0 ended=0",
                     "s=1 mah=0 temp=99999999 on=0 ended=0", "s=1 mah=0 temp=-1 on=0 ended=0"):
            with self.subTest(text=text):
                self.g.COUNT.write_text(text)
                self.again()
                self.set(**{"1042": 1})
                found = self.fast(1)
                self.assertEqual((found or [None])[0], "limit")
                self.assertIn("had its time", found[1])

    def test_count_that_cannot_be_written(self):
        self.g.COUNT.with_name("count.new").mkdir()
        self.assertIsNone(self.fast(1))
        self.assertIn("2 looks failed in a row", self.fast(1)[1])


if __name__ == "__main__":
    unittest.main()
