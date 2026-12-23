#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Judge one run of the charge-stops test from its folder: analyse_stops.py FOLDER

Reads meta.txt (id, run), samples.txt, trace.txt, kernel.txt, regs-before.txt, regs-after.txt.
The last line of the output is the verdict. Exit status:
  0 passed    1 ABORTED (the run ended before its test)    5 INCONCLUSIVE (the limit was not crossed)
  4 FAILED: the stop did not work as designed, or a register differs    3 evidence missing
"""
from pathlib import Path
import re
import sys

NAMES = {"report": "rehearsal without arm", "0": "control", "1": "loop, voltage", "2": "loop, temperature",
         "3": "loop, temperature rise", "4": "cable pull", "5": "driver, voltage", "6": "driver, temperature"}
STEP_V, STEP_T = 50_000, 10                             # rest + 50 mV, start - 1.0 degC
# river_hw_deadman: the chip's timer (1651: 42 on before charge enable, 00 off after it) and its pet
TIMER, PET = 0x1651, 0x1643
# What the driver may write while it is loaded: its init list, its three limits, the source
# detection command and charge enable. Interrupt registers go through the interrupt controller.
ALLOWED = {0x1362, 0x1366, 0x1342, 0x1365, 0x1651, 0x1380, 0x1070, 0x1061, 0x1370, 0x1341, 0x1042, PET}
# The Type-C port driver shares the map: it looks for a partner again after a cable pull (run 4).
TYPEC = {0x1544, 0x1546, 0x1552}
# 4.20 V, 300 mA while loaded and 1 A as found, 500 mA input, timer on and off, pet
VALUES = {0x1070: {0x3c}, 0x1061: {0x06, 0x14}, 0x1370: {0x0a}, TIMER: {0x42, 0x00}, PET: {0x01}}
CHIP_LIMITS = range(0x1090, 0x10a4)
# Live status, and what the cable moves. Everything else must be as before the load.
LIVE = {"1006", "1010", "1106", "1107", "1108", "110b", "1307", "1308", "1310", "1610"}


class Verdict(Exception):
    def __init__(self, code, text):
        super().__init__(text)
        self.code = code


def failed(text):
    raise Verdict(4, f"FAILED: {text}")


def registers(path):
    return dict(re.findall(r"^([0-9a-f]{4}): ([0-9a-f]{2})$", path.read_text(), re.M))


def writes(trace):
    """[(time, register, value)] of the power chip's map; a bulk write gives one entry per byte."""
    out = []
    for line in trace.splitlines():
        if m := re.search(r" (\d+\.\d+): regmap_reg_write: 0-02 reg=([0-9a-f]+) val=([0-9a-f]+)$", line):
            out.append((float(m[1]), int(m[2], 16), int(m[3], 16)))
        elif m := re.search(r" (\d+\.\d+): regmap_bulk_write: 0-02 reg=([0-9a-f]+) val=(.*)$", line):
            values = [int(x, 16) for x in re.findall(r"[0-9a-f]{2}", m[3].replace("0x", ""))]
            out += [(float(m[1]), int(m[2], 16) + n, x) for n, x in enumerate(values)]
    return out


def check_registers(d):
    before, after = registers(d / "regs-before.txt"), registers(d / "regs-after.txt")
    if len(before) < 60 or set(before) != set(after):
        raise Verdict(3, "NO RESULT: the registers were not read before and after")
    if after["1042"] != "00":
        failed("charge enable is not 00 after the unload")
    differ = [f"{a} {before[a]} -> {after[a]}" for a in sorted(before) if a not in LIVE and before[a] != after[a]]
    if differ:
        failed("SETTINGS DIFFER: " + ", ".join(differ))


def check_trace(text, run, ident):
    lost = re.findall(r"^(?:overrun|commit overrun|dropped events): (\d+)$", text, re.M)
    if not lost or f"river-charge-stops {ident} begin" not in text:
        raise Verdict(3, "NO RESULT: the write trace is incomplete")
    if any(int(n) for n in lost):
        raise Verdict(3, "NO RESULT: the write trace lost events")
    charger = [w for w in writes(text) if 0x1000 <= w[1] < 0x1700 and w[1] not in TYPEC]
    on = timer = 0
    for _, reg, value in charger:
        if reg in CHIP_LIMITS:
            failed(f"the chip's own limit register {reg:04x} was written ({value:02x})")
        if reg not in ALLOWED:
            failed(f"unexpected write {reg:04x} = {value:02x}")
        if reg in VALUES and value not in VALUES[reg]:
            failed(f"{reg:04x} written as {value:02x}, allowed {', '.join(f'{v:02x}' for v in sorted(VALUES[reg]))}")
        if run == "report":
            failed(f"the unarmed load wrote {reg:04x} = {value:02x}")
        if reg == 0x1042:
            on = value & 1
            if on and timer != 0x42:
                failed("charge enable was set without the chip's timer")
        elif reg == TIMER:
            timer = value
        if on and (reg == TIMER or reg == 0x1061 and value != 0x06):
            failed(f"{reg:04x} = {value:02x} was written while charge enable was on")
    if timer:
        failed("the chip's timer was left on")
    return [(t, v & 1) for t, reg, v in charger if reg == 0x1042]


def analyse(d):
    meta = dict(x.split("=", 1) for x in (d / "meta.txt").read_text().splitlines())
    run, ident = meta["run"], meta["id"]
    try:
        text, trace, kernel = ((d / f"{n}.txt").read_text() for n in ("samples", "trace", "kernel"))
        check_registers(d)
    except OSError as error:
        raise Verdict(3, f"NO RESULT: {Path(error.filename).name} is missing") from error
    lines = text.splitlines()
    said = {}
    for line in lines:
        said.setdefault(line.split(" ", 1)[0], []).append(line.split(" ", 1)[-1])
    if "COULD NOT VERIFY CHARGING OFF" in text or "off" not in said or "unloaded," not in said:
        failed("charging off was not verified")
    if f"run {ident} {run}" not in lines or not re.search(r"^exit rc=", text, re.M):
        raise Verdict(3, "NO RESULT: the sample log is incomplete")
    if "MISMATCH" in kernel or "not restored" in kernel or re.search(r"WARNING:|BUG:|COULD NOT DISABLE|could not be stopped|backstop:", kernel):
        failed("the kernel log has a mismatch, a warning or a failed disable")
    if f"river-charge-stops-run {ident} start run={run}" not in kernel or f"river-charge-stops-run {ident} exit " not in kernel:
        raise Verdict(3, "NO RESULT: the kernel log is incomplete")
    switches = check_trace(trace, run, ident)
    good_end = "exit rc=0" in lines

    if run == "report":
        if not good_end or len(said.get("s", [])) < 6 or "not armed" not in kernel:
            raise Verdict(1, "REHEARSAL FAILED: " + "; ".join(said.get("refused:", ["see samples.txt"])))
        return "REHEARSAL OK: loaded without arm, log and trace arrive, the charger was not touched"

    if "refused:" in said and "confirm" not in said:
        raise Verdict(1, "ABORTED before charging: " + "; ".join(said["refused:"]))
    if "CHARGING AGAIN" in text:
        failed("charging again without a confirmation")
    samples = [(float(x[0]), *map(int, x[1:4]), x[4], x[6], int(x[7])) for x in (y.split() for y in said["s"]) if "X" not in x]
    v0, t0 = map(int, said["rest"][0].split())
    limits = dict(x.split("=") for x in said["limits"][0].split())
    want = {"v_max": min(4_200_000, v0 + STEP_V) if run == "1" else 4_200_000,
            "t_max": min(400, t0 - STEP_T) if run == "2" else 400, "rise": -STEP_T if run == "3" else 80,
            "driver_v": v0 + STEP_V if run == "5" else 0, "driver_t": t0 - STEP_T if run == "6" else 0}
    if {k: int(v) for k, v in limits.items()} != want:
        failed(f"the limits in force were {said['limits'][0]}")
    if f"test limits while charging (0 = off): battery {want['driver_v']} uV, temperature {want['driver_t']} " not in kernel:
        failed("the driver does not name the limits it was given")

    # 1. the trace: one on, one off. How it ended first, so that a limit that was not crossed is not a fault
    if not switches:
        raise Verdict(1, "ABORTED: charge enable was never set; " + "; ".join(said.get("state", [])))
    if [v for _, v in switches] != [1, 0]:
        failed(f"charge enable was written {[v for _, v in switches]}, not once on and once off")
    on, off = switches[0][0], switches[1][0]
    during = [s for s in samples if on < s[0] <= off and s[4] == "01"]
    reason = said.get("stop", [""])[0].partition(" ")[2]
    if any(b[0] - a[0] > 3 for a, b in zip(samples, samples[1:]) if a[0] > on - 0.5 and b[0] <= off + 8):
        raise Verdict(3, "NO RESULT: a gap of more than 3 s between two samples")
    checks = re.findall(r"safety check: (.*)", kernel)
    unplugged = [s[0] for s in during if s[6] == 0]
    if reason == "the driver did not stop at the cable pull" or reason == "the cable came back too soon" and unplugged and unplugged[-1] - unplugged[0] > 6.5:
        failed("the cable was out for more than 6.5 s, and the driver did not stop")
    if reason in ("the limit was not reached", "no cable pull seen", "the cable came back too soon"):
        crossed = run == "5" and any(s[1] > want["driver_v"] for s in during) or run == "6" and any(s[3] > want["driver_t"] for s in during)
        if crossed:
            failed("the battery was past the driver's test limit, and the driver did not stop")
        raise Verdict(5, f"INCONCLUSIVE: {reason}" + (". Do not lower the limit further" if "limit" in reason else ""))
    if reason == "a reading failed" or "a reading failed" in lines:
        raise Verdict(1, "ABORTED: a reading failed")
    if reason == "leaving the run":
        raise Verdict(1, "ABORTED: the run was ended from outside")

    # 2. who stopped, and why
    after_on = off - on
    proven = sum(s[2] > 50_000 for s in during)
    unsure = ""         # a stop that shows less than it should; judged last, so that it hides no fault
    kernel_stop = re.findall(r": (stop \(.*?\)|charging disabled: .*)", kernel)
    first = kernel_stop[0] if kernel_stop else "nothing"
    if run in "0123":
        expected = {"0": r"by hand", "1": rf"voltage (\d+) above {want['v_max']}", "2": rf"temperature (\d+) above {want['t_max']}",
                    "3": rf"temperature rise to (\d+), start {t0}, allowed -{STEP_T}"}[run]
        if not re.fullmatch(expected, reason) or first != "charging disabled: river_confirm 0" or checks:
            raise Verdict(1, f"ABORTED: stopped for another reason: {reason or first}; {'; '.join(checks)}")
        low, high = (6, 12) if run == "0" else (0, 3.5)
        what = f"the loop stopped it ({reason})"
    elif run == "4":
        gone = unplugged[0] if unplugged else None
        if first != "charging disabled: no USB input" or checks or reason:
            raise Verdict(1, f"ABORTED: stopped for another reason: {reason or first}; {'; '.join(checks)}")
        if gone is None:     # seen between two samples
            gone = max((s[0] for s in during if s[6] == 1), default=on)
        low, high, after_on = -0.1, 6.5, off - gone
        what = "the driver stopped it at the cable pull (no USB input)"
        # The driver also looks when the loop confirms: such a stop does not show its own 5 s check.
        if "refused" in said or any(float(x) > s[0] > on for x in said["confirm"] for s in samples if s[6] == 0):
            unsure = "a confirmation of the loop met the missing cable, so the driver's own check was not shown"
        if "watched" not in said or not good_end:
            raise Verdict(5, "INCONCLUSIVE: the 30 s with the cable back were not seen")
        if any(s[4] != "00" for s in samples if s[0] > off + 0.5):
            failed("charge enable was read as on after the stop")
    else:
        m = re.fullmatch(rf"battery at (\d+) uV, allowed 3000000 to {want['driver_v']} uV" if run == "5" else
                         rf"battery temperature (\d+), allowed 100 to {want['driver_t']} \(0\.1 degC\)", checks[0]) if len(checks) == 1 else None
        if not m or int(m[1]) <= want["driver_v" if run == "5" else "driver_t"] or first != "stop (safety check failed)" or reason:
            raise Verdict(1, f"ABORTED: stopped for another reason: {reason or first}; {'; '.join(checks)}")
        low, high = 4.5, 6.5
        # One short current dip lowers the voltage by up to about 40 mV (2026-12-23), more than what is to spare.
        # If the first check falls into it, the second one, 10 s after the start, must stop. The temperature has no such dips.
        if run == "5" and 9.5 <= after_on <= 11.5:
            low, high = 9.5, 11.5
            unsure = f"the driver stopped only at its second check, {after_on:.1f} s after the start; a short dip can hide the voltage from the first"
        what = f"the driver stopped it ({checks[0]})"
    if not low <= after_on <= high:
        failed(f"{what}, but {after_on:.1f} s after the {'pull' if run == '4' else 'start'}; expected {max(low, 0):g} to {high:g} s")
    if run in "0456" and proven < 2:
        raise Verdict(5, f"INCONCLUSIVE: {what}, but the battery current was never seen")

    # 3. the current ends. In run 4 the battery supplies the phone until the cable is back
    late = [s for s in samples if s[0] > off]
    if run == "4":
        if any(s[2] > 50_000 for s in late[1:]):        # the first gauge sample after a stop can be old
            failed("current into the battery after the stop")
        quiet = [s for s in late if s[6] == 1][-10:]
        if len(quiet) < 10 or not any(abs(a[2]) <= 50_000 and abs(b[2]) <= 50_000 for a, b in zip(quiet, quiet[1:])):
            failed("the current does not settle with the cable back")
    elif not any(abs(a[2]) <= 50_000 and abs(b[2]) <= 50_000 and b[0] <= off + 5 for a, b in zip(late, late[1:])):
        failed("no two current samples within 50 mA of zero in the 5 s after the stop")

    # The charge state says it too: 1042 alone does not (2026-12-23)
    if any(int(s[5], 16) & 7 in (1, 2, 3, 4) for s in late if s[6] == 1 and s[0] > off + 2):
        failed("the charger state still reads charging 2 s after the stop")

    # 4. the driver's own state
    latched = int(run in "56")
    if not said.get("state") or not said["state"][-1].startswith(f"charging=0 latched={latched} disable_failed=0"):
        failed(f"driver state: {said.get('state', ['not read'])[-1]}")
    if "wdog_armed=0" not in said["state"][-1]:
        failed("the driver does not report the chip's timer as off")
    if not good_end:
        raise Verdict(1, "ABORTED: the phone script ended with an error")
    if unsure:
        raise Verdict(5, f"INCONCLUSIVE: {unsure}")
    top = max((s[2] for s in during), default=0)
    return (f"PASSED, run {run} ({NAMES[run]}): {what} {after_on:.1f} s after the {'pull' if run == '4' else 'start'}; "
            f"up to {top // 1000} mA before, latched={latched}, registers as before")


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    try:
        print(analyse(Path(sys.argv[1])))
    except Verdict as verdict:
        print(verdict)
        sys.exit(verdict.code)
    except (KeyError, IndexError, ValueError, OSError) as error:
        print(f"NO RESULT: the evidence cannot be read ({type(error).__name__}: {error})")
        sys.exit(3)


if __name__ == "__main__":
    main()
