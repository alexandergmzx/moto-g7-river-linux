#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Verdict for one load of the watchdog cutoff diagnostic.

Usage: analyse_cutoff.py FOLDER
The folder holds meta.txt (key=value lines from the PC), the kernel log as it reached the PC
(kmsg-wifi.txt, kmsg-usb.txt, kmsg-after.txt: "PC-epoch kmsg-record"), trace.txt (the phone's
trace instance and its statistics) and regs-before.txt / regs-after.txt. The last output line is
the verdict. The order of events is judged by ../check_cutoff_trace.py.
The phone's own sampler logs the panel state (bl_power/brightness) about once a second; a change
during the load makes a pulse INCONCLUSIVE and fails a rehearsal: the phone's own draw changed.
Exit: 0 the chip cut the current; 5 it did not; 1 aborted or inconclusive; 3 the phone reset or
did not come back; 4 charging off or the registers not verified.
"""
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import check_cutoff_trace  # noqa: E402

IDLE_UA, CHARGING_UA = 50_000, 100_000
# The bite is due about 8 s after the bark (inferred); the gauge may show the fall 2 s late.
FALL_S = (7.0, 12.0)
FULL_UV = 4_150_000             # near the 4.20 V float a fall could be the normal end of charge
STATUS = {"1010", "1107", "1108", "110a", "1307", "1308", "1610", "1618"}   # live state, moves anyway
MARK_FROM_BARK_MS = 5000       # 0x160c back to 01 later than this after the bark: the bite's mark
MARK_HOLD = 3                   # and 01 for at least this many samples in a row
PANEL = re.compile(r"river-cutoff-battery .*\bpanel=(\S+)")
USB_I = re.compile(r"river-cutoff-battery .*\busb_i=(-?\d+)")
KERNEL_MARK = re.compile(r"(\s\d+\.\d+): (?:\S+|\S+ \[\w+\]): river_cutoff_kernel_(bark|software_stop|verified_off)$")


def meta(folder):
    return dict(line.split("=", 1) for line in (folder / "meta.txt").read_text().splitlines() if "=" in line)


def kernel_lines(folder, run_id):
    """Text of this run's records in kernel order, from all copies of the log."""
    records = {}
    for f in sorted(folder.glob("kmsg-*.txt")):
        for line in f.read_text(errors="replace").splitlines():
            if g := re.match(r"(?:\d+\.\d+ )?\d+,(\d+),\d+,[^;]*;(.*)", line):
                records.setdefault(int(g[1]), g[2])
    start = [n for n, t in records.items() if t == f"river-cutoff-run {run_id} check"]
    return [records[n] for n in sorted(records) if start and n >= min(start)]


def registers(path):
    if not path.exists():
        return {}
    return dict(re.findall(r"^([0-9a-f]{4}): ([0-9a-f]{2})$", path.read_text(), re.M))


def read_trace(path):
    """The trace with the module's markers in the form the checker reads, and a fault or None."""
    if not path.exists():
        return "", "no trace"
    trace, _, stats = path.read_text(errors="replace").partition("=== per-CPU statistics")
    lost = re.findall(r"^(overrun|commit overrun|dropped events): (\d+)$", stats, re.M)
    if not lost or any(int(n) for _, n in lost):
        return trace, "the trace lost events or has no statistics"
    return "\n".join(KERNEL_MARK.sub(r"\1: tracing_mark_write: river_cutoff_\2", x)
                     for x in trace.splitlines()), None


def current_story(trace):
    """(bark, software stop, samples between enable and that stop) from the trace, or None."""
    times, samples, enable = {}, [], None
    for line in trace.splitlines():
        if not (g := check_cutoff_trace.EVENT.search(line)):
            continue
        t, kind, payload = float(g[1]), g[2], g[3]
        if s := check_cutoff_trace.SAMPLE.fullmatch(payload):
            samples.append((t, int(s[1])))
        elif kind == "tracing_mark_write":
            times.setdefault(payload, t)
        elif kind == "regmap_reg_write" and payload.endswith("reg=1042 val=1"):
            enable = t
    bark, stop = times.get("river_cutoff_bark"), times.get("river_cutoff_software_stop")
    if None in (bark, stop, enable):
        return None
    return bark, stop, [(t, ua) for t, ua in samples if enable < t < stop]


def bite_mark(samples, bark):
    """(last sample at 00, first sample back at 01) in ms after arming, or None.

    0x160c reads 01 while the watchdog counts and 00 from the bark; on river the bite restarted
    the count and it read 01 again about 8.3 s after the bark. Only a clean mark counts: the first
    sample at or after the bark already reads 00, and the 01 holds for MARK_HOLD samples in a row
    (a single flicker is not a mark). Informational only: the verdict rests on the battery current."""
    seen = [(t, regs["160c"]) for t, *_, regs in samples if t >= bark and "160c" in regs]
    if not seen or seen[0][1] != "00":
        return None
    off = None
    for n, (t, value) in enumerate(seen):
        if value == "00":
            off = t
        elif value == "01":
            held = len(seen[n:n + MARK_HOLD]) == MARK_HOLD and all(v == "01" for _, v in seen[n:n + MARK_HOLD])
            return (off, t) if held and t >= bark + MARK_FROM_BARK_MS else None
    return None


def panel_key(state):
    """What of a panel state costs power: bl_power, and the brightness only while the backlight is on.

    bl_power 1 to 4 is a powered-down backlight (4 seen on river); a brightness rewrite then draws nothing."""
    return ",".join(x.split("/")[0] if x.split("/")[0] in ("1", "2", "3", "4") else x for x in state.split(","))


def panel_story(text):
    """(report line or None, the first change as "a -> b" or None) from the phone sampler's lines."""
    states = [g[1] for t in text if (g := PANEL.match(t))]
    if not states:
        return None, None
    for n, (a, b) in enumerate(zip(states, states[1:])):
        if panel_key(a) != panel_key(b):
            return f"panel (bl_power/brightness) changed at reading {n + 2} of {len(states)}: {a} -> {b}", f"{a} -> {b}"
    if len(set(states)) > 1:
        return (f"panel (bl_power/brightness): backlight off in all {len(states)} readings; only the brightness "
                f"changed ({' -> '.join(dict.fromkeys(states))}), which costs nothing while off"), None
    return f"panel (bl_power/brightness): {states[0]} in all {len(states)} readings", None


def analyse(folder):
    m = meta(folder)
    text = kernel_lines(folder, m.get("id", ""))
    out = []

    samples = []
    for t in text:
        if g := re.match(r"river cutoff: sample \d+ t=(-?\d+) uv=(-?\d+) ua=(-?\d+) decic=(-?\d+)((?: [0-9a-f]{4}=[0-9a-f]{2})+)$", t):
            samples.append((int(g[1]), int(g[2]), int(g[3]), int(g[4]), dict(x.split("=") for x in g[5].split())))
    barks = [int(g[1]) for t in text if (g := re.match(r"river cutoff: bark \d+ t=(-?\d+)", t))]
    charging = any(t.startswith("river cutoff: armed") for t in text)
    touched = charging or any(t.startswith("river cutoff: set ") for t in text)
    finished = next((g for t in text if (g := re.match(r"river cutoff: finished rc=(-?\d+) barks=\d+ backstop=(\d)", t))), None)
    trouble = [t for t in text if re.search(r"ABORT|REFUSED|COULD NOT VERIFY", t)]
    out.append(f"charging pulse: {charging}; samples: {len(samples)}"
               + (f", last at {samples[-1][0] / 1000:.2f} s" if samples else ""))
    out += [f"bark at {b / 1000:.2f} s after arming" for b in barks]
    if samples:
        out.append(f"highest: {max(s[1] for s in samples) / 1e6:.3f} V, {max(s[2] for s in samples) / 1000:.0f} mA, "
                   f"{max(s[3] for s in samples) / 10:.1f} C")
    for a, b in zip(samples, samples[1:]):
        out += [f"change at {b[0] / 1000:.2f} s: {r} {a[4][r]}->{b[4][r]}" + (" (live status)" if r in STATUS else "")
                for r in b[4] if r in a[4] and a[4][r] != b[4][r]]
    out += [t for t in text if "river cutoff: status" in t or " not verified: " in t] + trouble
    panel_line, panel_change = panel_story(text)
    out.append(panel_line or "panel: not logged")
    if usb_i := [int(g[1]) for t in text if (g := USB_I.match(t))]:
        out.append(f"USB input current sense: {min(usb_i)} to {max(usb_i)} uV (raw, scale unverified)")

    before, left = registers(folder / "regs-before.txt"), registers(folder / "regs-after.txt")
    changed = [f"{a} {before[a]}->{left.get(a, '??')}" for a in sorted(before) if a not in STATUS and before[a] != left.get(a)]
    if left:
        out.append("registers before/after: " + (", ".join(changed) or "equal"))
    trace, trace_fault = read_trace(folder / "trace.txt")
    mark = bite_mark(samples, barks[0]) if barks else None
    if barks:
        out.append(f"bite mark: 0x160c back to 01 at {(mark[1] - barks[0]) / 1000:.1f} s after the bark "
                   f"(00 until {(mark[0] - barks[0]) / 1000:.1f} s)" if mark else "bite mark: not seen")

    def verdict():
        if m.get("reset") == "yes":
            at = f"{samples[-1][0] / 1000:.1f} s after arming" if samples else "before arming was logged"
            return 3, f"ABORTED: the phone reset {at}; charge enable after a reset is not known until it is read"
        if m.get("reset") != "no":
            return 3, "ABORTED: the phone did not answer again: treat charging as on"
        if any("COULD NOT VERIFY" in t for t in text):
            return 4, "ABORTED: charging off or the registers NOT verified"
        if touched and not ("river cutoff: charging off verified" in text and "river cutoff: restored" in text):
            return 4, "ABORTED: the log does not show charging off and the registers back"
        if m.get("mode") == "report":
            ok = (not touched and not trouble and "river cutoff: read only, not armed" in text and not trace_fault
                  and "river_cutoff_kernel_report" in trace and len(re.findall(check_cutoff_trace.SAMPLE, trace)) >= 8
                  and "river_cutoff_end" in trace and not re.search(r"reg=(0x)?1042 ", trace) and left and not changed
                  and any(re.search(r" exit rc=0$", t) for t in text) and not panel_change)
            return (0, "REHEARSAL OK: read only, not armed, log and trace reached the PC") if ok \
                else (1, "REHEARSAL FAILED: see above" + (f" ({trace_fault})" if trace_fault else ""))
        if trouble or not charging or not finished or finished[1] != "0" or finished[2] != "0":
            why = re.sub(r"^river cutoff: (ABORT )?", "", trouble[0]) if trouble else "the log is incomplete"
            return 1, f"ABORTED: {why}" + ("; charging off, registers restored" if touched else "; not armed")
        if not left or changed:
            return 4, "ABORTED: registers differ after the test: " + (", ".join(changed) or "no reading")
        if panel_change:
            return 1, f"INCONCLUSIVE: the panel state changed during the pulse ({panel_change}), so the phone's own draw changed"
        if trace_fault:
            return 1, f"INCONCLUSIVE: {trace_fault}"
        story = current_story(trace)
        if not story:
            return 1, "INCONCLUSIVE: the trace misses the enable write, the bark or the stop"
        bark, stop, current = story
        late = [ua for t, ua in current if t > bark + FALL_S[1]]
        if len(late) >= 8 and min(ua for t, ua in current if t > bark) > CHARGING_UA:
            return 5, (f"NO CUTOFF: {min(late) / 1000:.0f} mA or more until the software stop, "
                       f"{stop - bark:.1f} s after the bark")
        try:
            check_cutoff_trace.verify(trace)
        except ValueError as error:
            return 1, f"INCONCLUSIVE: {error}"
        fall = next(t for t, ua in current if t > bark and abs(ua) <= IDLE_UA)
        if any(abs(ua) > IDLE_UA for t, ua in current if t >= fall):
            return 1, "INCONCLUSIVE: the current fell and came back"
        if not FALL_S[0] <= fall - bark <= FALL_S[1]:
            return 1, f"INCONCLUSIVE: the current fell {fall - bark:.1f} s after the bark, where no bite is due"
        # The module's own readings: what else could have ended the charge?
        charged = [s for s in samples if s[2] > CHARGING_UA]
        off = [s for s in samples if s[0] > barks[0] + FALL_S[1] * 1000]
        if not charged or not off or any(abs(s[2]) > IDLE_UA for s in off):
            return 1, "INCONCLUSIVE: the module's own current readings do not agree"
        if max(s[1] for s in charged) >= FULL_UV:
            return 1, "INCONCLUSIVE: the battery was near full, so the charge may have ended by itself"
        if any(int(s[4]["1006"], 16) & 7 == 5 for s in samples):
            return 1, "INCONCLUSIVE: the charger reported a finished charge"
        if any(int(s[4]["1340"], 16) & 1 or int(s[4]["110b"], 16) & 0x40 for s in samples):
            return 1, "INCONCLUSIVE: the USB input was suspended"
        # The phone script no longer reads the USB voltage (2026-12-21): the plug-in bit tells a cable out.
        if any("1310" in s[4] and not int(s[4]["1310"], 16) & 0x10 for s in samples):
            return 1, "INCONCLUSIVE: the cable was out (0x1310 plug-in clear) during the pulse"
        # An input restart (second try, 5.05 s: 1107 00, 110b bit 7 clear) also drops the current to
        # zero, so it is never taken for the bite. Logs from before 1107 was sampled lack the key.
        if restart := next((s for s in samples if s[4].get("1107") == "00"
                            or ("110b" in s[4] and not int(s[4]["110b"], 16) & 0x80)), None):
            return 1, (f"INCONCLUSIVE: the charger's input restarted or was cut at {restart[0] / 1000:.2f} s "
                       f"(1107 {restart[4].get('1107')}, 110b {restart[4].get('110b')})")
        if any(int(s[4]["100d"], 16) & 0x3f for s in samples):
            return 1, "INCONCLUSIVE: a battery temperature fault bit was set"
        return 0, (f"CUTOFF SEEN: battery current at zero {fall - bark:.1f} s after the bark, "
                   f"{stop - fall:.1f} s before any software stop"
                   + (f"; bite mark at {(mark[1] - barks[0]) / 1000:.1f} s" if mark else ""))

    code, word = verdict()
    return code, out + [word]


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    code, report = analyse(Path(sys.argv[1]))
    print("\n".join(report))
    sys.exit(code)
