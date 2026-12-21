#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The PC and phone scripts of the cutoff test, in a scratch tree with a made-up phone.

No real phone can be reached: ssh, fastboot, paplay, spd-say, the sudo helper and the battery
check are replaced, and every call to them is recorded. Checked: each way to the pulse stays
closed, without any contact, until both records allow it; the phone's one-use pass; whole runs
with the simulated module's log; the cable alarm.
"""
from pathlib import Path
import hashlib
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent.parent
sys.path.insert(0, str(HERE))
import test_analyse  # noqa: E402
import test_cutoff  # noqa: E402

SCRIPT = REPO / "build/river-charger/watchdog-cutoff.sh"
CHECK = REPO / "build/river-charger/supervised-trial/check-preflight.py"
PHONE = HERE / "river-wdog-cutoff-phone.sh"
REGS = test_analyse.REGS.replace("1651: 00", "1615: 00\n1618: 00\n1651: 00")

FAKE = r'''#!/usr/bin/env python3
"""ssh, the sudo helper and the rest: one made-up phone, state in $FAKE."""
import hashlib, os, re, sys, time
from pathlib import Path
S = Path(os.environ["FAKE"]); name = Path(sys.argv[0]).name
command = sys.argv[-1]
if name == "ssh":
    command = " ".join(sys.argv[next(n for n, x in enumerate(sys.argv) if x.startswith("user@")) + 1:])
with open(S / "calls", "a") as f:
    f.write(f"{name} {command}\n")
def feed(text):
    with open(S / "kmsg", "a") as f:
        f.write(text)
if name == "ssh":
    if (S / "dead").exists(): sys.exit(255)
    if "cat > " in command: print(hashlib.sha256(sys.stdin.buffer.read()).hexdigest())
    elif "boot_id" in command: print((S / "boot").read_text().strip())
    elif "is-active" in command: sys.exit(3)
    elif command == "uname -r": print((S / "release").read_text().strip())
    elif "usb_in_v" in command:     # the cable is out on every second reading
        n = len((S / "usb").read_text()) if (S / "usb").exists() else 0
        (S / "usb").write_text("x" * (n + 1)); print(100000 if n % 2 == 0 else 4900000)
elif name == "bite-sudo.py":
    if (S / "dead").exists() and " kmsg " not in command: sys.exit(255)
    if command.endswith(" regs"): print((S / "regs").read_text(), end="")
    elif m := re.search(r" kmsg (\w+) (\d+)", command):
        at = 0
        while not (S / "stop").exists() or m[1] == "after":
            text = (S / "kmsg").read_text() if (S / "kmsg").exists() else ""
            sys.stdout.write(text[at:]); sys.stdout.flush(); at = len(text)
            if m[1] == "after" or (S / "dead").exists() and at: break
            time.sleep(0.05)
    elif command.endswith("kmsg-stop"): (S / "stop").touch()
    elif m := re.search(r" mark (\S+) check", command):
        (S / "kmsg").write_text(f"6,1,1,-;river-cutoff-run {m[1]} check\n"); (S / "stop").unlink(missing_ok=True)
    elif m := re.search(r" start (\S+) ([\w-]+)$", command):
        if "LOST" in os.environ: (S / "dead").touch(); sys.exit(255)      # sent, but the answer is lost
        if "REFUSE" in os.environ: sys.exit(1)
        lines = (S / "run").read_text().splitlines(); cut = int(os.environ.get("CUT", 10**9))
        kernel = [f"river-cutoff-run {m[1]} start mode={m[2]}"]; trace = []
        for x in lines:
            kind, ms, text = x.split(" ", 2)
            if float(ms) > cut: break
            (kernel if kind == "K" else trace).append(text if kind == "K" else f"   insmod-1 [005] ...1. {float(ms) / 1000:.6f}: {text}")
        if cut == 10**9: kernel.append(f"river-cutoff-run {m[1]} exit rc=0")
        else: (S / "dead").touch()
        (S / "trace").write_text(f"# entries-in-buffer/entries-written: {len(trace)}/{len(trace)}   #P:8\n" + "\n".join(trace) + "\n"
                                 "=== per-CPU statistics\noverrun: 0\ncommit overrun: 0\ndropped events: 0\n")
        log = [f"6,{n + 2},1,-;{t}\n" for n, t in enumerate(kernel)]
        if "GAP" in os.environ:     # the log stops for GAP seconds after charging went on, then the rest comes
            on = 1 + next(n for n, t in enumerate(kernel) if "set 1042=01" in t)
            feed("".join(log[:on])); log = log[on:]
            if os.fork(): sys.exit(0)
            time.sleep(float(os.environ["GAP"]))
        feed("".join(log))
    elif command.endswith(" trace"): print((S / "trace").read_text(), end="")
    elif command.endswith(" sitting-check"):
        if "SITBAD" in os.environ: print("panel=0/160 blocker=off"); print("the screen is not off", file=sys.stderr); sys.exit(1)
        print("panel=4/160 blocker=on")
    elif command == "reboot": (S / "release").write_text("7.1.3-riverX12-g91c551eeacd7\n")
elif name == "fastboot": sys.exit(1)
'''


def tree(root, approval="approved 2026-01-01", outcome="passed"):
    """A repo with only what the script reads; the records are written here, not copied."""
    t = Path(tempfile.mkdtemp(dir=root))
    R, A = t / "build/river-charger", t / "devices/river/approvals"
    for d in (R / "supervised-trial", R / "watchdog-module-cutoff", A, t / "scripts", t / "bin", t / "state",
              t / "tests/river-charger"):
        d.mkdir(parents=True)
    shutil.copytree(HERE, t / "tests/river-charger/watchdog-cutoff", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy(HERE.parent / "check_cutoff_trace.py", t / "tests/river-charger")
    ko = b"not a module"
    (R / "watchdog-module-cutoff/river_pmi632_wdog_cutoff.ko").write_bytes(ko)
    text = SCRIPT.read_text()
    text = re.sub(r"^mod_sum=.*$", f"mod_sum={hashlib.sha256(ko).hexdigest()}", text, flags=re.M)
    text = re.sub(r"^phone_sum=.*$", f"phone_sum={hashlib.sha256(PHONE.read_bytes()).hexdigest()}", text, flags=re.M)
    (R / "watchdog-cutoff.sh").write_text(text)
    for f in (t / "bin/ssh", t / "bin/fastboot", t / "bin/paplay", t / "bin/spd-say", R / "bite-sudo.py",
              t / "scripts/river-battery-check.sh"):
        f.write_text(FAKE)
        f.chmod(0o755)
    (t / "bin/sleep").write_text('#!/bin/sh\ncase $1 in 0.*) exec /bin/sleep 0.05 ;; *) exec /bin/sleep 0.2 ;; esac\n')
    (t / "bin/sleep").chmod(0o755)
    sums = "\n".join(re.findall(r"^\w+_sum=(\w+)$", text, re.M))
    (A / "river29-watchdog-cutoff.md").write_text(f"# x\n\nApproval: {approval}\nOutcome: pending\n\n{sums}\n")
    (A / "river29-watchdog-bite.md").write_text(f"# x\n\nApproval: approved\nOutcome: {outcome}\n")
    S = t / "state"
    (S / "boot").write_text("boot-1\n")
    (S / "release").write_text("7.1.3-river29-charger-disabled-g8437cb0261ec-dirty\n")
    (S / "regs").write_text(REGS)
    (R / "watchdog-cutoff").mkdir()
    (R / "watchdog-cutoff/preflight.ok").write_text("boot-1\n")
    (R / "watchdog-cutoff/preflight.txt").write_text(REGS)
    (R / ".watchdog-wifi").write_text("192.0.2.1\n")
    return t


def run(t, *args, **env):
    r = subprocess.run(["bash", t / "build/river-charger/watchdog-cutoff.sh", *args], capture_output=True, text=True,
                       env={**os.environ, "PATH": f"{t / 'bin'}:{os.environ['PATH']}", "FAKE": str(t / "state"), **env},
                       stdin=subprocess.DEVNULL, timeout=120)
    f = t / "state/calls"
    calls = f.read_text() if f.exists() else ""
    f.unlink(missing_ok=True)
    return r.returncode, r.stdout + r.stderr, calls


def test_gate(root):
    n = 0
    closed = [("pending", "passed"), ("approved", "pending"), ("Approved", "passed"), ("not approved", "passed"),
              ("pending\nApproval: approved", "passed"), ("approved", "passed\nOutcome: pending"),
              ("approved", "aborted, not passed"), ("approvedish", "passed"), ("", ""), ("approved", "PASSED")]
    for approval, outcome in closed:
        t = tree(root, approval, outcome)
        for args in (["gate"], ["ready"], ["go", "seated"]):
            for env in ({}, {"DRY": "1", "QUIET": "1", "CONFIRM": "yes"}):
                code, text, calls = run(t, *args, **env)
                assert code and "STOPPED" in text and not calls, (approval, outcome, args, text, calls)
                n += 1
    t = tree(root)
    assert run(t, "gate")[0] == 0
    code, text, calls = run(t, "go")                                    # nobody at the phone
    assert code and "seated" in text and not calls
    f = t / "devices/river/approvals/river29-watchdog-cutoff.md"        # approved, but another build
    good = f.read_text()
    f.write_text(good.replace(good.split()[-1], "0" * 64))
    code, text, calls = run(t, "go", "seated")
    assert code and "does not name" in text and not calls
    f.write_text(good)
    (t / "build/river-charger/watchdog-module-cutoff/river_pmi632_wdog_cutoff.ko").write_bytes(b"other")
    code, text, calls = run(t, "go", "seated")
    assert code and "not the recorded one" in text and not calls
    (t / "devices/river/approvals/river29-watchdog-bite.md").unlink()
    code, text, calls = run(t, "go", "seated")
    assert code and not calls
    t = tree(root, "pending", "pending")                                # recover: no approval, but CONFIRM
    code, text, calls = run(t, "recover")
    assert code == 2 and not calls
    code, text, calls = run(t, "recover", CONFIRM="yes")
    assert code == 0 and "insmod /tmp/river_pmi632_wdog_cutoff.ko recover=1" in calls and "arm=1" not in calls, text + calls
    return n


def test_runs(root, binary):
    def log(name):
        return subprocess.run([binary, name], check=True, capture_output=True, text=True).stdout
    for name, code, said, pulled in (("bite", 0, "CUTOFF SEEN", False), ("plain", 5, "NO CUTOFF", False),
                                     ("silent", 1, "ABORTED: no bark", False), ("stuck", 4, "ABORTED: charging off", True)):
        t = tree(root)
        (t / "state/run").write_text(log(name))
        got, text, calls = run(t, "go", "seated")
        assert got == code and said in text and "back on the daily kernel" in text, (name, got, text)
        assert ("ALARM" in text) == pulled and ("spd-say pull the cable out and leave it out" in calls) == pulled, (name, text, calls)
        assert ("spd-say unplug" in calls) == (code in (0, 5))
        assert calls.index("river-cutoff-pass") < calls.index(" pulse\n")
        assert ("pccue 2 done" in text) == (code in (0, 5))
    # run B (2026-12-21): refused without a run A of today that ended on an input restart
    t = tree(root)
    (t / "state/run").write_text(log("bite"))
    got, text, calls = run(t, "go", "seated", RUN="B")
    assert got and "run B only after a run A of today ended on an input restart" in text and " start " not in calls, text
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    (t / f"build/river-charger/watchdog-cutoff/{stamp[:9]}000000Z-pulse").mkdir(parents=True)
    (t / f"build/river-charger/watchdog-cutoff/{stamp[:9]}000000Z-pulse/result.txt").write_text(
        "ABORTED: the charger state is not a charging one: input restart (1107 00 or 110b bit 7 clear)\n")
    got, text, calls = run(t, "go", "seated", RUN="B")
    assert got == 0 and "pulse-b: CUTOFF SEEN" in text, text
    for n in range(1, 4):
        (t / f"build/river-charger/watchdog-cutoff/{stamp[:9]}00000{n}Z-pulse").mkdir()
    got, text, calls = run(t, "go", "seated")
    assert got and "four pulses today already" in text and " start " not in calls, text
    # the phone goes silent in the middle of the pulse: the alarm comes, with no answer awaited
    t = tree(root)
    (t / "state/run").write_text(log("bite"))
    got, text, calls = run(t, "go", "seated", CUT="112000", LOST_S="2")
    assert got == 3 and "ALARM: no word from the phone during the pulse" in text and "did not answer again" in text, text
    assert "spd-say pull the cable out and leave it out" in calls and "spd-say unplug" not in calls
    # the log has a gap during the pulse, then goes on to a good verdict: the cable still stays out
    for name, code, said in (("bite", 0, "CUTOFF SEEN"), ("plain", 5, "NO CUTOFF")):
        t = tree(root)
        (t / "state/run").write_text(log(name))
        got, text, calls = run(t, "go", "seated", GAP="6.5")
        assert got == code and said in text and "ALARM: no word from the phone during the pulse" in text, (name, got, text)
        assert "back on the daily kernel" in text and "no cable cues" in text and "leave the cable in" not in text, text
        after = calls[calls.index("spd-say pull the cable out and leave it out"):]
        assert "unplug" not in after and "plug it back in" not in after and "pccue 1" not in text, (text, calls)
        assert "pccue 2" not in text and text.rstrip().endswith("pccue 3 Stopped. Keep the cable out. I will look at it"), text
    # silent before the line that says charging is on: the alarm comes before the search for the phone
    t = tree(root)
    (t / "state/run").write_text(log("bite"))
    got, text, calls = run(t, "go", "seated", CUT="101000", LOST_S="2")
    assert got == 3 and "ALARM: no word from the phone and no proof" in text and "Keep the cable out" in text, text
    # the answer to the start is lost and both links are dead: not "leave the cable in"
    t = tree(root)
    got, text, calls = run(t, "go", "seated", LOST="1")
    assert got and "ALARM: no answer to the start" in text and "leave the cable in" not in text, text
    # the phone itself refuses: no alarm
    t = tree(root)
    got, text, calls = run(t, "go", "seated", REFUSE="1")
    assert got and "the load did not start" in text and "ALARM" not in text, text
    # the PC script is ended during the pulse: it still says to pull the cable
    t = tree(root)
    (t / "state/run").write_text(log("bite"))
    env = {**os.environ, "PATH": f"{t / 'bin'}:{os.environ['PATH']}", "FAKE": str(t / "state"), "CUT": "112000"}
    with open(t / "killed", "w") as f:
        p = subprocess.Popen(["bash", t / "build/river-charger/watchdog-cutoff.sh", "go", "seated"], env=env,
                             stdin=subprocess.DEVNULL, stdout=f, stderr=f, start_new_session=True)
        for _ in range(600):
            if any("set 1042=01" in k.read_text() for k in t.glob("build/river-charger/watchdog-cutoff/*/kmsg-wifi.txt")):
                break
            time.sleep(0.05)
        os.killpg(p.pid, signal.SIGTERM)
        p.wait(30)
        time.sleep(3)
    assert "ALARM: the PC script was stopped" in (t / "killed").read_text(), (t / "killed").read_text()
    # the screen came on or the blocker ended since the preflight: no load (the rehearsal's load goes
    # through the same same_boot check)
    for args in (["go", "seated"], ["ready"]):
        t = tree(root)
        (t / "state/run").write_text(log("bite"))
        got, text, calls = run(t, *args, SITBAD="1")
        assert got and "screen is not off or its sleep blocker is gone" in text and " start " not in calls, (args, text)
    # the battery crept above the start window after the preflight: no load
    t = tree(root)
    (t / "state/run").write_text(log("bite"))
    (t / "state/regs").write_text(REGS.replace("voltage_now 4000000", "voltage_now 4030000"))
    got, text, calls = run(t, "go", "seated")
    assert got and "battery 4.0300 V before the load, outside this step's start window 3.800 V to 4.020 V: too high" in text, text
    assert " start " not in calls and "ALARM" not in text, (text, calls)
    # charging found on before the load: nothing is loaded
    t = tree(root)
    (t / "state/regs").write_text(REGS.replace("1042: 00", "1042: 01"))
    got, text, calls = run(t, "go", "seated")
    assert got and "ALARM: the charger is on" in text and " start " not in calls


def test_phone(root):
    t = Path(tempfile.mkdtemp(dir=root))
    for d in ("tmp", "run", "dev", "proc/sys/kernel/random", "sys/module", "sys/kernel/tracing/instances", "bin"):
        (t / d).mkdir(parents=True)
    (t / "proc/sys/kernel/random/boot_id").write_text("boot-1\n")
    (t / "bin/systemd-run").write_text(f'#!/bin/sh\necho "$@" >> {t}/started\n')
    (t / "bin/insmod").write_text(f'#!/bin/sh\necho "$@" >> {t}/insmod\n')
    for f in (t / "bin").iterdir():
        f.chmod(0o755)
    env = {**os.environ, "PATH": f"{t / 'bin'}:{os.environ['PATH']}", "RIVER_ROOT": str(t)}
    shells = [s for s in (["dash"], ["busybox", "ash"]) if shutil.which(s[0])]
    assert shells
    for shell in shells:
        def phone(*args):
            return subprocess.run([*shell, str(PHONE), *args], env=env, capture_output=True, text=True, timeout=30).returncode
        ticket, started = t / "tmp/river-cutoff-pass", t / "started"
        for text, oops in ((None, 1), ("ID boot-0", 1), ("OTHER boot-1", 1), ("", 1), ("ID boot-1", 0)):
            (t / "proc/sys/kernel/panic_on_oops").write_text(f"{oops}\n")
            if text is not None:
                ticket.write_text(text + "\n")
            assert phone("start", "ID", "pulse") and not started.exists() and not ticket.exists(), (shell, text, oops)
        assert phone("start", "ID", "bite") == 2 and phone("start", "ID") == 2
        (t / "proc/sys/kernel/panic_on_oops").write_text("1\n")
        ticket.write_text("ID boot-1\n")
        assert phone("start", "ID", "pulse") == 0 and started.read_text().rstrip().endswith("load ID pulse")
        started.unlink()
        assert phone("start", "ID", "pulse") and not started.exists()              # the pass works once
        assert phone("load", "OTHER", "pulse") and phone("load", "ID", "pulse")     # and only for its run
        assert not (t / "insmod").exists()
        # run B (2026-12-21): the same pass rules, and no pass means no load
        assert phone("start", "ID", "pulse-b") and not started.exists()
        ticket.write_text("ID boot-1\n")
        assert phone("start", "ID", "pulse-b") == 0 and started.read_text().rstrip().endswith("load ID pulse-b")
        started.unlink()
        assert phone("start", "ID", "pulse-b") and phone("load", "ID", "pulse-b") and not (t / "insmod").exists()
        assert phone("start", "ID", "report") == 0 and started.read_text().rstrip().endswith("load ID report")
        started.unlink()
    return len(shells)


def test_window(root):
    """This step's start window in the shared preflight check; the default range stays for the others."""
    fixture = (CHECK.parent / "preflight-fixture.txt").read_text()
    window = re.search(r"^start_window=(\d+:\d+)$", SCRIPT.read_text(), re.M)[1]
    assert window == "3800000:4020000", window
    for uv, default, step in ((3_799_999, False, False), (3_800_000, True, True), (4_020_000, True, True),
                              (4_020_001, True, False), (4_085_000, True, False), (4_100_000, False, False)):
        f = Path(root) / f"window-{uv}.txt"
        f.write_text(re.sub(r"^voltage_now .*$", f"voltage_now {uv}", fixture, flags=re.M))
        for extra, ok in (([], default), (["--start-window", window], step)):
            r = subprocess.run([sys.executable, "-I", CHECK, *extra, f, f], capture_output=True, text=True)
            assert (r.returncode == 0) == ok, (uv, extra, r.stdout + r.stderr)
            if extra and not ok:
                assert "outside this step's start window 3.800 V to 4.020 V" in r.stderr, r.stderr
    assert "leave the phone unplugged until it reads 4.020 V or lower" in r.stderr, r.stderr
    r = subprocess.run([sys.executable, "-I", CHECK, "--start-window", "4020000:3800000", f, f], capture_output=True)
    assert r.returncode == 2


def main():
    if not SCRIPT.exists() or not CHECK.exists():
        print("SKIP: build/river-charger/watchdog-cutoff.sh is not in this tree")
        return
    with tempfile.TemporaryDirectory() as root:
        test_window(root)
        shells = test_phone(root)
        refused = test_gate(root)
        test_runs(root, test_cutoff.build(root))
    print(f"PASS: cutoff scripts: {refused} refusals without contact, pass used once ({shells} shells), "
          "fifteen runs with a made-up phone")


if __name__ == "__main__":
    main()
