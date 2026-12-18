#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Synthetic replays for scripts/river-gauge-compare.py."""
from datetime import datetime, timedelta, timezone
import importlib.util
import json
from pathlib import Path
import unittest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts/river-gauge-compare.py"
spec = importlib.util.spec_from_file_location("compare", SCRIPT)
compare = importlib.util.module_from_spec(spec)
spec.loader.exec_module(compare)

T0 = datetime(2026, 12, 17, tzinfo=timezone.utc)


def host_line(t, counter, current=-100_000, usb=0, uptime=None):
    return json.dumps({"timestamp": (T0 + timedelta(seconds=t)).isoformat(),
                       "follow_current": "Y", "charger_module": 0, "kernel": "k",
                       "usb_uv": usb, "current_now": current, "charge_counter": counter,
                       "uptime": 1000 + t if uptime is None else uptime})


def polled(t, poll=30, current=-100_000, offset=0):
    """Counter as the kernel shows it: updated only at poll instants."""
    last_poll = (t - offset) // poll * poll + offset
    return round(current * max(last_poll, 0) / 3600)


def windows(lines, phone=False):
    rows = compare.phone_rows(lines) if phone else compare.host_rows(lines)
    gap = compare.PHONE_MAX_GAP_SECONDS if phone else compare.MAX_GAP_SECONDS
    out = []
    for segment in compare.segments(rows, gap):
        span = compare.trim(segment)
        if span:
            out.append(compare.compare(span))
    return out


class CompareTests(unittest.TestCase):
    def test_poll_lag_is_trimmed_away(self):
        # 100 mA steady; the counter moves every 30 s but samples are every 5 s
        lines = [host_line(t, polled(t, offset=7)) for t in range(0, 600, 5)]
        [r] = windows(lines)
        self.assertLessEqual(abs(r["integrated"] - r["counter"]), r["bound"])
        self.assertLess(abs(r["integrated"] - r["counter"]), 300)

    def test_counter_reanchor_splits_window(self):
        lines = [host_line(t, polled(t)) for t in range(0, 300, 5)]
        lines += [host_line(t, polled(t - 300)) for t in range(300, 600, 5)]   # reset to 0
        self.assertEqual(len(windows(lines)), 2)

    def test_usb_present_or_residual_vbus(self):
        on_usb = [host_line(t, polled(t), usb=5_000_000) for t in range(0, 300, 5)]
        self.assertEqual(windows(on_usb), [])
        residual = [host_line(t, polled(t), usb=1_200_000) for t in range(0, 300, 5)]
        self.assertEqual(len(windows(residual)), 1)

    def test_zero_current_still_counts_as_unplugged(self):
        lines = [host_line(t, polled(t), current=0) for t in range(0, 300, 5)]
        [r] = windows(lines)
        self.assertEqual(r["integrated"], 0)
        self.assertLess(r["counter"], 0)   # the mismatch must be visible, not hidden

    def test_reboot_and_gap_split(self):
        lines = [host_line(t, polled(t)) for t in range(0, 300, 5)]
        lines += [host_line(t, polled(t), uptime=t - 290) for t in range(300, 600, 5)]
        self.assertEqual(len(windows(lines)), 2)
        gap = [host_line(t, polled(t)) for t in list(range(0, 300, 5)) + list(range(400, 700, 5))]
        self.assertEqual(len(windows(gap)), 2)

    def test_phone_sampler(self):
        lines = [f"{1000 + t}.00 -100000 {polled(t, offset=3)} 12000" for t in range(0, 600)]
        lines.insert(200, "garbage")
        lines.append(f"1700.00 -100000 {polled(700)} 12000")   # suspend gap
        [first, second] = windows(lines, phone=True)
        for r in (first, second):
            self.assertLessEqual(abs(r["integrated"] - r["counter"]), r["bound"])

    def test_single_counter_step_is_not_a_window(self):
        lines = [host_line(t, polled(t)) for t in range(25, 45, 5)]
        self.assertEqual(windows(lines), [])


if __name__ == "__main__":
    unittest.main()
