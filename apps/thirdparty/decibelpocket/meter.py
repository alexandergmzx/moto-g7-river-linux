# SPDX-FileCopyrightText: 2026 plomakin
# SPDX-License-Identifier: MIT
"""Level meter: weighting + time weighting + Min/Max/Leq/Peak statistics."""

from __future__ import annotations

import dsp

WARMUP_S = 0.5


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


class LevelMeter:
    """Processes int16 PCM blocks into weighted levels (dBFS), FAST and SLOW at the same time."""

    def __init__(self, fs: int = 48000, weighting: str = "A", sub_block_s: float = 0.01):
        self.fs = int(fs)
        self.sub_len = max(1, int(round(self.fs * sub_block_s)))
        self.sub_dt = self.sub_len / self.fs
        self.filter = dsp.WeightingFilter(weighting, self.fs)
        self.tws = {mode: dsp.TimeWeighting(mode, self.sub_dt) for mode in dsp.TIME_WEIGHTINGS}
        self.stats = {mode: LevelStats() for mode in self.tws}
        self._primed = False
        self._settled = 0.0

    @property
    def weighting(self) -> str:
        return self.filter.kind

    def reset(self) -> None:
        for stats in self.stats.values():
            stats.reset()

    def restart(self) -> None:
        """Call when the stream (re)starts: clears filter/integrator state."""
        self.filter.reset()
        self._primed = False
        self._settled = 0.0

    def process(self, block) -> dict:
        n = len(block)
        if n == 0:
            return {}
        subs = self.filter.sub_block_ms(block, self.sub_len)
        dt = n / self.fs
        if self._settled < WARMUP_S:
            # The click of a microphone that is being switched on is not a sound: do not count it.
            self._settled += dt
            return {}
        if not self._primed:
            # Start the integrators at the first block's energy instead of from
            # silence so the needle doesn't sweep up from -120 dB.
            for tw in self.tws.values():
                tw.reset(sum(subs) / len(subs))
            self._primed = True
        # Weighted mean of sub-block mean squares (last chunk may be shorter).
        full = self.sub_len
        last_len = n - full * (len(subs) - 1)
        block_ms = (sum(subs[:-1]) * full + subs[-1] * last_len) / n
        pk = dsp.peak_db(block)
        out = {"block_ms": block_ms, "peak": pk, "dt": dt}
        for mode, tw in self.tws.items():
            out[mode] = dsp.ms_to_db(tw.update(subs))
            self.stats[mode].update(out[mode], block_ms, pk, dt)
        return out
