#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The phone script of the 4.20 V charge in dash and BusyBox ash on a made-up phone, and the verdicts.
Also: with a protection taken out of the script, its test must no longer pass."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import os
import re
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
KIT = REPO / "build/riverX18-ceiling"
CHECK, SIM = HERE / "verdict.py", HERE / "sim.py"
SHELLS = (["busybox", "ash"], ["dash"])       # River's own first: it gets every case, the other one the short ones and one whole charge
# Functions, because BusyBox runs its own sleep and dmesg instead of the ones in PATH
HOOKS = r'''
sleep() { "$PY" -IS "$SIMPY" "$RIVER_ROOT" "$1"; }
dmesg() { cat "$RIVER_ROOT/dev/kmsg"; }
nice() { :; }
'''


def stub(path, text):
    path.write_text(text)
    path.chmod(0o755)


class Tree:
    """The phone's files under t, with sleep, dmesg and python3 replaced. without: (old, new) in the script."""

    def __init__(self, root, shell, faults="", without=()):
        self.t, self.shell = Path(tempfile.mkdtemp(dir=root)), shell
        for d in ("bin", "tmp", "dev", "run", "proc/sys/kernel/random", "sys/module", "sys/class/power_supply/pmi632-charger/device"):
            (self.t / d).mkdir(parents=True)
        (self.t / "dev/kmsg").touch()
        (self.t / "sys/class/power_supply/pmi632-charger/device/river_confirm").touch()
        (self.t / "proc/sys/kernel/panic_on_oops").write_text("1\n")
        (self.t / "proc/sys/kernel/random/boot_id").write_text("boot-1\n")
        self.env = {**os.environ, "RIVER_ROOT": str(self.t), "SIM": faults, "PATH": f"{self.t}/bin:{os.environ['PATH']}"}
        self.env.update(PY=sys.executable, SIMPY=str(SIM))
        text = (KIT / "ceiling-phone.sh").read_text()
        for old, new in without:
            assert text.count(old) == 1, old
            text = text.replace(old, new)
        assert text.count("\nset -u\n") == 1
        self.script = self.t / "phone.sh"
        self.script.write_text(text.replace("\nset -u\n", "\nset -u\n" + HOOKS))
        subprocess.run([sys.executable, "-I", SIM, self.t, "1"], env=self.env, check=True)

    def phone(self, *args):
        return subprocess.run([*self.shell, self.script, *map(str, args)], env=self.env, capture_output=True, text=True, timeout=900)

    def run(self, mode="run", secs=2640, cap=400, rest=300, lease=2700):
        assert lease is None or self.phone("lease", lease).returncode == 0
        code = self.phone(mode, secs, cap, rest, "ID").returncode
        d = self.t / "evidence"
        d.mkdir()
        (d / "log.txt").write_text((self.t / "tmp/x18-ceiling.log").read_text())
        csv = self.t / "tmp/x18-ceiling.csv"
        (d / "fast.csv").write_text(csv.read_text() if csv.exists() else "")
        r = subprocess.run([sys.executable, "-I", CHECK, d], capture_output=True, text=True)
        return code, r.returncode, r.stdout + r.stderr + (d / "log.txt").read_text()

    def on(self):
        return json.loads((self.t / "sim.json").read_text())["on"]


REAL = "v=4.06 size=2200 ohm=0.4 "      # a battery like River's: 0.45 mV a mAh; 4.20 V after about 10 min
EARLY, ALARM, RESULT = (1, 1), (4, 4), (1, 5)
SHORT = {"secs": 900, "rest": 60}
RISE, FOLLOW, JUMP = ('[ "$t" -lt $((t0 + 40)) ]', "true"), ("[ $((hot - hot0)) -lt 2500 ]", "true"), ("[ $d -le 2000 ]", "true")
CASES = [       # faults, options, (phone, verdict) status, words, protections taken out
    (REAL, {}, (1, 0), "HOLD PROVEN: the voltage stood"),
    (REAL + "still", {}, (1, 0), "HOLD PROVEN: the voltage stood"), (REAL + "state3", {}, RESULT, "gives less looks the same"),
    (REAL + "offset=-20", {}, RESULT, "outside -15 to +30 mV, to be explained first"),
    ("", {"mode": "dry", "secs": 180, "rest": 60}, (0, 0), "REHEARSAL PASSED"),
    # what must not pass for a hold
    (REAL + "nohold", {}, (1, 6), "NO HOLD"),
    ("v=4.03 size=4000 weak=60", {}, RESULT, ""), ("v=4.10 size=2400 nohold weak=200", {}, RESULT, "gives less looks the same"), ("v=4.08 size=2400 nohold weak=0", {}, RESULT, "UNCLEAR"),
    (REAL + "lit", {}, RESULT, "the screen was lit"),
    (REAL + "icl=700", {}, RESULT, "1107"),
    (REAL, {"secs": 700}, RESULT, "TOO SHORT"),
    # the driver's pauses: over at once, never switched on again
    (REAL + "pause=100", SHORT, EARLY, "charger state 6"), (REAL + "pause=101 deaf", SHORT, EARLY, "charger state 6"),
    (REAL + "inhibit", SHORT, RESULT, "charger state 0"), (REAL + "pull=100", SHORT, EARLY, "ENDED EARLY"),
    # temperatures
    (REAL + "hot=100", {}, EARLY, "at the start"), (REAL + "burst=100", SHORT, EARLY, "sensor battery rose"),
    (REAL + "jump=100", SHORT, EARLY, "sensor battery jumped"), (REAL + "boardhot=100", {}, EARLY, "the battery sensor has not followed"),
    (REAL + "boardburst=100", SHORT, EARLY, "sensor pa rose"), (REAL + "dead=100", {}, EARLY, "no change for 10 min in the sensors: xo"),
    (REAL + "frozen=100", {}, EARLY, "in the sensors: chg msm pa xo"),
    # limits that another one normally reaches first: that one is taken out
    (REAL + "hot=100 bias=25", {}, EARLY, "battery temperature 35", (RISE,)), (REAL + "hot=60 boardhot=60 bias=-20", {}, EARLY, "board temperature 38", (RISE,)),
    (REAL + "boardhot=100", {}, EARLY, "the sensors do not agree", (FOLLOW,)), (REAL + "jump=100 cold=9600", SHORT, EARLY, "battery temperature 149", (JUMP,)),
    (REAL + "gone=100", SHORT, EARLY, "a read failed"), (REAL + "gone=905", SHORT, RESULT, "rest complete"),
    # the rest
    ("v=3.20 size=2200", SHORT, EARLY, "battery voltage 3"), (REAL + "up=1100000", SHORT, RESULT, "TOO SHORT"), (REAL + "before", SHORT, RESULT, "TOO SHORT"),
    ("dip=100", SHORT, (0, 5), "end: FULL"), (REAL + "dip=100 for=15", SHORT, EARLY, "three times"), ("noterm size=500", {}, (1, 0), "less than 80 mA for 10 min"),
    (REAL + "nocurrent", SHORT, EARLY, "no charge current after 60 s"), (REAL + "over=100", SHORT, EARLY, "charge current 500"),
    (REAL + "fv=100", SHORT, EARLY, "the voltage setting reads 49"), (REAL + "lost=100", SHORT, ALARM, "a read failed"),
    (REAL + "freeze=100", SHORT, ALARM, "same values 12 times"), (REAL + "stall=100", SHORT, EARLY, "no round for 17 s"),
    (REAL + "refuse=100", SHORT, EARLY, "ENDED EARLY"), (REAL, {"cap": 5}, RESULT, "end: CHARGE-LIMIT"),
    (REAL, {"lease": 100}, EARLY, "nobody answered in time"), (REAL, {"lease": None}, EARLY, "nobody answered in time"),
    (REAL + "stuck deaf", {"secs": 100, "rest": 60}, ALARM, "FAILED: COULD NOT VERIFY"), (REAL + "leak", SHORT, ALARM, "into the battery"),
    (REAL + "creep", {"secs": 300, "rest": 300}, ALARM, "the voltage rises again"),
]
# A protection taken out, and what must then be missing from the text of that case: else the case proves nothing
TWICE = ('[ "$(starts)" -le 1 ]', "true")
STILL = ('[ -z "$still" ]', "true")
BROKEN = [
    ("pause=101 deaf", SHORT, (("6 | 7) why=", "7) why="), ('[ -z "$confirmed" ] || grep -q', "true || grep -q"), TWICE, ('[ "$ce" = 01 ]', "true")), "ended STOPPED"),
    ("hot=100", {}, (RISE,), "at the start"),
    ("burst=100", SHORT, (("moved battery $((t * 100)) 1500", "moved battery $((t * 100)) 99999"),), "sensor battery rose"),
    ("jump=100", SHORT, (JUMP,), "jumped"),
    ("boardhot=100", {}, (FOLLOW,), "has not followed"),
    ("boardburst=100", SHORT, (('moved pa "$b3" 1500', 'moved pa "$b3" 99999'),), "sensor pa rose"),
    ("dead=100", {}, (STILL,), "no change"), ("frozen=100", {}, (STILL,), "no change"),
    ("nohold", {}, (('[ "$v" -le 4230000 ]', "true"),), "battery voltage 423"),
]


def one(root, shell, case):
    faults, options, status, words, *without = case
    t = Tree(root, shell, faults, *without)
    if "before" in faults:       # an earlier session of the same day, still in the kernel's log
        (t.t / "dev/kmsg").write_text(3 * "river-x18-ceiling OLD session start\ncharger@1000: the chip holds the charge, state 6\ncharger@1000: charging enabled; next confirmation due\n")
    phone, verdict, text = t.run(**options)
    good = (phone, verdict) == status and words in text and (t.on() is False or "stuck" in faults)
    good = good and ("HOLD PROVEN: " in text) == (verdict == 0 and options.get("mode") != "dry")
    kernel = (t.t / "dev/kmsg").read_text()
    if options.get("mode") == "dry":
        good = good and '"first": null' in (t.t / "sim.json").read_text() and "charging enabled" not in kernel
    good = good and kernel.split("ID session start")[-1].count("charging enabled;") <= 1
    return "" if good else f"{shell[0]} {case}: status {phone, verdict}, {kernel.count('charging enabled;')} starts\n{text[:2600]}\n...{text[-900:]}"


def broken(root, shell, case):
    faults, options, without, words = case
    text = Tree(root, shell, REAL + faults, without).run(**options)[2]
    ends = "\n".join(re.findall("^ended.*", text, re.M))
    return "" if words not in ends else f"{shell[0]} {faults}: the protection is out and the test still sees it: {ends}"


def boundaries(root, shell):
    """Refusals before the first confirmation: sensors, driver, temperatures, arguments."""
    t = Tree(root, shell)
    for args in (["run", 21601, 100, 0, "ID"], ["run", 100, 2001, 0, "ID"], ["run", 100, 100, 3601, "ID"], ["run", 100, 100, 0, "a b"], ["run", "x", 1, 0, "ID"],
                 ["run"], ["lease", 2701], ["lease", ""], ["lease", "-5"], []):
        assert t.phone(*args).returncode == 2, args
    r = t.phone("sensors")
    assert r.returncode == 0 and re.fullmatch(r"battery=270 chg=\d+ msm=\d+ pa=\d+ xo=\d+\n", r.stdout), r
    control, zone = "sys/class/power_supply/pmi632-charger/device/river_confirm", "sys/class/thermal/thermal_zone"
    for name, text, said in (("proc/sys/kernel/panic_on_oops", "0\n", "panic_on_oops"), (control, None, "not armed"),
                             (control, "charging=0 latched=1 disable_failed=0 \n", "not armed"), (control, "charging=1 latched=0 disable_failed=0 \n", "not armed"),
                             (f"{zone}3/type", "other\n", "sensor is missing"), (f"{zone}1/temp", "\n", "sensor is missing"),
                             (f"{zone}0/temp", "36000\n", "do not agree"), (f"{zone}2/temp", "18000\n", "do not agree"), (f"{zone}2/temp", "34500\n", "too warm"),
                             ("sys/class/power_supply/qcom-qg/temp", "305\n", "too warm"), ("sys/class/power_supply/qcom-qg/temp", "165\n", "")):
        t = Tree(root, shell)
        # the made-up phone writes its files again at each sleep: here nothing sleeps before the refusal, except one second read
        (t.t / name).unlink() if text is None else (t.t / name).write_text(text)
        t.env["SIMPY"] = "/dev/null"
        code = t.phone("run", 100, 100, 0, "ID").returncode
        log = (t.t / "dev/kmsg").read_text()
        assert code == 1 and "REFUSED" in log and said in log and "session start" not in log and not t.on(), (name, text, log)
    t = Tree(root, shell)
    (t.t / "tmp/x18-ceiling.lease").write_text("999999\n")      # further ahead than 45 min is no answer
    assert t.phone("run", 100, 100, 0, "ID").returncode == 1 and "NO-ANSWER" in (t.t / "tmp/x18-ceiling.log").read_text() and not t.on()
    return ""


def same_log(root):
    """The fast log is the reviewed one of the riverX13 kit, byte for byte (its sources are tested there)."""
    assert (KIT / "ceiling-log.py").read_bytes() == (REPO / "build/riverX13-ceiling/ceiling-log.py").read_bytes()
    code = re.sub(r"(^|\s)#\s.*$", "", (KIT / "ceiling-phone.sh").read_text(), flags=re.M)
    assert not re.search(r"iio|in_voltage|usb_in|uevent|hwmon", code)
    assert "quiet" not in code
    return ""


def main():
    began = time.monotonic()
    part = os.environ.get("PART", "")       # "1/2": every second job, to run the halves side by side
    with tempfile.TemporaryDirectory(dir="/dev/shm" if os.access("/dev/shm", os.W_OK) else None) as root, ThreadPoolExecutor(max(2, (os.cpu_count() or 2) * 3 // 4)) as pool:
        jobs = [(one, SHELLS[0], case) for case in CASES] + [(one, SHELLS[1], case) for n, case in enumerate(CASES) if not n or case[1].get("secs", 2640) < 1000] + [(broken, shell, case) for shell in SHELLS[:1] for case in BROKEN]
        jobs += [(boundaries, shell) for shell in SHELLS] + [(same_log,)]
        if part:
            n, of = map(int, part.split("/"))
            jobs = jobs[n - 1::of]
        jobs = [pool.submit(f, root, *args) for f, *args in jobs]
        bad = []
        for job in jobs:
            try:
                bad.append(job.result())
            except Exception as e:
                bad.append(f"{type(e).__name__}: {e}")
        bad = [x for x in bad if x]
    print("\n\n".join(bad))
    if bad:
        sys.exit(f"FAILED: {len(bad)} of {len(jobs)}")
    print(f"OK: {len(jobs)} tests of the 4.20 V charge's phone side in {time.monotonic() - began:.0f} s")


if __name__ == "__main__":
    if not (KIT / "ceiling.sh").exists():
        sys.exit(print("skipped: the kit is not part of the repository"))
    main()
