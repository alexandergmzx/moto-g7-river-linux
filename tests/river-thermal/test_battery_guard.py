#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Exercise River's battery guard using a fixture and mocked commands."""
from pathlib import Path
import subprocess
import tempfile
import unittest

GUARD = Path(__file__).resolve().parents[2] / "scripts/river-batt-guard.sh"


def run_guard(voltage, current, temp, usb, dry=False, samples=3):
    with tempfile.TemporaryDirectory() as directory:
        base = Path(directory)
        source = GUARD.read_text()
        prelude = """
calls=0
LIMIT=@SAMPLES@
logger() { :; }
sync() { :; }
systemctl() { printf '%s\n' "$*" >> "$D/actions"; }
sleep() {
    calls=$((calls + 1))
    if [ "$calls" -ge "$LIMIT" ]; then exit 0; fi
}
"""
        program = prelude.replace("@SAMPLES@", str(samples)) + source.replace("/sys/", str(base / "sys") + "/").replace(
            "D=/tmp/battguard", "D=" + str(base / "logs")
        )
        gauge = base / "sys/class/power_supply/qcom-qg"
        gauge.mkdir(parents=True)
        for key, value in (("voltage_now", voltage), ("current_now", current), ("temp", temp)):
            if value is not None:
                (gauge / key).write_text(str(value))
        if usb is not None:
            adc = base / "sys/bus/iio/devices/iio:device0"
            adc.mkdir(parents=True)
            (adc / "in_voltage_usb_in_v_div_16_input").write_text(str(usb))
        cmd = ["sh", "-s", "--", "-u", "test-window.service"]
        if dry:
            cmd.append("-n")
        subprocess.run(cmd, input=program, text=True, check=True,
                       timeout=5, capture_output=True)
        actions_path = base / "logs/actions"
        actions = actions_path.read_text().splitlines() if actions_path.exists() else []
        logs = base / "logs"
        trips = logs / ("STOP.dry" if dry else "STOP")
        events = (logs / ("events.dry" if dry else "events")).read_text()
        return actions, events, trips.read_text() if trips.exists() else None


class BatteryGuardTests(unittest.TestCase):
    STOP = ["--no-block stop test-window.service"]

    def test_normal_unplugged(self):
        actions, events, trips = run_guard(4_000_000, -100_000, 250, 0)
        self.assertEqual(actions, [])
        self.assertIn("start unit=test-window.service", events)
        self.assertIsNone(trips, "STOP file must exist only after a trip")

    def test_signal_is_not_a_trip(self):
        source = GUARD.read_text()
        self.assertIn("trap guard_end TERM INT HUP", source)
        end = source.split("guard_end() {", 1)[1].split("}", 1)[0]
        self.assertNotIn("trip", end.replace("not a trip", ""))

    def test_high_temperature_stops_test(self):
        actions, _, trips = run_guard(4_000_000, -100_000, 421, 5_000_000)
        self.assertEqual(actions, self.STOP)
        self.assertIn("STOP:", trips)

    def test_persistent_heat_on_battery_powers_off(self):
        self.assertEqual(run_guard(4_000_000, -100_000, 421, 0, samples=2)[0], self.STOP)
        self.assertEqual(run_guard(4_000_000, -100_000, 421, 0)[0], self.STOP + ["poweroff"])

    def test_three_missing_samples_stop_test(self):
        actions, _, trips = run_guard(4_000_000, -100_000, None, 5_000_000, samples=8)
        self.assertEqual(actions, self.STOP)
        self.assertIn("3 failed reads", trips)

    def test_blind_guard_on_battery_powers_off(self):
        self.assertEqual(run_guard(4_000_000, -100_000, None, 0, samples=5)[0], self.STOP)
        actions, _, trips = run_guard(4_000_000, -100_000, None, 0, samples=6)
        self.assertEqual(actions, self.STOP + ["poweroff"])
        self.assertIn("6 failed reads", trips)

    def test_zero_current_on_battery_still_powers_off(self):
        # the gauge under test may report 0 mA unplugged; the USB ADC decides
        self.assertEqual(run_guard(3_500_000, 0, 250, 0)[0], self.STOP + ["poweroff"])
        self.assertEqual(run_guard(3_500_000, 0, 250, 5_000_000)[0], self.STOP)
        self.assertEqual(run_guard(3_500_000, 0, 250, None)[0], self.STOP)

    def test_positive_current_never_powers_off(self):
        self.assertEqual(run_guard(3_500_000, 100_000, 250, 0)[0], self.STOP)

    def test_critical_discharge_requires_confirmed_usb_absence(self):
        expected = ["--no-block stop test-window.service"]
        for usb in (None, 5_000_000):
            with self.subTest(usb=usb):
                self.assertEqual(run_guard(3_550_000, -100_000, 250, usb)[0], expected)
        self.assertEqual(run_guard(3_550_000, -100_000, 250, 0)[0],
                         expected + ["poweroff"])

    def test_dry_run_records_without_acting(self):
        actions, events, trips = run_guard(3_550_000, -100_000, 250, 0, dry=True)
        self.assertEqual(actions, [])
        self.assertIn("POWEROFF:", trips)
        self.assertIn("POWEROFF:", events)


if __name__ == "__main__":
    unittest.main()
