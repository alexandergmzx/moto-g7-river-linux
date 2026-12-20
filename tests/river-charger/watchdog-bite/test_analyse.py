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


# The bite load of 2026-12-20, sample times as measured. 0x160c reads 01
# while the timer counts, 00 from the bark at 16.02 s, 01 again from 24.45 s (the bite restarting
# the count) and 00 from the second bark at 40.19 s. Nothing else moved.
REAL_TIMES = [0] + [5 + 256 * n for n in range(1, 56)] + [
    14345, 14629, 14885, 15141, 15401, 15685, 15941, 16197, 16453, 16709, 16965, 17221, 17481, 17765,
    18021, 18277, 18533, 18789, 19045, 19301, 19557, 19813, 20069, 20325, 20581, 20837, 21093, 21349,
    21605, 21861, 22117, 22373, 22629, 22885, 23141, 23397, 23653, 23909, 24169] + [
    24453 + 256 * n for n in range(86)]
REAL_REGS = "1042=00 1651=42 1653=83 1310=10 1610=00 1618=00 1006=47 1007=08 100d=00 1010=00 1107=0a 110b=95 1340=00"


def real_bite(back_ms=24453, until_ms=40325, leave_ms=16197):
    """The module's log of that load; back_ms moves the sample where 0x160c reads 01 again,
    until_ms the one where it reads 00 again, leave_ms the first one at 00."""
    def mark(t):
        return "01" if t < leave_ms or back_ms <= t < until_ms else "00"
    after = REAL_REGS.replace("1651=42 1653=83", "1651=00 1653=8f")
    lines = [f"river bite: baseline 0 t=0 {after} 160c=01", "river bite: set 1653=83", "river bite: set 1651=42",
             "river bite: armed mode=bite"]
    barks = [16021, 40185]
    for n, t in enumerate(REAL_TIMES):
        lines.append(f"river bite: sample {n} t={t} {REAL_REGS} 160c={mark(t)}")
        if barks and t >= barks[0]:
            lines.append(f"river bite: bark {3 - len(barks)} t={barks.pop(0)}")
    lines += ["river bite: set 1651=00", "river bite: set 1653=8f", "river bite: restored",
              f"river bite: after 0 t=0 {after} 160c=01", "river bite: finished rc=0 barks=2"]
    return "\n".join(lines) + "\n"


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
        # the real load: 0x160c back to 01 after the bark is the bite's mark
        (0, "BITE SEEN: no reset, registers 160c 00->01 at 24.5 s; back to the values before", real_bite(), "bite", {}),
        (4, "BITE SEEN: no reset, registers LEFT DIFFERENT: 1006 47->40; during: 160c 00->01 at 24.5 s",
         real_bite(), "bite", {"after": REGS.replace("1006: 47", "1006: 40")}),
        # back within 5 s of the bark: not counted as the bite's; never back: no mark either
        (0, "NO EFFECT SEEN in window: 30.2 s past the bark at 16.02 s", real_bite(20000), "bite", {}),
        (0, "NO EFFECT SEEN in window", real_bite(99999), "bite", {}),
        # back for one or two samples only: a flicker, not the mark; three samples count
        (0, "NO EFFECT SEEN in window: 30.2 s past", real_bite(until_ms=24454), "bite", {}),
        (0, "NO EFFECT SEEN in window: 30.2 s past", real_bite(until_ms=24453 + 257), "bite", {}),
        (0, "BITE SEEN: no reset, registers 160c 00->01 at 24.5 s", real_bite(until_ms=24453 + 513), "bite", {}),
        # still 01 at the first sample after the bark, 00 one sample later: a late leave, no mark
        (0, "NO EFFECT SEEN in window: 30.2 s past", real_bite(leave_ms=16453), "bite", {}),
        # cut where the phone resets 8.4 s after the bark: the reset verdict wins
        (3, "BITE SEEN: reset, after 24.5 s armed (8.4 s after the bark)", real_bite(), "bite",
         {"reset": "yes", "cut_ms": 24453}),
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
    # the mark is reported with its time after the bark, from the last 00 to the first 01 sample
    report = analyse_bite.analyse(folder(root, real_bite(), "bite"))[1]
    assert "bite mark: 160c back to 01 between 8.15 and 8.43 s after the bark (00 from the bark)" in report, report
    assert "the timer repeats without a pet" in report
    report = analyse_bite.analyse(folder(root, log("bite effect"), "bite"))[1]
    assert any(x.startswith("bite mark: 160c back to 01 between 8.00 and 8.25 s") for x in report), report
    assert not any("bite mark" in x for x in analyse_bite.analyse(folder(root, log("bite"), "bite"))[1])
    for text in (real_bite(until_ms=24454), real_bite(leave_ms=16453)):
        assert not any("bite mark" in x for x in analyse_bite.analyse(folder(root, text, "bite"))[1])
print(f"PASS: bite analyser, {len(cases)} verdicts")
