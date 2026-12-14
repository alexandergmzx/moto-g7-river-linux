#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""mic-manifest-check.py: check a river24 microphone harness run before any analysis.

Usage: mic-manifest-check.py RUNDIR [--allow-fail] [-q]

RUNDIR is the local copy of /tmp/rmic/<runid> (scripts/river-mic-harness.sh makes it).
Checks:
  - status says state=DONE rc=0 (unless --allow-fail: then only the files are checked)
  - manifest.tsv: the header, 21 fields per take, no empty field, names [a-z0-9_-] and
    unique, req_s > 0, exp_bytes = 44 + 48000*2*2*req_s, bytes = exp_bytes = file size,
    arecord_rc 0, running_seen 1, aplay_rc 0 when something played, amp IRQ count unchanged
    for speaker takes, start <= end, t_on_ms/t_off_ms/t_play_ms '-' or file times (ms after
    the first captured frame) inside the take, t_on before t_off
  - each WAV: RIFF/WAVE, PCM 16-bit, 2 channels, 48 kHz, data length = req_s seconds
  - one sha256 row per take, matching the file and SHA256SUMS; no WAV outside the manifest
  - an END row last, with the take count and the mode of the rows
  - files/ (the copies mic-run.sh ran and played, when present): the two tone files carry
    their known sums; the runner's own sum is printed (unless -q)
Exit status: 0 all checks pass, 1 a check failed, 2 RUNDIR unreadable. Run with python3 -I.
"""
import argparse
import hashlib
import os
import re
import struct
import sys
from datetime import datetime

COLS = ["name", "mode", "input", "bias", "play", "start_utc", "end_utc", "req_s", "bytes",
        "exp_bytes", "arecord_rc", "aplay_rc", "running_seen", "irq_before", "irq_after",
        "t_on_ms", "t_off_ms", "t_play_ms", "bias_switches", "regs", "micvdd"]
RATE, CH = 48000, 2
NAME = re.compile(r"^[a-z0-9_-]+$")
TONE_SUMS = {
    "sine997_-20dBFS_48k_s16_5s.wav": "446dcbac2f9668f602e6636a6511e7f5f15235e472f7cefb4e02f9ab899bfcb6",
    "spk-997-m20-2s.wav": "8b1a11bd89ad590e4ade574c1cc2a383663a4e95555693d227db9e298d341905",
}


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def wav_problems(path, secs):
    with open(path, "rb") as f:
        head = f.read(44)
    if len(head) < 44 or head[0:4] != b"RIFF" or head[8:12] != b"WAVE" or head[12:16] != b"fmt ":
        return ["not a canonical RIFF/WAVE header"]
    tag, ch, rate, _, _, bits = struct.unpack_from("<HHIIHH", head, 20)
    out = []
    if (tag, ch, rate, bits) != (1, CH, RATE, 16):
        out.append(f"format tag {tag} {ch} ch {rate} Hz {bits} bit (want PCM 2 ch 48000 Hz 16 bit)")
    if head[36:40] != b"data":
        out.append("no data chunk at byte 36")
    else:
        n = struct.unpack_from("<I", head, 40)[0]
        if n != RATE * CH * 2 * secs:
            out.append(f"data chunk {n} bytes, want {RATE * CH * 2 * secs}")
    return out


def check(rundir, allow_fail=False):
    errs = []
    st = os.path.join(rundir, "status")
    if os.path.exists(st):
        with open(st) as f:
            status = f.read().strip()
        if not allow_fail and not re.match(r"^state=DONE .*\brc=0\b", status):
            errs.append(f"status: {status}")
    elif not allow_fail:
        errs.append("no status file")
    man = os.path.join(rundir, "manifest.tsv")
    with open(man) as f:
        lines = [l.rstrip("\n") for l in f]
    if not lines or lines[0] != "#" + "\t".join(COLS):
        errs.append("manifest header differs from the expected columns")
    rows, sums, end = [], {}, None
    for i, l in enumerate(lines[1:], 2):
        if not l:
            errs.append(f"line {i}: empty")
            continue
        p = l.split("\t")
        if end is not None:
            errs.append(f"line {i}: after END")
        if p[0] == "sha256":
            if len(p) != 3:
                errs.append(f"line {i}: sha256 row with {len(p)} fields")
            else:
                sums[p[2]] = p[1]
        elif p[0] == "END":
            end = p
        else:
            rows.append((i, p))
    if end is None:
        errs.append("no END row (run incomplete)")
    seen = set()
    modes = set()
    for i, p in rows:
        if len(p) != len(COLS):
            errs.append(f"line {i}: {len(p)} fields, want {len(COLS)}")
            continue
        r = dict(zip(COLS, p))
        n = r["name"]
        modes.add(r["mode"])
        for k, v in r.items():
            if v == "":
                errs.append(f"{n}: field {k} empty")
        if not NAME.match(n):
            errs.append(f"{n}: name not [a-z0-9_-]")
        if n in seen:
            errs.append(f"{n}: duplicate")
        seen.add(n)
        try:
            secs = int(r["req_s"])
            exp = 44 + RATE * CH * 2 * secs
            if secs <= 0:
                errs.append(f"{n}: req_s {secs}")
            if int(r["exp_bytes"]) != exp:
                errs.append(f"{n}: exp_bytes {r['exp_bytes']}, want {exp}")
            if r["bytes"] != r["exp_bytes"]:
                errs.append(f"{n}: bytes {r['bytes']} != exp_bytes {r['exp_bytes']}")
        except ValueError:
            errs.append(f"{n}: req_s/bytes not numbers")
            secs, exp = 0, -1
        if r["arecord_rc"] != "0":
            errs.append(f"{n}: arecord rc {r['arecord_rc']}")
        if r["running_seen"] != "1":
            errs.append(f"{n}: capture never seen RUNNING")
        if r["play"] != "none" and r["aplay_rc"] != "0":
            errs.append(f"{n}: aplay rc {r['aplay_rc']}")
        if r["play"].startswith("spk") and r["irq_before"] != r["irq_after"]:
            errs.append(f"{n}: amp IRQ {r['irq_before']} -> {r['irq_after']}")
        try:
            t0 = datetime.strptime(r["start_utc"], "%Y-%m-%dT%H:%M:%SZ")
            t1 = datetime.strptime(r["end_utc"], "%Y-%m-%dT%H:%M:%SZ")
            if t1 < t0:
                errs.append(f"{n}: ends before it starts")
        except ValueError:
            errs.append(f"{n}: bad timestamps")
        tms = {}
        for k in ("t_on_ms", "t_off_ms", "t_play_ms"):
            v = r[k]
            if v == "-":
                continue
            if not re.match(r"^[0-9]+$", v):
                errs.append(f"{n}: {k} '{v}' not '-' or a whole number of ms")
            elif secs > 0 and int(v) >= secs * 1000:
                errs.append(f"{n}: {k} {v} ms is not inside the {secs} s take")
            else:
                tms[k] = int(v)
        if "t_on_ms" in tms and "t_off_ms" in tms and tms["t_off_ms"] <= tms["t_on_ms"]:
            errs.append(f"{n}: t_off_ms {tms['t_off_ms']} not after t_on_ms {tms['t_on_ms']}")
        w = os.path.join(rundir, n + ".wav")
        if not os.path.isfile(w):
            errs.append(f"{n}: {n}.wav missing")
            continue
        size = os.path.getsize(w)
        if size != exp:
            errs.append(f"{n}: file {size} bytes, want {exp}")
        errs += [f"{n}: {e}" for e in wav_problems(w, secs)]
        if n + ".wav" not in sums:
            errs.append(f"{n}: no sha256 row")
        elif sha256(w) != sums[n + ".wav"]:
            errs.append(f"{n}: sha256 differs from the manifest")
    if end is not None:
        if len(end) < 3 or end[1] != str(len(rows)):
            errs.append(f"END says {end[1] if len(end) > 1 else '?'} takes, manifest has {len(rows)}")
        if modes and len(end) > 2 and modes != {end[2]}:
            errs.append(f"END mode {end[2]} vs rows {sorted(modes)}")
    extra = set(sums) - {p[0] + ".wav" for _, p in rows}
    if extra:
        errs.append(f"sha256 rows without a take: {sorted(extra)}")
    wavs = {f for f in os.listdir(rundir) if f.endswith(".wav")}
    stray = wavs - {p[0] + ".wav" for _, p in rows}
    if stray:
        errs.append(f"WAV files outside the manifest: {sorted(stray)}")
    ss = os.path.join(rundir, "SHA256SUMS")
    if rows and os.path.exists(ss):
        with open(ss) as f:
            for l in f:
                parts = l.split()
                if len(parts) == 2 and sums.get(parts[1].lstrip("*")) != parts[0]:
                    errs.append(f"SHA256SUMS and manifest differ for {parts[1]}")
    elif rows:
        errs.append("no SHA256SUMS")
    fdir = os.path.join(rundir, "files")
    if os.path.isdir(fdir):
        for f, want in TONE_SUMS.items():
            p = os.path.join(fdir, f)
            if os.path.isfile(p) and sha256(p) != want:
                errs.append(f"files/{f}: sha256 differs from the known test file")
    return rows, errs


def runner_sum(rundir):
    p = os.path.join(rundir, "files", "mic-run.sh")
    return sha256(p) if os.path.isfile(p) else None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("rundir")
    ap.add_argument("--allow-fail", action="store_true", help="do not require state=DONE rc=0")
    ap.add_argument("-q", "--quiet", action="store_true", help="print problems only")
    a = ap.parse_args(argv)
    try:
        rows, errs = check(a.rundir, a.allow_fail)
    except OSError as e:
        sys.stderr.write(f"mic-manifest-check: {e}\n")
        return 2
    for e in errs:
        print(f"FAIL {e}")
    rs = runner_sum(a.rundir)
    if rs and not a.quiet:
        print(f"mic-manifest-check: files/mic-run.sh sha256 {rs}")
    if not a.quiet or errs:
        print(f"mic-manifest-check: {len(rows)} take(s), {'PASS' if not errs else f'{len(errs)} problem(s)'}")
    return 0 if not errs else 1


if __name__ == "__main__":
    sys.exit(main())
