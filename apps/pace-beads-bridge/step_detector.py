# SPDX-License-Identifier: GPL-3.0-or-later
#
# Copyright (C) 2026 Sebastian J. Wolf and other contributors
# Copyright (C) 2026 Alexander Gomez (the port to Python)
#
# This file is a port of StepDetector.cpp and StepDetector.h, which are part of Chronograph.
#
# Chronograph is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# Chronograph is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with Chronograph. If not, see <http://www.gnu.org/licenses/>.
"""Turns accelerometer samples into steps: Chronograph's StepDetector, line by line.

How it works and why each constant has its value is explained in StepDetector.h and StepDetector.cpp;
ORIGIN.md says where they are. Sums are plain loops on purpose: Python's sum() rounds differently, and tests/river-apps/test_pedometer.py
checks that this port and the C++ code answer the same for every single sample.
"""
from math import sqrt

GRAVITY_TIME_CONSTANT_S = 1.0
SMOOTHING_TIME_CONSTANT_S = 0.04
THRESHOLD_SHARE_OF_RMS = 0.85
RMS_TIME_CONSTANT_S = 1.0
MINIMUM_THRESHOLD = 0.5
MINIMUM_STEP_INTERVAL_US = 200000
MAXIMUM_STEP_INTERVAL_US = 2000000
MAXIMUM_WALKING_INTERVAL_US = 2600000
REGULARITY_FACTOR = 1.5
STEPS_TO_CONFIRM = 6
ECHO_INTERVAL_SHARE = 0.5
ECHO_AMPLITUDE_SHARE = 0.6
GAP_MINIMUM_SHARE = 1.6
GAP_MAXIMUM_SHARE = 2.4
BEAT_MINIMUM_SHARE = 0.7
BEAT_MAXIMUM_SHARE = 1.4
MINIMUM_INTERVALS_FOR_RHYTHM = 3
CORRELATION_GRID_US = 20000
SHORTEST_BEAT_US = 240000
LONGEST_BEAT_US = 2000000
MINIMUM_CORRELATION = 0.3
NEARLY_BEST_SHARE = 0.9
HALF_BEAT_MINIMUM_CORRELATION = 0.1
HALF_BEAT_SHARE_OF_BEST = 0.25
TWO_STEPS_BEATS = 1.7
SKIPPED_STEP_MINIMUM_BEATS = 1.5
SKIPPED_STEP_MAXIMUM_BEATS = 2.5
RUN_ON_BEAT_TOLERANCE = 0.3
MAXIMUM_SAMPLE_GAP_US = 1000000
INTERVAL_HISTORY = 8
CORRELATION_SAMPLES = 200


def filter_factor(dt_s, time_constant_s):
    return dt_s / (time_constant_s + dt_s)


class StepDetector:
    def __init__(self):
        self.initialised = False
        self.last_timestamp_us = 0
        self.gravity = 0.0
        self.smoothed = 0.0
        self.mean_square = 0.0
        self.above_threshold = False
        self.peak_value = 0.0
        self.peak_timestamp_us = 0
        self.have_last_step = False
        self.last_step_us = 0
        self.run_start_us = 0
        self.last_amplitude = 0.0
        self.pending_steps = 0
        self.walking = False
        self.intervals_us = [0] * INTERVAL_HISTORY
        self.interval_count = 0
        self.next_interval = 0
        self.gap_pending = False
        self.correlation_samples = [0.0] * CORRELATION_SAMPLES
        self.correlation_count = 0
        self.next_correlation_sample = 0
        self.next_correlation_us = 0

    def add_sample(self, timestamp_us, x, y, z):
        """One reading in m/s^2, stamped in whole microseconds. Returns how many steps it confirmed: usually 0 or 1,
        and the whole held-back run at once when a walk is recognised."""
        magnitude = sqrt(x * x + y * y + z * z)
        if self.initialised and timestamp_us == self.last_timestamp_us:
            return 0
        if (not self.initialised or timestamp_us < self.last_timestamp_us
                or timestamp_us - self.last_timestamp_us > MAXIMUM_SAMPLE_GAP_US):
            self.restart_filters(magnitude, timestamp_us)
            return 0

        dt_s = float(timestamp_us - self.last_timestamp_us) / 1e6
        self.last_timestamp_us = timestamp_us
        self.gravity += filter_factor(dt_s, GRAVITY_TIME_CONSTANT_S) * (magnitude - self.gravity)
        dynamic = magnitude - self.gravity
        self.smoothed += filter_factor(dt_s, SMOOTHING_TIME_CONSTANT_S) * (dynamic - self.smoothed)
        self.mean_square += filter_factor(dt_s, RMS_TIME_CONSTANT_S) * (dynamic * dynamic - self.mean_square)
        self.record_for_correlation(timestamp_us)

        if self.have_last_step and timestamp_us - self.last_step_us > self.maximum_interval_us():
            self.break_run()

        if not self.above_threshold:
            threshold = max(MINIMUM_THRESHOLD, THRESHOLD_SHARE_OF_RMS * sqrt(self.mean_square))
            if self.smoothed > threshold:
                self.above_threshold = True
                self.peak_value = self.smoothed
                self.peak_timestamp_us = timestamp_us
            return 0

        if self.smoothed > self.peak_value:
            self.peak_value = self.smoothed
            self.peak_timestamp_us = timestamp_us
        if self.smoothed < 0.0:
            self.above_threshold = False
            return self.register_peak(self.peak_timestamp_us, self.peak_value)
        return 0

    def restart_filters(self, magnitude, timestamp_us):
        self.initialised = True
        self.last_timestamp_us = timestamp_us
        self.gravity = magnitude
        self.smoothed = 0.0
        self.above_threshold = False
        self.correlation_count = 0
        self.next_correlation_sample = 0
        self.next_correlation_us = timestamp_us + CORRELATION_GRID_US

    def break_run(self):
        self.have_last_step = False
        self.pending_steps = 0
        self.walking = False
        self.interval_count = 0
        self.next_interval = 0
        self.gap_pending = False

    def register_peak(self, timestamp_us, amplitude):
        rhythm_known = self.walking and self.interval_count >= MINIMUM_INTERVALS_FOR_RHYTHM
        median_us = self.median_interval_us() if rhythm_known else 0.0

        interval_us = 0
        if self.have_last_step:
            interval_us = timestamp_us - self.last_step_us
            if interval_us < MINIMUM_STEP_INTERVAL_US:
                return 0
            if (rhythm_known and interval_us < ECHO_INTERVAL_SHARE * median_us
                    and amplitude < ECHO_AMPLITUDE_SHARE * self.last_amplitude):
                return 0
            if interval_us > self.maximum_interval_us():
                self.break_run()
                interval_us = 0

        period_us = self.step_period_us() if interval_us > 0 and (self.walking or self.pending_steps >= 2) else 0.0

        pending_weight = 1
        if not self.walking and interval_us > 0 and self.pending_steps >= 2:
            mean_us = float(self.last_step_us - self.run_start_us) / (self.pending_steps - 1)
            beats = interval_us / period_us if period_us > 0.0 else 0.0
            if (SKIPPED_STEP_MINIMUM_BEATS < beats < SKIPPED_STEP_MAXIMUM_BEATS
                    and abs(mean_us / period_us - 1.0) < RUN_ON_BEAT_TOLERANCE):
                pending_weight = 2
            elif interval_us > REGULARITY_FACTOR * mean_us or REGULARITY_FACTOR * interval_us < mean_us:
                self.pending_steps = 0

        missed = 0
        if self.walking and interval_us > 0 and rhythm_known:
            if self.gap_pending and BEAT_MINIMUM_SHARE * median_us <= interval_us <= BEAT_MAXIMUM_SHARE * median_us:
                missed = 1
            self.gap_pending = GAP_MINIMUM_SHARE * median_us <= interval_us <= GAP_MAXIMUM_SHARE * median_us

        self.have_last_step = True
        self.last_step_us = timestamp_us
        self.last_amplitude = amplitude
        if interval_us > 0 and not (self.walking and self.gap_pending):
            self.remember_interval(interval_us)

        if self.walking:
            if period_us > 0.0:
                beats = interval_us / period_us
                return 3 if beats >= TWO_STEPS_BEATS + 1.0 else 2 if beats >= TWO_STEPS_BEATS else 1
            return 1 + missed

        if self.pending_steps == 0:
            self.run_start_us = timestamp_us
            self.interval_count = 0
            self.next_interval = 0
        self.pending_steps += pending_weight
        if self.pending_steps < STEPS_TO_CONFIRM:
            return 0
        self.walking = True
        confirmed = self.pending_steps
        self.pending_steps = 0
        return confirmed

    def remember_interval(self, interval_us):
        self.intervals_us[self.next_interval] = interval_us
        self.next_interval = (self.next_interval + 1) % INTERVAL_HISTORY
        if self.interval_count < INTERVAL_HISTORY:
            self.interval_count += 1

    def median_interval_us(self):
        ordered = sorted(self.intervals_us[:self.interval_count])
        middle = self.interval_count // 2
        if self.interval_count % 2:
            return float(ordered[middle])
        return (float(ordered[middle - 1]) + float(ordered[middle])) / 2.0

    def maximum_interval_us(self):
        return MAXIMUM_WALKING_INTERVAL_US if self.walking else MAXIMUM_STEP_INTERVAL_US

    def record_for_correlation(self, timestamp_us):
        while timestamp_us >= self.next_correlation_us:
            self.correlation_samples[self.next_correlation_sample] = self.smoothed
            self.next_correlation_sample = (self.next_correlation_sample + 1) % CORRELATION_SAMPLES
            if self.correlation_count < CORRELATION_SAMPLES:
                self.correlation_count += 1
            self.next_correlation_us += CORRELATION_GRID_US

    def step_period_us(self):
        if self.correlation_count < CORRELATION_SAMPLES:
            return 0.0
        count = CORRELATION_SAMPLES
        first = self.next_correlation_sample
        x = self.correlation_samples[first:] + self.correlation_samples[:first]
        mean = 0.0
        for value in x:
            mean += value
        mean /= count
        x = [value - mean for value in x]
        variance = 0.0
        for value in x:
            variance += value * value
        variance /= count
        if variance <= 0.0:
            return 0.0

        shortest = SHORTEST_BEAT_US // CORRELATION_GRID_US
        longest = LONGEST_BEAT_US // CORRELATION_GRID_US
        correlation = [0.0] * count
        for lag in range(shortest - 1, longest + 2):
            total = 0.0
            for a, b in zip(x, x[lag:]):
                total += a * b
            correlation[lag] = total / ((count - lag) * variance)

        def is_peak(lag):
            return correlation[lag] > correlation[lag - 1] and correlation[lag] >= correlation[lag + 1]

        best = 0
        for lag in range(shortest, longest + 1):
            if is_peak(lag) and (best == 0 or correlation[lag] > correlation[best]):
                best = lag
        if best == 0 or correlation[best] < MINIMUM_CORRELATION:
            return 0.0
        for lag in range(shortest, best):
            if is_peak(lag) and correlation[lag] >= NEARLY_BEST_SHARE * correlation[best]:
                best = lag
                break

        half = 0
        for lag in range(max(shortest, int(best * 0.4)), int(best * 0.6) + 2):
            if is_peak(lag) and (half == 0 or correlation[lag] > correlation[half]):
                half = lag
        if (half != 0 and correlation[half] >= HALF_BEAT_MINIMUM_CORRELATION
                and correlation[half] >= HALF_BEAT_SHARE_OF_BEST * correlation[best]):
            return float(half * CORRELATION_GRID_US)
        return float(best * CORRELATION_GRID_US)
