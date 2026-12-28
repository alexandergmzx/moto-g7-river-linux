#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The PC script of the 4.37 V charge in a scratch tree, with the real phone script on the made-up phone. No real phone can be reached."""
from concurrent.futures import ThreadPoolExecutor
import importlib.util
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "river-x18-ceiling"))
import test_pc as old  # noqa: E402
spec = importlib.util.spec_from_file_location("phone100", HERE / "test_phone.py")
new = importlib.util.module_from_spec(spec)
spec.loader.exec_module(new)
REPO, KIT = new.old.REPO, new.KIT
FILES = ("charge.sh", "phone.sh", "fast-log.py", "start.py", "qcom_smbx.ko")
ARMED = 'print("rc=0"); print("charge limits: float=" + E.get("SAYS", "4370000") + " uV fast=300000 uA input=500000 uA")'
FAKE = old.FAKE.replace("x18-ceiling.sh", "x18-100.sh").replace('print("rc=0")', ARMED).replace(
    'elif command.endswith("river-charging on"): own.unlink()', 'elif command.endswith("river-charging on"): (S / "ondone").touch(); own.unlink()')
CURRENT = 're.sub("(?m)^1061: ..", f"1061: {value}", registers.read_text())'
assert FAKE.count(ARMED) == FAKE.count(CURRENT) == 1
FAKE = FAKE.replace(CURRENT, 're.sub("(?m)^1070: ..", "1070: " + ("4d" if value == "06" else "3c"), ' + CURRENT + ')')     # the voltage goes with the driver


class Tree(new.Tree):
    def __init__(self, root, faults="", approval="approved 2026-01-01", rehearsal="passed", **env):
        sim = " ".join({w.split("=")[0]: w for w in (new.REAL + faults).split()}.values())
        super().__init__(root, ["dash"], sim, renew=False)
        self.repo = r = self.t / "repo"
        kit, approvals = r / "build/riverX18-100", r / "devices/river/approvals"
        trial, regs = r / "build/river-charger/supervised-trial", r / "tests/river-charger/watchdog-cutoff/river-wdog-cutoff-phone.sh"
        for d in (kit, approvals, trial, r / "build/river-charge-own/state", regs.parent):
            d.mkdir(parents=True)
        for d in ("river-x18-ceiling", "river-x18-100", "river-charger/ceiling"):
            shutil.copytree(REPO / "tests" / d, r / "tests" / d, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy(REPO / "build/river-charger/supervised-trial/check-preflight.py", trial)
        shutil.copy(REPO / "tests/river-charger/watchdog-cutoff/river-wdog-cutoff-phone.sh", regs)
        for f in FILES:
            shutil.copy(KIT / f, kit)
        self.sums = [old.digest(p.read_bytes()) for p in (*(kit / f for f in FILES), r / "tests/river-x18-100/verdict.py", regs,
                     r / "tests/river-x18-ceiling/verdict.py", r / "tests/river-charger/ceiling/analyse_ceiling.py", trial / "check-preflight.py")]
        self.record = approvals / "riverX18-100.md"
        self.record.write_text(f"# x\n\nApproval: {approval}\nRehearsal: {rehearsal}\n\n" + "\n".join(self.sums) + "\n")
        for f in (*(self.t / "bin" / x for x in ("ssh", "paplay", "systemd-inhibit", "sleep")), r / "build/river-charger/bite-sudo.py"):
            old.stub(f, FAKE)
        (self.t / "sys/module/qcom_smbx").mkdir()
        self.out = kit / "state"
        self.env.update({"REGS": str(regs), "KO": "0", "REST_S": "60", "LEASE_S": "300", "EVERY_S": "0", **env})

    def start(self, *args):
        return subprocess.Popen(["bash", self.repo / "build/riverX18-100/charge.sh", *args], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                env=self.env, stdin=subprocess.DEVNULL, preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL))

    def end(self, p):
        text = p.communicate(timeout=400)[0]
        assert not (self.t / "unknown").exists(), (self.t / "unknown").read_text()
        f = self.t / "calls"
        return p.returncode, text, f.read_text() if f.exists() else ""

    def pc(self, *args):
        return self.end(self.start(*args))

    def wait(self, words):
        for _ in range(3000):
            if words in (self.t / "dev/kmsg").read_text():
                return
            time.sleep(0.05)
        raise AssertionError(f"never seen: {words}")

    def own(self):
        return not (self.t / "own-off").exists()


def closed(root):
    """No approval, no rehearsal, a changed file, another kit's stop, an earlier run left open: nothing is done."""
    for approval, rehearsal in (("pending", "passed"), ("approved\nApproval: pending", "passed"), ("approved", "pending")):
        code, text, calls = Tree(root, approval=approval, rehearsal=rehearsal).pc("go")
        assert code == 1 and "does not say" in text and not calls, text
    t = Tree(root)
    assert t.pc("gate")[0] == 0
    good = t.record.read_text()
    for one in t.sums:
        t.record.write_text(good.replace(one, "0" * 64))
        for how in ("go", "rehearse"):
            code, text, calls = t.pc(how)
            assert code == 1 and "does not name" in text and not calls, text
    t.record.write_text(good)
    stop = t.repo / "build/river-charge-own/state/stop"
    stop.write_text("no more\n")
    code, text, calls = t.pc("go")
    assert code == 1 and "ended all charging" in text and not calls, text
    stop.unlink()
    t.out.mkdir(exist_ok=True)
    (t.out / "own-off").write_text("was on\n")
    for how in ("go", "rehearse"):
        code, text, calls = t.pc(how)
        assert code == 1 and "not put back" in text and not calls, text


def rehearsal(root):
    t = Tree(root, approval="pending", rehearsal="pending")
    code, text, calls = t.pc("rehearse")
    assert code == 0 and "REHEARSAL PASSED" in text and "river_float_mv=4370" in calls and "x18-100.sh dry 180" in calls, text
    assert "charging enabled" not in (t.t / "dev/kmsg").read_text() and t.own() and "paplay" not in calls and "buzz" not in calls


def whole(root):
    t = Tree(root)
    code, text, calls = t.pc("go")
    assert code == 0 and "4.37 V CHARGE PROVEN" in text and "settings as before" in text and t.own() and not t.on(), text[-2500:]
    order = [calls.index(x) for x in ("x18-100.sh sensors", "river-charging off", "sitting-on", "insmod /tmp/x18-100.ko", "x18-100.sh run 14400 800", "rmmod", "river-charging on")]
    assert order == sorted(order) and "/usr/lib/modules" not in calls and "paplay" not in calls and "buzz" not in calls, order
    assert not re.search(r"reboot|poweroff|fastboot|mount|> */(usr|etc|var)", calls)
    code, text, calls = t.pc("go")
    assert "x18-100.sh run" in calls     # the kit itself does not count charges: the record's approval does


def not_started(root):
    for faults, env, said in (("v=4.22", {}, "to begin between"), ("v=4.04", {}, "to begin between"), ("", {"NOARM": "1"}, "did not arm"), ("", {"SAYS": "4200000"}, "does not say 4.37 V"),
                              ("", {"LIT": "1"}, "did not go dark"), ("", {"OFFBAD": "1"}, "did not go off"), ("", {"KERNEL": "7.1.3-riverX12"}, "not on")):
        t = Tree(root, faults, **env)
        code, text, calls = t.pc("go")
        assert code == 1 and said in text and "x18-100.sh run" not in calls and not t.on(), (faults, env, text)
    t = Tree(root)
    (t.t / "fault").write_text("x\n")
    assert "a fault of River" in t.pc("go")[1] and t.own()
    t = Tree(root)
    (t.t / "own-off").touch()       # somebody has switched it off: not ours to switch on
    code, text, calls = t.pc("go")
    assert code == 1 and "is not on" in text and not t.own() and "river-charging on" not in calls, text


def early(root):
    """A limit ends it: charging off, driver out, and River's own charging stays off until "back"."""
    t = Tree(root, "burst=100")
    code, text, calls = t.pc("go")
    assert code == 1 and "sensor battery rose" in text and "STAYS OFF" in text and not t.own() and not t.on(), text
    code, text, calls = t.pc("back")
    assert code == 0 and "on again" in text and t.own(), text
    t = Tree(root, "burst=100")         # the phone restarted meanwhile: its /tmp is empty
    assert t.pc("go")[0] == 1
    for f in t.t.rglob("river-regs.sh"):
        if "repo" not in f.relative_to(t.t).parts:
            f.unlink()
    code, text, calls = t.pc("back")
    assert code == 0 and "on again" in text and t.own(), text


def stuck(root):
    t = Tree(root, "stuck deaf", CHARGE_S="100")
    code, text, calls = t.pc("go")
    assert code == 4 and "river-charge-driver out" in calls and not t.own(), text


def silent(root):
    """The phone is not heard any more: no new lease, so it ends by itself."""
    t = Tree(root, LEASE_S="40")
    p = t.start("go")
    t.wait("sample t=100 ")
    (t.t / "dead").touch()
    code, text, calls = t.end(p)
    assert code == 4 and "no word from the phone" in text and not t.own(), text
    assert not t.on() and "ended NO-ANSWER" in (t.t / "dev/kmsg").read_text()


def killed(root):
    for sign in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
        t = Tree(root)
        p = t.start("go")
        t.wait("sample t=100 ")
        p.send_signal(sign)
        code = p.wait(timeout=100)      # not the end of the output: its helpers must not hold anything either
        text = (t.out / "run.log").read_text()
        back = t.pc("back")
        assert back[0] == 0 and "on again" in back[1] and t.own(), back[1]
        p.stdout.close()
        assert code and "charging is off" in text and not t.on() and "STAYS OFF" in text, (sign, text)
    t = Tree(root)      # nothing more can be done here: the phone alone
    p = t.start("go")
    t.wait("sample t=100 ")
    p.kill()
    t.wait("ended NO-ANSWER")
    t.wait("charging off verified")
    p.stdout.close()
    assert not t.on() and not t.own()
    back = t.pc("back")
    assert back[0] == 0 and t.own(), back[1]


def main():
    jobs = [f for f in (closed, rehearsal, whole, not_started, early, stuck, silent, killed) if len(sys.argv) < 2 or f.__name__ in sys.argv]
    bad = []
    with tempfile.TemporaryDirectory(dir="/dev/shm" if os.access("/dev/shm", os.W_OK) else None, ignore_cleanup_errors=True) as root, ThreadPoolExecutor(8) as pool:
        for f, job in [(f, pool.submit(f, root)) for f in jobs]:
            try:
                job.result()
            except Exception as e:
                bad.append(f"{f.__name__}: {type(e).__name__}: {str(e)[-2500:]}")
    print("\n\n".join(bad))
    sys.exit(f"FAILED: {len(bad)} of {len(jobs)}" if bad else print(f"OK: {len(jobs)} groups of tests of the 4.37 V charge's PC side"))


if __name__ == "__main__":
    if not (KIT / "charge.sh").exists():
        sys.exit(print("skipped: the kit is not part of the repository"))
    main()
