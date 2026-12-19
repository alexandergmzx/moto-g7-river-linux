#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Judge a riverX10 vibration run. Usage: analyse_vibration.py FOLDER
FOLDER holds vibration.jsonl, wav/reference.wav and wav/take1.wav to take4.wav.

The reference is judged first: three pulses at today's level in the bottom microphone. If the
motor does not stand clear of the noise there, the takes cannot answer anything.

Strength is the level at 203 Hz in the phone's own microphones, in dB against today's level
in the same take (the mean of the two today blocks, which must agree):
  start      12-20 ms after the motor starts, from the 40 ms taps
  peak       the highest level of a tap
  sustained  170-240 ms into the 250 ms pulses, after the kick has given way
The kick is meant to raise the start and to leave the sustained level alone.

Exit 0 = the question is answered (either way), 1 = not answered, 2 = unusable folder.
"""
import json
import sys
import wave
from pathlib import Path

import numpy as np

FREQ, RATE = 12000 / 59, 1000           # the motor's drive frequency; envelope samples per second
CLEAR, NOTHING = 3.0, 1.5               # dB: a gain, no gain
SAME = 2.0                              # dB: allowed drift of today's level, and of the sustained level
SNR = 15.0                              # dB: today's sustained level over the quiet parts
NAMES = ('today-1', 'half', 'kick-8V', 'kick-8V75', 'today-2')
# BSTCFG bits 7:3 that drive_status must show 40 ms and 180 ms into a pulse, and the chip gain at
# full magnitude. The kernel scales the magnitude with the force-feedback gain of the input device,
# which other programs may set; the driver then rounds the chip gain up.
EXPECT = {'today-1': ((1, 14), (1, 14)), 'half': ((1, 14), (1, 14)), 'kick-8V': ((8, 32), (1, 14)),
          'kick-8V75': ((11, 32), (1, 14)), 'today-2': ((1, 14), (1, 14))}
FULL = 0xFFFF
MAGNITUDE = {name: 0x8000 if name == 'half' else FULL for name in NAMES}


def db(x):
    return 20 * np.log10(np.maximum(x, 1e-9))


def envelope(path):
    """Amplitude at 203 Hz, one value per ms. The window is three periods long (15 ms)."""
    with wave.open(str(path), 'rb') as w:
        fs, channels = w.getframerate(), w.getnchannels()
        if w.getsampwidth() != 2 or fs % RATE:
            raise ValueError(f'{path.name}: unexpected format')
        x = np.frombuffer(w.readframes(w.getnframes()), '<i2').reshape(-1, channels)[:, 0] / 32768
    window = np.hanning(round(3 / FREQ * fs))
    n = np.arange(len(x))
    size = len(x) + len(window)
    mixed = np.fft.ifft(np.fft.fft(x * np.exp(-2j * np.pi * FREQ * n / fs), size) * np.fft.fft(window / window.sum(), size))
    middle = len(window) // 2
    return 2 * np.abs(mixed[middle:middle + len(x)])[::fs // RATE], float(np.max(np.abs(x)))


def align(env, starts):
    """Delay in ms between the script's clock and the recording: where the pulses fit best, then
    the median time at which the level leaves the noise."""
    quiet = np.median(env)
    score = [np.mean(np.log(env[np.clip(starts + d + 25, 0, len(env) - 1)] + quiet)) for d in range(-300, 2000)]
    coarse = int(np.argmax(score)) - 300
    late = []
    for s in starts + coarse:
        near = env[max(0, s - 60):s + 60]
        above = np.nonzero(near > 4 * quiet)[0]
        if len(above):
            late.append(above[0] + max(0, s - 60) - s)
    # the window reaches 7 ms ahead; a level clear of the noise is seen about half of that early
    return coarse + (int(np.median(late)) if late else 0) + 4, quiet


def chip_gain(magnitude, top, factor):
    """The gain register for a force-feedback gain `factor` of 0..0xFFFF (ff-memless.c, aw8695.c)."""
    return -(-(magnitude * factor // FULL) * top // FULL)


def common_factor(seen):
    """(lowest, highest) force-feedback gain that explains all (magnitude, top, gain), or None."""
    fits = [f for f in range(1, FULL + 1) if all(chip_gain(m, top, f) == gain for m, top, gain in seen)]
    return (fits[0], fits[-1]) if fits else None


def reference_snr(folder, records):
    """Level of the reference pulses over the quiet parts, in dB."""
    ref = next((r for r in records if r['kind'] == 'reference'), None)
    starts = [r['start'] for r in records if r['kind'] == 'reference-pulse']
    if not ref or not starts:
        raise ValueError('no reference was recorded')
    env, _ = envelope(folder / 'wav' / ref['file'])
    starts = np.array([round((s - ref['start']) * 1000) for s in starts])
    if len(env) < starts.max() + 300:
        raise ValueError(f"{ref['file']} is too short")
    delay, quiet = align(env, starts)
    levels = [db(env[s + 170:s + 241].mean()) for s in starts + delay if s >= 0 and s + 300 <= len(env)]
    if not levels:
        raise ValueError(f"no pulse inside {ref['file']}")
    return float(np.median(levels) - db(quiet))


def measure(folder, take, pulses):
    """{setting: {'start','peak','sustained','spread'}} in dB FS, plus the signal-to-noise ratio."""
    env, loudest = envelope(folder / 'wav' / take['file'])
    starts = np.array([round((p['start'] - take['start']) * 1000) for p in pulses])
    if len(env) < starts.max() + 300:
        raise ValueError(f"{take['file']} is too short")
    delay, quiet = align(env, starts)
    out = {}
    for name in NAMES:
        rows = {'start': [], 'peak': [], 'sustained': []}
        for p, s in zip(pulses, starts + delay):
            if p['name'] != name or s < 0 or s + 300 > len(env):
                continue
            if p['type'] == 'tap':
                rows['start'].append(db(env[s + 12:s + 21].mean()))
                rows['peak'].append(db(env[s:s + 90].max()))
            elif p['type'] == 'long':
                rows['sustained'].append(db(env[s + 170:s + 241].mean()))
        if not rows['start'] or not rows['sustained']:
            raise ValueError(f'no pulses of {name}')
        out[name] = {k: float(np.median(v)) for k, v in rows.items()}
        out[name]['spread'] = float(1.4826 * np.median(np.abs(np.array(rows['start']) - out[name]['start'])))
    return out, out['today-1']['sustained'] - float(db(quiet)), loudest


def compare(table):
    """Differences in dB against the mean of the two today blocks."""
    base = {k: (table['today-1'][k] + table['today-2'][k]) / 2 for k in ('start', 'peak', 'sustained')}
    return {name: {k: table[name][k] - base[k] for k in base} for name in NAMES}


def judge(records, folder):
    """Return (code, verdict, notes, rows for the printout)."""
    notes, rows, diffs = [], [], []
    stopped = next((r['reason'] for r in records if r['kind'] == 'stop'), None)
    restored = next((r for r in records if r['kind'] == 'restored'), None)
    if restored is None or restored['problems']:
        notes.append(f"not everything was put back: {restored['problems'] if restored else 'no record'}")
    if stopped or not any(r['kind'] == 'done' for r in records):
        return 1, f"INCONCLUSIVE: stopped early: {stopped or 'no end record'}", notes, rows

    try:
        snr = reference_snr(folder, records)
    except (OSError, EOFError, ValueError, wave.Error) as exc:
        return 1, f'INCONCLUSIVE: reference: {exc}', notes, rows
    if snr < SNR:
        return 1, (f'INCONCLUSIVE: reference: the motor is only {snr:.0f} dB above the noise in the bottom microphone, '
                   f'{SNR:.0f} dB are needed: the microphones do not hear it, the takes were not judged'), notes, rows

    pulses = [r for r in records if r['kind'] == 'pulse']
    wrong, gains = set(), {}
    for p in pulses:
        for seen, want in zip(p.get('status', []), EXPECT[p['name']]):
            where = f"take {p['take']} {p['name']} at {seen['at_ms']:.0f} ms"
            if seen['bstcfg'] >> 3 != want[0]:
                wrong.add(f"{where}: boost 0x{seen['bstcfg']:02x}")
            gains.setdefault((MAGNITUDE[p['name']], want[1], seen['gain']), where)
            if seen['bstcfg'] & 7 != 5:
                notes.append(f"boost peak current code {seen['bstcfg'] & 7}, under stock it was 5 (3.5 A)")
    notes = list(dict.fromkeys(notes))
    if wrong:
        return 1, 'INCONCLUSIVE: the registers do not show the setting: ' + '; '.join(sorted(wrong)), notes, rows
    factor = common_factor(gains)
    if factor is None:
        return 1, ('INCONCLUSIVE: the registers do not show the setting: no common force-feedback gain explains the chip gains: '
                   + '; '.join(f'{where}: gain 0x{gain:02x}, {chip_gain(m, top, FULL):#04x} at full gain'
                               for (m, top, gain), where in gains.items())), notes, rows
    if factor[1] < FULL:
        notes.append(f'all chip gains fit one common force-feedback gain of {factor[0] / FULL:.1%} to {factor[1] / FULL:.1%} '
                     f'(0x{factor[0]:04x} to 0x{factor[1]:04x}), set outside this test: every setting is weaker by the same factor')

    for take in (r for r in records if r['kind'] == 'take'):
        mine = [p for p in pulses if p['take'] == take['take']]
        label = f"take {take['take']} ({take['mic']})"
        try:
            table, snr, loudest = measure(folder, take, mine)
        except (OSError, EOFError, ValueError, wave.Error) as exc:
            return 1, f'INCONCLUSIVE: {label}: {exc}', notes, rows
        diff = compare(table)
        rows.append((label, table, diff, snr))
        if loudest > 0.99:
            notes.append(f'{label}: the recording reaches full scale')
        if snr < SNR:
            return 1, f'INCONCLUSIVE: {label}: the motor is only {snr:.0f} dB above the noise', notes, rows
        drift = max(abs(table['today-2'][k] - table['today-1'][k]) for k in ('start', 'sustained'))
        if drift > SAME:
            return 1, (f"INCONCLUSIVE: {label}: today's level moved by {drift:.1f} dB; repeat with the phone "
                       'lying still on something soft'), notes, rows
        noisy = [n for n in NAMES if table[n]['spread'] > SAME]
        if noisy:
            notes.append(f"{label}: uneven taps: {', '.join(noisy)}")
        diffs.append(diff)

    if len(diffs) < 4:
        return 1, f'INCONCLUSIVE: {len(diffs)} of 4 takes', notes, rows
    half = float(np.median([d['half']['sustained'] for d in diffs]))
    if half > -2.5:
        notes.append(f'half of the gain changes the sustained level by only {half:+.1f} dB (about -5 expected): the gain '
                     'register does not act as assumed')
    held = [d[n]['sustained'] for d in diffs for n in ('kick-8V', 'kick-8V75')]
    if max(held) > SAME:
        return 1, f'NOT AS DESIGNED: the sustained level rises by up to {max(held):.1f} dB after a kick; do not use it', notes, rows
    start = [d['kick-8V75']['start'] for d in diffs]
    middle = float(np.median(start))
    if min(start) >= CLEAR:
        return 0, (f'STRONGER START: {middle:+.1f} dB 16 ms after the start with the 8.75 V kick, in all four takes; '
                   'the sustained level stays'), notes, rows
    if max(start) < NOTHING:
        return 0, f'NO GAIN: the 8.75 V kick changes the start by {middle:+.1f} dB', notes, rows
    return 1, (f'INCONCLUSIVE: the 8.75 V kick changes the start by {min(start):+.1f} to {max(start):+.1f} dB; '
               f'a gain needs {CLEAR:.0f} dB in all four takes, no gain less than {NOTHING} dB in all four'), notes, rows


def main():
    try:
        folder = Path(sys.argv[1])
        records = [json.loads(line) for line in (folder / 'vibration.jsonl').read_text(encoding='utf-8').splitlines()]
    except (IndexError, OSError, ValueError) as exc:
        print(f'unusable: {exc}')
        return 2
    code, verdict, notes, rows = judge(records, folder)
    for label, table, diff, snr in rows:
        print(f"{label}: today's sustained level {table['today-1']['sustained']:.1f} dBFS, {snr:.0f} dB above the noise")
        for name in NAMES:
            d = diff[name]
            print(f"  {name:10s} start {d['start']:+5.1f} dB  peak {d['peak']:+5.1f} dB  sustained {d['sustained']:+5.1f} dB")
    for note in notes:
        print('note:', note)
    print('VERDICT:', verdict)
    return code


if __name__ == '__main__':
    sys.exit(main())
