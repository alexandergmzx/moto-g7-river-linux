#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Exercise River telemetry fault handling without a connected phone."""
import runpy
from pathlib import Path
import unittest

monitor = runpy.run_path(str(Path(__file__).resolve().parents[2] / "scripts/river-thermal-log.py"))
flags = monitor["flags"]
sample = dict.fromkeys(monitor["REQUIRED"], 0)
sample.update(voltage_now=3980000, current_now=-10000, temp=266, usb_uv=5000000,
              touch=1, uptime=360, capacity=65)
sample["qcom-qg"] = 26600


class MonitorTests(unittest.TestCase):
    def test_baseline(self):
        self.assertEqual(flags(sample, None), [])

    def test_missing_channels(self):
        for channel in monitor["REQUIRED"]:
            with self.subTest(channel=channel):
                row = sample.copy()
                del row[channel]
                self.assertIn("missing:" + channel, flags(row, sample))

    def test_sensor_disagreement(self):
        row = dict(sample, temp=299)
        self.assertIn("battery temperature disagreement", flags(row, None))

    def test_faults(self):
        for key, value, expected in (
            ("charger_module", 1, "unexpected charger module"),
            ("voltage_now", 3400000, "low battery"),
            ("usb_uv", 0, "USB voltage low"),
            ("touch", 0, "touchscreen missing"),
            ("uptime", 5, "boot or sampling gap"),
            ("temp", 420, "battery temperature outside monitoring range"),
        ):
            with self.subTest(channel=key):
                self.assertIn(expected, flags({**sample, key: value}, sample))

    def test_unplugged_run(self):
        row = dict(sample, usb_uv=0, guard="active", guard_trip=0)
        self.assertEqual(flags(row, None, unplugged=True), [])
        self.assertEqual(flags(dict(row, usb_uv=5000000), None, unplugged=True),
                         ["USB present"])
        self.assertEqual(flags(dict(row, guard="inactive"), None, unplugged=True),
                         ["battery guard not running"])
        self.assertEqual(flags(dict(row, guard_trip=1), None, unplugged=True),
                         ["battery guard tripped"])

    def test_trip_flagged_on_usb_too(self):
        self.assertEqual(flags(dict(sample, guard_trip=1), None), ["battery guard tripped"])

    def test_rapid_rise(self):
        row = dict(sample, uptime=390, temp=290)
        row["qcom-qg"] = 29000
        self.assertEqual(flags(row, sample), ["rapid battery temperature rise"])


if __name__ == "__main__":
    unittest.main()
