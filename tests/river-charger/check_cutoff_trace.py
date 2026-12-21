#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Check temporal evidence from a supervised River watchdog cutoff test."""
import argparse
import re
from pathlib import Path

EVENT = re.compile(r"\s(\d+\.\d+): (tracing_mark_write|regmap_reg_write|river_cutoff_update): (.*)$")
SAMPLE = re.compile(r"river_cutoff_sample current_ua=(-?\d+) usb_uv=(\d+|X)")  # X: not read (2026-12-21)
WRITE = re.compile(r"0-02 reg=1042 val=([0-9a-f]+)")
ATTEMPT = re.compile(r"\([^)]*\) reg=0x1042 mask=0x([0-9a-f]+) val=0x([0-9a-f]+)")
RECORDS = re.compile(r"entries-in-buffer/entries-written:\s*(\d+)/(\d+)")


def verify(trace):
    stats = RECORDS.search(trace)
    if not stats or stats[1] != stats[2]:
        raise ValueError("Trace is missing its buffer header or lost events")
    markers = []
    samples = []
    writes = []
    attempts = []
    for line in trace.splitlines():
        event = EVENT.search(line)
        if not event:
            continue
        time, kind, payload = event.groups()
        time = float(time)
        if kind == "regmap_reg_write" and (write := WRITE.fullmatch(payload)):
            writes.append((time, int(write[1], 16) & 1))
        elif kind == "river_cutoff_update" and (update := ATTEMPT.fullmatch(payload)):
            if int(update[1], 16) & 1:
                attempts.append((time, int(update[2], 16) & 1))
        elif kind == "tracing_mark_write":
            if match := SAMPLE.fullmatch(payload):
                samples.append((time, int(match[1]), None if match[2] == "X" else int(match[2])))
            elif payload.startswith("river_cutoff_"):
                markers.append((time, payload.removeprefix("river_cutoff_")))

    if [name for _, name in markers] != ["begin", "bark", "software_stop", "verified_off", "end"]:
        raise ValueError("Missing or out-of-order watchdog and cleanup markers")
    begin, bark, stop, off, end = (time for time, _ in markers)
    if [enabled for _, enabled in writes] not in ([1], [1, 0]):
        raise ValueError("Expected one enable write and at most one cleanup write")
    enable = writes[0][0]
    if not begin < enable < bark < stop < off < end:
        raise ValueError("Unexpected order of enable, bark and cleanup")
    if len(writes) == 2 and not stop <= writes[1][0] < off:
        raise ValueError("A disable write preceded cleanup")
    if [en for _, en in attempts] != [1] + [0] * (len(attempts) - 1) or len(attempts) < 2:
        raise ValueError("Missing or unexpected software stop-attempt events")
    if not begin < attempts[0][0] <= enable:
        raise ValueError("Enable attempt was not captured before the enable write")
    if any(not stop <= time < off for time, _ in attempts[1:]):
        raise ValueError("A software disable attempt occurred outside cleanup")

    observed = [
        (time, current, usb) for time, current, usb in samples if begin < time < stop
    ]
    # Without USB reads (usb_uv=X) the analyser judges the input from the module's 0x1310 instead.
    if not observed or any(usb is not None and usb < 4_500_000 for _, _, usb in observed):
        raise ValueError("USB input was lost or current samples are missing")
    times = [begin, *(time for time, _, _ in observed), stop]
    if any(not 0 < b - a <= 3 for a, b in zip(times, times[1:])):
        raise ValueError("Current sampling contains a gap or non-increasing timestamps")
    if not any(time < enable and abs(current) <= 50_000 for time, current, _ in observed):
        raise ValueError("Missing idle current baseline")
    if not any(enable < time < bark and current > 100_000 for time, current, _ in observed):
        raise ValueError("Missing positive charging current before bark")

    consecutive = 0
    for time, current, _ in observed:
        if bark < time < stop and abs(current) <= 50_000:
            consecutive += 1
            if consecutive >= 2:
                return time - bark
        else:
            consecutive = 0
    raise ValueError("No sustained return to baseline before software stop")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    args = parser.parse_args()
    try:
        delay = verify(args.trace.read_text())
    except (ValueError, OSError) as error:
        raise SystemExit(f"Inconclusive: {error}") from error
    print(f"Observed two baseline-current samples before software stop, "
          f"the second {delay:.3f} s after bark.")
    print("Timing evidence only. Verify the collector, all stop paths and PMIC state separately.")


if __name__ == "__main__":
    main()
