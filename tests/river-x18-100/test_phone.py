#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The phone script of the 4.37 V charge in dash and BusyBox ash on the made-up phone of tests/river-x18-ceiling, and the verdicts.
Every limit of the 4.20 V kit is tried again with the new numbers; with a protection taken out, its test must no longer pass."""
from concurrent.futures import ThreadPoolExecutor
import importlib.util
import os
from pathlib import Path
import re
import sys
import tempfile
import threading

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("ceiling_phone", HERE.parent / "river-x18-ceiling/test_phone.py")
old = importlib.util.module_from_spec(spec)
spec.loader.exec_module(old)
KIT = old.REPO / "build/riverX18-100"
CEILING = old.KIT                                             # Tree swaps old.KIT for a moment, while other tests run
REAL = "float=4.37 offset=26 v=4.16 size=2200 ohm=0.42 "       # a battery like River's; the chip holds 26 mV more than its setting
EARLY, ALARM, RESULT, GOOD = (1, 1), (4, 4), (1, 5), (0, 0)
LONG, SHORT = {"secs": 14400, "cap": 800, "rest": 300}, {"secs": 900, "rest": 60}
PROVEN = "4.37 V CHARGE PROVEN"
LOCK = threading.Lock()        # Tree changes old.KIT for a moment


class Tree(old.Tree):
    """As the old one, with this kit's script and verdict. The answer is renewed all the time, or never."""

    def __init__(self, root, shell, faults="", without=(), renew=True):
        with LOCK, tempfile.TemporaryDirectory(dir=root) as d:
            text = (KIT / "phone.sh").read_text()
            if renew:       # the PC's part: a new lease at every look
                line = '\tend=$(cat "$LEASE" 2>/dev/null)\n'
                assert text.count(line) == 1
                text = text.replace(line, '\techo $((now + 120)) > "$LEASE"\n' + line)
            (Path(d) / "ceiling-phone.sh").write_text(text)
            kept, old.KIT = old.KIT, Path(d)
            try:
                super().__init__(root, shell, faults, without)
            finally:
                old.KIT = kept

    def go(self, mode="run", secs=14400, cap=800, rest=300, lease=300):
        assert self.phone("lease", lease).returncode == 0
        code = self.phone(mode, secs, cap, rest, "ID").returncode
        d = self.t / "evidence"
        d.mkdir()
        (d / "log.txt").write_text((self.t / "tmp/x18-ceiling.log").read_text())
        csv = self.t / "tmp/x18-ceiling.csv"
        (d / "fast.csv").write_text(csv.read_text() if csv.exists() else "")
        r = old.subprocess.run([sys.executable, "-I", HERE / "verdict.py", d], capture_output=True, text=True)
        return code, r.returncode, r.stdout + r.stderr + (d / "log.txt").read_text()


CASES = [       # faults, options, (phone, verdict) status, words
    ("", LONG, GOOD, PROVEN), ("still", LONG, GOOD, PROVEN), ("offset=0", LONG, GOOD, PROVEN),
    ("", {"mode": "dry", "secs": 180, "rest": 60}, GOOD, "REHEARSAL PASSED"),
    ("resthot", LONG, (0, 1), "WARM AFTER THE CHARGE"),
    # not ended by the falling current, or no hold
    ("nohold", LONG, (1, 6), "above 4.400 V"), ("offset=45", LONG, (1, 6), "above 4.400 V"),
    ("offset=-30", LONG, (0, 5), "charger state 5"), ("state3", LONG, (0, 5), "charger state 5"),
    ("weak=60", LONG, (0, 5), "NOT PROVEN: the voltage still rises"), ("", {**LONG, "secs": 1500}, RESULT, "not ended by the falling current"),
    ("lit", LONG, (0, 5), "the screen was lit"),
    # the driver's pauses
    ("pause=100", SHORT, EARLY, "charger state 6"), ("pause=101 deaf", SHORT, EARLY, "charger state 6"),
    ("inhibit", SHORT, RESULT, "charger state 0"), ("pull=100", SHORT, EARLY, "ENDED EARLY"),
    # temperatures
    ("hot=100", LONG, EARLY, "at the start"), ("burst=100", SHORT, EARLY, "sensor battery rose"), ("jump=100", SHORT, EARLY, "sensor battery jumped"),
    ("boardhot=100", LONG, EARLY, "the battery sensor has not followed"), ("boardburst=100", SHORT, EARLY, "sensor pa rose"),
    ("dead=100", LONG, EARLY, "no change for 10 min in the sensors: xo"), ("frozen=100", LONG, EARLY, "in the sensors: chg msm pa xo"),
    ("gone=100", SHORT, EARLY, "a read failed"),
    # the rest
    ("dip=100 for=15", SHORT, EARLY, "three times"), ("nocurrent", SHORT, EARLY, "no charge current after 60 s"), ("over=100", SHORT, EARLY, "charge current 500"),
    ("fv=100", SHORT, EARLY, "the voltage setting reads 4b"), ("float=4.2", SHORT, EARLY, "the voltage setting reads 3c"), ("float=4.4", SHORT, EARLY, "the voltage setting reads 50"),
    ("lost=100", SHORT, ALARM, "a read failed"), ("freeze=100", SHORT, ALARM, "same values 12 times"), ("stall=100", SHORT, EARLY, "no round for 17 s"),
    ("refuse=100", SHORT, EARLY, "ENDED EARLY"), ("", {**LONG, "cap": 5}, RESULT, "end: CHARGE-LIMIT"),
    ("", {**SHORT, "renew": False, "lease": 100}, EARLY, "the PC is not heard any more"),
    ("stuck deaf", {"secs": 100, "rest": 60}, ALARM, "FAILED: COULD NOT VERIFY"), ("leak", SHORT, ALARM, "into the battery"),
    ("creep", {"secs": 300, "rest": 300}, ALARM, "the voltage rises again"),
]
FULL = '[ $full -lt 12 ]'
BROKEN = [      # a protection taken out, and what must then be missing at the end of that case
    ("", LONG, ((FULL, "true"),), "down to "), ("nohold", LONG, (('[ "$v" -le 4400000 ]', "true"),), "battery voltage 44"),
    ("float=4.4", SHORT, (('[ "$fv" = 4d ] ||', "true ||"),), "the voltage setting reads"), ("hot=100", LONG, (('[ "$t" -lt $((t0 + 40)) ]', "true"),), "at the start"),
]


def run(root, shell, faults, options, without=()):
    options = dict(options)
    # a later word of the same name wins
    sim = " ".join(f"{k}={x}" if x else k for k, _, x in (w.partition("=") for w in {w.split("=")[0]: w for w in (REAL + faults).split()}.values()))
    t = Tree(root, shell, sim, without, options.pop("renew", True))
    return t, t.go(**options)


def one(root, shell, case):
    faults, options, status, words = case
    t, (phone, verdict, text) = run(root, shell, faults, options)
    kernel = (t.t / "dev/kmsg").read_text()
    good = (phone, verdict) == status and words in text and (t.on() is False or "stuck" in faults) and kernel.count("charging enabled;") <= 1
    if options.get("mode") == "dry":
        good = good and "charging enabled" not in kernel
    if words == PROVEN:
        level = max(int(x) for x in re.findall(r"^sample .*? v=(\d+)", text, re.M))
        last = int(re.findall(r"^sample .*? i=(-?\d+)", text, re.M)[-1])
        good = good and level < 4_400_000 and 110_000 < last <= 120_000
    return "" if good else f"{shell[0]} {case}: status {phone, verdict}\n{text[:1800]}\n...{text[-700:]}"


def broken(root, shell, case):
    faults, options, without, words = case
    ends = "\n".join(re.findall("^ended.*", run(root, shell, faults, options, without)[1][2], re.M))
    return "" if words not in ends else f"{shell[0]} {faults}: the protection is out and the test still sees it: {ends}"


def limits(root, shell):
    t = Tree(root, shell)
    for args in (["lease", 301], ["lease", ""], ["run", 21601, 100, 0, "ID"], ["run", 100, 100, 0, "a b"], []):
        assert t.phone(*args).returncode == 2, args
    code = re.sub(r"(^|\s)#\s.*$", "", (KIT / "phone.sh").read_text(), flags=re.M)
    assert not re.search(r"iio|in_voltage|usb_in|uevent|hwmon|quiet", code)
    for line in ('[ "$v" -le 4400000 ] || why=', '[ "$v" -ge 4365000 ] && [ "$i" -le 120000 ]', 'top=4380000; [ "$el" -ge 15 ] || top=4400000'):     # the made-up battery does not notice a few mV
        assert code.count(line) == 1, line
    assert (KIT / "fast-log.py").read_bytes() == (CEILING / "ceiling-log.py").read_bytes()
    return ""


def main():
    with tempfile.TemporaryDirectory(dir="/dev/shm" if os.access("/dev/shm", os.W_OK) else None) as root:
        jobs = [(one, old.SHELLS[0], c) for c in CASES] + [(one, old.SHELLS[1], c) for c in CASES if c[1].get("secs", 0) < 1000 or not c[0]]
        jobs += [(broken, old.SHELLS[0], c) for c in BROKEN] + [(limits, s) for s in old.SHELLS]
        bad = []
        if len(sys.argv) > 1:
            jobs = [j for j in jobs if sys.argv[1] in str(j)]
        with ThreadPoolExecutor(max(2, (os.cpu_count() or 2) * 3 // 4)) as pool:
            for job in [pool.submit(f, root, *a) for f, *a in jobs]:
                try:
                    bad.append(job.result())
                except Exception as e:
                    bad.append(f"{type(e).__name__}: {e}")
    bad = [x for x in bad if x]
    print("\n\n".join(bad))
    sys.exit(f"FAILED: {len(bad)} of {len(jobs)}" if bad else print(f"OK: {len(jobs)} tests of the 4.37 V charge's phone side"))


if __name__ == "__main__":
    if not (KIT / "phone.sh").exists():
        sys.exit(print("skipped: the kit is not part of the repository"))
    main()
