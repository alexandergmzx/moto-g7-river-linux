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
        self.g.KEEP.mkdir()
        self.again()
        self.status = self.r.root / "run/river-charge/status"
        self.status.parent.mkdir()
        self.set(**{"1042": 1, "1061": 6})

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
            self.assertEqual(self.looks(1)[0], ("fault", f"setting {register} is {value:02x}, not {before:02x}"))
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
        """Many looks with the made-up files as they are; stops at the first finding."""
        for _ in range(looks):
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
        self.assertEqual((g.CHARGE_S, g.CHARGE_MAH, g.RISE, g.BATTERY_MIN, g.BATTERY_MAX, g.BOARD_MAX, g.MAX_UA), (10800, 900, 60, 150, 380, 43000, 450000))
        self.assertLessEqual(g.MAX_UV, 4_205_000)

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
                                ("the program ends", "wait"), ("none since this program started", "hold"), ("stop, sleep or fault file", "stopped"),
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
        for last_end in ("4190 mV while charging", "about 4131 mV at rest"):
            self.set(state=None, **{"1042": 1})
            self.fast(1)
            self.assertIsNotNone(self.disk())
            self.rest(last_end)
            self.assertEqual((self.guard.count.s, self.guard.count.mah, self.guard.count.temp, self.disk()), (0, 0, None, None))

    def test_the_words_of_the_own_stop(self):
        """They are the unchanged controller's: every way through top(), and no other end."""
        text = (rig.FIXES / "river-charge.py").read_text()
        tops = re.findall(r'self\.top\(f"(.*?)", age\)', text)
        self.assertEqual(len(tops), 2)
        self.assertEqual(text.count("self.top("), 2)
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
        self.assertLessEqual(len(writes), 122)

    def test_warmer_than_at_the_start(self):
        self.set(temp=200)
        self.assertEqual(self.looks(2), [None] * 2)
        self.set(temp=260)
        self.assertEqual(self.looks(3), [None] * 3)
        self.rest("unplugged"); self.again()                     # still the same charge
        self.set(**{"1042": 1, "temp": 261})
        self.assertEqual(self.looks(2), [None, ("limit", "battery at 26.1 C, 20.0 C at the start of this charge")])
        self.set(temp=261)
        self.rest("4190 mV while charging")
        self.set(**{"1042": 1})
        self.assertEqual(self.looks(3), [None] * 3)              # the next one has its own start

    def limit(self):
        self.g.zero = lambda: self.set(state=None, **{"1042": 0})
        self.guard.count.s = self.g.CHARGE_S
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
        self.guard.count.s = self.g.CHARGE_S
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
