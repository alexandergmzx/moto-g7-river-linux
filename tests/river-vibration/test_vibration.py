#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Host tests for the riverX10 vibration scripts, against a simulated phone. No hardware, no sound.

Usage: python3 tests/river-vibration/test_vibration.py
The motor is a resonator with the decay seen in a recording of the real one (about 50 ms); the
microphone adds noise at the level seen there. --predict prints what the model expects.
"""
import contextlib
import io
import json
import re
import shutil
import signal
import struct
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import analyse_vibration as analyse     # noqa: E402
import river_vibration_phone as phone   # noqa: E402

WAV_RATE = 8000                         # the analyser takes any multiple of 1 kHz
VOLT = {0: (1, 6.25), 1: (8, 8.0), 2: (11, 8.75)}


class Clock:
    def __init__(self):
        self.now = 1000.0

    def sleep(self, seconds):
        self.now += max(0.0, seconds)


class FakePhone:
    """The motor, the chip's registers, the sound server and the kernel log."""

    def __init__(self, tau=0.050, detune=2.0, boost=True, gain=True, hold=1.0, noise=1.0, drift=0.0, seed=1, ff=0xFFFF):
        self.tau, self.detune, self.boost, self.gain, self.hold = tau, detune, boost, gain, hold
        self.noise, self.drift, self.ff = noise, drift, ff        # ff: force-feedback gain of the input device
        self.random = np.random.default_rng(seed)
        self.clock, self.drive, self.events = Clock(), 0, []
        self.log, self.voltage, self.temp = ['[    1.0] boot'], 4000000, 270
        self.sysst, self.peak_code, self.fail, self.settings = 0, 5, None, 0
        self.profile, self.sink, self.volume, self.mute = 'HiFi (Mic, Speaker)', 'SPK', ['52429', '52429'], False
        self.closed = 0

    # --- sound server and commands --------------------------------------------------------
    def run(self, *cmd, timeout=30):
        if 'pactl' in cmd:
            a = cmd[cmd.index('pactl') + 1:]
            if a == ('list', 'cards'):
                names = [f'HiFi ({x}, {y})' for x, y in (('Headphones', 'Mic'), ('Headphones', 'Mic3'), ('Headphones', 'Mic2'), ('Mic', 'Speaker'))]
                return 0, ('Card #0\n\tName: bluez_card.x\n\tActive Profile: a2dp\nCard #1\n\tName: ' + phone.CARD + '\n\tProfiles:\n'
                           + ''.join(f'\t\t{n}: text (sinks: 1)\n' for n in names) + f'\tActive Profile: {self.profile}\n')
            if a[0] == 'set-card-profile':
                self.profile, self.sink = a[2], 'SPK' if 'Speaker' in a[2] else 'HP'
            if a[0] == 'get-default-sink':
                return 0, self.sink
            if a[0] == 'get-sink-volume':
                return 0, f'Volume: front-left: {self.volume[0]} /  80% / -5.8 dB,   front-right: {self.volume[1]} /  80% / -5.8 dB'
            if a[0] == 'get-sink-mute':
                return 0, f"Mute: {'yes' if self.mute else 'no'}"
            if a == ('list', 'short', 'sources'):
                return 0, '1\tHP.monitor\tm\n2\talsa_input.platform-sound.HiFi__Mic__source\tm\ts16le'
            return 0, ''
        if cmd[0] == 'dmesg':
            return 0, '\n'.join(self.log)
        if cmd[0] == 'chown':
            return 0, ''
        raise AssertionError(cmd)

    def number(self, path):
        return {'voltage_now': self.voltage, 'current_now': -100000, 'temp': self.temp}[path.rsplit('/', 1)[1]]

    def set_drive(self, value):
        self.drive = value
        if value == 2 and self.fail:
            action, self.fail = self.fail, None
            if action == 'fault':
                self.sysst = 0x04
            if action == 'kernel':
                self.log.append('[ 99.0] aw8695 0-005b: Fault during a kick (SYSST 0x04), plain starts from now on')
            if action == 'hot':
                self.temp = 430
            if action == 'signal':
                raise phone.Stop('interrupted')

    # --- motor ------------------------------------------------------------------------------
    def status(self):
        on, drive, magnitude = self.events[-1][1:] if self.events else (0, 0, 0)
        kick = bool(on and drive and self.clock.now - self.events[-1][0] < 0.1)
        code = VOLT[drive][0] if kick else 1
        top = 32 if kick else 14
        return {'sysst': self.sysst, 'fault': 0, 'bstcfg': code << 3 | self.peak_code, 'gain': -(-magnitude * top // 65535)}

    def motor(self):
        fake = self

        class Motor(phone.Motor):
            def __init__(self):     # pylint: disable=super-init-not-called
                self.fd = None

            def effect(self, ms, magnitude):
                return magnitude

            def event(self, effect, value):
                fake.events.append((fake.clock.now, value, fake.drive, effect * fake.ff // 0xFFFF))

            def close(self):
                fake.closed += 1
        return Motor

    def level(self, since, drive, magnitude):
        """Motor voltage amplitude `since` seconds after the start, as the driver plays it."""
        volt = VOLT[drive if self.boost else 0][1]
        if drive and since < 0.1:
            return volt * -(-0x20 * magnitude // 65535) / 128 * (1 if since < 0.0123 else self.hold * 39 / 127)
        gain = -(-0x0e * magnitude // 65535) if self.gain else 0x0e
        return 6.25 * gain / 128 * (self.hold if drive else 1)

    def recording(self, began, seconds):
        """What the microphone hears from `began` on, with 0.35 s of recording delay."""
        step, n = 0.001, int(seconds * 1000)
        t = began + 0.35 + np.arange(n) * step
        volts, edges = np.zeros(n), [e for e in self.events] + [(1e12, 0, 0, 0)]
        for (a, on, drive, magnitude), (b, *_) in zip(edges, edges[1:]):
            if on:
                i = np.nonzero((t >= a + 0.004) & (t < b + 0.004))[0]
                volts[i] = [self.level(x - a - 0.004, drive, magnitude) for x in t[i]]
        decay, state, out = np.exp(-step / self.tau + 2j * np.pi * self.detune * step), 0j, np.zeros(n, complex)
        for k, v in enumerate(volts):
            state = decay * state + (1 - abs(decay)) * v
            out[k] = state
        m = int(seconds * WAV_RATE)
        at = np.arange(m) / WAV_RATE
        env = np.interp(at, np.arange(n) * step, out.real) + 1j * np.interp(at, np.arange(n) * step, out.imag)
        fade = 10 ** (self.drift * at / seconds / 20)
        sound = 0.0126 / 0.684 * fade * (env * np.exp(2j * np.pi * analyse.FREQ * at)).real
        sound += self.random.normal(0, 0.0012 * self.noise, m)
        return np.clip(sound * 32767, -32768, 32767).astype('<i2')

    def microphones(self):
        fake = self

        class Microphones(phone.Microphones):
            def start(self, path, seconds, source):
                assert source.startswith('alsa_input.platform-sound.')
                self.take = path, seconds, fake.clock.now
                fake.clock.sleep(0.8)
                return self.take[2]

            def finish(self, seconds):
                path, length, began = self.take
                end = began + length + 0.4
                assert fake.clock.now < began + length, 'the recording ended before the last pulse'
                fake.clock.now = end
                data = np.repeat(fake.recording(began, length)[:, None], 2, axis=1)
                with wave.open(str(path), 'wb') as w:
                    w.setnchannels(2)
                    w.setsampwidth(2)
                    w.setframerate(WAV_RATE)
                    w.writeframes(data.tobytes())
        return Microphones

    def go(self, folder):
        with contextlib.redirect_stdout(io.StringIO()), \
             mock.patch.multiple(phone, run=self.run, number=self.number, set_drive=self.set_drive, drive_status=self.status,
                                 boottime=lambda: self.clock.now, preflight=lambda: None, ignore_signals=lambda: None,
                                 Motor=self.motor(), Microphones=self.microphones(), TAPS=4, LONGS=2), \
             mock.patch.object(phone.time, 'sleep', self.clock.sleep):
            code = phone.cmd_run(Path(folder))
        return code, [json.loads(x) for x in Path(folder, 'vibration.jsonl').read_text().splitlines()]


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)

    def verdict(self, edit=None, **kwargs):
        fake = FakePhone(**kwargs)
        _, records = fake.go(self.dir / 'run')
        if edit:
            edit(records)
        return analyse.judge(records, self.dir / 'run')


class PhoneScript(Base):
    def test_full_run_restores(self):
        p = FakePhone()
        code, records = p.go(self.dir / 'run')
        self.assertEqual(code, 0)
        self.assertEqual((p.drive, p.closed, p.profile, p.sink), (0, 1, 'HiFi (Mic, Speaker)', 'SPK'))
        self.assertEqual(records[-1], {'kind': 'restored', 'problems': []})
        self.assertEqual([r['mic'] for r in records if r['kind'] == 'take'], list(phone.TAKES))

    def test_reference_comes_first(self):
        p = FakePhone()
        _, records = p.go(self.dir / 'run')
        self.assertEqual([r['kind'] for r in records[:6]], ['start', 'reference'] + ['reference-pulse'] * 3 + ['take'])
        self.assertEqual((records[1]['mic'], records[1]['file']), ('Mic', 'reference.wav'))
        self.assertTrue((self.dir / 'run/wav/reference.wav').exists())
        first = p.events[:6]
        self.assertEqual([r['start'] for r in records[2:5]], [e[0] for e in first[::2]])
        self.assertEqual({(drive, magnitude) for _, _, drive, magnitude in first}, {(0, phone.FULL)})
        for (a, *_), (b, *_) in zip(first[::2], first[1::2]):
            self.assertAlmostEqual(b - a, 0.25, places=3)
        self.assertEqual(p.events[6][2], 1)     # the first kick comes after it

    def test_no_microphone_supply_plays_nothing(self):
        p = FakePhone()
        p.log.append('[   12.7] cs47l35-codec cs47l35-codec: supply MICVDD not found, using dummy regulator')
        code, records = p.go(self.dir / 'run')
        self.assertEqual((code, p.events), (3, []))
        self.assertEqual([r['kind'] for r in records], ['start', 'stop', 'restored'])
        self.assertIn('MICVDD', analyse.judge(records, self.dir / 'run')[1])

    def test_other_dummy_supplies_are_fine(self):
        p = FakePhone()
        p.log.append('[   12.1] cs35l41 0-0040: supply VA not found, using dummy regulator')
        self.assertEqual(p.go(self.dir / 'run')[0], 0)

    def test_pulses_are_short_with_rests(self):
        p = FakePhone()
        p.go(self.dir / 'run')
        for (a, on, *_), (b, off, *_), (c, *_) in zip(p.events[::2], p.events[1::2], p.events[2::2]):
            self.assertEqual((on, off), (1, 0))
            self.assertLessEqual(b - a, 0.26)
            self.assertGreater(c - b, 4 * (b - a))
            self.assertGreater(c - b, 1.0)

    def test_stops_and_restores(self):
        for n, action in enumerate(('fault', 'kernel', 'hot', 'signal')):
            with self.subTest(action):
                p = FakePhone()
                p.fail = action
                code, records = p.go(self.dir / str(n))
                self.assertEqual(code, 3)
                self.assertEqual([r['kind'] for r in records[-2:]], ['stop', 'restored'])
                self.assertEqual((p.drive, p.closed, p.profile), (0, 1, 'HiFi (Mic, Speaker)'))
                self.assertEqual(analyse.judge(records, self.dir / str(n))[0], 1)

    def test_low_battery_plays_nothing(self):
        p = FakePhone()
        p.voltage = 3600000
        self.assertEqual(p.go(self.dir / 'run')[0], 3)
        self.assertEqual(p.events, [])

    def test_unrestored_sound_is_reported(self):
        p = FakePhone()
        real = p.run

        def run(*cmd, timeout=30):
            if 'set-card-profile' in cmd and 'HiFi (Mic, Speaker)' in cmd:
                return 1, 'Failure'
            return real(*cmd)
        p.run = run
        code, records = p.go(self.dir / 'run')
        self.assertEqual(code, 3)
        self.assertTrue(records[-1]['problems'])

    def test_settings_are_stock_at_most(self):
        source = HERE.parents[1] / 'build/riverX10/linux/drivers/input/misc/aw8695.c'
        self.assertTrue(all(d in (0, 1, 2) and m <= 0xFFFF for _, d, m in phone.SETTINGS))
        self.assertEqual([n for n, *_ in phone.SETTINGS], list(analyse.NAMES))
        if source.exists():     # the kernel worktree is not part of the repository
            text = source.read_text()
            self.assertIn('param_set_uint_minmax(val, kp, 0, 2)', text)
            shown = re.search(r'static ssize_t drive_status_show.*?\};', text, re.S)[0]
            self.assertNotIn('ID_REG', shown)
            self.assertNotIn('SYSINT_REG', shown)

    def test_forbidden_paths(self):
        code = (HERE / 'river_vibration_phone.py').read_text().split('"""', 2)[2]
        for word in ('regmap', 'gpio', 'pinctrl', 'i2cget', 'i2cset', 'i2cdetect', 'rmmod', 'modprobe', '/dev/i2c', 'debug'):
            self.assertNotIn(word, code)

    def test_effect_structure(self):
        sent, written = [], []

        def ioctl(_fd, request, data, _mutate):
            sent.append((request, bytes(data)))
            struct.pack_into('<h', data, 2, 5)
        with tempfile.TemporaryDirectory() as d:
            Path(d, 'input3/event4').mkdir(parents=True)
            Path(d, 'input3/name').write_text('aw8691\n')
            with mock.patch.object(phone.glob, 'glob', lambda p: [f'{d}/input3/name']), \
                 mock.patch.object(phone.os, 'open', lambda p, f: written.append(p) or 9), \
                 mock.patch.object(phone.os, 'write', lambda fd, b: written.append(b)), \
                 mock.patch.object(phone.fcntl, 'ioctl', ioctl):
                m = phone.Motor()
                self.assertEqual((m.effect(40, 0x8000), m.effect(40, 0x8000)), (5, 5))
                m.event(5, 1)
        self.assertEqual(len(sent), 1)
        self.assertEqual(struct.unpack_from('<H', sent[0][1], 0)[0], 0x50)
        self.assertEqual(struct.unpack_from('<H', sent[0][1], 10)[0], 60)
        self.assertEqual(struct.unpack_from('<H', sent[0][1], 16)[0], 0x8000)
        self.assertEqual(written, ['/dev/input/event4', struct.pack('<qqHHi', 0, 0, 0x15, 5, 1)])

    def test_status_file(self):
        with tempfile.NamedTemporaryFile('w') as f:
            f.write('drive=2 playing=1 kicking=1 boosted=1 fault=0 sysst=0x00 bstcfg=0x5d gain=0x20\n')
            f.flush()
            with mock.patch.object(phone.glob, 'glob', lambda p: [f.name]):
                s = phone.drive_status()
        self.assertEqual((s['bstcfg'], s['gain'], s['drive']), (0x5d, 0x20, 2))
        phone.check_status(s)
        for bad in ({'sysst': 2}, {'sysst': 4}, {'fault': 1}):
            with self.assertRaises(phone.Stop):
                phone.check_status({**s, **bad})

    def test_feel(self):
        for order in ('02', '20'):
            p, drives = FakePhone(), []
            with mock.patch.multiple(phone, run=p.run, number=p.number, drive_status=p.status, boottime=lambda: p.clock.now,
                                     set_drive=lambda v: (drives.append(v), p.set_drive(v)), preflight=lambda: None,
                                     ignore_signals=lambda: None, Motor=p.motor()), \
                 mock.patch.object(phone.time, 'sleep', p.clock.sleep):
                self.assertEqual(phone.cmd_feel(order), 0)
            self.assertEqual(drives, [int(order[0]), int(order[1]), 0])
            self.assertEqual([e[2] for e in p.events if e[1]], [int(order[0])] * 3 + [int(order[1])] * 3)
            self.assertLess(p.events[-1][0] - p.events[0][0], 4)

    def test_second_signal_is_ignored(self):
        old = [signal.getsignal(s) for s in phone.SIGNALS]
        try:
            phone.ignore_signals()
            signal.raise_signal(signal.SIGTERM)
        finally:
            for s, handler in zip(phone.SIGNALS, old):
                signal.signal(s, handler)


class Verdicts(Base):
    def test_stronger(self):
        code, text, notes, rows = self.verdict()
        self.assertEqual((code, text.split(':')[0], notes), (0, 'STRONGER START', []))
        for _, table, diff, snr in rows:
            self.assertGreater(snr, 25)
            self.assertAlmostEqual(table['today-1']['sustained'], -38, delta=1.5)
            self.assertAlmostEqual(diff['half']['sustained'], -5, delta=1)
            self.assertGreater(diff['kick-8V75']['start'], diff['kick-8V']['start'])

    def test_other_motors(self):
        for n, (tau, detune) in enumerate(((0.02, 0), (0.035, 5), (0.08, 3))):
            with self.subTest(tau=tau):
                self.setUp()
                self.assertEqual(self.verdict(tau=tau, detune=detune, seed=n)[0], 0)

    def test_boost_without_effect(self):
        """The voltage register does nothing and the gain is already limited: no change expected."""
        def flat(self, since, drive, magnitude):
            return 0.684
        with mock.patch.object(FakePhone, 'level', flat):
            code, text, notes, _ = self.verdict()
        self.assertEqual((code, text.split(':')[0]), (0, 'NO GAIN'))
        self.assertTrue(any('gain' in n for n in notes))

    def test_sustained_level_rises(self):
        self.assertIn('NOT AS DESIGNED', self.verdict(hold=1.6)[1])

    def test_phone_moved(self):
        self.assertIn("today's level moved", self.verdict(drift=8)[1])

    def test_too_noisy(self):
        """The reference is fine, the takes are not."""
        FakePhone().go(self.dir / 'quiet')
        _, records = FakePhone(noise=60).go(self.dir / 'run')
        shutil.copy(self.dir / 'quiet/wav/reference.wav', self.dir / 'run/wav/reference.wav')
        self.assertRegex(analyse.judge(records, self.dir / 'run')[1], r'take 1 .*above the noise')

    def test_reference_too_noisy(self):
        _, text, _, rows = self.verdict(noise=60)
        self.assertRegex(text, r'^INCONCLUSIVE: reference: .*above the noise')
        self.assertEqual(rows, [])

    def test_reference_missing(self):
        _, records = FakePhone().go(self.dir / 'run')
        old = [r for r in records if not r['kind'].startswith('reference')]
        self.assertIn('no reference', analyse.judge(old, self.dir / 'run')[1])
        (self.dir / 'run/wav/reference.wav').unlink()
        self.assertTrue(analyse.judge(records, self.dir / 'run')[1].startswith('INCONCLUSIVE: reference:'))

    def test_common_force_feedback_gain(self):
        """As on 2026-12-19: 0xC000 gives 11, 6 and 25 instead of 14, 8 and 32."""
        fake = FakePhone(ff=0xC000)
        _, records = fake.go(self.dir / 'run')
        self.assertEqual({s['gain'] for r in records if r['kind'] == 'pulse' for s in r.get('status', [])}, {11, 6, 25})
        code, text, notes, _ = analyse.judge(records, self.dir / 'run')
        self.assertEqual((code, text.split(':')[0], len(notes)), (0, 'STRONGER START', 1))
        self.assertIn('one common force-feedback gain of 75.0% to', notes[0])

    def test_mixed_force_feedback_gains(self):
        def edit(records):
            for r in records:
                if r['kind'] == 'pulse' and r['take'] == 3 and r['name'] == 'today-2' and r.get('status'):
                    r['status'][1]['gain'] = 11
        code, text, _, rows = self.verdict(edit=edit)
        self.assertEqual((code, rows), (1, []))
        self.assertIn('no common force-feedback gain', text)
        self.assertIn('take 3 today-2 at 180 ms: gain 0x0b, 0x0e at full gain', text)

    def test_factor_range(self):
        low, high = analyse.common_factor([(0xFFFF, 14, 11), (0x8000, 14, 6), (0xFFFF, 32, 25)])
        self.assertTrue(low <= 0xC000 <= high)
        self.assertEqual(analyse.common_factor([(0xFFFF, 14, 14), (0x8000, 14, 8), (0xFFFF, 32, 32)])[1], 0xFFFF)
        self.assertIsNone(analyse.common_factor([(0xFFFF, 14, 14), (0xFFFF, 32, 25)]))

    def test_wrong_registers(self):
        def edit(records):
            for r in records:
                if r.get('name') == 'kick-8V75' and r.get('status'):
                    r['status'][0]['bstcfg'] = 0x0d
        self.assertIn('registers do not show', self.verdict(edit=edit)[1])

    def test_peak_current_code_is_noted(self):
        def edit(records):
            for r in records:
                for s in r.get('status', []) if r['kind'] == 'pulse' else []:
                    s['bstcfg'] = s['bstcfg'] & 0xf8 | 1
        code, _, notes, _ = self.verdict(edit=edit)
        self.assertEqual((code, len(notes)), (0, 1))

    def test_missing_recording(self):
        FakePhone().go(self.dir / 'run')
        (self.dir / 'run/wav/take3.wav').unlink()
        records = [json.loads(x) for x in (self.dir / 'run/vibration.jsonl').read_text().splitlines()]
        self.assertEqual(analyse.judge(records, self.dir / 'run')[0], 1)

    def test_command_line(self):
        FakePhone().go(self.dir / 'run')
        out = io.StringIO()
        with mock.patch.object(sys, 'argv', ['x', str(self.dir / 'run')]), contextlib.redirect_stdout(out):
            self.assertEqual(analyse.main(), 0)
        self.assertIn('VERDICT: STRONGER START', out.getvalue())
        with mock.patch.object(sys, 'argv', ['x', '/nonexistent']), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(analyse.main(), 2)


def predict():
    for tau in (0.03, 0.05, 0.07):
        with tempfile.TemporaryDirectory() as d:
            records = FakePhone(tau=tau).go(Path(d) / 'run')[1]
            *_, rows = analyse.judge(records, Path(d) / 'run')
        for name in ('half', 'kick-8V', 'kick-8V75'):
            print(f'decay {tau * 1000:.0f} ms', name, {k: round(float(np.median([r[2][name][k] for r in rows])), 1) for k in ('start', 'peak', 'sustained')})


if __name__ == '__main__':
    if sys.argv[1:] == ['--predict']:
        predict()
    else:
        unittest.main()
