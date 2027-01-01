#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""river-off-charge log: one true line per start, whatever is broken. In a made-up tree on the PC; no phone.
SYSROOT=folder of Alpine arm64 files: also with that BusyBox, through qemu-aarch64. Slow."""
import os, re, shutil, stat, subprocess, sys, tempfile, threading, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
HERE = Path(__file__).resolve().parent
HERE = HERE.parents[1] / "devices/river/fixes/off-charge"
PROG, SETUP, UNIT = HERE / "river-off-charge", HERE / "river-off-charge-setup.sh", HERE / "river-off-charge-log.service"
APPLETS = "cat cut date dd flock id mkdir mv rm sleep tail timeout cp chmod cmp dirname wc".split()
GOOD = dict(kernel="7.1.3-riverX18", cmdline="root=x secretserial quiet", switch=False, count=None, r0808="20", r080a="00", r080b="00", r1310="10")
ON = dict(switch=True, cmdline="root=x river.offcharge quiet")
LINE = re.compile(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d [+-]\d{4} \| [0-9a-f?]+ \| up [\d.?]+ s \| \S+ \| 0808=(..) 080a=(..) 080b=(..) 1310=(..) \| if on: (.+) \| now: (.+)")
failed = []
TMP = Path(tempfile.mkdtemp(prefix="river-off-charge-"))


def ok(what, good, more=""):
    if not good: failed.append(what); print("  WRONG:", what, more)


def script(path, text): path.write_text("#!/bin/sh\n" + text + "\n"); path.chmod(0o755)


def shells():
    """name: (command of the shell, PATH). BusyBox with its own tools, not those of the PC"""
    out = {}
    for name in ("busybox", "dash", "alpine"):
        d = TMP / name; d.mkdir(); script(d / "sync", 'echo >> "$RIVER_ROOT.synced"')     # a real one would sync the whole PC. (BusyBox takes its own, only dash this one)
        if name == "dash":
            if shutil.which("dash"): out[name] = (["dash"], f"{d}:/usr/bin:/bin")
            continue
        if name == "busybox":
            if not shutil.which("busybox"): continue
            box = "busybox"; have = subprocess.run([box, "--list"], capture_output=True, text=True).stdout.split(); shell = [box, "ash"]
        else:
            root = os.environ.get("SYSROOT")
            if not root: continue
            root = Path(root).resolve(); q = ["qemu-aarch64", "-L", str(root), str(root / "bin/busybox")]; box = " ".join(q); shell = [*q, "ash"]
            have = subprocess.run([*q, "--list"], capture_output=True, text=True).stdout.split()
        for a in APPLETS:
            if a in have: script(d / a, f'exec {box} {a} "$@"')
        out[name] = (shell, f"{d}:/usr/bin:/bin")
    return out


def tree(**change):
    w = {**GOOD, **change}; root = Path(tempfile.mkdtemp(dir=TMP))
    for chip, regs in {"0-00": ("0808", "080a", "080b"), "0-02": ("1310",)}.items():
        want = {a: w["r" + a] for a in regs}
        if None in want.values(): continue
        d = root / "sys/kernel/debug/regmap" / chip; d.mkdir(parents=True)
        (d / "registers").write_text("".join(f"{i:04x}: {want.get(f'{i:04x}', '5a')}\n" for i in range(0x1400))); (d / "registers").chmod(0o600)   # writable here, unlike on the phone: so an attempt to write shows
    (root / "proc/sys/kernel/random").mkdir(parents=True); (root / "proc/sys/kernel/osrelease").write_text(w["kernel"] + "\n")
    (root / "proc/sys/kernel/random/boot_id").write_text("0a1b2c3d-made-up\n"); (root / "proc/uptime").write_text("14.25 99.10\n")
    (root / "proc/cmdline").write_text(w["cmdline"] + "\n"); (root / "var/lib").mkdir(parents=True)
    if w["switch"]: (root / "etc/river").mkdir(parents=True); (root / "etc/river/off-charge").touch()
    if w["count"] is not None: own(root).mkdir(); (own(root) / "count").write_text(w["count"])
    return root


def own(root): return root / "var/lib/river-off-charge"
def log(root): return own(root) / "log"
def lines(root): return log(root).read_text().splitlines()
def run(sh, root, what="log", prog=PROG, before=(), **env):
    return subprocess.run([*before, *sh[0], str(prog), what], env={"RIVER_ROOT": str(root), "PATH": sh[1], "TICK": "0", **env}, capture_output=True, text=True, timeout=120)
def snap(root): return {str(p): (p.lstat().st_mtime_ns, p.lstat().st_mode, p.read_bytes() if p.is_file() else b"") for p in sorted(root.rglob("*")) if own(root) not in (p, *p.parents) and p != root / "var/lib"}


def one(sh, would, now, **change):
    """One start: one line, the right answers, nothing else touched, and the same answer as "decide" """
    root = tree(**change); before = snap(root); p = run(sh, root); got = lines(root) if log(root).exists() else []; w = {**GOOD, **change}
    m = LINE.fullmatch(got[0]) if len(got) == 1 else None
    ok(f"{change}", p.returncode == 0 and m and not p.stderr and p.stdout == got[0] + "\n" and snap(root) == before, (p, got))
    if not m: return
    shown = [v if v and re.fullmatch("[0-9a-f]{2}", v) else "--" for v in (w["r0808"], w["r080a"], w["r080b"], w["r1310"])]
    if None in (w["r0808"], w["r080a"], w["r080b"]): shown[:3] = ["--"] * 3
    ok(f"{change}: values", list(m.groups()[:4]) == shown, m.groups())
    ok(f"{change}: answers", (would is None or m[5] == would) and (now is None or m[6] == now), (m[5], m[6]))
    real = run(sh, root, "decide").stdout.strip(); iff = run(sh, tree(**{**change, **ON}), "decide").stdout.strip()
    ok(f"{change}: as decide", m[6].startswith(real) and m[5].startswith(iff) and (m[6] == "dark") == (real == "dark") and (m[5] == "dark") == (iff == "dark"), (real, iff, m[0]))
    ok(f"{change}: synced", sh[0][0] != "dash" or Path(f"{root}.synced").exists())
    ok(f"{change}: no boot line in the log", "secret" not in got[0])


def answers(sh):
    off = "normal: not switched on; another boot entry"; one(sh, "dark", off)                     # a power-off with the cable in
    one(sh, "dark", "dark", **ON)
    one(sh, "dark", "normal: another boot entry", switch=True); one(sh, "dark", "normal: not switched on", cmdline=ON["cmdline"])
    r = "not started by the cable alone (21)"; one(sh, f"normal: {r}", f"{off}; {r}", r0808="21")           # a restart
    one(sh, "normal: another kernel", None, kernel="7.1.3-riverX12"); one(sh, "normal: no cable now (00)", None, r1310="00")
    one(sh, "normal: not started by the cable alone (a0); a reset was recorded (080a 04); a reset was recorded (080b 80); no cable now (00); 3 dark starts in a row",
        None, r0808="a0", r080a="04", r080b="80", r1310="00", count="3\n")
    for c in ("x", "", "-1", "1 2"): one(sh, "normal: the count is damaged", None, count=c)
    one(sh, "dark", None, count="2\n")
    # unreadable registers: the whole chip, both, and one that the kernel prints as XX
    dead = "not started by the cable alone (unreadable); a reset was recorded (080a unreadable); a reset was recorded (080b unreadable)"
    one(sh, f"normal: {dead}", None, r0808=None); one(sh, "normal: no cable now (unreadable)", None, r1310=None)
    one(sh, f"normal: {dead}; no cable now (unreadable)", None, r0808=None, r1310=None)
    for a in ("r0808", "r080a", "r080b", "r1310"): one(sh, None, None, **{a: "XX"}); one(sh, None, None, **{a: "XX", **ON})


def broken(sh):
    root = tree(); (root / "sys/kernel/debug/regmap/0-00/registers").chmod(0); p = run(sh, root)
    ok("no right to read the registers", p.returncode == 0 and "0808=-- 080a=-- 080b=-- 1310=10" in lines(root)[0], p)
    root = tree(); shutil.rmtree(root / "proc"); p = run(sh, root)
    ok("no /proc", p.returncode == 0 and "| ? | up ? s | ? |" in lines(root)[0], p)
    # the registers come late: a wait brings them. (BusyBox may use its own sleep and date, so no stand-ins for them)
    root = tree(); reg = root / "sys/kernel/debug/regmap"; reg.rename(root / "later"); t = threading.Timer(0.8, lambda: (root / "later").rename(reg)); t.start(); p = run(sh, root, TICK="0.5"); t.join()
    ok("late registers", "0808=20 080a=00 080b=00 1310=10 | if on: dark" in lines(root)[0], (p, lines(root)))
    root = tree(r1310=None); t = time.monotonic(); run(sh, root, TICK="0.5"); t = time.monotonic() - t; ok("ten waits at most", 5 <= t < 9, t)


def unwritable(sh):
    def lost(what, root, p, old=None):
        ok(what, p.returncode == 0 and LINE.fullmatch(p.stdout.strip()) and "could not be written" in p.stderr, p)
        if old is not None: ok(what + ": the old log is whole", log(root).read_text() == old); ok(what + ": nothing left over", not (own(root) / "log.new").exists())
    if os.getuid() == 0: print("  as root: read-only folders not tried")
    else:
        root = tree(); (root / "var/lib").chmod(0o555); lost("read-only /var/lib", root, run(sh, root))
        root = tree(); own(root).mkdir(); log(root).write_text("old\n"); own(root).chmod(0o555); lost("read-only folder", root, run(sh, root), "old\n")
        own(root).chmod(0o000); p = run(sh, root); own(root).chmod(0o755); lost("closed folder", root, p, "old\n")
    root = tree(); log(root).mkdir(parents=True); lost("a folder named log", root, run(sh, root)); ok("and it stays empty", not list(log(root).iterdir()))
    root = tree(); own(root).write_text(""); lost("a file in place of the folder", root, run(sh, root))
    root = tree(); own(root).mkdir(); log(root).write_text("old\n"); (own(root) / "log.new").symlink_to("/dev/full"); lost("every write fails", root, run(sh, root), "old\n")
    # a real full disk: a tiny one of its own, with no page free and with one. The new log needs three pages
    if subprocess.run(["unshare", "-rm", "sh", "-c", "mount -t tmpfs none /mnt"], capture_output=True).returncode: print("  no tiny disk possible here: not tried"); return
    old = "".join(f"old line {i} {'x' * 80}\n" for i in range(100))
    for free in (0, 1, 2):
        root = tree(); own(root).mkdir(); (root / "old").write_text(old)
        do = f'mount -t tmpfs -o size=32k none "{own(root)}" && cd "{own(root)}" && cp "{root}/old" log && dd if=/dev/zero of=fill bs=4096 count={5 - free} 2>/dev/null && "$@"; r=$?; cp log "{root}/after"; ls > "{root}/names"; df -k . > "{root}/df"; exit $r'
        p = run(sh, root, before=("unshare", "-rm", "sh", "-c", do, "sh")); lost(f"full disk, {free} pages free", root, p)
        ok(f"full disk, {free} pages free: the old log is whole", (root / "after").read_text() == old and (root / "names").read_text().split() == ["fill", "log"], (root / "names").read_text())


def together(sh):
    for _ in range(20):                                                        # until both fall into one second
        root = tree()
        for i in range(2): (root / "proc/sys/kernel/random/boot_id").write_text(f"{i}{i}{i}{i}-1\n"); run(sh, root)
        got = lines(root)
        if got[0][:19] == got[-1][:19]: break
    ok("two starts in one second, one after the other", len(got) == 2 and got[0][:19] == got[1][:19] and [l.split(" | ")[1] for l in got] == ["0000", "1111"], got)
    root = tree()
    with ThreadPoolExecutor(12) as pool: got = list(pool.map(lambda _: run(sh, root), range(12)))
    ok("twelve at the same moment: twelve whole lines", len(lines(root)) == 12 and all(LINE.fullmatch(l) for l in lines(root)) and not any(p.stderr for p in got), (len(lines(root)), [p.stderr for p in got]))
    ok("nothing left over", [p.name for p in own(root).iterdir()] == ["log"])


def limit(sh, prog=PROG):
    good = True
    for n in (0, 1, 198, 199, 200, 201, 500):
        root = tree(); own(root).mkdir(); old = [f"old {i}" for i in range(n)]; log(root).write_text("".join(l + "\n" for l in old)); run(sh, root, prog=prog); got = lines(root)
        good &= got[:-1] == old[-199:] and bool(LINE.fullmatch(got[-1])) and len(got) <= 200
    root = tree(); own(root).mkdir(); log(root).write_text("old 1\nold, cut o"); run(sh, root, prog=prog); got = lines(root)
    return good and got[:2] == ["old 1", "old, cut o"] and len(got) == 3


def setup(sh):
    def go(root, what, d=HERE, no=""):
        b = root / "bin"; b.mkdir(exist_ok=True); script(b / "systemctl", f'echo "$*" >> "{root}/calls"; [ "$1" != "{no}" ]')
        return subprocess.run([*sh[0], str(d / SETUP.name), what], env={"RIVER_ROOT": str(root), "PATH": f"{b}:{sh[1]}"}, capture_output=True, text=True)
    root = tree(); binary, unit = root / "usr/local/sbin/river-off-charge", root / "etc/systemd/system" / UNIT.name
    p = go(root, "install"); ok("install", p.returncode == 0 and binary.read_bytes() == PROG.read_bytes() and unit.read_bytes() == UNIT.read_bytes() and stat.S_IMODE(binary.stat().st_mode) == 0o755 and stat.S_IMODE(unit.stat().st_mode) == 0o644, p)
    ok("install: enabled, not started", (root / "calls").read_text() == f"daemon-reload\nenable {UNIT.name}\n" and not log(root).exists())
    ok("install twice", go(root, "install").returncode == 0); run(sh, root); p = go(root, "status"); ok("status", "lines    1" in p.stdout and p.stdout.count("there ") == 2, p)
    p = go(root, "undo", no="disable"); ok("undo stops when the service cannot be disabled", p.returncode == 1 and binary.exists() and unit.exists(), p)
    p = go(root, "undo"); ok("undo", p.returncode == 0 and not binary.exists() and not unit.exists() and len(lines(root)) == 1 and "the log stays" in p.stdout, p); ok("undo twice", go(root, "undo").returncode == 0)
    root = tree(); binary = root / "usr/local/sbin/river-off-charge"; binary.parent.mkdir(parents=True); binary.write_text("other")
    p = go(root, "install"); ok("another version is not overwritten", p.returncode == 1 and binary.read_text() == "other" and not (root / "etc/systemd").exists(), p)
    p = go(root, "undo"); ok("nor deleted", p.returncode == 0 and binary.read_text() == "other", p)
    root = tree(); d = root / "part"; d.mkdir(); shutil.copy(SETUP, d); p = go(root, "install", d); ok("files missing: nothing done", p.returncode == 1 and not (root / "usr").exists(), p)
    root = tree(); p = go(root, "install", no="enable"); ok("cannot be enabled: says so", p.returncode == 1 and "run undo" in p.stderr, p)


try:
    all_shells = shells()
    for name, sh in all_shells.items():
        answers(sh); broken(sh); unwritable(sh); together(sh); ok("line limit", limit(sh)); setup(sh)
        p = run(sh, tree(), "nonsense"); ok("wrong word", p.returncode == 2 and "usage" in p.stderr)
        print(f"{name}: done")
    # Does the line-limit test notice a fault?
    sh = next(iter(all_shells.values())); text = PROG.read_text()
    for a, b in (("LINES_MOST=200", "LINES_MOST=201"), ('[ -z "$(tail -c 1 "$LOG")" ] || echo ', "true "), ("LINES_MOST - 1", "LINES_MOST - 2")):
        bad = TMP / "bad"; bad.write_text(text.replace(a, b)); ok(f"fault not noticed: {a}", a in text and not limit(sh, bad))
finally:
    for d, _, _ in os.walk(TMP): os.chmod(d, 0o755)
    shutil.rmtree(TMP, ignore_errors=True)
print("FAILED" if failed or not all_shells else "passed"); sys.exit(bool(failed) or not all_shells)
