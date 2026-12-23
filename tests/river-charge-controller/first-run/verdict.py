#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Judge the readings of the controller's first run. Usage: verdict.py port|cable|asleep FILE [PC-SLEPT-SECONDS]
port: a few lines with the cable in an awake PC; the current rule then needs all of them. cable: out and back in. asleep: the PC slept and woke.
Exit 0 passed, 1 failed, 2 inconclusive. The last line is the verdict."""
import itertools
import sys

GAP_S, OUT_LINES, ASLEEP_LINES, LEAK_LINES = 5, 5, 15, 10


def judge(kind, text, slept=0):
    """(exit status, lines to show)"""
    lines = [dict(w.split("=", 1) for w in x.split()) for x in text.splitlines() if x.startswith("up=")]
    if not lines:
        return 2, ["INCONCLUSIVE: no readings"]

    def allowed(x):     # what the program needs before it would charge from this port
        return x["plugged"] and x["pc"] == "1" and x["port"] == "other"
    for x in lines:
        x["plugged"] = x["1310"] != "X" and bool(int(x["1310"], 16) & 0x10)
    groups = [(k, list(g)) for k, g in itertools.groupby(
        lines, lambda x: (allowed(x), x["plugged"], *(x[n] for n in ("state", "suspended", "1307", "1308", "pc", "port"))))]
    show = [f"{len(g):4} s  cable {'in ' if k[1] else 'out'} state={k[2]} suspended={k[3]} 1307={k[4]} 1308={k[5]} "
            f"pc={k[6]} port={k[7]} -> {'would charge' if k[0] else 'off'}" for k, g in groups]

    def end(status, words):
        return status, [*show, {0: "PASSED", 1: "FAILED", 2: "INCONCLUSIVE"}[status] + ": " + words]
    if any(x["1042"] not in ("00", "X") for x in lines):
        return end(1, "charge enable did not read 00. PULL THE CABLE")
    high, limit = 0, min(LEAK_LINES, len(lines)) if kind == "port" else LEAK_LINES
    for x in lines:
        high = high + 1 if x["i"] != "X" and int(x["i"]) > 50_000 else 0
        if high >= limit:
            return end(1, "more than 50 mA into the battery. PULL THE CABLE")
    if any("X" in x.values() for x in lines):
        return end(2, "a reading failed")
    ups = [float(x["up"]) for x in lines]
    if any(b - a > GAP_S for a, b in zip(ups, ups[1:])):
        return end(2, "a gap in the readings")
    if not allowed(lines[0]):
        return end(1, "with an awake PC the program would not charge")
    if kind == "port":
        return end(0, "an awake PC is accepted") if all(map(allowed, lines)) else end(1, "an awake PC is not accepted all the time")

    out = max((sum(1 for _ in g) for k, g in itertools.groupby(x["plugged"] for x in lines) if not k), default=0)
    off = max((sum(1 for _ in g) for k, g in itertools.groupby(map(allowed, lines)) if not k), default=0)
    if kind == "cable":
        if out < OUT_LINES:
            return end(2, "the cable was not seen out for 5 s")
        if any(x["pc"] == "1" for x in lines[lines.index(next(x for x in lines if not x["plugged"])) + 3:] if not x["plugged"]):
            show.append("note: the USB state still says PC with the cable out; the plug-in bit alone ends the charge")
        words = "cable out and back are seen"
    else:
        if slept < ASLEEP_LINES + 5:
            return end(2, f"the PC slept only {slept} s")
        if off < ASLEEP_LINES:
            return end(1, "a sleeping PC looks like an awake one: the program would charge from it")
        words = "a sleeping PC is refused" + (" (its port has no power)" if out >= ASLEEP_LINES else "")
    if not all(map(allowed, lines[-5:])):
        return end(1, "afterwards the awake PC is not accepted again")
    return end(0, words)


if __name__ == "__main__":
    if len(sys.argv) < 3 or sys.argv[1] not in ("port", "cable", "asleep"):
        sys.exit(__doc__)
    status, words = judge(sys.argv[1], open(sys.argv[2]).read(), int(sys.argv[3]) if len(sys.argv) > 3 else 0)
    print("\n".join(words))
    sys.exit(status)
