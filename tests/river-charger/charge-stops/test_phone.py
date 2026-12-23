#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The phone script's pulse loop and the checker, against a made-up phone (sim.py).

The script runs unchanged in dash and BusyBox ash, the phone's shell; only the commands that need a
kernel (sleep, insmod, rmmod, the control file, the trace folder, dmesg) are replaced by functions.
Every one of the seven runs must pass, and every fault must end in its own verdict. The arming
pass works once, for one run and one boot. Nothing here can reach a phone.
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
PHONE, SIM, CHECK = HERE / "river-charge-stops-phone.sh", HERE / "sim.py", HERE / "analyse_stops.py"
SHELLS = [s for s in (["dash"], ["busybox", "ash"]) if shutil.which(s[0])]
HOOKS = r'''
sim() { "$PY" -I "$SIMPY" "$RIVER_ROOT" "$@"; }
sleep() { sim sleep "$1"; }
insmod() { sim insmod "$@"; }
rmmod() { sim rmmod; }
dmesg() { cat "$RIVER_ROOT/dev/kmsg"; }
systemctl() { [ -e "$RIVER_ROOT/running" ] || return 3; }
mkdir() { case $1 in */instances/river-charge-stops) command mkdir "$1" && sim trace ;; *) command mkdir "$@" ;; esac; }
rmdir() { mv "$1" "$RIVER_ROOT/old-trace-$id"; }
dd() {
	case $1 in
	of=*) read -r x; sim ctl "$x" ;;
	*) command dd "$@" ;;
	esac
}
'''


class Tree:
    def __init__(self, root, shell, faults=""):
        self.t = Path(tempfile.mkdtemp(dir=root))
        self.shell = shell
        (self.t / "bin").mkdir()
        (self.t / "bin/systemd-run").write_text('#!/bin/sh\necho "$*" >> "$RIVER_ROOT/started"\n')
        (self.t / "bin/systemd-run").chmod(0o755)
        self.env = {**os.environ, "RIVER_ROOT": str(self.t), "SIM": faults, "SIMPY": str(SIM), "PY": sys.executable,
                    "PATH": f"{self.t / 'bin'}:{os.environ['PATH']}"}
        subprocess.run([sys.executable, "-I", SIM, self.t, "init"], env=self.env, check=True)
        text = PHONE.read_text()
        assert text.count("\nset -u\n") == 1
        self.script = self.t / "phone.sh"
        self.script.write_text(text.replace("\nset -u\n", "\nset -u\n" + HOOKS))

    def phone(self, *args):
        return subprocess.run([*self.shell, str(self.script), *args], env=self.env, capture_output=True, text=True, timeout=120)

    def run(self, run):
        """One whole run, as the PC does it; returns the checker's status and output."""
        d = self.t / "evidence"
        d.mkdir()
        (d / "meta.txt").write_text(f"id=ID\nrun={run}\n")
        (d / "regs-before.txt").write_text(self.phone("regs").stdout)
        if run != "report":
            (self.t / "tmp/river-charge-stops-pass").write_text(f"ID {run} boot-1\n")
        assert self.phone("start", "ID", run).returncode == 0
        assert (self.t / "started").read_text().rstrip().endswith(f"load ID {run}")
        self.phone("load", "ID", run)
        for name in ("samples", "trace", "kernel"):
            (d / f"{name}.txt").write_text(self.phone("get", "ID", name).stdout)
        (d / "regs-after.txt").write_text(self.phone("regs").stdout)
        r = subprocess.run([sys.executable, "-I", CHECK, d], capture_output=True, text=True)
        return r.returncode, r.stdout + r.stderr + "\n" + (d / "samples.txt").read_text()


CASES = [     # run, faults, status, words in the verdict
    ("report", "", 0, "REHEARSAL OK"),
    ("0", "", 0, "PASSED, run 0"), ("1", "", 0, "voltage 3973000 above 3939000"), ("2", "", 0, "temperature 275 above 265"),
    ("3", "", 0, "temperature rise to 275, start 275, allowed -10"), ("4", "pull=12 back=22", 0, "no USB input"),
    ("4", "pull=14.5 back=19", 0, "no USB input"),
    # A pull near a confirmation of the loop: the driver's own check must be what stops it
    *(("4", f"pull={p} back={p + 12}", 0, "no USB input") for p in (10.5, 11, 13, 14, 15)),
    *(("4", f"pull={p} back={p + 12} hung", 4, "the driver did not stop") for p in (10.5, 11, 12, 13, 14, 15)),
    ("4", "pullconfirm=3", 5, "a confirmation of the loop met the missing cable"), ("4", "pullconfirm=3 hung", 5, "a confirmation of the loop met"),
    # One short current dip at the driver's check 5 s after the start
    ("5", "dip=4.7:5.3", 5, "second check"), ("5", "dip=4.7:5.3 tight", 5, "second check"), ("5", "dip=4.7:5.3 deaf", 4, "the driver did not stop"), ("6", "dip=4.7:5.3", 0, "PASSED, run 6"),
    ("5", "dip=7:7.5", 0, "PASSED, run 5"),
    ("5", "", 0, "battery at 3973000 uV, allowed 3000000 to 3939000 uV"), ("6", "", 0, "battery temperature 275, allowed 100 to 265"),
    ("1", "flat", 5, "INCONCLUSIVE: the limit was not reached"), ("5", "flat", 5, "INCONCLUSIVE"),
    ("5", "deaf", 4, "past the driver's test limit, and the driver did not stop"), ("6", "deaf", 4, "the driver did not stop"),
    ("6", "hung", 4, "the driver did not stop"),
    ("4", "", 5, "no cable pull seen"), ("4", "pull=12 back=14.5", 5, "came back too soon"), ("4", "pull=12", 5, "the 30 s with the cable back were not seen"),
    ("4", "pull=12 blind", 4, "the driver did not stop"), ("4", "pull=12 back=19.5 blind", 4, "the driver did not stop"),
    ("4", "pull=12 back=22 again", 4, "FAILED"),
    ("0", "nocurrent", 5, "current was never seen"), ("0", "stuck", 4, "charge enable is not 00"),
    ("1", "lostgauge flat", 1, "a reading failed"), ("0", "lostreg", 1, "a reading failed"),
    ("0", "deny", 1, "never set"), ("0", "v0=4020001", 1, "outside 3.80 to 4.02 V"), ("0", "v0=3799999", 1, "outside 3.80"),
    ("0", "up=80", 1, "the battery is not at rest"), ("0", "oneamp", 1, "register 1061 is not 06"),
    ("0", "timerleft", 4, "FAILED"), ("0", "chargeson", 4, "FAILED"),
    ("0", "t0=149", 1, "before charging: temperature 149"), ("0", "t0=351", 1, "before charging: temperature 351"),
    ("0", "badwrite", 4, "1094"), ("0", "norestore", 4, "SETTINGS DIFFER"), ("0", "lost", 3, "lost events"),
]


def one(root, shell, case):
    run, faults, status, words = case
    code, text = Tree(root, shell, faults).run(run)
    good = code == status and words in text.split("\nrun ID")[0]
    return "" if good else f"{shell[0]} {case}: status {code}\n{text}"


def test_pass(root, shell):
    t = Tree(root, shell)
    ticket, started = t.t / "tmp/river-charge-stops-pass", t.t / "started"
    n = 0
    for text, oops in ((None, 1), ("ID 0 boot-0", 1), ("OTHER 0 boot-1", 1), ("ID 5 boot-1", 1), ("", 1), ("ID 0 boot-1", 0)):
        (t.t / "proc/sys/kernel/panic_on_oops").write_text(f"{oops}\n")
        if text is not None:
            ticket.write_text(text + "\n")
        r = t.phone("start", "ID", "0")
        assert r.returncode == 1 and not started.exists() and not ticket.exists(), (shell, text, r)
        n += 1
    (t.t / "proc/sys/kernel/panic_on_oops").write_text("1\n")
    assert t.phone("start", "ID", "7").returncode == 2 and t.phone("start", "ID").returncode == 2
    ticket.write_text("ID 0 boot-1\n")
    assert t.phone("start", "ID", "0").returncode == 0 and not ticket.exists()
    started.unlink()
    assert t.phone("start", "ID", "0").returncode == 1 and not started.exists()      # used once
    t.phone("load", "ID", "5")                                                       # armed for another run
    assert "not armed" in t.phone("get", "ID", "samples").stdout and not (t.t / "sys/module/qcom_smbx").exists()
    t.phone("load", "ID2", "0")                                                      # and that used it up
    assert "not armed" in t.phone("get", "ID2", "samples").stdout
    assert "regmap_reg_write" not in (t.t / "dev/kmsg").read_text() and '"on": null' in (t.t / "sim.json").read_text()
    return n + 5


def test_evidence(root):
    """A good run 5 with one thing changed is no longer a pass."""
    t = Tree(root, SHELLS[0])
    assert t.run("5")[0] == 0
    d = t.t / "evidence"
    files = {f: (d / f"{f}.txt").read_text() for f in ("samples", "trace", "kernel", "regs-after")}
    off = next(x for x in files["trace"].splitlines() if x.endswith("reg=1042 val=0"))
    when = float(off.split(": regmap")[0].split()[-1])
    write = off.split(": regmap")[0] + ": regmap_{}: 0-02 reg={} val={}\n"
    cases = [
        (1, "kernel", lambda s: "\n".join(x.replace("safety check failed", "no confirmation from userspace") for x in s.splitlines() if "safety check: " not in x)),
        (1, "kernel", lambda s: s.replace("allowed 3000000 to 3939000", "allowed 3000000 to 4250000")),
        (4, "kernel", lambda s: s + "qcom-smbx-charger x: 0x1366 = 0x02, expected 0x03: MISMATCH\n"),
        (4, "kernel", lambda s: s.replace("battery 3939000 uV,", "battery 0 uV,")),
        (4, "samples", lambda s: s.replace("driver_v=3939000", "driver_v=4000000")),
        (4, "samples", lambda s: s.replace("latched=1", "latched=0")),
        (4, "samples", lambda s: "\n".join(x.replace(" 0 275 00 ", " 300000 275 00 ") if x.startswith("s ") and float(x.split()[1]) > when else x for x in s.splitlines())),
        (3, "samples", lambda s: "\n".join(x for n, x in enumerate(s.splitlines()) if not x.startswith("s ") or not when - 4 < float(x.split()[1]) < when)),
        (4, "trace", lambda s: s.replace(f"{when:.6f}", f"{when + 4:.6f}")),
        (4, "trace", lambda s: s + write.format("reg_write", "1042", "1")),
        (4, "trace", lambda s: s + write.format("reg_write", "1651", "82")),
        (4, "trace", lambda s: s + write.format("reg_write", "1651", "c2")),
        (4, "trace", lambda s: s + write.format("reg_write", "1651", "42")),      # the timer left on
        (4, "trace", lambda s: "\n".join(x for x in s.splitlines() if "reg=1651 val=42" not in x)),
        (4, "trace", lambda s: s.replace(off, off.replace("reg=1042", "reg=1651") + "\n" + off)),      # timer off first
        (4, "trace", lambda s: s.replace(off, off.replace("1042 val=0", "1061 val=14") + "\n" + off)),  # 1 A while on
        (4, "trace", lambda s: s + write.format("reg_write", "1643", "3")),
        (4, "trace", lambda s: s + write.format("reg_write", "1653", "83")),
        (4, "samples", lambda s: s.replace("wdog_armed=0", "wdog_armed=1")),
        (4, "samples", lambda s: "\n".join(x.replace(" 47 1", " 43 1") if x.startswith("s ") and float(x.split()[1]) > when else x for x in s.splitlines())),
        (4, "trace", lambda s: s + write.format("reg_write", "1070", "3d")),
        (4, "trace", lambda s: s + write.format("bulk_write", "108f", "00 1b")),
        (0, "trace", lambda s: s + write.format("reg_write", "3140", "ff")),      # the ADC on the same chip
        (0, "trace", lambda s: s + write.format("reg_write", "1544", "10")),      # the Type-C port driver
        (4, "trace", lambda s: s + write.format("reg_write", "1140", "1")),       # power out of the port
        (3, "trace", lambda s: "\n".join(x for x in s.splitlines() if "overrun" not in x and "dropped" not in x)),
        (4, "regs-after", lambda s: s.replace("1094: 1b", "1094: 1c")),
        (4, "regs-after", lambda s: s.replace("1042: 00", "1042: 01")),
        (0, "regs-after", lambda s: s.replace("1108: 0a", "1108: 05")),           # live status
    ]
    for n, (status, name, change) in enumerate(cases):
        assert change(files[name]) != files[name], (n, name)
        (d / f"{name}.txt").write_text(change(files[name]))
        r = subprocess.run([sys.executable, "-I", CHECK, d], capture_output=True, text=True)
        assert r.returncode == status, (n, name, status, r.stdout + r.stderr)
        (d / f"{name}.txt").write_text(files[name])
    (d / "trace.txt").unlink()
    assert subprocess.run([sys.executable, "-I", CHECK, d], capture_output=True).returncode == 3
    return len(cases) + 1


def test_unsure(root):
    """What makes a run INCONCLUSIVE never hides a fault: run 5 stopped at the second check, run 4 with a late confirmation."""
    def judge(d, name, text):
        old = (d / name).read_text()
        assert text != old
        (d / name).write_text(text)
        r = subprocess.run([sys.executable, "-I", CHECK, d], capture_output=True, text=True)
        (d / name).write_text(old)
        return r.returncode, r.stdout
    t = Tree(root, SHELLS[0], "dip=4.7:5.3")
    assert t.run("5")[0] == 5
    d = t.t / "evidence"
    samples, trace = (d / "samples.txt").read_text(), (d / "trace.txt").read_text()
    off = next(x for x in trace.splitlines() if x.endswith("reg=1042 val=0"))
    when = float(off.split(": regmap")[0].split()[-1])
    assert judge(d, "samples.txt", samples.replace("latched=1", "latched=0"))[0] == 4
    assert judge(d, "samples.txt", "\n".join(x.replace(" 47 1", " 43 1") if x.startswith("s ") and float(x.split()[1]) > when else x for x in samples.splitlines()))[0] == 4
    assert judge(d, "trace.txt", trace.replace(f"{when:.6f}", f"{when - 2:.6f}"))[0] == 4      # neither the first nor the second check
    assert judge(d, "trace.txt", trace.replace(f"{when:.6f}", f"{when + 2:.6f}"))[0] == 4
    t = Tree(root, SHELLS[0], "pull=12 back=24")
    assert t.run("4")[0] == 0
    d = t.t / "evidence"
    samples = (d / "samples.txt").read_text()
    gone = next(x for x in samples.splitlines() if x.startswith("s ") and x.endswith(" 0"))
    late = f"{gone}\nconfirm {float(gone.split()[1]) + 0.1:.2f}"
    assert judge(d, "samples.txt", samples.replace(gone, late))[0] == 5
    return 5


def test_words():
    """The messages that the checker looks for are the driver's own."""
    driver = REPO / "build/riverX13-stops/linux/drivers/power/supply/qcom_smbx.c"
    if not driver.exists():
        return "driver source not here, its messages not compared"
    text = driver.read_text()
    for words in ("safety check: battery at %d uV, allowed %d to %d uV", "safety check: battery temperature %d, allowed %d to %d (0.1 degC)",
                  "test limits while charging (0 = off): battery %u uV, temperature %u (0.1 degC)", '"stop (%s): charging disabled until',
                  '"charging disabled: %s\\n"', '"no USB input"', '"river_confirm 0"', '"safety check failed"', "not armed (river_arm=1 not given)",
                  "charging=%d latched=%d disable_failed=%d ", "COULD NOT DISABLE CHARGING", "could not be stopped", "hw_deadman=1 wdog_armed=%d", '"backstop: '):
        assert words in text, words
    return "messages as in the driver"


def test_no_adc():
    """Neither script reads the USB input ADC; the module loads always ask for the chip's timer."""
    text = PHONE.read_text()
    assert "usb_in" not in text and "/iio" not in text
    # From the power supplies it takes only the gauge's battery values and the driver's control file
    assert set(re.findall(r"power_supply/(\S+)", text)) == {"qcom-qg", "pmi632-charger/device/river_confirm"}
    assert set(re.findall(r"\$Q/(\w+|\$p)", text)) == {"voltage_now", "current_now", "temp", "$p"} and "for p in voltage_now current_now temp health capacity; do" in text
    loads = [x for x in text.splitlines() if 'insmod "$KO"' in x]
    assert len(loads) == 2 and all("river_hw_deadman=1" in x for x in loads)


def main():
    assert SHELLS
    test_no_adc()
    words = test_words()
    with tempfile.TemporaryDirectory() as root, ThreadPoolExecutor(8) as pool:
        changed = test_evidence(root) + test_unsure(root)
        refused = sum(test_pass(root, shell) for shell in SHELLS)
        jobs = [pool.submit(one, root, shell, case) for shell in SHELLS for case in CASES]
        wrong = [job.result() for job in jobs if job.result()]
    if wrong:
        raise SystemExit("FAIL\n" + "\n".join(wrong))
    print(f"PASS: charge-stops phone script and checker: {len(CASES)} runs in {len(SHELLS)} shells, {refused} refusals without a pass, {changed} changed evidence files; {words}")


if __name__ == "__main__":
    main()
