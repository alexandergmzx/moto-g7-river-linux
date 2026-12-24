#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""own-phone.sh and own_verdict.py against a made-up phone (fake.py), with the unchanged river-charge.py.

Each way a session can end, each step of the way out, and who switches off when a part dies.
"""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(HERE))
os.environ.setdefault("RIVER_ROOT", "/nonexistent")
import fake  # noqa: E402
import sandbox  # noqa: E402

FILES = [HERE / "own-phone.sh", REPO / "build/riverX13-ceiling/ceiling-log.py",
         *(REPO / "devices/river/fixes/charge" / n for n in ("river-charge.py", "river-charge-off.sh", "river-charge.service"))]
SHM = "/dev/shm" if os.path.isdir("/dev/shm") else None      # a busy disk would stall every made-up phone at once
SHELLS = ("dash", "busybox ash")


class Case:
    def __init__(self, sim="", psh="dash", speed=25, release=fake.TRIAL, rest=None, **env):
        sandbox.check()
        self.root = Path(tempfile.mkdtemp(prefix="own-", dir=SHM))
        fake.tree(self.root)
        self.t = self.root / "tmp/river-own"
        self.t.mkdir()
        for f in FILES:
            shutil.copy(f, self.t)
        for name in ("qcom_smbx.ko", "qcom_smbx-hold.ko", "river_pmi632_off.ko"):
            (self.t / name).write_text("for riverX13")
        if rest:
            f = self.t / "own-phone.sh"
            text = f.read_text()
            assert "REST=1800" in text
            f.write_text(text.replace("REST=1800", f"REST={rest}"))
        self.env = {**os.environ, "RIVER_ROOT": str(self.root), "SPEED": str(speed), "SIM": sim, "PSH": psh, "RELEASE": release, **env,
                    "PATH": f"{self.root}/bin:/usr/bin:/bin"}
        self.speed, self.seen = speed, ""
        self.sim = subprocess.Popen([sys.executable, "-B", HERE / "fake.py", "sim", self.root], env=self.env)
        for _ in range(500):
            if (self.root / "sim/s").exists() and (self.root / "proc/uptime").exists():
                break
            time.sleep(0.02)

    def __enter__(self):
        return self

    def __exit__(self, kind, *_):
        sandbox.end(self.root)                  # before the folder with the made-up commands goes away
        self.sim.wait(20)
        if kind:
            print(f"--- {self.root}\n{self.log()[-2500:]}", file=sys.stderr)
            for f in self.root.glob("sim/*.out"):
                print(f"{f.name}: {f.read_text()[-600:]}", file=sys.stderr)
        assert not (self.root / "sim/error").exists(), (self.root / "sim/error").read_text()
        assert not (self.root / "sound").exists(), "a sound tool was called"
        assert not (self.root / "sim/watchdog").exists(), "systemd's watchdog ended the watcher"
        if not kind:
            shutil.rmtree(self.root)

    def do(self, *args):
        r = subprocess.run([self.root / "bin/psh", self.t / "own-phone.sh", *args], env=self.env, capture_output=True, text=True, timeout=120)
        return r.returncode, r.stdout + r.stderr

    def ask(self, *words):
        r = subprocess.run([sys.executable, "-B", "-c", f"import sys; sys.path.insert(0, {str(HERE)!r}); import fake; print(fake.ask(*{words!r})['on'])"],
                           env=self.env, capture_output=True, text=True)
        return r.stdout.strip()

    def log(self):
        try:                                    # after a restart it is gone; the PC has what it read before
            self.seen = (self.root / "run/river-own/log").read_text()
        except FileNotFoundError:
            pass
        return self.seen

    def restarted(self):
        return (self.root / "sim/fastboot").exists() or (self.root / "proc/sys/kernel/random/boot_id").read_text() != "boot-1\n"

    def session(self, mode, poll=True, act=None, limit=90):
        rc, out = self.do("start", mode, "test-1")
        assert rc == 0 and "STARTED" in out, out
        end = time.monotonic() + limit
        while time.monotonic() < end and "session end" not in self.log() and not self.restarted():
            if poll:
                self.do("poll", "1")
            if act and act(self):
                act = None
            time.sleep(3 / self.speed)
        assert "session end" in self.log() or self.restarted(), "no end"
        for _ in range(200):                    # systemd's own "out" after the watcher
            if not (self.root / "sim/pid-river-own-watch").exists():
                break
            time.sleep(0.05)
        return self.log()

    def verdict(self, kind):
        d = self.root / "evidence"
        d.mkdir()
        for a, b in (("run/river-own/log", "log.txt"), ("run/river-own/fast.csv", "phone-fast.csv"), ("dev/kmsg", "kernel.txt")):
            if a.endswith("/log"):
                (d / b).write_text(self.log())
            elif (self.root / a).exists():
                shutil.copy(self.root / a, d / b)
        r = subprocess.run([sys.executable, "-I", HERE / "own_verdict.py", kind, d], capture_output=True, text=True)
        return r.returncode, r.stdout.strip()


def run(setup, mode, kind, sim="", want=None, code=None, off=True, **more):
    act = {k: more.pop(k) for k in ("poll", "act") if k in more}
    with Case(sim, **more) as c:
        rc, out = c.do("setup", setup)
        assert rc == 0 and "SETUP OK" in out, out
        log = c.session(mode, **act)
        got = c.verdict(kind)
        assert want in log, f"no {want!r}; {got}"
        assert code is None or got[0] == code, got
        if off is not None:
            assert (c.ask("state") == "False") == off, "charge enable at the end"
        calls = (c.root / "calls").read_text()
        assert ("reboot bootloader" in calls) == ("LAST STEP" in log) == c.restarted(), calls
        if off and not c.restarted():
            assert c.do("unload")[0] == 0 and c.do("cleanup")[0] == 0 and not (c.root / "run/river-own").exists()
        return got[1]


def refusals(psh):
    for sim, release, word in (("", fake.DAILY, "not on 7.1.3-riverX13"), ("", fake.TRIAL, "")):
        with Case(sim, psh, release=release) as c:
            if word:
                assert c.do("setup", "armed")[0] == 1 and word in c.do("setup", "armed")[1]
                continue
            assert c.do("start", "charge", "x")[0] == 1                 # no setup
            assert c.do("start", "charge", "x;y")[0] == 2 and c.do("poll", "a")[0] == 2 and c.do("nothing")[0] == 2
            assert c.do("setup", "armed")[0] == 0
            assert "a charger module is loaded" in c.do("setup", "armed")[1]
            log = c.session("dry")
            assert "session end REFUSED the driver is not loaded as this run needs it" in log and "charging on" not in log
            assert c.verdict("dry")[0] == 1


def killed(c):
    """kill -9 on the watcher while it charges: systemd runs the way out and ends the controller."""
    if "charging on" not in c.log():
        return False
    os.killpg(int((c.root / "sim/pid-river-own-watch").read_text()), signal.SIGKILL)
    for _ in range(300):
        if c.ask("state") == "False" and not (c.root / "sim/pid-river-own-charge").exists():
            break
        time.sleep(0.03)
    assert c.ask("state") == "False" and "charging off verified" in c.log()
    return True


def controller_dies(c):
    """kill -9 on the controller of the rehearsal after its first status."""
    if not (c.root / "run/river-own/root/run/river-charge/status").exists():
        return False
    os.killpg(int((c.root / "sim/pid-river-own-charge").read_text()), signal.SIGKILL)
    return True


def gone():
    """The unit has ended and nobody wrote the last line: the next poll does."""
    with Case("v=4.0") as c:
        assert c.do("setup", "unarmed")[0] == 0 and c.do("start", "dry", "x")[0] == 0
        assert "session end" not in c.do("poll", "1")[1]
        subprocess.run([c.root / "bin/systemctl", "stop", "river-own-watch"], env=c.env, check=True)
        assert "session end SIGNAL" in c.log() and c.verdict("dry")[0] == 1
        f = c.root / "run/river-own/log"
        f.write_text("".join(x for x in f.read_text().splitlines(True) if "session end" not in x))
        assert c.do("poll", "1")[1].rstrip().endswith("session end GONE")
        assert c.do("poll", "1")[1].count("session end") == 1


def cases():
    dash, ash = SHELLS
    charge = lambda **k: lambda: run("armed", "charge", "charge", **k)  # noqa: E731
    yield "refusals, dash", lambda: refusals(dash)
    yield "refusals, ash", lambda: refusals(ash)
    yield "no charging", lambda: run("unarmed", "dry", "dry", want="session end DRY-OK", code=0, psh=ash)
    yield "whole charge", charge(want="session end DONE", code=0, speed=45, sim="v=4.07")
    yield "whole charge, ash", charge(want="session end DONE", code=1, speed=30, sim="v=4.07", rest=100, psh=ash)
    yield "chip ends it", lambda: run("hold", "chip", "chip", sim="v=4.0", want="session end CUT", code=0, psh=ash)
    yield "chip does not end it", lambda: run("hold", "chip", "chip", sim="v=4.0 nobite", want="session end NO-CUT", code=4)
    yield "enough", charge(sim="v=4.10", want="ended ENOUGH", code=1)
    yield "current", charge(sim="over=60", want="session end", code=None)
    yield "voltage", charge(sim="v=4.0 high=30 over=30", want="session end", code=None)
    yield "battery warm", charge(sim="v=4.0 warm=60", want="ended LIMIT battery temperature 340, 270", code=1, psh=ash)
    yield "board", charge(sim="v=4.0 board=60", want="ended LIMIT board temperature 49000", code=1)
    yield "cable", charge(sim="v=4.0 pull=60", want="ended LIMIT the cable is out", code=1)
    yield "input limit", charge(sim="v=4.0 icl=60", want="ended LIMIT input limit 14", code=1)
    yield "no current", charge(sim="v=4.0 deadcell=60", want="ended FAULT the controller", code=4)
    yield "leak", lambda: run("armed", "charge", "charge", sim="v=4.07 leak", want="COULD NOT VERIFY", code=4)
    yield "current, no controller", lambda: run("hold", "chip", "chip", sim="v=4.0 over=20", want="ended LIMIT charge current 50", code=1)
    yield "voltage, no controller", lambda: run("hold", "chip", "chip", sim="v=4.05 high=10 over=10", want="ended LIMIT battery voltage 42", code=1)
    yield "no PC", charge(sim="v=4.0", poll=False, want="ended PC-SILENT", code=1)
    yield "no controller", charge(sim="v=4.0 nocontroller", want="ended FAULT the controller does not start", code=4)
    yield "watcher killed", charge(sim="v=4.0", act=killed, want="session end KILLED", code=4)
    yield "controller dies in the rehearsal", lambda: run("unarmed", "dry", "dry", want="ended FAULT the controller is silent", code=1, act=controller_dies)
    yield "unit gone", gone
    yield "0 does nothing: driver's own stop", charge(sim="v=4.0 warm=60 stuck=1", want="charging off verified: the driver's own stop", code=4)
    yield "unload", charge(sim="v=4.0 warm=60 stuck=2", want="charging off verified: driver unloaded", code=4)
    yield "switch-off module", charge(sim="v=4.0 warm=60 stuck=3", want="charging off verified: the module that only", code=4, psh=ash)
    yield "nothing helps", charge(sim="v=4.0 warm=60 stuck=4", want="LAST STEP", code=4, off=None)
    yield "nothing helps, module stays", charge(sim="v=4.0 warm=60 stuck=4 keepmodule", want="a charger module is still loaded: no restart", code=4, off=False)


def main():
    todo = [(n, f) for n, f in cases() if len(sys.argv) < 2 or sys.argv[1] in n]
    start, failed = time.monotonic(), 0
    with ThreadPoolExecutor(8) as pool:
        for name, job in [(n, pool.submit(f)) for n, f in todo]:
            try:
                got = job.result()
                print(f"ok    {name}{': ' + got if got else ''}")
            except Exception as e:
                failed += 1
                print(f"WRONG {name}: {type(e).__name__}: {e}")
    print(f"{'FAILED' if failed else 'OK'}: {len(todo) - failed} of {len(todo)} cases of the phone script in {time.monotonic() - start:.0f} s")
    return bool(failed)


if __name__ == "__main__":
    sandbox.enter()
    sys.exit(main())
