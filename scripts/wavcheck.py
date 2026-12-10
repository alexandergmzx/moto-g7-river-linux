#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""wavcheck.py: check a PC line-in recording of the phone's headphone output.

Desktop only. Reads a WAV file (PCM 8/16/24/32-bit integer or 32/64-bit
float, any channel count), and reports per channel:
  - RMS level in dBFS (0 dBFS = RMS of a full-scale square wave, so a
    full-scale sine reads -3.0 dBFS) and peak level in dBFS,
  - the dominant frequency (Hann-windowed FFT, parabolic interpolation),
  - a rough THD+N figure (energy outside +-3 bins of the fundamental),
  - DC offset and the number of clipped samples (|x| >= 0.999 FS).

Options:
  --start S / --end S      analyse only part of the file (seconds)
  --window S               also print a table per window of S seconds
                           (RMS, peak, frequency): shows level steps and
                           thumps at stream start/stop
  --expect-freq HZ         pass only if every analysed channel's dominant
                           frequency is within --tol percent (default 2)
  --min-dbfs DB            ...and its RMS is above DB (default -70)
  --ref PLAYED.wav         cross-correlate the played file against the
                           recording (first channel of each, resampled
                           only if the rates match): reports the delay and
                           the normalised correlation peak (1.0 = same shape)
  --channels 0,1           analyse only these channels (0-based)

Exit status: 0 = analysed (and passed, if --expect-freq was given),
1 = --expect-freq check failed, 2 = could not read the file.

Run with python3 -I. Needs numpy.
"""

import argparse
import math
import struct
import sys

try:
    import numpy as np
except ImportError:  # pragma: no cover
    sys.stderr.write("wavcheck: needs numpy (python3-numpy)\n")
    sys.exit(2)

WAVE_FORMAT_PCM = 0x0001
WAVE_FORMAT_IEEE_FLOAT = 0x0003
WAVE_FORMAT_EXTENSIBLE = 0xFFFE


def read_wav(path):
    """Return (rate, data) with data float64 shaped (frames, channels) in [-1, 1)."""
    with open(path, "rb") as f:
        blob = f.read()
    if len(blob) < 12 or blob[0:4] not in (b"RIFF", b"RF64") or blob[8:12] != b"WAVE":
        raise ValueError("not a RIFF/WAVE file")
    pos = 12
    fmt = None
    data = None
    while pos + 8 <= len(blob):
        cid = blob[pos:pos + 4]
        size = struct.unpack_from("<I", blob, pos + 4)[0]
        body = blob[pos + 8:pos + 8 + size]
        if cid == b"fmt ":
            fmt = body
        elif cid == b"data":
            # arecord writes 0x7fffffff-ish sizes when interrupted: clamp
            data = blob[pos + 8:pos + 8 + min(size, len(blob) - pos - 8)]
        pos += 8 + size + (size & 1)
    if fmt is None or data is None:
        raise ValueError("missing fmt or data chunk")
    tag, ch, rate, _brate, align, bits = struct.unpack_from("<HHIIHH", fmt, 0)
    if tag == WAVE_FORMAT_EXTENSIBLE and len(fmt) >= 26:
        tag = struct.unpack_from("<H", fmt, 24)[0]
    if ch < 1 or align < 1:
        raise ValueError("bad fmt chunk")
    nbytes = bits // 8
    frames = len(data) // align
    data = data[:frames * align]
    if tag == WAVE_FORMAT_PCM:
        if bits == 8:
            x = (np.frombuffer(data, dtype=np.uint8).astype(np.float64) - 128.0) / 128.0
        elif bits == 16:
            x = np.frombuffer(data, dtype="<i2").astype(np.float64) / 32768.0
        elif bits == 24:
            b = np.frombuffer(data, dtype=np.uint8).reshape(-1, 3).astype(np.int32)
            v = b[:, 0] | (b[:, 1] << 8) | (b[:, 2] << 16)
            v = np.where(v & 0x800000, v - 0x1000000, v)
            x = v.astype(np.float64) / 8388608.0
        elif bits == 32:
            x = np.frombuffer(data, dtype="<i4").astype(np.float64) / 2147483648.0
        else:
            raise ValueError("unsupported PCM width %d" % bits)
    elif tag == WAVE_FORMAT_IEEE_FLOAT:
        if bits == 32:
            x = np.frombuffer(data, dtype="<f4").astype(np.float64)
        elif bits == 64:
            x = np.frombuffer(data, dtype="<f8").astype(np.float64)
        else:
            raise ValueError("unsupported float width %d" % bits)
    else:
        raise ValueError("unsupported WAV format tag 0x%x" % tag)
    if nbytes * ch != align:
        raise ValueError("block align %d does not match %d x %d bit" % (align, ch, bits))
    return rate, x.reshape(-1, ch)


def db(v):
    return -math.inf if v <= 0 else 20.0 * math.log10(v)


def fmt_db(v):
    return "  -inf" if v == -math.inf else "%6.1f" % v


def dominant(x, rate):
    """Dominant frequency (Hz) and THD+N ratio (dB) of a 1-D signal."""
    n = len(x)
    if n < 64:
        return float("nan"), float("nan")
    x = x - np.mean(x)
    w = np.hanning(n)
    spec = np.abs(np.fft.rfft(x * w))
    spec[0] = 0.0
    k = int(np.argmax(spec))
    if spec[k] == 0.0:
        return float("nan"), float("nan")
    # parabolic interpolation on the log magnitude
    if 0 < k < len(spec) - 1:
        a, b, c = (math.log(max(spec[i], 1e-30)) for i in (k - 1, k, k + 1))
        den = a - 2 * b + c
        delta = 0.5 * (a - c) / den if den != 0 else 0.0
    else:
        delta = 0.0
    freq = (k + delta) * rate / n
    p = spec ** 2
    lo, hi = max(k - 3, 1), min(k + 4, len(p))
    fund = p[lo:hi].sum()
    rest = p.sum() - fund
    thdn = 10 * math.log10(rest / fund) if fund > 0 and rest > 0 else -math.inf
    return freq, thdn


def channel_report(x, rate):
    rms = math.sqrt(float(np.mean(x ** 2))) if len(x) else 0.0
    peak = float(np.max(np.abs(x))) if len(x) else 0.0
    freq, thdn = dominant(x, rate)
    return {
        "rms_dbfs": db(rms),
        "peak_dbfs": db(peak),
        "freq": freq,
        "thdn_db": thdn,
        "dc": float(np.mean(x)) if len(x) else 0.0,
        "clipped": int(np.count_nonzero(np.abs(x) >= 0.999)),
    }


def xcorr(ref, rec, rate):
    """Delay (s) of ref inside rec and the normalised correlation peak."""
    ref = ref - np.mean(ref)
    rec = rec - np.mean(rec)
    n = len(ref) + len(rec) - 1
    nfft = 1 << (n - 1).bit_length()
    c = np.fft.irfft(np.fft.rfft(rec, nfft) * np.conj(np.fft.rfft(ref, nfft)), nfft)
    c = np.concatenate((c[-(len(ref) - 1):], c[:len(rec)])) if len(ref) > 1 else c[:len(rec)]
    i = int(np.argmax(np.abs(c)))
    lag = i - (len(ref) - 1)
    # normalise by the energy of ref and of the matching part of rec
    s = max(lag, 0)
    e = min(lag + len(ref), len(rec))
    seg = rec[s:e]
    r0 = max(-lag, 0)
    rseg = ref[r0:r0 + len(seg)]
    den = math.sqrt(float(np.sum(rseg ** 2)) * float(np.sum(seg ** 2)))
    peak = float(c[i]) / den if den > 0 else 0.0
    return lag / rate, peak


def main():
    ap = argparse.ArgumentParser(description="Level and frequency check of a WAV recording")
    ap.add_argument("wav")
    ap.add_argument("--start", type=float, default=0.0)
    ap.add_argument("--end", type=float, default=None)
    ap.add_argument("--window", type=float, default=None)
    ap.add_argument("--expect-freq", type=float, default=None)
    ap.add_argument("--tol", type=float, default=2.0, help="frequency tolerance in percent")
    ap.add_argument("--min-dbfs", type=float, default=-70.0)
    ap.add_argument("--ref", default=None)
    ap.add_argument("--channels", default=None)
    a = ap.parse_args()

    try:
        rate, data = read_wav(a.wav)
    except (OSError, ValueError, struct.error) as e:
        sys.stderr.write("wavcheck: %s: %s\n" % (a.wav, e))
        return 2

    s = int(a.start * rate)
    e = int(a.end * rate) if a.end is not None else len(data)
    data = data[s:e]
    nch = data.shape[1]
    chans = list(range(nch)) if a.channels is None else [int(c) for c in a.channels.split(",")]
    if any(c < 0 or c >= nch for c in chans):
        sys.stderr.write("wavcheck: file has %d channels\n" % nch)
        return 2

    print("file %s: %d Hz, %d ch, %.2f s analysed (from %.2f s)"
          % (a.wav, rate, nch, len(data) / rate, a.start))
    ok = True
    for c in chans:
        r = channel_report(data[:, c], rate)
        print("ch%d: RMS %s dBFS  peak %s dBFS  freq %8.1f Hz  THD+N %s dB  DC %+.4f  clipped %d"
              % (c, fmt_db(r["rms_dbfs"]), fmt_db(r["peak_dbfs"]), r["freq"],
                 fmt_db(r["thdn_db"]), r["dc"], r["clipped"]))
        if a.expect_freq is not None:
            fr = r["freq"]
            good_f = not math.isnan(fr) and abs(fr - a.expect_freq) <= a.expect_freq * a.tol / 100.0
            good_l = r["rms_dbfs"] > a.min_dbfs
            verdict = "PASS" if (good_f and good_l) else "FAIL"
            print("ch%d: %s (expect %.1f Hz +-%.1f %%, RMS > %.1f dBFS)"
                  % (c, verdict, a.expect_freq, a.tol, a.min_dbfs))
            ok = ok and good_f and good_l

    if a.window:
        wn = max(int(a.window * rate), 64)
        print("\nwindow table (%.2f s windows): t_start  " % a.window
              + "  ".join("ch%d RMS/peak/freq" % c for c in chans))
        for i in range(0, len(data) - wn + 1, wn):
            cells = []
            for c in chans:
                r = channel_report(data[i:i + wn, c], rate)
                cells.append("%s/%s/%7.1f" % (fmt_db(r["rms_dbfs"]), fmt_db(r["peak_dbfs"]), r["freq"]))
            print("%8.2f  %s" % ((s + i) / rate, "  ".join(cells)))

    if a.ref:
        try:
            rrate, ref = read_wav(a.ref)
        except (OSError, ValueError, struct.error) as e:
            sys.stderr.write("wavcheck: %s: %s\n" % (a.ref, e))
            return 2
        if rrate != rate:
            print("ref: rate %d differs from recording %d, no cross-correlation" % (rrate, rate))
        else:
            lag, peak = xcorr(ref[:, 0], data[:, chans[0]], rate)
            print("ref %s vs ch%d: delay %.4f s, normalised correlation %.3f"
                  % (a.ref, chans[0], lag, peak))

    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
