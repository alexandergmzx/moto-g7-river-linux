#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The draft wall charge at 300 mA on the made-up phone of tests/river-x18-ceiling, in BusyBox ash and dash.
Each limit must end the charge; with a protection taken out, its test must no longer pass."""
from concurrent.futures import ThreadPoolExecutor
import importlib.util
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("ceiling_phone", HERE.parent / "river-x18-ceiling/test_phone.py")
old = importlib.util.module_from_spec(spec)
spec.loader.exec_module(old)
KIT = old.REPO / "build/riverX18-wall300"
REAL = "v=3.95 size=2200 ohm=0.42 "
RUN, SHORT = {"secs": 3600, "cap": 300, "rest": 300}, {"secs": 900, "rest": 60}


def simulator(root):
    """The old one, with the registers of a wall charger and, on demand, one that misbehaves."""
    text = old.SIM.read_text()
    for a, b in (("0x1362: 0xc", "0x1362: 8, 0x1307: 0x11, 0x1308: 2 if \"ocp\" in SIM else 8, 0x1506: 2"),
                 ('    if since(s, "lost"):', '''    if s["latched"]:
        regs[0x1362] = 0xc
    for word, r, x in (("quick", 0x1362, 0xc), ("ov", 0x1310, 0x18), ("qc", 0x1308, 0x28), ("pc", 0x1308, 1), ("undone", 0x1307, 0x10), ("noreg", 0x1308, None), ("weakoffer", 0x1506, 4), ("nooffer", 0x1506, None)):
        if since(s, word) or SIM.get(word) == "now":
            regs[r] = x
    if since(s, "lost"):''')):
        assert text.count(a) == 1, a
        text = text.replace(a, b)
    a = '    put("proc/uptime"'
    assert text.count(a) == 1
    text = text.replace(a, '    put("sys/class/udc/7000000.usb/state", "configured" if since(s, "talks") or SIM.get("talks") == "now" else "not attached")\n' + a)
    text = text.replace('and s["now"] - s["first"] >= float(SIM[key])', 'and SIM[key] != "now" and s["now"] - s["first"] >= float(SIM[key])')
    path = Path(root) / "sim.py"
    path.write_text(text)
    return path


class Tree(old.Tree):
    def go(self, mode="run", secs=3600, cap=300, rest=300):
        code = self.phone(mode, secs, cap, rest, "ID").returncode
        return code, (self.t / "tmp/x18-ceiling.log").read_text()


CASES = [       # faults, options, status, words
    # (a battery of 2200 comes to 4.15 V after 170 mAh, before the other two limits: those get a bigger one)
    ("size=5000", {**RUN, "cap": 200}, 0, "ended CHARGE-LIMIT 200 mAh"), ("size=5000", RUN, 0, "ended TIME-LIMIT 3600 s"), ("size=5000 still", RUN, 0, "ended TIME-LIMIT"),
    ("", RUN, 0, "ended TARGET 415"), ("size=600", RUN, 0, "ended TARGET 415"),
    ("", {"mode": "dry", "secs": 180, "rest": 60}, 0, "ended TIME-LIMIT"),
    # not fit to begin
    ("v=4.02", SHORT, 1, "REFUSED battery"), ("v=3.70", SHORT, 1, "REFUSED battery"), ("cold=12000", SHORT, 1, "REFUSED too cold"), ("pc=now", SHORT, 1, "REFUSED not the expected charger, 1308 01"),
    ("qc=now", SHORT, 1, "REFUSED not the expected charger, 1308 28"), ("quick=now", SHORT, 1, "REFUSED Quick Charge is on"), ("ov=now", SHORT, 1, "REFUSED over-voltage"),
    ("undone=now", SHORT, 1, "REFUSED the charger is not identified"), ("noreg=now", SHORT, 1, "REFUSED the charger's registers"),
    # the charger, during the charge
    ("quick=100", SHORT, 1, "ended STOPPED Quick Charge is on"), ("ov=100", SHORT, 1, "ended STOPPED over-voltage"), ("qc=100", SHORT, 1, "ended STOPPED not the expected charger"),
    ("pc=100", SHORT, 1, "ended STOPPED not the expected charger"), ("undone=100", SHORT, 1, "ended STOPPED the charger is not identified"), ("noreg=100", SHORT, 1, "ended STOPPED the charger's registers"),
    ("pull=100", SHORT, 1, "ended STOPPED"),
    # the borrowed charger's type, 02: only with the 3 A offer and no PC on the data lines
    ("ocp", RUN, 0, "ended TARGET 415"), ("ocp", {"mode": "dry", "secs": 180, "rest": 60}, 0, "ended TIME-LIMIT"),
    ("ocp weakoffer=now", SHORT, 1, "REFUSED not the expected charger, 1308 02 without the 3 A offer"), ("ocp nooffer=now", SHORT, 1, "REFUSED the charger's registers"),
    ("ocp talks=now", SHORT, 1, "REFUSED a PC may be on the data lines (configured)"),
    ("ocp weakoffer=100", SHORT, 1, "ended STOPPED not the expected charger"), ("ocp talks=100", SHORT, 1, "ended STOPPED a PC may be"), ("ocp ov=100", SHORT, 1, "ended STOPPED over-voltage"),
    # the driver's own stops
    ("pause=100", SHORT, 1, "charger state 6"), ("pause=101 deaf", SHORT, 1, "charger state 6"), ("inhibit", SHORT, 1, "charger state 0"), ("refuse=100", SHORT, 1, "ended STOPPED"),
    ("refuse=100", SHORT, 1, "PULL THE CHARGER'S CABLE OUT NOW"), ("refuse=100", SHORT, 1, "ended STOPPED"), ("quick=100", SHORT, 1, "PULL THE CHARGER'S CABLE OUT NOW"), ("ov=100", RUN, 1, "PULL THE CHARGER'S CABLE OUT NOW: over-voltage"), ("qc=100", RUN, 1, "PULL THE CHARGER'S CABLE OUT NOW: not the expected"),
    ("v=3.79", SHORT, 1, "REFUSED battery"),       # Quick Charge is on again after a stop for good
    # temperatures
    ("hot=100", RUN, 1, "at the start"), ("burst=100", SHORT, 1, "sensor battery rose"), ("jump=100", SHORT, 1, "sensor battery jumped"), ("boardhot=100", RUN, 1, "the battery sensor has not followed"),
    ("boardburst=100", SHORT, 1, "sensor pa rose"), ("dead=100", RUN, 1, "in the sensors: xo"), ("frozen=100", RUN, 1, "in the sensors: chg msm pa xo"), ("gone=100", SHORT, 1, "a read failed"),
    # the rest
    ("dip=100 for=15", SHORT, 1, "three times"), ("nocurrent", SHORT, 1, "no charge current after 60 s"), ("over=100", SHORT, 1, "charge current 500"), ("fv=100", SHORT, 1, "the voltage setting reads 49"),
    ("nohold high size=150", RUN, 0, "ended TARGET"), ("lost=100", SHORT, 4, "a read failed"), ("freeze=100", SHORT, 4, "same values 12 times"), ("stall=100", SHORT, 1, "no round for 17 s"),
    ("stuck deaf", {"secs": 100, "rest": 60}, 4, "COULD NOT VERIFY"), ("leak", SHORT, 4, "into the battery"), ("creep", {"secs": 300, "rest": 300}, 4, "the voltage rises again"),
]
BROKEN = [      # a protection taken out: its words must be gone
    ("quick=100", '[ $((0x$qc & 0x64)) -eq 0 ]', "Quick Charge is on"), ("ov=100", '[ $((0x$in & 0x08)) -eq 0 ]', "over-voltage"),
    ("qc=100", '*) why="not the expected charger, 1308 $c8"; return 1 ;;', "not the expected"),
    ("ocp weakoffer=100", "[ $((0x$c5 & 0x0f)) -eq 2 ]", "not the expected"), ("ocp talks=100", '[ "$d" = "not attached" ]', "a PC may be"), ("size=600", "[ $high -lt 3 ]", "TARGET"),
]


def sim_words(faults):
    return " ".join({w.split("=")[0]: w for w in (REAL + faults).split()}.values())


def one(root, shell, case):
    faults, options, status, words = case
    t = Tree(root, shell, sim_words(faults))
    code, text = t.go(**options)
    kernel = (t.t / "dev/kmsg").read_text()
    good = code == status and words in text and (not t.on() or "stuck" in faults) and kernel.count("charging enabled;") <= 1
    if options.get("mode") == "dry" or "REFUSED" in words:
        good = good and "charging enabled" not in kernel
    good = good and ("PULL THE" in text) != ("rest t=" in text or "REFUSED" in text or status == 4)      # the pull is said at once, not after the rest
    top = max([int(x) for x in re.findall(r"^sample .*? v=(\d+)", text, re.M)] or [0])
    return "" if good and top < 4_215_000 else f"{shell[0]} {case}: status {code}, top {top}\n{text[:900]}\n...{text[-600:]}"


def broken(root, shell, case):
    faults, line, words = case
    code, text = Tree(root, shell, sim_words(faults), ((line, "*) ;;" if line.startswith("*)") else "true"),)).go(**(RUN if "size" in faults else SHORT))
    ends = "\n".join(re.findall("^ended.*", text, re.M))
    return "" if words not in ends else f"{shell[0]} {faults}: the protection is out and the test still sees it: {ends}"


REST = {"mode": "run", "secs": 100, "cap": 150, "rest": 300}


def at_rest(root, shell, case):
    """trouble at the charger after the charge has ended: called within 15 s, and never a passed session"""
    fault, words = case
    code, text = Tree(root, shell, sim_words(fault)).go(**REST)
    m = re.search(r"PULL THE CHARGER'S CABLE OUT NOW: " + words, text)
    last = [int(x) for x in re.findall(r"^rest t=(\d+)", text, re.M)]
    return "" if code == 4 and m and "ended TIME-LIMIT" in text and "rest complete" not in text and last and last[-1] <= 70 else f"{shell[0]} rest {case}: status {code}\n{text[-900:]}"


def rest_quiet(root, shell, _):
    """a cable pulled in the rest calls nothing; and without the new look the trouble is missed, so the test sees it"""
    code, text = Tree(root, shell, sim_words("pull=150")).go(**REST)
    blind, words = Tree(root, shell, sim_words("ov=150"), (("[ $odd -lt 2 ]", "true"),)).go(**REST)
    return "" if code == 0 and "PULL" not in text and blind == 0 and "PULL" not in words else f"{shell[0]} rest, cable pulled: {code}, blind {blind}\n{text[-900:]}"


def limits(root, shell):
    t = Tree(root, shell, sim_words(""))
    for args in (["run", 3601, 100, 0, "ID"], ["run", 100, 301, 0, "ID"], ["run", 100, 100, 1801, "ID"], ["run", 100, 100, 0, "a b"], ["lease", 100], []):
        assert t.phone(*args).returncode == 2, args
    # a rehearsal that a limit has stopped is not a passed one
    code, text = Tree(root, shell, sim_words(""), (('[ "$hot" -le 38000 ]', '[ "$el" -lt 60 ]'),)).go("dry", 180, 150, 60)
    assert code == 1 and "ended STOPPED board temperature" in text, (code, text[-600:])
    assert t.phone("wall").returncode == 0 and Tree(root, shell, sim_words("pc=now")).phone("wall").returncode == 1
    for f in ("phone.sh", "session.sh"):
        code = re.sub(r"(^|\s)#\s.*$", "", (KIT / f).read_text(), flags=re.M)
        assert not re.search(r"iio|in_voltage|usb_in|uevent|hwmon|quiet|reboot|poweroff|fastboot", code), f
    return ""


def main():
    with tempfile.TemporaryDirectory(dir="/dev/shm" if os.access("/dev/shm", os.W_OK) else None) as root:
        kit = Path(root) / "kit"
        kit.mkdir()
        (kit / "ceiling-phone.sh").write_text((KIT / "phone.sh").read_text())
        old.SIM, old.KIT = simulator(root), kit
        old.Tree.__init__.__globals__.update(SIM=old.SIM, KIT=kit)
        jobs = [(one, old.SHELLS[0], c) for c in CASES] + [(one, old.SHELLS[1], c) for c in CASES if c[1].get("secs", 0) < 1000]
        jobs += [(broken, old.SHELLS[0], c) for c in BROKEN] + [(limits, s) for s in old.SHELLS]
        jobs += [(at_rest, s, c) for s in old.SHELLS for c in (("ov=150", "over-voltage"), ("quick=150", "Quick Charge"), ("noreg=150", "the charger's registers"), ("qc=150", "not the expected"), ("undone=150", "the charger is not"))]
        jobs += [(rest_quiet, s, None) for s in old.SHELLS]
        if len(sys.argv) > 1:       # "1/2" is the first half of the jobs
            if "/" in sys.argv[1]:
                part, parts = map(int, sys.argv[1].split("/"))
                jobs = jobs[part - 1::parts]
            else:                   # or a word: the cases with it
                jobs = [j for j in jobs if sys.argv[1] in str(j)]
        bad = []
        with ThreadPoolExecutor(max(2, (os.cpu_count() or 2) * 3 // 4)) as pool:
            for job in [pool.submit(f, root, *a) for f, *a in jobs]:
                try:
                    bad.append(job.result())
                except Exception as e:
                    bad.append(f"{type(e).__name__}: {e}")
    bad = [x for x in bad if x]
    print("\n\n".join(bad))
    sys.exit(f"FAILED: {len(bad)} of {len(jobs)}" if bad else print(f"OK: {len(jobs)} tests of the wall charge's loop"))


if __name__ == "__main__":
    if not (KIT / "phone.sh").exists():
        sys.exit(print("skipped: the kit is not part of the repository"))
    main()
