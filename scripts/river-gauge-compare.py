#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Compare the kernel charge counter with sampled current during unplugged runs.

Input is either the host telemetry log (river-thermal-log.py JSON lines) or, with
--phone, the on-phone sampler file (lines: uptime_s current_uA counter_uAh usb_uV).
The phone sampler reads every second, independently of SSH, so it is the better
reference; host rows are taken inside the logger's own SSH session.

The kernel advances charge_counter only when its follow poll runs, so a window is
trimmed to start and end at rows where the counter has just changed. A rise in the
counter while unplugged is an OCV re-anchor (counter reset) and splits the window.
"""
import argparse
from datetime import datetime
import json
from pathlib import Path

MAX_GAP_SECONDS = 90
PHONE_MAX_GAP_SECONDS = 3
USB_ABSENT_UV = 4_500_000   # same rule as river-batt-guard.sh


def unplugged(usb_uv):
    return 0 <= usb_uv < USB_ABSENT_UV


def host_rows(lines):
    """Yield (seconds, row) for valid unplugged host rows, None for a break."""
    for line in lines:
        row = json.loads(line)
        valid = (
            row.get("follow_current") == "Y"
            and row.get("charger_module") == 0
            and all(isinstance(row.get(k), int) for k in
                    ("usb_uv", "current_now", "charge_counter", "uptime"))
            and unplugged(row["usb_uv"])
        )
        if not valid:
            yield None
            continue
        stamp = datetime.fromisoformat(row["timestamp"]).timestamp()
        yield stamp, row


def phone_rows(lines):
    for line in lines:
        parts = line.split()
        try:
            uptime, current, counter, usb = float(parts[0]), *map(int, parts[1:4])
        except (ValueError, IndexError):
            yield None
            continue
        if not unplugged(usb):
            yield None
            continue
        yield uptime, {"uptime": uptime, "current_now": current,
                       "charge_counter": counter, "usb_uv": usb}


def breaks(previous, item, max_gap):
    (last_stamp, last), (stamp, row) = previous, item
    return (not 0 < stamp - last_stamp <= max_gap
            or row["uptime"] <= last["uptime"]
            or row.get("kernel") != last.get("kernel")
            or row["charge_counter"] > last["charge_counter"])


def segments(rows, max_gap):
    segment = []
    for item in rows:
        if item is None or (segment and breaks(segment[-1], item, max_gap)):
            if len(segment) >= 2:
                yield segment
            segment = []
        if item is not None:
            segment.append(item)
    if len(segment) >= 2:
        yield segment


def trim(segment):
    """Keep the span between the first and last row where the counter just changed."""
    steps = [n for n in range(1, len(segment))
             if segment[n][1]["charge_counter"] != segment[n - 1][1]["charge_counter"]]
    if len(steps) < 2:
        return None
    return segment[steps[0]:steps[-1] + 1]


def compare(segment):
    (first_time, first), (last_time, last) = segment[0], segment[-1]
    integrated = sum((a["current_now"] + b["current_now"]) * (t2 - t1)
                     / 7200 for (t1, a), (t2, b) in zip(segment, segment[1:]))
    interval = max(t2 - t1 for (t1, _), (t2, _) in zip(segment, segment[1:]))
    peak = max(abs(row["current_now"]) for _, row in segment)
    return {"elapsed": last_time - first_time, "samples": len(segment),
            "integrated": integrated,
            "counter": last["charge_counter"] - first["charge_counter"],
            # each trimmed endpoint is known only to within one sample interval
            "bound": 2 * interval * peak / 3600}


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("log", type=Path)
    parser.add_argument("--phone", action="store_true",
                        help="the log is the on-phone 1 s sampler file")
    args = parser.parse_args()
    found = False
    with args.log.open() as log:
        rows = phone_rows(log) if args.phone else host_rows(log)
        gap = PHONE_MAX_GAP_SECONDS if args.phone else MAX_GAP_SECONDS
        for segment in segments(rows, gap):
            span = trim(segment)
            if span is None:
                continue
            found = True
            r = compare(span)
            print(f"window at {span[0][0]:.0f}  {r['elapsed']:.0f} s  {r['samples']} samples")
            print(f"  sampled current {r['integrated']:+.1f} µAh  kernel {r['counter']:+d} µAh"
                  f"  endpoint bound ±{r['bound']:.1f} µAh")
    if not found:
        print("No comparable unplugged windows (need two counter steps within one window).")
    print("Gaps, USB, reboots and counter re-anchors break windows. Suspended time is not"
          " compared; use the kernel's sleep counters with the anchor count for that.")
    if not args.phone:
        print("Host rows are sampled inside the logger's SSH session: treat this as a"
              " sign and size check, not an accuracy reference.")


if __name__ == "__main__":
    main()
