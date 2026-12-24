#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""own.sh in a scratch tree against the made-up phone of fake.py: no phone, restart or sound is real.

Every command whole, what each accident leads to, when own.sh calls alarm.sh and with which reading, and that nothing is contacted before the
record allows it. After every case: no restart with charging on or a charger module loaded (except the
restart test itself), and no copy to the phone before 90 s of uptime.
"""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import time

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_phone  # noqa: E402
import fake  # noqa: E402
import sandbox  # noqa: E402

REPO, KIT = test_phone.REPO, "build/river-charge-own"
RECORD = "devices/river/approvals/riverX13-controller-charge.md"
SUMS = [line.split(maxsplit=1)[1] for line in (REPO / KIT / "SHA256SUMS").read_text().splitlines()]
ORDER = ("rehearse", "reset-cable-in", "chip-timer", "charge")
STUB = """#!/bin/sh
echo "$1 $(cat build/river-charge-own/state/alarm-request)" >> build/river-charge-own/state/asked
rm build/river-charge-own/state/alarm-request
"""     # in the place of alarm.sh, which no test copies or runs
CALL = f"import os, sys\nos.execv(sys.executable, [sys.executable, '-B', {str(HERE / 'fake.py')!r}, 'bite-sudo.py', *sys.argv[1:]])\n"


class Desk(test_phone.Case):
    """The PC next to the made-up phone: the kit's files, big ones replaced by a word, and their sums."""
    accepted = "accepted"

    def __init__(self, sim="", passed=(), rehearsal="passed", speed=40, **env):
        super().__init__(sim, speed=speed, release=fake.DAILY, BOOTS="2")
        shutil.rmtree(self.t)
        self.pc = self.root / "pc"
        for name in SUMS:
            f = self.pc / name
            f.parent.mkdir(parents=True, exist_ok=True)
            if name.endswith("alarm.sh"):
                f.write_text(STUB)
            elif name.endswith("bite-sudo.py"):
                f.write_text(CALL)
            elif (REPO / name).suffix in (".img", ".ko"):
                f.write_text(name)
            else:
                shutil.copy(REPO / name, f)
        check = self.pc / "scripts/river-battery-check.sh"
        check.write_text("#!/bin/sh\necho 'battery: OK (write)'\n")
        backup = self.pc / "backups/river/2026-12-12-fetch-2"
        backup.mkdir(parents=True)
        (backup / "SHA256SUMS").write_text("")
        (backup / "x").write_text("x")
        (backup / "SHA256SUMS").write_text(f"{hashlib.sha256(b'x').hexdigest()}  x\n")
        self.sums = "".join(f"{hashlib.sha256((self.pc / n).read_bytes()).hexdigest()}  {n}\n" for n in SUMS)
        (self.pc / KIT / "SHA256SUMS").write_text(self.sums)
        self.record("approved", rehearsal)
        self.state = self.pc / KIT / "state"
        self.state.mkdir()
        self.kit = hashlib.sha256(self.sums.encode()).hexdigest()
        for name in passed:
            (self.state / f"passed-{name}").write_text(self.kit + "\n")
        self.env.update({"SAFE_S": "14", "SILENT_S": "5", "POLL_S": "5", "BACK_S": "25", "HOME_S": "20", **env})

    def record(self, approval, rehearsal):
        f = self.pc / RECORD
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(f"Approval: {approval} 2026-12-24 by Alexander: x\nRehearsal: {rehearsal}\nNo stop after the restart: {self.accepted} 2026-12-24 by Alexander\n{self.sums}")

    def start(self, *args):
        return subprocess.Popen([self.pc / KIT / "own.sh", *args], env=self.env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

    def finish(self, p, name, limit=170):
        self.out = p.communicate(timeout=limit)[0]
        return p.returncode, (self.state / f"{name}.result").read_text() if (self.state / f"{name}.result").exists() else ""

    def run(self, *args):
        return self.finish(self.start(*args), args[0])

    def text(self, name="run.log"):
        f = self.state / name
        return f.read_text() if f.exists() else ""

    def calls(self):
        f = self.root / "calls"
        return f.read_text() if f.exists() else ""

    def __exit__(self, kind, *rest):
        if kind:
            print(f"--- {self.root}\n{self.out[-3500:] if hasattr(self, 'out') else self.text()[-3000:]}", file=sys.stderr)
        early = (self.root / "sim/early").exists()
        super().__exit__(kind, *rest)
        assert not early, "a copy before 90 s of uptime"


def whole(command, sim, want, code, restarted=None, daily=True, stop=None, alarm=False, silent=None, speed=40, **env):
    """One command from riverX12 and back. restarted: unsafe restarts that are part of the test."""
    before = ORDER[:ORDER.index(command)]
    with Desk(sim, before, "pending" if command == "rehearse" else "passed", speed, **env) as c:
        rc, result = c.run(command)
        assert (rc, want in result) == (code, True), (rc, result)
        assert c.text().rstrip().endswith(f"FINAL {command}: {result.strip()}")
        assert (c.state / f"passed-{command}").exists() == (code == 0)
        assert "NOTE: this PC's sound is off" in c.text()               # no sound service in this namespace
        assert (c.state / "stop").exists() == (code == 4 if stop is None else stop)
        asked = c.text("asked").split()
        assert bool(asked) == alarm == ("ALARM" in result), (asked, result)
        if alarm:                               # once, for this run, with the second of two proofs, after the way out was tried to its end
            path, pid, folder, want_sum = asked
            log, last = c.text(), (c.pc / path).read_text()
            assert path == f"{folder}/alarm-2.txt" and pid.isdigit() and want_sum == hashlib.sha256(last.encode()).hexdigest()
            assert "1042: 01\n" in last and "1310: 10\n" in last and int(re.search(r"current_now (\d+)", last)[1]) > 50000
            assert 0 < log.index("COULD NOT VERIFY CHARGING OFF") < log.index("ALARM: still charging after every way out")
        else:
            assert silent is None or silent in result + c.text(), c.text()[-1500:]
        unsafe = [x for x in (c.root / "sim/unsafe").read_text().splitlines()] if (c.root / "sim/unsafe").exists() else []
        assert unsafe == (restarted or []), unsafe
        if daily:
            assert (c.root / "proc/sys/kernel/osrelease").read_text().strip() == fake.DAILY and c.ask("state") == "False"
        return result.strip()[:170]


def gating():
    """Every refusal comes before the first contact."""
    with Desk(rehearsal="pending") as c:
        def refused(command, word):
            for args in ((command,), ("check", command)):
                rc, _ = c.run(*args)
                assert rc == 1 and word in c.out, (args, c.out)
            assert not c.calls(), c.calls()
        (c.state / "passed-rehearse").write_text(c.kit)
        refused("reset-cable-in", "'Rehearsal: passed'")
        c.record("not approved", "passed")
        refused("rehearse", "'Approval: approved'")
        c.record("approved", "passed")
        for name, word in zip(ORDER[1:], ORDER):
            (c.state / f"passed-{word}").write_text("another kit")
            refused(name, f"'{word}' has not passed with these files")
        (c.state / "passed-rehearse").write_text(c.kit)
        assert c.run("check", "reset-cable-in")[0] == 0
        c.accepted = "pending"
        c.record("approved", "passed")
        refused("reset-cable-in", "'No stop after the restart: accepted'")
        c.accepted = "accepted"
        c.record("approved", "passed")
        (c.state / "stop").write_text("some reason")
        refused("reset-cable-in", "until this is understood: some reason")
        assert c.run("check", "rehearse")[0] == 0
        assert c.run("check", "x")[0] == 2 and c.run("x")[0] == 2
        f = c.pc / SUMS[3]
        f.write_text(f.read_text() + " ")
        refused("rehearse", "not the recorded one")
        c.sums = c.sums.replace(c.sums[:64], hashlib.sha256((c.pc / SUMS[0]).read_bytes()).hexdigest())
        lines = [f"{hashlib.sha256((c.pc / n).read_bytes()).hexdigest()}  {n}\n" for n in SUMS]
        (c.pc / KIT / "SHA256SUMS").write_text("".join(lines))
        refused("rehearse", "does not name the file")
        assert not c.calls()


def until(what, limit=60):
    end = time.monotonic() + limit
    while not what():
        assert time.monotonic() < end, "it did not come"
        time.sleep(0.02)


def safe(sim, when, want, code, ready=lambda c: None, on=False, command="charge", speed=40):
    """kill -9 on the PC script when WHEN is in its log, then 'safe'. Never a sound, and what 'safe' said stays true."""
    with Desk(sim, ORDER[:ORDER.index(command)], speed=speed) as c:
        p = c.start(command)
        until(lambda: when in c.text())
        p.kill()
        p.communicate()
        (c.root / "sim/safe").touch()
        ready(c)
        rc, _ = c.run("safe")
        last = c.out.rstrip().splitlines()[-1]
        assert rc == code and want in last, (rc, last)
        assert not c.text("asked") and "ALARM" not in c.out
        starts = c.log().count("charging on")
        time.sleep(400 / speed)                 # time for a controller that is still there to start
        assert (c.ask("state") == "True") == on
        assert c.log().count("charging on") == starts, "a charge started after 'safe'"
        return last


def fastboot(c):
    subprocess.run([c.root / "bin/reboot", "bootloader"], env=c.env, check=True)
    (c.root / "sim/unsafe").unlink(missing_ok=True)


def guarded():
    """Charging survives the restart and the PC script is killed: the second process on the PC switches it off."""
    with Desk("v=3.95 lefton", ORDER[:1], speed=12) as c:
        p = c.start("reset-cable-in")
        until(lambda: (c.root / "sim/unsafe").exists())
        p.kill()
        p.communicate()
        until(lambda: "FINAL safe: " in c.text(), 50)
        assert "FINAL safe: charging is off" in c.text() and "charge enable was on" in c.text("stop") and not c.text("asked")
        until(lambda: not (c.state / "pulse").exists())
        assert c.ask("state") == "False"


def alarmed():
    """Charging survives the restart and no way out helps: one request for sound, and the second process on the PC goes on until it is off."""
    with Desk("v=3.95 lefton stuck=4 noreboot=3", ORDER[:1]) as c:
        rc, result = c.run("reset-cable-in")
        assert rc == 4 and "ALARM: IT STILL CHARGES" in result and "The PC goes on trying" in result and (c.state / "pulse").exists(), (rc, result)
        until(lambda: "FINAL safe: IT STILL CHARGES" in c.text(), 80)
        assert len(c.text("asked").splitlines()) == 1 and (c.state / "pulse").exists() and "already asked for once" in c.text()
        c.ask("set", "stuck", "0")
        until(lambda: "FINAL safe: charging is off" in c.text(), 80)
        until(lambda: not (c.state / "pulse").exists())
        assert c.ask("state") == "False" and len(c.text("asked").splitlines()) == 1


def orphans():
    """kill -9 on the PC script: its children that still run do not keep 'safe' out."""
    with Desk("v=3.95 nocurrent", ORDER[:1], speed=4) as c:
        p = c.start("reset-cable-in")
        until(lambda: "about 5 s of charging" in c.text(), 100)
        p.kill()
        p.wait()
        assert "kmsg usb 80" in subprocess.run(["ps", "-eo", "args"], capture_output=True, text=True).stdout.replace(str(c.root), "")
        rc, _ = c.run("safe")
        assert rc == 0 and "FINAL safe: charging is off" in c.out, (rc, c.out)


def signalled():
    """The PC script is ended while the phone charges: it switches off, goes home and says so."""
    with Desk("v=4.0", ORDER[:3]) as c:
        p = c.start("charge")
        for _ in range(2500):
            if "charging on, start 1" in c.text():
                break
            time.sleep(0.02)
        assert (c.state / "charge.result").read_text() == f"RUNNING, process {p.pid}\n"
        assert c.start("charge").wait(20) == 5                          # only one at a time
        rc, _ = c.run("safe")
        assert rc == 5 and "FINAL safe: NOT RUN, nothing read" in c.out, (rc, c.out)
        p.send_signal(signal.SIGTERM)
        rc, result = c.finish(p, "charge")
        assert rc != 0 and "the PC script was stopped" in result and "charging is off" in c.text(), (rc, result)
        assert c.ask("state") == "False" and (c.root / "proc/sys/kernel/osrelease").read_text().strip() == fake.DAILY
        return result.strip()


def killed():
    """kill -9 on the PC script, or a PC without power: the phone ends the charge by itself."""
    with Desk("v=4.0", ORDER[:3]) as c:
        p = c.start("charge")
        for _ in range(2500):
            if "charging on, start 1" in c.text():
                break
            time.sleep(0.02)
        p.kill()
        p.communicate()
        for _ in range(600):
            if "session end" in c.log():
                break
            time.sleep(0.03)
        assert "ended PC-SILENT" in c.log() and c.ask("state") == "False"
        assert "RUNNING" in (c.state / "charge.result").read_text()
        rc, _ = c.run("safe")
        assert rc == 0 and "charging is off" in c.out


def watcher_killed():
    """kill -9 on the phone's watcher: the PC notices, says so and allows no more charging."""
    with Desk("v=4.0", ORDER[:3]) as c:
        p = c.start("charge")
        until(lambda: "charging on, start 1" in c.text())
        os.killpg(int((c.root / "sim/pid-river-own-watch").read_text()), signal.SIGKILL)
        rc, result = c.finish(p, "charge", 60)
        assert rc == 4 and "the watcher died (KILLED)" in result and (c.state / "stop").exists(), (rc, result)
        assert c.ask("state") == "False" and (c.root / "proc/sys/kernel/osrelease").read_text().strip() == fake.DAILY
        return result.strip()


def timed(job):
    t = time.monotonic()
    got = job()
    return got, time.monotonic() - t


def cases():
    w = lambda *a, **k: lambda: whole(*a, **k)  # noqa: E731
    left = ["emergency restart, charge enable on"]
    yield "gating", gating
    yield "rehearse", w("rehearse", "v=4.05", "PASSED. rehearsal without charging", 0, speed=20)
    yield "image does not start", w("rehearse", "v=4.05 noimage", "NOT PASSED. STOPPED: image boot", 1)
    yield "image does not start, fastboot twice", w("rehearse", "v=4.05 noimage again", "NOT PASSED. STOPPED: image boot", 1, silent="out of fastboot, try 2")
    yield "image does not start, stays in lk2nd", w("rehearse", "v=4.05 noimage nohome", "CHARGING NOT READ since the phone was in Motorola's fastboot", 4, daily=False)
    yield "reset, left on, nothing helps", alarmed
    yield "PC script killed, children left", orphans
    yield "reset", w("reset-cable-in", "v=3.95", "PASSED. LEFT OFF with the cable in", 0, left, speed=12)
    yield "reset, left on", w("reset-cable-in", "v=3.95 lefton", "FAILED. LEFT ON: 1042 01", 4, left)
    yield "reset, left on, stuck", w("reset-cable-in", "v=3.95 lefton stuck=4", "FAILED. LEFT ON: 1042 01", 4, [*left, "reboot, charge enable on"], daily=False, silent="CHARGING IS NOT RULED OUT: the phone is in Motorola's fastboot")
    yield "reset, no restart, stuck", w("reset-cable-in", "v=3.95 nocurrent stuck=4", "FAILED", 4, ["reboot, charge enable on"], daily=False, silent="no switch-off module for this kernel here")
    yield "reset, no current", w("reset-cable-in", "v=3.95 nocurrent", "NOT PASSED. NO RESULT", 1)
    yield "reset, phone gone", w("reset-cable-in", "v=3.95 gone=3", "NOTHING ON THE PHONE ENDS A CHARGE", 4, left, daily=False, silent="no contact for")
    yield "reset, too full", w("reset-cable-in", "v=4.05", "NOT PASSED. STOPPED: not fit for a start", 1)
    yield "chip", w("chip-timer", "v=4.0", "PASSED. CUTOFF by the chip under the real driver", 0)
    yield "way home stops in fastboot", w("chip-timer", "v=4.0 homefb", "PASSED. CUTOFF by the chip", 0, silent="out of fastboot, try 1")
    yield "way home stays in fastboot", w("chip-timer", "v=4.0 homefb nohome", "CHARGING NOT READ since the phone was in Motorola's fastboot", 4, daily=False)
    yield "chip, no cutoff", w("chip-timer", "v=4.0 nobite", "FAILED. NO CUTOFF", 4)
    yield "charge", w("charge", "v=4.07", "PASSED. the controller started by itself", 0)
    yield "charge, USB dies", w("charge", "v=4.0 nousb=30 warm=90", "NOT PASSED. ENDED: LIMIT battery temperature", 1)
    yield "charge, both links die", w("charge", "v=4.0 netdown=30", "CHARGING OFF NOT VERIFIED", 4, daily=False, silent="no contact for")
    yield "charge, phone crashes", w("charge", "v=4.0 crash=60", "FAILED. THE PHONE RESTARTED BY ITSELF", 4)
    yield "charge, stuck", w("charge", "v=4.0 warm=60 stuck=4 keepmodule", "ALARM: IT STILL CHARGES", 4, daily=False, alarm=True)
    quiet = dict(daily=False, silent="no sound: two readings do not prove")
    yield "charge, stuck, module out", w("charge", "v=4.0 warm=60 stuck=4", "FAILED", 4, ["reboot, charge enable on"], daily=False, silent="ended in Motorola's fastboot")
    yield "charge, stuck, cable out", w("charge", "v=4.0 pull=60 stuck=4 keepmodule", "CHARGING OFF NOT VERIFIED", 4, **quiet)
    yield "charge, stuck, no current", w("charge", "v=4.0 deadcell=60 stuck=4 keepmodule", "CHARGING OFF NOT VERIFIED", 4, **quiet)
    yield "charge, leak at 00", w("charge", "v=4.07 leak keepmodule", "CHARGING OFF NOT VERIFIED", 4, **quiet)
    yield "charge, driver's stop", w("charge", "v=4.0 warm=60 stuck=1", "FAILED. FAILED: 0 to the driver did not switch off", 4, speed=20)
    yield "module stays", w("charge", "v=4.0 warm=60 keepmodule", "the driver does not unload", 4, daily=False)
    yield "settings differ", w("charge", "v=4.0 warm=60 settings", "BUT settings differ after the unload", 4)
    yield "stopped by a signal", signalled
    yield "PC script killed", killed
    yield "watcher killed", watcher_killed
    yield "reset, left on, no way out can run", w("reset-cable-in", "v=3.95 lefton nocopy=3", "CHARGING OFF NOT VERIFIED", 4, left, daily=False, silent="could not be run to its end")
    yield "reset, left on, PC script killed", guarded
    yield "early uptime unreadable", w("reset-cable-in", "v=3.95 noup=3", "PASSED. LEFT OFF", 0, left, speed=12)
    yield "uptime never readable", w("reset-cable-in", "v=3.95 noup=3 ever", "BUT the way home did not end as it should", 4, left, stop=False, silent="nothing copied")
    on = "charging on, start 1"
    yield "safe, way out cannot run", lambda: safe("v=4.0 stuck=4 keepmodule nouname", on, "NOT VERIFIED", 1, on=True)
    yield "safe, only uname fails", lambda: safe("v=4.0 nouname", on, "charging is off", 0)
    yield "safe, before the start", lambda: safe("v=4.0", "session start", "charging is off", 0)
    yield "safe, in fastboot", lambda: safe("v=4.0", "session start", "CHARGING IS NOT RULED OUT: the phone is in Motorola's fastboot", 4, ready=fastboot)


if __name__ == "__main__":
    sandbox.enter()
    todo = [(n, f) for n, f in cases() if len(sys.argv) < 2 or sys.argv[1] in n]
    todo.sort(key=lambda x: x[0] not in ("charge", "reset, phone gone", "charge, both links die"))     # the longest first
    start, failed = time.monotonic(), 0
    with ThreadPoolExecutor(8) as pool:
        for name, job in [(n, pool.submit(timed, f)) for n, f in todo]:
            try:
                got, took = job.result()
                print(f"ok    {took:3.0f} s  {name}{': ' + got if got else ''}")
            except Exception as e:
                failed += 1
                print(f"WRONG {name}: {type(e).__name__}: {e}")
    print(f"{'FAILED' if failed else 'OK'}: {len(todo) - failed} of {len(todo)} cases of the PC script in {time.monotonic() - start:.0f} s")
    sys.exit(bool(failed))
