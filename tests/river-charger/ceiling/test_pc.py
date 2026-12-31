#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The PC script of the ceiling charge in a scratch tree, with the real phone script on a made-up phone.

No real phone can be reached: ssh, fastboot, the sudo helper, the battery check, sound, speech and the
question window are replaced, and every call to them is recorded.
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_phone  # noqa: E402
from test_phone import HERE, KIT, REPO, stub  # noqa: E402

TRIAL, DAILY = "7.1.3-riverX13-g5d3b9cbe9efd", "7.1.3-riverX12-g91c551eeacd7"
FAKE = r'''#!/usr/bin/env python3
import hashlib, os, re, signal, subprocess, sys, time
from pathlib import Path
E = os.environ; S = Path(E["RIVER_ROOT"]); name = Path(sys.argv[0]).name
command = sys.argv[-1]; host = ""
if name == "ssh":
    at = next(n for n, x in enumerate(sys.argv) if x.startswith("user@"))
    host, command = sys.argv[at][5:], " ".join(sys.argv[at + 1:])
elif name == "bite-sudo.py":
    host = sys.argv[1]
with open(S / "calls", "a") as f:
    f.write(f"{name} {' '.join(sys.argv[1:]) if name in ('fastboot', 'sleep') else command}\n")
dead, module, control = S / "dead", S / "sys/module/qcom_smbx", S / "sys/class/power_supply/pmi632-charger/device/river_confirm"
def restart(release):
    (S / "release").write_text(release + "\n"); (S / "proc/sys/kernel/random/boot_id").write_text(f"boot-{time.time()}\n")
    (S / "proc/uptime").write_text("30.00 1.00\n")
    sim = S / "sim.json"
    sim.write_text(re.sub(r'"now": [0-9.]+', '"now": 30.0', sim.read_text()))
def stop():
    f = S / "pid"
    if f.exists():
        try: os.killpg(int(f.read_text()), signal.SIGTERM)
        except ProcessLookupError: return
        for _ in range(100):
            if not (S / "running").exists(): break
            time.sleep(0.05)
def script(path, *args): return subprocess.run(["dash", path, *args]).returncode
if name == "sleep":
    time.sleep(0.05)
elif name == "zenity":
    sys.exit(0 if "ANSWER" in E else 1)
elif name == "systemd-inhibit":
    time.sleep(60)
elif name == "fastboot":
    if sys.argv[1] == "boot" and "lk2nd" in command: (S / "fb").write_text("lk2nd")
    elif sys.argv[1] == "boot": (S / "fb").unlink(); dead.unlink(); restart(E["TRIAL"])
    if sys.argv[1] == "getvar":
        if not (S / "fb").exists(): sys.exit(1)
        print("product: " + {"lk2nd": "lk2nd-msm8953"}.get((S / "fb").read_text(), "river"))
elif name in ("ssh", "bite-sudo.py") and dead.exists():
    sys.exit(255)
elif name == "ssh":
    if "cat > " in command: print(hashlib.sha256(sys.stdin.buffer.read()).hexdigest())
    elif "boot_id" in command: print((S / "proc/sys/kernel/random/boot_id").read_text().strip())
    elif command == "uname -r": print((S / "release").read_text().strip())
    elif "/proc/uptime" in command: print((S / "proc/uptime").read_text().split(".")[0])
    elif "! -d /sys/module/" in command: sys.exit(int(any((S / "sys/module" / x).exists() for x in re.findall(r"! -d /sys/module/(\w+)", command))))
    elif "river_confirm" in command: sys.exit(int(not control.exists()))
    elif "ip -4" in command: print("192.0.2.1")
elif name == "bite-sudo.py":
    if command == "sh /tmp/river-regs.sh regs": sys.exit(script(E["REGS"], "regs"))
    elif "river-regs.sh kmsg-stop" in command: (S / "nostream").touch()
    elif "river-regs.sh kmsg " in command:
        end = time.time() + 60
        with open(S / "dev/kmsg") as f:
            while time.time() < end and not dead.exists() and not (S / "nostream").exists():
                sys.stdout.write(f.read()); sys.stdout.flush(); time.sleep(0.05)
                if "DROPS" in E and time.time() > end - 59: sys.exit(255)     # the link is lost every second
    elif m := re.search(r"sh /tmp/x13-ceiling.sh (lease .*)", command): sys.exit(script(S / "phone.sh", *m[1].split()))
    elif m := re.search(r"systemd-run .* sh /tmp/x13-ceiling.sh (.*)", command):
        (S / "running").touch(); (S / "nostream").unlink(missing_ok=True)
        p = subprocess.Popen(["sh", "-c", 'trap : TERM; dash "$0" "$@"; rm -f "$RIVER_ROOT/running"', S / "phone.sh", *m[1].split()],
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        (S / "pid").write_text(str(p.pid))
    elif command.startswith("dd if="): sys.stdout.write((S / "sys/kernel/debug/regmap/0-02/registers").read_text()[0x1042 * 9:][:9])
    elif "insmod" in command:
        if "NOARM" in E: print("rc=1"); sys.exit()
        module.mkdir(); control.write_text(""); print("rc=0")
    elif "rmmod" in command:
        stop()
        if "KEEP" not in E and module.exists(): module.rmdir(); control.unlink(missing_ok=True)
    elif command.startswith("systemctl stop"): stop()
    elif command == "reboot bootloader": dead.touch(); (S / "fb").write_text("moto")
    elif command == "reboot": restart(E["DAILY"])
    elif command == "dmesg": print((S / "dev/kmsg").read_text())
    elif m := re.fullmatch(r"cat /tmp/(\S+)", command): sys.stdout.write((S / "tmp" / m[1]).read_text())
    else: sys.exit(9)
'''


WINDOW = r"""
import pathlib, sys, time
log, start = map(pathlib.Path, sys.argv[1:])
time.sleep(1)
start.touch()
for _ in range(600):
    time.sleep(0.1)
    if "\npccue 3" in log.read_text() or "\npccue 2" in log.read_text():
        log.with_name("shown").touch()
        break
"""


def digest(data):
    return hashlib.sha256(data).hexdigest()


class Tree(test_phone.Tree):
    def __init__(self, root, faults="", approval="approved 2026-01-01", rehearsal="passed", booted=True, **env):
        super().__init__(root, ["dash"], faults)
        self.repo = r = self.t / "repo"
        kit, approvals = r / "build/riverX13-ceiling", r / "devices/river/approvals"
        lk, bak, trial = r / "artifacts/river/lk2nd-forcefastboot", r / "backups/river/2026-12-12-fetch-2", r / "build/river-charger/supervised-trial"
        image = r / f"build/riverX13/out3/accept/ramboot-{TRIAL}.img"
        module = r / f"build/riverX13/out3/modstage/lib/modules/{TRIAL}/kernel/drivers/power/supply/qcom_smbx.ko"
        for d in (kit / "ceiling", approvals, lk, bak, trial, image.parent, module.parent, r / "scripts", r / "tests/river-charger"):
            d.mkdir(parents=True)
        shutil.copytree(HERE, r / "tests/river-charger/ceiling", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy(REPO / "build/river-charger/supervised-trial/check-preflight.py", trial)
        for f in ("ceiling-phone.sh", "ceiling-log.py"):
            shutil.copy(KIT / f, kit)
        regs = r / "tests/river-charger/watchdog-cutoff/river-wdog-cutoff-phone.sh"
        regs.parent.mkdir()
        shutil.copy(REPO / "tests/river-charger/watchdog-cutoff/river-wdog-cutoff-phone.sh", regs)
        image.write_bytes(b"not an image")
        module.write_bytes(b"not a module")
        (lk / "lk2nd-23.1-forcefastboot-msm8953.img").write_bytes(b"not lk2nd")
        (r / "artifacts/SHA256SUMS").write_text(f"{digest(b'not lk2nd')}  river/lk2nd-forcefastboot/lk2nd-23.1-forcefastboot-msm8953.img\n")
        (bak / "x").write_bytes(b"")
        (bak / "SHA256SUMS").write_text(f"{digest(b'')}  x\n")
        text = (KIT / "ceiling.sh").read_text()
        for f, key in (("ceiling-phone.sh", "phone_sum"), ("ceiling-log.py", "fastlog_sum")):      # the kit names its own files
            assert f"\n{key}={digest((KIT / f).read_bytes())}\n" in text, f"{key} in ceiling.sh is old"
        sums = []
        for key, data in (("img_sum", b"not an image"), ("ko_sum", b"not a module")):
            text, n = re.subn(rf"^{key}=.*$", f"{key}={digest(data)}", text, flags=re.M)
            assert n == 1
            sums.append(digest(data))
        (kit / "ceiling.sh").write_text(text)
        sums += re.findall(r"^(?:phone|fastlog)_sum=(\w+)$", text, re.M)
        self.record = approvals / "riverX13-ceiling.md"
        self.record.write_text(f"# x\n\nApproval: {approval}\nRehearsal: {rehearsal}\nOutcome: pending\n\n" + "\n".join(sums) + "\n")
        for f in (*(self.t / "bin" / x for x in ("ssh", "fastboot", "paplay", "spd-say", "zenity", "systemd-inhibit", "sleep")),
                  r / "build/river-charger/bite-sudo.py", r / "scripts/river-battery-check.sh"):
            stub(f, FAKE)
        (self.t / "sys/class/power_supply/pmi632-charger/device/river_confirm").unlink()
        (self.t / "release").write_text((TRIAL if booted else DAILY) + "\n")
        self.out = kit / "ceiling"
        self.env.update(TRIAL=TRIAL, DAILY=DAILY, REGS=str(regs), SILENCE_S="8", **{"MOST_S": "99999", "REST_S": "1800", **env})
        if booted:
            before = subprocess.run(["dash", regs, "regs"], env=self.env, capture_output=True, text=True, check=True).stdout
            for name, body in (("prepared.boot", "boot-1\n"), ("preflight.txt", before), ("wifi", "192.0.2.1\n")):
                (self.out / name).write_text(body)

    def window(self):
        """A window that clicks Start after 1 s and closes when it has shown a stop."""
        tool = self.repo / "build/handson/steps34"
        tool.mkdir(parents=True)
        (tool / "window.py").write_text(WINDOW)
        return self.out / "window.log"

    def start(self, *args, **options):
        return subprocess.Popen(["bash", self.repo / "build/riverX13-ceiling/ceiling.sh", *args], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                env=self.env, stdin=subprocess.DEVNULL, **options)

    def pc(self, *args):
        p = self.start(*args)
        text = p.communicate(timeout=100)[0]
        f = self.t / "calls"
        return p.returncode, text, f.read_text() if f.exists() else ""

    def wait(self, words):
        for _ in range(600):
            if words in (self.t / "dev/kmsg").read_text():
                return
            time.sleep(0.05)
        raise AssertionError(f"never seen: {words}")

    def module(self):
        return (self.t / "sys/module/qcom_smbx").exists()


def no_restart(calls):
    return not re.search(r"^bite-sudo.py reboot", calls, re.M)


def closed(root):
    for approval, rehearsal, said in (("pending", "passed", "Approval"), ("not approved", "passed", "Approval"), ("approved\nApproval: pending", "passed", "Approval"),
                                      ("approved", "pending", "Rehearsal"), ("approved", "failed", "Rehearsal")):
        t = Tree(root, approval=approval, rehearsal=rehearsal)
        for args in (["gate"], ["go", "seated"], ["sitting"]):
            code, text, calls = t.pc(*args)
            assert code == 1 and f"does not say '{said}" in text and not calls, (approval, args, text)
    t = Tree(root)
    assert t.pc("gate")[0] == 0
    code, text, calls = t.pc("go")
    assert code == 1 and "seated" in text and not calls
    good = t.record.read_text()
    t.record.write_text(good.replace(good.split()[-1], "0" * 64))
    code, text, calls = t.pc("go", "seated")
    assert code == 1 and "does not name" in text and not calls
    t.record.write_text(good)
    (t.out / "cable-out").touch()
    for args in (["go", "seated"], ["prepare"]):
        code, text, calls = t.pc(*args)
        assert code == 1 and "alarm is still open" in text and not calls
    (t.repo / "build/riverX13-ceiling/ceiling-log.py").write_text("changed")
    assert "not the recorded ones" in t.pc("gate")[1]


def whole(root):
    t = Tree(root, ASK_S="1", ANSWER="1")
    code, text, calls = t.pc("go", "seated")
    assert code == 0 and "PASSED: ceiling held" in text and "ALARM" not in text and not t.module() and not t.on(), text
    assert "answered: somebody is at the phone" in text and "zenity" in calls, text
    assert "insmod /tmp/qcom_smbx.ko river_arm=1 river_hw_deadman=1" in calls and "limits 7870 s and 423 mAh" in text, text
    assert calls.index("rmmod") < calls.index("bite-sudo.py reboot") and "settings equal the preflight" in text and "riverX12: charge enable 00, rest 4.1" in text, text
    assert "takes at most 131 minutes, then 30 minutes" in calls, calls      # 7870 s, the limit, not the estimate
    assert "river-battery-check" not in calls and "finished. Charging is off, everything as expected" in calls
    assert re.findall(r"pccue (\d)", text)[-1] == "2" and "pull the cable out" not in calls


def window(root):
    """sitting: nothing before the Start button; the window's log gets the cues, also when the start is refused."""
    for faults, last in (("", "pccue 2 finished"), ("v=4.07", "pccue 3 stopped before the charge began")):
        t = Tree(root, faults)
        log = t.window()
        text = t.pc("sitting")[1]
        cues = re.findall(r"^pccue.*", log.read_text(), re.M)
        assert cues[-1].startswith(last), (cues, text)


def link_lost(root):
    t = Tree(root, DROPS="1")
    code, text, calls = t.pc("go", "seated")
    assert code == 0 and "PASSED" in text and "ALARM" not in text, text
    assert calls.count("kmsg wifi") > 3


def boot(root):
    """prepare: 90 s of uptime before the first copy, on both kernels; no copy before."""
    t = Tree(root, booted=False)
    code, text, calls = t.pc("prepare")
    assert code == 0 and "PREPARED" in text, text + calls
    after = calls[calls.rindex("fastboot boot"):]
    assert "sleep 60" in after and after.index("sleep 60") < after.index("cat > "), after
    assert calls.index("river-battery-check") < calls.index("reboot bootloader") and "river-battery-check" not in after
    assert "insmod" not in calls and len(re.findall("cat > ", after)) == 4


def not_restarted(root):
    """prepare on riverX12: no restart with a charger module loaded, or while a reading does not rule charging out."""
    for name in ("qcom_smbx", "river_pmi632_wdog_cutoff", "river_pmi632_charge_reset"):
        t = Tree(root, booted=False)
        (t.t / "sys/module" / name).mkdir()
        code, text, calls = t.pc("prepare")
        assert code == 1 and "a charger module is loaded" in text and "reboot" not in calls and "fastboot" not in calls, (name, text)
    registers, current = "sys/kernel/debug/regmap/0-02/registers", "sys/class/power_supply/qcom-qg/current_now"
    for name, old, new in ((registers, "1042: 00", "1042: 01"), (registers, "1006: 47", "1006: 43"), (registers, "1042: 00", "1042: XX"), (current, None, "60000\n")):
        t = Tree(root, booted=False)
        f = t.t / name
        body = f.read_text()
        assert old is None or old in body, old
        f.write_text(new if old is None else body.replace(old, new))
        code, text, calls = t.pc("prepare")
        assert code == 1 and "charging is not ruled out: not restarted" in text and "reboot" not in calls and "fastboot" not in calls, (new, text)


def rehearsal(root):
    t = Tree(root, booted=False, approval="pending", rehearsal="pending", LEASE_S="2700", ASK_S="0")      # simulated time runs faster than the PC
    code, text, calls = t.pc("rehearse")
    assert code == 0 and text.count("REHEARSAL PASSED") >= 2 and "answered" in text and "insmod" not in calls and "paplay" not in calls, text
    assert '"first": null' in (t.t / "sim.json").read_text()


def refused(root):
    for faults, said in (("v=4.07", "too high"), ("v=3.79", "too low")):
        t = Tree(root, faults)
        code, text, calls = t.pc("go", "seated")
        assert code == 1 and said in text and "insmod" not in calls, text
    t = Tree(root)
    (t.t / "proc/sys/kernel/random/boot_id").write_text("boot-2\n")
    code, text, calls = t.pc("go", "seated")
    assert code == 1 and "not the prepared boot" in text and "insmod" not in calls, text
    t = Tree(root, NOARM="1")
    code, text, calls = t.pc("go", "seated")
    assert code == 1 and "did not arm" in text and "x13-ceiling.sh run" not in calls and "back" not in t.t.name, text


def one_hour(root):
    """The kit's own times are 45 min of charging and 5 min of rest. Their end is planned, not an alarm."""
    t = Tree(root)
    del t.env["MOST_S"], t.env["REST_S"]
    code, text, calls = t.pc("go", "seated")
    assert code == 5 and "limits 2700 s and" in text and re.search(r"x13-ceiling.sh run 2700 \d+ 300 ", calls), (text, calls[-3000:])
    assert "takes at most 45 minutes, then 5 minutes" in calls and "5 minutes of measuring follow" in calls, calls
    t = Tree(root, MOST_S="300", REST_S="300")
    code, text, calls = t.pc("go", "seated")
    assert code == 5 and "TIME UP, ceiling reached: ended as planned" in text and "ALARM" not in text, text
    assert "finished. Charging is off" in calls and "stopped early" not in calls and not t.module() and not t.on(), text


def early(root):
    t = Tree(root, "hot=100")
    code, text, calls = t.pc("go", "seated")
    assert code == 1 and "stopped early. Charging is off" in calls and "battery temperature" in text and not t.module() and "ALARM" not in text, text


def stuck(root):
    t = Tree(root, "stuck deaf hot=100")
    code, text, calls = t.pc("go", "seated")
    assert code == 4 and "ALARM: charging off is not verified" in text and "pull the cable out and leave it out" in calls, text
    assert no_restart(calls) and (t.out / "cable-out").exists() and "Nothing to do" not in calls, text
    code, text, calls = t.pc("go", "seated")
    assert code == 1 and "alarm is still open" in text


def rest_alarm(root):
    """An alarm in the rest phase. The phone writes it and the end of the session in the same moment."""
    def one(fault):
        t = Tree(root, fault)
        code, text, calls = t.pc("go", "seated")
        assert code == 4 and "ALARM: signs of charging after the stop" in text and "pull the cable out and leave it out" in calls, (fault, text)
        assert no_restart(calls) and "rmmod" not in calls and "Nothing to do" not in text and (t.out / "cable-out").exists(), (fault, text)
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(one, ("creep", "leak", "lost=100")))


def silent(root):
    t = Tree(root)
    p = t.start("go", "seated")
    t.wait("sample t=100 ")
    (t.t / "dead").touch()
    text = p.communicate(timeout=60)[0]
    calls = (t.t / "calls").read_text()
    assert p.returncode == 4 and "ALARM: no word from the phone" in text and "pull the cable out" in calls and no_restart(calls), text


def ended(root):
    """The PC script is ended during the charge: the phone is told to stop, and that is read back. Also with the output gone."""
    for sign, gone in ((signal.SIGTERM, False), (signal.SIGHUP, False), (signal.SIGTERM, True)):
        t = Tree(root)
        p = t.start("go", "seated")
        t.wait("sample t=100 ")
        if gone:
            p.stdout.close()
        p.send_signal(sign)
        text = "" if gone else p.communicate(timeout=60)[0]
        p.wait(timeout=60)
        text += (t.out / "run.log").read_text()
        calls = (t.t / "calls").read_text()
        assert p.returncode and "the PC script ended; charging is off" in text and "spd-say stopped. Charging is off" in calls and not t.on() and no_restart(calls), text


def ended_sitting(root):
    """The terminal closes (HUP, the output is gone) or Ctrl-C during "sitting": every process of it gets the signal.
    The phone is told to stop, and sound, voice and the window still say what to do."""
    def one(case):
        sign, dead = case
        t = Tree(root)
        log = t.window()
        p = t.start("sitting", start_new_session=True)
        t.wait("sample t=100 ")
        if dead:
            (t.t / "dead").touch()
        if sign == signal.SIGHUP:
            p.stdout.close()
        os.killpg(p.pid, sign)
        for _ in range(600):
            if (t.out / "shown").exists() and re.search(r"^spd-say (stopped|pull)", (t.t / "calls").read_text(), re.M):      # the voice comes last
                break
            time.sleep(0.05)
        p.wait(timeout=60)
        calls, text = (t.t / "calls").read_text(), log.read_text()
        words = "pull the cable out and leave it out" if dead else "stopped. Charging is off. Nothing to do"
        assert (t.out / "shown").exists() and f"\npccue 3 {words}" in text, (case, text)
        assert calls.count("complete.oga") >= 4 and words in calls and no_restart(calls), (case, calls[-1500:])
        assert dead == (t.out / "cable-out").exists() and (dead or not t.on() and "systemctl stop river-x13-ceiling" in calls), (case, text)
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(one, ((signal.SIGHUP, False), (signal.SIGINT, False), (signal.SIGINT, True))))


def keeps_module(root):
    t = Tree(root, KEEP="1")
    (t.t / "sys/module/qcom_smbx").mkdir()
    code, text, calls = t.pc("back")
    assert code == 1 and "still loaded" in text and no_restart(calls), text
    t = Tree(root)     # charging reads on, driver gone
    f = t.t / "sys/kernel/debug/regmap/0-02/registers"
    f.write_text(f.read_text().replace("1042: 00", "1042: 01"))
    code, text, calls = t.pc("back")
    assert code == 1 and "charging is not ruled out" in text and no_restart(calls), text


def main():
    began = time.monotonic()
    tests = (closed, whole, one_hour, window, link_lost, boot, not_restarted, rehearsal, refused, early, stuck, rest_alarm, silent, ended, ended_sitting,
             keeps_module)
    bad = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as root, ThreadPoolExecutor(8) as pool:
        for test, job in [(test, pool.submit(test, root)) for test in tests]:
            try:
                job.result()
            except Exception as e:
                bad.append(f"{test.__name__}: {type(e).__name__}: {str(e)[-3500:]}")
    print("\n\n".join(bad))
    if bad:
        sys.exit(f"FAILED: {len(bad)} of {len(tests)}")
    print(f"OK: {len(tests)} tests of the ceiling charge's PC script in {time.monotonic() - began:.0f} s")


if __name__ == "__main__":
    if not KIT.is_dir():
        sys.exit(print("skipped: the kit is not part of the repository"))
    main()
