#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The charge in steps on the made-up phone of tests/river-x18-ceiling, in BusyBox ash and dash. Contacts no phone.
It climbs as far as it may and no further; each limit ends the charge; with a protection taken out, its test must no longer pass."""
from concurrent.futures import ThreadPoolExecutor
import importlib.util
import os
from pathlib import Path
import re
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("wall_phone", HERE.parent / "river-x18-wall300/test_phone.py")
wall = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wall)
old = wall.old
KIT = old.REPO / "build/riverX18-steps"
REAL = "v=3.85 size=2600 ohm=0.42 float=4.33 ocp "
GOOD = "ohm=0.1 "            # a battery that takes everything
RUN = {"max": 3000, "hold": 120, "secs": 1800, "cap": 600, "rest": 60}
SHORT = {**RUN, "hold": 30, "secs": 400}
SETS = {0: (0x06, 0x0a), 500: (0x0a, 0x0e), 1000: (0x14, 0x18), 1500: (0x1e, 0x22), 2000: (0x28, 0x2c), 3000: (0x3c, 0x3c)}


def simulator(root):
    path = wall.simulator(root)
    text = path.read_text()
    for a, b in (
            ("ZONES = (", f"""SETS = {SETS}
CUR = CTL.with_name("river_current")
def amps(s):
    return s.get("step", 0) / 1000 * float(SIM.get("gives", 0.98)) or 0.292
ZONES = ("""),
            ("else min(0.292, max(0,", "else min(amps(s), max(0,"), ("chip < 0.28 and", "chip < 0.95 * amps(s) and"),
            ('    regs[0x1006] = 0x40 | s["state"]', '''    if since(s, "drop"):
        s["step"] = 0
    if CTL.exists() and not s["latched"]:
        regs[0x1061], regs[0x1370] = SETS[s.get("step", 0)]
    if since(s, "other"):
        regs[0x1370] = 0x3b
    regs[0x1006] = 0x40 | s["state"]'''),
            ('    cold = int(', '''    cell += max(0, age - float(SIM.get("heat", 1e9))) * float(SIM.get("rate", 0)) / 300
    cold = int('''),
            ('    if since(s, "boardburst"):', '''    for z in ZONES:
        board[z] += int(max(0, age - float(SIM.get("bheat", 1e9))) * float(SIM.get("brate", 0)) / 300)
    if since(s, "boardburst"):'''),
            ('    s["on"], s["off_at"], s["latched"] =', '    s["step"] = 0\n    s["on"], s["off_at"], s["latched"] ='),
            ('    left = float(sys.argv[2])', '''    if CUR.exists() and (word := CUR.read_text().strip()).isdigit() and s["on"]:
        s["step"] = int(word)
        log(s, f"current step {word} mA")
    left = float(sys.argv[2])'''),
            ('    v, i, t, regs = s["show"]\n', '''    CUR.exists() and CUR.chmod(0o644)
    CUR.write_text("rubbish\\n" if since(s, "nocur") else f"step={s.get('step', 0)} max={SIM.get('max', 3000)} fcc=06 icl_set=0a icl=0a die={SIM['die'] if since(s, 'dieat') else '00'} fsw={SIM.get('fsw', '0f')}\\n")
    if "no" in SIM and s.get("step", 0) >= int(SIM["no"]):
        CUR.chmod(0o444)
    v, i, t, regs = s["show"]
''')):
        assert text.count(a) == 1, a
        text = text.replace(a, b)
    path.write_text(text)
    return path


class Tree(old.Tree):
    def go(self, mode="run", max=3000, hold=120, secs=1800, cap=600, rest=60):
        code = self.phone(mode, max, hold, secs, cap, rest, "ID").returncode
        return code, (self.t / "tmp/x18-ceiling.log").read_text()


UP5 = [500, 1000, 1500, 2000, 3000]
CASES = [       # faults, options, status, words, the steps it must take
    # how far it climbs
    (GOOD + "size=9000", RUN, 0, "ended CHARGE-LIMIT 600 mAh", UP5), (GOOD + "size=9000", {**RUN, "max": 1000}, 0, "ended TIME-LIMIT", [500, 1000]), (GOOD + "size=9000", {**RUN, "max": 2000, "secs": 700}, 0, "ended TIME-LIMIT", UP5[:4]),
    (GOOD, {**RUN, "cap": 1500}, 0, "ended TARGET 43", UP5[:4]), ("", RUN, 0, "TOP 500 mA: 1000 mA would give about 4", [500]), ("v=3.78 size=9000", RUN, 0, "TOP 1000 mA: 1500 mA would give about 4", [500, 1000]),
    ("ohm=0.15 size=9000 v=3.86", RUN, 0, "TOP 2000 mA: 3000 mA would give", UP5[:4]),
    (GOOD + "fsw=0a", SHORT, 0, "TOP 1000 mA: the switching frequency reads 0a", [500, 1000]), (GOOD + "no=1000", SHORT, 0, "TOP 1000 mA: the driver refused 1500 mA", [500, 1000]),
    (GOOD + "die=01 dieat=50", SHORT, 0, "TOP 500 mA: the charger chip is warm", [500]), (GOOD + "hot=0", {**RUN, "hold": 600}, 0, "ended TIME-LIMIT", [500, 1000]),
    ("", {**RUN, "mode": "dry", "secs": 180}, 0, "ended TIME-LIMIT", []),
    # not fit to begin
    ("v=3.98", SHORT, 1, "REFUSED battery", []), ("v=3.70", SHORT, 1, "REFUSED battery", []), ("cold=12000", SHORT, 1, "REFUSED too cold", []), ("max=1000", SHORT, 1, "REFUSED the driver is not armed", []),
    ("pc=now", SHORT, 1, "REFUSED not the expected charger", []), ("quick=now", SHORT, 1, "REFUSED Quick Charge is on", []), ("weakoffer=now", SHORT, 1, "REFUSED not the expected charger", []), ("talks=now", SHORT, 1, "REFUSED a PC may be", []),
    # the charger, at a high step
    *((GOOD + f"{word}=200", SHORT, 1, "ended STOPPED " + words, UP5) for word, words in (("quick", "Quick Charge is on"), ("ov", "over-voltage"), ("qc", "not the expected"), ("undone", "the charger is not identified"),
        ("noreg", "the charger's registers"), ("weakoffer", "not the expected"), ("talks", "a PC may be"), ("pull", ""), ("refuse", ""), ("pause", "the driver saw charger state 6"),
        ("drop", "the driver went from 3000 to 0 mA"), ("other", "a current setting changed: 1061 3c, 1370 3b"), ("fv", "the voltage setting reads 4b"), ("nocur", "a read failed"),
        ("stall", "no round for 17 s"))),
    # current, heat, voltage
    (GOOD + "gives=1.4", SHORT, 1, "ended STOPPED charge current", [500]), ("over=20", SHORT, 1, "ended STOPPED charge current 50", []), (GOOD + "jump=200", SHORT, 1, "sensor battery jumped", UP5), (GOOD + "size=9000 heat=0 rate=6000", RUN, 1, "ended STOPPED sensor battery rose", None),
    (GOOD + "size=9000 heat=0 rate=2600", RUN, 1, "ended STOPPED battery temperature 350, 270 at the start", None), (GOOD + "size=9000 bheat=0 brate=4500", RUN, 1, "the battery sensor has not followed", None),
    (GOOD + "size=9000 bheat=0 brate=4500 heat=0 rate=2800", RUN, 1, "ended STOPPED board temperature 40", None),
    (GOOD + "size=9000 heat=0 rate=2600", {**RUN, "secs": 800}, 0, "TOP 2000 mA: warm already", UP5[:4]),
    (GOOD + "gone=200", SHORT, 1, "a read failed", UP5), ("nocurrent", SHORT, 1, "no charge current after 60 s", []), (GOOD + "freeze=200", SHORT, 4, "same values 12 times", UP5), (GOOD + "lost=200", SHORT, 4, "a read failed", UP5),
    (GOOD + "gives=0.7", SHORT, 0, "TOP 500 mA: only 350 mA of 500 come", [500]), (GOOD + "size=700 v=3.9", RUN, 0, "ended TARGET", None),
    ("stuck deaf", {**SHORT, "secs": 100}, 4, "COULD NOT VERIFY", None), ("leak", SHORT, 4, "into the battery", None), ("creep", {**SHORT, "rest": 300}, 4, "the voltage rises again", None),
]
BROKEN = [      # a protection taken out: its words must be gone
    ("", RUN, "[ $expect -gt $most ]", "false", "TOP 500 mA: 1000 mA would"), (GOOD + "fsw=0a", SHORT, '[ $next -gt 1000 ] && [ "$fsw" != 0f ]', "false", "switching"),
    (GOOD + "die=01 dieat=50", SHORT, '[ "$die" != 00 ]', "false", "chip is warm"), (GOOD + "drop=200", SHORT, '[ "$step" = "$asked" ]', "true", "by itself"),
    (GOOD + "other=200", SHORT, '[ "$fcc$lim" = "$set" ]', "true", "setting changed"), (GOOD + "gives=0.7", SHORT, '[ $((i / 800)) -lt "$asked" ]', "false", "more is not to be had"), (GOOD + "gives=1.4", SHORT, '[ "$i" -le $((asked ? asked * 1100 + 100000 : 450000)) ]', "true", "charge current"),
    (GOOD + "size=9000 heat=0 rate=2600", RUN, '[ "$t" -lt $((t0 + 80)) ]', "true", "at the start"), (GOOD + "size=9000 bheat=0 brate=4500 heat=0 rate=2800", RUN, '[ "$hot" -le 40000 ]', "true", "board temperature 40"),
    ("weakoffer=now", SHORT, "[ $((0x$c5 & 0x0f)) -eq 2 ]", "true", "not the expected"), (GOOD + "size=9000", {**RUN, "max": 1000}, '[ "$asked" -lt "$max" ]', "true", "ended TIME-LIMIT 1800 s\nhighest step: 1000"),
]


def words_of(faults, options=RUN):
    return " ".join({w.split("=")[0]: w for w in (REAL + f"max={options['max']} " + faults).split()}.values())


def why(text):
    return "\n".join(re.findall(r"^(?:STEP|TOP|HELD|ended|highest|REFUSED|WATCH|PULL|COULD|session end).*", text, re.M))


def one(root, shell, case):
    faults, options, status, words, steps = case
    t = Tree(root, shell, words_of(faults, options))
    code, text = t.go(**options)
    kernel = (t.t / "dev/kmsg").read_text()
    took = [int(x) for x in re.findall(r"^STEP (\d+) mA", text, re.M)]
    top = max([int(x) for x in re.findall(r"^sample .*? v=(\d+)", text, re.M)] or [0])
    good = code == status and words in text and (steps is None or took == steps) and took == UP5[:len(took)] and max(took or [0]) <= options["max"]
    good = good and (not t.on() or "stuck" in faults) and kernel.count("charging enabled;") <= 1 and top < 4_360_000
    if options.get("mode") == "dry" or "REFUSED" in words:
        good = good and "charging enabled" not in kernel
    good = good and ("PULL THE" in text) != ("rest t=" in text or "REFUSED" in text or status == 4)
    return "" if good else f"{shell[0]} {case}: status {code}, steps {took}, top {top}\n{why(text)}"


def broken(root, shell, case):
    faults, options, a, b, words = case
    code, text = Tree(root, shell, words_of(faults, options), ((a, b),)).go(**options)
    return "" if words not in text else f"{shell[0]} {faults}: {a} is out and the test still sees it\n{why(text)}"


def limits(root, shell):
    t = Tree(root, shell, words_of(""))
    for args in ([3000, 29, 100, 100, 0, "ID"], [3000, 120, 3601, 100, 0, "ID"], [3000, 120, 100, 1501, 0, "ID"], [3000, 120, 100, 100, 1801, "ID"], [2500, 120, 100, 100, 0, "ID"], [4000, 120, 100, 100, 0, "ID"], [0, 120, 100, 100, 0, "ID"], [1000, 120, 100, 100, 0, "a b"], []):
        assert t.phone("run", *args).returncode == 2, args
    for f in ("phone.sh", "session.sh"):
        code = re.sub(r"(^|\s)#\s.*$", "", (KIT / f).read_text(), flags=re.M)
        assert not re.search(r"iio|in_voltage|usb_in|uevent|hwmon|quiet|reboot|poweroff|fastboot", code), f
    return ""


def main():
    with tempfile.TemporaryDirectory(dir="/dev/shm" if os.access("/dev/shm", os.W_OK) else None) as root:
        kit = Path(root) / "kit"
        kit.mkdir()
        (kit / "ceiling-phone.sh").write_text((KIT / "phone.sh").read_text())
        sim = simulator(root)
        old.Tree.__init__.__globals__.update(SIM=sim, KIT=kit)
        jobs = [(one, s, c) for s in old.SHELLS for c in CASES if s is old.SHELLS[0] or c[1]["secs"] < 1000]
        jobs += [(broken, old.SHELLS[0], c) for c in BROKEN] + [(limits, s) for s in old.SHELLS]
        if len(sys.argv) > 1:
            if "/" in sys.argv[1]:
                part, parts = map(int, sys.argv[1].split("/"))
                jobs = jobs[part - 1::parts]
            else:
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
    sys.exit(f"FAILED: {len(bad)} of {len(jobs)}" if bad else print(f"OK: {len(jobs)} tests of the charge in steps"))


if __name__ == "__main__":
    if not (KIT / "phone.sh").exists():
        sys.exit(print("skipped: the kit is not part of the repository"))
    main()
