#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The phone script in dash and BusyBox ash on a made-up phone, the verdicts, and the fast log's sources."""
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
REPO = HERE.parents[2]
KIT = REPO / "build/riverX13-ceiling"
SOURCE = REPO / "build/riverX13/linux/drivers/power/supply/qcom_smbx.c"
CHECK, SIM = HERE / "analyse_ceiling.py", HERE / "sim.py"
SHELLS = (["dash"], ["busybox", "ash"])
# Functions, because BusyBox runs its own sleep and dmesg instead of the ones in PATH
HOOKS = r'''
sleep() { "$PY" -I "$SIMPY" "$RIVER_ROOT" "$1"; }
dmesg() { cat "$RIVER_ROOT/dev/kmsg"; }
nice() { :; }
'''


def stub(path, text):
    path.write_text(text)
    path.chmod(0o755)


class Tree:
    """The phone's files under t, with sleep, dmesg and python3 replaced."""

    def __init__(self, root, shell, faults=""):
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
        assert text.count("\nset -u\n") == 1
        self.script = self.t / "phone.sh"
        self.script.write_text(text.replace("\nset -u\n", "\nset -u\n" + HOOKS))
        subprocess.run([sys.executable, "-I", SIM, self.t, "1"], env=self.env, check=True)

    def phone(self, *args):
        return subprocess.run([*self.shell, self.script, *map(str, args)], env=self.env, capture_output=True, text=True, timeout=100)

    def run(self, mode="run", secs=4000, cap=200, rest=1800, lease=2700):
        assert lease is None or self.phone("lease", lease).returncode == 0
        code = self.phone(mode, secs, cap, rest, "ID").returncode
        d = self.t / "evidence"
        d.mkdir()
        (d / "log.txt").write_text((self.t / "tmp/x13-ceiling.log").read_text())
        csv = self.t / "tmp/x13-ceiling.csv"
        (d / "fast.csv").write_text(csv.read_text() if csv.exists() else "")
        r = subprocess.run([sys.executable, "-I", CHECK, d], capture_output=True, text=True)
        return code, r.returncode, r.stdout + r.stderr + (d / "log.txt").read_text()

    def on(self):
        return json.loads((self.t / "sim.json").read_text())["on"]


OK, EARLY, ALARM, OTHER = (0, 0), (1, 1), (4, 4), (0, 5)
CASES = [       # faults, options, (phone, verdict) status, words
    ("", {}, OK, "PASSED: ceiling held"),
    ("", {"mode": "dry", "secs": 180, "rest": 60}, OK, "REHEARSAL PASSED"),
    ("dip=100", {"rest": 200}, (0, 5), "FULL, but the half hour"),                                                  # one sample 500 mA lower
    ("dip=100 for=15", {}, EARLY, "three times"),
    ("recharge", {"rest": 200}, (0, 5), "end: FULL"),                                                 # state 5 only for a moment
    ("recharge deaf", {"rest": 200}, (0, 5), "the fast log saw charger state 5"),
    ("noterm", {}, (1, 5), "less than 80 mA for 10 min in charger state 4"),
    ("inhibit", {}, (1, 5), "charger state 0"), ("inhibit deaf", {}, (1, 5), "INHIBIT: the chip refused"),
    ("pause=100", {}, EARLY, "charger state 6"), ("nocurrent", {}, EARLY, "no charge current after 60 s"),
    ("high", {}, EARLY, "ENDED EARLY, ceiling reached: battery voltage 423"), ("hot=100", {}, EARLY, "battery temperature 370"),
    ("over=100", {}, EARLY, "charge current 500"), ("pull=100", {}, EARLY, "ENDED EARLY"),
    ("lost=100", {}, ALARM, "a read failed"), ("freeze=100", {}, ALARM, "same values 12 times"), ("stall=100", {}, EARLY, "no round for 17 s"),
    ("refuse=100", {}, EARLY, "charge enable reads 00; last driver line: stop (safety check failed)"),
    ("", {"secs": 100}, (1, 5), "TIME UP, ceiling not reached"), ("", {"cap": 5}, EARLY, "ceiling not reached: 5 mAh"),
    ("", {"lease": 100}, EARLY, "nobody answered in time"), ("", {"lease": None}, EARLY, "nobody answered in time"),
    ("stuck deaf", {"secs": 100}, ALARM, "FAILED: COULD NOT VERIFY"), ("leak", {}, ALARM, "into the battery"), ("creep", {}, ALARM, "the voltage rises again"),
]


def one(root, shell, case):
    faults, options, status, words = case
    t = Tree(root, shell, faults)
    phone, verdict, text = t.run(**options)
    good = (phone, verdict) == status and words in text and (t.on() is False or "stuck" in faults)
    if options.get("mode") == "dry":
        good = good and '"first": null' in (t.t / "sim.json").read_text()
    if status == OK and good:       # the same session with a fast log that never ran, or died half way: no pass
        csv = t.t / "evidence/fast.csv"
        lines = csv.read_text().splitlines(True)
        for part in ([], lines[:len(lines) // 8]):
            csv.write_text("".join(part))
            r = subprocess.run([sys.executable, "-I", CHECK, csv.parent], capture_output=True, text=True)
            want = (1, "REHEARSAL FAILED") if options.get("mode") == "dry" else (5, "FULL, but the fast log is missing")
            if r.returncode != want[0] or want[1] not in r.stdout:
                return f"{shell[0]} {case}: {len(part)} lines of the fast log: {r.returncode} {r.stdout[-600:]}"
    return "" if good else f"{shell[0]} {case}: status {phone, verdict}\n{text[:1500]}\n...{text[-900:]}"


def refusals(root, shell):
    t = Tree(root, shell)
    for args in (["run", 21601, 100, 0, "ID"], ["run", 100, 2001, 0, "ID"], ["run", 100, 100, 3601, "ID"], ["run", 100, 100, 0, "a b"], ["run", "x", 1, 0, "ID"],
                 ["run"], ["lease", 2701], ["lease", ""], ["lease", "-5"], []):
        assert t.phone(*args).returncode == 2, args
    for name, text in (("proc/sys/kernel/panic_on_oops", "0\n"), ("sys/class/power_supply/pmi632-charger/device/river_confirm", None)):
        t = Tree(root, shell)
        (t.t / name).unlink() if text is None else (t.t / name).write_text(text)
        t.phone("lease", 2700)
        assert t.phone("run", 100, 100, 0, "ID").returncode == 1 and "REFUSED" in (t.t / "dev/kmsg").read_text() and not t.on()
    (t.t / "tmp/x13-ceiling.lease").write_text("999999\n")      # further ahead than 45 min is no answer
    (t.t / "sys/class/power_supply/pmi632-charger/device/river_confirm").touch()
    assert t.phone("run", 100, 100, 0, "ID").returncode == 1 and "NO-ANSWER" in (t.t / "tmp/x13-ceiling.log").read_text() and not t.on()
    return ""


AUDIT = r'''
import runpy, sys, time
opened = []
sys.addaudithook(lambda event, args: event == "open" and str(args[0]).startswith(sys.argv[1]) and opened.append((str(args[0])[len(sys.argv[1]):], args[1], args[2])))
real, turns = time.sleep, []
def sleep(s):
    turns.append(s)
    if len(turns) == 12:
        print(repr(opened)); sys.exit()
    real(0.01)
time.sleep = sleep
runpy.run_path(sys.argv.pop(1 + 3), run_name="__main__")
'''


def logger(root):
    """What the fast log opens, seen by an audit hook, and that nothing it opens can start a USB ADC conversion."""
    t = Tree(root, SHELLS[0])
    (t.t / "proc/stat").write_text("cpu  10 0 10 80 0 0 0 0 0 0\ncpu0 1 1 1 1\n")
    names = [str(t.t / f"tmp/{x}") for x in ("a.csv", "a.states")]
    r = subprocess.run([sys.executable, "-I", "-c", AUDIT, str(t.t), *names, str(KIT / "ceiling-log.py")], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    opened = eval(r.stdout)
    reads = [name for name, mode, flags in opened if not name.startswith("/tmp/")]
    q = "/sys/class/power_supply/qcom-qg/"
    assert reads == [q + "voltage_now", q + "current_now", "/sys/kernel/debug/regmap/0-02/registers", "/proc/stat"], reads
    assert all(flags & os.O_ACCMODE == os.O_RDONLY for name, mode, flags in opened if name in reads)
    rows = Path(names[0]).read_text().splitlines()
    assert len(rows) == 13 and rows[1].split(",")[3:] == "47 08 00 00 0a 0a 95 80 10 20 80".split(), rows[:2]
    assert Path(names[1]).read_text().split()[1] == "7"
    # The gauge's voltage and current come from its own registers; the only ADC channel it has is the battery sensor (temp).
    gauge = (SOURCE.parent / "qcom_qg.c").read_text()
    assert re.findall(r"iio_\w*read\w*\(([^)]*)\)", gauge) == ["qg->batt_therm, &val"]
    # The charger driver never converts a USB channel on this chip, whoever asks: one helper, and it returns first.
    driver = SOURCE.read_text()
    assert driver.count("iio_read_channel_processed(") == 1 and "iio_read_channel_raw" not in driver
    helper = driver[driver.index("static int smb_get_iio_chan("):]
    assert helper.index("local_strict") < helper.index("return -ENODATA;") < helper.index("iio_read_channel_processed(")
    phone = (KIT / "ceiling-phone.sh").read_text()
    for text in (phone, (KIT / "ceiling-log.py").read_text()):
        code = re.sub(r"^\s*#.*$", "", re.sub(r'""".*?"""', "", text, flags=re.S), flags=re.M)
        assert not re.search(r"iio|in_voltage|usb_in|uevent|hwmon", code)
    return ""


def together(root):
    """The unchanged loop with the real fast log and real time, dry: the log runs, is read, and ends with the loop."""
    t = Tree(root, SHELLS[0])
    (t.t / "proc/uptime").unlink()
    (t.t / "proc/uptime").symlink_to("/proc/uptime")
    (t.t / "proc/stat").write_text("cpu  10 0 10 80 0 0 0 0 0 0\n")
    (t.t / "tmp/x13-ceiling-log.py").write_bytes((KIT / "ceiling-log.py").read_bytes())
    t.script = KIT / "ceiling-phone.sh"
    assert t.phone("lease", 60).returncode == 0 and t.phone("dry", 10, 100, 5, "ID").returncode == 0
    rows = (t.t / "tmp/x13-ceiling.csv").read_text()
    assert rows.count("\n") > 40 and "#" not in rows and (t.t / "tmp/x13-ceiling.states").read_text().endswith(" 7\n"), rows
    time.sleep(1)
    assert (t.t / "tmp/x13-ceiling.csv").read_text() == rows, "the fast log still runs"
    return ""


def dips(root):
    """The dip report: 3 dips in 200 s, one with a register change, with a busy processor."""
    sys.path.insert(0, str(HERE))
    import analyse_ceiling as a
    rows, busy, idle = [], 0, 0
    for n in range(800):
        low = n % 200 in (100, 101) and n > 150
        busy, idle = busy + (90 if low else 10), idle + (10 if low else 90)
        rows.append({**{k: "00" for k in a.FAST[3:12]}, "uptime": n * 0.25, "uv": 0, "ua": 145000 if low else 292000, "1006": "03", "1042": "01",
                     "1108": "08" if n == 300 else "0a", "busy": busy, "idle": idle})
    text = a.dips(rows)
    assert "3 dips below" in text and "1108 in 1" in text and "90% in the dips" in text and "median 50.0 s" in text and "145 mA against 292 mA" in text, text
    assert a.mah(4_200_000) - a.mah(4_050_100) > 0
    return ""


def main():
    began = time.monotonic()
    with tempfile.TemporaryDirectory() as root, ThreadPoolExecutor(8) as pool:
        jobs = [pool.submit(one, root, shell, case) for shell in SHELLS for case in CASES]
        jobs += [pool.submit(refusals, root, shell) for shell in SHELLS] + [pool.submit(logger, root), pool.submit(together, root), pool.submit(dips, root)]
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
    print(f"OK: {len(jobs)} tests of the ceiling charge's phone side ({len(CASES)} sessions in 2 shells) in {time.monotonic() - began:.0f} s")


if __name__ == "__main__":
    if not KIT.is_dir():
        sys.exit(print("skipped: the kit is not part of the repository"))
    main()
