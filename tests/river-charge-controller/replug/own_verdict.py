#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Verdict on a run of the replug kit (build/river-charge-replug/replug.sh). Same name and exits as ../own-charge/own_verdict.py, whose parts it uses.

  own_verdict.py dry|replug DIR     the last line is the verdict
Exit: 0 passed, 1 no result or not passed, 4 wrong: charging ends until it is understood.
"replug" is judged from the samples alone; the watcher's own words can only make it worse.
"""
import importlib.util
from pathlib import Path
import re
import statistics
import sys

spec = importlib.util.spec_from_file_location("own", Path(__file__).resolve().parent.parent / "own-charge/own_verdict.py")
own = importlib.util.module_from_spec(spec)
sys.dont_write_bytecode = True
spec.loader.exec_module(own)
PASS, OPEN, WRONG = own.PASS, own.OPEN, own.WRONG

RESUME_UV = 4_080_000   # as in river-charge.py: test_replug.py compares
R_LOAD = 380            # mohm, the same
END_S = 10              # charge enable 00 after the cable was last seen in
OUT_S = 30
MEASURE_S = 50          # the controller measures for a minute first; sooner is a start without measuring
AGAIN_S = 60
FLOW_UA = 200_000


def dry(d):
    code, words = own.dry(d)
    if code == PASS:
        log = own.common(d)[0]
        if not re.search(r"^buzzed 1$", log, re.M):
            return OPEN, "NOT PASSED: the phone did not buzz, so its cues would be missing"
        if re.search(r"^cable out at", log, re.M):
            words += "; the cable was pulled and came back, all limits held"
    return code, words


def replug(d):
    log, rows, bad = own.common(d)
    if bad:
        return bad
    word, why = own.ending(log)
    if word in ("FAULT", "NO-END"):
        return WRONG, f"FAILED: {why}"
    rows = [{"t": int(r["t"]), "v": int(r["v"]), "i": int(r["i"]), "on": r["1042"] != "00", "in": bool(int(r["1310"], 16) & 0x10),
             "chip": int(r["1006"], 16) & 7} for r in rows]
    for n, r in enumerate(rows):                # on for too long after the cable was last in, whatever the watcher said
        last = next((q["t"] for q in reversed(rows[:n + 1]) if q["in"]), None)
        if r["on"] and not r["in"] and (last is None or r["t"] - last > END_S):
            return WRONG, f"FAILED: charge enable on with the cable out at {r['t']}"
    if word == "ENOUGH":
        return OPEN, f"NO RESULT: {why}"
    if word != "DONE":
        return OPEN, f"NO RESULT: {word} {why}"
    if not re.search(r"^session end DONE$", log, re.M) or not re.search(r"^charging off verified: controller off", log, re.M):
        return OPEN, "NO RESULT: the end of the session is not complete"

    # 1. charging with the cable in, then the pull; charge enable must not go off before it
    out = next((n for n, r in enumerate(rows) if not r["in"]), None)
    if out is None:
        return OPEN, "NO RESULT: the cable was never out"
    before = rows[:out]
    on = [r for r in before if r["on"]]
    if len(on) < 6 or not all(r["on"] for r in before[before.index(on[0]):]) or before[-1]["t"] < rows[out]["t"] - 5:
        return OPEN, "NO RESULT: no steady charge right before the pull"
    if statistics.median(r["i"] for r in on[-5:]) < FLOW_UA:
        return OPEN, "NO RESULT: no charge current before the pull"
    # 2. off soon after it
    end = next((n for n in range(out, len(rows)) if not rows[n]["on"]), None)
    if end is None:
        return WRONG, "FAILED: the charge did not end"
    took = rows[end]["t"] - before[-1]["t"]
    if took > END_S or rows[end]["in"]:
        return OPEN, f"NO RESULT: charge enable first seen off {took} s after the pull, or with the cable back in"
    # 3. off for as long as the cable was out, 30 s or more without a break
    start = next((n for n in range(end, len(rows)) if rows[n]["on"]), None)
    if start is None:
        return OPEN, "NOT PASSED: no new charge"
    off = rows[end:start]
    if max(b["t"] - a["t"] for a, b in zip(rows[out - 1:], rows[out:])) > 20:
        return OPEN, "NO RESULT: readings are missing"
    back = max(n for n, r in enumerate(off) if not r["in"]) + 1         # the last replug
    gone, since = 0, None                                               # the longest time out; a plug may bounce
    for r in off:
        since = None if r["in"] else r["t"] if since is None else since
        gone = max(gone, r["t"] - since if since is not None else 0)
    if gone < OUT_S:
        return OPEN, f"NO RESULT: the cable was out for only {gone} s"
    if back == len(off):
        return WRONG, "FAILED: charge enable on as soon as the cable was in"
    # 4. a new charge after a new measurement, below the controller's limit for a replug
    waited = rows[start]["t"] - off[back]["t"]
    if waited < MEASURE_S:
        return WRONG, f"FAILED: a new charge {waited} s after the replug, without a full measurement"
    rest = statistics.median(r["v"] - min(r["i"], 0) * R_LOAD / 1000 for r in off[back:] if r["t"] >= rows[start]["t"] - 60)
    if rest >= RESUME_UV:
        return OPEN, f"NO RESULT: {rest / 1e6:.3f} V at rest after the replug, not below {RESUME_UV / 1e6:.2f} V"
    again = rows[start:]
    lasted = again[-1]["t"] - again[0]["t"]
    flow = [r for r in again if r["i"] >= FLOW_UA and r["chip"] in (1, 2, 3, 4)]
    if not all(r["on"] and r["in"] for r in again) or lasted < AGAIN_S or len(flow) < 0.8 * len(again):
        return OPEN, f"NOT PASSED: the new charge lasted {lasted} s, with current in {len(flow)} of {len(again)} samples"
    # 5. the controller's own reason
    m = re.search(r"^the first charge ended: (.*)$", log, re.M)
    # "the driver paused the charge" and nothing after it: it paused between the controller's reading and its confirmation, which names no cause
    if not m or not re.search(r"unplugged|cable came out|no USB input|^the driver paused the charge$", m[1]):
        return OPEN, f"NO RESULT: the controller gives another reason for the first end: {m[1] if m else 'none'}"
    return PASS, (f"off {took} s or less after the pull ({m[1]}), off for {gone} s without the cable, new charge {waited} s after the replug from {rest / 1e6:.3f} V at rest, "
                  f"{statistics.median(r['i'] for r in again) / 1000:.0f} mA for {lasted} s")


if __name__ == "__main__":
    try:
        code, words = {"dry": dry, "replug": replug}[sys.argv[1]](Path(sys.argv[2]))
    except (KeyError, ValueError, TypeError, IndexError) as e:
        code, words = OPEN, f"NO RESULT: the evidence does not parse ({type(e).__name__}: {e})"
    print(words)
    sys.exit(code)
