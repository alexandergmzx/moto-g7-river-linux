#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The kit for the controller's first run, on a made-up phone. No real phone can be reached: ssh, ping,
the sudo helper, chimes and voice are replaced. The real parts: the PC script, the phone script, the
unchanged program and unit, and, for "check", this PC's own systemd (user manager) with its kill and
watchdog. Run it alone: about a minute, everything in parallel."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import traceback

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path[:0] = [str(HERE.parent), str(HERE)]
from sim import Sim  # noqa: E402
from verdict import judge  # noqa: E402

KIT, FIRST = "build/river-charge-first", "tests/river-charge-controller/first-run"
RECORD = "devices/river/approvals/riverX13-controller.md"
FILES = [f"{KIT}/first-run.sh", f"{FIRST}/river-charge-first-phone.sh", f"{FIRST}/verdict.py",
         *(f"devices/river/fixes/charge/river-charge{x}" for x in (".py", "-off.sh", ".service"))]
DAILY = "7.1.3-riverX12-g91c551eeacd7"
PULL, STAY = "pccue 3 Pull the cable out", "pccue 3 Stopped. Leave the cable in"
ON = "printf '1042: 01' | dd of=\"$S/sys/kernel/debug/regmap/0-02/registers\" bs=1 seek=$((9 * 0x1042)) conv=notrunc 2>/dev/null"
USER_UNITS = Path(os.environ.get("XDG_RUNTIME_DIR", "/nonexistent")) / "systemd/user"

# One program under many names. Paths of the phone (/tmp/...) are moved into the made-up one.
FAKE = r'''#!/usr/bin/env python3
import os, re, subprocess, sys
from pathlib import Path
E = os.environ; S = Path(E["PHONE"]); name = Path(sys.argv[0]).name; a = sys.argv[1:]
def log(x):
    with open(S / "calls", "a") as f: f.write(f"{name} {x}\n")
here = not (S / "no-usb").exists()
def on_phone(command):
    env = {**E, "RIVER_ROOT": str(S)}
    sys.exit(subprocess.run([E["PSH"], *E.get("PSH_ARG", "").split(), "-c", command.replace("/tmp/river-charge-first", f"{S}/tmp/river-charge-first").replace("if=/sys", f"if={S}/sys")], env=env).returncode & 0xff)
if name == "ping": sys.exit(0 if here else 1)
elif name in ("paplay", "spd-say"): log(a[-1])
elif name in ("ssh", "bite-sudo.py"):
    command = a[-1]; log(command)
    if E.get("ON_AT", "-") in command.split():      # charge enable turns on just before this order
        with open(S / "sys/kernel/debug/regmap/0-02/registers", "r+b") as f: f.seek(9 * 0x1042); f.write(b"1042: 01")
    if not here: sys.exit(255)
    if name == "bite-sudo.py" and command.startswith("sh "): command = "exec " + " ".join([E["PSH"], E.get("PSH_ARG", "")]) + command[2:]
    if "/proc/uptime" in command: print(E.get("UP", "1000")); sys.exit()
    on_phone(command)
elif name == "systemd-run":
    log(" ".join(a))
    if "NO_RECORDER" in E: sys.exit()
    f = open(S / "recorder.err", "w")
    p = subprocess.Popen(a[a.index("sh"):], stdin=subprocess.DEVNULL, stdout=f, stderr=f, start_new_session=True)
    (S / "recorder.pid").write_text(str(p.pid))
elif name == "systemctl":      # the real one, as this user, under a name of its own
    U = "river-charge-first"; mine = E["TEST_UNIT"]; log(" ".join(a))
    pid = S / "recorder.pid"
    if a[0] == "stop" and U + "-rec" in a and pid.exists():
        try: os.killpg(int(pid.read_text()), 15)
        except ProcessLookupError: pass
        pid.unlink()
    if "SYSTEMD" not in E: sys.exit()
    if a[0] == "daemon-reload":
        src, dst = S / f"run/systemd/system/{U}.service", Path(E["USER_UNITS"]) / f"{mine}.service"
        if src.exists(): dst.parent.mkdir(parents=True, exist_ok=True); dst.write_text(src.read_text())
        else: dst.unlink(missing_ok=True)
    a = [mine if x == U else x for x in a if x != U + "-rec"]
    sys.exit(subprocess.run(["/usr/bin/systemctl", "--user", *a]).returncode)
'''


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class Tree:
    def __init__(self, shell="dash", change=None, approval="approved 2026-01-01", rehearsal="passed 2026-01-01", **env):
        self.t = Path(tempfile.mkdtemp(prefix="river-first-"))
        self.repo, self.phone = self.t / "repo", self.t / "phone"
        for f in FILES:     # change: (file, old, new), a deliberate mistake
            (self.repo / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(REPO / f, self.repo / f)
        if change:
            f = self.repo / change[0]
            assert change[1] in f.read_text()
            f.write_text(f.read_text().replace(change[1], change[2]))
        script = self.repo / KIT / "first-run.sh"       # the PC's sleep is made up as well
        text, n = re.subn(r"^slept\(\) .*$", 'slept() { cat "$PHONE/pc-slept" 2>/dev/null || echo 0; }', script.read_text(), flags=re.M)
        assert n == 1
        script.write_text(text)
        (self.repo / KIT / "SHA256SUMS").write_text("".join(f"{digest(self.repo / f)}  ../../{f}\n" for f in FILES))
        record = self.repo / RECORD
        record.parent.mkdir(parents=True)
        record.write_text(f"# x\n\nApproval: {approval}\nRehearsal: {rehearsal}\nOutcome: pending\n\n" + (self.repo / KIT / "SHA256SUMS").read_text())
        self.sim = Sim(self.phone)
        self.sim.loaded = False
        self.sim.show()
        shutil.rmtree(self.sim.control.parent.parent)
        for d in ("tmp", f"lib/modules/{DAILY}/kernel", "sys/module"):
            (self.phone / d).mkdir(parents=True)
        self.release = self.phone / "proc/sys/kernel/osrelease"
        self.release.parent.mkdir(parents=True)
        self.release.write_text(DAILY + "\n")
        (self.t / "bin").mkdir()
        for name in ("ssh", "ping", "paplay", "spd-say", "systemd-run", "systemctl"):
            (self.t / "bin" / name).write_text(FAKE)
            (self.t / "bin" / name).chmod(0o755)
        (self.repo / "build/river-charger").mkdir()
        (self.repo / "build/river-charger/bite-sudo.py").write_text(FAKE)
        self.env = {**os.environ, "PATH": f"{self.t}/bin:{os.environ['PATH']}", "PHONE": str(self.phone), "TEST_UNIT": f"river-first-test-{self.t.name[-8:]}",
                    "USER_UNITS": str(USER_UNITS), "PSH": shell.split()[0], "PSH_ARG": " ".join(shell.split()[1:]), **env}
        self.env.pop("RIVER_ROOT", None)

    def pc(self, *args, react=None, **env):
        p = subprocess.Popen(["bash", self.repo / KIT / "first-run.sh", *args], env={**self.env, **env}, text=True,
                             stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        timer = threading.Timer(280, p.kill)
        timer.start()
        out = ""
        for line in p.stdout:
            out += line
            if react and line.startswith("pccue 1"):
                react(line)
        p.wait()
        timer.cancel()
        f = self.phone / "calls"
        calls = f.read_text() if f.exists() else ""
        f.unlink(missing_ok=True)
        return p.returncode, out, calls

    def cable(self, here):
        self.sim.cable, self.sim.host = here, "awake" if here else None
        self.sim.show()
        (self.phone / "no-usb").unlink(missing_ok=True) if here else (self.phone / "no-usb").touch()

    def register(self, value):
        with open(self.phone / "sys/kernel/debug/regmap/0-02/registers", "r+b") as f:
            f.seek(9 * 0x1042)
            f.write(value)

    def nothing_left(self):
        assert not (self.phone / "tmp/river-charge-first").exists() and not (self.phone / "run/river-charge-first").exists()
        assert not list((self.phone / "run/systemd/system").glob("*"))

    def done(self):
        subprocess.run(["/usr/bin/systemctl", "--user", "stop", self.env["TEST_UNIT"]], capture_output=True)
        unit = USER_UNITS / (self.env["TEST_UNIT"] + ".service")
        if unit.exists():
            unit.unlink()
            subprocess.run(["/usr/bin/systemctl", "--user", "daemon-reload"])
        shutil.rmtree(self.t, ignore_errors=True)


def has(text, *words):
    for w in words:
        assert w in text, f"missing {w!r} in:\n{text}"


def never_a_charge(calls):
    for word in ("insmod", "modprobe", "reboot", "river_arm", "river_confirm", "suspend"):
        assert word not in calls, word


def check(shell):
    def test(t):
        rc, out, calls = t.pc("check", SYSTEMD="1")
        assert rc == 0, out + calls
        has(out, "ok hung: ended by systemd, off script, fault", "ok orderly end", "CONTROLLER PASSED", "CHECK PASSED")
        never_a_charge(calls)
        t.nothing_left()
        if shell == "dash":
            print("\n".join(x for x in out.splitlines() if "ok " in x or "after " in x or "PASSED" in x))
    test.shell, test.__name__ = shell, f"check, real systemd, {shell}"
    return test


def broken(name, file, old, new, words):
    def test(t):
        rc, out, _ = t.pc("check", SYSTEMD="1")
        assert rc == 1, out
        has(out, "STOPPED: the controller: FAIL " + words)
        t.nothing_left()
    test.change, test.__name__ = (file, old, new), f"broken: {name}"
    return test


def turns_on(step, before, words):
    """Charge enable turns on during the controller part: the FAIL line and the PC say so."""
    def test(t):
        rc, out, _ = t.pc("check", SYSTEMD="1")
        assert rc == 1, out
        assert re.search(f"^.*STOPPED: the controller: FAIL {words}.*charge enable reads '1042: 01', not 00: PULL THE CABLE$", out, re.M), out
        has(out, PULL)
        t.nothing_left()
    good = f'good "{step}"'
    test.change = (FILES[1], good, f"{ON}; {good}" if before else f"{good}; {ON}")
    test.__name__ = f"charge enable turns on {'before' if before else 'after'}: {step}"
    return test


def leak(t):
    (t.phone / "sys/class/power_supply/qcom-qg/current_now").write_text("290000\n")
    rc, out, calls = t.pc("check")
    assert rc == 1, out
    has(out, "FAILED: more than 50 mA into the battery", PULL)
    assert "controller" not in [x.split()[-1] for x in calls.splitlines()], calls


def sitting_stops(t):
    """Stops of a sitting before any cue: the cable may stay in only after a reading of 00."""
    def case(words, last, **env):
        rc, out, calls = t.pc("cable", "seated", **env)
        assert rc == 1, out
        has(out, words, last)
        assert out.count("pccue") == 1, out
        t.nothing_left()
        return calls
    module = t.phone / "sys/module/qcom_smbx"
    module.mkdir()
    case("a charger module is loaded", STAY)
    t.register(b"1042: 01")
    case("STOPPED: REFUSED", PULL)
    module.rmdir()
    t.release.write_text("7.1.3-riverX13-g5d3b9cbe9efd\n")
    case("STOPPED: REFUSED", PULL)
    t.register(b"1042: 00")
    case("not on 7.1.3-riverX12", STAY)
    t.release.write_text(DAILY + "\n")
    calls = case("STOPPED: REFUSED: charging is not verified off", PULL, ON_AT="record")
    assert "systemd-run" not in calls, calls
    t.register(b"1042: 00")
    (t.phone / "no-usb").touch()
    case("does not answer over USB", PULL)


def recorder_dead(t):
    rc, out, _ = t.pc("cable", "seated", NO_RECORDER="1")
    assert rc == 1 and "pccue 1" not in out, out
    has(out, "STOPPED: REFUSED: the recorder does not write", STAY)
    t.nothing_left()


def on_for_a_moment(t):
    """On after the first cue and off again: only the recording has it."""
    def react(line):
        t.register(b"1042: 01")
        time.sleep(4)
        t.register(b"1042: 00")
    rc, out, _ = t.pc("cable", "seated", react=react, UNPLUG_S="10")
    assert rc == 1, out
    has(out, "STOPPED: the cable did not come out", "charge enable now: '1042: 00'", PULL)
    assert STAY not in out, out


def unreadable_at_the_end(t):
    def react(line):
        t.cable("Unplug" not in line)
        if "Unplug" not in line:
            t.register(b"XXXXXXXX")
    rc, out, _ = t.pc("cable", "seated", react=react)
    assert rc == 1, out
    has(out, "INCONCLUSIVE: a reading failed", PULL)
    assert "Nothing to do" not in out, out


def cable_sitting(t):
    def react(line):
        time.sleep(1)
        t.cable("Unplug" not in line)
    rc, out, calls = t.pc("cable", "seated", react=react)
    assert rc == 0, out + calls
    has(out, "pccue 1 Unplug the cable now", "cable out state=not-attached", "PASSED: cable out and back are seen", "pccue 2 Done")
    has(calls, "systemd-inhibit --what=sleep:idle", "RuntimeMaxSec=430")
    never_a_charge(calls)
    t.nothing_left()


def cable_never_pulled(t):
    rc, out, _ = t.pc("cable", "seated", UNPLUG_S="10")
    assert rc == 1, out
    has(out, "STOPPED: the cable did not come out", STAY)
    t.nothing_left()


def asleep(recognised):
    def test(t):
        def react(line):
            t.sim.host = "asleep" if recognised else "awake"
            t.sim.show()
            (t.phone / "no-usb").touch()
            time.sleep(25)
            (t.phone / "pc-slept").write_text("25\n")
            t.cable(True)
        rc, out, calls = t.pc("asleep", "seated", react=react)
        assert rc == (0 if recognised else 1), out + calls
        has(out, "the PC slept 25 s", "PASSED: a sleeping PC is refused" if recognised else "FAILED: a sleeping PC looks like an awake one")
        never_a_charge(calls)
        t.nothing_left()
    test.__name__ = f"asleep, {'seen' if recognised else 'not seen'} by the phone"
    return test


def refusals(t):
    record, text = t.repo / RECORD, (t.repo / RECORD).read_text()
    for a, b in (("Approval: approved", "Approval: pending"), ("Rehearsal: passed", "Rehearsal: pending"),
                 (digest(t.repo / FILES[3]), "0" * 64), ("Outcome", "Approval: approved\nOutcome")):
        record.write_text(text.replace(a, b))
        rc, out, calls = t.pc("cable", "seated")
        assert rc == 1 and "STOPPED: the record does not" in out and "ssh" not in calls and "bite" not in calls, out + calls
    record.write_text(text)
    for args in ((), ("cable",), ("asleep",), ("check", "seated"), ("wall", "seated")):
        rc, out, calls = t.pc(*args)
        assert rc == 2 and not calls, out
    program = t.repo / FILES[3]
    good = program.read_bytes()
    program.write_bytes(good + b"\n")
    rc, out, calls = t.pc("check")
    assert rc == 1 and "not the recorded one" in out and not calls, out
    program.write_bytes(good)


def phone_refuses(t):
    p, registers = t.phone, t.register
    def case(words, change, undo):
        change()
        rc, out, calls = t.pc("check")
        assert rc == 1, out
        has(out, words)
        assert "controller" not in [x.split()[-1] for x in calls.splitlines()], calls
        never_a_charge(calls)
        t.nothing_left()
        undo()
        assert ("PULL THE CABLE" in out) == (PULL in out) == ("charging is not verified off" in words), out
    case("not on 7.1.3-riverX12", lambda: t.release.write_text("7.1.3-riverX13-g5d3b9cbe9efd\n"), lambda: t.release.write_text(DAILY + "\n"))
    for name in ("qcom_smbx", "river_pmi632_charge_reset"):
        d = p / "sys/module" / name
        case("a charger module is loaded", d.mkdir, d.rmdir)
    d = p / "sys/class/power_supply/pmi632-charger"
    case("there is a charger driver", d.mkdir, d.rmdir)
    f = p / f"lib/modules/{DAILY}/kernel/qcom_smbx.ko.zst"
    case("among the installed modules", f.touch, f.unlink)
    case("charging is not verified off", lambda: registers(b"1042: 01\n"), lambda: registers(b"1042: 00\n"))
    case("charging is not verified off", lambda: registers(b"XXXXXXXXX"), lambda: registers(b"1042: 00\n"))
    v = p / "sys/class/power_supply/qcom-qg/voltage_now"
    was = v.read_text()
    case("below 3.70 V", lambda: v.write_text("3600000\n"), lambda: v.write_text(was))
    def detected(value):
        t.sim.detected = value
        t.sim.show()
    case("would not charge", lambda: detected((0x11, 0x08)), lambda: detected((0x11, 0x01)))


def early_boot(t):
    """No copy before 90 s of uptime."""
    t0 = time.monotonic()
    t.release.write_text("x\n")
    rc, out, _ = t.pc("check", UP="85")
    assert rc == 1 and "waiting" in out and time.monotonic() - t0 >= 5, out


def verdicts(t):
    def line(up, usb="10", ce="00", i="0", d1="11", d2="01", state="configured", s="0", pc="1", port="other"):
        return f"up={up:.1f} v=3900000 i={i} temp=270 1042={ce} 1006=47 1310={usb} 1307={d1} 1308={d2} state={state} suspended={s} pc={pc} port={port}"
    def rows(*parts):
        n, out = 0, []
        for count, change in parts:
            for _ in range(count):
                n += 1
                out.append(line(n, **change))
        return "\n".join(out)
    on, out, dark = {}, dict(usb="00", state="not-attached", s="none", pc="0", i="-250000"), dict(s="1", pc="0")
    for kind, text, slept, status, words in (
            ("port", rows((10, on)), 0, 0, "accepted"),
            ("port", rows((10, dict(d1="10", port="unknown"))), 0, 1, "would not charge"),
            ("port", rows((5, on), (5, dark)), 0, 1, "not accepted all the time"),
            ("port", rows((5, dict(i="290000"))), 0, 1, "PULL THE CABLE"),
            ("port", rows((4, dict(i="290000")), (1, on)), 0, 0, "accepted"),
            ("port", "", 0, 2, "no readings"),
            ("cable", rows((5, on), (15, out), (20, on)), 0, 0, "seen"),
            ("cable", rows((5, on), (4, out), (20, on)), 0, 2, "not seen out"),
            ("cable", rows((5, on), (15, out), (20, dark)), 0, 1, "not accepted again"),
            ("cable", rows((5, on), (15, {**out, "pc": "1"}), (20, on)), 0, 0, "seen"),
            ("cable", rows((5, on), (15, out), (20, dict(ce="01"))), 0, 1, "PULL THE CABLE"),
            ("cable", rows((5, on), (15, out), (20, dict(i="290000"))), 0, 1, "PULL THE CABLE"),
            ("cable", rows((5, on), (15, out), (3, dict(i="290000")), (20, on)), 0, 0, "seen"),
            ("cable", rows((5, on), (15, out), (20, dict(ce="X"))), 0, 2, "a reading failed"),
            ("cable", rows((5, on)) + "\n" + line(60), 0, 2, "gap"),
            ("asleep", rows((5, on), (40, dark), (20, on)), 45, 0, "refused"),
            ("asleep", rows((5, on), (40, out), (20, on)), 45, 0, "no power"),
            ("asleep", rows((65, on)), 45, 1, "looks like an awake one"),
            ("asleep", rows((65, on)), 3, 2, "slept only 3 s")):
        got, shown = judge(kind, text, slept)
        assert got == status and words in shown[-1], (kind, words, got, shown)


TESTS = [check("dash"), check("busybox ash"),      # the long ones first
         broken("slow watchdog", FILES[5], "WatchdogSec=12", "WatchdogSec=60", "STOP: no off script"),
         asleep(True), asleep(False), cable_sitting, unreadable_at_the_end,
         broken("no off script", FILES[5], "ExecStopPost=", "#ExecStopPost=", "KILL: no off script"),
         broken("stop is ignored", FILES[3], 'return "stopped", ', 'pass; "stopped", ', "not stopped"),
         turns_on("status without the controller", True, "status without the controller"),
         turns_on("run: waits without a driver", False, ""),
         leak, sitting_stops, recorder_dead, on_for_a_moment, cable_never_pulled,
         refusals, phone_refuses, early_boot, verdicts]


def run(test):
    t0 = time.monotonic()
    t = Tree(getattr(test, "shell", "dash"), getattr(test, "change", None))
    try:
        test(t)
        return f"ok   {test.__name__} ({time.monotonic() - t0:.0f} s)", True
    except Exception:
        return f"FAIL {test.__name__}\n{traceback.format_exc()}", False
    finally:
        t.done()


if __name__ == "__main__":
    if not (REPO / KIT / "first-run.sh").is_file():
        sys.exit(print("skipped: the kit is not part of the repository"))
    chosen = [x for x in TESTS if len(sys.argv) < 2 or sys.argv[1] in x.__name__]
    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(run, chosen))
    print("\n".join(text for text, _ in results))
    sys.exit(not all(fine for _, fine in results))
