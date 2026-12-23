#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Verdict for one load of the charge-reset diagnostic.

Usage: analyse_reset.py FOLDER
The folder holds meta.txt (key=value lines from the PC), the kernel log as it reached the PC
(kmsg-*.txt: "PC-epoch kmsg-record"), regs-control.txt (the installed kernel after an ordinary
restart with the cable out), regs-before.txt (test image, before the load), regs-after.txt (the first full reading of the next
boot, or of the same boot if no reset came), and as evidence only pon-*.txt and
pstore.txt. The last output line is the verdict.
Exit: 0 charge enable was off after the reset; 6 it was ON; 1 no answer (aborted or
inconclusive), charge enable off; 3 the phone did not come back or could not be read;
4 other settings differ, or charging off is not verified.
Charge enable 01 is not proof of charging: after the chip's watchdog stopped the current on
2026-12-23 it still read 01. Before the reset charging needs the current, the charger state and
the enable together. After it, an enable of 01 counts as ON in any state, because the cable may
start the current; the report says whether the chip was charging at the reading.
The pulse leaves the charge current setting 0x1061 at 06. Whether it is still 06 after the reset
shows if the settings survived it: a finding, not a fault.
"""
from pathlib import Path
import re
import sys

CHARGING_UA = 100_000
PULSE_CURRENT = ("14", "06")     # 0x1061: 1 A at handover, 300 mA for the pulse
STATUS = {"1010", "1107", "1108", "1307", "1308", "1610", "1618"}   # live state, moves anyway
LIVE = STATUS | {"1006", "1106", "110b", "1310"}    # with the cable out these show it
PATH = {"1366"}     # where the input limit comes from: 02 after a plain restart, 03 after a boot from fastboot
KINDS = ("crash", "reboot", "power")


def charging(state):
    """0x1006: trickle to taper. 7 is disabled, also after a watchdog cutoff with the enable at 01."""
    return int(state, 16) & 7 in (1, 2, 3, 4)


def meta(folder):
    return dict(line.split("=", 1) for line in (folder / "meta.txt").read_text().splitlines() if "=" in line)


def kernel_lines(folder, run_id):
    """(PC time, text) of this run's records in kernel order, from all copies of the log."""
    records = {}
    for f in sorted(folder.glob("kmsg-*.txt")):
        for line in f.read_text(errors="replace").splitlines():
            if g := re.match(r"(?:\d+\.\d+ )?\d+,(\d+),\d+,[^;]*;(.*)", line):
                records.setdefault(int(g[1]), g[2])
    start = [n for n, t in records.items() if t == f"river-charge-reset-run {run_id} check"]
    return [records[n] for n in sorted(records) if start and n >= min(start)]


def readings(path):
    """({register: value}, {other: value}) of one regs file."""
    text = path.read_text() if path.exists() else ""
    return dict(re.findall(r"^([0-9a-f]{4}): ([0-9a-f]{2})$", text, re.M)), dict(re.findall(r"^([a-z]\w*) (\S+)$", text, re.M))


def analyse(folder):
    m = meta(folder)
    kind = m.get("kind", "")
    text = kernel_lines(folder, m.get("id", ""))
    samples = [(int(g[1]), int(g[2]), int(g[3]), int(g[4]), g[5], g[6]) for t in text
               if (g := re.match(r"river reset: sample \d+ t=(-?\d+) uv=(-?\d+) ua=(-?\d+) decic=(-?\d+) 1042=([0-9a-f]{2}) .*?1006=([0-9a-f]{2}) ", t))]
    on = "river reset: charging on" in text
    proven = f"river reset: charging proven, next: {kind}" in text
    trouble = [t for t in text if re.search(r"river reset: (ABORT|REFUSED|COULD NOT VERIFY|software stop)", t)]
    out = [f"kind: {kind}; charging on: {on}; current proven: {proven}; samples: {len(samples)}"]
    if samples:
        t, uv, ua, decic, enable, chip = samples[-1]
        out.append(f"last sample that reached the PC: {t / 1000:.2f} s, {uv / 1e6:.3f} V, {ua / 1000:.0f} mA, "
                   f"{decic / 10:.1f} C, 1042={enable} 1006={chip}")
    out += trouble

    # like with like: a restart with the cable out against the same without charging
    before, _ = readings(folder / ("regs-control.txt" if m.get("reset") == "yes" else "regs-before.txt"))
    after, state = readings(folder / "regs-after.txt")
    moved = [f"{a} {before[a]}->{after.get(a, '??')}" for a in sorted(before)
             if a not in LIVE | {"1042"} and before[a] != after.get(a)]
    low = m.get("reset") == "yes" and kind in KINDS and (before.get("1061"), after.get("1061")) == PULSE_CURRENT
    changed = [x for x in moved if x[:4] not in PATH and not (low and x[:4] == "1061")]
    cable = "unknown" if "1310" not in after else "in" if int(after["1310"], 16) & 0x10 else "out"
    if after:
        out.append(f"first reading: 1042={after.get('1042', '??')} 1006={after.get('1006', '??')} "
                   f"1651={after.get('1651', '??')} 1653={after.get('1653', '??')}, {state.get('uptime', '?')} s after the "
                   f"kernel start, release {m.get('release_after', '?')}, cable {cable}")
        out.append("settings before/after: " + (", ".join(moved) or "equal"))
        if m.get("reset") == "yes" and any("river reset: set 1061=06" == t for t in text):
            out.append("charge current setting 1061: " + (
                "still 06, so the charger's settings survived the reset; recover puts 14 back" if low else
                f"{after.get('1061', '??')}, was 06 before the reset: the reset or the boot chain wrote it"))
    for name in ("pon-before.txt", "pon-after.txt", "pstore.txt"):
        if (folder / name).exists() and (body := (folder / name).read_text(errors="replace").split("\n")):
            out += [f"{name[:-4]}: {x}" for x in body if x][-16:]

    def verdict():
        reset = m.get("reset")
        if reset not in ("yes", "no"):
            return 3, "NO ANSWER: the phone did not come back: treat charge enable as on, cable out"
        if "1042" not in after or not before:
            return 3, "NO ANSWER: the registers were not read: treat charge enable as on, cable out"
        now = charging(after.get("1006", "00"))
        if after["1042"] != "00" or now:
            where = f"after the reset ({kind})" if reset == "yes" else "without a reset"
            how = ("the chip is charging" if now and after["1042"] != "00" else
                   "the state is a charging one although the enable is off" if now else
                   "enable set, but the chip is not charging at this reading" + (", as the cable is out" if cable == "out" else ""))
            return 6, (f"LEFT ON {where}: 1042={after['1042']}, 1006={after.get('1006')}, cable {cable}: {how}. "
                       "Cable out, then the way back")
        if changed:
            return 4, "SETTINGS DIFFER, charge enable is off: " + ", ".join(changed)
        if any("COULD NOT VERIFY CHARGING OFF" in t for t in text) and reset == "no":
            return 4, "NOT VERIFIED: the module could not confirm charging off; the later reading says 00"
        if kind == "report":
            ok = (reset == "no" and not on and not trouble and "river reset: read only, not armed" in text
                  and any(re.search(r" exit rc=0$", t) for t in text))
            return (0, "REHEARSAL OK: read only, not armed, the log reached the PC") if ok \
                else (1, "REHEARSAL FAILED: see above")
        if kind not in KINDS:
            return 1, "INCONCLUSIVE: unknown kind"
        if reset == "no":
            why = re.sub(r"^river reset: (ABORT )?", "", trouble[0]) if trouble else "the log is incomplete"
            return 1, f"ABORTED, no reset: {why}; charge enable reads off"
        # The panic stop belongs to a crash, and a crash's last lines may still reach the PC.
        stops = [t for t in trouble if not (kind == "crash" and t == "river reset: software stop by the panic notifier")]
        if stops:
            return 1, "INCONCLUSIVE: before the reset: " + stops[0].removeprefix("river reset: ")
        if kind != "crash" and any(re.search(r"Kernel panic|Internal error|Oops", t) for t in text):
            return 1, "INCONCLUSIVE: the kernel crashed by itself before the wanted reset"
        if not on or not proven or not samples or samples[-1][2] <= CHARGING_UA or samples[-1][4] != "01" or not charging(samples[-1][5]):
            return 1, "INCONCLUSIVE: the log does not show real charging (current, state and enable) right before the reset"
        if cable != "out":
            return 1, f"INCONCLUSIVE: charge enable reads off, but the cable was {cable} at the reading"
        if kind == "crash":
            return 0, "LEFT OFF after the crash, with the panic stop in place. It does not show what the reset alone does"
        return 0, f"LEFT OFF after the reset ({kind}), no software stop seen. The reset, the boot chain or the cable pull cleared it"

    code, word = verdict()
    return code, out + [word]


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    code, report = analyse(Path(sys.argv[1]))
    print("\n".join(report))
    sys.exit(code)
