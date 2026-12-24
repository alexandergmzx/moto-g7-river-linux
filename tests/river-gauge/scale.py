#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""How much charge the gauge counts for one point of the battery's voltage table.

  scale.py            every recorded run whose folder is under build/ (git-ignored)
  scale.py --charge FILE [FILE ...] [--rest-before V --rest-after V --celsius C]
                      one charge, from "sample t=.. v=.. i=.. temp=.." lines, one file per slice

A healthy 3000 mAh cell with a correct gauge gives 30 mAh per point. Two ways:
  ends   rest voltage before and after, through the table
  shape  the voltage during the run, less current x R, against the table; the start
         and the mAh per point are fitted together, so no end needs to be settled
  bands  the same discharge cut into bands of voltage: one wrong scale would change all alike
  same   two discharges over the same rest voltages at different mean currents: a constant
         number of mA missing in the gauge would make their counts differ
None of these can tell a proportional error from a small cell: both only change the mAh per point.
  power  limits that error, but only while charging at about 410 mA: the battery's power by the
         gauge against the power taken from the USB port
"""
import argparse
from datetime import datetime
from pathlib import Path
import re
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
BUILD = ROOT / "build"
DT = ROOT / "devices/river/fixes/dt"
sys.path.insert(0, str(ROOT / "scripts"))
rest_tool = __import__("river-rest-voltage")
FULL = 30.0             # mAh per point of a 3000 mAh cell


class Table:
    """The table, linear between the two nearest temperatures (the driver takes the nearest)."""
    def __init__(self, name):
        text = (DT / f"river-battery-jg30-{name}-ocv.dtsi").read_text()
        self.maps = {c: np.array(rest_tool.load_table(text, c)) for c in (0, 10, 25, 40, 50)}

    def column(self, pct, c):
        rows = self.maps[c]
        return np.interp(pct, rows[:, 1], rows[:, 0])

    def volts(self, pct, celsius):
        temps = sorted(self.maps)
        hi = next(c for c in temps[1:] if celsius <= c)
        lo = temps[temps.index(hi) - 1]
        w = (celsius - lo) / (hi - lo)
        return (1 - w) * self.column(pct, lo) + w * self.column(pct, hi)

    def percent(self, volts, celsius):
        grid = np.linspace(0, 100, 5001)
        return float(np.interp(volts, self.volts(grid, celsius), grid))


ATL, SCUD = Table("atl"), Table("scud")


def ends(name, before, after, mah, celsius, note=""):
    def points(table, c, d=0.0):
        sign = 1 if after > before else -1
        return abs(table.percent(after + sign * d, c) - table.percent(before - sign * d, c))
    p = points(ATL, celsius)
    low, high = points(ATL, celsius, -0.005), points(ATL, celsius, 0.005)
    other = " ".join(f"{n} {points(t, c):.1f}" for n, t, c in
                     (("SCUD", SCUD, celsius), ("15C", ATL, 15), ("40C", ATL, 40), ("50C", ATL, 50)))
    print(f"ends  {name:<30} {before:.4f} -> {after:.4f} V {mah:6.1f} mAh {p:5.1f} points"
          f" = {mah / p:4.1f} mAh/point ({mah / high:.1f} to {mah / low:.1f}), ratio {FULL * p / mah:.2f}"
          f" | points by {other} {note}")


def shape(name, table, q, v, i, celsius, r, start):
    """q: mAh since the start (+ in), v: V, i: A (+ in), r: ohm. Tries every start and mAh per point.

    The current hardly changes in these runs, so R and the start cannot be told apart: R is given."""
    pick = np.linspace(0, len(q) - 1, min(len(q), 400)).astype(int)
    q, v, i = q[pick], v[pick], i[pick]
    grid = np.linspace(0, 100, 5001)
    curve = table.volts(grid, celsius)
    pers, starts = np.arange(15, 40.05, 0.1), np.arange(start - 8, start + 8.05, 0.1)
    rms = np.array([[np.sqrt(np.mean((np.interp(s + q / k, grid, curve) + i * r - v) ** 2))
                     for s in starts] for k in pers]) * 1000
    by_k = rms.min(axis=1)
    n = int(by_k.argmin())
    close = pers[by_k <= by_k[n] * 1.5]
    held = ", ".join(f"{k}: {by_k[np.abs(pers - k).argmin()]:.1f}" for k in (18, 21, 24, 27, 30))
    print(f"shape {name:<26} R {r:.2f}: {pers[n]:4.1f} mAh/point ({close[0]:.1f} to {close[-1]:.1f} within 1.5 x the"
          f" misfit), ratio {FULL / pers[n]:.2f}, start {starts[rms[n].argmin()]:.1f} %, misfit {by_k[n]:.1f} mV"
          f" | misfit at mAh/point {held}")


def charge_rows(files):
    """(seconds, V, A, C, slice) of all slices; the time between slices is left out."""
    rows, base = [], 0.0
    for n, path in enumerate(files):
        last = 0.0
        for m in re.finditer(r"sample t=(\d+) v=(\d+) i=(-?\d+) temp=(-?\d+)", path.read_text()):
            t, v, i, c = (int(x) for x in m.groups())
            rows.append((base + t, v / 1e6, i / 1e6, c / 10, n))
            last = t
        base += last
    return np.array(rows)


def charge(name, files, before, after, celsius):
    r = charge_rows(files)
    t, v, i, c, part = r.T
    # each reading holds until the next one, not across a slice
    q = np.concatenate(([0.0], np.cumsum(np.where(np.diff(part) == 0, i[1:], 0) * np.diff(t) / 3.6)))
    steady = i > 0.28
    if not steady.any():
        sys.exit("no charging in these files (no sample above 280 mA)")
    print(f"charge: {q[-1]:.1f} mAh in {t[-1] / 60:.0f} min; steady current {np.median(i[steady]) * 1000:.1f} mA,"
          f" spread {np.std(i[steady]) * 1000:.1f} mA, {int(np.sum((i > 0.05) & ~steady))} dips")
    if before and after:
        ends(name, before, after, q[-1], celsius)
    if t[-1] < 900:
        return
    use = steady & (part == part[-1]) & (t > t[part == part[-1]][0] + 300)
    begin = ATL.percent(before, celsius) if before else 45.0
    for table_name, table, r in (("ATL", ATL, 0.28), ("ATL", ATL, 0.36), ("SCUD", SCUD, 0.28)):
        shape(f"{name} {table_name}", table, q[use], v[use], i[use], float(np.median(c)), r, begin)


def same(q, v, hours, q2, hours2, before, after, lift):
    """Night against standby from the same rest voltage to the same rest voltage.

    lift: the night's settled voltage less its loaded one, read as long after the cable as in standby.
    A constant shortfall d (mA) with one cell needs q2 + d * hours2 = q1 + d * hours1."""
    def at(rest):
        n = int(np.argmin(np.abs(v[20:] + lift - rest))) + 20
        return -q[n], hours[n]
    out = []
    for d in (0.0, -0.005, 0.005):      # + : a later start of the rest, fewer mAh in the night
        q1, h1 = at(after + d)
        out.append((q1, h1, (q1 - q2) / (hours2 - h1)))
    points = ATL.percent(before, 26) - ATL.percent(after, 26)
    q1, h1, d = out[0]
    print(f"same  {before:.4f} -> {after:.4f} V, lift {lift * 1000:.0f} mV: night {q1:.0f} mAh in {h1:.2f} h ({q1 / h1:.0f} mA),"
          f" standby {q2:.0f} mAh in {hours2:.2f} h ({q2 / hours2:.0f} mA); constant shortfall {d:+.1f} mA"
          f" ({out[2][2]:+.1f} to {out[1][2]:+.1f} for 5 mV); a healthy cell needs {(points * FULL - q1) / h1:.0f} mA"
          f" in the night, {(points * FULL - q2) / hours2:.0f} mA in standby")


def bands(q, v, offset, celsius, step=62):
    """mAh per table point, band by band; offset: what the loaded voltage lies below the settled one."""
    at = np.arange(20, abs(q[-1]), step)
    volts = [np.median(v[np.abs(np.abs(q) - x) < 5]) + offset for x in at]
    pct = [ATL.percent(x, celsius) for x in volts]
    print(f"bands night 12-21, +{offset * 1000:.0f} mV: " + ", ".join(
        f"{a:.2f}-{b:.2f} V {step / (p - n):.0f}" for a, b, p, n in zip(volts, volts[1:], pct, pct[1:])) + " mAh/point")


def power(folder):
    """The pulse at the 500 mA input limit: more power cannot reach the battery than the port gives."""
    text = (folder / "kmsg-usb.txt").read_text()
    port = [tuple(int(x) for x in m) for m in
            re.findall(r"river-cutoff-battery i=(-?\d+) v=\d+ .*?usb=(\d+) usb_i=(\d+)", text)]
    on = [(usb / 1e6) * (raw / 0.4e6) for i, usb, raw in port if i > 100_000]
    idle = min((usb / 1e6) * (raw / 0.4e6) for i, usb, raw in port if i == 0)
    pack = [int(v) * int(i) / 1e12 for v, i in
            re.findall(r"sample \d+ t=\d+ uv=(\d+) ua=(\d+) .*?1006=03 ", text) if int(i) > 100_000]
    p_in, p_bat = float(np.mean(on)), float(np.mean(pack))
    print(f"power 12-21 pulse: port {p_in:.2f} W ({len(on)} readings, 0.4 V/A), battery by the gauge {p_bat:.2f} W"
          f" ({len(pack)} readings, {min(pack):.2f} to {max(pack):.2f}), phone idle at least {idle:.2f} W")
    print("  the gauge can read low by at most " + ", ".join(
        f"{(p_in * e - idle) / p_bat:.2f} at {e * 100:.0f} %" for e in (1.0, 0.92, 0.85)) + " charger efficiency; "
        f"1.44 needs {(1.44 * p_bat + idle) / p_in * 100:.0f} %, 1.30 needs {(1.30 * p_bat + idle) / p_in * 100:.0f} %")


def guard(path):
    for line in path.read_text().splitlines()[1:]:
        p = line.split("\t")
        yield datetime.fromisoformat(p[0].replace("Z", "+00:00")).timestamp(), int(p[1]) / 1e6, int(p[2]) / 1e6, int(p[4]) / 10


def night(run):
    """riverX12's discharge: the counter from samples.txt, voltage and current from the snapshots."""
    text, rows, up = (run / "snapshots.log").read_text(), [], []
    for block in text.split("== ")[1:]:
        f = {k: int(x) for k, x in re.findall(r"^(counter_uah|vavg_uv|last_mean_ua|last_covered_ms) (-?\d+)$", block, re.M)}
        if len(f) == 4 and f["last_covered_ms"] > 5000 and f["last_mean_ua"] < -5000:
            rows.append((f["counter_uah"] / 1000, f["vavg_uv"] / 1e6, f["last_mean_ua"] / 1e6))
            up.append(float(re.search(r"uptime ([\d.]+)", block).group(1)))
    q, v, i = np.array(rows).T
    celsius = float(np.median([c for *_, c in guard(run / "guard-log.tsv")]))
    use = q < -10       # the first settling after the unplug
    for name, table, r in (("ATL", ATL, 0.22), ("ATL", ATL, 0.38), ("SCUD", SCUD, 0.38)):
        shape(f"night 12-21 {name}", table, q[use], v[use], i[use], celsius, r, 76.0)
    hours = (np.array(up) - 5431.5) / 3600      # T0 of phases.log
    for lift in (0.019, 0.025, 0.028):    # measured at 10 min and 90 min after the cable; 25 in between
        same(q, v, hours, 293.5, 8.45, before=4.0968, after=3.9630, lift=lift)
    for offset in (0.012, 0.028):
        bands(q, v, offset, celsius)
    # the same in two halves: a bad reading at one end would move only one of them
    for name, part in (("first half", q > -259), ("second half", q <= -259)):
        w = use & part
        shape(f"night 12-21 ATL {name}", ATL, q[w], v[w], i[w], celsius, 0.38, 76.0)


def recorded():
    # rest voltages: settled readings from the same logs; see the note for which are settled
    ends("night 12-20/21, settled", before=4.0963, after=3.8785, mah=516.9, celsius=25.3, note="both rested 90 min or more")
    ends("night 12-20/21, at 10 min", before=4.0963, after=3.8692, mah=516.9, celsius=26.5, note="what a hasty reading gives")
    ends("standby 12-19, at 59 min", before=4.0968, after=3.9630, mah=293.5, celsius=26.6, note="after still rising 6 mV/h")
    ends("standby 12-19, +5 mV settling", before=4.0968, after=3.9680, mah=293.5, celsius=26.6, note="assumed end")
    x13 = BUILD / "riverX13/charge"
    parts = [next(x13.glob(f"*-slice-{n}/kmsg-usb.txt"), None) for n in (180, 600, 2700)]
    if all(parts):
        charge("charge 12-23, end at 2 min", parts, before=3.8140, after=3.8890, celsius=27.0)
        ends("charge 12-23, end at 85 min", before=3.8140, after=3.8510, mah=282.1, celsius=27.4, note="drain in between not excluded")
    run = BUILD / "overnight/x12-night"
    if run.exists():
        night(run)
    for pulse in (BUILD / "river-charger/watchdog-cutoff").glob("20261221T*-pulse"):
        power(pulse)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--charge", type=Path, nargs="+")
    ap.add_argument("--rest-before", type=float)
    ap.add_argument("--rest-after", type=float)
    ap.add_argument("--celsius", type=float, default=26.0)
    a = ap.parse_args()
    if a.charge:
        charge("charge", a.charge, a.rest_before, a.rest_after, a.celsius)
    else:
        recorded()


if __name__ == "__main__":
    main()
