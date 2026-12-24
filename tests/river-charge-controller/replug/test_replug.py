#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The replug kit against the made-up phone, with the unchanged river-charge.py: phone script, verdict, window words and the whole PC script.

Every protection has a case that ends as it should with it, and (names "without: ...") a case with that protection taken out of a
scratch copy, which must then end otherwise. Runs only in the closed namespace of ../own-charge/sandbox.py. No phone, no sound.
"""
from concurrent.futures import ThreadPoolExecutor
import difflib
import hashlib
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
OWN = HERE.parent / "own-charge"
sys.path[:0] = [str(HERE), str(OWN)]                    # fake.py is the one of this folder
os.environ.setdefault("RIVER_ROOT", "/nonexistent")
import fake  # noqa: E402
import sandbox  # noqa: E402
import test_phone  # noqa: E402
import test_pc  # noqa: E402
assert test_phone.fake is fake and Path(fake.__file__).parent == HERE

REPO, KIT = test_phone.REPO, "build/river-charge-replug"
RECORD = "devices/river/approvals/riverX13-replug.md"
MINE = "tests/river-charge-controller/replug"
test_phone.HERE = HERE                                  # its made-up phone and verdict
test_phone.FILES[0] = HERE / "own-phone.sh"
test_pc.CALL = test_pc.CALL.replace(str(OWN), str(HERE))      # commands as root reach the same made-up phone, with its lost links
assert str(HERE / "fake.py") in test_pc.CALL
BUZZ = "import os, sys\nopen(os.environ['RIVER_ROOT'] + '/buzz', 'a').write(sys.argv[1] + '\\n')\n"
NOBUZZ = "import sys\nsys.exit('no motor')\n"


def load(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def edit(path, *changes):
    text = path.read_text()
    for a, b in changes:
        if text.count(a) != 1:                          # no AssertionError: must_differ would take it for its proof
            raise ValueError(f"{path.name}: {text.count(a)} times {a!r}")
        text = text.replace(a, b)
    path.write_text(text)


class Person:
    """Does what the cues say. never: a cue that is ignored. plan: other actions, [(seconds after the pull, "plug" or "unplug")]."""

    def __init__(self, never=(), plan=None):
        self.never, self.plan, self.done, self.pulled = never, plan, 0, None

    def act(self, case, log):
        cues = re.findall(r"cue 1 (P\w+)", log)
        now = float((case.root / "proc/uptime").read_text().split()[0])
        if self.pulled is not None and self.plan:
            while self.plan and now - self.pulled >= self.plan[0][0]:
                case.ask(self.plan.pop(0)[1])
            self.done = len(cues)
            return
        for word in cues[self.done:]:
            self.done += 1
            if word in self.never:
                continue
            case.ask("unplug" if word == "Pull" else "plug")
            self.pulled = now if word == "Pull" else self.pulled


class Obedient(Person):
    """Never pulls when asked to for the test, but at once when the window says 3: pull it out."""

    def __init__(self):
        super().__init__(never=("Pull",))

    def act(self, case, log):
        if self.pulled is None and "cue 3 PULL THE CABLE OUT" in log:
            self.pulled = 0
            case.ask("unplug")


class Restless(Person):
    """Pulls the cable once more right after "finished"; plugs it in when asked."""

    once = False

    def act(self, case, log):
        if "cue 2 Finished" not in log:
            super().act(case, log)
        elif not self.once:
            self.once = True
            case.ask("unplug")
        elif "goes home only" in log:
            case.ask("plug")


# --- the phone script alone -------------------------------------------------------------------------------
def phone(sim="v=4.0", want="session end DONE", code=0, says="", person=None, without=(), psh="dash", poll=True, act=None, speed=25, off=True, buzz=(1, 1, 2)):
    person = person or Person()
    with test_phone.Case(sim, psh, speed) as c:
        (c.t / "buzz.py").write_text(BUZZ)
        edit(c.t / "own-phone.sh", *without)
        rc, out = c.do("setup", "armed")
        assert rc == 0 and "SETUP OK" in out, out

        def every(case):
            person.act(case, case.log())
            if act:
                act(case)
        log = c.session("replug", poll=poll, act=every, limit=150)
        got = verdict(c)
        assert want in log and says in got[1], f"no {want!r} or {says!r}; {got}"
        assert got[0] == code, got
        assert off is None or (c.ask("state") == "False") == off
        if buzz is not None:
            felt = tuple(int(x) for x in (c.root / "buzz").read_text().split()) if (c.root / "buzz").exists() else ()
            assert felt == buzz, felt
        return got[1]


def verdict(c):
    """As test_phone's, with the verdict of this folder beside the other one, as in the repo."""
    return c.verdict("replug")


def dry(person=None, want="session end DRY-OK", code=0, buzz=BUZZ, without=(), says="", limit=90):
    with test_phone.Case("v=4.05", "busybox ash", 25) as c:
        (c.t / "buzz.py").write_text(buzz)
        edit(c.t / "own-phone.sh", *without)
        assert c.do("setup", "unarmed")[0] == 0
        log = c.session("dry", act=(lambda case: person(case)) if person else None, limit=limit)
        got = c.verdict("dry")
        assert want in log and got[0] == code and says in got[1], got
        return got[1]


def pull_in_rehearsal(back):
    steps = [(30, "unplug")] + ([(back, "plug")] if back else [])
    t0 = []

    def act(c):
        now = float((c.root / "proc/uptime").read_text().split()[0])
        t0.append(now)
        while steps and now - t0[0] >= steps[0][0]:
            c.ask(steps.pop(0)[1])
    return act


def restart(c):
    """kill -9 on the watcher while the cable is out."""
    if "cable out" in c.log() and (c.root / "sim/pid-river-own-watch").exists() and "session end" not in c.log():
        os.killpg(int((c.root / "sim/pid-river-own-watch").read_text()), signal.SIGKILL)


# --- the verdict on made-up samples -------------------------------------------------------------------------
def rows(start=100, on=60, late=1, out=40, wait=130, again=70, uv=4_000_000, ua=291_000, step=1):
    """(t, 1310, 1042, uA, uV) of a good run; each argument bends it."""
    t, r = start, []

    def add(seconds, cable, enable, amp, volt=uv, by=step):
        nonlocal t
        for _ in range(0, seconds, by):
            r.append((t, cable, enable, amp, volt))
            t += by
    add(20, 1, 0, 0, by=5)
    add(on, 1, 1, ua, uv + 83000)
    add(late, 0, 1, -200000)
    add(out, 0, 0, -250000, uv - 95000)
    add(wait, 1, 0, 0, by=5)
    add(again, 1, 1, ua, uv + 83000, by=5)
    return r


def evidence(samples, word="DONE", reason="unplugged", tail="charging off verified: controller off, 0 to the driver"):
    lines = ["session start mode=replug temp0=270 id=x"]
    for t, cable, enable, ua, uv in samples:
        lines.append(f"sample t={t} v={uv} i={ua} temp=270 1042=0{enable} 1006={'43' if enable and cable else '47'} 1107=0a 110b=95 1310={'10' if cable else '00'} 1061=06 board=30000 mah=1 state=x")
    return "\n".join([*lines, f"the first charge ended: {reason}", f"ended {word} x", tail, f"session end {word}", ""])


def judge():
    good = rows()

    def got(text, kernel=""):
        with tempfile.TemporaryDirectory() as t:
            Path(t, "log.txt").write_text(text)
            Path(t, "kernel.txt").write_text(kernel)
            r = subprocess.run([sys.executable, "-I", "-B", HERE / "own_verdict.py", "replug", t], capture_output=True, text=True)
            return r.returncode, r.stdout.strip()
    first = got(evidence(good))
    assert first[0] == 0 and "off 2 s or less after the pull (unplugged), off for 39 s" in first[1], first
    for name, code, word, text in (
            ("rest 4.081 V", 1, "NO RESULT: 4.081 V at rest", evidence(rows(uv=4_081_000))),
            ("rest exactly 4.080 V", 1, "NO RESULT: 4.080 V at rest", evidence(rows(uv=4_080_000))),
            ("off after 9 s", 0, "off 10 s or less", evidence(rows(late=9))),
            ("off after 12 s", 4, "with the cable out", evidence(rows(late=12))),
            ("out for 25 s", 1, "out for only 24 s", evidence(rows(out=25))),
            ("new charge after 30 s", 4, "without a full measurement", evidence(rows(wait=30))),
            ("new charge at once", 4, "as soon as the cable was in", evidence(rows(wait=0))),
            ("no new charge", 1, "no new charge", evidence(rows(again=0))),
            ("new charge 50 s", 1, "lasted 45 s", evidence(rows(again=50))),
            ("no real current", 1, "no charge current before", evidence(rows(ua=90_000))),
            ("never out", 1, "never out", evidence([r for r in good if r[1]])),
            ("on again with the cable out", 4, "with the cable out", evidence([(t, c, 1 if 190 < t < 195 else e, i, v) for t, c, e, i, v in good])),
            ("off before the pull", 1, "no steady charge", evidence([(t, c, 0 if 170 < t < 180 else e, i, v) for t, c, e, i, v in good])),
            ("readings missing", 1, "readings are missing", evidence([r for r in good if not 185 < r[0] < 210])),
            ("no current in the new charge", 1, "with current in", evidence([(t, c, e, 20_000 if t > 330 and e else i, v) for t, c, e, i, v in good])),
            ("another reason", 1, "another reason", evidence(good, reason="battery voltage 1 uV")),
            ("paused, no cause named", 0, "(the driver paused the charge)", evidence(good, reason="the driver paused the charge")),
            ("paused, another cause", 1, "another reason", evidence(good, reason="the driver paused the charge: battery hot")),
            ("other word", 1, "NO RESULT: LIMIT", evidence(good, "LIMIT")),
            ("fault", 4, "FAILED", evidence(good, "FAULT")),
            ("not verified", 4, "could not be verified", evidence(good, tail="COULD NOT VERIFY CHARGING OFF: pull the cable")),
            ("off by the unload", 4, "0 to the driver did not switch off", evidence(good, tail="charging off verified: driver unloaded")),
            ("empty", 1, "NO RESULT", "")):
        r = got(text)
        assert r[0] == code and word in r[1], (name, r)
    r = got(evidence(good), "stop (no confirmation from userspace)")
    assert r[0] == 4, r


# --- files ------------------------------------------------------------------------------------------------------
def files():
    """What the copy changes; the words of the window; no sound but the chime; the numbers equal the controller's."""
    a, b = ((p / "own-phone.sh").read_text().splitlines() for p in (OWN, HERE))
    gone = [x[1:].strip()[:40] for x in difflib.ndiff(a, b) if x.startswith("- ")]
    assert gone == ["[ $((0x$usb & 0x10)) -ne 0 ] || { stop LIMIT"[:40], "[ $((0x$icl)) -le 10 ] && [ $((0x$lim)) -le"[:40], "began=$(up) last=$began step=5",
                    "else systemctl start --no-block $CHARGE || { say"[:40], "case $1 in dry | charge | chip) ;; *) exit 2 ;; esac"[:40]], gone
    rc, v = load(REPO / "devices/river/fixes/charge/river-charge.py"), load(HERE / "own_verdict.py")
    assert (rc.RESUME_UV, rc.R_LOAD) == (v.RESUME_UV, v.R_LOAD)
    assert 'return "the driver paused the charge", True' in (REPO / "devices/river/fixes/charge/river-charge.py").read_text()
    script = (REPO / KIT / "replug.sh").read_text()
    code = "\n".join(x for x in script.splitlines() if not re.match(r"\s*#", x))
    import test_quiet
    assert [m[0] for m in test_quiet.WORDS.finditer(code)] == ["paplay", "/usr/share/sounds"]
    assert re.search(r"if \(\( chime \)\) && .*\n.*paplay", code) and re.findall(r"chime=1", code) == ["chime=1"] and "alarm.sh" not in code
    for f in (HERE / "own-phone.sh", HERE / "own_verdict.py", REPO / KIT / "window.py"):
        assert not test_quiet.WORDS.search(f.read_text()), f
    w = load(REPO / KIT / "window.py")
    said = lambda text: w.meaning("2026-01-01T00:00:00Z " + text)  # noqa: E731
    assert said("phone: cue 1 Plug it")[:2] == (w.BLUE, "Plug it") and said("cue 0 x") == (w.GREY, "x", False) and said("phone: sample x") is None
    assert said("phone: COULD NOT VERIFY CHARGING OFF: pull the cable")[:2] == (w.RED, w.PULL) == said("phone: cue 3 " + w.PULL)[:2]
    good = "PASSED. off 1 s or less after the pull (unplugged), off for 38 s without the cable"
    assert said("FINAL sitting: " + good)[0] == w.GREEN
    for x in ("NO RESULT: NOT-PULLED the cable was not pulled in 120 s", "NO RESULT: ENDED the charge ended before the pull: x", "STOPPED: charging is not ruled out"):
        assert said("FINAL sitting: NOT PASSED. " + x)[0] == w.GREY, x
    # every word own.sh has for "charging is on or not ruled out", whatever stands before it
    end = (OWN.parents[2] / "build/river-charge-own/own.sh").read_text().split("if (( live && proven )); then", 1)[1].split('echo "$verdict" >', 1)[0]
    risky = re.findall(r'verdict\+="(\. (?:ALARM|CHARGING)[^"]*)"', end)
    assert len(risky) == 4, risky
    for x in risky:
        assert said(f"FINAL sitting: FAILED. {good}{x}") == (w.RED, w.PULL, True), x
    assert said("no word from the phone for 60 s")[0] == w.RED
    for f in (REPO / KIT / "replug.sh", REPO / KIT / "sums.sh"):
        subprocess.run(["bash", "-n", f], check=True)
    listed = "".join(x for x in (REPO / KIT / "SHA256SUMS").read_text().splitlines(True) if "alarm.sh" not in x)      # that one cannot be read here
    subprocess.run(["sha256sum", "-c", "--quiet"], input=listed, text=True, cwd=REPO, check=True)
    draft = (REPO / KIT / "record-draft.md").read_text()
    assert "\nApproval: pending\n" in draft and all(x in draft for x in (REPO / KIT / "SHA256SUMS").read_text().splitlines())


def window():
    """window.py from Start to the end with a made-up tkinter: which words are shown, and that a killed script is noticed."""
    code = """
import sys, types, pathlib, importlib.util
log, start, shown, todo = pathlib.Path('log'), pathlib.Path('start'), [], []
class W:
    def __init__(self, *a, **k): self.k = k
    def __getattr__(self, n): return lambda *a, **k: None
    def config(self, **k): shown.append((k['text'], k.get('bg')))
class Tk(W):
    def after(self, ms, f): todo.append((ms, f)); return 1
    def mainloop(self):
        feed = [b'Z cue 0 one\\nZ phone: cu', b'e 1 two\\nZ phone: sample 1\\n'] + {'end': [b'Z FINAL sitting: PASSED. off 1 s or less after the pull\\nZ cue 1 late\\n'],
                'killed': [], 'pull': [b'Z phone: COULD NOT VERIFY CHARGING OFF: pull the cable\\n']}[HOW]
        buttons[0].k['command']()
        assert start.exists()
        for data in feed:
            with log.open('ab') as f: f.write(data)
            todo.pop(0)[1]()
        for _ in range(3): next(todo.pop(n) for n, x in enumerate(todo) if x[0] == 150)[1]()
buttons = []
def Button(*a, **k): buttons.append(W(**k)); return buttons[0]
sys.modules['tkinter'] = types.SimpleNamespace(Tk=Tk, Label=W, Button=Button)
HOW = sys.argv[1]
log.write_bytes(b'Z cue 3 from an older run\\n')
spec = importlib.util.spec_from_file_location('w', sys.argv[2]); w = importlib.util.module_from_spec(spec); spec.loader.exec_module(w)
alive = [True] * 3          # then the script is gone, with or without its last line
w.os = types.SimpleNamespace(path=types.SimpleNamespace(exists=lambda p: bool(alive and alive.pop())))
sys.argv = ['w', 'log', 'start', '1']
w.main()
print([x[0][:12] for x in shown])
"""
    for how, want in (("end", ["Starting. No", "one", "two", "All done, th"]), ("killed", ["Starting. No", "one", "two", "The program "]), ("pull", ["Starting. No", "one", "two", "PULL THE CAB"])):
        with tempfile.TemporaryDirectory() as t:
            r = subprocess.run([sys.executable, "-B", "-c", code, how, REPO / KIT / "window.py"], cwd=t, capture_output=True, text=True)
            assert r.stdout.strip() == str(want), (how, r.stdout, r.stderr[-600:])


# --- the whole PC script --------------------------------------------------------------------------------------------
WINDOW = "import sys, pathlib\npathlib.Path(sys.argv[2]).touch()\n"           # somebody clicks Start at once


class Desk(test_pc.Desk):
    """Both kits on the made-up PC, with their records and what has passed."""

    def __init__(self, sim="", window=WINDOW, buzz=BUZZ, **env):
        super().__init__(sim, (), **{"CABLE_S": "15", "START_S": "5", "POLL_S": "2", **env})
        listed = [x.split(maxsplit=1)[1] for x in (REPO / KIT / "SHA256SUMS").read_text().splitlines()]
        for name in listed:
            f = self.pc / name
            if not f.exists():
                f.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(REPO / name, f)
        (self.pc / "build/handson/phone/buzz.py").write_text(buzz)
        (self.pc / KIT / "window.py").write_text(window)
        self.names, self.own_state = listed, self.state
        self.state = self.pc / KIT / "state"
        self.state.mkdir()
        (self.own_state / "passed-rehearse").write_text(self.kit + "\n")
        (self.own_state / "passed-charge").write_text(self.kit + "\n")
        self.seal()

    def seal(self, approval="approved"):
        self.list = "".join(f"{hashlib.sha256((self.pc / n).read_bytes()).hexdigest()}  {n}\n" for n in self.names)
        (self.pc / KIT / "SHA256SUMS").write_text(self.list)
        (self.pc / RECORD).write_text(f"Approval: {approval}\n{self.list}")
        (self.state / "passed-rehearse").write_text(hashlib.sha256(self.list.encode()).hexdigest() + "\n")

    def start(self, *args):
        return subprocess.Popen([self.pc / KIT / "replug.sh", *args], env=self.env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

    def own(self, *args):
        return super().start(*args)

    def with_person(self, p, person, limit=170, until=None):
        end = time.monotonic() + limit
        while p.poll() is None and not (until and until()):
            assert time.monotonic() < end, "it does not end"
            person.act(self, self.text())
            time.sleep(2 / self.speed)

    def usual(self):
        """Nothing unsafe happened, and no sound was asked for."""
        assert not (self.root / "sim/unsafe").exists(), (self.root / "sim/unsafe").read_text()
        assert not (self.own_state / "asked").exists()

    def release(self):
        return (self.root / "proc/sys/kernel/osrelease").read_text().strip()


def shown(log):
    """The last words of the window for this log: (colour, words)."""
    w = load(REPO / KIT / "window.py")
    now = None
    for line in log.splitlines():
        if got := w.meaning(line):
            now = got[:2]
            if got[2]:
                return now
    raise AssertionError(f"the window has no last word, only {now}")


def whole(sim, want, code, person=None, home=True, stop=False, log="", args=("sitting",), sounds=0, speed=25, pc=(), **env):
    person = person or Person()
    with Desk(sim, speed=speed, **env) as c:
        if pc:
            edit(c.pc / KIT / "replug.sh", *pc)
            c.seal()
        p = c.start(*args)
        c.with_person(p, person)
        rc, result = c.finish(p, args[0])
        assert rc == code and want in result, (rc, result)
        assert log in c.text(), c.text()[-1500:]
        assert (c.state / f"passed-{args[0]}").exists() == (code == 0)
        assert (c.own_state / "stop").exists() == stop, c.text()[-800:]
        colour, words = shown(c.text())
        assert (colour, words[:8]) == (("#1a7f37", "All done") if code == 0 else ("#333333", "Ended wi") if home else ("#c00000", "PULL THE")), (colour, words)
        c.usual()
        assert c.ask("state") == "False" and (c.release() == fake.DAILY) == home
        played = c.root / "sound"
        time.sleep(0.3)
        assert (len(played.read_text().splitlines()) if played.exists() else 0) == sounds
        played.unlink(missing_ok=True)
        return result.strip()[:260]


def rehearsal(sim="v=4.05", code=0, want="PASSED. rehearsal without charging", **more):
    with Desk(sim, speed=20, **more) as c:
        (c.state / "passed-rehearse").unlink()
        c.record("approved", "passed")
        (c.pc / RECORD).unlink()                        # not needed without charging
        rc, result = c.run("rehearse")
        assert rc == code and want in result, (rc, result)
        polls = re.findall(r"^bite-sudo.py (\S+) sh /tmp/river-own/own-phone.sh poll", c.calls(), re.M)
        assert len(polls) > 10 and set(polls) == {"192.0.2.1"}, set(polls)
        assert (c.state / "passed-rehearse").exists() == (code == 0)
        c.usual()
        assert c.release() == fake.DAILY and c.log().count("charging on") == 0
        return result.strip()[:170]


def rehearsal_without_wifi(*pc):
    """Wi-Fi goes during the hands-free rehearsal, USB works: no pass, but the end is read over USB and nothing is blocked."""
    with Desk("v=4.05", speed=20, SAFE_S="6") as c:
        edit(c.pc / KIT / "replug.sh", *pc)
        c.seal()
        c.record("approved", "passed")
        p = c.start("rehearse")
        test_pc.until(lambda: "session start" in c.text())
        c.ask("nowifi")
        rc, result = c.finish(p, "rehearse")
        assert "no word from the phone" in c.text()
        assert rc == 1 and "NOT PASSED" in result and not (c.own_state / "stop").exists() and c.release() == fake.DAILY, (rc, result, c.text()[-900:])
        c.usual()
        return result.strip()[:170]


def gating():
    """Every refusal comes before the first contact with the phone."""
    with Desk("v=4.0") as c:
        def refused(word, command="sitting"):
            for args in ((command,), ("check", command)):
                rc, _ = c.run(*args)
                assert rc == 1 and word in c.out, (args, c.out)
            assert not c.calls(), c.calls()
        assert c.run("check", "sitting")[0] == 0 == c.run("check", "rehearse")[0]
        for x in ("pending", "not approved", "approvedx"):
            c.seal(x)
            refused("does not say 'Approval: approved'")
            assert c.run("check", "rehearse")[0] == 0
        c.seal()
        (c.pc / RECORD).write_text("Approval: approved\n" + c.list.split("\n", 1)[1])
        refused("does not name the file")
        (c.pc / RECORD).unlink()
        refused("does not say 'Approval: approved'")
        c.seal()
        (c.state / "passed-rehearse").write_text("another kit")
        refused("'rehearse' has not passed with these files")
        c.seal()
        (c.own_state / "passed-charge").write_text("another kit")
        refused("'own.sh charge' has not passed with these files")
        (c.own_state / "passed-charge").unlink()
        refused("'own.sh charge' has not passed with these files")
        (c.own_state / "passed-charge").write_text(c.kit)
        (c.own_state / "stop").write_text("some reason")
        refused("until this is understood: some reason")
        refused("until this is understood: some reason", "rehearse")
        (c.own_state / "stop").unlink()
        (c.own_state / "passed-rehearse").write_text("x")
        refused("'own.sh rehearse' has not passed", "rehearse")
        (c.own_state / "passed-rehearse").write_text(c.kit)
        for name in (f"{MINE}/own-phone.sh", "devices/river/fixes/charge/river-charge.py"):
            old = (c.pc / name).read_text()
            (c.pc / name).write_text(old + "\n")
            refused("not the recorded one")
            refused("not the recorded one", "rehearse")
            (c.pc / name).write_text(old)
        # the other kit has new sums and has passed with them, this list has the old ones
        f = c.pc / "build/river-charge-own/SHA256SUMS"
        f.write_text(f.read_text().replace(f.read_text()[:64], "0" * 64))
        (c.own_state / "passed-charge").write_text(hashlib.sha256(f.read_bytes()).hexdigest())
        refused("SHA256SUMS has changed")
        f.write_text(c.sums)
        for args in (("x",), (), ("sitting", "loud"), ("rehearse", "x"), ("check", "safe"), ("safe", "x")):
            assert c.start(*args).wait(20) == 2, args
        # one lock for both kits
        lock = subprocess.Popen(["flock", c.own_state / "lock", "sleep", "30"], start_new_session=True)
        time.sleep(0.3)
        assert c.run("sitting")[0] == 5 and c.run("safe")[0] == 5 and not c.calls()
        os.killpg(lock.pid, signal.SIGKILL)
        lock.wait()
        assert not (c.own_state / "run.log").exists()


def nobody(*pc):
    """No click on Start, a closed window, or a battery just outside 3.85 to 4.04 V: the phone is only read."""
    for sim, window, word in (("v=4.0", "import time\ntime.sleep(60)\n", "nobody clicked Start"), ("v=4.0", "", "the window did not open"),
                              ("v=4.0405", WINDOW, "the sitting needs"), ("v=3.8485", WINDOW, "the sitting needs")):
        with Desk(sim, window=window) as c:
            edit(c.pc / KIT / "replug.sh", *pc)
            c.seal()
            rc, result = c.run("sitting")
            assert rc == 1 and word in result, (rc, result)
            assert "reboot" not in c.calls() and "cat > " not in c.calls() and c.release() == fake.DAILY


def lock_held(*pc):
    """While this kit works, own.sh cannot: also not its "safe"."""
    with Desk("v=4.0", speed=25) as c:
        edit(c.pc / KIT / "replug.sh", *pc)
        c.seal()
        p = c.start("sitting")
        test_pc.until(lambda: "session start" in c.text())
        q = c.own("safe")
        assert q.wait(60) == 5
        p.send_signal(signal.SIGTERM)
        rc, result = c.finish(p, "sitting")
        assert rc != 0 and "the PC script was stopped" in result and c.ask("state") == "False" and c.release() == fake.DAILY, (rc, result)
        c.usual()


def killed(when, by_own=False):
    """kill -9 on replug.sh: the phone ends it by itself; "safe" of either kit then says so and "safe home" goes back."""
    with Desk("v=4.0", speed=25) as c:
        p, person = c.start("sitting"), Person()
        c.with_person(p, person, until=lambda: when in c.text())
        p.kill()
        p.communicate()
        test_pc.until(lambda: "session end" in c.log(), 60)
        assert "ended PC-SILENT" in c.log() and c.ask("state") == "False" and "charging off verified" in c.log()
        c.ask("plug")
        if by_own:
            shutil.copy(c.state / "wifi", c.own_state / "wifi")
            q = c.own("safe")
            assert "FINAL safe: charging is off" in q.communicate(timeout=60)[0] and q.returncode == 0
        rc, _ = c.run("safe", "home")
        assert rc == 0 and "FINAL safe: charging is off" in c.out and c.release() == fake.DAILY, (rc, c.out)
        c.usual()


def obeyed():
    """Nothing switches it off and the person pulls the cable as told: the window goes on saying "leave it out"."""
    with Desk("v=4.0 warm=60 stuck=4 keepmodule", speed=25) as c:
        p = c.start("sitting")
        c.with_person(p, Obedient())
        rc, result = c.finish(p, "sitting")
        assert rc == 4 and "CHARGING OFF NOT VERIFIED, no proof that it charges" in result and (c.own_state / "stop").exists(), (rc, result)
        assert c.ask("state") == "True" and shown(c.text())[1].startswith("PULL THE CABLE OUT"), shown(c.text())
        c.usual()


def in_fastboot(*pc):
    """The phone's last step ends in Motorola's fastboot, which charges: from the first "pull" on the window says nothing else."""
    with Desk("v=4.0 warm=60 stuck=4", speed=25) as c:
        edit(c.pc / KIT / "replug.sh", *pc)
        c.seal()
        p = c.start("sitting")
        c.with_person(p, Person(never=("Pull",)))
        rc, result = c.finish(p, "sitting")
        assert rc == 4 and "CHARGING IS NOT RULED OUT: the phone is in Motorola's fastboot" in result, (rc, result)
        w = load(REPO / KIT / "window.py")
        said = [got[1] for x in c.text().splitlines() if (got := w.meaning(x))]
        assert set(said[said.index(w.PULL):]) == {w.PULL} and shown(c.text()) == (w.RED, w.PULL), said
        assert not (c.own_state / "asked").exists()


def handover(*pc):
    """Nothing switches it off, the cable is in: window and phone say so, and own.sh takes over with its own proof and its own alarm (a stub).
    One way out before the hand-over and one in own.sh, not more."""
    with Desk("v=4.0 warm=60 stuck=4 keepmodule", speed=25) as c:
        edit(c.pc / KIT / "replug.sh", *pc)
        c.seal()
        p = c.start("sitting")
        c.with_person(p, Person(never=("Pull",)))
        rc, result = c.finish(p, "sitting")
        assert rc == 4 and "ALARM: IT STILL CHARGES, pull the cable" in result and (c.own_state / "stop").exists(), (rc, result)
        assert c.text().count(" way out on ") == 1, "another way out before the hand-over"
        assert shown(c.text())[1].startswith("PULL THE CABLE OUT") and "cue 3 PULL THE CABLE OUT" in c.text() and "3" in (c.root / "buzz").read_text().split()
        test_pc.until(lambda: (c.own_state / "run.log").exists() and "FINAL safe: IT STILL CHARGES" in (c.own_state / "run.log").read_text(), 90)
        assert len((c.own_state / "asked").read_text().splitlines()) == 1
        assert (c.own_state / "run.log").read_text().split("ALARM:")[0].count(" way out on ") == 1


def not_back_then_home():
    """The cable stays out: no restart. "safe home" with the cable in finishes it."""
    with Desk("v=4.0", speed=40) as c:
        p = c.start("sitting")
        c.with_person(p, Person(never=("Plug",)))
        rc, result = c.finish(p, "sitting")
        assert rc == 4 and "NO RESULT: LIMIT the cable is out, for 60" in result and "way home did not end" in result, (rc, result)
        assert c.release() == fake.TRIAL and c.ask("state") == "False" and not (c.root / "sys/module/qcom_smbx").exists()
        assert "The phone stays on riverX13" in c.text() and not (c.own_state / "stop").exists()
        assert not re.search(r"^reboot( |$)(?!bootloader)", c.calls(), re.M)
        c.ask("plug")
        assert c.run("safe", "home")[0] == 0 and c.release() == fake.DAILY
        c.usual()
        return result.strip()[:200]


def must_differ(f):
    """A case with a protection taken out: the same expectations must no longer hold."""
    def g():
        err, sys.stderr = sys.stderr, open(os.devnull, "w")
        try:
            f()
        except AssertionError as e:
            return f"fails, as it must: {str(e)[:150]}"
        finally:
            sys.stderr = err
        raise RuntimeError("the case still passes without the protection")
    return g


def cases():
    ph = lambda *a, **k: lambda: phone(*a, **k)  # noqa: E731
    pc = lambda *a, **k: lambda: whole(*a, **k)  # noqa: E731
    yield "files", files
    yield "window", window
    yield "verdict", judge
    yield "phone: good, dash", ph()
    yield "phone: good, ash", ph(psh="busybox ash")
    yield "phone: rehearsal", lambda: dry()
    yield "phone: rehearsal, cable pulled", lambda: dry(pull_in_rehearsal(80), says="the cable was pulled and came back")
    yield "phone: rehearsal, pulled near its end", lambda: dry(pull_in_rehearsal(270), says="the cable was pulled")
    yield "phone: rehearsal, no vibration", lambda: dry(buzz=NOBUZZ, code=1, says="did not buzz")
    never = dict(person=lambda: Person(never=("Pull",)), want="ended NOT-PULLED", code=1, says="NO RESULT: NOT-PULLED", buzz=(1, 3))
    noback = dict(person=lambda: Person(never=("Plug",)), want="ended LIMIT the cable is out, for 60", code=1, says="NO RESULT: LIMIT", speed=40, buzz=(1, 1, 3))
    noend = dict(sim="v=4.0 stayson frozen", want="ended NO-END", code=4, buzz=(1, 3))
    nonew = dict(sim="v=4.0 nonew", want="ended NO-NEW", code=1, says="NO RESULT: NO-NEW", buzz=(1, 1, 3))
    silent = dict(poll=False, want="ended PC-SILENT", code=1, buzz=None)
    warm = dict(sim="v=4.0 warmout", want="ended LIMIT battery temperature 400", code=1, buzz=(1, 3))
    backon = dict(sim="v=4.0 backon frozen", want="ended NO-END", code=4, buzz=(1, 3))
    early = dict(sim="v=4.0 pull=20", want="ended LIMIT the cable is out", code=1, buzz=(3,))
    soon = dict(person=lambda: Person(plan=[(12, "plug"), (25, "unplug"), (75, "plug")]), buzz=(1, 1, 1, 2))
    loose = dict(person=lambda: Person(plan=[(4, "plug"), (5, "unplug"), (52, "plug"), (58, "unplug"), (62, "plug")]))
    again = dict(sim="v=4.0", code=1, says="NO RESULT: LIMIT the cable is out", want="ended LIMIT the cable is out", buzz=(1, 1, 3))
    icl = dict(sim="v=4.0 icl=20", want="ended LIMIT input limit 14 0a", code=1, buzz=(3,))
    lim = dict(sim="v=4.0 limout", want="ended LIMIT input limit 0a 14", code=1, buzz=(1, 3))
    iclout = dict(sim="v=4.0 iclout")
    weak = dict(sim="v=4.0 weak=0", want="ended NO-CURRENT no charge current in 120 s", code=1, says="NO RESULT: NO-CURRENT", buzz=(3,))
    weak2 = dict(sim="v=4.0 weakagain", want="ended NO-CURRENT no charge current in 120 s of the new", code=1, says="NO RESULT: NO-CURRENT", buzz=(1, 1, 3))
    # everything slow, but each phase within its own limit: only the limit for the whole session ends it
    slow = dict(sim="v=4.0 waits=760 nonew", person=lambda: Person(plan=[(560, "plug")]), want="ended LIMIT 1600 s in all", code=1, speed=40, buzz=(1, 1, 3))

    def make(k, **more):
        k = {**k, **more}
        who = k.pop("person", None)
        return lambda: phone(person=who() if who else None, **k)

    def second_pull(c):
        if "charging on, start 2" in c.log():
            c.ask("unplug")
    yield "phone: never pulled", make(never)
    yield "phone: never plugged back", make(noback)
    yield "phone: charge does not end at the pull", make(noend)
    yield "phone: the same, the controller notices", ph("v=4.0 stayson", "ended FAULT the controller: COULD NOT VERIFY", 4, buzz=(1, 3))
    yield "phone: no new charge", make(nonew)
    yield "phone: rest too high", ph("v=4.085", "ended ENOUGH", 1, "NO RESULT", person=Person(), buzz=(3,))
    yield "phone: rest too high after the replug", ph("v=4.0785", "ended ENOUGH the controller needs no new charge", 1, "NO RESULT", buzz=(1, 1, 3))
    yield "phone: no PC", make(silent)
    yield "phone: battery warm while the cable is out", make(warm)
    yield "phone: charge enable on with the cable out", make(backon)
    yield "phone: cable out before the request", make(early)
    yield "phone: cable out in the new charge", make(again, act=second_pull)
    yield "phone: back too soon, pulled once more", make(soon)
    yield "phone: loose contact", make(loose)
    yield "phone: input limit in effect", make(icl)
    yield "phone: configured input limit, cable out", make(lim)
    yield "phone: input limit in effect, cable out", make(iclout)
    yield "phone: no current", make(weak)
    yield "phone: no current in the new charge", make(weak2)
    yield "phone: everything slow", make(slow)
    yield "phone: watcher killed, cable out", ph(want="session end KILLED", code=4, act=restart, buzz=None)
    # the same with a protection taken out
    cut = lambda name, k, *edits: (f"without: {name}", must_differ(make(k, without=edits)))  # noqa: E731
    yield cut("limit of the pull", never, ("FIRST=45 PULL=120", "FIRST=45 PULL=99999"))
    yield cut("limit of the cable out", noback, ("OUT=35 OUT_MAX=600", "OUT=35 OUT_MAX=99999"))
    yield cut("end at the pull", noend, ("END=10 OUT=35", "END=99999 OUT=35"))
    yield cut("charge enable with the cable out", backon, ("END=10 OUT=35", "END=99999 OUT=35"))
    yield cut("limit of the new charge", nonew, ("NEW=300", "NEW=99999"))
    yield cut("word from the PC", silent, ("START=900 PC_S=120", "START=900 PC_S=99999"))
    yield cut("temperature with the cable out", warm, ("T_MAX=380 T_RISE=60", "T_MAX=990 T_RISE=990"))
    yield cut("request before the pull", early, ("dry-* | replug-pull |", "dry-* | replug-* | replug-pull |"))
    yield cut("time without the cable", soon, ("END=10 OUT=35", "END=10 OUT=5"))
    yield cut("input limit in effect", icl, ("[ $((0x$icl)) -le 10 ]", "[ $((0x$icl)) -le 99 ]"))
    yield cut("configured input limit", lim, ("[ $((0x$lim)) -le 10 ]", "[ $((0x$lim)) -le 99 ]"))
    yield cut("input limit not judged with the cable out", iclout, ("[ $((0x$usb & 0x10)) -eq 0 ] || [ $((0x$icl))", "[ $((0x$icl))"))
    yield cut("current in the first charge", {**weak, "speed": 40}, ("elif [ $((now - first)) -ge $NO_FLOW ]", "elif false"))
    yield cut("current in the new charge", weak2, ("[ $((now - second)) -lt $NO_FLOW ] ||", "true ||"))
    yield cut("limit of the whole session", slow, ("NO_FLOW=120 ALL=1600", "NO_FLOW=120 ALL=99999"))
    yield "without: vibration check of the rehearsal", must_differ(lambda: dry(buzz=NOBUZZ, code=1, says="did not buzz", without=(('note "no buzz $1"', 'note "buzzed $1"'),)))

    on = "charging on, start 1"
    yield "PC: gating", gating
    yield "PC: nobody there", nobody
    yield "PC: rehearsal by Wi-Fi alone", rehearsal
    yield "PC: rehearsal, no vibration", lambda: rehearsal(code=1, want="NOT PASSED: the phone did not buzz", buzz=NOBUZZ)
    yield "PC: rehearsal, Wi-Fi lost", rehearsal_without_wifi
    yield "PC: good, near the upper start limit", pc("v=4.038", "PASSED. off ", 0)
    ready = ("v >= 3850000 && v <= 4040000", "v >= 1 && v <= 9999999")
    high, low = (pc(f"v={v}", "STOPPED: not fit for a start", 1, pc=(ready,)) for v in ("4.0405", "3.8485"))
    yield "PC: second look at the battery, high", high
    yield "PC: second look at the battery, low", low
    yield "PC: good", pc("v=4.0", "PASSED. off ", 0, log="cue 2 Finished")
    yield "PC: good, chimes", pc("v=4.0", "PASSED. off ", 0, args=("sitting", "--chime"), sounds=4)
    yield "PC: never pulled", pc("v=4.0", "NOT PASSED. NO RESULT: NOT-PULLED", 1, person=Person(never=("Pull",)))
    yield "PC: never plugged back", not_back_then_home
    yield "PC: plugged back late", pc("v=4.0", "NOT PASSED. NO RESULT: LIMIT the cable is out", 1, person=Person(plan=[(1000, "plug")]), speed=30, CABLE_S="60", log="phone goes home only with the cable in")
    yield "PC: cable pulled at the end", pc("v=4.0", "NOT PASSED. the settings could not be compared", 1, person=Restless(), CABLE_S="60")
    yield "PC: charge does not end at the pull", pc("v=4.0 stayson", "FAILED. FAILED", 4, stop=True)
    yield "PC: no new charge", pc("v=4.0 nonew", "NOT PASSED. NO RESULT: NO-NEW", 1)
    yield "PC: rest too high", pc("v=4.0785", "NOT PASSED", 1)
    wifi = dict(sim="v=4.0 wifidies", want="NOT PASSED. NO RESULT", code=1, person=lambda: Person(plan=[(200, "plug")]), log="no word from the phone")
    yield "PC: Wi-Fi lost, plugged in later", lambda: whole(**{**wifi, "person": wifi["person"]()}, SAFE_S="60")
    yield "PC: Wi-Fi lost, never plugged in", pc("v=4.0 wifidies", "CHARGING OFF NOT VERIFIED", 4, person=Person(never=("Plug",), plan=[(9999, "plug")]), home=False, stop=True, log="no contact for")
    yield "PC: phone restarts, cable out", pc("v=4.0 crashout", "FAILED. THE PHONE RESTARTED BY ITSELF", 4, person=Person(plan=[(90, "plug")]), stop=True, SILENT_S="20", SAFE_S="60")
    yield "PC: killed while charging", lambda: killed(on)
    yield "PC: killed with the cable out", lambda: killed("cue 0 Cable out", by_own=True)
    yield "PC: one lock", lock_held
    yield "PC: nothing switches it off", handover
    yield "PC: nothing switches it off, cable pulled as told", obeyed
    yield "PC: ends in Motorola's fastboot", in_fastboot
    yield "without: first look at the battery", must_differ(lambda: nobody(ready))
    for v in ("4.0405", "3.8485"):
        yield f"without: second look at the battery, {v} V", must_differ(pc(f"v={v}", "STOPPED: not fit for a start", 1, pc=(ready, ("armed 3850000:4040000", "armed 3800000:4059000"))))
    yield "without: hand-over at once", must_differ(lambda: handover(("(( ! proven )) || return 1     #", "true     #")))
    yield "without: USB for the way out of the rehearsal", must_differ(lambda: rehearsal_without_wifi(("local usbip=$real_usb", "true")))
    yield "without: words for Motorola's fastboot", must_differ(lambda: in_fastboot(("if (( fb )); then tell 3", "if false; then tell 3")))
    yield "without: wait for the cable before the way home", must_differ(pc("v=4.0", "NOT PASSED. NO RESULT: LIMIT the cable is out", 1, person=Person(plan=[(1000, "plug")]), speed=30, CABLE_S="60", pc=(('! cable_in "$h"; then', 'false; then'),)))
    yield "without: settings compared", must_differ(pc("v=4.0", "NOT PASSED. the settings could not be compared", 1, person=Restless(), CABLE_S="60", pc=(("then uncompared=1; log", "then log"),)))
    yield "without: the shared lock", must_differ(lambda: lock_held(('exec 9> "$O/lock"', 'exec 9> "$out/lock"')))
    yield "without: the shared stop file", must_differ(pc("v=4.0 stayson", "FAILED. FAILED", 4, stop=True, pc=(('>> "$O/stop"', '>> "$out/stop"'),)))


def main():
    todo = [(n, f) for n, f in cases() if len(sys.argv) < 2 or any(a in n for a in sys.argv[1:])]
    start, failed = time.monotonic(), 0
    with ThreadPoolExecutor(10) as pool:
        for name, job in [(n, pool.submit(test_pc.timed, f)) for n, f in todo]:
            try:
                got, took = job.result()
                print(f"ok    {took:3.0f} s  {name}{': ' + got if got else ''}", flush=True)
            except Exception as e:
                failed += 1
                print(f"WRONG {name}: {type(e).__name__}: {e}", flush=True)
    print(f"{'FAILED' if failed else 'OK'}: {len(todo) - failed} of {len(todo)} cases of the replug kit in {time.monotonic() - start:.0f} s")
    return bool(failed)


if __name__ == "__main__":
    sandbox.enter()
    sys.exit(main())
