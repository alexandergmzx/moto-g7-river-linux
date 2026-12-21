#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The sitting window of the cutoff test (build/handson/pc/sitting-cutoff.py), on the PC only.

It runs from a scratch tree with a made-up flow script, then with the real one and test_pc.py's
made-up phone. No phone, no sound, no display: ssh, fastboot, paplay and spd-say are replaced,
and the real window class runs on a stand-in for tkinter. Checked: nothing starts while a record
is pending; the rule is on the screen at the start and during the pulse; an alarm stays; no
verdict is shown; a lost window ends the script, which then warns by itself.
"""
from pathlib import Path
import contextlib
import importlib.util
import io
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import types

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent.parent
sys.path.insert(0, str(HERE))
import test_cutoff  # noqa: E402
import test_pc  # noqa: E402

PANE = REPO / "build/handson/pc"
FLOW = r'''#!/bin/bash
# made-up watchdog-cutoff.sh: what it prints depends on the file "case"
cd "$(dirname "$0")/../.." || exit 1
echo "$*" >> calls
log() { echo "$(date -u +%FT%TZ) $*"; }
grep -q '^Approval: approved' record || { log "STOPPED: record does not say 'Approval: approved'"; exit 1; }
case $1 in
gate) log "gate: both records allow the pulse"; exit 0 ;;
ready) [[ $(cat case) != notready ]]; exit ;;
esac
[[ "$*" == "go seated" ]] || exit 9
echo "QUIET=${QUIET:-unset}" >> calls
alarm() { log "ALARM: $1. Cable out, and it stays out"; echo "pccue 3 pull the cable out and leave it out"; }
trap 'trap "" TERM; echo warned >> calls; alarm "the PC script was stopped"; exit 1' TERM
echo "pccue 0 Charging for 35 s now. Rest your hand next to the plug, do not hold it. Pull it only at 3 chimes"
[[ $(cat case) == early ]] && { echo "pccue 3 Stopped. Leave the phone as it is, nothing to do. I will look at it"; exit 1; }
log "load: pulse"
case $(cat case) in
die) exit 1 ;;
refused) log "STOPPED: the load did not start, or its answer was lost" ;;&
refused | lost)
	echo "pccue 0 Reading the phone and restarting it. Nothing to do, leave the cable in"; sleep 2
	echo "pccue 3 Stopped. Leave the phone as it is, nothing to do. I will look at it"; exit 1 ;;
hang) echo hanging >> calls; while :; do sleep 0.1; done ;;
alarm | lie) alarm "no word from the phone during the pulse" ;;
esac
log "pulse: CUTOFF SEEN: battery current at zero 8.0 s after the bark"
echo "pccue 0 CUTOFF SEEN: battery current at zero 8.0 s after the bark"
[[ $(cat case) == alarm ]] && { echo "pccue 3 Stopped. Keep the cable out. I will look at it"; exit 3; }
echo "pccue 1 unplug"; sleep 1
echo "pccue 1 plug it back in"; echo plugged >> calls
echo "pccue 0 Reading the phone and restarting it. Nothing to do, leave the cable in"
echo "pccue 2 done"
[[ $(cat case) == nocutoff ]] && exit 5
exit 0
'''


def count(seconds):
    """The window's elapsed counter, minutes:seconds."""
    return f"{seconds // 60}:{seconds % 60:02d}"


def scratch(root, case="good", approval="approved"):
    t = Path(tempfile.mkdtemp(dir=root))
    (t / "build/river-charger").mkdir(parents=True)
    add_window(t)
    flow = t / "build/river-charger/watchdog-cutoff.sh"
    flow.write_text(FLOW)
    flow.chmod(0o755)
    (t / "case").write_text(case)
    (t / "record").write_text(f"Approval: {approval}\n")
    (t / "calls").write_text("")
    return t


def add_window(t):
    (t / "build/handson/pc").mkdir(parents=True)
    for f in ("sitting.py", "sitting-cutoff.py", *(x.name for x in PANE.glob("checks*.py"))):
        shutil.copy(PANE / f, t / "build/handson/pc")


def load(t):
    sys.path.insert(0, str(t / "build/handson/pc"))
    spec = importlib.util.spec_from_file_location("sitting_cutoff", t / "build/handson/pc/sitting-cutoff.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    assert m.sitting.REPO == t
    return m


def play(m, t, *answers):
    """One sitting in tree t; returns the screen history and the calls of the flow script."""
    seen, left, sounds = [], list(answers), []

    class Screen:
        def show(self, where=None, now=None, steps=None, colour=None):
            seen.append(("show", where, now, steps, colour))

        def ask(self, buttons, default=None, entry=False):
            seen.append(("ask", buttons))
            return left.pop(0), ""

    class Fake(m.Pane, Screen):
        def rule(self, on):
            seen.append(("rule", on))

        def seconds(self, n):
            seen.append(("seconds", n))

        def big_alarm(self):
            seen.append(("big",))

    m.sitting.REPO = t
    m.sitting.pc_cue = lambda n, word: sounds.append(word)
    ui = Fake()
    m.run(ui)
    assert not left, left
    calls = t / "calls"
    return types.SimpleNamespace(seen=seen, sounds=sounds, ui=ui, calls=calls.read_text() if calls.exists() else "",
                                 now=[x[2] for x in seen if x[0] == "show" and x[2]],
                                 last=[x for x in seen if x[0] == "show"][-1])


def rule_during(r, words):
    """Was the rule on the screen when these words came?"""
    on = False
    for x in r.seen:
        if x[0] == "rule":
            on = x[1]
        elif x[0] == "show" and x[2] and x[2].startswith(words):
            return on
    raise AssertionError((words, r.now))


def check_flow(root, m):
    go = "Heard it, ready"
    # the record is pending: no Ready, no "go", however often it is tried
    t = scratch(root, approval="pending")
    r = play(m, t, "Retry", "Retry", "Skip this check")
    assert "go" not in r.calls and r.calls.split() == ["gate"] * 3, r.calls
    assert not any(x[0] == "ask" and go in x[1] for x in r.seen) and "Nothing was run" in r.last[2]
    # it closes between the check and the click: the script refuses, and nothing looks like charging
    t = scratch(root)
    real = m.requirements
    m.requirements = lambda ui, part: real(ui, part) and bool((t / "record").write_text("Approval: pending\n"))
    r = play(m, t, go)
    m.requirements = real
    assert "QUIET" not in r.calls and "Stopped" in r.last[2] and not any(x.startswith("Charging") for x in r.now)
    # the phone is not ready
    r = play(m, scratch(root, "notready"), "Skip this check")
    assert "go" not in r.calls and any("not ready yet" in x for x in r.now)
    # whole runs; sound stays on whatever the environment says
    os.environ["QUIET"] = "1"
    for case in ("good", "nocutoff"):
        r = play(m, scratch(root, case), "Not yet", go)
        assert "QUIET=unset" in r.calls and r.sounds == ["test", "test"]
        assert rule_during(r, "Do the lines") and rule_during(r, "Getting ready") and rule_during(r, "Charging.")
        assert r.now[r.now.index("Running: follow the buzzes") + 1].startswith("Getting ready")
        assert not rule_during(r, "Unplug") and not r.ui.alarmed and ("big",) not in r.seen
        assert "Unplug" in r.now and "Plug it back in" in r.now and "not a result yet" in r.last[2], r.now
        assert r.last[4] == "#333"
        text = repr(r.seen).lower()
        assert not any(x in text for x in ("cutoff seen", "passed", "success")), text
        assert len(list((m.sitting.REPO / "build/river-charger/watchdog-cutoff").glob("window-*.log"))) == 1
    del os.environ["QUIET"]
    r = play(m, scratch(root, "early"), go)
    assert "Stopped" in r.last[2] and not r.ui.alarmed
    # alarms: they stay, and no "plug it back in" follows, not even from a script that gets it wrong ("lie")
    r = play(m, scratch(root, "alarm"), go)
    assert r.ui.alarmed and r.last[2] == m.ALARM and r.now.count(m.ALARM) == 1 and r.sounds == ["test"]
    r = play(m, scratch(root, "lie"), go)
    time.sleep(1.2)
    assert r.last[2] == m.ALARM and "plugged" not in (m.sitting.REPO / "calls").read_text()
    # the script ends or hangs during the pulse: the window's own alarm, with sound
    r = play(m, scratch(root, "die"), go)
    time.sleep(0.1)
    assert r.last[2] == m.ALARM and r.sounds[-1] == "pull the cable out and leave it out"
    # the pulse part is gone without a word: alarm, whatever the script says next
    r = play(m, scratch(root, "lost"), go)
    time.sleep(0.1)
    assert r.last[2] == m.ALARM and r.sounds[-1] == "pull the cable out and leave it out"
    m.SILENT_S, keep = 1, m.SILENT_S
    # the phone refused the load: a long silent restart afterwards is no alarm
    r = play(m, scratch(root, "refused"), go)
    assert not r.ui.alarmed and "Stopped" in r.last[2] and r.sounds == ["test"], r.now
    r = play(m, scratch(root, "hang"), go)
    m.SILENT_S = keep
    time.sleep(0.5)
    assert r.last[2] == m.ALARM and r.sounds[-1] == "pull the cable out and leave it out"
    assert "warned" in (m.sitting.REPO / "calls").read_text()


def check_lost_window(root):
    """Window killed during the pulse: its script ends, and warns into its own file."""
    t = scratch(root, "hang")
    code = ("import importlib.util, sys; s = importlib.util.spec_from_file_location('w', sys.argv[1]); "
            "m = importlib.util.module_from_spec(s); s.loader.exec_module(m); "
            "m.sitting.pc_cue = lambda *a: None; m.run(m.Headless())")
    p = subprocess.Popen([sys.executable, "-B", "-c", code, t / "build/handson/pc/sitting-cutoff.py"],
                         stdout=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
    for _ in range(200):
        if "hanging" in (t / "calls").read_text():
            break
        time.sleep(0.05)
    os.kill(p.pid, signal.SIGKILL)
    p.wait()
    for _ in range(100):
        if "warned" in (t / "calls").read_text():
            break
        time.sleep(0.05)
    log, = (t / "build/river-charger/watchdog-cutoff").glob("window-*.log")
    assert "warned" in (t / "calls").read_text()
    for _ in range(20):
        if "pccue 3 pull the cable out" in log.read_text():
            return
        time.sleep(0.05)
    raise AssertionError(log.read_text())


def check_options(root):
    t = scratch(root)
    for args, code in ((["--auto"], 1), (["--quiet"], 1), (["--auto", "--quiet"], 1), (["--dry", "--auto", "--quiet"], 0)):
        r = subprocess.run([sys.executable, "-B", t / "build/handson/pc/sitting-cutoff.py", *args], capture_output=True,
                           text=True, timeout=60)
        assert r.returncode == code, (args, r)
    assert (t / "calls").read_text().split() == ["gate"] and "Nothing was run" in r.stdout, r.stdout


class Widget:
    """Stand-in for every tkinter widget: keeps options, packing and bindings."""

    def __init__(self, parent=None, **kw):
        self.options, self.packed, self.kids, self.handlers, self.gone = dict(kw), False, [], {}, False
        if isinstance(parent, Widget):
            parent.kids.append(self)

    def config(self, **kw):
        self.options.update(kw)

    def pack(self, **kw):
        assert not isinstance(kw.get("before"), Widget) or kw["before"].packed
        self.packed = True

    def pack_forget(self):
        self.packed = False

    def protocol(self, name, f):
        self.handlers[name] = f

    def destroy(self):
        self.gone = True

    def winfo_children(self):
        return list(self.kids)

    def winfo_screenwidth(self):
        return 1280

    winfo_screenheight = winfo_screenwidth

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return lambda *a, **kw: None


def check_window(m):
    sys.modules["tkinter"] = types.SimpleNamespace(**dict.fromkeys(
        ("Tk", "Label", "Frame", "Scrollbar", "Text", "Button", "Entry"), Widget))
    w = m.Window()
    w.rule(True)
    w.seconds(83)
    w.show("a", "b", "c")
    w._pump()
    assert w.banner.packed and w.banner.options["text"] == m.RULE and w.clock.options["text"].endswith(count(83))
    w.running = True
    w.root.handlers["WM_DELETE_WINDOW"]()
    assert not w.root.gone and "pull the cable out" in w.clock.options["text"]
    w.seconds(84)           # the next count, a moment later, must not wipe these words
    w._pump()
    assert count(84) in w.clock.options["text"] and "pull the cable out" in w.clock.options["text"]
    w.refused -= 60
    w.seconds(85)
    w._pump()
    assert w.clock.options["text"].endswith(count(85))
    w.alarm()
    w.show("done", "Thank you, nothing more to do")
    w._pump()
    assert w.now.options["text"] == m.ALARM and w.now.options["font"][1] >= 60 and not w.banner.packed
    w.running = False
    w.root.handlers["WM_DELETE_WINDOW"]()
    assert w.root.gone
    for words in ("this window closes", "the PC stops", "goes silent"):
        assert words in m.RULE


def check_real_flow(root, m, binary):
    """The window with the real watchdog-cutoff.sh and the made-up phone."""
    def tree(*records):
        t = test_pc.tree(root, *records)
        (t / "build/river-charger/watchdog-cutoff.sh").chmod(0o755)
        os.environ.update(PATH=f"{t / 'bin'}:{path}", FAKE=str(t / "state"))
        return t
    path = os.environ["PATH"]
    for records in (("pending", "passed"), ("approved", "pending")):
        t = tree(*records)
        r = play(m, t, "Retry", "Skip this check")
        assert "Nothing was run" in r.last[2] and not (t / "state/calls").exists()
    # an alarm, then a good verdict: the alarm stays, no cable cue, and the script runs to its end
    t = tree()
    (t / "state/run").write_text(subprocess.run([binary, "bite"], check=True, capture_output=True, text=True).stdout)
    os.environ["GAP"] = "6.5"
    r = play(m, t, "Heard it, ready")
    del os.environ["GAP"]
    words, = [x.read_text() for x in (t / "build/river-charger/watchdog-cutoff").glob("window-*.log")]
    assert r.ui.alarmed and r.last[2] == m.ALARM and not any("lug it back in" in x or x == "Unplug" for x in r.now), r.now
    assert "CUTOFF SEEN" in words and "pccue 1" not in words and "back on the daily kernel" in words, words
    assert "Stopped" not in r.now[-1] and "pccue 3 Stopped. Keep the cable out" in words, words
    for name, cut, alarmed in (("bite", None, False), ("plain", None, False), ("stuck", None, True), ("bite", "112000", True)):
        t = tree()
        (t / "state/run").write_text(subprocess.run([binary, name], check=True, capture_output=True, text=True).stdout)
        if cut:
            os.environ.update(CUT=cut, LOST_S="2")
        r = play(m, t, "Heard it, ready")
        assert any(x.startswith("Charging.") for x in r.now), r.now
        assert r.ui.alarmed == alarmed and (r.last[2] == m.ALARM) == alarmed, (name, r.now)
        assert alarmed or "not a result yet" in r.last[2] and "Plug it back in" in r.now, (name, r.now)
    # run B (2026-12-21): the PC script logs "load: pulse-b"; the window must see the pulse the same way
    for k in ("CUT", "LOST_S"):     # left set by the last case above
        os.environ.pop(k, None)
    for name, alarmed in (("bite", False), ("stuck", True)):
        t = tree()
        (t / "state/run").write_text(subprocess.run([binary, name], check=True, capture_output=True, text=True).stdout)
        prior = t / f"build/river-charger/watchdog-cutoff/{time.strftime('%Y%m%d', time.gmtime())}T000000Z-pulse"
        prior.mkdir(parents=True)      # run B needs a run A of today that ended on an input restart
        (prior / "result.txt").write_text("ABORTED: the charger state is not a charging one: input restart\n")
        os.environ["RUN"] = "B"
        r = play(m, t, "Heard it, ready")
        del os.environ["RUN"]
        assert any(x.startswith("Charging.") for x in r.now), ("run B", name, r.now)
        assert r.ui.alarmed == alarmed and (r.last[2] == m.ALARM) == alarmed, ("run B", name, r.now)


def main():
    if not (PANE / "sitting-cutoff.py").exists() or not test_pc.SCRIPT.exists():
        print("SKIP: build/handson/pc/sitting-cutoff.py is not in this tree")
        return
    with tempfile.TemporaryDirectory() as root:
        silent = Path(root) / "bin"       # nothing here may sound or reach a phone
        silent.mkdir()
        for name in ("ssh", "fastboot", "paplay", "spd-say"):
            (silent / name).write_text("#!/bin/sh\nexit 1\n")
            (silent / name).chmod(0o755)
        os.environ["PATH"] = f"{silent}:{os.environ['PATH']}"
        sys.argv = sys.argv[:1]
        m = load(scratch(root))
        screen = io.StringIO()
        try:
            with contextlib.redirect_stdout(screen):
                check_flow(root, m)
                check_lost_window(root)
                check_options(root)
                check_window(m)
                check_real_flow(root, m, test_cutoff.build(root))
        except BaseException:
            print(screen.getvalue()[-3000:])
            raise
    print("PASS: cutoff sitting window: closed while a record is pending, rule shown, alarms stay, no verdict shown")


if __name__ == "__main__":
    main()
