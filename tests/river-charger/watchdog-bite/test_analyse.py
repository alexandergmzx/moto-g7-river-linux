#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Check the analyser's verdicts on logs printed by the simulated module run."""
from pathlib import Path
import re
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import analyse_bite  # noqa: E402
import test_bite  # noqa: E402

REGS = "1006: 47\n1010: 00\n1042: 00\n1610: 08\n1651: 00\n1653: 8f\nvoltage_now 3900000\n"


def folder(root, log, mode, dry=0, reset="no", cut_ms=None, after=REGS, rc=0):
    d = Path(tempfile.mkdtemp(dir=root))
    (d / "meta.txt").write_text(f"id=X\nmode={mode}\ndry={dry}\nreset={reset}\nrelease_after=daily\n")
    lines, t = ["river-bite-run old exit rc=0", "river bite: ABORT from an older run",
                "river-bite-run X check", "river-bite-run X start mode=m"], 0
    for line in log.splitlines():
        g = re.search(r"sample \d+ t=(\d+)", line)
        if g and cut_ms is not None and int(g[1]) > cut_ms:
            break
        if g and int(g[1]) // 1000 > t:
            t = int(g[1]) // 1000
            lines.append(f"river-bite-battery i=20{t:02}00 v=3900000 temp=250 usb=4900000")
        lines.append(line)
    if dry:
        lines += ["river-bite-battery i=200000 v=3900000 temp=250 usb=4900000"] * 10
    if reset == "no":
        lines.append(f"river-bite-run X exit rc={rc}")
    records = [f"6,{n},{n * 250000},-;{x}" for n, x in enumerate(lines)]
    half = len(records) // 2        # the Wi-Fi copy stops half way, the USB copy starts late
    stamp = [f"{1000 + n / 4:.6f} {r}" for n, r in enumerate(records)]
    (d / "kmsg-wifi.txt").write_text("\n".join(stamp[:half + 5]) + "\n")
    (d / "kmsg-usb.txt").write_text("\n".join(stamp[2:4] + stamp[half:]) + "\n")
    (d / "regs-before.txt").write_text(REGS)
    if after and reset == "no":
        (d / "regs-after.txt").write_text(after)
    return d


with tempfile.TemporaryDirectory() as root:
    binary = test_bite.build(root)

    def log(name):
        return subprocess.run([binary, name], check=True, capture_output=True, text=True).stdout

    cases = [
        (0, "NO EFFECT SEEN in window: 30.0 s past the bark at 16.50 s", log("bite"), "bite", {}),
        (0, "BITE SEEN: no reset, registers 1006 47->40 at 24.8 s, 160c 00->01", log("bite effect"), "bite", {}),
        (4, "BITE SEEN: no reset, registers LEFT DIFFERENT: 1006 47->40", log("bite effect"), "bite",
         {"after": REGS.replace("1006: 47", "1006: 40")}),
        (0, "NO EFFECT SEEN", log("bite"), "bite", {"after": REGS.replace("1610: 08", "1610: 00")}),
        (3, "BITE SEEN: reset, after 24.5 s armed (8.0 s after the bark)", log("bite"), "bite",
         {"reset": "yes", "cut_ms": 24500}),
        (3, "ABORTED: the phone reset 9.0 s after arming", log("bite"), "bite", {"reset": "yes", "cut_ms": 9000}),
        (3, "ABORTED: the phone did not answer", log("bite"), "bite", {"reset": "unknown", "cut_ms": 24500}),
        (1, "ABORTED: charging 1042=01 1006=47; registers restored", log("bite charge"), "bite", {"rc": 1}),
        (1, "ABORTED: no bark by t=22000", log("bite silent"), "bite", {"rc": 1}),
        (1, "ABORTED: charging 1042=00 1006=43; registers restored", log("bite state"), "bite", {"rc": 1}),
        (1, "ABORTED: watchdog AFP bit 1651=c2; registers restored", log("bite afp"), "bite", {"rc": 1}),
        (4, "ABORTED: registers NOT verified", log("bite stuck"), "bite", {"rc": 1}),
        (4, "ABORTED: registers NOT verified", log("bite"), "bite", {"cut_ms": 30000}),
        (4, "ABORTED: no register comparison", log("bite"), "bite", {"after": None}),
        (0, "PET POSTPONES THE BARK: bark at 26.50 s, pet at 10.00 s", log("pet counted"), "pet", {}),
        (0, "PET DOES NOT POSTPONE THE BARK: bark at 16.50 s", log("pet"), "pet", {}),
        (1, "ABORTED: no bark by t=29000", log("pet silent"), "pet", {"rc": 1}),
        (0, "REHEARSAL OK", log("report"), "bite", {"dry": 1}),
        (4, "ABORTED: registers NOT", log("bite"), "bite", {"dry": 1, "cut_ms": 5000}),
        (1, "REHEARSAL FAILED", "", "bite", {"dry": 1}),
        # a rehearsal never reports a bite, whatever its log holds
        (1, "REHEARSAL FAILED", log("bite effect"), "bite", {"dry": 1}),
        (3, "ABORTED: the phone reset", log("bite"), "bite", {"dry": 1, "reset": "yes", "cut_ms": 24500}),
        (3, "ABORTED: the phone reset", "", "bite", {"dry": 1, "reset": "yes"}),
    ]
    for code, start, text, mode, how in cases:
        got, report = analyse_bite.analyse(folder(root, text, mode, **how))
        assert got == code and report[-1].startswith(start), (code, start, got, report)
print(f"PASS: bite analyser, {len(cases)} verdicts")
