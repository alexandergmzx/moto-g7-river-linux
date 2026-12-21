#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Check the analyser's verdicts on logs and traces printed by the simulated module run."""
from pathlib import Path
import re
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import analyse_cutoff  # noqa: E402
import test_cutoff  # noqa: E402

REGS = "1006: 47\n1010: 00\n1042: 00\n1061: 14\n1070: 3c\n1362: 0c\n1380: c8\n1610: 08\n1651: 00\n1653: 8f\nvoltage_now 4000000\n"
STATS = "=== per-CPU statistics\nentries: 9\noverrun: 0\ncommit overrun: 0\ndropped events: 0\n"


def write_run(folder, log, mode="pulse", reset="no", after=REGS, cut_ms=None, edit=lambda t: t, stats=STATS):
    """The folder the PC script leaves, from one simulated run ("K|T clock text" lines)."""
    folder.mkdir(exist_ok=True)
    (folder / "meta.txt").write_text(f"id=X\nmode={mode}\nreset={reset}\n")
    kernel, trace = ["river cutoff: ABORT from an older run", "river-cutoff-run X check"], []
    for line in log.splitlines():
        kind, ms, text = line.split(" ", 2)
        if cut_ms is not None and float(ms) > cut_ms:
            break
        if kind == "K":
            kernel.append(text)
        else:
            trace.append(f"          insmod-5188    [005] d..1. {float(ms) / 1000:.6f}: {text}")
    if reset == "no":
        kernel.append("river-cutoff-run X exit rc=0")
    records = [f"{1000 + n / 4:.6f} 6,{n},{n * 1000},-;{t}" for n, t in enumerate(kernel)]
    half = len(records) // 2        # the Wi-Fi copy stops half way, the USB copy starts late
    (folder / "kmsg-wifi.txt").write_text("\n".join(records[:half + 5]) + "\n")
    (folder / "kmsg-usb.txt").write_text("\n".join(records[half:]) + "\n")
    (folder / "regs-before.txt").write_text(REGS)
    if reset == "no":
        (folder / "regs-after.txt").write_text(after)
        (folder / "trace.txt").write_text(edit(
            f"# tracer: nop\n#\n# entries-in-buffer/entries-written: {len(trace)}/{len(trace)}   #P:8\n"
            + "\n".join(trace) + "\n") + stats)
    return folder


def main():
    with tempfile.TemporaryDirectory() as root:
        binary = test_cutoff.build(root)

        def log(name):
            return subprocess.run([binary, name], check=True, capture_output=True, text=True).stdout

        def early_stop(trace):      # a software stop attempt that the module did not mark
            return re.sub(r"(.*? )(12[0-9]\.\d+): (tracing_mark_write: river_cutoff_sample.*)",
                          r"\1\2: river_cutoff_update: (regmap_write+0x0/0x80) reg=0x1042 mask=0x1 val=0x0\n\1\2: \3",
                          trace, count=1)
        bite = log("bite")
        near_full = bite.replace("uv=4100000", "uv=4160000")
        finished = re.sub(r"1006=43", "1006=45", bite)

        def after_bark(old, new):   # a register reading that changes about 1.5 s after the bite
            return "\n".join(x.replace(old, new) if float(x.split()[1]) > 126000 else x for x in bite.splitlines())
        def with_mark(text):        # 0x160c back to 01 from the bite on, as the real chip did
            return re.sub(r"( river cutoff: sample \d+ t=(\d+) .*160c=)00",
                          lambda g: g[1] + ("01" if int(g[2]) >= 24750 else "00"), text)
        unplugged = re.sub(r"(T 12[0-9].*usb_uv=)4900000", r"\g<1>100000", bite)
        cases = [
            (0, "CUTOFF SEEN: battery current at zero 9", bite, {}),
            (0, "CUTOFF SEEN: battery current at zero 9.3 s after the bark, 8.8 s before any software stop; "
                "bite mark at 8.3 s", log("bite mark"), {}),
            (0, "CUTOFF SEEN", bite, {"after": REGS.replace("1610: 08", "1610: 00")}),
            # a discharge dip at the start, inside the module's allowance: the verdict as without it
            (0, "CUTOFF SEEN: battery current at zero 9.3 s after the bark, 8.8 s before", log("bite dip"), {}),
            (5, "NO CUTOFF: 355 mA or more until the software stop, 18.", log("plain"), {}),
            (1, "INCONCLUSIVE: the current fell 2", log("early bite"), {}),
            (1, "INCONCLUSIVE: the battery was near full", near_full, {}),
            (1, "INCONCLUSIVE: the charger reported a finished charge", finished, {}),
            (1, "INCONCLUSIVE: USB input was lost", unplugged, {}),
            (1, "INCONCLUSIVE: a battery temperature fault", after_bark("100d=00", "100d=08"), {}),
            # the screen switched on during the pulse (a Power key press, the idle timer): the draw changed
            (1, "INCONCLUSIVE: the panel state changed during the pulse (4/160 -> 0/160)",
             after_bark("panel=4/160", "panel=0/160"), {}),
            (1, "INCONCLUSIVE: the panel state changed", log("plain").replace("panel=4/160", "panel=0/160", 1), {}),
            (0, "CUTOFF SEEN: battery current at zero 9", bite.replace(" panel=4/160", ""), {}),
            # the brightness rewritten while the backlight is powered down: no draw changed
            (0, "CUTOFF SEEN: battery current at zero 9", after_bark("panel=4/160", "panel=4/90"), {}),
            (1, "INCONCLUSIVE: the panel state changed during the pulse (0/160 -> 0/90)",
             after_bark("panel=4/160", "panel=0/90").replace("panel=4/160", "panel=0/160"), {}),
            (1, "INCONCLUSIVE: the USB input was suspended", after_bark("110b=95", "110b=d5"), {}),
            (1, "INCONCLUSIVE: the USB input was suspended", after_bark("1340=00", "1340=01"), {}),
            # an input restart after the bark drops the current too: never a cutoff
            (1, "INCONCLUSIVE: the charger's input restarted or was cut at 2", after_bark("110b=95", "110b=13"), {}),
            (1, "INCONCLUSIVE: the charger's input restarted or was cut at 2", after_bark("1107=0a", "1107=00"), {}),
            # before the bark the module stops on it and names the cause
            (1, "ABORTED: the charger state is not a charging one: input restart (1107 00 or 110b bit 7 clear); "
                "charging off, registers restored", log("restart"), {}),
            (1, "INCONCLUSIVE: A software disable attempt", bite, {"edit": early_stop}),
            (1, "INCONCLUSIVE: the trace lost events", bite, {"stats": STATS.replace("overrun: 0", "overrun: 3")}),
            (1, "INCONCLUSIVE: the trace lost events or has no", bite, {"stats": ""}),
            (1, "INCONCLUSIVE: the trace misses", bite, {"edit": lambda t: t.replace("kernel_bark", "x")}),
            (1, "ABORTED: no charge current before the bark; charging off", log("nocurrent"), {}),
            (1, "ABORTED: no bark by t=22", log("silent"), {}),
            (1, "ABORTED: stopped from outside the watch loop", log("bite hang"), {}),
            (1, "ABORTED: signal", log("signal"), {}),
            (4, "ABORTED: charging off or the registers NOT", log("stuck"), {}),
            (4, "ABORTED: the log does not show", bite, {"cut_ms": 130000}),
            (4, "ABORTED: registers differ after the test: 1070 3c->50", bite, {"after": REGS.replace("1070: 3c", "1070: 50")}),
            (4, "ABORTED: registers differ after the test", bite, {"after": ""}),
            (3, "ABORTED: the phone reset 2", bite, {"reset": "yes", "cut_ms": 126500}),
            (3, "ABORTED: the phone did not answer", bite, {"reset": "unknown", "cut_ms": 126500}),
            (0, "REHEARSAL OK", log("report"), {"mode": "report"}),
            (1, "REHEARSAL FAILED", bite, {"mode": "report"}),
            (1, "REHEARSAL FAILED", log("report"), {"mode": "report", "stats": ""}),
            (1, "REHEARSAL FAILED", log("report").replace("panel=4/160", "panel=0/160", 1), {"mode": "report"}),
            (1, "ABORTED: the log is incomplete; not armed", log("report"), {}),
        ]
        for n, (code, start, text, how) in enumerate(cases):
            got, report = analyse_cutoff.analyse(write_run(Path(root) / str(n), text, **how))
            assert got == code and report[-1].startswith(start), (code, start, got, report[-6:])
            # the bite mark is a second proof only: with it every verdict stays, CUTOFF SEEN names it
            marked = analyse_cutoff.analyse(write_run(Path(root) / f"{n}-mark", with_mark(text), **how))
            suffix = "; bite mark at 8.3 s" if report[-1].startswith("CUTOFF SEEN") else ""
            assert marked[0] == got and marked[1][-1] in (report[-1], report[-1] + suffix), (report[-1], marked[1][-6:])
            if suffix and with_mark(text) != text:
                assert marked[1][-1] == report[-1] + suffix
        report = analyse_cutoff.analyse(write_run(Path(root) / "mark", log("bite mark")))[1]
        assert "bite mark: 0x160c back to 01 at 8.3 s after the bark (00 until 8.1 s)" in report, report
        report = analyse_cutoff.analyse(write_run(Path(root) / "nomark", bite))[1]
        assert "bite mark: not seen" in report and report[-1].startswith("CUTOFF SEEN") and "bite mark" not in report[-1]
        # only a clean mark counts: a flicker of one or two samples, or 01 still read at the first
        # sample after the bark (bark at 16.40 s, samples every 250 ms), is no mark; three samples are
        def mark_at(text, rule):
            return re.sub(r"( river cutoff: sample \d+ t=(\d+) .*160c=)0[01]", lambda g: g[1] + rule(int(g[2])), text)
        marked = log("bite mark")
        for n, (rule, seen) in enumerate([
                (lambda t: "01" if t < 16500 or t == 24750 else "00", False),
                (lambda t: "01" if t < 16500 or 24750 <= t <= 25000 else "00", False),
                (lambda t: "01" if t < 16500 or 24750 <= t <= 25250 else "00", True),
                (lambda t: "01" if t < 16750 or t >= 24750 else "00", False)]):
            report = analyse_cutoff.analyse(write_run(Path(root) / f"clean-{n}", mark_at(marked, rule)))[1]
            assert report[-1].startswith("CUTOFF SEEN: battery current at zero 9.3 s"), report[-6:]
            assert ("bite mark at 8.3 s" in report[-1]) == seen and ("bite mark: not seen" in report) != seen, report
        report = analyse_cutoff.analyse(write_run(Path(root) / "panel", bite))[1]
        assert any(x.startswith("panel (bl_power/brightness): 4/160 in all") for x in report), report
        assert "USB input current sense: 24783 to 24783 uV (raw, scale unverified)" in report, report
        report = analyse_cutoff.analyse(write_run(Path(root) / "dim", after_bark("panel=4/160", "panel=4/90")))[1]
        assert any(x.startswith("panel (bl_power/brightness): backlight off in all") and "4/160 -> 4/90" in x
                   for x in report), report
        report = analyse_cutoff.analyse(write_run(Path(root) / "nopanel", bite.replace(" panel=4/160", "")))[1]
        assert "panel: not logged" in report, report
        report = analyse_cutoff.analyse(write_run(Path(root) / "nobark", log("silent")))[1]
        assert not any(x.startswith("bite mark") for x in report)
        # 2026-12-21: no USB ADC reads in the sampler; the plug-in bit judges the cable instead
        nousb = re.sub(r"usb_uv=\d+", "usb_uv=X", re.sub(r" usb=\d+ usb_i=\d+", " usb=X usb_i=X", bite))
        report = analyse_cutoff.analyse(write_run(Path(root) / "nousb", nousb))[1]
        assert report[-1].startswith("CUTOFF SEEN"), report[-6:]
        assert not any(x.startswith("USB input current sense") for x in report), report
        cable = after_bark("1310=10", "1310=00")
        report = analyse_cutoff.analyse(write_run(Path(root) / "cable", cable))[1]
        assert report[-1] == "INCONCLUSIVE: the cable was out (0x1310 plug-in clear) during the pulse", report[-6:]
    print(f"PASS: cutoff analyser, {len(cases)} verdicts")


if __name__ == "__main__":
    main()
