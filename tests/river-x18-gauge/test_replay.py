#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""River's recorded runs through the compiled driver, against the resting voltage at the end.

The runs are in build/ (git-ignored); a missing one is skipped, all missing: exit 77. The driver's
2500 mAh and 350 mohm were chosen on these same runs, so this is a check of the code, not a proof.
The evening of 2026-12-28 is five readings joined by straight lines: printed for three
resistances, never judged.
"""
import csv
from datetime import datetime
from pathlib import Path
import re
import sys
import tempfile

import gauge as g

BUILD = g.REPO / "build"


def clock(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()


def windows(rows, seconds=30):
    """(t, uV, uA) readings -> (seconds, mean uV, mean uA)"""
    out, part = [], []
    start = rows[0][0]
    for t, v, i in rows[1:]:
        part.append((v, i))
        if t - start >= seconds:
            out.append((t - start, sum(p[0] for p in part) / len(part), sum(p[1] for p in part) / len(part)))
            start, part = t, []
    return out


def night():
    """Discharge of 2026-12-21, 517 mAh in 9 h, by the gauge's own counter"""
    text = (BUILD / "overnight/x12-night/snapshots.log").read_text()
    out, last = [], None
    for block in text.split("== ")[1:]:
        f = {k: int(x) for k, x in re.findall(r"^(counter_uah|vavg_uv|last_covered_ms) (-?\d+)$", block, re.M)}
        t = float(re.search(r"uptime ([\d.]+)", block)[1])
        if len(f) < 3 or not f["vavg_uv"] or f["last_covered_ms"] < 5000:
            continue
        if last is None:
            last = (t, f["counter_uah"])
        elif t - last[0] >= 30:
            out.append((t - last[0], f["vavg_uv"], (f["counter_uah"] - last[1]) * 3600 / (t - last[0])))
            last = (t, f["counter_uah"])
    return out, 25.3, 4096300, 3878500


def heavy():
    """17 min at about 0.6 A, 2026-12-21; its rest was short, so the true end is somewhat higher"""
    rows = [line.split() for line in (BUILD / "roadmap/drain/runs/second-try/samples.txt").read_text().splitlines()[1:]]
    rows = [(float(r[1]), int(r[2]), int(r[3])) for r in rows if r[-1] != "rest"]
    found = windows(rows)
    return found, 30.0, 4063000, 3970800


def charge():
    """Charge of 2026-12-28 from a PC port, 582 mAh in all, seen from its first minutes on"""
    with open(BUILD / "riverX18-92-watch/first-charge.csv") as f:
        rows = [(clock(r["utc"]), int(r["mv"]) * 1000, int(r["ma"]) * 1000) for r in csv.DictReader(f)]
    found = windows(rows)
    return found, 25.0, 4034000, 4274800


def evening():
    """Evening of 2026-12-28, reconstructed"""
    text = (BUILD / "session-keep/crash-1228/lb.txt").read_text()
    points = [(int(h) * 3600 + int(m) * 60 + int(s), int(v), int(i)) for h, m, s, v, i in
              re.findall(r"^Dec 28 (\d+):(\d+):(\d+) .*V_est=\d+ V=(\d+) I=(-?\d+)", text, re.M)][:5]
    rows = []
    for (t0, v0, i0), (t1, v1, i1) in zip(points, points[1:]):
        n = max(1, (t1 - t0) // 30)
        rows += [(t0 + (t1 - t0) * k / n, v0 + (v1 - v0) * k / n, i0 + (i1 - i0) * k / n) for k in range(n)]
    found = windows(rows, 29)
    return found, 25.0, None, None


def play(binary, rows, celsius, start, volt=1, r=350):
    p = g.Gauge(g.TABLE.volts(start, celsius), temp=celsius, volt=volt, r=r)
    for seconds, uv, ua in rows:
        p.window(uv, ua, seconds).read()
    return p.run(binary)


def main():
    if not g.NEW.is_file() or not g.OLD.is_file():
        print("SKIP: no driver or kernel tree in build/")
        return 77
    failed = ran = 0
    with tempfile.TemporaryDirectory() as temp:
        old, new = g.build(g.OLD, f"{temp}/old"), g.build(g.NEW, f"{temp}/new")
        for series in (night, heavy, charge):
            try:
                rows, celsius, before, after = series()
            except FileNotFoundError as e:
                print(f"SKIP: {series.__name__}: {e.filename}")
                continue
            ran += 1
            first, last = g.TABLE.percent(before, celsius), g.TABLE.percent(after, celsius)
            total = sum(s * i for s, _, i in rows)
            ends, worst = [], -100
            for off in (0, 12, -14):
                r = play(new, rows, celsius, min(100, first + off))
                ends.append(r[-1]["cap"] - last)
                if not off:
                    run = 0
                    for (s, _, i), x in zip(rows, r):
                        run += s * i
                        worst = max(worst, x["cap"] - (first + (last - first) * run / total))
                    if series is not charge:
                        assert all(b["cap"] <= a["cap"] for a, b in zip(r[10:], r[11:])), "it rose without charging"
            before_fix = play(old, rows, celsius, first, 0)[-1]["cap"] - last
            good = all(-7 <= e <= 5 for e in ends) and abs(ends[0]) <= 5 and worst <= 5
            failed += not good
            print(f"{'PASS' if good else 'FAIL'}: {series.__name__}: {total / 3.6e6:.0f} mAh, {first:.1f} -> {last:.1f} %; at the end "
                  f"{ends[0]:+.1f}, started 12 too high {ends[1]:+.1f}, 14 too low {ends[2]:+.1f}, highest above the line {worst:+.1f}; "
                  f"riverX18's driver {before_fix:+.1f}")
        try:
            rows, celsius, *_ = evening()
            text = []
            for r in (300, 350, 400):
                first = g.TABLE.percent(rows[0][1] - rows[0][2] * r / 1000, celsius)
                text.append(f"{r} mohm {first:.0f} -> {play(new, rows, celsius, first, r=r)[-1]['cap']} %")
            print("only shown: evening of 2026-12-28, last hour, reconstructed: " + ", ".join(text))
        except FileNotFoundError:
            pass
    return 77 if not ran else 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
