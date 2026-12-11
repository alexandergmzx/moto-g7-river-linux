#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""tone-segments.py: find tone bursts in a PC line-in recording and check their edges.

Desktop only. For a recording of the phone's headphone output while it
plays a sine (default 997 Hz) one or more times, it reports per channel:
  - the narrow-band level (RMS of the band freq +- bw, in dBFS with the
    wavcheck.py convention: a full-scale sine reads -3.0 dBFS) in windows
    of --win seconds,
  - the tone segments: runs of windows whose band level is at least
    --above dB over the baseline's band level, with gaps shorter than
    --merge seconds joined and runs shorter than --min-len dropped,
  - per segment: start, length, median band level,
  - per segment edge: the largest peak of the signal high-passed at --hp
    Hz (default 3000: removes mains hum and the tone, keeps clicks) within
    --edge seconds of the start and of the end, compared with the largest
    high-passed peak anywhere in the baseline recording.
    Calibration (river9, 2026-12-11): the one stream-start click heard
    sat 8.3 dB over the baseline's largest high-passed peak; unrelated
    line-in spikes in other recordings reached +4.4 dB.

Options:
  --baseline B.wav   recording with nothing playing (required: sets the
                     band floor and the baseline peak)
  --freq HZ          tone frequency (997)       --bw HZ    band half-width (20)
  --win S            window length (0.05)       --above DB on-threshold (20)
  --merge S          join gaps shorter (0.15)   --min-len S drop shorter runs (0.3)
  --edge S           edge half-width (0.3)      --hp HZ    click high-pass (3000)
  --expect-count N   pass only with exactly N segments in every channel
  --expect-level DB  ...and every segment's band level within --level-tol
                     (1.0) dB of DB
  --expect-total S   ...and the segments' total length at least S seconds
  --max-click DB     ...and no edge peak more than DB (default 6) over the
                     baseline's largest high-passed peak

Exit status: 0 = passed (or no expectation given), 1 = an expectation
failed, 2 = could not read a file. Run with python3 -I. Needs numpy.
"""
import argparse
import sys
import wave

import numpy as np


def read_wav(path):
    try:
        with wave.open(path, "rb") as w:
            rate = w.getframerate()
            ch = w.getnchannels()
            width = w.getsampwidth()
            raw = w.readframes(w.getnframes())
    except (OSError, wave.Error) as e:
        print(f"cannot read {path}: {e}", file=sys.stderr)
        sys.exit(2)
    if width == 2:
        x = np.frombuffer(raw, dtype="<i2").astype(np.float64) / 32768.0
    elif width == 4:
        x = np.frombuffer(raw, dtype="<i4").astype(np.float64) / 2147483648.0
    elif width == 3:
        b = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 3)
        v = (b[:, 0].astype(np.int32) | (b[:, 1].astype(np.int32) << 8)
             | (b[:, 2].astype(np.int32) << 16))
        v = np.where(v >= 1 << 23, v - (1 << 24), v)
        x = v.astype(np.float64) / 8388608.0
    else:
        print(f"{path}: unsupported sample width {width}", file=sys.stderr)
        sys.exit(2)
    return rate, x.reshape(-1, ch).T


def db(v):
    return 20.0 * np.log10(np.maximum(v, 1e-12))


def band_levels(x, rate, win, freq, bw):
    n = int(round(win * rate))
    nwin = len(x) // n
    hann = np.hanning(n)
    # power-correct for the window: sum(hann^2)/n
    norm = np.sum(hann ** 2)
    freqs = np.fft.rfftfreq(n, 1.0 / rate)
    sel = (freqs >= freq - bw) & (freqs <= freq + bw)
    out = np.empty(nwin)
    for i in range(nwin):
        seg = x[i * n:(i + 1) * n] * hann
        spec = np.abs(np.fft.rfft(seg)) ** 2
        # one-sided power -> mean square of the band component
        ms = 2.0 * np.sum(spec[sel]) / (n * norm)
        # dBFS where a full-scale sine is -3.0 (RMS 1/sqrt(2))
        out[i] = db(np.sqrt(ms))
    return out, n


def highpass(x, rate, fc):
    spec = np.fft.rfft(x)
    spec[np.fft.rfftfreq(len(x), 1.0 / rate) < fc] = 0
    return np.fft.irfft(spec, len(x))


def segments(on, win, merge, min_len):
    runs = []
    i = 0
    while i < len(on):
        if on[i]:
            j = i
            while j < len(on) and on[j]:
                j += 1
            runs.append([i, j])
            i = j
        else:
            i += 1
    merged = []
    for r in runs:
        if merged and (r[0] - merged[-1][1]) * win < merge:
            merged[-1][1] = r[1]
        else:
            merged.append(r)
    return [r for r in merged if (r[1] - r[0]) * win >= min_len]


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("wav")
    ap.add_argument("--baseline", required=True)
    ap.add_argument("--freq", type=float, default=997.0)
    ap.add_argument("--bw", type=float, default=20.0)
    ap.add_argument("--win", type=float, default=0.05)
    ap.add_argument("--above", type=float, default=20.0)
    ap.add_argument("--merge", type=float, default=0.15)
    ap.add_argument("--min-len", type=float, default=0.3)
    ap.add_argument("--edge", type=float, default=0.3)
    ap.add_argument("--expect-count", type=int, default=None)
    ap.add_argument("--expect-level", type=float, default=None)
    ap.add_argument("--expect-total", type=float, default=None)
    ap.add_argument("--level-tol", type=float, default=1.0)
    ap.add_argument("--hp", type=float, default=3000.0)
    ap.add_argument("--max-click", type=float, default=6.0)
    a = ap.parse_args()

    rate, x = read_wav(a.wav)
    brate, bx = read_wav(a.baseline)
    if brate != rate:
        print("baseline and recording rates differ", file=sys.stderr)
        sys.exit(2)
    check = (a.expect_count is not None or a.expect_level is not None
             or a.expect_total is not None)
    ok = True
    print(f"file {a.wav}: {rate} Hz, {x.shape[0]} ch, {x.shape[1] / rate:.2f} s; "
          f"band {a.freq:.0f} +- {a.bw:.0f} Hz, windows {a.win * 1000:.0f} ms")
    for c in range(x.shape[0]):
        bc = bx[min(c, bx.shape[0] - 1)]
        base_band, _ = band_levels(bc, rate, a.win, a.freq, a.bw)
        floor = float(np.median(base_band))
        base_click = float(db(np.max(np.abs(highpass(bc, rate, a.hp)))))
        lev, n = band_levels(x[c], rate, a.win, a.freq, a.bw)
        y = highpass(x[c], rate, a.hp)
        segs = segments(lev >= floor + a.above, a.win, a.merge, a.min_len)
        clipped = int(np.sum(np.abs(x[c]) >= 0.999))
        print(f"ch{c}: baseline band {floor:.1f} dBFS, baseline high-passed peak {base_click:.1f} dBFS; "
              f"{len(segs)} segments; clipped {clipped}")
        worst = -np.inf
        for k, (s0, e0) in enumerate(segs, 1):
            t0, t1 = s0 * a.win, e0 * a.win
            level = float(np.median(lev[s0:e0]))
            edges = []
            for t in (t0, t1):
                i0 = max(0, int((t - a.edge) * rate))
                i1 = min(len(y), int((t + a.edge) * rate))
                edges.append(float(db(np.max(np.abs(y[i0:i1])))) - base_click if i1 > i0 else -np.inf)
            worst = max(worst, max(edges))
            flag = ""
            if a.expect_level is not None and abs(level - a.expect_level) > a.level_tol:
                flag += " LEVEL"
            if check and max(edges) > a.max_click:
                flag += " CLICK"
            if flag:
                ok = False
            print(f"  seg {k:2d}: t {t0:7.2f}-{t1:7.2f} s ({t1 - t0:5.2f} s)  band {level:6.1f} dBFS  "
                  f"start edge {edges[0]:+5.1f} dB  end edge {edges[1]:+5.1f} dB{flag}")
        if a.expect_count is not None and len(segs) != a.expect_count:
            print(f"ch{c}: FAIL: {len(segs)} segments, expected {a.expect_count}")
            ok = False
        if clipped and check:
            ok = False
        total = sum(e0 - s0 for s0, e0 in segs) * a.win
        print(f"ch{c}: total tone time {total:.2f} s")
        if a.expect_total is not None and total < a.expect_total:
            print(f"ch{c}: FAIL: total tone time {total:.2f} s, expected at least {a.expect_total:.2f} s")
            ok = False
        if segs:
            print(f"ch{c}: worst edge {worst:+.1f} dB over the baseline's high-passed peak")
    if check:
        print("PASS" if ok else "FAIL")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
