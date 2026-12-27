#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The PC script of the 4.20 V charge in a scratch tree, with the real phone script on a made-up phone.

No real phone can be reached: ssh, the sudo helper, sound and the window are replaced, and every call to them is recorded.
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import fcntl
import hashlib
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_phone  # noqa: E402
from test_phone import KIT, REPO, stub  # noqa: E402

FAKE = r'''#!/usr/bin/env python3
import hashlib, os, re, signal, subprocess, sys, time
from pathlib import Path
if "SWALLOW" in os.environ: signal.signal(signal.SIGINT, lambda *_: os._exit(0))     # like ssh: takes Ctrl-C and ends normally
E = os.environ; S = Path(E["RIVER_ROOT"]); name = Path(sys.argv[0]).name
command = sys.argv[-1]; host = ""
if name == "ssh":
    at = next(n for n, x in enumerate(sys.argv) if x.startswith("user@"))
    host, command = sys.argv[at][5:], " ".join(sys.argv[at + 1:])
elif name == "bite-sudo.py":
    host = sys.argv[1]
with open(S / "calls", "a") as f:
    f.write(f"{name} {' '.join(sys.argv[1:]) if name == 'sleep' else command}\n")
if "WARMAT" in E and E["WARMAT"] in command: (S / "repo/build/riverX18-ceiling/state/warm").touch()      # the click on "It is warm" comes just now
if "FAILAT" in E and E["FAILAT"] in command and (S / "calls").read_text().count(E["FAILAT"]) == int(E["FAILNO"]): sys.exit(255)     # one lost call
if "SLOWAT" in E and E["SLOWAT"] in command: (S / "slow").touch(); time.sleep(3)
dead, module, control = S / "dead", S / "sys/module/qcom_smbx", S / "sys/class/power_supply/pmi632-charger/device/river_confirm"
own, fault = S / "own-off", S / "fault"
def stop():
    f = S / "pid"
    if f.exists():
        try: os.killpg(int(f.read_text()), signal.SIGTERM)
        except ProcessLookupError: return
        for _ in range(100):
            if not (S / "running").exists(): break
            time.sleep(0.05)
def script(path, *args): return subprocess.run(["dash", path, *args]).returncode
registers = S / "sys/kernel/debug/regmap/0-02/registers"
def current(value): registers.write_text(re.sub("(?m)^1061: ..", f"1061: {value}", registers.read_text()))
def gone(): module.exists() and module.rmdir(); control.unlink(missing_ok=True); current("14")
if name == "sleep":
    time.sleep(0.05)
elif name == "paplay":
    time.sleep(float(E.get("SOUND_S", 0)))
elif name == "systemd-inhibit":
    time.sleep(60)
elif name in ("ssh", "bite-sudo.py") and dead.exists():
    sys.exit(255)
elif name == "ssh":
    if "cat > " in command: print(hashlib.sha256(sys.stdin.buffer.read()).hexdigest())
    elif "boot_id" in command: print((S / "proc/sys/kernel/random/boot_id").read_text().strip())
    elif command == "uname -r": print(E.get("KERNEL", "7.1.3-riverX18"))
    elif command.startswith("sha256sum < /usr/lib/modules"): print(E["KO"] + "  -")
    elif "/proc/uptime" in command: print((S / "proc/uptime").read_text().split(".")[0])
    elif "! -d /sys/module/" in command: sys.exit(int(module.exists()))
    elif "river_confirm" in command: sys.exit(int(not control.exists()))
    elif "ip -4" in command: print("192.0.2.1")
    elif "qcom-qg/$f" in command:
        for f in ("voltage_now", "current_now", "temp"): print(f, (S / "sys/class/power_supply/qcom-qg" / f).read_text().strip())
elif name == "bite-sudo.py":
    if command == "sh /tmp/river-regs.sh regs": sys.exit(script(E["REGS"], "regs"))
    elif command == "sh /tmp/river-regs.sh sitting-check": sys.exit(int("LIT" in E))
    elif "river-regs.sh sitting-o" in command: pass
    elif "/tmp/buzz.py" in command: pass
    elif command == "test ! -e /var/lib/river-charge/fault": sys.exit(int(fault.exists()))
    elif command == "cat /var/lib/river-charge/fault": print(fault.read_text())
    elif "own=off" in command: print("own=off" if own.exists() or (S / "stopped").exists() else "own=on")
    elif command.endswith("river-charging off"): own.touch(); "OFFBAD" in E or gone(); sys.exit(int("OFFBAD" in E))
    elif command.endswith("river-charging on"): own.unlink(); module.mkdir(); print("driver: loaded")
    elif command.endswith("river-charge-driver out"): gone()
    elif "river-regs.sh kmsg-stop" in command: (S / "nostream").touch()
    elif "river-regs.sh kmsg " in command:
        end = time.time() + 100
        with open(S / "dev/kmsg") as f:
            while time.time() < end and not dead.exists() and not (S / "nostream").exists():
                sys.stdout.write(f.read()); sys.stdout.flush(); time.sleep(0.05)
                if "DROPS" in E and time.time() > end - 99: sys.exit(255)     # the link is lost every second
    elif m := re.search(r"sh /tmp/x18-ceiling.sh (lease .*|sensors)", command): sys.exit(script(S / "phone.sh", *m[1].split()))
    elif m := re.search(r"systemd-run .* sh /tmp/x18-ceiling.sh (.*)", command):
        if own.exists() is False: sys.exit(9)
        (S / "running").touch(); (S / "nostream").unlink(missing_ok=True)
        p = subprocess.Popen(["sh", "-c", 'trap : TERM; dash "$0" "$@"; rm -f "$RIVER_ROOT/running"', S / "phone.sh", *m[1].split()],
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        (S / "pid").write_text(str(p.pid))
    elif command.startswith("dd if="): sys.stdout.write((S / "sys/kernel/debug/regmap/0-02/registers").read_text()[0x1042 * 9:][:9])
    elif "insmod" in command:
        if "NOARM" in E: print("rc=1"); sys.exit()
        module.mkdir(); current("06"); control.write_text("charging=0 latched=0 disable_failed=0 \\n"); print("rc=0")
    elif "rmmod" in command:
        stop()
        if "KEEP" not in E: gone()
    elif command.startswith("systemctl stop"): stop()
    elif command == "dmesg": print((S / "dev/kmsg").read_text())
    elif m := re.fullmatch(r"cat /tmp/(\S+)", command): sys.stdout.write((S / "tmp" / m[1]).read_text())
    else: print("UNKNOWN", command); (S / "unknown").write_text(command); sys.exit(9)
'''


WINDOW = r"""
import pathlib, sys, time
log, start, here, warm = map(pathlib.Path, sys.argv[1:])
import os
log.with_name("window.pid").write_text(str(os.getpid()))
time.sleep(1)
if "NOCLICK" in os.environ:
    time.sleep(60)
if "WARMNOW" in os.environ:
    warm.touch()
start.touch()
for _ in range(3000):
    time.sleep(0.1)
    if "\nfeel " in log.read_text() and "WARM" in __import__("os").environ:
        warm.touch()
    if "\npccue 3" in log.read_text() or "\npccue 2" in log.read_text():
        log.with_name("shown").touch()
        break
"""


def digest(data):
    return hashlib.sha256(data).hexdigest()


class Tree(test_phone.Tree):
    def __init__(self, root, faults=test_phone.REAL, approval="approved 2026-01-01", rehearsal="passed", **env):
        super().__init__(root, ["dash"], faults)
        self.repo = r = self.t / "repo"
        kit, approvals, trial = r / "build/riverX18-ceiling", r / "devices/river/approvals", r / "build/river-charger/supervised-trial"
        for d in (kit / "state", approvals, trial, r / "tests/river-charger", r / "build/handson/phone", r / "build/river-charge-own/state"):
            d.mkdir(parents=True)
        for d in ("river-x18-ceiling", "river-charger/ceiling"):
            shutil.copytree(REPO / "tests" / d, r / "tests" / d, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy(REPO / "build/river-charger/supervised-trial/check-preflight.py", trial)
        shutil.copy(REPO / "build/handson/phone/buzz.py", r / "build/handson/phone")
        for f in ("ceiling-phone.sh", "ceiling-log.py", "ceiling.sh"):
            shutil.copy(KIT / f, kit)
        (kit / "window.py").write_text(WINDOW)
        regs = r / "tests/river-charger/watchdog-cutoff/river-wdog-cutoff-phone.sh"
        regs.parent.mkdir()
        shutil.copy(REPO / "tests/river-charger/watchdog-cutoff/river-wdog-cutoff-phone.sh", regs)
        text = (kit / "ceiling.sh").read_text()
        for f, key in (("ceiling-phone.sh", "phone_sum"), ("ceiling-log.py", "fastlog_sum")):      # the kit names its own files
            assert f"\n{key}={digest((KIT / f).read_bytes())}\n" in text, f"{key} in ceiling.sh is old"
        ko = re.search(r"^ko_sum=(\w+)$", text, re.M)[1]
        sums = [ko, *(digest((kit / f).read_bytes()) for f in ("ceiling-phone.sh", "ceiling-log.py", "ceiling.sh", "window.py")),
                digest((r / "tests/river-x18-ceiling/verdict.py").read_bytes())]
        self.record = approvals / "riverX18-ceiling.md"
        self.record.write_text(f"# x\n\nApproval: {approval}\nRehearsal: {rehearsal}\nOutcome: pending\n\n" + "\n".join(sums) + "\n")
        for f in (*(self.t / "bin" / x for x in ("ssh", "paplay", "systemd-inhibit", "sleep")), r / "build/river-charger/bite-sudo.py"):
            stub(f, FAKE)
        # As found: River's own charging on, its driver loaded
        (self.t / "sys/module/qcom_smbx").mkdir()
        self.out = kit / "state"
        self.env.update({"REGS": str(regs), "KO": ko, "SILENCE_S": "15", "MOST_S": "300", "REST_S": "60", "LEASE_S": "2700", **env})

    def start(self, *args, **options):
        return subprocess.Popen(["bash", self.repo / "build/riverX18-ceiling/ceiling.sh", *args], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                env=self.env, stdin=subprocess.DEVNULL, preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL), **options)     # a parallel test run in the background has Ctrl-C switched off

    def pc(self, *args):
        p = self.start(*args)
        text = p.communicate(timeout=250)[0]
        assert not (self.t / "unknown").exists(), (self.t / "unknown").read_text()
        f = self.t / "calls"
        return p.returncode, text, f.read_text() if f.exists() else ""

    def wait(self, words):
        for _ in range(3000):
            if words in (self.t / "dev/kmsg").read_text():
                return
            time.sleep(0.05)
        raise AssertionError(f"never seen: {words}")

    def module(self):
        return (self.t / "sys/module/qcom_smbx").exists()

    def own(self):
        """River's own charging is on again."""
        return not (self.t / "own-off").exists()


def never(calls):
    """Nothing the kit does restarts the phone or writes to its disk."""
    assert not re.search(r"reboot|poweroff|fastboot|mount|/usr/lib/modules/\S+ *<|> */(usr|etc|var)", re.sub("sha256sum < /usr/lib", "", calls)), calls


def closed(root):
    for approval, rehearsal, said in (("pending", "passed", "Approval"), ("not approved", "passed", "Approval"), ("approved\nApproval: pending", "passed", "Approval"),
                                      ("approved", "pending", "Rehearsal"), ("approved", "failed", "Rehearsal")):
        t = Tree(root, approval=approval, rehearsal=rehearsal)
        for args in (["gate"], ["go", "seated"], ["sitting"]):
            code, text, calls = t.pc(*args)
            assert code == 1 and f"does not say '{said}" in text and not calls and t.own(), (approval, args, text)
    t = Tree(root)
    assert t.pc("gate")[0] == 0
    code, text, calls = t.pc("go")
    assert code == 1 and "seated" in text and not calls
    good = t.record.read_text()
    for n in range(-6, 0):
        t.record.write_text(good.replace(good.split()[n], "0" * 64))
        code, text, calls = t.pc("go", "seated")
        assert code == 1 and "does not name" in text and not calls, (n, text)
    t.record.write_text(good)
    stop = t.repo / "build/river-charge-own/state/stop"
    stop.write_text("no more charging\n")
    code, text, calls = t.pc("go", "seated")
    assert code == 1 and "another charging kit has ended all charging" in text and not calls, text
    stop.unlink()
    (t.out / "cable-out").touch()
    code, text, calls = t.pc("go", "seated")
    assert code == 1 and "alarm is still open" in text and not calls
    (t.repo / "build/riverX18-ceiling/ceiling-log.py").write_text("changed")
    assert "not the recorded ones" in t.pc("gate")[1]


def whole(root):
    """The kit's own times: 45 min and 5 min. The hold is proven, everything is back as found."""
    t = Tree(root, ASK_S="0")
    del t.env["MOST_S"], t.env["REST_S"]
    over = threading.Event()        # the person answers all the time: made-up time runs far ahead of the kit's 15 min
    person = threading.Thread(target=lambda: [(t.out / "here").touch() for _ in iter(lambda: over.wait(0.3), True)])
    person.start()
    try:
        code, text, calls = t.pc("go", "seated")
    finally:
        over.set()
        person.join()
    assert code == 0 and "HOLD PROVEN: " in text and "ALARM" not in text and t.own() and not t.on(), text[-3000:]
    assert "limits 2700 s and" in text and "takes at most 45 minutes, then 5 minutes" in text, text
    assert "river_arm=1 river_hw_deadman=1" in calls and "/usr/lib/modules/7.1.3-riverX18/" in calls and "feel " in text, calls[:3000]
    order = [calls.index(x) for x in ("x18-ceiling.sh sensors", "river-charging off", "sitting-on", "insmod", "x18-ceiling.sh run 2700", "rmmod", "river-charging on")]
    assert order == sorted(order), order
    assert re.findall(r"pccue (\d)", text)[-1] == "2" and "settings equal the preflight" in text and "pull the cable out" not in calls
    assert re.search(r"data charging \d+ s   4\.\d{3} V   \d+ mA   battery 27\.\d C   charger 28\.\d C", text), re.findall("data .*", text)[:3]
    never(calls)


def rehearsal(root):
    t = Tree(root, approval="pending", rehearsal="pending", ASK_S="0")
    code, text, calls = t.pc("rehearse")
    assert code == 0 and text.count("REHEARSAL PASSED") >= 2 and "answered" in text and "insmod" in calls and "paplay" not in calls and not re.search(r"buzz.py \d", calls), text
    assert '"first": null' in (t.t / "sim.json").read_text() and "charging enabled" not in (t.t / "dev/kmsg").read_text() and t.own()
    never(calls)


def window(root):
    """sitting: nothing before the Start button; the window's log gets the cues, also when the start is refused."""
    for faults, last in ((test_phone.REAL, "pccue 2 finished"), ("v=4.09", "pccue 3 stopped. Nothing to do"), ("v=4.02", "pccue 3 stopped. Nothing to do")):
        t = Tree(root, faults)
        text = t.pc("sitting")[1]
        cues = re.findall(r"^pccue.*", (t.out / "window.log").read_text(), re.M)
        assert cues[-1].startswith(last) and t.own(), (cues, text)
    t = Tree(root)
    (t.repo / "build/riverX18-ceiling/window.py").write_text("")      # closed at once
    t.record.write_text(t.record.read_text() + digest(b""))
    code, text, calls = t.pc("sitting")
    assert code == 1 and "nothing was done" in text and "bite-sudo" not in calls and t.own(), text


def warm(root):
    """The person clicks "It is warm": the phone stops, the cable is asked for, River's own charging stays off."""
    t = Tree(root, WARM="1", ASK_S="1", MOST_S="2700")
    code, text, calls = t.pc("sitting")
    assert code == 4 and "ALARM: the back of the phone feels warm" in text and "pull the cable out and leave it out" in text and not t.on() and not t.own(), text
    assert calls.index("systemctl stop river-x18-ceiling") < calls.rindex("paplay"), calls[-2000:]
    code, text, calls = t.pc("go", "seated")
    assert code == 1 and "alarm is still open" in text
    code, text, calls = t.pc("back")
    assert code == 0 and "STAYS OFF" in text and not t.own() and not t.module(), text


FAKE_TK = r"""
import sys
class W:
    made = []
    def __init__(self, *a, **k): self.k, self.sub = dict(k), []; W.made.append(self); a and a[0].sub.append(self)
    def config(self, **k): self.k.update(k)
    def winfo_children(self): return list(self.sub)
    def destroy(self): self.gone = True; [m.sub.remove(self) for m in W.made if self in m.sub]
    def after(self, ms, f): self.again = f
    def mainloop(self): sys.modules["__main__"].SCRIPT(self)
    def __getattr__(self, name): return lambda *a, **k: None
Tk = Label = Frame = Button = W
"""
PLAY = r"""
import runpy, sys
from pathlib import Path
log = Path(sys.argv[2])


def SCRIPT(root):
    row = next(w for w in root.sub if not w.k)
    def see(text=""):
        with log.open("a") as f: f.write(text)
        root.again()
        return " | ".join(w.k["text"] for w in root.sub if "text" in w.k), {b.k["text"]: b.k["command"] for b in row.sub}
    exists = lambda n: Path(sys.argv[n]).exists()
    words, b = see()
    assert "Leave the cable in" in words and list(b) == ["Start"], (words, b)
    b["Start"](); words, b = see("part One charge\npccue 1 Charging starts now.\ndata charging 5 s   4.180 V\n")
    assert exists(2) and not exists(4) and "Charging starts now." in words and "4.180 V" in words and list(b) == ["It is warm: stop"], (words, b)
    words, b = see("feel Please put a hand on River's back.\n")
    assert "put a hand" in words and list(b) == ["It is cool, go on", "It is warm: stop"], (words, b)
    b["It is cool, go on"](); words, b = see()
    assert exists(3) and list(b) == ["It is warm: stop"], b
    words, b = see("pccue 1 the charge has ended and charging is off. 5 minutes of measuring follow\n")
    assert not b and "5 minutes of measuring" in words, (words, b)
    see("feel again\n"); words, b = see()
    b["It is warm: stop"](); words, b = see("feel more\npccue 1 something else\npccue 2 finished\n")
    assert exists(4) and "Pull the cable out now" in words and not b, (words, b)
    words, b = see("pccue 3 pull the cable out and leave it out\n")
    assert "Pull the cable out and leave it out" in words
    print("window ok")
script = sys.argv[1]
sys.argv = sys.argv[1:]      # as the window sees it: LOG START HERE WARM
exec(compile(Path(script).read_text(), script, "exec"), globals() | {"__name__": "window"})
"""


def real_window(root):
    """The real window with a stand-in for the graphics library: buttons, files, and an alarm that stays."""
    d = Path(tempfile.mkdtemp(dir=root))
    (d / "tkinter.py").write_text(FAKE_TK)
    (d / "play.py").write_text(PLAY)
    (d / "log").touch()
    r = subprocess.run([sys.executable, d / "play.py", KIT / "window.py", *(d / x for x in ("log", "start", "here", "warm"))], capture_output=True, text=True, timeout=20)
    assert r.returncode == 0 and "window ok" in r.stdout, r.stdout + r.stderr


def warm_before(root):
    """The same click before anything charges, at any moment of the preparation: no charge begins."""
    def one(case):
        env, starts = case
        t = Tree(root, **env)
        code, text, calls = t.pc("sitting")
        assert code == 4 and "pull the cable out and leave it out" in text and (t.out / "cable-out").exists(), (case, text)
        assert ("x18-ceiling.sh run" in calls) == starts and not t.on() and not t.own() and "river-charging on" not in calls, (case, text, calls)
        assert not t.module() or starts, (case, calls)
        assert re.findall("^pccue.*", (t.out / "window.log").read_text(), re.M)[-1].startswith("pccue 3 pull the cable out"), (case, text)
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(one, (({"WARMNOW": "1"}, False), ({"WARMAT": "river-charging off"}, False), ({"WARMAT": "insmod"}, False), ({"WARMAT": "x18-ceiling.sh lease"}, False),
                            ({"WARMAT": "systemd-run"}, True))))


def warm_and_refused(root):
    """Clicked while preparing, and then the preparation ends for another reason: the cable is still the last word."""
    def one(case):
        faults, at, change = case
        t = Tree(root, faults, WARMAT=at)
        change and change(t)
        code, text, calls = t.pc("sitting")
        assert code and "x18-ceiling.sh run" not in calls and not t.on() and not t.own() and (t.out / "cable-out").exists(), (case, text)
        assert re.findall("^pccue.*", (t.out / "window.log").read_text(), re.M)[-1].startswith("pccue 3 pull the cable out"), (case, text)
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(one, (("v=4.02", "sitting-check", None), (test_phone.REAL, "x18-ceiling.sh sensors", lambda t: (t.t / "fault").write_text("x")))))


def stays_off(root):
    """After heat River's own charging stays off, also if the way back stumbles: a lost call, or the script ended just then."""
    def one(case):
        env, sign = case
        t = Tree(root, test_phone.REAL + "burst=100", MOST_S="900", **env)
        p = t.start("sitting", start_new_session=True)
        if sign:
            for _ in range(2400):
                if (t.t / "slow").exists():
                    break
                time.sleep(0.05)
            os.killpg(p.pid, sign)
        text = p.communicate(timeout=200)[0]
        assert "sensor battery rose" in text and not t.on() and not t.own() and "own charging is on again" not in text, (case, text[-2500:])
        assert re.findall("^pccue.*", (t.out / "window.log").read_text(), re.M)[-1].startswith("pccue 3"), (case, text[-2500:])
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(one, (({"FAILAT": "uname -r", "FAILNO": "2"}, None), ({"SLOWAT": "cat /tmp/x18-ceiling.log"}, signal.SIGINT), ({"SLOWAT": "cat /tmp/x18-ceiling.log"}, signal.SIGTERM))))


def ended_between(root):
    """Ended after "charging starts now" and before it does: the window says so, and everything is put back."""
    t = Tree(root, SLOWAT="x18-ceiling.sh lease")
    p = t.start("sitting", start_new_session=True)
    for _ in range(1200):
        if (t.t / "slow").exists():
            break
        time.sleep(0.05)
    os.killpg(p.pid, signal.SIGINT)
    text = p.communicate(timeout=100)[0]
    cues = re.findall("^pccue.*", (t.out / "window.log").read_text(), re.M)
    assert "pccue 1 Charging starts" in "\n".join(cues) and cues[-1].startswith("pccue 3 stopped. Nothing to do") and t.own() and not t.on(), (cues, text)


def lock_free(root):
    """A rehearsal that is ended leaves nothing behind that holds the lock."""
    t = Tree(root, approval="pending", rehearsal="pending", ASK_S="0", DRY_S="900")
    p = t.start("rehearse", start_new_session=True)
    t.wait("sample t=20 ")
    os.killpg(p.pid, signal.SIGINT)
    text = p.communicate(timeout=100)[0]
    assert p.returncode and t.own() and not t.on(), text
    time.sleep(3)
    code, text, calls = t.pc("back")
    assert code == 0 and "nothing to put back" in text, text


def no_hold(root):
    """The voltage goes past the limit: charging off, and River's own charging stays off too."""
    t = Tree(root, test_phone.REAL + "nohold", MOST_S="2700")
    code, text, calls = t.pc("go", "seated")
    assert code == 6 and "NO HOLD" in text and "stopped at the voltage limit" in text and "ALARM" not in text and not t.on() and not t.own() and not t.module(), text


def switches(root):
    """River's own charging: whoever had it on gets it on again, and nobody else."""
    t = Tree(root)      # prepared twice
    assert t.pc("prepare")[0] == 0 and not t.own() and not t.module()
    assert t.pc("prepare")[0] == 0 and not t.own()
    code, text, calls = t.pc("back")
    assert code == 0 and t.own() and t.module(), text
    (t.t / "calls").unlink()        # "back" once more: its own charging has the driver now
    code, text, calls = t.pc("back")
    assert code == 0 and "nothing to put back" in text and t.own() and t.module() and "rmmod" not in calls and "river-charge-driver" not in calls, (text, calls)
    t = Tree(root, approval="pending", rehearsal="pending", ASK_S="0")      # ended for good by "river-charge stop"
    (t.t / "stopped").touch()
    code, text, calls = t.pc("rehearse")
    assert code == 0 and "STAYS OFF" in text and "river-charging on" not in calls, text


def ended_in_alarm(root):
    """The PC script is ended while it raises an alarm: its last word is still the cable."""
    t = Tree(root, SOUND_S="1")
    p = t.start("go", "seated")
    t.wait("sample t=100 ")
    (t.out / "warm").touch()
    for _ in range(400):
        if (t.out / "cable-out").exists():
            break
        time.sleep(0.05)
    p.send_signal(signal.SIGTERM)
    text = p.communicate(timeout=100)[0]
    assert "ended during an alarm" in text and re.findall("^pccue.*", text, re.M)[-1].startswith("pccue 3 pull the cable out") and not t.on() and not t.own(), text


def window_closes(root):
    """Ended before Start: no window with a dead button is left."""
    t = Tree(root, NOCLICK="1")
    p = t.start("sitting")
    pid = t.out / "window.pid"
    for _ in range(200):
        if pid.exists() and pid.read_text():
            break
        time.sleep(0.05)
    p.send_signal(signal.SIGTERM)
    p.communicate(timeout=30)
    time.sleep(0.5)
    calls = (t.t / "calls").read_text() if (t.t / "calls").exists() else ""
    assert not Path(f"/proc/{pid.read_text()}").exists() and t.own() and "bite-sudo" not in calls and "ssh" not in calls, calls


def link_lost(root):
    t = Tree(root, DROPS="1")
    code, text, calls = t.pc("go", "seated")
    assert code == 5 and "TOO SHORT" in text and "ALARM" not in text and t.own(), text
    assert calls.count("kmsg wifi") > 3


def refused(root):
    """Not fit: no charge, and River's own charging is as it was."""
    def one(case):
        faults, env, said, change = case
        t = Tree(root, faults, **env)
        change and change(t)
        code, text, calls = t.pc("go", "seated")
        assert code == 1 and said in text and "x18-ceiling.sh run" not in calls and not t.on(), (said, text)
        assert t.own() or said in ("did not arm", "did not go off"), (said, text)
        if said in ("not on 7", "a fault of", "sensors forbid"):
            assert "river-charging off" not in calls, calls
    cases = (("v=4.09", {}, "too high", None), ("v=4.02", {}, "too low", None), ("v=4.06", {"NOARM": "1"}, "did not arm", None),
             ("v=4.06", {"KERNEL": "7.1.3-riverX15"}, "not on 7", None), ("v=4.06", {"LIT": "1"}, "did not go dark", None), ("v=4.06", {"OFFBAD": "1"}, "did not go off", None),
             ("v=4.06", {"KO": "0" * 64}, "did not arm", None), ("v=4.06", {}, "a fault of", lambda t: (t.t / "fault").write_text("x")),
             ("v=4.06", {}, "sensors forbid", lambda t: (t.t / "sys/class/thermal/thermal_zone1/temp").write_text("40000\n")))
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(one, cases))


def as_found(root):
    """Somebody had switched River's own charging off before: it stays off."""
    t = Tree(root, approval="pending", rehearsal="pending", ASK_S="0")
    (t.t / "own-off").touch()
    (t.t / "sys/module/qcom_smbx").rmdir()
    code, text, calls = t.pc("rehearse")
    assert code == 0 and "STAYS OFF" in text and "river-charging on" not in calls.replace("river-charging off", ""), text


def early(root):
    """Heat ends it; River's own charging stays off until somebody has looked."""
    t = Tree(root, test_phone.REAL + "burst=100", MOST_S="900")
    code, text, calls = t.pc("go", "seated")
    assert code == 1 and "stopped early. Charging is off" in text and "sensor battery rose" in text and not t.module() and "ALARM" not in text and not t.own(), text


def stuck(root):
    t = Tree(root, "v=4.06 stuck deaf jump=100")
    code, text, calls = t.pc("go", "seated")
    assert code == 4 and "ALARM: charging off is not verified" in text and "pull the cable out and leave it out" in text and "river-charge-driver out" in calls, text
    assert (t.out / "cable-out").exists() and "Nothing to do" not in text and not t.own(), text


def rest_alarm(root):
    """An alarm in the rest phase. The phone writes it and the end of the session in the same moment."""
    def one(fault):
        t = Tree(root, test_phone.REAL + fault, REST_S="300")
        code, text, calls = t.pc("go", "seated")
        assert code == 4 and "ALARM: signs of charging after the stop" in text and "pull the cable out and leave it out" in text, (fault, text)
        assert "Nothing to do" not in text and (t.out / "cable-out").exists() and not t.own(), (fault, text)
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(one, ("creep", "leak", "lost=100")))


def silent(root):
    t = Tree(root)
    p = t.start("go", "seated")
    t.wait("sample t=100 ")
    (t.t / "dead").touch()
    text = p.communicate(timeout=100)[0]
    assert p.returncode == 4 and "ALARM: no word from the phone" in text and "pull the cable out" in text and not t.own(), text


def ended(root):
    """The PC script is ended during the charge: the phone is told to stop, and that is read back. Also with the output gone."""
    def one(case):
        sign, gone = case
        t = Tree(root)
        p = t.start("go", "seated")
        t.wait("sample t=100 ")
        if gone:
            p.stdout.close()
        p.send_signal(sign)
        text = "" if gone else p.communicate(timeout=100)[0]
        p.wait(timeout=100)
        text += (t.out / "run.log").read_text()
        assert p.returncode and "the PC script ended; charging is off" in text and not t.on() and not t.own(), text
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(one, ((signal.SIGTERM, False), (signal.SIGHUP, False), (signal.SIGTERM, True))))


def cut_short(root):
    """Ended while preparing, before any charge: River's own charging comes back by itself."""
    t = Tree(root, faults="v=4.06", LIT="1")
    code, text, calls = t.pc("rehearse")
    assert code == 1 and "did not go dark" in text and t.own() and "insmod" not in calls, text


def ended_sitting(root):
    """The terminal closes (HUP, the output is gone) or Ctrl-C during "sitting": every process of it gets the signal.
    The phone is told to stop, and the chimes and the window still say what to do."""
    def one(case):
        sign, dead, args, env = case
        t = Tree(root, MOST_S="2000", **env)
        p = t.start(*args, start_new_session=True)
        t.wait("sample t=100 ")
        if dead:
            (t.t / "dead").touch()
        if sign == signal.SIGHUP:
            p.stdout.close()
        if env.get("ONLY"):
            p.send_signal(sign)     # the script alone, not what it started
        else:
            os.killpg(p.pid, sign)
        for _ in range(2400):
            if (t.out / "shown").exists() or args != ["sitting"]:
                break
            time.sleep(0.05)
        try:
            p.wait(timeout=100)
        except subprocess.TimeoutExpired:
            state = subprocess.run(["ps", "-o", "pid,ppid,stat,etimes,wchan:20,args", "-g", str(p.pid)], capture_output=True, text=True).stdout
            raise AssertionError(f"{case} does not end\n{state}\n{(t.out / 'run.log').read_text()[-900:]}\n{(t.t / 'calls').read_text()[-900:]}")
        time.sleep(1)
        if args != ["sitting"]:
            text = (t.out / "run.log").read_text()
            assert "the PC script ended; charging is off" in text and not t.on() and not t.own(), text
            return
        calls, text = (t.t / "calls").read_text(), (t.out / "window.log").read_text()
        words = "pull the cable out and leave it out" if dead else "stopped. Charging is off. Nothing to do"
        assert (t.out / "shown").exists() and f"\npccue 3 {words}" in text, (text[-2500:], (t.out / "run.log").read_text()[-900:], case)
        assert calls.count("complete.oga") >= 4, (case, calls[-1500:])
        assert dead == (t.out / "cable-out").exists() and (dead or not t.on() and "systemctl stop river-x18-ceiling" in calls), (case, text)
    sitting, go, swallow = ["sitting"], ["go", "seated"], {"SWALLOW": "1"}
    with ThreadPoolExecutor(10) as pool:
        list(pool.map(one, ((signal.SIGHUP, False, sitting, {}), (signal.SIGINT, False, sitting, {}), (signal.SIGINT, True, sitting, {}),
                            (signal.SIGINT, False, sitting, swallow), (signal.SIGINT, False, go, swallow), (signal.SIGHUP, False, go, {}),
                            (signal.SIGTERM, False, sitting, {}), (signal.SIGTERM, False, go, {}), (signal.SIGTERM, False, sitting, {"ONLY": "1"}), (signal.SIGTERM, False, go, {"ONLY": "1"}))))


def keeps_module(root):
    t = Tree(root, KEEP="1")
    (t.t / "own-off").touch()
    code, text, calls = t.pc("back")
    assert code == 1 and "does not unload" in text and "pull the cable out" in text, text
    t = Tree(root)     # charging reads on, driver gone
    (t.t / "own-off").touch()
    f = t.t / "sys/kernel/debug/regmap/0-02/registers"
    f.write_text(f.read_text().replace("1042: 00", "1042: 01"))
    code, text, calls = t.pc("back")
    assert code == 1 and "charging is not ruled out" in text and "river-charging on" not in calls, text


def locked(root):
    """Two runs at once, or another charging kit at work: refused before the phone is touched."""
    t = Tree(root)
    with open(t.repo / "build/river-charge-own/state/lock", "a") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        code, text, calls = t.pc("go", "seated")
    assert code == 1 and "another command holds the phone" in text and not calls, text


def main():
    began = time.monotonic()
    tests = (closed, whole, rehearsal, window, warm, warm_before, warm_and_refused, stays_off, ended_between, lock_free, no_hold, switches, ended_in_alarm, window_closes, real_window, link_lost, refused, as_found, early, stuck, rest_alarm, silent, ended, cut_short, ended_sitting, keeps_module, locked)
    chosen = [f for f in tests if len(sys.argv) < 2 or f.__name__ in sys.argv[1:]]
    bad = []
    with tempfile.TemporaryDirectory(dir="/dev/shm" if os.access("/dev/shm", os.W_OK) else None, ignore_cleanup_errors=True) as root, ThreadPoolExecutor(8) as pool:
        for test, job in [(test, pool.submit(test, root)) for test in chosen]:
            try:
                job.result()
            except Exception as e:
                bad.append(f"{test.__name__}: {type(e).__name__}: {str(e)[-3500:]}")
    print("\n\n".join(bad))
    if bad:
        sys.exit(f"FAILED: {len(bad)} of {len(chosen)}")
    print(f"OK: {len(chosen)} tests of the 4.20 V charge's PC script in {time.monotonic() - began:.0f} s")


if __name__ == "__main__":
    if not (KIT / "ceiling.sh").exists():
        sys.exit(print("skipped: the kit is not part of the repository"))
    main()
