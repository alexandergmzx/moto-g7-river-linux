#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""What the battery display said during a run of build/riverX15-charge/charge.sh, judged against the charger's registers.

  display_verdict.py rehearse|charge DIR     the last line is the verdict, "DISPLAY OK|WRONG|NOT SHOWN: ..."
Exit: 0 as docs/research/river-charging-display.md expects, 1 not enough seen, 4 wrong. A finding about the display only: the charge has a
verdict of its own, and the kit goes on or stops without looking at this one.

Expected of the gauge: no charger supply, or no cable: Discharging. Charger state 1 to 4: Charging. Any other state: Not charging, also where the
charger itself says Full. The registers decide, not the charger's word, which is only used to name the cause.
"""
from pathlib import Path
import re
import sys

OK, OPEN, WRONG = 0, 1, 4
MIN = 10            # steady samples of each kind; of the held ones so many after the last charging one
SINGLE = 0.02       # so many of them may read Discharging one at a time: the gauge only tries the charger's lock


def read(d, name):
    f = d / name
    return f.read_text(errors="replace") if f.exists() else ""


def samples(d):
    log = max(read(d, "log.txt"), read(d, "phone-log"), key=len)
    rows = [dict(w.split("=", 1) for w in line.split()[1:]) for line in log.splitlines() if re.match(r"sample .* charger=\S+$", line)]
    for r in rows:
        state, cable = int(r["1006"], 16) & 7, bool(int(r["1310"], 16) & 0x10)
        r["kind"] = ("no driver" if r["charger"] == "none" else "cable out" if not cable
                     else "charging" if r["1042"] == "01" and state in (1, 2, 3, 4) else "held" if r["1042"] == "00" and state not in (1, 2, 3, 4) else "between")
    # The values of one sample are read one after the other, so the first one after a change may still be mixed
    return [b for a, b, c in zip([rows[0], *rows], rows, [*rows[1:], rows[-1]]) if a["kind"] == b["kind"] == c["kind"] != "between"] if rows else []


WANT = {"no driver": "Discharging", "cable out": "Discharging", "charging": "Charging", "held": "Not_charging"}


def judge(kind, d):
    rows = samples(d)
    parts, wrong, missing = [], [], []
    for name in ("no driver",) if kind == "rehearse" else ("charging", "held"):
        mine = [r for r in rows if r["kind"] == name]
        bad = [n for n, r in enumerate(mine) if r["gauge"] != WANT[name]]
        words = WANT[name].replace("_", " ")
        if len(mine) < MIN:
            missing.append(f"{name}: only {len(mine)} steady samples")
        if any(mine[n]["gauge"] != "none" for n in bad):
            single = name != "no driver" and all(mine[n]["gauge"] == "Discharging" for n in bad) and all(b - a > 1 for a, b in zip(bad, bad[1:]))
            if single and len(bad) <= max(1, SINGLE * len(mine)) and len(mine) >= MIN:
                parts.append(f"{name}: {words} in {len(mine) - len(bad)} of {len(mine)} samples, else single readings of Discharging")
                continue
            first = next(mine[n] for n in bad if mine[n]["gauge"] != "none")
            wrong.append(f"{name}: the gauge said {first['gauge'].replace('_', ' ')} at {first['t']}, not {words}, wrong in {len(bad)} of {len(mine)} samples; "
                         f"the charger said {first['charger'].replace('_', ' ')}")
        elif bad:
            missing.append(f"{name}: the gauge's status could not be read in {len(bad)} of {len(mine)} samples")
        else:
            parts.append(f"{name}: {words} in all {len(mine)} samples")
    if kind == "charge" and any(r["kind"] == "no driver" for r in rows):
        wrong.append("the charger's supply was gone with the driver loaded")
    # The case the fix exists for is the time after the charge: what was held before the start does not stand for it
    last = max((n for n, r in enumerate(rows) if r["kind"] == "charging"), default=None)
    if kind == "charge" and last is not None:
        after = sum(r["kind"] == "held" for r in rows[last:])
        if after < MIN:
            missing.append(f"held after the charge: only {after} steady samples")
    # before the driver is loaded and after it is unloaded
    seen = {}
    for line in read(d, "display.txt").splitlines():
        when, *said = line.split()
        seen[when] = said
    for when in ("preflight", "postflight") if kind == "rehearse" else ("preflight", "ready", "postflight"):
        said = seen.get(when, [])
        if len(said) != 2 or said[0] == "none":
            missing.append(f"{when}, without the driver: not read")
        elif said != ["Discharging", "none"]:
            wrong.append(f"{when}, without the driver: gauge {said[0].replace('_', ' ')}, charger {said[1].replace('_', ' ')}")
    if not wrong and not missing:
        parts.append("Discharging before and after the driver")
    if wrong:
        return WRONG, "DISPLAY WRONG: " + "; ".join(wrong)
    if missing:
        return OPEN, "DISPLAY NOT SHOWN: " + "; ".join(missing + parts)
    return OK, "DISPLAY OK: " + "; ".join(parts)


if __name__ == "__main__":
    try:
        assert sys.argv[1] in ("rehearse", "charge")
        code, words = judge(sys.argv[1], Path(sys.argv[2]))
    except (KeyError, ValueError, TypeError, IndexError, AssertionError) as e:
        code, words = OPEN, f"DISPLAY NOT SHOWN: the evidence does not parse ({type(e).__name__}: {e})"
    print(words)
    sys.exit(code)
