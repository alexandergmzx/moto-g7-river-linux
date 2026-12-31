#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""river-off-charge: dark only when every condition is met. All values of every register, and each rule taken out once."""
import subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
SRC = Path(__file__).resolve().parents[2] / "devices/river/fixes/off-charge/river-off-charge"
SH = ["busybox", "ash"] if subprocess.run(["which", "busybox"], capture_output=True).returncode == 0 else ["sh"]
GOOD = dict(kernel="7.1.3-riverX18", cmdline="root=x river.offcharge quiet", switch=True, count=None, r0808="20", r080a="00", r080b="00", r1310="10")
bad = []


def run(prog, tmp, **change):
    w = {**GOOD, **change}; root = Path(tempfile.mkdtemp(dir=tmp))
    for chip, regs in {"0-00": ("0808", "080a", "080b"), "0-02": ("1310",)}.items():
        d = root / "sys/kernel/debug/regmap" / chip; d.mkdir(parents=True)
        want = {a: w["r" + a] for a in regs}
        if None not in want.values(): (d / "registers").write_text("".join(f"{i:04x}: {want.get(f'{i:04x}', '5a')}\n" for i in range(0x1400)))
    (root / "proc/sys/kernel").mkdir(parents=True); (root / "proc/sys/kernel/osrelease").write_text(w["kernel"] + "\n")
    (root / "proc/cmdline").write_text(w["cmdline"] + "\n")
    if w["switch"]: (root / "etc/river").mkdir(parents=True); (root / "etc/river/off-charge").touch()
    if w["count"] is not None: (root / "var/lib/river-off-charge").mkdir(parents=True); (root / "var/lib/river-off-charge/count").write_text(w["count"])
    p = subprocess.run([*SH, str(prog), "decide"], env={"RIVER_ROOT": str(root), "PATH": "/usr/bin:/bin"}, capture_output=True, text=True)
    return p.returncode == 0 and p.stdout == "dark\n", p


cases = [({}, True), (dict(switch=False), False), (dict(kernel="7.1.3-riverX20"), False), (dict(kernel=""), False),
         (dict(cmdline="root=x quiet"), False), (dict(cmdline="root=x river.offcharger"), False), (dict(cmdline="xriver.offcharge"), False),
         (dict(count="0\n"), True), (dict(count="2\n"), True), (dict(count="3\n"), False), (dict(count="9\n"), False),
         (dict(count=""), False), (dict(count="-1"), False), (dict(count="1 2"), False), (dict(count="x"), False)]
for v in range(256):
    h = f"{v:02x}"
    cases += [(dict(r0808=h), h == "20"), (dict(r080a=h), h == "00"), (dict(r080b=h), h == "00"), (dict(r1310=h), bool(v & 16))]
for r in ("r0808", "r080a", "r080b", "r1310"): cases += [({r: None}, False), ({r: "XX"}, False), ({r: "--"}, False)]

with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(8) as pool:
    def check(prog, some):
        return [(c, e) for (c, e), (got, p) in zip(some, pool.map(lambda x: run(prog, tmp, **x[0]), some)) if got != e or p.stderr]
    bad = check(SRC, cases)
    print(f"{len(cases)} starts, {len(bad)} wrong", bad[:5] if bad else "")
    # each rule out once: the tests must notice
    few = [c for c in cases if len(c[0]) != 1 or next(iter(c[0])) not in ("r0808", "r080a", "r080b", "r1310") or next(iter(c[0].values())) in ("21", "a0", "00", "01", "0f", "10", None, "XX")]
    text = SRC.read_text(); rules = [l for l in text.splitlines() if "normal \"" in l]; missed = []
    for l in rules:
        prog = Path(tmp) / f"m{rules.index(l)}"
        new = l.replace("normal \"", ": \"")
        prog.write_text(text.replace(l, new)); missed += [] if check(prog, few) else [l.strip()]
    print(f"{len(rules)} rules taken out one by one, {len(missed)} not noticed", *missed, sep="\n  " if missed else " ")
ok = not bad and not missed and len(rules) >= 8
print("passed" if ok else "FAILED"); sys.exit(not ok)
