#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""scripts/river-rest-voltage.py: table, uncertainty, raw words and a synthetic run folder."""
import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts/river-rest-voltage.py"
spec = importlib.util.spec_from_file_location("rest", SCRIPT)
rest = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rest)
TABLE = rest.load_table(rest.TABLE.read_text())


def snap(label, up, words):
    return f"== {label} uptime {up}\ni_fifo_raw {words}\nsuspend_success 0\n"


class Voltage(unittest.TestCase):
    def test_table_is_the_25_degree_one(self):
        self.assertEqual(len(TABLE), 56)
        for uv, pct in ((4380000, 100), (4050100, 72), (3851400, 50), (2772100, 0)):
            self.assertAlmostEqual(rest.percent(TABLE, uv / 1e6), pct)
        self.assertAlmostEqual(rest.percent(TABLE, 4.04025), 71)
        self.assertEqual(rest.percent(TABLE, 4.5), 100)
        self.assertEqual(rest.percent(TABLE, 2.0), 0)

    def test_used_and_bounds(self):
        # 72 % to 60 %: 12 % of 3000 mAh = 360 mAh; over 6 h = 60 mA
        p, mah, ma = rest.used(TABLE, 4050100 / 1e6, 3941000 / 1e6, 6)
        self.assertAlmostEqual(p[0], 12)
        self.assertAlmostEqual(mah[0], 360)
        self.assertAlmostEqual(ma[0], 60)
        # +5 mV: up 5/20.0 of 2 % above 72 %, down 5/23.4 of 2 % below 60 %
        self.assertAlmostEqual(p[2], 12 + 2 * 5 / 20.0 + 2 * 5 / 23.4)
        self.assertLess(p[1], 12)

    def test_standby_candidates_are_separate_after_8_h(self):
        high30 = rest.used(TABLE, 4.09, 4.010, 8)[2][2]
        low51, high51 = rest.used(TABLE, 4.09, 3.960, 8)[2][1:]
        low84 = rest.used(TABLE, 4.09, 3.875, 8)[2][1]
        self.assertLess(high30, low51)
        self.assertLess(high51, low84)


class Words(unittest.TestCase):
    def test_sign_and_scale(self):
        self.assertAlmostEqual(rest.signed_ma("0150"), 336 * 0.152588)
        self.assertAlmostEqual(rest.signed_ma("ff38"), -200 * 0.152588)

    def test_sleep_median_ignores_awake_slots(self):
        text = (snap("T0", 100, "0000 " * 7 + "0000") + snap("before sleep 540", 400, "0300 0310 0305 8000 0000 0000 0000 0000")
                + snap("after sleep 540", 941, "0300 0150 0151 0150 0150 0150 0150 014f"))
        (s,) = rest.sleeps(text)
        self.assertAlmostEqual(s["ma"], 336 * 0.152588)
        self.assertEqual((s["new"], s["slept"]), (7, 541))

    def test_no_current_without_samples(self):
        for words, slept in (("torn", 541), ("bad", 541), ("off", 541), ("0000 " * 8, 541),
                             ("0150 " * 8, 120), ("8000 " * 6 + "0150 0150", 541)):
            (s,) = rest.sleeps(snap("before sleep 1", 0, "0000 " * 8) + snap("after sleep 1", slept, words))
            self.assertIsNone(s["ma"], words)


class Run(unittest.TestCase):
    def folder(self, t, hold_s=3600, hold_ua=0):
        d = Path(t)
        (d / "phases.log").write_text(
            "1 ARMED old\n2 T0 old\n3 USB_BACK\n10 ARMED floor=1\n4000 T0 unplugged usb=0\n"
            "25600 USB_BACK\n29300 REST_DONE\n")
        rows = [f"{up} armed {4050100 + max(0, 3000 - up)} 0 250 5000000" for up in range(60, 3990, 61)]
        rows += [f"{25610 + s} hold {3941000 - max(0, 3000 - s) * 10} {hold_ua} 250 5000000"
                 for s in range(0, hold_s + 1, 65)]
        (d / "rest.txt").write_text("\n".join(rows) + "\n")
        (d / "samples.txt").write_text("".join(f"{up} -100000 -480 100000 71 disabled\n" for up in range(4000, 4300)))
        (d / "snapshots.log").write_text(snap("before sleep 18000", 5000, "0000 " * 8)
                                         + snap("after sleep 18000", 23000, "0150 " * 8))
        return subprocess.run([sys.executable, "-I", str(SCRIPT), t], capture_output=True, text=True)

    def test_whole_folder(self):
        with tempfile.TemporaryDirectory() as t:
            r = self.folder(t)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("rest voltage 4.0501 V -> 3.9410 V (109 mV) in 6.00 h", r.stdout)
        self.assertIn("mean current    60.0 mA", r.stdout)
        # 360 mAh minus 1 h awake at 100 mA = 260 mAh in 5 h
        self.assertIn("asleep 5.00 h: 52.0 mA", r.stdout)
        self.assertIn("51.3 mA  new 8", r.stdout)
        self.assertNotIn("SHORT", r.stdout)

    def test_short_rest_is_flagged_and_current_is_refused(self):
        with tempfile.TemporaryDirectory() as t:
            self.assertIn("SHORT: still settling", self.folder(t, hold_s=900).stdout)
        with tempfile.TemporaryDirectory() as t:
            self.assertIn("no rest voltage before and after", self.folder(t, hold_ua=-60000).stdout)

    def test_load_peaks_do_not_end_the_rest(self):
        def log(currents, usb=5_000_000):
            return "".join(f"{60 * n} hold {3_900_000 if ua else 3_950_000} {ua} 250 {usb}\n"
                           for n, ua in enumerate(currents))
        calm = [0] * 30
        # single peaks (about 2 % of the rows on USB), also in the last row
        self.assertEqual(rest.rest_voltage(log(calm + [-20141] + calm + [-9000]), "hold", 0, 1e9), (3.95, 6, 3600))
        # a lasting load does end it, and so does a missing cable
        self.assertEqual(rest.rest_voltage(log(calm + [-20141] * 3 + [0] * 4), "hold", 0, 1e9)[2], 180)
        self.assertIsNone(rest.rest_voltage(log(calm + [-20141] * 3), "hold", 0, 1e9))
        self.assertIsNone(rest.rest_voltage(log(calm, usb=100_000), "hold", 0, 1e9))

    def test_incomplete_run(self):
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / "phases.log").write_text("10 ARMED x\n20 T0 y\n")
            r = subprocess.run([sys.executable, "-I", str(SCRIPT), t], capture_output=True, text=True)
        self.assertEqual(r.returncode, 1)


if __name__ == "__main__":
    unittest.main()
