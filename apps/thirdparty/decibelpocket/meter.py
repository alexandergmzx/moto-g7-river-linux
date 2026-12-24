"""Level meter: weighting + time weighting + Min/Max/Leq/Peak statistics + recorder."""

from __future__ import annotations

import math
import time
from datetime import datetime

from . import dsp

# Approximate dBFS -> dB SPL mapping. Typical MEMS phone microphones clip at
# roughly 120 dB SPL (sensitivity ~ -26 dBFS @ 94 dB SPL). The user calibration
# offset (+/-20 dB) is added on top of this nominal base.
CAL_BASE_DB = 120.0
CAL_MIN = -20.0
CAL_MAX = 20.0
WARMUP_S = 0.5


def clamp_calibration(value) -> float:
    try:
        v = float(value)
    except (TypeError, ValueError):
        v = 0.0
    if math.isnan(v):
        v = 0.0
    v = max(CAL_MIN, min(CAL_MAX, v))
    return round(v, 1)


def dbfs_to_spl(dbfs: float, calibration: float = 0.0) -> float:
    """Approximate dB SPL from a dBFS reading plus user calibration offset."""
    return dbfs + CAL_BASE_DB + clamp_calibration(calibration)


def zone_for(spl: float) -> str:
    if spl < 50.0:
        return "quiet"
    if spl < 70.0:
        return "moderate"
    if spl < 85.0:
        return "loud"
    return "harmful"


class LevelStats:
    """Min / Max (time-weighted level), Leq (energy average) and Peak in dBFS."""

    def __init__(self):
        self.reset()

    def reset(self) -> None:
        self.leq = dsp.LeqAccumulator()
        self.lmin = None
        self.lmax = None
        self.peak = None
        self.elapsed = 0.0

    def update(self, level_db: float, block_ms: float, peak_db: float, dt: float) -> None:
        self.elapsed += dt
        self.leq.add(block_ms, dt)
        if self.peak is None or peak_db > self.peak:
            self.peak = peak_db
        if self.elapsed >= WARMUP_S:
            if self.lmin is None or level_db < self.lmin:
                self.lmin = level_db
            if self.lmax is None or level_db > self.lmax:
                self.lmax = level_db

    def leq_db(self) -> float | None:
        if self.leq.duration <= 0:
            return None
        return dsp.ms_to_db(self.leq.ms())


class Recorder:
    """Collects per-second Leq/Lmax rows for a measurement session (in dB SPL)."""

    def __init__(self, weighting: str, time_weighting: str, calibration: float,
                 started_at: str | None = None):
        self.started_at = started_at or datetime.now().isoformat(timespec="seconds")
        self.weighting = weighting
        self.time_weighting = time_weighting
        self.calibration = calibration
        self.stats = LevelStats()
        self.rows: list[tuple[float, float, float]] = []
        self._sec_energy = 0.0
        self._sec_dt = 0.0
        self._sec_max = None
        self._t = 0.0

    def add(self, level_db: float, block_ms: float, peak_db: float, dt: float) -> None:
        self.stats.update(level_db, block_ms, peak_db, dt)
        self._t += dt
        self._sec_energy += block_ms * dt
        self._sec_dt += dt
        if self._sec_max is None or level_db > self._sec_max:
            self._sec_max = level_db
        if self._sec_dt >= 1.0 - 1e-9:
            self._flush()

    def _flush(self) -> None:
        if self._sec_dt <= 0:
            return
        leq = dsp.ms_to_db(self._sec_energy / self._sec_dt)
        cal = self.calibration
        self.rows.append((round(self._t, 3), dbfs_to_spl(leq, cal), dbfs_to_spl(self._sec_max, cal)))
        self._sec_energy = 0.0
        self._sec_dt = 0.0
        self._sec_max = None

    @property
    def elapsed(self) -> float:
        return self._t

    def finish(self) -> dict:
        self._flush()
        cal = self.calibration
        st = self.stats
        leq = st.leq_db()

        def spl(v):
            return None if v is None else round(dbfs_to_spl(v, cal), 2)

        return {
            "started_at": self.started_at,
            "duration_s": round(self._t, 2),
            "leq": spl(leq),
            "lmax": spl(st.lmax),
            "lmin": spl(st.lmin),
            "peak": spl(st.peak),
            "weighting": self.weighting,
            "time_weighting": self.time_weighting,
            "calibration": cal,
            "samples": list(self.rows),
        }


class LevelMeter:
    """Processes int16 PCM blocks into weighted, time-weighted levels (dBFS)."""

    def __init__(self, fs: int = 48000, weighting: str = "A", time_weighting: str = "FAST",
                 sub_block_s: float = 0.01):
        self.fs = int(fs)
        self.sub_len = max(1, int(round(self.fs * sub_block_s)))
        self.sub_dt = self.sub_len / self.fs
        self.filter = dsp.WeightingFilter(weighting, self.fs)
        self.tw = dsp.TimeWeighting(time_weighting, self.sub_dt)
        self.stats = LevelStats()
        self._primed = False

    @property
    def weighting(self) -> str:
        return self.filter.kind

    @property
    def time_weighting(self) -> str:
        return self.tw.mode

    def set_weighting(self, kind: str) -> None:
        kind = (kind or "A").upper()
        if kind not in dsp.WEIGHTINGS:
            raise ValueError(kind)
        if kind != self.filter.kind:
            self.filter = dsp.WeightingFilter(kind, self.fs)
            self._primed = False
            self.stats.reset()

    def set_time_weighting(self, mode: str) -> None:
        self.tw.set_mode(mode)

    def reset(self) -> None:
        self.stats.reset()

    def restart(self) -> None:
        """Call when the stream (re)starts: clears filter/integrator state."""
        self.filter.reset()
        self._primed = False

    def process(self, block) -> dict:
        n = len(block)
        if n == 0:
            return {}
        subs = self.filter.sub_block_ms(block, self.sub_len)
        if not self._primed:
            # Start the integrator at the first block's energy instead of from
            # silence so the needle doesn't sweep up from -120 dB.
            self.tw.reset(sum(subs) / len(subs))
            self._primed = True
        tw_ms = self.tw.update(subs)
        dt = n / self.fs
        # Weighted mean of sub-block mean squares (last chunk may be shorter).
        full = self.sub_len
        last_len = n - full * (len(subs) - 1)
        block_ms = (sum(subs[:-1]) * full + subs[-1] * last_len) / n
        level = dsp.ms_to_db(tw_ms)
        pk = dsp.peak_db(block)
        self.stats.update(level, block_ms, pk, dt)
        return {
            "level": level,
            "block_ms": block_ms,
            "block_db": dsp.ms_to_db(block_ms),
            "peak": pk,
            "dt": dt,
        }


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def monotonic() -> float:
    return time.monotonic()
