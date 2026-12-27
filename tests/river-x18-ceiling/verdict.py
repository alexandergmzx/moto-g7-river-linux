#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Verdict on the 4.20 V charge: does the chip hold the voltage while the current falls?
Record: devices/river/approvals/riverX18-ceiling.md. The parts for the fast log and the estimate come from
tests/river-charger/ceiling/analyse_ceiling.py.

  verdict.py DIR               log.txt and fast.csv of one session
  verdict.py --estimate UV     duration for this rest voltage; the first line is "SECONDS MAH"
Exit: 0 hold proven or rehearsal passed, 1 ended early, 3 no result, 4 failed (alarm), 5 ended as planned, but no proven hold,
6 no hold: the voltage went on. River's own charging is switched on again only after 0 and 5.
"""
from pathlib import Path
import re
import statistics
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "river-charger/ceiling"))
from analyse_ceiling import FLOAT, STATES, covers, dips, fast, show_estimate  # noqa: E402

SPANS = (900, 1200, 1500, 1800)     # s: the hold is judged over 15 min in a row, in three parts. If the current falls slowly, over up to 30 min
TAIL = 300              # s
FULL_UA = 275_000       # uA: the current is still whole until the voltage comes near the hold. A weak port gives less before that
LOAD = 0.10             # the processor's share may differ by so much between the parts: a growing load also takes current from the battery
FLAT = 5_000            # uV: so much may the medians of the parts differ. A rising charge gains 2.2 mV a minute, 20 mV and more
RAGGED = 10_000         # uV: spread of the middle 80 % of 5 min. A voltage pulled down by load is not this smooth
FALLS, FALLS_UA = 0.15, 40_000      # the current from the first part to the last: at least 15 % and 40 mA
TAPER = 0.9             # share of the hold in which the chip itself must say that its voltage limit is at work
OFFSET = 15_000         # uV: a hold further from the chip's 4.20 V than this is not taken for one: it has to be explained first
ABOVE = 30_000          # uV: ... except above it. River held 4.225 V on 2026-12-27; Qualcomm gives 1 % (42 mV) for this loop on the PMI8994. The phone's own stop at 4.23 V stays
INPUT = {"1107": "0a", "110b": "95", "1061": "06", "1070": "3c", "1370": "0a"}      # as in every charge so far
PLANNED = ("TIME-LIMIT", "CHARGE-LIMIT", "FULL", "NOT-TERMINATED")
SENSORS = ("temp", "chg", "msm", "pa", "xo")


def middle(rows, key):
    return statistics.median(r[key] for r in rows)


def spread(rows):
    v = sorted(r["v"] for r in rows)
    return v[int(0.9 * len(v))] - v[int(0.1 * len(v))]


def busy(quick, zero, a, b):
    """Processor load between a and b s of the charge, from the fast log, or None."""
    part = [r for r in quick if a <= r["uptime"] - zero <= b]
    ticks = part and part[-1]["busy"] - part[0]["busy"] + part[-1]["idle"] - part[0]["idle"]
    return (part[-1]["busy"] - part[0]["busy"]) / ticks if ticks else None


def judge(charge, quick, n, span):
    """"" if these span seconds from sample n on are a hold, else why not."""
    begin, step = charge[n]["t"], span / 3
    parts = [[r for r in charge[n:] if k * step <= r["t"] - begin < (k + 1) * step] for k in range(3)]
    if any(len(p) < 0.8 * step / 5 for p in parts):
        return "samples are missing"
    part = sum(parts, [])
    volts, amps = [middle(p, "v") for p in parts], [middle(p, "i") for p in parts]
    level = middle(part, "v")
    fall = amps[0] - amps[2]
    if volts[2] - volts[0] > FLAT:
        return f"the voltage still rises, {(volts[2] - volts[0]) / 1000:.0f} mV"
    if max(volts) - min(volts) > FLAT:
        return f"the voltage falls or wanders, by {(max(volts) - min(volts)) / 1000:.0f} mV"
    if max(spread([r for r in part if a <= r["t"] - begin < a + 300]) for a in range(0, span - 299, 300)) > RAGGED:
        return "the voltage is not smooth"
    if any(not re.fullmatch("[1-4]+", r["panel"]) for r in part):
        return "the screen was lit or its state is not known"
    if not amps[0] > amps[1] > amps[2] or fall < FALLS * amps[0] or fall < FALLS_UA:
        return f"the current does not fall enough, {amps[0] / 1000:.0f} to {amps[2] / 1000:.0f} mA"
    if not -OFFSET <= level - FLOAT <= ABOVE:
        return f"it stands at {level / 1e6:.3f} V, {(level - FLOAT) / 1000:+.0f} mV from the chip's 4.20 V: outside -15 to +30 mV, to be explained first"
    # The chip's hold is the first thing that lowers the current
    near = next(r["t"] for r in charge if r["v"] >= level - FLAT)
    before = [r for r in charge if max(10, near - 120) <= r["t"] < near]
    if len(before) < 6 or middle(before, "i") < FULL_UA:
        return "the current was not whole until the voltage came near its hold" if len(before) >= 6 else "it stood there from the start: nothing shows what came before"
    changed = [k for k, usual in INPUT.items() if any(r[k] != usual for r in charge if 5 <= r["t"] <= part[-1]["t"])]
    if changed:
        return "a setting or the input was not as in every charge so far: " + ", ".join(changed)
    after = [r for r in charge if r["t"] > part[-1]["t"]]
    if len(after) >= 12 and middle(after[-12:], "v") > level + FLAT:
        return "afterwards the voltage rose again"
    zero = quick[0]["uptime"] if quick else 0
    loads = [busy(quick, zero, begin + k * step, begin + (k + 1) * step) for k in range(3)]
    if None in loads:
        return "the fast log is missing for a part of it"
    if max(loads) - min(loads) > LOAD:
        return f"the phone's own load changed, {min(loads):.0%} to {max(loads):.0%}"
    taper = sum(int(r["1006"], 16) & 7 == 4 for r in part) / len(part)
    if taper < TAPER:
        return f"voltage and current look like a hold, but the chip says \"taper\" in only {taper:.0%} of it: a port that slowly gives less looks the same"
    return ""


def hold(charge, quick):
    """(the samples of the hold or None, why the last one tried was none). From every sample near the top on."""
    why = far = ""
    for span in SPANS:
        for n, r in enumerate(charge):
            if charge[-1]["t"] - r["t"] < span - 10:
                break
            if r["v"] >= FLOAT - 40_000:
                why = judge(charge, quick, n, span)
                if not why:
                    return [x for x in charge[n:] if x["t"] - r["t"] < span], ""
                far = why if why.startswith(("it stands at", "voltage and current look")) else far     # these say more than any other reason
    return None, far or why


def main(folder):
    log = (folder / "log.txt").read_text() if (folder / "log.txt").exists() else ""
    rows = []
    for m in re.finditer(r"^(sample|rest) (t=.*)$", log, re.M):
        words = dict(re.findall(r"(\w+)=(-?\w+)", m[2]))
        rows.append((m[1], {k: int(x) if k in ("t", "v", "i", "mah", *SENSORS) else x for k, x in words.items()}))
    charge = [r for kind, r in rows if kind == "sample"]
    rest = [r for kind, r in rows if kind == "rest"]
    ended = re.search(r"^ended (\S+) (.*)$", log, re.M)
    end = re.search(r"^session end rc=(\d)$", log, re.M)
    if not charge or not ended or not end:
        print("NO RESULT: the phone's log is not complete")
        return 3
    last = charge[-1]
    for name, part in (("charging", charge), ("rest", rest)):
        if len(part) > 1:
            print(f"{name}: {len(part)} samples in {part[-1]['t']} s, longest gap {max(b['t'] - a['t'] for a, b in zip(part, part[1:]))} s")
    print(f"charge in: {last['mah']} mAh; highest {max(r['v'] for r in charge) / 1e6:.3f} V")
    print("temperatures, start / highest: " + ", ".join(
        f"{'battery' if k == 'temp' else k} {charge[0][k] / d:.1f} / {max(r[k] for r in charge + rest) / d:.1f} C" for k in SENSORS for d in (10 if k == "temp" else 1000,)))
    seen = []
    for r in charge:
        state = STATES[int(r["1006"], 16) & 7]
        if not seen or seen[-1][1] != state:
            seen.append((r["t"], state))
    print("charger states: " + ", ".join(f"{t} s {s}" for t, s in seen[:20]))
    quick = fast(folder / "fast.csv")
    print(dips(quick))
    if rest:
        at = [(n, next((r for r in rest if r["t"] >= n), None)) for n in (10, 30, 60, 120, 295)]
        print("rest voltage: " + ", ".join(f"{n} s {r['v'] / 1e6:.3f} V" for n, r in at if r))
        later = next((r for r in rest if r["t"] >= 60), None)
        if later and last["i"] > 50_000:
            print(f"resistance at the end: {(last['v'] - later['v']) / last['i']:.2f} ohm (after 1 min of rest)")
    print(f"end: {ended[1]}: {ended[2]}")

    if re.search("COULD NOT VERIFY|WATCH ALARM", log) or end[1] == "4":
        alarm = re.search("COULD NOT VERIFY.*|WATCH ALARM.*", log)
        print(f"FAILED: {alarm[0] if alarm else 'charging off was not verified'}")
        return 4
    if "mode=dry" in log:
        good = ended[1] == "TIME-LIMIT" and "rest complete" in log and bool(rest) and covers(quick, last["t"] + rest[-1]["t"]) and "WARM AT REST" not in log
        good = good and all(r["1042"] == "00" for r in charge + rest)
        print("REHEARSAL PASSED" if good else "REHEARSAL FAILED")
        return 0 if good else 1
    if max(r["v"] for r in charge) > FLOAT + 30_000:
        print("NO HOLD: the voltage went above 4.23 V. Nothing higher")
        return 6
    part, near = hold(charge, quick)
    if part:
        level = middle(part, "v")
        taper = sum(int(r["1006"], 16) & 7 == 4 for r in part) / len(part)
        print(f"held: from {part[0]['t']} to {part[-1]['t']} s at {level / 1e6:.4f} V, current {part[0]['i'] / 1000:.0f} to {part[-1]['i'] / 1000:.0f} mA")
        print(f"gauge against the chip's 4.20 V: {(level - FLOAT) / 1000:+.0f} mV")
        print(f"state taper in {taper:.0%} of it")
        if ended[1] not in PLANNED:
            print(f"HOLD PROVEN, but then ended by something else: {ended[2]}")
            return 1
        print("HOLD PROVEN: the voltage stood while the current fell")
        return 0
    tail = [r for r in charge if r["t"] > last["t"] - TAIL]
    if middle(tail, "v") > FLOAT + OFFSET and middle(tail, "i") > 260_000:
        print("NO HOLD: above 4.215 V at nearly the full current. Nothing higher")
        return 6
    if ended[1] == "INHIBIT":
        print("INHIBIT: the chip refused to charge or to go on")
        return 5
    if ended[1] in ("STOPPED", "NO-ANSWER"):
        print(f"ENDED EARLY: {ended[2]}")
        return 1
    top = next((r["t"] for r in charge if r["v"] >= FLOAT - 15_000), None)
    if (top is None or last["t"] - top < SPANS[0]) and not near.startswith("it stands at"):
        print(f"TOO SHORT: {0 if top is None else last['t'] - top} s near 4.20 V, 900 needed. Again from a higher start")
        return 5
    print(f"UNCLEAR: no hold shown: {near or 'no 15 min in a row to judge'}. The fast log first, before any repeat")
    return 5


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--estimate":
        show_estimate(int(sys.argv[2]))
    elif len(sys.argv) == 2:
        sys.exit(main(Path(sys.argv[1])))
    else:
        sys.exit(__doc__)
