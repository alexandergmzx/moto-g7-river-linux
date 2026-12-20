#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Verdict for one load of the watchdog bite diagnostic.

Usage: analyse_bite.py FOLDER
The folder holds meta.txt (key=value lines from the PC), the kernel log as it reached the PC
(kmsg-wifi.txt, kmsg-usb.txt: "PC-epoch kmsg-record"), kmsg-after.txt if the same boot
answered afterwards, and regs-before.txt / regs-after.txt. The last output line is the verdict.
Exit: 0 result, registers back; 1 aborted or incomplete; 3 the phone reset or did not come
back; 4 registers not verified as restored.
"""
from pathlib import Path
import re
import sys

BARK_POSTPONED_MS = 22000       # without a pet the bark comes at 16.4 s, with one at 26.4 s
BITE_FROM_BARK_MS = 5000        # changes later than this after the bark count as the bite's
RETURN_HOLD = 3                 # a value back after the bark counts only if it holds this many samples
STATUS = {"1010", "1107", "1108", "1307", "1308", "1610", "1618"}   # live state, moves anyway


def meta(folder):
    return dict(line.split("=", 1) for line in (folder / "meta.txt").read_text().splitlines() if "=" in line)


def kernel_lines(folder, run_id):
    """Records of this run, by kernel sequence number, from all copies of the log."""
    records, seen_by = {}, {}
    for name in ("wifi", "usb", "after"):
        f = folder / f"kmsg-{name}.txt"
        if not f.exists():
            continue
        for line in f.read_text(errors="replace").splitlines():
            g = re.match(r"(?:(\d+\.\d+) )?\d+,(\d+),(\d+),[^;]*;(.*)", line)
            if not g:
                continue
            records.setdefault(int(g[2]), (int(g[3]) / 1e6, g[4]))
            if g[1]:
                seen_by.setdefault(name, []).append((float(g[1]), int(g[2])))
    start = [n for n, (_, t) in records.items() if t == f"river-bite-run {run_id} check"]
    first = min(start) if start else None
    if first is None:
        return [], seen_by
    return [records[n] for n in sorted(records) if n >= first], \
        {k: [x for x in v if x[1] >= first] for k, v in seen_by.items()}


def registers(path):
    if not path.exists():
        return {}
    return dict(re.findall(r"^([0-9a-f]{4}): ([0-9a-f]{2})$", path.read_text(), re.M))


def returns(samples, bark):
    """(register, last sample away, first sample back, value away, value back) for each register
    that has left its value by the first sample at or after the bark and gets it back later than
    BITE_FROM_BARK_MS after it, holding it for RETURN_HOLD samples in a row (no single flicker)."""
    found = []
    for a in sorted({a for _, regs in samples for a in regs} - STATUS):
        before = {regs[a] for t, regs in samples if t < bark and a in regs}
        seen = [(t, regs[a]) for t, regs in samples if t >= bark and a in regs]
        if not seen or seen[0][1] in before:
            continue                # not away at the bark: a later change is counted elsewhere
        away = None
        for n, (t, v) in enumerate(seen):
            if v not in before:
                away = (t, v)
                continue
            held = len(seen[n:n + RETURN_HOLD]) == RETURN_HOLD and all(x == v for _, x in seen[n:n + RETURN_HOLD])
            if held and t >= bark + BITE_FROM_BARK_MS:
                found.append((a, away[0], t, away[1], v))
            break
    return found


def analyse(folder):
    m = meta(folder)
    mode = m.get("mode", "")
    lines, seen_by = kernel_lines(folder, m.get("id", ""))
    text = [t for _, t in lines]
    out = []

    for name, got in seen_by.items():
        gaps = [b[0] - a[0] for a, b in zip(got, got[1:])]
        out.append(f"stream {name}: {len(got)} lines, longest gap {max(gaps, default=0):.1f} s")
    if lines and lines[-1]:
        out.append(f"last line: [{lines[-1][0]:.3f}] {lines[-1][1]}")

    samples, after = [], {}
    for t in text:
        g = re.match(r"river bite: (sample|after) (\d+) t=(-?\d+)((?: [0-9a-f]{4}=[0-9a-f]{2})+)$", t)
        if g:
            regs = dict(x.split("=") for x in g[4].split())
            if g[1] == "sample":
                samples.append((int(g[3]), regs))
            else:
                after = regs
    barks = [int(g[1]) for t in text if (g := re.match(r"river bite: bark \d+ t=(-?\d+)", t))]
    pets = [int(g[1]) for t in text if (g := re.match(r"river bite: pet t=(\d+)", t))]
    armed = any("armed mode=" in t for t in text)
    finished = next((int(g[1]) for t in text if (g := re.match(r"river bite: finished rc=(-?\d+)", t))), None)
    trouble = [t for t in text if re.search(r"ABORT|REFUSED|COULD NOT VERIFY", t)]
    out += [t for t in text if " not verified: " in t]      # a failed try; the next one may pass
    out.append(f"armed: {armed}; samples: {len(samples)}"
               + (f", last at {samples[-1][0] / 1000:.2f} s" if samples else ""))
    out += [f"bark at {b / 1000:.2f} s after arming" for b in barks]
    out += [f"pet at {p / 1000:.2f} s" for p in pets]
    out += [t for t in text if "status " in t and "river bite" in t]
    out += trouble
    late = [(a[0], b[0] - a[0]) for a, b in zip(samples, samples[1:]) if b[0] - a[0] > 1000]
    out += [f"sample gap of {g / 1000:.1f} s at {t / 1000:.1f} s" for t, g in late]

    battery = [(s, dict(re.findall(r"(\w+)=(-?\w+)", t))) for s, t in lines if "river-bite-battery" in t]
    for key, scale, unit in (("i", 1000, "mA"), ("v", 1e6, "V"), ("usb", 1e6, "V")):
        x = [int(b[key]) / scale for _, b in battery if re.fullmatch(r"-?\d+", b.get(key, ""))]
        if x:
            out.append(f"battery log {key}: min {min(x):.3f} max {max(x):.3f} {unit}, {len(x)} readings")

    before, left = registers(folder / "regs-before.txt"), registers(folder / "regs-after.txt")
    changed = [f"{a} {before[a]}->{left[a]}" for a in sorted(before) if a in left and before[a] != left[a]]
    moved = [c for c in changed if c[:4] in STATUS]
    changed = [c for c in changed if c[:4] not in STATUS]
    if left:
        out.append("registers before/after: " + (", ".join(changed) or "equal")
                   + (f" (live status moved: {', '.join(moved)})" if moved else ""))

    bark = barks[0] if barks else None
    news = []
    if bark is not None:
        early, told = {}, set()
        for t, regs in samples:
            for a, v in regs.items():
                if t < bark + BITE_FROM_BARK_MS:
                    early.setdefault(a, set()).add(v)
                elif v not in early.get(a, set()) and (a, v) not in told:
                    told.add((a, v))
                    news.append((t, a, v, "/".join(sorted(early.get(a, {"?"})))))
        out += [f"change at {t / 1000:.2f} s ({(t - bark) / 1000:.2f} s after the bark): {a} {old}->{v}"
                + (" (live status)" if a in STATUS else "") for t, a, v, old in news]
        # A value that leaves at the bark and comes back later: the bite restarting the count
        # (0x160c: 01 while counting, 00 from the bark, 01 again about 8 s later).
        for a, t0, t1, off, v in returns(samples, bark):
            news.append((t1, a, v, off))
            out.append(f"bite mark: {a} back to {v} between {(t0 - bark) / 1000:.2f} and "
                       f"{(t1 - bark) / 1000:.2f} s after the bark ({off} from the bark)")
        news.sort(key=lambda n: n[0])
    effect = [n for n in news if n[1] not in STATUS]
    if len(barks) > 1:
        out.append("the timer repeats without a pet")

    def verdict():
        last = samples[-1][0] if samples else None
        if m.get("reset") == "yes":
            back = f"back on {m.get('release_after', '?')}"
            if m.get("dry") != "1" and mode == "bite" and bark is not None and last >= bark + BITE_FROM_BARK_MS:
                return 3, f"BITE SEEN: reset, after {last / 1000:.1f} s armed ({(last - bark) / 1000:.1f} s after the bark); {back}"
            when = f"{last / 1000:.1f} s after arming" if last is not None else "before arming was logged"
            return 3, f"ABORTED: the phone reset {when}, not where a bite was expected; {back}"
        if m.get("reset") == "unknown":
            return 3, "ABORTED: the phone did not answer again"
        if any("COULD NOT VERIFY" in t for t in text) or (armed and not any(t == "river bite: restored" for t in text)):
            return 4, "ABORTED: registers NOT verified as restored"
        if m.get("dry") == "1":
            ok = (finished is None and not trouble and not armed and any("read only, not armed" in t for t in text)
                  and len(battery) >= 8 and any(re.search(r" exit rc=0$", t) for t in text)
                  and seen_by.get("wifi"))
            return (0, "REHEARSAL OK: read only, not armed, the log reached the PC") if ok \
                else (1, "REHEARSAL FAILED: see above")
        if not armed or finished is None or trouble or finished != 0:
            return 1, "ABORTED: " + (re.sub(r"^river bite: (ABORT )?", "", trouble[0]) if trouble else
                                     "log incomplete" if finished is None else f"rc {finished}") \
                + ("; registers restored" if armed else "; not armed")
        if not before or not left or after.get("1042") != "00":
            return 4, "ABORTED: no register comparison after the test"
        if changed and mode == "pet":
            return 4, "ABORTED: registers differ after the test: " + ", ".join(changed)
        if mode == "pet":
            if not pets:
                return 1, "ABORTED: the bark came before the pet"
            return 0, (f"PET POSTPONES THE BARK: bark at {bark / 1000:.2f} s, pet at {pets[0] / 1000:.2f} s"
                       if bark >= BARK_POSTPONED_MS else
                       f"PET DOES NOT POSTPONE THE BARK: bark at {bark / 1000:.2f} s")
        if effect or changed:
            what = ", ".join(f"{a} {old}->{v} at {t / 1000:.1f} s" for t, a, v, old in effect)
            if changed:
                return 4, f"BITE SEEN: no reset, registers LEFT DIFFERENT: {', '.join(changed)}" + (f"; during: {what}" if what else "")
            return 0, f"BITE SEEN: no reset, registers {what}; back to the values before"
        return 0, (f"NO EFFECT SEEN in window: {(last - bark) / 1000:.1f} s past the bark at {bark / 1000:.2f} s, "
                   "no reset, no register change (a bite may have passed unseen)")

    code, word = verdict()
    return code, out + [word]


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    code, report = analyse(Path(sys.argv[1]))
    print("\n".join(report))
    sys.exit(code)
