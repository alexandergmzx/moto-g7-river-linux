#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Verdict on the charge to the ceiling, and the estimate before it (devices/river/approvals/riverX13-ceiling.md).

  analyse_ceiling.py DIR               log.txt and fast.csv of one session
  analyse_ceiling.py --estimate UV     duration for this rest voltage; the first line is
                                       "SECONDS MAH", the limits for the phone script
Exit: 0 passed or rehearsal passed, 1 ended early, 3 no result, 4 failed (alarm), 5 a result, but no pass.
"""
import re
import statistics
import sys
from pathlib import Path

# Rest voltage, uV: charge in per cent. River's 25 C table (sdm632-motorola-river.dts, table 3), the part used here.
OCV = ((3799100, 38), (3805900, 40), (3813400, 42), (3821800, 44), (3830900, 46), (3840700, 48), (3851400, 50), (3863800, 52), (3878000, 54),
       (3894900, 56), (3917600, 58), (3941000, 60), (3959000, 62), (3974400, 64), (3991200, 66), (4010400, 68), (4030400, 70), (4050100, 72),
       (4070100, 74), (4090600, 76), (4111800, 78), (4133500, 80), (4155700, 82), (4178300, 84), (4201200, 86))
FLOAT, FULL_MAH, AMP, END_AMP = 4_200_000, 3000, 292, 102     # uV, mAh, mA; the chip's own stop is at 101.7 mA
OHM = 0.285             # reading minus rest at 292 mA: 75 to 94 mV
MEASURED = 281          # mAh for 3.814 to 3.889 V at rest, 2026-12-23
STATES = ("inhibit", "trickle", "pre-charge", "constant current", "taper", "terminated", "paused", "disabled")
FAST = "uptime uv ua 1006 1007 100d 1042 1107 1108 110b 1110 1310 busy idle".split()


def mah(uv):
    """Charge below this rest voltage, by the table."""
    for (v0, p0), (v1, p1) in zip(OCV, OCV[1:]):
        if v0 <= uv <= v1:
            return FULL_MAH / 100 * (p0 + (p1 - p0) * (uv - v0) / (v1 - v0))
    raise SystemExit(f"rest voltage {uv} uV is outside the table's part, 3.80 to 4.20 V")


def estimate(uv, share=1.0):
    """(hours, mAh) to the chip's stop; share: how much of the table's charge the battery really takes."""
    at, start, hours = mah(uv), mah(uv), 0.0
    volts = [(v, mah(v)) for v in range(uv, FLOAT, 1000)]
    for v, q in volts:
        amp = min(AMP, (FLOAT - v) / OHM / 1000)
        if amp <= END_AMP:
            break
        hours += (q - at) * share / amp
        at = q
    return hours, (at - start) * share


def show_estimate(uv):
    share = MEASURED / (mah(3_889_000) - mah(3_814_000))
    (long, most), (short, least) = estimate(uv), estimate(uv, share)
    print(min(21600, round(long * 5400)), min(2000, round(most * 1.25)))
    print(f"estimate from {uv / 1e6:.3f} V at rest: {short:.1f} to {long:.1f} h and {least:.0f} to {most:.0f} mAh to the chip's stop. "
          f"The long value is the table, the short one the {MEASURED} mAh measured on 2026-12-23 ({share:.0%} of the table)")


def dips(rows):
    """Text on the short current dips while charging: what else changed in the same samples."""
    on = [r for r in rows if r["1042"] == "01" and int(r["1006"], 16) & 7 in (3, 4)]
    if len(on) < 100:
        return "fast log: too short for the dips"
    for a, b in zip([on[0], *on], on):
        ticks = b["busy"] - a["busy"] + b["idle"] - a["idle"]
        b["load"] = (b["busy"] - a["busy"]) / ticks if ticks else 0
    groups, lows = [], []
    for n, r in enumerate(on):
        usual = statistics.median(x["ua"] for x in on[max(0, n - 40):n + 41:4])
        if r["ua"] < 0.9 * usual and r["uptime"] - on[0]["uptime"] > 15:
            if not groups or r["uptime"] - groups[-1][-1][0]["uptime"] > 0.6:
                groups.append([])
            groups[-1].append((r, usual, on[max(0, n - 1)]))
            lows.append(r)
    text = [f"fast log: {len(on)} samples while charging, median spacing "
            f"{statistics.median(b['uptime'] - a['uptime'] for a, b in zip(on, on[1:])):.2f} s, {len(groups)} dips below 90 %"]
    if not groups:
        return text[0]
    changed = {}
    for g in groups:
        for key in FAST[3:12]:
            if any(x[0][key] != g[0][2][key] for x in g):
                changed[key] = changed.get(key, 0) + 1
    worst = min(groups, key=lambda g: min(r["ua"] - usual for r, usual, _ in g))
    low, usual, _ = min(worst, key=lambda x: x[0]["ua"])
    text.append(f"  longest {max(g[-1][0]['uptime'] - g[0][0]['uptime'] for g in groups):.2f} s from first to last low sample; deepest "
                f"{low['ua'] / 1000:.0f} mA against {usual / 1000:.0f} mA")
    text.append("  registers that changed in a dip: " + (", ".join(f"{k} in {n}" for k, n in sorted(changed.items())) or "none"))
    text.append(f"  processor load: {statistics.mean(r['load'] for r in lows):.0%} in the dips, {statistics.mean(r['load'] for r in on):.0%} on average")
    if len(groups) > 2:
        gaps = [b[0][0]["uptime"] - a[0][0]["uptime"] for a, b in zip(groups, groups[1:])]
        text.append(f"  time between dips: median {statistics.median(gaps):.1f} s (the chip repeats its input limiting every 12 s)")
    return "\n".join(text)


def fast(path):
    rows = []
    for line in path.read_text().splitlines()[1:] if path.exists() else []:
        part = line.split(",")
        if len(part) == len(FAST):
            rows.append({k: x if k in FAST[3:12] else float(x) if k == "uptime" else int(x) for k, x in zip(FAST, part)})
    return rows


def covers(rows, seconds):
    """The fast log ran nearly all of this time, with a line at least every 2 s on average."""
    return len(rows) > seconds / 2 and rows[-1]["uptime"] - rows[0]["uptime"] >= 0.9 * seconds


def main(folder):
    log = (folder / "log.txt").read_text() if (folder / "log.txt").exists() else ""
    rows = [(m[1], {k: int(x, 16 if re.match(r"1\d", k) else 10) for k, x in re.findall(r"(\w+)=(-?\w+)", m[2])})
            for m in re.finditer(r"^(sample|rest) (t=.*)$", log, re.M)]
    charge = [r for kind, r in rows if kind == "sample"]
    rest = [r for kind, r in rows if kind == "rest"]
    ended = re.search(r"^ended (\S+) (.*)$", log, re.M)
    end = re.search(r"^session end rc=(\d)$", log, re.M)
    dry = "mode=dry" in log
    if not charge or not ended or not end:
        print("NO RESULT: the phone's log is not complete")
        return 3
    top = max(r["v"] for r in charge)
    last = charge[-1]
    for name, part in (("charging", charge), ("rest", rest)):
        if len(part) > 1:
            gap = max(b["t"] - a["t"] for a, b in zip(part, part[1:]))
            print(f"{name}: {len(part)} samples in {part[-1]['t']} s, longest gap {gap} s")
    print(f"charge in: {last['mah']} mAh; highest {top / 1e6:.3f} V and {max(r['temp'] for r in charge) / 10:.1f} C")
    held = [r for r in charge if r["v"] >= FLOAT - 15_000]
    if held:
        middle = statistics.median(r["v"] for r in held)
        print(f"at the ceiling: from {held[0]['t']} s, {held[-1]['t'] - held[0]['t']} s, median {middle / 1e6:.3f} V, "
              f"current {held[0]['i'] / 1000:.0f} to {held[-1]['i'] / 1000:.0f} mA")
    quick = fast(folder / "fast.csv")
    seen = []
    for r in quick:
        now = (r["1006"], r["1042"])
        if not seen or seen[-1][1] != now:
            seen.append((r["uptime"], now))
    if quick:
        words = [f"{t - quick[0]['uptime']:.1f} s {a}={STATES[int(a, 16) & 7]} (1042 {b})" for t, (a, b) in seen]
        print("0x1006 in the fast log: " + "; ".join(words if len(words) <= 24 else words[:12] + [f"... {len(words) - 24} more ..."] + words[-12:]))
    print(dips(quick))
    at = [(n, next((r for r in rest if r["t"] >= n), None)) for n in (30, 60, 120, 300, 600, 1790)]
    if rest:
        print("rest voltage: " + ", ".join(f"{n} s {r['v'] / 1e6:.3f} V" for n, r in at if r) + f"; last {rest[-1]['v'] / 1e6:.3f} V")
    print(f"end: {ended[1]}: {ended[2]}")

    if re.search("COULD NOT VERIFY|WATCH ALARM", log) or end[1] == "4":
        alarm = re.search("COULD NOT VERIFY.*|WATCH ALARM.*", log)
        print(f"FAILED: {alarm[0] if alarm else 'charging off was not verified'}")
        return 4
    if dry:
        good = ended[1] == "TIME-LIMIT" and "rest complete" in log and bool(rest) and covers(quick, last["t"] + rest[-1]["t"])
        print("REHEARSAL PASSED" if good else "REHEARSAL FAILED")
        return 0 if good else 1
    if ended[1] == "FULL":
        # The current fell while the voltage stood, and the state was seen with both.
        fell = last["i"] < 0.6 * statistics.median(r["i"] for r in charge)
        if not held or not fell:
            print("UNEXPECTED: terminated, but without a held ceiling and a falling current before it")
            return 5
        if "rest complete" not in log or len(rest) < 2 or rest[-1]["t"] < 1780:
            print("FULL, but the half hour of rest is not complete")
            return 5
        if not covers([r for r in quick if r["1042"] == "01"], last["t"]):
            print("FULL, but the fast log is missing for a part of the charge")
            return 5
        print("PASSED: ceiling held, current fell, chip terminated, rest without an alarm")
        return 0
    if ended[1] == "NOT-TERMINATED":
        print("NOT TERMINATED: the current fell, but the chip did not stop by itself")
        return 5
    if ended[1] == "INHIBIT":
        print("INHIBIT: the chip refused to charge or to go on near the ceiling")
        return 5
    if ended[1] == "TIME-LIMIT" and "rest complete" in log:
        print(f"TIME UP{', ceiling reached' if held else ', ceiling not reached'}: ended as planned")
        return 5
    print(f"ENDED EARLY{', ceiling reached' if held else ', ceiling not reached'}: {ended[2]}")
    return 1


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--estimate":
        show_estimate(int(sys.argv[2]))
    elif len(sys.argv) == 2:
        sys.exit(main(Path(sys.argv[1])))
    else:
        sys.exit(__doc__)
