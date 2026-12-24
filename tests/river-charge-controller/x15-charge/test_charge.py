#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The riverX15 charge kit against the made-up phone, with the unchanged river-charge.py: phone script, display verdict and the whole PC script.

The cases of ../own-charge/test_phone.py run on this kit's phone script. New: riverX15's names and modules, the gate, the display as a
finding of its own, the lock and the stop file shared with the other kits, the hand-over to own.sh. Cases named "without: ..." take one of these
out of a scratch copy and must then end otherwise. Runs only in the closed namespace of ../own-charge/sandbox.py. No phone, no sound.
"""
from concurrent.futures import ThreadPoolExecutor
import difflib
import hashlib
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

REPO, KIT = test_phone.REPO, "build/riverX15-charge"
RECORD, X15 = "devices/river/approvals/riverX15-controller-charge.md", "devices/river/approvals/riverX15.md"
MINE = "tests/river-charge-controller/x15-charge"
test_phone.HERE = HERE                                  # its made-up phone
test_phone.FILES[0] = HERE / "own-phone.sh"
test_pc.CALL = test_pc.CALL.replace(str(OWN), str(HERE))      # commands as root reach the same made-up phone
assert str(HERE / "fake.py") in test_pc.CALL
until = test_pc.until


def edit(path, *changes):
    text = path.read_text()
    for a, b in changes:
        if text.count(a) != 1:                          # no AssertionError: must_differ would take it for its proof
            raise ValueError(f"{path.name}: {text.count(a)} times {a!r}")
        text = text.replace(a, b)
    path.write_text(text)


# --- the phone script alone ------------------------------------------------------------------------------------
class Case(test_phone.Case):
    """As there, with modules for riverX15 and the display's verdict beside the other one."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        for name in ("qcom_smbx.ko", "qcom_smbx-hold.ko", "river_pmi632_off.ko"):
            (self.t / name).write_text(fake.DRIVER)

    def verdict(self, kind):
        d = self.root / "evidence"
        d.mkdir()
        for a, b in (("run/river-own/fast.csv", "phone-fast.csv"), ("dev/kmsg", "kernel.txt")):
            if (self.root / a).exists():
                shutil.copy(self.root / a, d / b)
        (d / "log.txt").write_text(self.log())
        r = subprocess.run([sys.executable, "-I", OWN / "own_verdict.py", kind, d], capture_output=True, text=True)
        return r.returncode, r.stdout.strip()


def refused(sim, word, release=fake.TRIAL, module=None):
    """setup refuses before it loads a module."""
    with Case(sim, release=release) as c:
        if module:
            (c.t / "qcom_smbx.ko").write_text(module)
        rc, out = c.do("setup", "armed")
        assert rc == 1 and word in out, out
        assert not (c.root / "sys/module/qcom_smbx").exists() and "insmod" not in ((c.root / "calls").read_text() if (c.root / "calls").exists() else "")


def rest_of_refusals(psh):
    """What test_phone.refusals checks beside the kernel's name, on this kit's phone script."""
    with Case("", psh) as c:
        assert c.do("start", "charge", "x")[0] == 1                 # no setup
        assert c.do("start", "charge", "x;y")[0] == 2 and c.do("poll", "a")[0] == 2 and c.do("nothing")[0] == 2
        rc, out = c.do("setup", "armed")
        assert rc == 0 and "SETUP OK" in out, out
        rc, out = c.do("setup", "armed")
        assert rc == 1 and "a charger module is loaded" in out, out
        log = c.session("dry")
        assert "session end REFUSED the driver is not loaded as this run needs it" in log and "charging on" not in log
        assert c.verdict("dry")[0] == 1


def lowered(old, new, want):
    """A limit that a made-up charge does not reach in time, with a lower number: the watcher ends the charge by it."""
    with Case("v=4.0") as c:
        edit(c.t / "own-phone.sh", (old, new))
        assert c.do("setup", "armed")[0] == 0
        log = c.session("charge")
        assert "charging on" in log and want in log and "charging off verified" in log and c.ask("state") == "False", log[-600:]
        assert c.verdict("charge")[0] == 1


def off_module():
    """The switch-off module of riverX13 does not load on riverX15; the made-up phone knows the difference."""
    for text, want in ((f"{KIT}/off-x15/river_pmi632_off.ko", 0), ("build/river-charge-own/off-x13/river_pmi632_off.ko", 1), ("build/river-charge-own/off-x12/river_pmi632_off.ko", 1)):
        with Case("") as c:
            (c.t / "river_pmi632_off.ko").write_text(text)
            assert subprocess.run([c.root / "bin/insmod", c.t / "river_pmi632_off.ko"], env=c.env).returncode == want, text


# --- the display verdict on made-up samples ----------------------------------------------------------------------
def evidence(spans, before="Discharging none", after="Discharging none", kind="charge"):
    """spans: (samples, 1042, 1006, 1310, gauge, charger)."""
    t, lines = 100, []
    for count, ce, state, cable, gauge, charger in spans:
        for _ in range(count):
            lines.append(f"sample t={t} v=4000000 i=0 temp=270 1042={ce} 1006={state} 1107=0a 110b=95 1310={cable} 1061=06 board=30000 mah=1 state=x gauge={gauge} charger={charger}")
            t += 5
    shown = [f"preflight {before}", *([f"ready {before}"] if kind == "charge" else []), f"postflight {after}"]
    return "\n".join(lines) + "\n", "\n".join(shown) + "\n"


HOLD, ON = ("00", "47", "10", "Not_charging", "Not_charging"), ("01", "43", "10", "Charging", "Charging")
NONE = ("00", "47", "10", "Discharging", "none")


def verdicts():
    def got(kind, log, shown=None):
        with tempfile.TemporaryDirectory() as t:
            Path(t, "log.txt").write_text(log)
            if shown is not None:
                Path(t, "display.txt").write_text(shown)
            r = subprocess.run([sys.executable, "-I", "-B", HERE / "display_verdict.py", kind, t], capture_output=True, text=True)
            return r.returncode, r.stdout.strip()
    good = [(20, *HOLD), (400, *ON), (360, *HOLD)]
    said = lambda gauge, charger="Charging", state="43", ce="01": (ce, state, "10", gauge, charger)  # noqa: E731
    one = [(20, *HOLD), (100, *ON), (1, *said("Discharging")), (100, *ON), (100, *HOLD)]
    for name, code, word, args in (
            ("good", 0, "DISPLAY OK: charging: Charging in all 398 samples; held: Not charging in all 378 samples", evidence(good)),
            ("rehearsal", 0, "DISPLAY OK: no driver: Discharging in all 48", evidence([(48, *NONE)], kind="rehearse")),
            ("rehearsal, Not charging", 4, "the gauge said Not charging", evidence([(48, "00", "47", "10", "Not_charging", "none")], kind="rehearse")),
            ("as riverX13", 4, "the gauge said Discharging", evidence([(20, *said("Discharging", "Not_charging", "47", "00")), (50, *said("Discharging")), (50, *HOLD)])),
            ("only a link", 4, "held: the gauge said Charging", evidence([(20, *HOLD), (50, *ON), (50, *said("Charging", "Not_charging", "47", "00"))])),
            ("Full by the charger, state 5", 0, "DISPLAY OK", evidence([(20, *HOLD), (50, *ON), (50, *said("Not_charging", "Full", "45", "00"))])),
            ("Full shown", 4, "the gauge said Full", evidence([(20, *HOLD), (50, *ON), (50, *said("Full", "Full", "45", "00"))])),
            ("mixed at the change", 0, "DISPLAY OK", evidence([(20, *HOLD), (1, *said("Not_charging")), (50, *ON), (1, *said("Charging", "Charging", "47", "00")), (50, *HOLD)])),
            ("one reading of Discharging", 0, "else single readings of Discharging", evidence(one)),
            ("two in a row", 4, "wrong in 2 of", evidence([(n + (n == 1), *x) for n, *x in one])),
            ("one reading of Full", 4, "the gauge said Full", evidence([(n, *(said("Full") if n == 1 else x)) for n, *x in one])),
            ("many single ones", 4, "wrong in", evidence([(20, *HOLD), *[x for _ in range(20) for x in ((5, *ON), (1, *said("Discharging")))], (5, *ON), (50, *HOLD)])),
            ("not charged", 1, "DISPLAY NOT SHOWN: charging: only 0", evidence([(50, *HOLD)])),
            ("not held long enough", 1, "held: only 9", evidence([(50, *ON), (10, *HOLD)])),
            ("held before the charge only", 1, "held after the charge: only 0", evidence([(20, *HOLD), (50, *ON)])),
            ("ended early", 1, "DISPLAY NOT SHOWN: held after the charge: only 9", evidence([(20, *HOLD), (50, *ON), (10, *HOLD)])),
            ("just enough after the charge", 0, "DISPLAY OK", evidence([(20, *HOLD), (50, *ON), (11, *HOLD)])),
            ("charged twice, ended early", 1, "held after the charge: only 4", evidence([(20, *HOLD), (50, *ON), (50, *HOLD), (50, *ON), (5, *HOLD)])),
            ("ended early and wrong", 4, "DISPLAY WRONG: held", evidence([(20, *HOLD), (50, *ON), (5, *said("Charging", "Not_charging", "47", "00"))])),
            ("gauge not readable", 1, "could not be read", evidence([(20, *HOLD), (50, *said("none")), (50, *HOLD)])),
            ("Charging without the driver", 4, "postflight, without the driver: gauge Charging", evidence(good, after="Charging none")),
            ("supply left", 4, "charger Not charging", evidence(good, after="Discharging Not_charging")),
            ("supply gone", 4, "supply was gone", evidence([*good, (30, *NONE)])),
            ("not read without the driver", 1, "preflight, without the driver: not read", evidence(good, before="none none")),
            ("without display.txt", 1, "postflight, without the driver: not read", (evidence(good)[0],)),
            ("riverX13's samples", 1, "only 0 steady", (re.sub(" gauge=.*", "", evidence(good)[0]), evidence(good)[1])),
            ("a broken line", 1, "does not parse", (evidence(good)[0].replace("1006=43", "1006=zz", 1), evidence(good)[1])),
            ("empty", 1, "NOT SHOWN", ("", ""))):
        r = got("rehearse" if name.startswith("rehearsal") else "charge", *args)
        assert r[0] == code and word in r[1], (name, r)
    assert got("x", "")[0] == 1


# --- files ------------------------------------------------------------------------------------------------------------
def files():
    """What the copy changes; that charge.sh keeps own.sh's numbers; no sound; sums and record."""
    a, b = ((p / "own-phone.sh").read_text().splitlines() for p in (OWN, HERE))
    diff = [x for x in difflib.ndiff(a, b) if x[:2] in ("- ", "+ ")]
    gone = [x[2:].strip()[:32] for x in diff if x[0] == "-"]
    assert gone == ["TRIAL=7.1.3-riverX13-g5d3b9cbe9efd"[:32], 'note "sample t=$now v=$v i=$i temp=$t'[:32]], gone
    new = [x[2:].strip() for x in diff if x[0] == "+" and not x[2:].strip().startswith("#")]
    assert new[1:4] == ["shown() { # FILE: the status a supply shows, as one word", 'w=$(cat "$1/status" 2>/dev/null) || w=', """echo "${w:-none}" | tr ' ' _"""], new
    assert new[4] == "}" and new[0] == f"TRIAL={fake.TRIAL}", new
    assert new[6:] == ["ko=$S/usr/lib/modules/$TRIAL/kernel/drivers/power/supply/qcom_smbx.ko",
                       '[ -s "$ko" ] && [ "$(sha256sum < "$ko")" = "$(sha256sum < "$T/qcom_smbx.ko")" ] || no "the driver is not the one of the image"'], new
    old_line, new_line = (next(x for x in t if "sample t=$now" in x) for t in (a, b))
    assert new_line == old_line[:-1] + ' gauge=$(shown "$Q") charger=$(shown "$S/sys/class/power_supply/pmi632-charger")"' and new_line.strip() == new[5], new_line
    # the word of the display is used in that line only
    text = "\n".join(b)
    assert text.count("$(shown ") == new_line.count("$(shown ") == 2 and not re.search(r"\$\{?(gauge|charger)\b", text)
    own, mine = ((REPO / x).read_text() for x in ("build/river-charge-own/own.sh", f"{KIT}/charge.sh"))
    line = "charge) on_trial armed 3850000:4075000 charge 14600 charge ;;"
    assert line in own.splitlines() and line in mine.splitlines()
    assert "|| return\n" in own and "on_trial unarmed \"\" dry 420 dry" in own
    import test_quiet
    code = "\n".join(x for x in mine.splitlines() if not re.match(r"\s*#", x))
    assert not test_quiet.WORDS.search(code) and "alarm.sh" not in code and "river_arm" not in code
    for f in (HERE / "own-phone.sh", HERE / "display_verdict.py", REPO / KIT / "sums.sh", REPO / KIT / "build-modules.sh"):
        assert not test_quiet.WORDS.search(f.read_text()), f
    for f in ("charge.sh", "sums.sh", "build-modules.sh"):
        subprocess.run(["bash", "-n", REPO / KIT / f], check=True)
    for shell in (["dash"], ["busybox", "ash"]):
        subprocess.run([*shell, "-n", HERE / "own-phone.sh"], check=True)
    sums = (REPO / KIT / "SHA256SUMS").read_text()
    listed = "".join(x for x in sums.splitlines(True) if "alarm.sh" not in x)      # that one cannot be read here
    subprocess.run(["sha256sum", "-c", "--quiet"], input=listed, text=True, cwd=REPO, check=True)
    assert set((REPO / "build/river-charge-own/SHA256SUMS").read_text().splitlines()) < set(sums.splitlines())
    known = (REPO / X15).read_text()
    for x in (fake.DRIVER, f"build/riverX15/out/accept/ramboot-{fake.TRIAL}.img"):
        assert next(y.split()[0] for y in sums.splitlines() if y.endswith(x)) in known, x
    draft = (REPO / KIT / "record-draft.md").read_text()
    assert "\nApproval: pending\n" in draft and all(x in draft for x in sums.splitlines())


def renamed():
    """The three functions of own.sh after the change of names: nothing else in them has changed."""
    head = (REPO / KIT / "charge.sh").read_text().split("\nkeep() {", 1)[0].replace('$(dirname "$(realpath "$0")")', str(REPO / KIT))
    show = "declare -f off_there on_trial ending"
    # $0 decides where own.sh goes; here a name in the kit's folder
    mine = subprocess.run(["bash", "-c", f"{head}\n{show}", str(REPO / KIT / "charge.sh")], capture_output=True, text=True, check=True).stdout.splitlines()
    own = subprocess.run(["bash", "-c", '. <(sed \'/^mkdir -p "$out"$/,$d\' build/river-charge-own/own.sh); ' + show, str(REPO / KIT / "charge.sh")],
                         capture_output=True, text=True, check=True, cwd=REPO).stdout.splitlines()
    assert len(own) == len(mine) > 100
    changed = [(x.strip(), y.strip()) for x, y in zip(own, mine) if x != y]
    assert len(changed) == 5, changed
    assert all("X13" not in y.replace("riverX13-ceiling", "") and "x13" not in y and "/hold/" not in y for _, y in changed)
    assert sum("off-x15" in y for _, y in changed) == 2


# --- the whole PC script ----------------------------------------------------------------------------------------------
class Desk(test_pc.Desk):
    """The made-up PC with both kits, their records and what has passed."""

    def __init__(self, sim="", speed=40, pc=(), **env):
        super().__init__(sim, (), speed=speed, **env)
        self.names = [x.split(maxsplit=1)[1] for x in (REPO / KIT / "SHA256SUMS").read_text().splitlines()]
        for name in self.names:
            f = self.pc / name
            if not f.exists():
                f.parent.mkdir(parents=True, exist_ok=True)
                if f.suffix in (".img", ".ko"):
                    f.write_text(name)
                else:
                    shutil.copy(REPO / name, f)
        self.own_state, self.state = self.state, self.pc / KIT / "state"
        self.state.mkdir()
        (self.own_state / "passed-charge").write_text(self.kit + "\n")
        edit(self.pc / KIT / "charge.sh", *pc)
        self.seal()

    def seal(self, approval="approved", passed="**Passed on 2026-12-24, x**"):
        self.list = "".join(f"{hashlib.sha256((self.pc / n).read_bytes()).hexdigest()}  {n}\n" for n in self.names)
        (self.pc / KIT / "SHA256SUMS").write_text(self.list)
        (self.pc / RECORD).write_text(f"Approval: {approval}\n{self.list}")
        (self.pc / X15).write_text("\n".join(x for x in self.list.splitlines() if "build/riverX15/" in x) + f"\n{passed}\n")
        (self.state / "passed-rehearse").write_text(hashlib.sha256(self.list.encode()).hexdigest() + "\n")

    def start(self, *args):
        return subprocess.Popen([self.pc / KIT / "charge.sh", *args], env=self.env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

    def own(self, *args):
        return super().start(*args)

    def release(self):
        return (self.root / "proc/sys/kernel/osrelease").read_text().strip()

    def unsafe(self):
        f = self.root / "sim/unsafe"
        return f.read_text().splitlines() if f.exists() else []


def whole(command, sim, want, code, display="DISPLAY OK", stop=None, home=True, log="", unsafe=(), asked=False, speed=40, pc=(), **env):
    with Desk(sim, speed, pc, **env) as c:
        if command == "rehearse":
            (c.state / "passed-rehearse").unlink()
        rc, result = c.run(command)
        assert rc == code and want in result and log in c.text(), (rc, result, c.text()[-1500:])
        assert c.text().rstrip().endswith(f"FINAL {command}: {result.strip()}")
        assert (c.state / f"passed-{command}").exists() == (code == 0)
        assert (c.own_state / "stop").exists() == (code == 4 if stop is None else stop) and not (c.state / "stop").exists()
        said = c.text(f"{command}.display")
        assert (display in said and said.strip() in result) if display else not said, (display, said)
        assert c.unsafe() == list(unsafe), c.unsafe()
        assert not c.text("asked") and (c.own_state / "asked").exists() == asked
        if home:
            assert c.release() == fake.DAILY and c.ask("state") == "False"
        assert "qcom_smbx-hold" not in c.calls()
        return result.strip()[:420]


def gating():
    """Every refusal comes before the first contact with the phone."""
    with Desk("v=4.0") as c:
        def no(word, *commands):
            for command in commands or ("rehearse", "charge"):
                for args in ((command,), ("check", command)):
                    rc, _ = c.run(*args)
                    assert rc == 1 and word in c.out, (args, c.out)
            assert not c.calls(), c.calls()
        assert c.run("check", "charge")[0] == 0 == c.run("check", "rehearse")[0]
        for x in ("pending", "not approved", "approvedx"):
            c.seal(x)
            no("does not say 'Approval: approved'")
        (c.pc / RECORD).unlink()
        no("does not say 'Approval: approved'")
        c.seal()
        (c.pc / RECORD).write_text("Approval: approved\n" + c.list.split("\n", 1)[1])
        no("does not name the file")
        c.seal(passed="It ran once.")
        no("has no passed acceptance")
        for part in ("qcom_smbx.ko", ".img"):
            c.seal()
            f = c.pc / X15
            f.write_text("\n".join(x for x in f.read_text().splitlines() if not x.endswith(part)))
            no("does not name build/riverX15/")
        c.seal()
        (c.state / "passed-rehearse").write_text("another kit")
        no("'rehearse' has not passed with these files", "charge")
        c.seal()
        for text in ("another kit", ""):
            (c.own_state / "passed-charge").write_text(text)
            no("'own.sh charge' has not passed with these files")
        (c.own_state / "passed-charge").write_text(c.kit)
        (c.own_state / "stop").write_text("some reason")
        no("until this is understood: some reason", "charge")
        assert c.run("check", "rehearse")[0] == 0           # as own.sh: a rehearsal may show that the cause is gone
        (c.own_state / "stop").unlink()
        for name in (fake.DRIVER, f"{KIT}/off-x15/river_pmi632_off.ko", f"{MINE}/own-phone.sh", f"{MINE}/display_verdict.py", "devices/river/fixes/charge/river-charge.py"):
            old = (c.pc / name).read_text()
            (c.pc / name).write_text(old + "\n")
            no("not the recorded one")
            (c.pc / name).write_text(old)
        f = c.pc / "build/river-charge-own/SHA256SUMS"
        f.write_text(f.read_text().replace(f.read_text()[:64], "0" * 64))
        (c.own_state / "passed-charge").write_text(hashlib.sha256(f.read_bytes()).hexdigest())
        no("SHA256SUMS has changed")
        f.write_text(c.sums)
        (c.own_state / "passed-charge").write_text(c.kit)
        for args in (("x",), (), ("charge", "x"), ("rehearse", "x"), ("check", "safe"), ("check",), ("safe", "x"), ("chip-timer",), ("reset-cable-in",), ("guard", "1")):
            assert c.start(*args).wait(20) == 2, args
        # one lock for all kits
        lock = subprocess.Popen(["flock", c.own_state / "lock", "sleep", "30"], start_new_session=True)
        time.sleep(0.3)
        assert c.run("charge")[0] == 5 and c.run("safe")[0] == 5 and not c.calls()
        os.killpg(lock.pid, signal.SIGKILL)
        lock.wait()
        # another own.sh than the known one: nothing of it is used
        edit(c.pc / "build/river-charge-own/own.sh", ("$K/hold/qcom_smbx.ko", "$K/held/qcom_smbx.ko"))
        assert c.start("safe").wait(20) == 1 and not c.calls()


def lock_held(*pc):
    """While this kit works, own.sh cannot: also not its "safe"."""
    with Desk("v=4.0", 25, pc) as c:
        p = c.start("charge")
        until(lambda: "session start" in c.text())
        assert c.own("safe").wait(60) == 5
        p.send_signal(signal.SIGTERM)
        rc, result = c.finish(p, "charge")
        assert rc != 0 and "the PC script was stopped" in result and c.ask("state") == "False" and c.release() == fake.DAILY and not c.unsafe(), (rc, result)
        return result.strip()[:200]


def killed():
    """kill -9 on charge.sh while it charges: the phone ends it by itself; "safe" of either kit then says so, "safe home" goes back."""
    with Desk("v=4.0", 25) as c:
        p = c.start("charge")
        until(lambda: "charging on, start 1" in c.text())
        p.kill()
        p.communicate()
        until(lambda: "session end" in c.log(), 60)
        assert "ended PC-SILENT" in c.log() and c.ask("state") == "False" and "charging off verified" in c.log()
        assert "RUNNING" in (c.state / "charge.result").read_text()
        q = c.own("safe")
        assert "FINAL safe: charging is off" in q.communicate(timeout=60)[0] and q.returncode == 0
        assert c.run("safe")[0] == 0 and c.release() == fake.TRIAL
        rc, _ = c.run("safe", "home")
        assert rc == 0 and "FINAL safe: charging is off" in c.out and c.release() == fake.DAILY and not c.unsafe(), (rc, c.out)


def killed_wifi_only(*pc):
    """kill -9 while it charges and USB is dead: own.sh has this run's Wi-Fi address, not the one of its own last run."""
    with Desk("v=4.0 nousb=60", 25, pc) as c:
        (c.own_state / "wifi").write_text("198.51.100.9\n")
        p = c.start("charge")
        until(lambda: "charging on, start 1" in c.text())
        p.kill()
        p.communicate()
        until(lambda: "session end" in c.log(), 60)
        assert (c.own_state / "wifi").read_text() == c.text("wifi") != "", "own.sh has another Wi-Fi address"
        q = c.own("safe")
        assert "FINAL safe: charging is off" in q.communicate(timeout=60)[0] and q.returncode == 0
        assert c.ask("state") == "False" and not c.unsafe()


def watcher_killed():
    """kill -9 on the phone's watcher: the PC notices, says so and allows no more charging."""
    with Desk("v=4.0") as c:
        p = c.start("charge")
        until(lambda: "charging on, start 1" in c.text())
        os.killpg(int((c.root / "sim/pid-river-own-watch").read_text()), signal.SIGKILL)
        rc, result = c.finish(p, "charge", 60)
        assert rc == 4 and "the watcher died (KILLED)" in result and (c.own_state / "stop").read_text().startswith("riverX15: "), (rc, result)
        assert c.ask("state") == "False" and c.release() == fake.DAILY


def handover(*pc):
    """Nothing switches it off, the cable is in: own.sh takes over with its own proof and its own alarm (a stub). One way out here, one there."""
    with Desk("v=4.0 warm=60 stuck=4 keepmodule", 25, pc) as c:
        rc, result = c.run("charge")
        assert rc == 4 and "ALARM: IT STILL CHARGES, pull the cable" in result and (c.own_state / "stop").exists(), (rc, result)
        assert c.text().count(" way out on ") == 1, "another way out before the hand-over"
        assert not c.text("charge.display"), "the display was judged while it charges"
        until(lambda: (c.own_state / "run.log").exists() and "FINAL safe: IT STILL CHARGES" in (c.own_state / "run.log").read_text(), 90)
        assert len((c.own_state / "asked").read_text().splitlines()) == 1
        assert (c.own_state / "run.log").read_text().split("ALARM:")[0].count(" way out on ") == 1


def stopped_while_judging(*pc):
    """A signal while the display is judged must not cut own.sh's ending short: the phone still goes home."""
    slow = "import sys, time, pathlib\npathlib.Path(sys.argv[2], 'judging').touch()\ntime.sleep(3)\nprint('DISPLAY OK: x')\n"
    with Desk("v=4.0 warm=60", 25, pc) as c:
        (c.pc / MINE / "display_verdict.py").write_text(slow)
        edit(c.pc / KIT / "charge.sh", ("log \"$words\"\n", "log \"$words\"\n\taway=1\n"))         # as if the way home were still to come
        c.seal()
        p = c.start("charge")
        until(lambda: list(c.state.glob("*/judging")), 100)
        p.send_signal(signal.SIGTERM)
        rc, result = c.finish(p, "charge")
        assert rc == 1 and "FINAL charge: NOT PASSED" in c.text() and "RUNNING" not in result and "DISPLAY OK" in result, (rc, result)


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
    pc = lambda *a, **k: lambda: whole(*a, **k)  # noqa: E731
    yield "files", files
    yield "renamed functions", renamed
    yield "display verdict", verdicts
    test_phone.Case = Case
    for name, f in test_phone.cases():
        if not name.startswith("refusals"):             # they look for riverX13's name
            yield f"phone: {name}", f
    yield "phone: refuses riverX12", lambda: refused("", "not on 7.1.3-riverX15", fake.DAILY)
    yield "phone: refuses riverX13", lambda: refused("", "not on 7.1.3-riverX15", "7.1.3-riverX13-g5d3b9cbe9efd")
    yield "phone: refuses another driver in the image", lambda: refused("imagedriver", "not the one of the image")
    yield "phone: refuses riverX13's driver", lambda: refused("", "not the one of the image", module="build/river-charge-controller/module/qcom_smbx.ko")
    yield "phone: switch-off modules", off_module
    for psh in test_phone.SHELLS:
        yield f"phone: other refusals, {psh}", lambda psh=psh: rest_of_refusals(psh)
    yield "phone: mAh, limit lowered", lambda: lowered("MAH=900 ", "MAH=20 ", "ended LIMIT 20 mAh")
    yield "phone: 3 h, limit lowered", lambda: lowered("SECS=10800 ", "SECS=240 ", "ended LIMIT 240 s")

    good, warm = "PASSED. the controller started by itself", "NOT PASSED. ENDED: LIMIT battery temperature"
    yield "PC: gating", gating
    yield "PC: rehearse", pc("rehearse", "v=4.05", "PASSED. rehearsal without charging", 0, speed=20)
    yield "PC: rehearse, display wrong without the driver", pc("rehearse", "v=4.05 early", "PASSED. rehearsal", 0, "DISPLAY WRONG: no driver: the gauge said Not charging", speed=20)
    yield "PC: rehearse, another driver in the image", pc("rehearse", "v=4.05 imagedriver", "STOPPED: setup", 1, "", log="REFUSED: the driver is not the one of the image")
    yield "PC: image does not start", pc("rehearse", "v=4.05 noimage", "NOT PASSED. STOPPED: image boot", 1, "")
    yield "PC: charge", pc("charge", "v=4.07", good, 0)
    yield "PC: charge, single readings of Discharging", pc("charge", "v=4.07 glitch", good, 0)
    # a wrong display: the charge passes, the finding is there
    yield "PC: charge, display as riverX13", pc("charge", "v=4.07 nofix", good, 0, "DISPLAY WRONG: charging: the gauge said Discharging")
    yield "PC: charge, display only linked", pc("charge", "v=4.07 linkonly", good, 0, "DISPLAY WRONG: held: the gauge said Charging")
    yield "PC: charge, display sticks", pc("charge", "v=4.07 sticky", good, 0, "DISPLAY WRONG: held: the gauge said Charging")
    yield "PC: charge, display says Full", pc("charge", "v=4.07 full", good, 0, "DISPLAY WRONG: held: the gauge said Full")
    yield "PC: charge, display not readable", pc("charge", "v=4.07 nogauge", good, 0, "DISPLAY NOT SHOWN: charging: the gauge's status could not be read")
    yield "PC: charge, display wrong after the unload", pc("charge", "v=4.07 left", good, 0, "DISPLAY WRONG: postflight, without the driver: gauge Not charging")
    # a wrong display does not keep a charge going, and a right one does not hide a wrong charge
    yield "PC: battery warm, display wrong", pc("charge", "v=4.0 warm=60 linkonly", warm, 1, "DISPLAY WRONG: held")
    yield "PC: driver's own stop, display right", pc("charge", "v=4.0 warm=90 stuck=1", "FAILED. FAILED: 0 to the driver did not switch off", 4, "DISPLAY", speed=20)
    yield "PC: too full", pc("charge", "v=4.08", "NOT PASSED. STOPPED: not fit for a start", 1, "")
    yield "PC: USB dies", pc("charge", "v=4.0 nousb=30 warm=90", warm, 1, "DISPLAY")
    yield "PC: both links die", pc("charge", "v=4.0 netdown=30", "On riverX15 the driver's stop and the chip's timer remain", 4, "", home=False, log="no contact for")
    yield "PC: phone crashes", pc("charge", "v=4.0 crash=60", "FAILED. THE PHONE RESTARTED BY ITSELF", 4, "DISPLAY")
    yield "PC: settings differ", pc("charge", "v=4.0 warm=60 settings", "BUT settings differ after the unload", 4, "DISPLAY")
    yield "PC: module stays", pc("charge", "v=4.0 warm=60 keepmodule", "the driver does not unload", 4, "DISPLAY", home=False)
    yield "PC: ends in Motorola's fastboot", pc("charge", "v=4.0 warm=60 stuck=4", "CHARGING IS NOT RULED OUT: the phone is in Motorola's fastboot", 4, "DISPLAY", home=False, unsafe=["reboot, charge enable on"])
    yield "PC: switched off by riverX15's module", pc("charge", "v=4.0 warm=60 stuck=3", "what did: the module that only switches off", 4, "DISPLAY")
    yield "PC: way home stops in fastboot", pc("rehearse", "v=4.05 homefb", "PASSED. rehearsal", 0, log="out of fastboot, try 1", speed=20)
    yield "PC: killed while charging", killed
    yield "PC: killed while charging, Wi-Fi only", killed_wifi_only
    yield "PC: one lock", lock_held
    yield "PC: watcher killed", watcher_killed
    yield "PC: nothing switches it off", handover
    yield "PC: signal while the display is judged", stopped_while_judging
    # the same with a protection or a change taken out
    drv = ('driver=build/riverX15/out/modstage/lib/modules/$trial/kernel/drivers/power/supply/qcom_smbx.ko\n', '')
    seen = ('for f in $trial_img $driver;', 'for f in $trial_img;')
    yield "without: riverX15's driver", must_differ(pc("rehearse", "v=4.05", "PASSED. rehearsal", 0, pc=(drv, seen)))
    names = ('"s|\\$K/off-x13/|$X/off-x15/|g"', '"s|\\$K/off-x13/|\\$K/off-x13/./|g"'), ('[[ $(places "$named") == 1 &&', '[[ $(places "$named") == 3 &&')
    yield "without: riverX15's switch-off module", must_differ(pc("rehearse", "v=4.05", "PASSED. rehearsal", 0, pc=names))
    yield "without: riverX15's name", must_differ(pc("rehearse", "v=4.05", "PASSED. rehearsal", 0, pc=(("trial=7.1.3-riverX15-gdfd7223a42f1\n", ""), ("trial_img=build/riverX15/out/accept/ramboot-$trial.img", "trial_img=build/riverX15/out/accept/ramboot-7.1.3-riverX15-gdfd7223a42f1.img"),
                                                                                               ("/modules/$trial/", "/modules/7.1.3-riverX15-gdfd7223a42f1/"))))
    yield "without: the shared lock", must_differ(lambda: lock_held(('exec 9> "$O/lock"', 'exec 9> "$out/lock"')))
    yield "without: the shared stop file", must_differ(pc("charge", "v=4.0 warm=60 settings", "BUT settings differ after the unload", 4, "DISPLAY", pc=(('>> "$O/stop"', '>> "$out/stop"'),)))
    yield "without: the Wi-Fi address for own.sh", must_differ(lambda: killed_wifi_only(('cp "$out/wifi" "$O/wifi" || log', 'true || log')))
    yield "without: hand-over at once", must_differ(lambda: handover(("(( ! proven )) || return 1     #", "true     #")))
    yield "without: hand-over", must_differ(lambda: handover(('exec "$2" safe', 'true')))
    yield "without: no display while it charges", must_differ(lambda: handover(("if (( ! live )) && [[", "if [[")))
    yield "without: signals held back", must_differ(lambda: stopped_while_judging(("trap '' INT TERM HUP PIPE  ", "true  ")))
    yield "without: display after the unload", must_differ(pc("charge", "v=4.07 left", good, 0, "DISPLAY WRONG: postflight", pc=(("ready.txt | postflight.txt)", "ready.txt)"),)))
    yield "without: the charge's result kept", must_differ(pc("charge", "v=4.07 nofix", good, 0, "DISPLAY WRONG", pc=(("(exit $rc); own_ending", "own_ending"), ('verdict="${verdict:+$verdict. }$words"\n', 'verdict="${verdict:+$verdict. }$words"; [[ $words != *WRONG* ]]\n'))))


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
    print(f"{'FAILED' if failed else 'OK'}: {len(todo) - failed} of {len(todo)} cases of the riverX15 charge kit in {time.monotonic() - start:.0f} s")
    return bool(failed)


if __name__ == "__main__":
    if not (REPO / KIT / "SHA256SUMS").exists():
        sys.exit("SKIPPED: no kit here")
    sandbox.enter()
    sys.exit(main())
