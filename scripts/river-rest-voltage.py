#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Charge used in an unplugged run, from two rest voltages, and the current of each sleep.

  river-rest-voltage.py RUN_DIR                       a folder of river-unplugged.sh
  river-rest-voltage.py --before 4.090 --after 3.960 --hours 8.2

The rest voltages (USB in, 0 mA) go through the ATL table at 25 C. This does not use the
gauge's current path, so it checks the raw current words independently. In a run folder,
"before" is the median of the last 5 min armed and "after" that of the last 5 min of the
rest log; both are only as good as the settling time, which is printed (a cell reads high
for an hour or more after charging, and low after a discharge).

A sleep's current is the median of the gauge's FIFO words after it (8 slots of 76.8 s,
152.588 uA per count, signed, positive = discharge). It needs a sleep of at least 5 slots;
the median ignores the one or two slots that hold awake time.
"""
import argparse
from pathlib import Path
import re
from statistics import mean, median
import sys

TABLE = Path(__file__).resolve().parents[1] / "devices/river/fixes/dt/river-battery-jg30-atl-ocv.dtsi"
DESIGN_MAH = 3000
LSB_MA = 0.152588
SLOT_S = 76.8
MIN_SLEEP_S = 5 * SLOT_S
ERROR_V = 0.005
REST_WINDOW_S = 300
REST_MAX_UA = 5000      # a row with more current than this is not at rest
SPIKE_ROWS = 3          # this many such rows in a row end the rest; fewer are short load peaks
SETTLE_S = 3600
USB_ABSENT_UV = 4_500_000


def load_table(text, celsius=25):
    temps = re.search(r"ocv-capacity-celsius = <([^>]*)>", text).group(1)
    index = [int(t.strip("()")) for t in temps.split()].index(celsius)
    body = re.search(rf"ocv-capacity-table-{index} = (.*?);", text, re.S).group(1)
    return sorted((int(uv) / 1e6, int(pct)) for uv, pct in re.findall(r"<(\d+) (\d+)>", body))


def percent(table, volts):
    if volts <= table[0][0]:
        return float(table[0][1])
    for (v1, p1), (v2, p2) in zip(table, table[1:]):
        if volts <= v2:
            return p1 + (p2 - p1) * (volts - v1) / (v2 - v1)
    return float(table[-1][1])


def used(table, before, after, hours, error=ERROR_V):
    """(% used, mAh, mean mA), each as (value, low, high) for +-error on both voltages."""
    def pct(dv):
        return percent(table, before + dv) - percent(table, after - dv)
    p = (pct(0), pct(-error), pct(error))
    mah = tuple(x * DESIGN_MAH / 100 for x in p)
    return p, mah, tuple(x / hours for x in mah)


def signed_ma(word):
    raw = int(word, 16)
    return (raw - 0x10000 if raw & 0x8000 else raw) * LSB_MA


def sleeps(snapshots):
    """One dict per sleep, from the 'after sleep N' snapshots and the one before each."""
    out, label, up, before, start = [], None, 0.0, [], 0.0
    for line in snapshots.splitlines():
        head = re.match(r"== (.*) uptime ([\d.]+)$", line)
        if head:
            label, up = head.group(1), float(head.group(2))
            continue
        words = re.match(r"(?:last_)?i_fifo_raw (.*)$", line)
        if not words or label is None:
            continue
        words = words.group(1).split()
        if label.startswith("before sleep"):
            before, start = words, up
        elif label.startswith("after sleep"):
            # 8000 = never written since the reset, 0000 = no discharge at all: no sample
            good = [signed_ma(w) for w in words
                    if re.fullmatch(r"[0-9a-f]{4}", w) and w not in ("8000", "0000")]
            slept = up - start
            ok = len(words) == 8 and slept >= MIN_SLEEP_S and len(good) >= 5
            out.append({"uptime": start, "slept": slept, "words": words,
                        "new": sum(a != b for a, b in zip(before, words)),
                        "ma": median(good) if ok else None})
    return out


def newest(phases):
    lines = phases.splitlines()
    armed = [n for n, line in enumerate(lines) if " ARMED " in line]
    return lines[armed[-1]:] if armed else lines


def stamp(lines, word):
    return next((float(x.split()[0]) for x in lines if x.split()[1:2] == [word]), None)


def rest_voltage(rest, label, lo, hi):
    """(volts, rows used, seconds at rest before the reading) or None, for lo <= uptime <= hi."""
    rows = []
    for line in rest.splitlines():
        p = line.split()
        try:
            up, uv, ua, usb = int(p[0]), int(p[2]), int(p[3]), int(p[5])
        except (ValueError, IndexError):
            continue
        if p[1] == label and lo <= up <= hi:
            rows.append((up, uv, abs(ua) <= REST_MAX_UA, usb >= USB_ABSENT_UV))
    still, peaks = [], 0    # the stretch at rest that ends the log, without its load peaks
    for row in reversed(rows):
        peaks = 0 if row[2] else peaks + 1
        if not row[3] or peaks == SPIKE_ROWS:
            break
        if row[2]:
            still.append(row)
    if not still:
        return None
    last = still[0][0]
    values = [uv for up, uv, *_ in still if last - up <= REST_WINDOW_S]
    return median(values) / 1e6, len(values), last - still[-1][0]


def awake_ma(samples, lo, hi):
    rows = []
    for line in samples.splitlines():
        p = line.split()
        try:
            up, ua, usb = float(p[0]), int(p[1]), int(p[3])
        except (ValueError, IndexError):
            continue
        if lo <= up <= hi and 0 <= usb < USB_ABSENT_UV:
            rows.append(-ua / 1000)
    return mean(rows) if rows else None


def show_used(table, before, after, hours):
    p, mah, ma = used(table, before, after, hours)
    print(f"rest voltage {before:.4f} V -> {after:.4f} V ({(before - after) * 1000:.0f} mV) in {hours:.2f} h")
    for name, (x, low, high), unit in (("used", p, "%"), ("charge", mah, "mAh"), ("mean current", ma, "mA")):
        print(f"  {name:<13}{x:7.1f} {unit}  ({low:.1f} to {high:.1f} with +-{ERROR_V * 1000:.0f} mV on each voltage)")
    print(f"  table: ATL 25 C, {DESIGN_MAH} mAh design; the cell's real capacity and temperature are not included")
    return mah


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run", type=Path, nargs="?")
    ap.add_argument("--before", type=float, help="V")
    ap.add_argument("--after", type=float, help="V")
    ap.add_argument("--hours", type=float)
    a = ap.parse_args()
    table = load_table(TABLE.read_text())
    given = (a.before, a.after, a.hours)
    if a.run is None:
        if None in given or a.hours <= 0:
            ap.error("give a run folder, or --before, --after and --hours")
        show_used(table, *given)
        return 0

    def read(name):
        path = a.run / name
        return path.read_text() if path.exists() else ""
    phases = newest(read("phases.log"))
    t0, back = stamp(phases, "T0"), stamp(phases, "USB_BACK")
    if t0 is None or back is None:
        print("no complete run here (T0 and USB_BACK needed)")
        return 1
    hours = (back - t0) / 3600
    rest = read("rest.txt")
    # only the first return counts: a second unplug would move the voltage again
    gone = next((float(x.split()[0]) for x in phases if "USB gone again" in x), float("inf"))
    one = rest_voltage(rest, "armed", 0, t0)
    two = rest_voltage(rest, "hold", back, gone)
    found = sleeps(read("snapshots.log"))
    slept_h = sum(s["slept"] for s in found) / 3600
    if one and two:
        for name, (volts, rows, settled) in (("before", one), ("after", two)):
            print(f"{name}: {volts:.4f} V, median of {rows} rows, at rest for {settled / 60:.0f} min"
                  + ("" if settled >= SETTLE_S - 120 else "  (SHORT: still settling)"))
        mah = show_used(table, one[0], two[0], hours)
        awake = awake_ma(read("samples.txt"), t0, back)
        if awake is not None and slept_h:
            rest_ma = [(x - awake * (hours - slept_h)) / slept_h for x in mah]
            print(f"  asleep {slept_h:.2f} h: {rest_ma[0]:.1f} mA ({rest_ma[1]:.1f} to {rest_ma[2]:.1f}),"
                  f" after taking off {awake:.0f} mA (1 s samples) for the awake time")
    else:
        print("no rest voltage before and after in rest.txt (needs USB in and under 5 mA)")
    print(f"sleeps: {len(found)}   (new = FIFO words that differ from the ones before the sleep)")
    for s in found:
        ma = "     -" if s["ma"] is None else f"{s['ma']:6.1f}"
        print(f"  uptime {s['uptime']:9.0f} s  slept {s['slept']:5.0f} s  {ma} mA  new {s['new']}  {' '.join(s['words'])}")
    good = [s["ma"] for s in found if s["ma"] is not None]
    if good:
        n = min(3, len(good))
        print(f"  median {median(good):.1f} mA; first {n} sleeps {median(good[:n]):.1f}, last {n} {median(good[-n:]):.1f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
