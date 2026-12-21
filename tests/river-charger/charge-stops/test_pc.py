#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The PC script of the charge-stops test in a scratch tree, with the real phone script on a made-up phone.

No real phone can be reached: ssh, fastboot, paplay, spd-say, the sudo helper and the battery check
are replaced, and every call to them is recorded. Checked: every way to a pulse stays closed,
without any contact, until the four records allow it; the order of the runs; whole sittings; the
cable cues; lost links, a restart, a stuck charge enable and an ended PC script.
"""
from concurrent.futures import ThreadPoolExecutor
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
import traceback

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(HERE))
import test_phone  # noqa: E402

SCRIPT = REPO / "build/river-charge4/charge-stops.sh"
MODULE = REPO / "build/river-charge4/module/qcom_smbx.ko"
RECORD = REPO / "devices/river/approvals/river29-charge-stops.md"
CHECK = REPO / "build/river-charger/supervised-trial/check-preflight.py"
TRIAL, DAILY = "7.1.3-river29-charger-disabled-g8437cb0261ec-dirty", "7.1.3-riverX12-g91c551eeacd7"
OUT = "build/river-charge4/charge-stops"

FAKE = r'''#!/usr/bin/env python3
import hashlib, os, re, subprocess, sys, time
from pathlib import Path
E = os.environ; S = Path(E["RIVER_ROOT"]); name = Path(sys.argv[0]).name
command = sys.argv[-1]; host = ""
if name == "ssh":
    at = next(n for n, x in enumerate(sys.argv) if x.startswith("user@"))
    host, command = sys.argv[at][5:], " ".join(sys.argv[at + 1:])
elif name == "bite-sudo.py":
    host = sys.argv[1]
with open(S / "calls", "a") as f:
    f.write(f"{name} {' '.join(sys.argv[1:]) if name == 'fastboot' else command}\n")
cable, dead = S / "cable-out", S / "dead"
def live(): return S.exists() and not dead.exists() and (host != "172.16.42.1" or not cable.exists())
def restart(release):
    (S / "release").write_text(release + "\n"); (S / "proc/sys/kernel/random/boot_id").write_text(f"boot-{time.time()}\n")
if name == "spd-say":
    words = command.lower()
    if "unplug the cable" in words or "pull the cable out" in words: cable.touch()
    if "plug it back in" in words: cable.unlink(missing_ok=True)
elif name == "fastboot":
    if sys.argv[1] == "boot" and "lk2nd" in command: (S / "fb").write_text("lk2nd")
    elif sys.argv[1] == "boot": (S / "fb").unlink(); dead.unlink(); restart(E["TRIAL"])
    if sys.argv[1] == "getvar":
        if not (S / "fb").exists(): sys.exit(1)
        print("product: " + {"lk2nd": "lk2nd-msm8953"}.get((S / "fb").read_text(), "river"))
elif name == "systemd-run":
    (S / "running").touch()
    subprocess.Popen(["sh", "-c", 'dash "$0" "$@"; rm -f "$RIVER_ROOT/running"', *sys.argv[sys.argv.index("sh") + 1:]],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
elif name == "ssh":
    if not live(): sys.exit(255)
    if "cat > " in command: print(hashlib.sha256(sys.stdin.buffer.read()).hexdigest())
    elif "boot_id" in command: print((S / "proc/sys/kernel/random/boot_id").read_text().strip())
    elif "is-active" in command: sys.exit(0 if (S / "running").exists() else 3)
    elif command == "uname -r": print((S / "release").read_text().strip())
    elif "ip -4" in command: print("192.0.2.1")
elif name == "bite-sudo.py":
    if not live(): sys.exit(255)
    if m := re.fullmatch(r"sh /tmp/river-charge-stops-phone.sh (.*)", command):
        if " start " in command and "LOST" in E: dead.touch(); sys.exit(255)
        if " start " in command and "REFUSE" in E: sys.exit(1)
        if " regs" in command and "UNREAD" in E and (S / "frozen").exists(): sys.exit(1)
        p = subprocess.Popen(["dash", S / "phone.sh", *m[1].split()])
        while p.poll() is None:
            if not live(): subprocess.run(["pkill", "-P", str(p.pid)]); p.kill(); sys.exit(255)
            time.sleep(0.02)
        sys.exit(p.returncode)
    elif m := re.search(r"echo (.*) > /tmp/river-charge-stops-pass", command): (S / "tmp/river-charge-stops-pass").write_text(m[1] + "\n")
    elif command == "reboot bootloader": dead.touch(); (S / "fb").write_text("moto")
    elif command == "reboot": restart(DAILY := E["DAILY"])
    else: sys.exit(9)
'''


def digest(data):
    return hashlib.sha256(data).hexdigest()


class Tree(test_phone.Tree):
    """The phone's files (self.t), and around them a repo with only what the PC script reads."""

    def __init__(self, root, faults="", approval="approved 2026-01-01", one="passed", two="passed", three="passed", passed="", **env):
        super().__init__(root, ["dash"], faults)
        self.repo = r = self.t / "repo"
        R, K, A = r / "build/river-charger", r / "build/river-charge4", r / "devices/river/approvals"
        lk, bak = r / "artifacts/river/lk2nd-forcefastboot", r / "backups/river/2026-12-12-fetch-2"
        for d in (R / "supervised-trial/ramboot-panic", R / "charge-reset", K / "module", K / "charge-stops", A, r / "scripts", r / "tests/river-charger", lk, bak):
            d.mkdir(parents=True)
        shutil.copytree(HERE, r / "tests/river-charger/charge-stops", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy(CHECK, R / "supervised-trial")
        files = {"mod": b"not a module", "img": b"not an image", "phone": test_phone.PHONE.read_bytes()}
        (K / "module/qcom_smbx.ko").write_bytes(files["mod"])
        (R / f"supervised-trial/ramboot-panic/ramboot-{TRIAL}.img").write_bytes(files["img"])
        (lk / "lk2nd-23.1-forcefastboot-msm8953.img").write_bytes(b"not lk2nd")
        (r / "artifacts/SHA256SUMS").write_text(f"{digest(b'not lk2nd')}  river/lk2nd-forcefastboot/lk2nd-23.1-forcefastboot-msm8953.img\n")
        (bak / "x").write_bytes(b"")
        (bak / "SHA256SUMS").write_text(f"{digest(b'')}  x\n")
        text = SCRIPT.read_text()
        for key, data in files.items():
            text, n = re.subn(rf"^{key}_sum=.*$", f"{key}_sum={digest(data)}", text, flags=re.M)
            assert n == 1
        (K / "charge-stops.sh").write_text(text)
        for f in (*(self.t / "bin" / x for x in ("ssh", "fastboot", "paplay", "spd-say", "systemd-run")), R / "bite-sudo.py", r / "scripts/river-battery-check.sh"):
            f.write_text(FAKE)
            f.chmod(0o755)
        (self.t / "bin/sleep").write_text('#!/bin/sh\nexec /bin/sleep 0.05\n')
        (self.t / "bin/sleep").chmod(0o755)
        (A / "river29-charge-stops.md").write_text(f"# x\n\nApproval: {approval}\nOutcome: pending\n\n" + "\n".join(map(digest, files.values())) + "\n")
        for name, outcome in (("watchdog-bite", one), ("watchdog-cutoff", two), ("charge-reset", three)):
            (A / f"river29-{name}.md").write_text(f"# x\n\nApproval: approved\nOutcome: {outcome}\n")
        (self.t / "release").write_text(TRIAL + "\n")
        (R / ".watchdog-wifi").write_text("192.0.2.1\n")
        self.out = r / OUT
        before = self.phone("regs").stdout
        assert before.count("\n") > 70
        for name, body in (("preflight.ok", "boot-1\n"), ("preflight.txt", before), ("regs-before-boot.txt", before), *((f"passed-{n}", digest(files["mod"]) + "\n") for n in passed)):
            (self.out / name).write_text(body)
        self.env.update(TRIAL=TRIAL, DAILY=DAILY, SETTLE="0", REST="0", BACK_S="4", **env)

    def pc(self, *args, **env):
        r = subprocess.run(["bash", self.repo / "build/river-charge4/charge-stops.sh", *args], capture_output=True, text=True,
                           env={**self.env, **env}, stdin=subprocess.DEVNULL, timeout=240)
        f = self.t / "calls"
        calls = f.read_text() if f.exists() else ""
        f.write_text("")
        return r.returncode, r.stdout + r.stderr, calls

    def held(self):
        return (self.out / "hold").exists()


def test_gate(root):
    n = 0
    ok = ("approved", "passed", "passed", "passed")
    closed = [("pending", *ok[1:]), ("Approved", *ok[1:]), ("not approved", *ok[1:]), ("approvedish", *ok[1:]), ("", "", "", ""),
              ("pending\nApproval: approved", *ok[1:]), ("approved", "pending", "passed", "passed"), ("approved", "passed", "pending", "passed"),
              ("approved", "passed", "INCONCLUSIVE", "passed"), ("approved", "passed", "ABORTED", "passed"), ("approved", "passed", "passed", "pending"),
              ("approved", "passed", "passed", "LEFT ON"), ("approved", "passed\nOutcome: pending", "passed", "passed")]
    for records in closed:
        t = Tree(root, "", *records, passed="0123456")
        for args in (["gate"], ["ready", "0"], *(["go", str(k), "seated"] for k in range(7)), ["go", "0", "1", "2", "3", "4", "seated"]):
            code, text, calls = t.pc(*args, QUIET="1", CONFIRM="yes", FORCE="1")
            assert code and "STOPPED" in text and not calls, (records, args, text, calls)
            n += 1
    for two in ("passed 2026-01-01", "NO CUTOFF, see the record"):
        assert Tree(root, "", "approved", "passed", two, "passed").pc("gate")[0] == 0
    t = Tree(root, passed="01")
    for args, said in ((["go", "0"], "which runs"), (["go", "0", "1"], "seated"), (["go", "3", "seated"], "run 2 comes before run 3"), (["go", "2", "4", "seated"], "run 3 comes before"),
                       (["go", "7", "seated"], "0 to 6"), (["go", "report", "seated"], "0 to 6"), (["go", "0 1", "seated"], "0 to 6"), (["go", "seated"], "which runs")):
        code, text, calls = t.pc(*args)
        assert code and said in text and not calls, (args, text, calls)
        n += 1
    (t.out / "passed-1").write_text("0" * 64 + "\n")                    # passed, but with another module
    code, text, calls = t.pc("go", "2", "seated")
    assert code and "run 1 comes before run 2" in text and not calls
    for where in (t.out / "hold", t.repo / "build/river-charger/charge-reset/hold"):
        where.write_text("test\n")
        code, text, calls = t.pc("go", "0", "seated")
        assert code and "is open" in text and not calls, text
        where.unlink()
    f = t.repo / "devices/river/approvals/river29-charge-stops.md"     # approved, but another build
    good = f.read_text()
    f.write_text(good.replace(good.split()[-1], "0" * 64))
    code, text, calls = t.pc("go", "0", "seated")
    assert code and "does not name" in text and not calls
    f.write_text(good)
    (t.repo / "build/river-charge4/module/qcom_smbx.ko").write_bytes(b"other")
    code, text, calls = t.pc("go", "0", "seated")
    assert code and "not the recorded one" in text and not calls
    return n + 5


def sitting(root):
    """All seven runs in one sitting, then home."""
    t = Tree(root)
    code, text, calls = t.pc("go", *"0123456", "seated")
    assert code == 0 and text.count("PASSED, run") >= 7 and not t.held() and "ALARM" not in text, text
    assert re.findall(r" start \S+ (\w+)", calls) == list("0123456")
    assert calls.index("Unplug the cable now") < calls.index("Plug it back in") < calls.index("done, all 7 passed")
    assert calls.count("Unplug the cable now") == 1 and "pull the cable out" not in calls.lower()
    assert len(list(t.out.glob("passed-*"))) == 7
    code, text, calls = t.pc("home")
    assert code == 0 and "charging off, all settings as before" in text, text
    code, text, calls = t.pc("go", "0", "seated")                       # another boot: no preflight
    assert code and "no preflight in this boot" in text and " start " not in calls, text


def rehearsal(root):
    """Without any approval: boot, preflight, one load without arm, home."""
    t = Tree(root, "", "pending", "pending", "pending", "pending")
    (t.t / "release").write_text(DAILY + "\n")
    code, text, calls = t.pc("rehearse")
    assert code == 0 and "REHEARSAL PASSED" in text and "REHEARSAL OK" in text, text
    assert re.findall(r" start \S+ (\w+)", calls) == ["report"] and "charge-stops-pass" not in calls and not t.held()
    assert not any(x in calls for x in ("paplay", "fastboot flash", "fastboot erase", "set_active"))
    assert calls.count("fastboot boot ") == 2
    assert "river_arm=1" not in (t.t / "dev/kmsg").read_text().replace("(river_arm=1 not given)", "")


def inconclusive(root):
    """The limit is not crossed: the sitting ends, charging is off, nothing is held, and run 2 stays closed."""
    t = Tree(root, "flat")
    code, text, calls = t.pc("go", "0", "1", "2", "seated")
    assert code == 5 and "INCONCLUSIVE" in text and not t.held() and "Stopped at run 1, charging is off" in calls, text
    assert re.findall(r" start \S+ (\w+)", calls) == ["0", "1"] and "ALARM" not in text
    assert t.pc("go", "2", "seated")[0] and (t.out / "passed-0").exists() and not (t.out / "passed-1").exists()


def broken(root):
    """The driver misses its limit. Good registers clear the hold, but the pulses stay closed until a person has looked."""
    t = Tree(root, "deaf", passed="01234")
    code, text, calls = t.pc("go", "5", "seated")
    assert code == 4 and "the driver did not stop" in text and t.held(), text
    code, text, calls = t.pc("home")
    assert code == 0 and not t.held(), text
    code, text, calls = t.pc("go", "5", "seated")
    assert code and "FAILED" in text and "Find the cause" in text and not calls, text


def stuck(root):
    t = Tree(root, "stuck")
    code, text, calls = t.pc("go", "0", "1", "seated")
    assert code == 4 and "ALARM: charging off is not verified" in text and "pull the cable out and leave it out" in calls and t.held(), text
    assert "Plug it back in" not in calls and re.findall(r" start \S+ (\w+)", calls) == ["0"] and "Keep the cable out" in text
    code, text, calls = t.pc("read")                                    # still on: the stop stays
    assert code == 4 and t.held(), text


def settings(root):
    t = Tree(root, "norestore")
    code, text, calls = t.pc("go", "0", "seated")
    assert code == 4 and "SETTINGS DIFFER" in text and t.held() and "Pull the cable out and leave it out" in calls, text


def freeze(root):
    """The phone goes silent during the pulse: the cue comes after 4 s, and the run does not count."""
    t = Tree(root, "freeze")
    code, text, calls = t.pc("go", "0", "seated")
    assert code and "ALARM: no word from the phone during the pulse" in text and t.held() and not (t.out / "passed-0").exists(), text
    code, text, calls = t.pc("read")                                    # on the trial image, all good
    assert code == 0 and not t.held(), text


def reset(root):
    for left in ("", " lefton"):
        t = Tree(root, "reset" + left)
        code, text, calls = t.pc("go", "0", "seated")
        assert code and "ALARM" in text and "Keep the cable out" in text and t.held() and not (t.out / "passed-0").exists(), text


def lost(root):
    t = Tree(root, LOST="1")
    code, text, calls = t.pc("go", "0", "seated")
    assert code and "ALARM" in text and t.held() and "charging cannot be ruled out" in text, text


def refused(root):
    t = Tree(root, REFUSE="1")
    code, text, calls = t.pc("go", "0", "seated")
    assert code and "did not start the run" in text and "ALARM" not in text and not t.held(), text
    t = Tree(root)
    (t.t / "sim.json").write_text((t.t / "sim.json").read_text().replace('"1042": 0', '"1042": 1').replace('"regs": {', '"regs": {"1042": 1, '))
    subprocess.run([sys.executable, "-I", test_phone.SIM, t.t, "sleep", "0"], env=t.env, check=True)
    code, text, calls = t.pc("go", "0", "seated")                       # charging found on: nothing is loaded
    assert code and "ALARM: the charger is on" in text and " start " not in calls and t.held(), text


def killed(root):
    """The PC script is ended during the pulse: it says to pull the cable, and the stop stays open."""
    t = Tree(root, "freeze")
    with open(t.t / "killed", "w") as f:
        p = subprocess.Popen(["bash", t.repo / "build/river-charge4/charge-stops.sh", "go", "0", "seated"], env=t.env,
                             stdin=subprocess.DEVNULL, stdout=f, stderr=f, start_new_session=True)
        for _ in range(1200):
            if (t.t / "frozen").exists():
                break
            time.sleep(0.05)
        time.sleep(0.5)
        os.killpg(p.pid, signal.SIGTERM)
        p.wait(30)
        time.sleep(1)
    said = (t.t / "killed").read_text()
    assert "ALARM: the PC script was stopped" in said and t.held(), said
    for _ in range(600):                                                # the phone's part ends by itself
        if not (t.t / "running").exists():
            break
        time.sleep(0.05)
    assert "unloaded, charge enable 00" in next((t.t / "tmp/river-charge-stops").glob("*/samples")).read_text()


def test_record():
    """The sums in the script are those of the files, and the record names them and is not approved by this kit."""
    sums = dict(re.findall(r"^(mod|phone|img)_sum=(\w+)$", SCRIPT.read_text(), re.M))
    assert sums["phone"] == digest(test_phone.PHONE.read_bytes()), "phone_sum in charge-stops.sh is old"
    if MODULE.exists():
        assert sums["mod"] == digest(MODULE.read_bytes()), "mod_sum in charge-stops.sh is old"
    if RECORD.exists():
        text = RECORD.read_text()
        assert all(s in text for s in sums.values()), "the record names other files"
        assert len(re.findall("^Approval:", text, re.M)) == len(re.findall("^Outcome:", text, re.M)) == 1


def main():
    if not SCRIPT.exists() or not CHECK.exists():
        print("SKIP: build/river-charge4/charge-stops.sh is not in this tree")
        return
    test_record()
    scenes = (sitting, rehearsal, inconclusive, broken, stuck, settings, freeze, reset, lost, refused, killed)
    with tempfile.TemporaryDirectory() as root, ThreadPoolExecutor(5) as pool:
        closed = pool.submit(test_gate, root)
        wrong = []
        for scene, job in [(s, pool.submit(s, root)) for s in scenes] + [(test_gate, closed)]:
            try:
                job.result()
            except AssertionError as error:
                wrong.append(f"{scene.__name__}: {traceback.format_exc()}")
        if wrong:
            raise SystemExit("FAIL\n" + "\n".join(wrong))
        print(f"PASS: charge-stops PC script: {closed.result()} refusals without contact, {len(scenes)} sittings with a made-up phone")


if __name__ == "__main__":
    main()
