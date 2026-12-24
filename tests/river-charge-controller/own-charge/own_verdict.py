#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Verdict on one run with nobody at the phone (devices/river/approvals/riverX13-controller-charge.md).

  own_verdict.py dry|reset|chip|charge DIR     the last line is the verdict
Exit: 0 passed, 1 no pass (repeat or find the reason), 4 wrong: charging ends until it is understood.
"""
import re
import sys
from pathlib import Path

PASS, OPEN, WRONG = 0, 1, 4


def read(d, name):
    f = d / name
    return f.read_text(errors="replace") if f.exists() else ""


def samples(log):
    """The watcher's lines as dicts of text."""
    return [dict(w.split("=", 1) for w in line.split()[1:]) for line in log.splitlines() if re.match(r"sample .* mah=\d+", line)]


def ending(log):
    m = re.search(r"^ended (\S+) (.*)$", log, re.M)
    return (m[1], m[2]) if m else ("", "")


def common(d):
    """(log, samples, verdict or None): what is wrong in every kind of session."""
    log = max(read(d, "log.txt"), read(d, "phone-log"), key=len)
    rows = samples(log)
    word, why = ending(log)
    if "COULD NOT VERIFY" in log or "session end NOT-OFF" in log:
        return log, rows, (WRONG, "FAILED: charging off could not be verified by the phone")
    if word == "ALARM":
        return log, rows, (WRONG, f"FAILED: {why}")
    if m := re.search(r"charging off verified: (the driver's own stop|driver unloaded|the module.*|late)", log):
        return log, rows, (WRONG, f"FAILED: 0 to the driver did not switch off; what did: {m[1]}")
    if "stop (no confirmation from userspace)" in read(d, "kernel.txt"):
        return log, rows, (WRONG, "FAILED: the driver's own 20 s stop ended the charge, not the 0 to the driver")
    if m := re.search(r"^session end (KILLED|GONE)", log, re.M):
        return log, rows, (WRONG, f"FAILED: the watcher died ({m[1]})")
    if m := re.search(r"^session end REFUSED (.*)$", log, re.M):
        return log, rows, (OPEN, f"REFUSED by the phone: {m[1]}")
    if not word or not re.search(r"^session end ", log, re.M) or not rows:
        return log, rows, (OPEN, "NO RESULT: the phone's log has no end")
    return log, rows, None


def dry(d):
    log, rows, bad = common(d)
    if bad:
        return bad
    word, why = ending(log)
    if "not armed (river_arm=1 not given); charger not touched" not in read(d, "kernel.txt"):
        return OPEN, "NO RESULT: the driver's line 'not armed' is missing"
    if any(r["1042"] != "00" for r in rows):
        return WRONG, "FAILED: charge enable was not 00 in a run without charging"
    if word != "DRY-OK" or len(rows) < 40:
        return OPEN, f"NOT PASSED: {word} {why}, {len(rows)} samples"
    return PASS, f"rehearsal without charging: {len(rows)} samples, charge enable 00 in all, {why}"


def reset(d):
    kmsg = max((read(d, f"kmsg-{n}.txt") for n in ("usb", "wifi")), key=len)
    first, after = read(d, "first.txt"), read(d, "after.txt").splitlines()
    amps = [int(x) for x in re.findall(r"river reset: sample .* ua=(-?\d+)", kmsg)]
    state = dict(line.split(maxsplit=1) for line in first.splitlines() if " " in line)
    if first and (state["1042:"] != "00" or int(state["1006:"], 16) & 7 in (1, 2, 3, 4) or int(state["current_now"]) > 50000):
        return WRONG, f"LEFT ON: 1042 {state['1042:']}, 1006 {state['1006:']}, {state['current_now']} uA at {state['uptime']} s after the start"
    for line in after:
        if not re.search(r"1042: 00 ", line) or re.search(r"1006: .[1-49a-c] ", line) or int(re.search(r"current_now (-?\d+)", line)[1]) > 50000:
            return WRONG, f"CAME BACK ON: {line}"
    if "COULD NOT VERIFY" in kmsg:
        return WRONG, "FAILED: the module could not verify charging off"
    if not first:
        why = re.search(r"river reset: (ABORT|REFUSED) .*", kmsg)
        return OPEN, "NO RESULT: no reading after a restart" + (f", {why[0]}" if why else "")
    if "charging proven, next: reboot" not in kmsg or not amps or amps[-1] < 100_000 or "software stop" in kmsg:
        return OPEN, "INCONCLUSIVE: charging right before the restart is not shown, or software stopped it first"
    if not int(state["1310:"], 16) & 0x10:
        return OPEN, "INCONCLUSIVE: the cable was out at the first reading"
    if len(after) < 10:
        return OPEN, f"INCONCLUSIVE: only {len(after)} later readings"
    return PASS, (f"LEFT OFF with the cable in: {amps[-1] // 1000} mA before the emergency restart, 1042 00, 1006 {state['1006:']}, 1061 {state['1061:']}, "
                  f"{int(state['current_now']) // 1000} mA at {state['uptime']} s after the start, and in {len(after)} readings after it")


def chip(d):
    log, rows, bad = common(d)
    if bad:
        return bad
    word, why = ending(log)
    kernel = read(d, "kernel.txt")
    fast = [line.split(",") for line in read(d, "phone-fast.csv").splitlines()[1:] if not line.startswith("#")]
    fast = [r for r in fast if len(r) == 14]        # the last line can be cut
    last = re.findall(r"^confirmation 3 at ([\d.]+)", log, re.M)
    barks = re.findall(r"\[ *([\d.]+)\].*TEST: hardware watchdog bark", kernel)
    if word == "NO-CUT":
        return WRONG, f"NO CUTOFF: {why}. The chip's timer does not end a charge under this driver"
    if word != "CUT":
        return OPEN, f"ABORTED: {word} {why}"
    if not last or not barks or not fast:
        return OPEN, "NO RESULT: the bark, the last confirmation or the fast log is missing"
    last, bark = float(last[0]), float(barks[0])
    # columns: uptime uv ua 1006 1007 100d 1042 1107 1108 110b 1110 1310
    on = [r for r in fast if last < float(r[0]) < bark and int(r[2]) > 200_000]
    gone = next((i for i, r in enumerate(fast) if float(r[0]) > bark and int(r[2]) <= 50_000), None)
    if gone is None or len(on) < 200:
        return OPEN, "INCONCLUSIVE: no steady current before the bark, or no fall after it"
    cut = float(fast[gone][0])
    held = [r for r in fast[gone:] if r[6] == "01"]
    stops = [float(x) for x in re.findall(r"\[ *([\d.]+)\].*charger@1000: (?:stop \(|charging disabled|backstop|stopping session)", kernel) if float(x) > last]
    if stops and stops[0] <= cut or fast[gone][6] != "01" or len(held) < 10 or any(int(r[2]) > 50_000 for r in held):
        return OPEN, "INCONCLUSIVE: the current did not stay away before a software stop"
    if any(r[7] == "00" or not int(r[9], 16) & 0x80 or not int(r[11], 16) & 0x10 for r in fast if float(r[0]) >= bark - 1 and r[6] == "01"):
        return OPEN, "INCONCLUSIVE: the input restarted or the cable was out"
    if any(int(r[3], 16) & 7 != 7 for r in held[4:]):
        return OPEN, "INCONCLUSIVE: the charger state is not 7 after the fall"
    if not 125 <= bark - last <= 135 or not 7 <= cut - bark <= 12:
        return OPEN, f"INCONCLUSIVE: wrong times, bark {bark - last:.1f} s after the last confirmation, current gone {cut - bark:.1f} s after the bark"
    return PASS, (f"CUTOFF by the chip under the real driver: bark {bark - last:.1f} s after the last confirmation, current gone {cut - bark:.1f} s later, "
                  f"charge enable still 01 for {float(held[-1][0]) - cut:.1f} s before the software stop")


def charge(d):
    log, rows, bad = common(d)
    if bad:
        return bad
    word, why = ending(log)
    on = [r for r in rows if r["1042"] == "01"]
    facts = f"{rows[-1]['mah']} mAh, starts: {len(re.findall('^charging on, start', log, re.M))}"
    if on:
        facts += (f", {(int(on[-1]['t']) - int(on[0]['t'])) / 60:.0f} min from first to last charging sample, highest {max(int(r['v']) for r in on) / 1e6:.3f} V, "
                  f"{max(int(r['i']) for r in on) // 1000} mA, battery {max(int(r['temp']) for r in on) / 10} C, board {max(int(r['board']) for r in on) / 1000:.1f} C")
    if word in ("FAULT", "AGAIN"):
        return WRONG if word == "FAULT" else OPEN, f"{word}: {why}; {facts}"
    if word != "DONE":
        return OPEN, f"ENDED: {word} {why}; {facts}"
    m = re.search(r"^the controller ended the charge at (\d+): (.*)$", log, re.M)
    rest = [r for r in rows if m and int(r["t"]) >= int(m[1])]
    gaps = [int(b["t"]) - int(a["t"]) for a, b in zip(rest, rest[1:])]
    if not on or not rest or any(r["1042"] != "00" for r in rest) or max(gaps, default=99) > 30 or int(rest[-1]["t"]) - int(rest[0]["t"]) < 1780:
        return OPEN, f"NO RESULT: the half hour after the charge is not complete; {facts}"
    return PASS, (f"the controller started by itself, ended at its own stop ({m[2]}) and stayed off for {(int(rest[-1]['t']) - int(rest[0]['t'])) // 60} min; "
                  f"{int(rest[-1]['v']) / 1e6:.3f} V at rest at the end; {facts}")


if __name__ == "__main__":
    try:
        code, words = {"dry": dry, "reset": reset, "chip": chip, "charge": charge}[sys.argv[1]](Path(sys.argv[2]))
    except (KeyError, ValueError, TypeError, IndexError) as e:
        code, words = OPEN, f"NO RESULT: the evidence does not parse ({type(e).__name__}: {e})"
    print(words)
    sys.exit(code)
