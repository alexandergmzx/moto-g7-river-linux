#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Who may make a sound, and when: read from the files, and the decision in reading.sh. Never runs or loads alarm.sh.

Also: the namespace of the other tests ends with its runner, whatever the runner started.
"""
import os
from pathlib import Path
import re
import signal
import socket
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sandbox  # noqa: E402

KIT = sandbox.REPO / "build/river-charge-own"
WORDS = re.compile(r"(?<![\w.-])(" + "|".join(map(re.escape, sandbox.SOUND)) + r")(?![\w-])|/usr/share/sounds|\\a\b|\\0?07\b|\\x07|\btput bel\b|\x07|/dev/(snd|dsp|audio)")


def words():
    listed = [sandbox.REPO / line.split(maxsplit=1)[1] for line in (KIT / "SHA256SUMS").read_text().splitlines()]
    files = {f for f in (*listed, *KIT.glob("*"), *HERE.rglob("*")) if f.is_file() and f.suffix in (".sh", ".py", ".c", ".patch", ".service")}
    files -= {sandbox.ALARM, HERE / "sandbox.py", Path(__file__).resolve()}
    assert len(files) > 15
    for f in sorted(files):
        found = [m[0] for line in f.read_text().splitlines() for m in WORDS.finditer(line)]
        assert not found, f"{f}: {found}"
    assert WORDS.search("x; paplay y") and WORDS.search(r"printf '\a'")


def caller():
    """own.sh calls it at one place, behind the proof; alarm.sh refuses on its own (read as text only)."""
    own = (KIT / "own.sh").read_text()
    code = "\n".join(line for line in own.splitlines() if not re.match(r"\s*#", line))
    assert code.count('/alarm.sh"') == 1 and "alarm)" not in code
    place = code[code.index("sound_if_charging() {"):code.index("\noff_there() {")]
    assert place.index('twice "$a" "$b" || {') < place.index("alarm-request") < place.index('/alarm.sh"')
    assert re.findall(r"^.*(?<!^)sound_if_charging \"", code, re.M) == ['\t\t\tif (( failed )); then hold "the whole way out has failed, charging off could not be verified"; sound_if_charging "']
    assert re.findall(r"^.*\bfailed=1.*$", code, re.M) == ['\t\t\ttries=$((tries + 1)); ! off_there "$h" || failed=1']
    assert code[code.index("\noff_there() {"):code.index("\nmake_safe() {")].rstrip().endswith("""(( all )) && grep -q 'COULD NOT VERIFY' "$f" && ! grep -q 'charging off verified: late' "$f"\n}""")
    assert re.findall(r"^.*NOTE: this PC's sound is off.*$", code, re.M)[0].startswith('heard "${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/pulse/native" || log')
    text = sandbox.ALARM.read_text()
    first = text.index("\nput_back()")
    for guard in ('[[ $(realpath "$0") == "$root/build/river-charge-own/alarm.sh" ]] || no', '[[ -f $request && ! -L $request && -O $request ]] || no', 'twice "$dir/alarm-1.txt" "$1" || no'):
        assert 0 < text.index(guard) < first, guard
    assert not WORDS.search(re.sub(r"^\s*#.*", "", text[:first], flags=re.M))


GOOD = {"1006": "43", "1042": "01", "1061": "06", "1107": "0a", "1310": "10", "voltage_now": 4000000, "current_now": 291000, "temp": 270, "uptime": 500, "boot": "a", "release": "x", "taken": 1000}


def reading(**change):
    return "".join(f"{k}{':' * k.isdigit()} {v}\n" for k, v in {**GOOD, **{k.strip("_"): v for k, v in change.items()}}.items() if v is not None)


def decision():
    second = {"uptime": 512, "taken": 1012}
    with tempfile.TemporaryDirectory() as t:
        def proof(a, b, now=1015):
            Path(t, "a").write_text(a)
            Path(t, "b").write_text(b)
            r = subprocess.run(["bash", "-c", f'. "$1"; twice a b {now}', "x", KIT / "reading.sh"], cwd=t, capture_output=True, text=True, env={"LC_ALL": "C", "PATH": "/usr/bin:/bin"})
            return r.returncode == 0
        ok = reading(**second)
        assert proof(reading(), ok) and proof(reading(current_now=50001), ok) and proof(reading(), ok, 1041)
        for name, change in {"off": {"_1042": "00"}, "cable out": {"_1310": "00"}, "another input bit": {"_1310": "ef"}, "50 mA": {"current_now": 50000}, "out of the battery": {"current_now": -300000},
                             "no current": {"current_now": None}, "no register": {"_1042": None}, "not a number": {"current_now": "x"}, "no age": {"taken": None}, "from the future": {"taken": 1016}}.items():
            assert not proof(reading(), reading(**{**second, **change})), name
            assert name in ("from the future",) or not proof(reading(**change), ok), name
        for name, args in {"30 s old": (reading(), ok, 1042), "another boot": (reading(boot="b"), ok), "9 s apart": (reading(uptime=503), ok), "the same twice": (ok, ok),
                           "long apart": (reading(uptime=400), ok), "empty": ("", ""), "one empty": (reading(), ""), "twice in one file": (reading(), ok + ok)}.items():
            assert not proof(*args), name


def listens():
    """'This PC's sound is off' also when only the file of the socket is left. The socket here is a made-up one."""
    with tempfile.TemporaryDirectory() as t:
        def heard():
            return subprocess.run(["bash", "-c", '. "$1"; heard "$2"', "x", KIT / "reading.sh", f"{t}/native"], env={"PATH": "/usr/bin:/bin"}).returncode == 0
        assert not heard()
        with socket.socket(socket.AF_UNIX) as s:
            s.bind(f"{t}/native")
            assert not heard()
            s.listen()
            assert heard()
        assert Path(t, "native").is_socket() and not heard()


def ends():
    """kill -9 on the runner: nothing that it started stays, not even with a session of its own."""
    code = f"import sys; sys.path.insert(0, {str(HERE)!r}); sys.argv[0] = {str(HERE / 'test_quiet.py')!r}; import sandbox; sandbox.enter()"
    mark = f"7{os.getpid()}.25"
    p = subprocess.Popen([sys.executable, "-B", "-c", code, "leave-one", mark], stdout=subprocess.PIPE, text=True)
    assert p.stdout.readline() == "ready\n"

    def there():
        return [q.name for q in Path("/proc").glob("[0-9]*") if (c := cmdline(q)) and c[0].endswith("sleep") and mark in c]
    assert len(there()) == 1
    os.kill(p.pid, signal.SIGKILL)
    p.wait()
    for _ in range(100):
        if not there():
            return
        time.sleep(0.05)
    raise AssertionError("still there")


def cmdline(q):
    try:
        return (q / "cmdline").read_bytes().decode(errors="replace").split("\0")
    except OSError:
        return []


if __name__ == "__main__":
    if sys.argv[1:2] == ["leave-one"]:          # inside the namespace
        sandbox.check()
        subprocess.Popen(["setsid", "-f", "sleep", sys.argv[2]], stdout=subprocess.DEVNULL).wait()
        time.sleep(0.3)
        print("ready", flush=True)
        time.sleep(60)
    else:
        for test in (words, caller, decision, listens, ends):
            test()
            print(f"ok    {test.__name__}")
        print("OK: only alarm.sh holds sound; own.sh asks for it only with proof")
