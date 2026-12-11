#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""mic-analyse.py: analysis of river24 microphone harness runs (desktop only).

Usage:
  mic-analyse.py RUNDIR [-o OUTDIR] [--played WAV]   a run copied by river-mic-harness.sh
                                                     (manifest.tsv drives everything)
  mic-analyse.py --files A.wav [B.wav ...]           metrics only, one line per file
  mic-analyse.py --loop CAPTURE.wav [--played WAV]   digital loop verdict for one capture

Levels: dBFS RMS for broadband and band levels (a full-scale sine reads -3.0, as in
scripts/wavcheck.py); "tone" and lock-in levels are AMPLITUDES in dB re full scale (a sine
of peak -20 dBFS reads -20.0), so they compare directly with the -20 dBFS test files.

Metrics per take and channel (first 0.3 s skipped: HPF and PGA settling):
  rms, peak, dominant frequency, band levels 20-100 / 100-1k / 1k-8k / 8k-20k Hz,
  tone = level of the band f0 +-10 Hz (Hann window), tone_snr = tone band over the noise
  next to it (f0 +-30..110 Hz, scaled to the same width), lock-in amplitude at f0 (f0 measured
  on the reference channel R when R carries a tone, else 997 Hz), L relative to R in dB and
  phase, the phase spread (the L-against-R lock-in phase in 5 equal sub-windows of the tone
  window: max - min around their circular mean; a real pickup of the played tone keeps its
  phase, noise does not; None without a reference tone), cross-correlation delay of L
  against R (+-50 ms; ambiguous by whole periods for a pure tone), L/R correlation, and for
  bias toggles (matrix) the step: peak of |x| within -0.1..+0.4 s of the toggle over the
  peak of an equally long stretch before the first one.
The tone window is where R's tone is within 20 dB of its maximum (acoustic and loop takes);
without a reference tone it is the whole take after 0.3 s. The manifest's t_on_ms, t_off_ms
and t_play_ms are file times (ms after the first captured frame; mic-run.sh takes the start
from the capture's hw_ptr), so they index the WAV directly.

Decisions (fixed before any run, plan stage 0.3):
  acoustic, per input: 'alive' = tone(on) >= -70 dBFS AND >= 20 dB over the same input with
    bias off AND >= 30 dB over IN1L:B (unconnected) AND >= 20 dB over the take with the amp
    route None AND (review A3) tone_snr >= 20 dB AND the phase spread under 20 degrees;
    'none' = tone(on) within 6 dB of every control, or (an addition) the tone is less than
    10 dB over the take's own noise next to it (f0 +-30..110 Hz), so that a noise rise with
    the bias on is not read as a tone; else 'unclear'. A missing control, tone_snr or phase
    spread makes 'alive' impossible (reported as 'unclear').
  loopdigital: PASS = L equals R within 1 LSB after alignment, L equals the played file's
    left channel within 1 LSB after alignment (overlap >= 95 %), lock-in level -20 +-0.5 dBFS.
  matrix (informative): a bias step >= 10 dB or a bias-on level change >= 6 dB = 'reacts'.

Exit status: 0 analysed (and every verdict asked for passed for --loop), 1 a loop verdict
failed, 2 unreadable input. Run with python3 -I. Needs numpy.
"""
import argparse
import csv
import json
import math
import os
import struct
import sys

try:
    import numpy as np
except ImportError:  # pragma: no cover
    sys.stderr.write("mic-analyse: needs numpy (python3-numpy)\n")
    sys.exit(2)

RATE = 48000
SKIP_S = 0.3
TONE_BW = 10.0
NOMINAL_F0 = 997.0
BANDS = ((20, 100), (100, 1000), (1000, 8000), (8000, 20000))
ALIVE_ABS = -70.0
ALIVE_OVER_OFF = 20.0
ALIVE_OVER_UNCONNECTED = 30.0
ALIVE_OVER_AMPNONE = 20.0
NONE_WITHIN = 6.0
TONE_SNR_MIN = 10.0
ALIVE_SNR_MIN = 20.0
PHASE_SUBWIN = 5
PHASE_SPREAD_MAX = 20.0
REF_MIN_DB = -80.0
LOOP_LEVEL = -20.0
LOOP_LEVEL_TOL = 0.5
LOOP_LSB = 1
REACT_STEP_DB = 10.0
REACT_LEVEL_DB = 6.0
FLOOR_DB = -200.0
HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_PLAYED = os.path.join(os.path.dirname(HERE), "artifacts", "river", "river9",
                              "sine997_-20dBFS_48k_s16_5s.wav")
MANIFEST_COLS = ["name", "mode", "input", "bias", "play", "start_utc", "end_utc", "req_s",
                 "bytes", "exp_bytes", "arecord_rc", "aplay_rc", "running_seen", "irq_before",
                 "irq_after", "t_on_ms", "t_off_ms", "t_play_ms", "bias_switches", "regs",
                 "micvdd"]


def db(x):
    return 20.0 * math.log10(x) if x > 0 else FLOOR_DB


def read_wav(path):
    """16-bit PCM WAV -> (rate, int array (frames, channels))."""
    with open(path, "rb") as f:
        blob = f.read()
    if len(blob) < 12 or blob[0:4] != b"RIFF" or blob[8:12] != b"WAVE":
        raise ValueError(f"{path}: not a RIFF/WAVE file")
    pos, fmt, data = 12, None, None
    while pos + 8 <= len(blob):
        cid = blob[pos:pos + 4]
        size = struct.unpack_from("<I", blob, pos + 4)[0]
        body = blob[pos + 8:pos + 8 + size]
        if cid == b"fmt ":
            fmt = struct.unpack_from("<HHIIHH", body, 0)
        elif cid == b"data":
            data = body
        pos += 8 + size + (size & 1)
    if fmt is None or data is None:
        raise ValueError(f"{path}: no fmt or data chunk")
    tag, ch, rate, _, _, bits = fmt
    if tag != 1 or bits != 16:
        raise ValueError(f"{path}: not 16-bit PCM")
    n = len(data) // (2 * ch)
    x = np.frombuffer(data[:n * 2 * ch], dtype="<i2").reshape(n, ch).astype(np.int64)
    return rate, x


def band_levels(x, rate, bands, f0=None):
    """Hann-windowed spectrum -> RMS per band (dBFS RMS), the tone band amplitude (dB) and the
    tone's margin over the local noise (dB): the bands f0-110..f0-30 and f0+30..f0+110 Hz scaled
    to the tone band's width."""
    n = len(x)
    if n < 16:
        return {b: FLOOR_DB for b in bands}, FLOOR_DB, 0.0
    w = np.hanning(n)
    spec = np.fft.rfft((x - x.mean()) * w)
    # mean-square per bin, corrected for the window's power
    ms = (np.abs(spec) ** 2) * 2.0 / (n * n * np.mean(w * w))
    freqs = np.fft.rfftfreq(n, 1.0 / rate)
    out = {}
    for lo, hi in bands:
        sel = (freqs >= lo) & (freqs < hi)
        out[(lo, hi)] = db(math.sqrt(float(ms[sel].sum())))
    tone, snr = FLOOR_DB, 0.0
    if f0 is not None:
        sel = (freqs >= f0 - TONE_BW) & (freqs <= f0 + TONE_BW)
        p_tone = float(ms[sel].sum())
        tone = db(math.sqrt(2.0 * p_tone))  # RMS -> amplitude
        d = np.abs(freqs - f0)
        side = (d >= 30) & (d <= 110)
        if np.any(side) and np.any(sel):
            p_noise = float(ms[side].mean()) * int(sel.sum())
            snr = 10 * math.log10(p_tone / p_noise) if p_noise > 0 and p_tone > 0 else (0.0 if p_tone == 0 else 120.0)
    return out, tone, snr


def dominant(x, rate):
    n = len(x)
    if n < 16 or not np.any(x):
        return 0.0
    w = np.hanning(n)
    mag = np.abs(np.fft.rfft((x - x.mean()) * w))
    mag[0] = 0
    k = int(np.argmax(mag))
    if 0 < k < len(mag) - 1:
        a, b, c = np.log(mag[k - 1] + 1e-30), np.log(mag[k] + 1e-30), np.log(mag[k + 1] + 1e-30)
        den = a - 2 * b + c
        k = k + (0.5 * (a - c) / den if den != 0 else 0.0)
    return k * rate / n


def lockin(x, rate, f0):
    """Complex amplitude of x at f0 (|z| = sine amplitude, full scale 1.0)."""
    n = len(x)
    if n == 0:
        return 0j
    t = np.arange(n) / rate
    return 2.0 * complex(np.mean((x - x.mean()) * np.exp(-2j * np.pi * f0 * t)))


def xcorr_delay(a, b, rate, max_s=0.05):
    """Lag (s) maximising sum a[t] b[t-lag]; positive = a lags b. Returns (lag_s, norm)."""
    n = len(a)
    if n == 0 or not np.any(a) or not np.any(b):
        return float("nan"), float("nan")
    a = a - a.mean()
    b = b - b.mean()
    m = 1 << (2 * n - 1).bit_length()
    c = np.fft.irfft(np.fft.rfft(a, m) * np.conj(np.fft.rfft(b, m)), m)
    maxlag = int(max_s * rate)
    lags = np.concatenate((np.arange(0, maxlag + 1), np.arange(-maxlag, 0)))
    vals = np.concatenate((c[:maxlag + 1], c[-maxlag:]))
    i = int(np.argmax(vals))
    norm = vals[i] / math.sqrt(float(np.dot(a, a)) * float(np.dot(b, b)))
    return lags[i] / rate, float(norm)


def tone_window(ref, rate, f0, start):
    """Indices [i0, i1) where the reference's tone is within 20 dB of its max (50 ms steps)."""
    hop = int(0.05 * rate)
    t = np.arange(len(ref)) / rate
    env = []
    for i in range(start, len(ref) - hop + 1, hop):
        seg = ref[i:i + hop] - ref[i:i + hop].mean()
        env.append(abs(2.0 * np.mean(seg * np.exp(-2j * np.pi * f0 * t[i:i + hop]))))
    if not env or max(env) <= 0:
        return None
    env = np.array(env)
    on = np.nonzero(env >= max(env) * 0.1)[0]
    i0 = start + int(on[0]) * hop + hop  # drop the edge windows
    i1 = start + int(on[-1]) * hop
    if i1 - i0 < hop:
        i0, i1 = start + int(on[0]) * hop, start + (int(on[-1]) + 1) * hop
    return i0, i1


def phase_spread(L, R, rate, f0, i0, i1, k=PHASE_SUBWIN):
    """Spread (deg, max - min around the circular mean) of the L-against-R lock-in phase over k
    equal sub-windows of [i0, i1); None when a sub-window is under 50 ms or a channel is 0."""
    n = (i1 - i0) // k
    if n < int(0.05 * rate):
        return None
    ph = []
    for j in range(k):
        a, b = i0 + j * n, i0 + (j + 1) * n
        zl, zr = lockin(L[a:b], rate, f0), lockin(R[a:b], rate, f0)
        if abs(zl) == 0 or abs(zr) == 0:
            return None
        ph.append(np.angle(zl / zr))
    ph = np.array(ph)
    mean = np.angle(np.mean(np.exp(1j * ph)))
    d = np.degrees(np.angle(np.exp(1j * (ph - mean))))
    return float(d.max() - d.min())


def step_db(x, rate, t_s, base):
    """Peak |x| near a toggle over the peak of a same-length stretch before the first toggle."""
    if t_s is None or base is None:
        return None
    i0 = max(0, int((t_s - 0.1) * rate))
    i1 = min(len(x), int((t_s + 0.4) * rate))
    if i1 <= i0:
        return None
    pk = float(np.max(np.abs(x[i0:i1])))
    b0, b1 = base
    bpk = float(np.max(np.abs(x[b0:b1]))) if b1 > b0 else 0.0
    return db(pk) - db(bpk) if bpk > 0 else (0.0 if pk == 0 else 120.0)


def metrics(path, t_on=None, t_off=None):
    """All metrics for one stereo capture; t_on/t_off in seconds (matrix toggles)."""
    rate, raw = read_wav(path)
    x = raw.astype(np.float64) / 32768.0
    if x.shape[1] == 1:
        x = np.concatenate((x, np.zeros_like(x)), axis=1)
    start = min(int(SKIP_S * rate), max(0, len(x) - 1))
    L, R = x[:, 0], x[:, 1]
    r_body = R[start:]
    f_r = dominant(r_body, rate)
    r_tone = db(abs(lockin(r_body, rate, f_r))) if f_r > 0 else FLOOR_DB
    r_rms = db(float(np.std(r_body))) if len(r_body) else FLOOR_DB
    # a reference tone: audible frequency, at least -80 dBFS, carrying most of R's power
    has_ref = 50 < f_r < 20000 and r_tone >= REF_MIN_DB and r_tone >= r_rms + 3.01 - 6.0
    f0 = f_r if has_ref else NOMINAL_F0
    win = tone_window(R, rate, f0, start) if has_ref else None
    i0, i1 = win if win else (start, len(x))
    m = {"file": os.path.basename(path), "rate": rate, "seconds": round(len(x) / rate, 3),
         "f0": round(f0, 2), "ref_tone": bool(has_ref), "win_s": [round(i0 / rate, 3), round(i1 / rate, 3)]}
    for name, ch in (("L", L), ("R", R)):
        body = ch[start:]
        seg = ch[i0:i1]
        _, tone, snr = band_levels(seg, rate, BANDS, f0)
        bands_all, _, _ = band_levels(body, rate, BANDS)
        ac = body - body.mean() if len(body) else body
        m[name] = {
            "rms": round(db(math.sqrt(float(np.mean(ac * ac)))) if len(ac) else FLOOR_DB, 2),
            "peak": round(db(float(np.max(np.abs(body)))) if len(body) else FLOOR_DB, 2),
            "zero": bool(not np.any(raw[start:, 0 if name == "L" else min(1, raw.shape[1] - 1)])),
            "dominant_hz": round(dominant(body, rate), 1),
            "bands": {f"{lo}-{hi}": round(v, 2) for (lo, hi), v in bands_all.items()},
            "tone": round(tone, 2),
            "tone_snr": round(snr, 2),
            "lockin": round(db(abs(lockin(seg, rate, f0))), 2),
        }
    zl, zr = lockin(L[i0:i1], rate, f0), lockin(R[i0:i1], rate, f0)
    m["rel_db"] = round(db(abs(zl)) - db(abs(zr)), 2) if abs(zr) > 0 and abs(zl) > 0 else None
    m["phase_deg"] = round(math.degrees(np.angle(zl / zr)), 1) if abs(zr) > 0 and abs(zl) > 0 else None
    ps = phase_spread(L, R, rate, f0, i0, i1) if has_ref else None
    m["phase_spread_deg"] = None if ps is None else round(ps, 1)
    lag, norm = xcorr_delay(L[i0:i1], R[i0:i1], rate)
    m["delay_ms"] = None if math.isnan(lag) else round(lag * 1000, 3)
    m["xcorr"] = None if math.isnan(norm) else round(norm, 4)
    a, b = L[start:], R[start:]
    if len(a) > 1 and np.std(a) > 0 and np.std(b) > 0:
        m["lr_corr"] = round(float(np.corrcoef(a, b)[0, 1]), 4)
    else:
        m["lr_corr"] = None
    base = None
    if t_on is not None:
        span = int(0.5 * rate)
        b1 = max(start, int((t_on - 0.15) * rate))
        base = (max(start, b1 - span), b1)
        m["step_on_db"] = None if step_db(L, rate, t_on, base) is None else round(step_db(L, rate, t_on, base), 2)
        m["step_off_db"] = None if step_db(L, rate, t_off, base) is None else round(step_db(L, rate, t_off, base), 2)
        if t_off is not None:
            on = L[int((t_on + 0.3) * rate):int((t_off - 0.1) * rate)]
            off = L[start:int((t_on - 0.1) * rate)]
            if len(on) and len(off):
                m["on_minus_off_db"] = round(db(float(np.std(on))) - db(float(np.std(off))), 2)
    return m


# ---------------------------------------------------------------- decisions
def classify(on, off=None, unconnected=None, ampnone=None, snr=None, phase_spread=None):
    """Tone levels (dB) of the takes -> (verdict, reasons). snr: the 'on' take's tone over its
    own local noise; under TONE_SNR_MIN there is no tone to speak of ('none'), and 'alive'
    needs at least ALIVE_SNR_MIN. phase_spread: the 'on' take's L-against-R phase spread
    (deg) over sub-windows; 'alive' needs it under PHASE_SPREAD_MAX (noise has random phase,
    so a bias-dependent noise near f0 cannot pass even when every control is quiet)."""
    ctrls = {"bias off": off, "IN1L:B": unconnected, "amp None": ampnone}
    have = {k: v for k, v in ctrls.items() if v is not None}
    if on is None:
        return "unclear", ["no take with the bias on"]
    if snr is not None and snr < TONE_SNR_MIN:
        return "none", [f"tone {on:.1f} only {snr:.1f} dB over its own local noise (need {TONE_SNR_MIN:g})"]
    if not have:
        return "unclear", ["no controls"]
    reasons = []
    quietest = min(have.values())
    if on - quietest <= NONE_WITHIN:
        return "none", [f"tone {on:.1f} within {NONE_WITHIN:g} dB of every control (quietest {quietest:.1f})"]
    ok = True
    if on < ALIVE_ABS:
        ok = False
        reasons.append(f"tone {on:.1f} < {ALIVE_ABS:g} dBFS")
    if snr is None:
        ok = False
        reasons.append("tone_snr missing")
    elif snr < ALIVE_SNR_MIN:
        ok = False
        reasons.append(f"only {snr:.1f} dB over local noise (need {ALIVE_SNR_MIN:g})")
    else:
        reasons.append(f"{snr:.1f} dB over local noise")
    if phase_spread is None:
        ok = False
        reasons.append("phase spread missing (no reference tone?)")
    elif phase_spread >= PHASE_SPREAD_MAX:
        ok = False
        reasons.append(f"phase spread {phase_spread:.1f} deg (need < {PHASE_SPREAD_MAX:g}): not a steady tone")
    else:
        reasons.append(f"phase spread {phase_spread:.1f} deg")
    for key, need in (("bias off", ALIVE_OVER_OFF), ("IN1L:B", ALIVE_OVER_UNCONNECTED),
                      ("amp None", ALIVE_OVER_AMPNONE)):
        v = ctrls[key]
        if v is None:
            ok = False
            reasons.append(f"control '{key}' missing")
        elif on - v < need:
            ok = False
            reasons.append(f"only {on - v:.1f} dB over '{key}' (need {need:g})")
        else:
            reasons.append(f"{on - v:.1f} dB over '{key}'")
    return ("alive" if ok else "unclear"), reasons


def align_equal(a, b, rate, max_lag_s=3.0):
    """Best integer lag of a against b (a[i+lag] ~ b[i]) and the max |diff| over the overlap."""
    af, bf = a.astype(np.float64), b.astype(np.float64)
    if not np.any(af) or not np.any(bf):
        return None, None, 0.0
    n = len(af) + len(bf)
    m = 1 << (n - 1).bit_length()
    c = np.fft.irfft(np.fft.rfft(af, m) * np.conj(np.fft.rfft(bf, m)), m)
    maxlag = int(max_lag_s * rate)
    cand = np.concatenate((np.arange(0, min(maxlag, len(af)) + 1), np.arange(-min(maxlag, len(bf)), 0)))
    vals = c[cand % m]
    order = np.argsort(vals)[::-1][:8]  # a few best peaks: a pure tone has near-equal neighbours
    best = None
    for idx in order:
        lag = int(cand[idx])
        if lag >= 0:
            x, y = a[lag:], b
        else:
            x, y = a, b[-lag:]
        k = min(len(x), len(y))
        if k == 0:
            continue
        d = int(np.max(np.abs(x[:k] - y[:k])))
        if best is None or d < best[1]:
            best = (lag, d, k / max(1, len(b)))
    return best if best else (None, None, 0.0)


def loop_verdict(path, played=None):
    rate, cap = read_wav(path)
    L, R = cap[:, 0], cap[:, min(1, cap.shape[1] - 1)]
    res = {"file": os.path.basename(path), "checks": {}}
    lag, d, _ = align_equal(L, R, rate, 0.1)
    res["checks"]["L==R"] = {"lag": lag, "max_diff_lsb": d, "pass": d is not None and d <= LOOP_LSB}
    if played:
        prate, p = read_wav(played)
        lag, d, cover = align_equal(L, p[:, 0], rate)
        res["checks"]["L==played"] = {"lag": lag, "max_diff_lsb": d, "overlap": round(cover, 4),
                                      "pass": d is not None and d <= LOOP_LSB and cover >= 0.95 and prate == rate}
    m = metrics(path)
    lvl = m["L"]["lockin"]
    res["checks"]["level"] = {"lockin_dbfs": lvl, "pass": abs(lvl - LOOP_LEVEL) <= LOOP_LEVEL_TOL}
    res["f0"] = m["f0"]
    res["pass"] = all(c["pass"] for c in res["checks"].values())
    return res


# ---------------------------------------------------------------- run folders
def read_manifest(rundir):
    rows = []
    with open(os.path.join(rundir, "manifest.tsv"), newline="") as f:
        for line in f:
            line = line.rstrip("\n")
            if not line or line.startswith("#") or line.startswith("sha256\t") or line.startswith("END\t"):
                continue
            parts = line.split("\t")
            if len(parts) != len(MANIFEST_COLS):
                raise ValueError(f"manifest row with {len(parts)} fields: {parts[0]}")
            rows.append(dict(zip(MANIFEST_COLS, parts)))
    return rows


def ms(v):
    return None if v in ("-", "", None) else int(v) / 1000.0


def analyse_run(rundir, outdir=None, played=None):
    rows = read_manifest(rundir)
    takes = []
    for r in rows:
        path = os.path.join(rundir, r["name"] + ".wav")
        m = metrics(path, ms(r["t_on_ms"]), ms(r["t_off_ms"]))
        m["row"] = r
        takes.append(m)
    report = {"rundir": os.path.abspath(rundir), "takes": [], "inputs": [], "loop": None}
    lines = []
    modes = {r["mode"] for r in rows}
    if "loopdigital" in modes:
        for t in takes:
            v = loop_verdict(os.path.join(rundir, t["file"]), played or DEFAULT_PLAYED)
            report["loop"] = v
            lines.append(f"LOOP {t['file']}: {'PASS' if v['pass'] else 'FAIL'} {json.dumps(v['checks'])}")
    if "acoustic" in modes:
        tone, snrs, spreads = {}, {}, {}
        for t in takes:
            r = t["row"]
            key = (r["input"], "ampnone" if r["play"] == "spk-ampnone" else ("off" if r["bias"] == "none" else "on"))
            tone[key] = t["L"]["tone"]
            snrs[key] = t["L"]["tone_snr"]
            spreads[key] = t["phase_spread_deg"]
        unconnected = tone.get(("IN1L:B", "off"))
        for inp in dict.fromkeys(r["input"] for r in rows):
            if inp == "IN1L:B":
                continue
            on = tone.get((inp, "on"))
            verdict, why = classify(on, tone.get((inp, "off")), unconnected, tone.get((inp, "ampnone")),
                                    snrs.get((inp, "on")), spreads.get((inp, "on")))
            rel = next((t for t in takes if t["row"]["input"] == inp and t["row"]["bias"] != "none" and t["row"]["play"] == "spk"), None)
            report["inputs"].append({"input": inp, "verdict": verdict, "tone_on": on, "reasons": why,
                                     "rel_db": rel and rel["rel_db"], "phase_deg": rel and rel["phase_deg"],
                                     "phase_spread_deg": spreads.get((inp, "on")),
                                     "delay_ms": rel and rel["delay_ms"]})
            lines.append(f"INPUT {inp}: {verdict.upper()} (tone {on} dBFS; " + "; ".join(why) + ")")
    if "matrix" in modes:
        for t in takes:
            r = t["row"]
            s_on, s_off, dl = t.get("step_on_db"), t.get("step_off_db"), t.get("on_minus_off_db")
            reacts = any(v is not None and v >= REACT_STEP_DB for v in (s_on, s_off)) or (dl is not None and dl >= REACT_LEVEL_DB)
            t["reacts"] = reacts
            lines.append(f"MATRIX {r['input']:7s} {r['bias']:6s} L rms {t['L']['rms']:7.1f} step on {s_on} off {s_off} "
                         f"level change {dl} -> {'REACTS' if reacts else 'flat'}")
    for t in takes:
        r = t["row"]
        report["takes"].append({k: v for k, v in t.items() if k != "row"}
                               | {"name": r["name"], "input": r["input"], "bias": r["bias"], "play": r["play"], "mode": r["mode"]})
    if outdir:
        os.makedirs(outdir, exist_ok=False)
        with open(os.path.join(outdir, "report.json"), "w") as f:
            json.dump(report, f, indent=1, default=str)
        with open(os.path.join(outdir, "takes.tsv"), "w", newline="") as f:
            w = csv.writer(f, delimiter="\t", lineterminator="\n")
            w.writerow(["name", "input", "bias", "play", "f0", "L_rms", "L_peak", "L_tone", "L_tone_snr", "L_lockin", "R_tone",
                        "rel_db", "phase_deg", "phase_spread_deg", "delay_ms", "lr_corr", "step_on_db", "step_off_db", "on_minus_off_db"]
                       + [f"L_{lo}-{hi}" for lo, hi in BANDS])
            for t in takes:
                r = t["row"]
                w.writerow([r["name"], r["input"], r["bias"], r["play"], t["f0"], t["L"]["rms"], t["L"]["peak"],
                            t["L"]["tone"], t["L"]["tone_snr"], t["L"]["lockin"], t["R"]["tone"], t["rel_db"], t["phase_deg"],
                            t["phase_spread_deg"], t["delay_ms"], t["lr_corr"], t.get("step_on_db"), t.get("step_off_db"),
                            t.get("on_minus_off_db")] + [t["L"]["bands"][f"{lo}-{hi}"] for lo, hi in BANDS])
        with open(os.path.join(outdir, "summary.txt"), "w") as f:
            f.write("\n".join(lines) + "\n")
    return report, lines


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("rundir", nargs="?")
    ap.add_argument("-o", "--out", help="new folder for report.json, takes.tsv, summary.txt")
    ap.add_argument("--played", help="the played loop file (default: the river9 -20 dBFS file)")
    ap.add_argument("--files", nargs="+", help="metrics only for these WAVs")
    ap.add_argument("--loop", help="digital loop verdict for this capture")
    a = ap.parse_args(argv)
    try:
        if a.files:
            for p in a.files:
                m = metrics(p)
                print(f"{m['file']}: L rms {m['L']['rms']:.1f} peak {m['L']['peak']:.1f} tone {m['L']['tone']:.1f} snr {m['L']['tone_snr']:.1f} "
                      f"dom {m['L']['dominant_hz']:.0f} Hz | R rms {m['R']['rms']:.1f} tone {m['R']['tone']:.1f} | "
                      f"f0 {m['f0']} rel {m['rel_db']} dB phase {m['phase_deg']} spread {m['phase_spread_deg']} delay {m['delay_ms']} ms "
                      f"lr_corr {m['lr_corr']} bands L {m['L']['bands']}")
            return 0
        if a.loop:
            v = loop_verdict(a.loop, a.played or DEFAULT_PLAYED)
            print(json.dumps(v, indent=1, default=str))
            return 0 if v["pass"] else 1
        if not a.rundir:
            ap.error("give RUNDIR, --files or --loop")
        _, lines = analyse_run(a.rundir, a.out, a.played)
        print("\n".join(lines) if lines else "(no takes)")
        return 0
    except (OSError, ValueError) as e:
        sys.stderr.write(f"mic-analyse: {e}\n")
        return 2


if __name__ == "__main__":
    sys.exit(main())
