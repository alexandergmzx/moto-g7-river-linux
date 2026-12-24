"""Pure-Python DSP for DecibelPocket.

* IEC 61672 A- and C-frequency-weighting filters designed from the analogue
  pole/zero prototypes and digitised with the bilinear transform, realised as a
  cascade of second-order sections (transposed direct form II).
* FAST (125 ms) / SLOW (1 s) exponential time weighting evaluated on 10 ms
  sub-blocks.
* RMS / dBFS helpers and an energy (Leq) accumulator.

Everything is stdlib-only so it runs on the host for unit tests and inside the
confined click via PyOtherSide.
"""

from __future__ import annotations

import cmath
import math
import operator
from array import array

FULL_SCALE = 32768.0
FULL_SCALE_SQ = FULL_SCALE * FULL_SCALE
MIN_DB = -120.0

# IEC 61672-1 pole frequencies (Hz)
F1 = 20.598997
F2 = 107.65265
F3 = 737.86223
F4 = 12194.217

WEIGHTINGS = ("A", "C", "Z")
TIME_WEIGHTINGS = {"FAST": 0.125, "SLOW": 1.0}

# Nominal IEC 61672-1 table values (dB) used by the tests / docs.
A_TABLE = {31.5: -39.4, 63: -26.2, 100: -19.1, 250: -8.6, 500: -3.2, 1000: 0.0,
           2000: 1.2, 2500: 1.3, 4000: 1.0, 8000: -1.1, 10000: -2.5}
C_TABLE = {31.5: -3.0, 63: -0.8, 100: -0.3, 1000: 0.0, 4000: -0.8, 8000: -3.0}


# Fraction of full bilinear frequency pre-warping applied to the 12.2 kHz pole.
# Plain bilinear over-attenuates near Nyquist (-1.7 dB instead of -1.1 dB at
# 8 kHz for A @ 48 kHz) while full pre-warping over-corrects (-0.45 dB); 0.4
# lands on the IEC 61672 table value at 8 kHz for both 44.1 and 48 kHz.
HF_PREWARP = 0.4


def _bilinear_pole(f_hz: float, fs: float, prewarp: float = 0.0) -> float:
    """Map a real analogue pole at s = -2*pi*f to the z-plane."""
    if prewarp:
        fw = fs / math.pi * math.tan(math.pi * f_hz / fs)
        f_hz = f_hz + (fw - f_hz) * prewarp
    p = -2.0 * math.pi * f_hz
    k = 2.0 * fs
    return (k + p) / (k - p)


def _section(z1: float, z2: float, p1: float, p2: float) -> list[float]:
    """Return [b0, b1, b2, a1, a2] for a biquad with real zeros/poles."""
    return [1.0, -(z1 + z2), z1 * z2, -(p1 + p2), p1 * p2]


def section_response(sections: list[list[float]], freq: float, fs: float) -> complex:
    """Complex frequency response of a biquad cascade at ``freq``."""
    w = 2.0 * math.pi * freq / fs
    z1 = cmath.exp(-1j * w)
    z2 = z1 * z1
    h = 1.0 + 0j
    for b0, b1, b2, a1, a2 in sections:
        h *= (b0 + b1 * z1 + b2 * z2) / (1.0 + a1 * z1 + a2 * z2)
    return h


def design_weighting(kind: str, fs: float) -> list[list[float]]:
    """Design the A/C/Z weighting as a list of biquad sections at rate ``fs``.

    The overall gain is normalised so that the response at 1 kHz is 0 dB.
    """
    kind = (kind or "A").upper()
    if kind == "Z":
        return []
    p1 = _bilinear_pole(F1, fs)
    p4 = _bilinear_pole(F4, fs, HF_PREWARP)
    if kind == "A":
        p2 = _bilinear_pole(F2, fs)
        p3 = _bilinear_pole(F3, fs)
        # 4 zeros at s=0 -> z=+1; 6 poles, so 2 extra zeros at z=-1.
        sections = [
            _section(1.0, 1.0, p1, p1),
            _section(1.0, 1.0, p2, p3),
            _section(-1.0, -1.0, p4, p4),
        ]
    elif kind == "C":
        sections = [
            _section(1.0, 1.0, p1, p1),
            _section(-1.0, -1.0, p4, p4),
        ]
    else:
        raise ValueError(f"Unknown weighting {kind!r}")
    g = abs(section_response(sections, 1000.0, fs))
    sections[0] = [c / g for c in sections[0][:3]] + sections[0][3:]
    return sections


def weighting_response_db(kind: str, freq: float, fs: float) -> float:
    sections = design_weighting(kind, fs)
    if not sections:
        return 0.0
    return 20.0 * math.log10(abs(section_response(sections, freq, fs)))


def ms_to_db(ms: float) -> float:
    """Mean-square of int16 samples -> dBFS (full-scale sine = 0 dBFS, AES17)."""
    if ms <= 0.0:
        return MIN_DB
    db = 10.0 * math.log10(2.0 * ms / FULL_SCALE_SQ)
    return max(MIN_DB, db)


def db_to_ms(db: float) -> float:
    return (10.0 ** (db / 10.0)) * FULL_SCALE_SQ / 2.0


def rms_int16(samples) -> float:
    """RMS of an int16 sequence (C-level multiply/sum, exact integers)."""
    n = len(samples)
    if n == 0:
        return 0.0
    return math.sqrt(sum(map(operator.mul, samples, samples)) / n)


def peak_db(samples) -> float:
    """Sample peak (unweighted) in dBFS relative to full scale (0 dB = 32768)."""
    if len(samples) == 0:
        return MIN_DB
    pk = max(max(samples), -min(samples))
    if pk <= 0:
        return MIN_DB
    return max(MIN_DB, 20.0 * math.log10(pk / FULL_SCALE))


class WeightingFilter:
    """Stateful biquad cascade producing per-sub-block mean squares."""

    def __init__(self, kind: str, fs: float):
        self.kind = (kind or "A").upper()
        self.fs = float(fs)
        self.sections = design_weighting(self.kind, self.fs)
        self.state = [[0.0, 0.0] for _ in self.sections]

    def reset(self) -> None:
        self.state = [[0.0, 0.0] for _ in self.sections]

    def sub_block_ms(self, x, sub_len: int) -> list[float]:
        """Filter ``x`` and return the mean square of each ``sub_len`` chunk.

        The final partial chunk (if any) is included. Samples are in int16
        units (not normalised) so mean squares compare against FULL_SCALE_SQ.
        """
        n = len(x)
        out: list[float] = []
        if n == 0:
            return out
        nsec = len(self.sections)
        if nsec == 0:
            mul = operator.mul
            for start in range(0, n, sub_len):
                c = x[start:start + sub_len]
                out.append(sum(map(mul, c, c)) / len(c))
            return out
        if nsec == 2:
            (b0, b1, b2, a1, a2), (c0, c1, c2, d1, d2) = self.sections
            (s1, s2), (t1, t2) = self.state
            for start in range(0, n, sub_len):
                acc = 0.0
                chunk = x[start:start + sub_len]
                for v in chunk:
                    y = b0 * v + s1
                    s1 = b1 * v - a1 * y + s2
                    s2 = b2 * v - a2 * y
                    u = c0 * y + t1
                    t1 = c1 * y - d1 * u + t2
                    t2 = c2 * y - d2 * u
                    acc += u * u
                out.append(acc / len(chunk))
            self.state = [[s1, s2], [t1, t2]]
            return out
        if nsec == 3:
            (b0, b1, b2, a1, a2), (c0, c1, c2, d1, d2), (e0, e1, e2, f1, f2) = self.sections
            (s1, s2), (t1, t2), (r1, r2) = self.state
            for start in range(0, n, sub_len):
                acc = 0.0
                chunk = x[start:start + sub_len]
                for v in chunk:
                    y = b0 * v + s1
                    s1 = b1 * v - a1 * y + s2
                    s2 = b2 * v - a2 * y
                    u = c0 * y + t1
                    t1 = c1 * y - d1 * u + t2
                    t2 = c2 * y - d2 * u
                    w = e0 * u + r1
                    r1 = e1 * u - f1 * w + r2
                    r2 = e2 * u - f2 * w
                    acc += w * w
                out.append(acc / len(chunk))
            self.state = [[s1, s2], [t1, t2], [r1, r2]]
            return out
        raise ValueError("unsupported section count")  # pragma: no cover

    def filter(self, x) -> list[float]:
        """Return filtered samples (used by tests; slower than sub_block_ms)."""
        y_out = []
        for v in x:
            y = float(v)
            for i, (b0, b1, b2, a1, a2) in enumerate(self.sections):
                s = self.state[i]
                o = b0 * y + s[0]
                s[0] = b1 * y - a1 * o + s[1]
                s[1] = b2 * y - a2 * o
                y = o
            y_out.append(y)
        return y_out


class TimeWeighting:
    """Exponential FAST/SLOW integrator operating on sub-block mean squares."""

    def __init__(self, mode: str = "FAST", sub_dt: float = 0.01):
        self.sub_dt = sub_dt
        self.set_mode(mode)
        self.value = 0.0

    def set_mode(self, mode: str) -> None:
        mode = (mode or "FAST").upper()
        if mode not in TIME_WEIGHTINGS:
            raise ValueError(f"Unknown time weighting {mode!r}")
        self.mode = mode
        self.tau = TIME_WEIGHTINGS[mode]
        self.alpha = math.exp(-self.sub_dt / self.tau)

    def reset(self, value: float = 0.0) -> None:
        self.value = value

    def update(self, ms_values) -> float:
        a = self.alpha
        b = 1.0 - a
        v = self.value
        for ms in ms_values:
            v = a * v + b * ms
        self.value = v
        return v


class LeqAccumulator:
    """Energy-equivalent continuous level accumulator."""

    def __init__(self):
        self.reset()

    def reset(self) -> None:
        self.energy = 0.0
        self.duration = 0.0

    def add(self, ms: float, dt: float) -> None:
        if dt <= 0:
            return
        self.energy += ms * dt
        self.duration += dt

    def add_db(self, level_db: float, dt: float) -> None:
        self.add(10.0 ** (level_db / 10.0), dt)

    def ms(self) -> float:
        return self.energy / self.duration if self.duration > 0 else 0.0

    def leq_db_from_levels(self) -> float:
        """Leq when values were added with :meth:`add_db` (level domain)."""
        if self.duration <= 0 or self.energy <= 0:
            return MIN_DB
        return 10.0 * math.log10(self.energy / self.duration)


def leq_of_levels(levels_db, dt: float = 1.0) -> float:
    acc = LeqAccumulator()
    for lv in levels_db:
        acc.add_db(lv, dt)
    return acc.leq_db_from_levels()


def to_int16_array(values) -> array:
    a = array("h")
    a.extend(max(-32768, min(32767, int(round(v)))) for v in values)
    return a


def sine_int16(freq: float, fs: float, seconds: float, amplitude: float = 0.5) -> array:
    n = int(fs * seconds)
    amp = amplitude * 32767.0
    w = 2.0 * math.pi * freq / fs
    return to_int16_array(amp * math.sin(w * i) for i in range(n))
