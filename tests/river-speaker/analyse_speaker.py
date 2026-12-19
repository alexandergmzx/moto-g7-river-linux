#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Test sounds and distortion analysis for the riverX11 speaker sitting. PC only, no sound.

Usage: analyse_speaker.py tones FOLDER     write burst.wav and noise.wav
       analyse_speaker.py FOLDER           judge the recordings of a run again

The top microphone (left channel) judges: it sits far from the speaker and stayed linear in
the self-test of 2026-12-12, while the back one, next to the speaker, overloads.

burst.wav, 6 s, seven tones of 0.4 s with rests of 0.45 s, quiet ones first: 997 Hz at -15, -9,
-6 and -3 dBFS, 600 Hz at -9, -6 and -3 dBFS. 600 Hz moves the cone further than 997 Hz.
noise.wav, 4 s, pink noise from 300 Hz to 12 kHz, -15 dBFS RMS, peaks at -3 dBFS.

Limits, for each burst recording:
  harmonics 2 to 5 at most 3.2 % (-30 dB) at 997 Hz and 10 % (-20 dB) at 600 Hz; at most 6 dB
  more than one step earlier and 10 dB more than at the default cap in the same sitting (below
  1 %, -40 dB, a rise does not count);
  everything else from 4 to 12 kHz (rattle, buzz) at most 10 dB more than at the default cap;
  each ladder of levels rises as the file does, within 1 dB (less means compression);
  the level moves with the cap, within 3 dB (more means a moved phone or a wrong gain).
For each noise recording: no fade of more than 1 dB from the first to the last second.
A verdict is OK, STOP (a limit) or UNCLEAR (the recording cannot be judged).
"""
import json
import sys
import wave
from pathlib import Path

import numpy as np

RATE = 48000
TONES = ((997, -15), (997, -9), (997, -6), (997, -3), (600, -9), (600, -6), (600, -3))
TONE_S, GAP_S, LEAD_S, TAIL_S = 0.4, 0.45, 0.25, 0.2
NOISE_S, NOISE_RMS, PEAK = 4.0, -15.0, -3.0
THD_MAX = {997: -30.0, 600: -20.0}
THD_STEP, THD_TOTAL, RATTLE_TOTAL = 6.0, 10.0, 10.0
LADDER, MOVED, FADE = 1.0, 3.0, 1.0
TONE_SNR, NOISE_SNR = 30.0, 15.0
FLOOR_MARGIN = 6.0          # harmonics closer than this to the noise are not judged as a rise
AUDIBLE = -40.0             # dB (1 %): a rise of distortion below this does not count
ENBW = 1.7268               # noise bandwidth of the Blackman window, in bins
DEFAULT = 8


def db(x):
    return 20 * np.log10(np.maximum(x, 1e-10))


# --- sounds ----------------------------------------------------------------------------------
def tone_starts():
    return [LEAD_S + n * (TONE_S + GAP_S) for n in range(len(TONES))]


def burst_signal():
    x = np.zeros(round((tone_starts()[-1] + TONE_S + TAIL_S) * RATE))
    n = round(TONE_S * RATE)
    ramp = np.ones(n)
    edge = np.sin(np.linspace(0, np.pi / 2, round(0.02 * RATE))) ** 2
    ramp[:len(edge)], ramp[-len(edge):] = edge, edge[::-1]
    for (freq, level), start in zip(TONES, tone_starts()):
        at = round(start * RATE)
        x[at:at + n] = 10 ** (level / 20) * ramp * np.sin(2 * np.pi * freq * np.arange(n) / RATE)
    return x


def noise_signal():
    n = round(NOISE_S * RATE)
    f = np.fft.rfftfreq(n, 1 / RATE)
    phase = np.random.default_rng(11).uniform(0, 2 * np.pi, len(f))
    keep = (f >= 300) & (f <= 12000)
    x = np.fft.irfft(np.where(keep, np.exp(1j * phase) / np.sqrt(np.maximum(f, 1)), 0), n)
    peak = 10 ** (PEAK / 20)
    for _ in range(20):         # trim the rare high peaks, then set the level again
        x = np.clip(x * 10 ** (NOISE_RMS / 20) / np.sqrt(np.mean(x ** 2)), -peak, peak)
    edge = np.sin(np.linspace(0, np.pi / 2, round(0.05 * RATE))) ** 2
    x[:len(edge)] *= edge
    x[-len(edge):] *= edge[::-1]
    return x


def write_wav(path, left, right=None):
    data = np.stack([left, left if right is None else right], axis=1)
    with wave.open(str(path), 'wb') as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(np.round(np.clip(data, -1, 32767 / 32768) * 32768).astype('<i2').tobytes())


def read_wav(path):
    with wave.open(str(path), 'rb') as w:
        if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (RATE, 2, 2):
            raise ValueError(f'{path}: unexpected format')
        return np.frombuffer(w.readframes(w.getnframes()), '<i2').reshape(-1, 2) / 32768


# --- measurement -----------------------------------------------------------------------------
def spectrum(x):
    """Amplitude spectrum: a sine of amplitude A shows a peak of A."""
    w = np.blackman(len(x))
    return np.abs(np.fft.rfft((x - x.mean()) * w)) * 2 / w.sum(), np.fft.rfftfreq(len(x), 1 / RATE)


def envelope(x, frame=240):
    n = len(x) // frame
    return np.sqrt(np.mean(x[:n * frame].reshape(n, frame) ** 2, axis=1))


def band(x, low, high):
    s = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / RATE)
    s[(f < low) | (f > high)] = 0
    return np.fft.irfft(s, len(x))


def find_delay(x, played):
    """Seconds from the start of the recording to the start of the file, to 5 ms."""
    a, b = envelope(band(x, 300, 12000)), envelope(played)
    if len(a) < len(b):
        raise ValueError('the recording is too short')
    a = a - np.median(a)
    score = np.correlate(a, b - b.mean(), 'valid')
    return int(np.argmax(score)) * 240 / RATE


def level_at(s, f, freq, width=12):
    """Amplitude of a sine anywhere between two bins: the power of its whole Blackman peak."""
    return np.sqrt(np.sum(s[np.abs(f - freq) <= width] ** 2) / ENBW)


def power(s, f, keep):
    """RMS of the part of an amplitude spectrum that `keep` selects (Blackman noise bandwidth)."""
    return np.sqrt(np.sum(s[keep] ** 2) / 2 / ENBW)


def measure_burst(recording):
    """One row per tone: level, harmonic distortion and rattle in dB, with their noise floors."""
    x, played = recording[:, 0], burst_signal()
    delay = find_delay(x, played)
    rows = []
    for (freq, level), start in zip(TONES, tone_starts()):
        a = round((delay + start + 0.06) * RATE)
        part = x[a:a + round(0.28 * RATE)]
        gap = x[a + round(0.50 * RATE):a + round(0.74 * RATE)]      # rest after the tone, echo gone
        if len(part) < round(0.28 * RATE) or len(gap) < round(0.24 * RATE):
            raise ValueError('the recording is too short')
        (s, f), (q, g) = spectrum(part), spectrum(gap)
        tone = level_at(s, f, freq)
        harmonics = [level_at(s, f, k * freq) for k in range(2, 6)]
        near = ((f > freq - 150) & (f < freq - 40)) | ((f > freq + 40) & (f < freq + 150))
        quiet = np.sqrt(np.sum([level_at(q, g, k * freq) ** 2 for k in range(2, 6)]))
        rest = (f >= 4000) & (f <= 12000)
        for k in range(2, 6):
            rest &= np.abs(f - k * freq) > 20
        rest_quiet = (g >= 4000) & (g <= 12000)
        rows.append({'freq': freq, 'sent': level, 'level': float(db(tone)),
                     'thd': float(db(np.sqrt(np.sum(np.square(harmonics))) / tone)), 'thd_floor': float(db(quiet / tone)),
                     'rattle': float(db(power(s, f, rest) * np.sqrt(2) / tone)),
                     'rattle_floor': float(db(power(q, g, rest_quiet) * np.sqrt(2) / tone)),
                     'snr': float(db(tone / max(np.median(s[near]), 1e-10)))})
    return {'delay': delay, 'peak': float(np.abs(x).max()), 'tones': rows}


def measure_noise(recording):
    """Level of each second against the file, so that the noise's own variation cancels."""
    x, played = recording[:, 0], noise_signal()
    delay = find_delay(x, played)
    a, rows = band(x, 500, 8000), band(played, 500, 8000)
    start, n = round(delay * RATE), RATE
    if start + len(played) > len(x) + 480:
        raise ValueError('the recording is too short')
    gain = [float(db(np.std(a[start + k * n + 2400:start + (k + 1) * n - 2400]) / np.std(rows[k * n + 2400:(k + 1) * n - 2400])))
            for k in range(int(NOISE_S))]
    before = a[max(0, start - round(0.45 * RATE)):max(0, start - round(0.1 * RATE))]
    quiet = float(db(np.std(before))) if len(before) > 4800 else None
    return {'delay': delay, 'peak': float(np.abs(x).max()), 'gain': gain, 'fade': gain[-1] - gain[0],
            'snr': None if quiet is None else float(db(np.std(a[start:start + len(played)]))) - quiet}


# --- judgement -------------------------------------------------------------------------------
def worse(now, floor, then, limit, least=-200.0):
    """More than `limit` dB above `then`, above `least`, and not just noise."""
    return now > max(then + limit, floor + FLOOR_MARGIN, least)


def judge_burst(cap, now, earlier):
    """earlier: {cap: measurement} of this sitting. Return (verdict, reasons)."""
    if now['peak'] > 0.99:
        return 'UNCLEAR', ['the microphone overloads']
    rows = now['tones']
    weak = [r for r in rows if r['snr'] < TONE_SNR]
    if weak:
        return 'UNCLEAR', [f"{weak[0]['freq']} Hz at {weak[0]['sent']} dBFS is only {weak[0]['snr']:.0f} dB above the noise"]
    stop = []
    for freq in THD_MAX:
        ladder = [r for r in rows if r['freq'] == freq]
        for r in ladder[1:]:
            short = (r['sent'] - ladder[0]['sent']) - (r['level'] - ladder[0]['level'])
            if abs(short) > LADDER:
                stop.append(f"{freq} Hz at {r['sent']} dBFS is {abs(short):.1f} dB too {'weak: compression' if short > 0 else 'strong'}")
    base = earlier.get(DEFAULT)
    last = earlier[max(earlier)] if earlier else None
    for i, r in enumerate(rows):
        name = f"{r['freq']} Hz at {r['sent']} dBFS"
        if r['thd'] > THD_MAX[r['freq']] and r['thd'] > r['thd_floor'] + FLOOR_MARGIN:
            stop.append(f"{name}: distortion {r['thd']:.1f} dB, limit {THD_MAX[r['freq']]:.0f}")
        if last and worse(r['thd'], r['thd_floor'], last['tones'][i]['thd'], THD_STEP, AUDIBLE):
            stop.append(f"{name}: distortion rose by {r['thd'] - last['tones'][i]['thd']:.1f} dB in one step")
        if base and worse(r['thd'], r['thd_floor'], base['tones'][i]['thd'], THD_TOTAL, AUDIBLE):
            stop.append(f"{name}: distortion is {r['thd'] - base['tones'][i]['thd']:.1f} dB above the default cap's")
        if base and worse(r['rattle'], r['rattle_floor'], base['tones'][i]['rattle'], RATTLE_TOTAL):
            stop.append(f"{name}: rattle band is {r['rattle'] - base['tones'][i]['rattle']:.1f} dB above the default cap's")
    if stop:
        return 'STOP', stop
    floor = [r for r in rows if r['sent'] >= -6 and r['thd_floor'] > THD_MAX[r['freq']] - FLOOR_MARGIN]
    if floor:
        return 'UNCLEAR', [f"the room is too loud to see distortion at {floor[0]['freq']} Hz"]
    if last:
        moved = np.median([a['level'] - b['level'] for a, b in zip(rows, last['tones'])]) - (cap - max(earlier))
        if abs(moved) > MOVED:
            return 'UNCLEAR', [f'the level is {moved:+.1f} dB off the expected one: phone moved?']
    return 'OK', []


def judge_noise(now):
    if now['peak'] > 0.99:
        return 'UNCLEAR', ['the microphone overloads']
    if now['snr'] is None or now['snr'] < NOISE_SNR:
        return 'UNCLEAR', ['the noise is not clear of the room']
    if now['fade'] < -FADE:
        return 'STOP', [f"the level fades by {-now['fade']:.1f} dB in 4 s"]
    if now['fade'] > FADE:
        return 'UNCLEAR', [f"the level rises by {now['fade']:.1f} dB in 4 s"]
    return 'OK', []


def describe(cap, kind, now):
    if kind == 'noise':
        return f"cap {cap} ({cap + 0.5} dB) noise: level {np.mean(now['gain']):+.1f} dB, change over 4 s {now['fade']:+.2f} dB"
    return f'cap {cap} ({cap + 0.5} dB) bursts: ' + ', '.join(
        f"{r['freq']}/{r['sent']}: {r['level']:.1f} dBFS thd {r['thd']:.1f} rattle {r['rattle']:.1f}" for r in now['tones'])


def judge(kind, cap, path, earlier):
    """(verdict, reasons, measurement) of one recording; measurement is None if unreadable."""
    try:
        recording = read_wav(path)
        now = (measure_burst if kind == 'burst' else measure_noise)(recording)
    except (OSError, EOFError, ValueError, wave.Error) as exc:
        return 'UNCLEAR', [str(exc)], None
    return *(judge_burst(cap, now, earlier) if kind == 'burst' else judge_noise(now)), now


def main(argv):
    if len(argv) == 2 and argv[0] == 'tones':
        write_wav(Path(argv[1]) / 'burst.wav', burst_signal())
        write_wav(Path(argv[1]) / 'noise.wav', noise_signal())
        return 0
    if len(argv) != 1:
        print(__doc__)
        return 2
    earlier, worst = {}, 0
    try:
        records = [json.loads(x) for x in (Path(argv[0]) / 'sitting.jsonl').read_text(encoding='utf-8').splitlines()]
    except (OSError, ValueError) as exc:
        print(f'unusable: {exc}')
        return 2
    for r in records:
        if r['kind'] != 'sound':
            continue
        verdict, reasons, now = judge(r['sound'], r['cap'], Path(argv[0]) / r['file'], earlier)
        if now:
            print(describe(r['cap'], r['sound'], now))
        print(f'  {verdict}', *reasons, sep='; ' if reasons else '')
        if verdict == 'OK' and r['sound'] == 'burst':
            earlier[r['cap']] = now
        worst |= verdict != 'OK'
    return int(worst)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
