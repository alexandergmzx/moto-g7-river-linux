#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The verdict on made-up charges with noise like River's: real holds must be proven, everything that only looks
like one must not. Then each check of the verdict is taken out in turn, and a case must notice."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import math
import random
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
OHM, RISE = 0.41, 0.48          # ohm and mV per mAh, from the charges of 2026-12-24. There 80 mV came at once and 40 mV more within 5 to 10 min
FAST, SLOW_S = 0.66, 150


def charge(folder, ocv=4.065, seconds=2700, seed=1, amp=lambda t: 292, hold=4.200, end="TIME-LIMIT 2700 s", panel="4", busy=lambda t: 0.1, regs=lambda t: {},
           extra=lambda t: 0, ohm=OHM, noise=1.5, jag=lambda t: 0, fastlog=True, says=None):
    """hold: the chip's ceiling, or None. extra: mV on the reading. jag: mA taken away for a moment."""
    rnd, q, slow, log, fast, work = random.Random(seed), 0.0, 0.0, [], ["uptime"], 0.0
    log.append("session start mode=run")
    for t in range(0, seconds + 1, 5):
        rest = ocv + q * RISE / 1000 + slow
        quick = ohm * FAST
        i = 0 if t == 0 else amp(t) - jag(t)
        taper = False
        if hold and t and rest + i / 1000 * quick > hold:
            i, taper = max(0, (hold - rest) / quick * 1000), True
        slow += (i / 1000 * ohm * (1 - FAST) - slow) * 5 / SLOW_S
        volt = rest + i / 1000 * quick + rnd.gauss(0, noise) / 1000 + extra(t) / 1000
        q += i * 5 / 3600
        r = {"1107": "0a", "110b": "95", "1061": "06", "1070": "3c", "1370": "0a", **regs(t)}
        words = " ".join(f"{k}={v}" for k, v in r.items())
        log.append(f"sample t={t} v={volt * 1e6:.0f} i={i * 1000 + rnd.gauss(0, 700):.0f} temp=265 1042={'01' if t else '00'} 1006={says or ('44' if taper else '43' if t else '47')} 1007=08 1310=10 "
                   f"{words} chg=28000 msm=28000 pa=28000 xo=28000 panel={panel} mah={q:.0f}")
        for k in range(5 if fastlog else 0):
            work += busy(t) * 100
            up = 1000 + t + k
            fast.append(f"{up:.2f},{volt * 1e6:.0f},{i * 1000:.0f},43,08,00,01,0a,0a,95,80,10,{work:.0f},{(t + k + 1) * 100 - work:.0f}")
    log += [f"ended {end}", "charging off verified"]
    log += [f"rest t={t} v={(ocv + q * RISE / 1000) * 1e6:.0f} i=0 temp=265 1042=00 1006=47 chg=28000 msm=28000 pa=28000 xo=28000 panel=4 mah={q:.0f}" for t in range(0, 300, 5)]
    log += ["rest complete", "session end rc=1"]
    folder.mkdir()
    (folder / "log.txt").write_text("\n".join(log) + "\n")
    (folder / "fast.csv").write_text("\n".join(fast) + "\n")


def drop(rate, at=0):
    return lambda t: max(100, 292 - rate * max(0, t - at) / 60)


def cancels(whole, at):
    """A port that from "at" on gives less at just the rate at which the battery's own voltage rises."""
    return lambda t: whole * math.exp(-max(0, t - at) * RISE / 3600 / OHM)


REAL = [dict(ocv=v / 1000, seed=n, ohm=o) for n, (v, o) in enumerate([(4040, 0.41), (4050, 0.41), (4065, 0.41), (4077, 0.41), (4065, 0.35), (4050, 0.47), (4077, 0.47)])]
REAL += [dict(hold=4.225, ocv=4.061), dict(hold=4.212), dict(hold=4.189), dict(jag=lambda t: 140 if t % 400 == 0 else 0)]        # gauge 12 mV off; River's known single low samples
CASES = [(o, 0, "HOLD PROVEN") for o in REAL] + [
    (dict(hold=None, ocv=4.06, seconds=1700, amp=drop(2.5)), 5, "the voltage still rises"),
    (dict(hold=None, ocv=4.077, end="STOPPED battery voltage 4230500"), 6, "NO HOLD: the voltage went above 4.23 V"),
    (dict(hold=None, ocv=4.05, seconds=1400), 6, "NO HOLD: above 4.215 V"), (dict(hold=4.234, ocv=4.077), 6, "NO HOLD: the voltage went above 4.23 V"),
    # a port that gives less and less: the reading stands still because the two effects cancel
    (dict(hold=None, amp=drop(5)), 5, "UNCLEAR"), (dict(hold=None, amp=cancels(292, 500)), 5, "gives less looks the same"), (dict(says="43"), 5, "gives less looks the same"), (dict(hold=None, ocv=4.081, amp=drop(5, 60)), 5, "UNCLEAR"),
    (dict(hold=None, ocv=4.085, amp=lambda t: drop(5)(t) - 20), 5, "UNCLEAR"),
    (dict(hold=None, ocv=4.0826, amp=cancels(240, 600), says="44"), 5, "was not whole"),
    (dict(hold=None, ocv=4.079, amp=drop(5.2, 60), busy=lambda t: 0.1 + t / 3600), 5, "UNCLEAR"),
    (dict(busy=lambda t: 0.1 + 0.85 * t / 2700), 5, "own load changed"),
    (dict(regs=lambda t: {"1107": "07"} if t > 300 else {}), 5, "the input was not as"), (dict(regs=lambda t: {"1107": "07"} if t == 100 else {}), 5, "1107"),
    (dict(panel="0"), 5, "the screen was lit"), (dict(panel="none"), 5, "the screen was lit"), (dict(noise=9), 5, "not smooth"),
    (dict(extra=lambda t: 12 * max(0, t - 1900) / 300 if t > 1900 else 0, seconds=2400), 5, "UNCLEAR"),
    (dict(hold=4.180), 5, "from the chip's 4.20 V"), (dict(seconds=1000), 5, "TOO SHORT"), (dict(ocv=4.127), 5, "UNCLEAR"), (dict(fastlog=False), 5, "the fast log is missing"),
    (dict(end="STOPPED battery temperature 351"), 1, "ended by something else"), (dict(end="STOPPED the cable is out", seconds=700), 1, "ENDED EARLY"),
    (dict(end="NO-ANSWER nobody", seconds=700), 1, "ENDED EARLY"),
]
# One check of the verdict taken out: at least one case above must then come out differently
WITHOUT = [
    ("if volts[2] - volts[0] > FLAT:", "if False:"), ("if max(volts) - min(volts) > FLAT:", "if False:"), ("> RAGGED:", "> 1e9:"), ('re.fullmatch("[1-4]+", r["panel"])', "True"),
    ("if not -OFFSET <= level - FLOAT <= ABOVE:", "if False:"), ("middle(before, \"i\") < FULL_UA", "False"), ("    if changed:", "    if False:"),
    ("max(loads) - min(loads) > LOAD", "False"), ("if taper < TAPER:", "if False:"), ('middle(after[-12:], "v") > level + FLAT', "False"), ("> FLOAT + 30_000", "> 1e9"), ("if ended[1] not in PLANNED:", "if False:"),
]


def verdict(script, folder):
    r = subprocess.run([sys.executable, "-I", script, folder], capture_output=True, text=True, timeout=100)
    return r.returncode, r.stdout + r.stderr


def main():
    began, bad = time.monotonic(), []
    with tempfile.TemporaryDirectory() as root, ThreadPoolExecutor(8) as pool:
        root = Path(root)
        for n, (options, _, _) in enumerate(CASES):
            charge(root / f"c{n}", **options)
        good = list(pool.map(lambda n: verdict(HERE / "verdict.py", root / f"c{n}"), range(len(CASES))))
        for n, ((options, code, words), (got, text)) in enumerate(zip(CASES, good)):
            if got != code or words not in text:
                bad.append(f"case {n} {[k for k in options]}: wanted {code} {words!r}, got {got}\n{text[-700:]}")
        # The changed copies keep their place in the tree, for the import
        source = (HERE / "verdict.py").read_text()
        copy = root / "tests/river-x18-ceiling"
        copy.mkdir(parents=True)
        (root / "tests/river-charger").symlink_to(HERE.parent / "river-charger")
        for n, (old, new) in enumerate(WITHOUT):
            assert source.count(old) == 1, old
            (copy / f"v{n}.py").write_text(source.replace(old, new))
        jobs = {n: [pool.submit(verdict, copy / f"v{n}.py", root / f"c{k}") for k in range(len(CASES))] for n in range(len(WITHOUT))}
        for n, results in jobs.items():
            if all(job.result() == was for job, was in zip(results, good)):
                bad.append(f"without {WITHOUT[n][0]!r} nothing changes")
    print("\n\n".join(bad))
    if bad:
        sys.exit(f"FAILED: {len(bad)}")
    print(f"OK: {len(CASES)} charges and {len(WITHOUT)} checks taken out, in {time.monotonic() - began:.0f} s")


if __name__ == "__main__":
    main()
