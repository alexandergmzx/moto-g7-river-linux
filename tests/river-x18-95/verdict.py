#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Verdict on the charge at the 4.33 V setting: did the chip hold the voltage, and where did the battery end?
Record: devices/river/approvals/riverX18-95.md. The judgement of a hold is that of tests/river-x18-ceiling/verdict.py.

  verdict.py DIR       log.txt and fast.csv of one session
Exit: 0 hold proven and ended by the falling current, or rehearsal passed; 1 ended early, or a temperature limit at rest; 3 no result; 4 failed (alarm);
5 ended as planned, but not both; 6 the voltage went higher than a hold. River's own charging comes back only after 0 and 5.
"""
import importlib.util
from pathlib import Path
import re
import sys

sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("ceiling_verdict", Path(__file__).resolve().parents[1] / "river-x18-ceiling/verdict.py")
v = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v)
v.FLOAT, v.ABOVE, v.INPUT = 4_330_000, 38_000, {**v.INPUT, "1070": "49"}      # expected at 4.355 V, 25 mV above the setting
TOP = 4_370_000         # uV: the phone's own limit
# Rest voltage, uV: charge in per cent. River's 25 C table (sdm632-motorola-river.dts, table 3), the part used here
OCV = ((4155700, 82), (4178300, 84), (4201200, 86), (4224300, 88), (4247800, 90), (4271400, 92), (4295500, 94), (4321600, 96), (4349900, 98), (4380000, 100))


def percent(uv):
    for (v0, p0), (v1, p1) in zip(OCV, OCV[1:]):
        if v0 <= uv <= v1:
            return f"{p0 + (p1 - p0) * (uv - v0) / (v1 - v0):.0f} %"
    return "outside the table's part"


def main(folder):
    log = (folder / "log.txt").read_text() if (folder / "log.txt").exists() else ""
    rows = []
    for m in re.finditer(r"^(sample|rest) (t=.*)$", log, re.M):
        words = dict(re.findall(r"(\w+)=(-?\w+)", m[2]))
        rows.append((m[1], {k: int(x) if k in ("t", "v", "i", "mah", *v.SENSORS) else x for k, x in words.items()}))
    charge = [r for kind, r in rows if kind == "sample"]
    rest = [r for kind, r in rows if kind == "rest"]
    ended = re.search(r"^ended (\S+) (.*)$", log, re.M)
    end = re.search(r"^session end rc=(\d)$", log, re.M)
    if not charge or not ended or not end:
        print("NO RESULT: the phone's log is not complete")
        return 3
    last, top = charge[-1], max(r["v"] for r in charge)
    for name, part in (("charging", charge), ("rest", rest)):
        if len(part) > 1:
            print(f"{name}: {len(part)} samples in {part[-1]['t']} s, longest gap {max(b['t'] - a['t'] for a, b in zip(part, part[1:]))} s")
    print(f"charge in: {last['mah']} mAh; highest {top / 1e6:.4f} V")
    print("temperatures, start / highest: " + ", ".join(
        f"{'battery' if k == 'temp' else k} {charge[0][k] / d:.1f} / {max(r[k] for r in charge + rest) / d:.1f} C" for k in v.SENSORS for d in (10 if k == "temp" else 1000,)))
    quick = v.fast(folder / "fast.csv")
    print(v.dips(quick))
    if rest:
        at = [(n, next((r for r in rest if r["t"] >= n), None)) for n in (10, 60, 300, 900, 1790)]
        print("rest voltage: " + ", ".join(f"{n} s {r['v'] / 1e6:.3f} V" for n, r in at if r) + f"; the last one is {percent(rest[-1]['v'])} on the table")
    print(f"end: {ended[1]}: {ended[2]}")
    if re.search("COULD NOT VERIFY|WATCH ALARM", log) or end[1] == "4":
        alarm = re.search("COULD NOT VERIFY.*|WATCH ALARM.*", log)
        print(f"FAILED: {alarm[0] if alarm else 'charging off was not verified'}")
        return 4
    if "mode=dry" in log:
        good = ended[1] == "TIME-LIMIT" and "rest complete" in log and bool(rest) and v.covers(quick, last["t"] + rest[-1]["t"])
        good = good and all(r["1042"] == "00" and r["1070"] == "49" for r in charge) and "WARM AT REST" not in log
        print("REHEARSAL PASSED" if good else "REHEARSAL FAILED")
        return 0 if good else 1
    if "WARM AT REST" in log:
        print("WARM AFTER THE CHARGE: " + re.search("WARM AT REST (.*)", log)[1])
        return 1
    if top > TOP:
        print("NO HOLD: the voltage went above 4.37 V. Nothing higher")
        return 6
    part, near = v.hold(charge, quick)
    if part:
        level = v.middle(part, "v")
        print(f"held: from {part[0]['t']} to {part[-1]['t']} s at {level / 1e6:.4f} V, {(level - v.FLOAT) / 1000:+.0f} mV from the setting, "
              f"current {part[0]['i'] / 1000:.0f} to {part[-1]['i'] / 1000:.0f} mA")
    if ended[1] in ("STOPPED", "NO-ANSWER"):
        print(f"ENDED EARLY: {ended[2]}")
        return 1
    current = ended[1] == "FULL" and ended[2].startswith("down to ")
    if part and current:
        print("95 % CHARGE PROVEN: the voltage stood, the current fell, and the phone ended the charge by it")
        return 0
    print("NOT PROVEN: " + "; ".join(x for x in ("" if part else near or "no 15 min near the setting", "" if current else "not ended by the falling current") if x).replace("4.20 V", "4.33 V").replace("+30 mV", "+38 mV"))
    return 5


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])) if len(sys.argv) == 2 else __doc__)
