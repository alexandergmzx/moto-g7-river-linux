#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""measure.py of build/riverX17-sound on made-up recordings whose level, distortion, clicks, temperature and clipping are known.
Usage: python3 -I -B tests/river-x17-sound/test_measure.py"""
import importlib.util
import tempfile
import unittest
from pathlib import Path

import numpy as np

KIT = Path(__file__).resolve().parents[2] / 'build/riverX17-sound'
spec = importlib.util.spec_from_file_location('measure', KIT / 'measure.py')
M = importlib.util.module_from_spec(spec)
spec.loader.exec_module(M)
A, RATE = M.A, M.RATE
rng = np.random.default_rng(1)


def room(x, before=0.9, after=1.5, floor=-75):
    x = M.pad(x, before, after)
    return x + 10 ** (floor / 20) * rng.standard_normal(len(x))


def tone_file(level=-20.0, second=0.0, short=0.0, click=None, floor=-75, extra=0.0):
    """The tones as a microphone would hear them: this level, this much second harmonic, the loudest tones this much too weak"""
    x = np.zeros(len(A.burst_signal()))
    n = round(A.TONE_S * RATE)
    t = np.arange(n) / RATE
    edge = np.minimum(1, np.minimum(t, t[::-1]) / 0.02)
    for (f, sent), start in zip(A.TONES, A.tone_starts()):
        a = 10 ** ((level + sent - (short if sent == -3 else 0)) / 20)
        at = round(start * RATE)
        x[at:at + n] = a * edge * (np.sin(2 * np.pi * f * t) + second * np.sin(4 * np.pi * f * t) + extra * np.sin(2 * np.pi * 7300 * t))
    y = M.pad(x, M.LEAD, M.TAIL)
    if click:
        y[4800:4900] += click
    return room(y, floor=floor)


class Case(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.d = Path(d.name)

    def file(self, x, name='a.wav'):
        A.write_wav(self.d / name, x)
        return self.d / name

    def tones(self, **kw):
        return M.tones(self.file(tone_file(**kw)))


class Sounds(Case):
    def test_no_louder_than_riverX11(self):
        M.sounds(self.d)
        for name, top, longest in (('tones', -3, 9), ('noise', -3, 17), ('speech', -3, 9), ('music', -6, 9)):
            x = A.read_wav(self.d / f'{name}.wav')
            self.assertLessEqual(M.db(np.abs(x).max()), top + 0.01, name)
            self.assertLess(len(x) / RATE, longest)
            np.testing.assert_array_equal(x[:, 0], x[:, 1])
        x = A.read_wav(self.d / 'noise.wav')[:, 0]
        middle = x[round(5 * RATE):round(7 * RATE)]
        self.assertAlmostEqual(float(M.db(np.sqrt(np.mean(middle ** 2)))), -15, delta=0.3)
        np.testing.assert_allclose(A.read_wav(self.d / 'tones.wav')[RATE:RATE + len(A.burst_signal()), 0], A.burst_signal(), atol=1e-4)
        for name in ('speech', 'music'):        # moderate: softer than the noise
            env = A.envelope(A.read_wav(self.d / f'{name}.wav')[:, 0])
            self.assertAlmostEqual(float(M.db(np.sqrt(np.mean(env[env > env.max() / 30] ** 2)))), -20, delta=0.5)

    def test_scaled_only_down(self):
        M.sounds(self.d)
        for less, want in ((6, -6), (0, 0), (-6, 0)):
            M.scaled(self.d / 'music.wav', self.d / 'b.wav', less)
            a, b = (np.std(A.read_wav(self.d / n)) for n in ('music.wav', 'b.wav'))
            self.assertAlmostEqual(float(M.db(b / a)), want, delta=0.02)


class Tones(Case):
    def test_known_level_and_distortion(self):
        for level, second in ((-20, 0.01), (-26, 0.03), (-14, 0.003)):
            now = self.tones(level=level, second=second)
            for r in now['tones']:
                self.assertAlmostEqual(r['level'], level + r['sent'], delta=0.1)
                self.assertAlmostEqual(r['thd'], float(M.db(second)), delta=1.0)

    def test_verdicts(self):
        self.assertEqual(M.judge_tones(self.tones(second=0.01))[0], 'OK')
        verdict, why, _ = M.judge_tones(self.tones(second=0.05))        # 5 % is too much at 997 Hz, not at 600 Hz
        self.assertEqual(verdict, 'OVER')
        self.assertEqual(M.suspects(why), {f'997 Hz at {x} dBFS' for x in (-15, -9, -6, -3)})
        self.assertTrue(all('997' in x for x in why), why)
        self.assertTrue(any('600' in x for x in M.judge_tones(self.tones(second=0.15))[1]))
        self.assertEqual(M.judge_tones(self.tones(level=-140))[:2], ('STOP', ['the recording holds no tone: silence']))
        self.assertEqual(M.judge_tones(self.tones(floor=-38, level=-30))[0], 'UNCLEAR')
        self.assertEqual(M.judge_tones(self.tones(level=5))[0], 'UNCLEAR')     # overloaded microphone

    def test_compression_is_a_note(self):
        verdict, _, notes = M.judge_tones(self.tones(second=0.01, short=1.5))
        self.assertEqual(verdict, 'OK')
        self.assertIn('997 Hz at -3 dBFS is 1.5 dB too weak', notes)

    def test_against_todays_way(self):
        base = self.tones(second=0.004)
        self.assertEqual(M.judge_tones(self.tones(second=0.005, level=-24), base)[0], 'OK')      # quieter is not a fault
        self.assertIn("above today's way", M.judge_tones(self.tones(second=0.025), base)[1][0])
        self.assertIn('rattle', ' '.join(M.judge_tones(self.tones(second=0.004, extra=0.02), base)[1]))

    def test_much_louder_than_todays_way(self):
        base = self.tones(second=0.004, level=-24)
        for more, want in ((15, 'STOP'), (6.5, 'STOP'), (5.5, 'OK'), (-15, 'OK')):
            verdict, why, _ = M.judge_tones(self.tones(second=0.004, level=-24 + more), base)
            self.assertEqual(verdict, want, (more, why))
            if want == 'STOP':
                self.assertRegex(why[0], "dB louder than today's way, limit 6")
        self.assertEqual(M.judge_tones(self.tones(level=5), base)[0], 'STOP')           # so loud that the microphone overloads
        self.assertEqual(M.judge_tones(self.tones(second=0.004, level=-24), base)[0], 'OK')

    def test_a_knock_in_the_room(self):
        """0.15 s of noise at -45 dBFS during one tone: over a limit, but another tone the next time"""
        base, over = self.tones(second=0.004), []
        for tone in (3, 5):
            x = tone_file(second=0.004)
            at = round((0.9 + M.LEAD + A.tone_starts()[tone] + 0.1) * RATE)
            x[at:at + 7200] += 10 ** (-45 / 20) * rng.standard_normal(7200)
            verdict, why, _ = M.judge_tones(M.tones(self.file(x)), base)
            self.assertEqual(verdict, 'OVER', why)
            over.append(M.suspects(why))
        self.assertEqual(over, [{'997 Hz at -3 dBFS'}, {'600 Hz at -6 dBFS'}])

    def test_difference(self):
        d = M.difference(self.tones(level=-24), self.tones(level=-21.5))
        self.assertTrue(all(abs(x - 2.5) < 0.1 for x in d), d)

    def test_click(self):
        clean, bad = self.tones(second=0.01), self.tones(second=0.01, click=0.05)
        self.assertLess(clean['click'], M.CLICK)
        self.assertGreater(bad['click'], M.CLICK)
        self.assertGreater(bad['click_room'], 12)

    def test_noise(self):
        y = room(M.pad(A.noise_signal() * 0.1, M.NOISE_LEAD, M.NOISE_TAIL))
        now = M.noise(self.file(y))
        self.assertAlmostEqual(float(np.mean(now['gain'])), -20, delta=0.2)
        self.assertEqual(A.judge_noise(now)[0], 'OK')


class Firmware(unittest.TestCase):
    @staticmethod
    def rows(before, during, after, step=0.6):
        rows = []
        for i in range(27):
            t = i * step + 1.8
            rows.append({'t': t, 'temp': before if t < 4 else during if t < 8.5 else after, 'exc': 0.01 if t < 4 else 0.09, 'beat': i, 'hot': 30})
        return rows

    def test_phases(self):
        p = M.phases(self.rows(25, 27.5, 25.6))
        self.assertEqual((round(p['before'], 3), round(p['during'], 3), round(p['after'], 3), p['exc']), (25, 27.5, 25.6, (0.01, 0.09)))
        self.assertIsNone(M.phases([]))
        silent = M.phases([dict(r, temp=r['temp'] if 4 < r['t'] < 8.5 else None) for r in self.rows(25, 27.5, 25.6)])       # readable only with a signal
        self.assertEqual((silent['before'], silent['during'], silent['after']), (None, 27.5, None))
        self.assertIsNone(M.phases([dict(r, temp=None) for r in self.rows(1, 1, 1)]))

    def test_shift_from_the_physics(self):
        """A coil of copper at 31 C, read by a firmware that was told CAL_R at 28 C"""
        a, true, low = M.ALPHA, 9929, 9730
        r = true * (1 + a * (31 - 20)) / (1 + a * (28 - 20))
        told = lambda cal: 20 + (r / cal * (1 + a * 8) - 1) / a
        self.assertAlmostEqual(told(true), 31, places=6)
        self.assertAlmostEqual(M.expected_shift(true, low, 31), told(low) - told(true), places=6)
        self.assertAlmostEqual(M.expected_shift(true, low, 31), 5.4, delta=0.1)
        self.assertEqual(M.judge_shift(31, told(low), 31.2, true, low)[0], 'PASS')
        self.assertEqual(M.judge_shift(31, 31.1, 31.2, true, low)[0], 'NOT SHOWN')         # no reaction
        self.assertEqual(M.judge_shift(31, 26, 31, true, low)[0], 'NOT SHOWN')             # the other way round
        self.assertEqual(M.judge_shift(31, 38, 36, true, low)[0], 'NOT SHOWN')             # it only warmed up


class Microphone(Case):
    def voice(self, speech, floor, close=None):
        t = np.arange(8 * RATE) / RATE
        words = (np.sin(2 * np.pi * 0.7 * t) > 0) * np.sin(2 * np.pi * 220 * t) * 10 ** (speech / 20) * np.sqrt(2)
        return self.file(words + 10 ** (floor / 20) * rng.standard_normal(len(t)))

    def test_levels(self):
        a, b = M.voice(self.voice(-48, -74)), M.voice(self.voice(-36, -62))
        for now, speech, floor in ((a, -48, -74), (b, -36, -62)):
            self.assertAlmostEqual(now['speech'], speech, delta=0.3)
            self.assertAlmostEqual(now['room'], floor, delta=0.5)
            self.assertEqual(now['clipped'], 0)
        self.assertAlmostEqual(b['speech'] - a['speech'], 12, delta=0.1)

    def test_clipping_is_counted(self):
        x = np.zeros(4 * RATE)
        x[RATE:RATE + 1000] = np.sin(np.arange(1000) / 20)
        self.assertEqual(M.voice(self.file(np.clip(x, -0.9, 0.9)))['clipped'], 0)
        x[2 * RATE:2 * RATE + 37] = 1.5             # cut by the converter
        x[2 * RATE + 100:2 * RATE + 105] = -1.5
        self.assertEqual(M.voice(self.file(np.where(np.abs(x) > 1.2, x, x * 0.9)))['clipped'], 42)

    def test_the_beginning_is_left_out(self):
        x = np.zeros(4 * RATE)
        x[:RATE] = 1.0
        now = M.voice(self.file(x + 1e-3 * rng.standard_normal(len(x))), begin=1.1)
        self.assertEqual(now['clipped'], 0)
        self.assertLess(now['peak'], -40)
        with self.assertRaises(ValueError):
            M.voice(self.d / 'a.wav', begin=3.5)


if __name__ == '__main__':
    unittest.main()
