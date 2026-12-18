#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Summarize an overnight River JSONL log, preserving telemetry gaps."""
import argparse
from collections import Counter
from datetime import datetime
import json
from pathlib import Path


def report(path):
    alerts = Counter()
    kernels = Counter()
    values = {}
    first = last = None
    total = reachable = 0
    last_success = None
    largest_gap = 0
    with path.open() as stream:
        for line in stream:
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                alerts["incomplete record"] += 1
                continue
            first = first or row["timestamp"]
            last = row["timestamp"]
            total += 1
            alerts.update(row["issues"])
            kernels[row.get("kernel", "unreachable")] += 1
            if "kernel" in row:
                received_at = datetime.fromisoformat(row["timestamp"])
                if last_success is not None:
                    largest_gap = max(largest_gap, (received_at - last_success).total_seconds())
                last_success = received_at
                reachable += 1
            for key, value in row.items():
                if isinstance(value, int) and key != "uptime":
                    values.setdefault(key, []).append(value)
    print("# River overnight telemetry")
    print(f"\n{total} observations from {first} to {last} (UTC).")
    print(f"{reachable} successful SSH samples and {total - reachable} unreachable samples.")
    if last_success is not None:
        print(f"Longest interval between successful samples was {largest_gap:.0f} seconds.")
        print(f"Last successful sample at {last_success.isoformat()} (UTC).")
        trailing = (datetime.fromisoformat(last) - last_success).total_seconds()
        if trailing > 0:
            print(f"Log ends with {trailing:.0f} seconds of unavailable telemetry.")
    for kernel, count in kernels.items():
        print(f"\n- {kernel} — {count} observations")
    print("\n| Channel | Samples | Minimum | Maximum |")
    print("| --- | ---: | ---: | ---: |")
    for key, data in sorted(values.items()):
        divisor, unit = 1, ""
        if key == "temp":
            divisor, unit = 10, "°C"
        elif key.endswith("-thermal") or key == "qcom-qg":
            divisor, unit = 1000, "°C"
        elif key in ("voltage_now", "usb_uv"):
            divisor, unit = 1000000, "V"
        elif key in ("current_now", "current_avg"):
            divisor, unit = 1000, "mA"
        elif key in ("charge_counter", "charge_now"):
            divisor, unit = 1000, "mAh"
        print(f"| {key} {unit} | {len(data)} | {min(data)/divisor:g} | {max(data)/divisor:g} |")
    print("\n## Flagged samples\n")
    if not alerts:
        print("None recorded.")
    for issue, count in alerts.most_common():
        print(f"- {issue} — {count}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    report(parser.parse_args().log)
