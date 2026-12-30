#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Host tests for the riverX11 speaker scripts, against a simulated phone, speaker and room.
No hardware, no sound. Usage: python3 tests/river-speaker/test_speaker.py"""
import contextlib
import io
import json
import re
import shutil
import os
import signal
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import analyse_speaker as analyse       # noqa: E402
import river_speaker_phone as phone     # noqa: E402
import sitting_speaker as sitting       # noqa: E402

REAL_EXISTS = os.path.exists      # before a test replaces it; Path.exists() calls it since Python 3.14
RATE = analyse.RATE
CONTROL_MAX = {'SPK Analog PCM Volume': 20, 'SPK Digital PCM Volume': 913, 'HPOUT1 Digital Volume': 191,
               'Speaker Digital Volume': 191}


class Speaker:
    """What the top microphone hears: 2nd and 3rd harmonics that grow with the level, as in the
    self-test of 2026-12-12 (about -37 dB at -3 dBFS and the default cap), and faults on request."""

    def __init__(self, third=0.0, rattle_from=99, clip_from=99, compress_from=99, fade_from=99, noise=4e-6, delay=0.83, moved=None, seed=1):
        self.third, self.rattle_from, self.clip_from = third, rattle_from, clip_from
        self.compress_from, self.fade_from = compress_from, fade_from
        self.noise, self.delay, self.moved = noise, delay, moved or {}
        self.random = np.random.default_rng(seed)

    def hear(self, played, cap, seconds):
        x = played * 10 ** ((cap - 8) / 20)         # 1 = full scale at the default cap
        y = x + 0.02 * x ** 2 + (0.01 + self.third) * x ** 3
        if cap >= self.clip_from:
            top = 0.6 * np.abs(x).max()
            y = np.clip(y, -top, top)
        if cap >= self.compress_from:
            top = np.abs(x).max()
            y = y * (1 - 0.35 * (analyse.band(np.abs(x), 0, 30) / top).clip(0, 1))
        if cap >= self.fade_from:
            y = y * 10 ** (-np.linspace(0, 2.5, len(y)) / 20)
        if cap >= self.rattle_from:                 # something loose hits at every cone peak
            hits = (x > 0.8 * np.abs(x).max()) * self.random.normal(0, 0.05 * np.abs(x).max(), len(x))
            y = y + analyse.band(hits, 4000, 12000)
        out = self.random.normal(0, self.noise, round(seconds * RATE))
        at = round(self.delay * RATE)
        part = y[:len(out) - at]
        gain = 0.0098 * 10 ** ((self.moved.get(cap, 0)) / 20)       # -55 dBFS, 12 dB of PGA
        out[at:at + len(part)] += gain * part
        return out


class FakePhone:
    """Mixer, sound card module, kernel log and clock."""

    def __init__(self, folder, speaker=None):
        self.work, self.speaker = folder / 'phone', speaker or Speaker()
        self.work.mkdir()
        self.now, self.voltage, self.temp, self.board = 1000.0, 4000000, 270, 30000
        self.log, self.fired, self.mounts = ['[    1.0] boot', '[ 2.0] x speaker caps: digital 817, analog 8, AIF1TX inputs 32; DSP preloader cut'], 0, ''
        self.cap, self.unlocked, self.loaded = 8, False, True
        self.values, self.heard, self.on, self.loads = {}, [], None, []
        self.pulse, self.fault, self.hooks = True, None, {}
        self.accept_all = False

    def top(self, name):
        if name == 'SPK Analog PCM Volume':
            return self.cap
        return phone.OTHER_CAPS.get(name, 1)

    def run(self, *cmd, timeout=30):
        if cmd[0] == 'amixer':
            name = cmd[-1 if 'cget' in cmd else -2][5:]
            if not self.loaded:
                return 1, 'no card'
            if 'cset' in cmd:
                value = cmd[-1]
                if re.fullmatch(r'\d+', value) and name in phone.OTHER_CAPS or name == 'SPK Analog PCM Volume':
                    value = str(min(int(value), self.top(name)))
                self.values[name] = value
                return 0, ''
            value = self.values.get(name, '0')
            if not re.fullmatch(r'[\d,]+', value):
                return 0, f"; type=ENUMERATED\n  ; Item #0 'None'\n  ; Item #7 '{value}'\n  : values={'0' if value == 'None' else '7'}"
            return 0, f'  ; type=INTEGER,access=rw---R--,values=1,min=0,max={self.top(name)},step=0\n  : values={value}'
        if cmd[0] == 'dmesg':
            return 0, '\n'.join(self.log)
        if cmd[0] == 'rmmod':
            self.loaded = False
            return 0, ''
        if cmd[0] == 'modprobe':
            options = dict(x.split('=') for x in cmd[2:])
            cap, unlocked = int(options.get('spk_ana_cap', 8)), options.get('spk_unprotected') == '1'
            if self.accept_all or (8 <= cap <= 17 and (cap == 8 or unlocked)):
                self.cap, self.unlocked, self.loaded = cap, unlocked, True
                self.loads.append(cap)
                self.log.append(f'[ {self.now}] river-madera-snd sound: speaker caps: digital 817, analog {cap}, AIF1TX inputs 32; DSP preloader cut')
            return 0, ''
        if cmd[0] == 'aplay':
            self.play(cmd[-1])
            return 0, ''
        if cmd[0] == 'pkill':
            self.pulse = False
        if cmd[0] == 'mount':
            self.mounts = 'x /usr/bin/pulseaudio ext4 ro 0 0'
        if 'is-active' in cmd:
            return 3, ''
        return 0, ''

    def play(self, file):
        routed = self.values.get('AIF1TX1 Input 1') == 'LHPF1'
        cap = int(self.values['SPK Analog PCM Volume']) if routed else None
        self.heard.append((Path(file).stem, cap, self.now))
        self.on = (analyse.read_wav(file)[:, 0], cap if routed else -60)
        self.now += 6.0
        hook = self.hooks.pop(len(self.heard), None)
        if hook:
            hook(self)

    def popen(self, cmd, **_):
        fake, path, seconds = self, cmd[-1], int(cmd[-2])

        class Recorder:
            returncode = None

            def poll(self):
                return self.returncode

            def wait(self, timeout=None):
                self.returncode = 0
                analyse.write_wav(path, fake.speaker.hear(*fake.on, seconds))
                return 0

            def kill(self):
                self.returncode = -9
        return Recorder()

    def read(self, path, default=''):
        path = str(path)
        if path.endswith('state.json'):
            return Path(path).read_text() if Path(path).exists() else default
        if path == phone.PARAMS + '/spk_ana_cap':
            return str(self.cap)
        if path == phone.PARAMS + '/spk_unprotected':
            return 'Y' if self.unlocked else 'N'
        if path == '/proc/asound/cards':
            return phone.CARD if self.loaded else 'none'
        if path == '/proc/mounts':
            return self.mounts
        if path == '/proc/interrupts':
            return f' 81:    {self.fired}   0   0   msmgpio  63 Level     2-0040'
        if path.endswith('/type'):
            return 'quiet-thermal'
        if path.startswith(phone.QG):
            return str({'voltage_now': self.voltage, 'current_now': -100000, 'temp': self.temp}[path.rsplit('/', 1)[1]])
        if path.endswith('/temp'):
            return str(self.board)
        return default

    def exists(self, path):
        return self.loaded if path in (f'/sys/module/{phone.MODULE}', '/dev/snd/controlC0') else REAL_EXISTS(path)

    def sleep(self, seconds):
        self.now += max(0, seconds)

    def patches(self):
        stack = contextlib.ExitStack()
        stack.enter_context(mock.patch.multiple(
            phone, run=self.run, read=self.read, WORK=self.work, boottime=lambda: self.now, preflight=lambda: None,
            holders=lambda: ['pulseaudio'] if self.pulse else [], ignore_signals=lambda: None, end_running=lambda: None))
        stack.enter_context(mock.patch.object(phone.time, 'sleep', self.sleep))
        stack.enter_context(mock.patch.object(phone.subprocess, 'Popen', self.popen))
        stack.enter_context(mock.patch.object(phone.os.path, 'exists', self.exists))
        stack.enter_context(mock.patch.object(phone.glob, 'glob', lambda p: ['/sys/class/thermal/thermal_zone3']))
        return stack


class FakeLink:
    def __init__(self, fake):
        self.fake, self.lost_at = fake, None

    def call(self, *args):
        self.fake.now += 1
        if args[0] == self.lost_at:
            return None, {'stop': 'no answer from the phone'}
        args = [str(a).replace('/tmp/x11', str(self.fake.work)) for a in args]
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = phone.main(args)
        return code, json.loads(out.getvalue().splitlines()[-1][7:])

    def push(self, path, name):
        shutil.copy(path, self.fake.work / name)

    def fetch(self, name, path):
        shutil.copy(self.fake.work / name, path)


def agreeable(question):
    """A person who types the step's number and finds everything clean."""
    number = re.search(r'Type (\d+) to play', question)
    return number[1] if number else 'y'


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)
        (self.dir / 'run').mkdir()

    def sit(self, speaker=None, answer=agreeable, edit=None, rehearsal=False, lost_at=None):
        self.fake = FakePhone(self.dir, speaker)
        if edit:
            edit(self.fake)
        link = FakeLink(self.fake)
        link.lost_at = lost_at
        with self.fake.patches(), contextlib.redirect_stdout(io.StringIO()) as out:
            analyse.main(['tones', str(self.dir / 'run')])
            s = sitting.Sitting(link, self.dir / 'run', answer, lambda: self.fake.now, rehearsal)
            code, why = s.run()
            sitting.finish(s, why)
        self.text = out.getvalue()
        return s.clean, code, why

    def assert_quiet(self):
        self.assertEqual((self.fake.values['AIF1TX1 Input 1'], self.fake.values['SPK Analog PCM Volume'], self.fake.cap), ('None', '0', 8))

    def caps_heard(self):
        return [cap for kind, cap, _ in self.fake.heard]


class Sounds(Base):
    def test_files(self):
        burst, noise = analyse.burst_signal(), analyse.noise_signal()
        self.assertLessEqual(max(np.abs(burst).max(), np.abs(noise).max()), 10 ** (-3 / 20) + 1e-9)
        self.assertAlmostEqual(analyse.db(np.sqrt(np.mean(noise ** 2))), -15, delta=0.3)
        self.assertAlmostEqual(len(burst) / RATE, 6, delta=0.1)
        starts = analyse.tone_starts()
        self.assertGreater(min(np.diff(starts)) - analyse.TONE_S, 0.4)
        analyse.main(['tones', str(self.dir)])
        for name in ('burst', 'noise'):
            phone.check_file(self.dir / f'{name}.wav')

    def test_loud_or_long_file_is_refused(self):
        for x in (0.75 * np.sin(np.arange(RATE)), np.zeros(8 * RATE)):
            analyse.write_wav(self.dir / 'burst.wav', x)
            with self.assertRaises(phone.Refused):
                phone.check_file(self.dir / 'burst.wav')


class Analyser(Base):
    def bursts(self, speaker, caps):
        earlier, verdicts = {}, []
        for cap in caps:
            now = analyse.measure_burst(np.stack([speaker.hear(analyse.burst_signal(), cap, 8)] * 2, axis=1))
            verdicts.append(analyse.judge_burst(cap, now, earlier)[0])
            earlier[cap] = now
        return verdicts, earlier

    def test_levels_and_distortion_are_measured_right(self):
        x = np.zeros(8 * RATE)
        n = np.arange(round(0.4 * RATE))
        for (freq, level), start in zip(analyse.TONES, analyse.tone_starts()):
            a = round((start + 0.5) * RATE)
            x[a:a + len(n)] = 0.1 * 10 ** (level / 20) * sum(g * np.sin(2 * np.pi * k * freq * n / RATE) for k, g in ((1, 1), (2, 0.006), (3, 0.008)))
        now = analyse.measure_burst(np.stack([x + np.random.default_rng(2).normal(0, 1e-6, len(x))] * 2, axis=1))
        self.assertAlmostEqual(now['delay'], 0.5, delta=0.011)
        for r in now['tones']:
            self.assertAlmostEqual(r['level'], r['sent'] - 20, delta=0.1)
            self.assertAlmostEqual(r['thd'], -40, delta=0.2)

    def test_rattle_level_is_measured_right(self):
        rng = np.random.default_rng(3)
        x = np.zeros(8 * RATE)
        at = round(0.5 * RATE)
        burst = 0.1 * analyse.burst_signal()
        x[at:at + len(burst)] = burst
        buzz = analyse.band(rng.normal(0, 1, len(x)), 4000, 12000)
        a = round((analyse.tone_starts()[3] + 0.5) * RATE)      # the 997 Hz tone at -3 dBFS
        tone_rms = 0.1 * 10 ** (-3 / 20) / np.sqrt(2)
        x[a:a + round(0.4 * RATE)] += (tone_rms * 10 ** (-30 / 20) * buzz / buzz.std())[a:a + round(0.4 * RATE)]
        now = analyse.measure_burst(np.stack([x + rng.normal(0, 1e-6, len(x))] * 2, axis=1))
        self.assertAlmostEqual(now['tones'][3]['rattle'], -30, delta=1.0)
        self.assertLess(now['tones'][2]['rattle'], -50)

    def test_good_speaker(self):
        verdicts, seen = self.bursts(Speaker(), phone.STEPS)
        self.assertEqual(set(verdicts), {'OK'})
        self.assertLess(seen[8]['tones'][3]['thd'], -36)

    def test_faults(self):
        for name, at in (('rattle_from', 14), ('clip_from', 14), ('compress_from', 13)):
            with self.subTest(name):
                verdicts, _ = self.bursts(Speaker(**{name: at}), [c for c in phone.STEPS if c <= at])
                self.assertEqual(verdicts[-1], 'STOP')
                self.assertEqual(set(verdicts[:-1]), {'OK'})

    def test_slowly_growing_distortion_meets_the_limit(self):
        verdicts, seen = self.bursts(Speaker(third=0.03), phone.STEPS)
        first = verdicts.index('STOP')
        self.assertEqual(set(verdicts[:first]), {'OK'})
        self.assertGreater(phone.STEPS[first], 8)

    def test_loud_room_is_not_a_pass(self):
        verdicts, _ = self.bursts(Speaker(noise=4e-3), (8,))
        self.assertEqual(verdicts, ['UNCLEAR'])

    def test_moved_phone(self):
        verdicts, _ = self.bursts(Speaker(moved={10: -6}), (8, 10))
        self.assertEqual(verdicts, ['OK', 'UNCLEAR'])

    def test_wrong_gain(self):
        """The cap says 12 but the sound has the default's level."""
        quiet = Speaker(moved={12: -4})
        self.assertEqual(self.bursts(quiet, (8, 12))[0][-1], 'UNCLEAR')

    def test_delays(self):
        for delay in (0.6, 0.83, 1.4):
            self.assertEqual(self.bursts(Speaker(delay=delay), (8,))[0], ['OK'])

    def test_noise(self):
        for speaker, want in ((Speaker(), 'OK'), (Speaker(fade_from=8), 'STOP'), (Speaker(noise=2e-3), 'UNCLEAR')):
            x = speaker.hear(analyse.noise_signal(), 8, 6)
            self.assertEqual(analyse.judge_noise(analyse.measure_noise(np.stack([x, x], axis=1)))[0], want)

    def test_unusable_files(self):
        (self.dir / 'a.wav').write_bytes(b'RIFF')
        self.assertEqual(analyse.judge('burst', 8, self.dir / 'a.wav', {})[0], 'UNCLEAR')
        analyse.write_wav(self.dir / 'b.wav', np.zeros(3 * RATE))
        self.assertEqual(analyse.judge('burst', 8, self.dir / 'b.wav', {})[0], 'UNCLEAR')
        analyse.write_wav(self.dir / 'c.wav', np.zeros(8 * RATE))
        self.assertEqual(analyse.judge('burst', 8, self.dir / 'c.wav', {})[0], 'UNCLEAR')


class TheSitting(Base):
    def test_all_clean(self):
        clean, code, _ = self.sit()
        self.assertEqual((clean, code), (17, 0))
        self.assertEqual(self.caps_heard(), [c for c in phone.STEPS for _ in (1, 2)])
        self.assert_quiet()
        self.assertLess(self.fake.now - 1000, 15 * 60)
        ends = [(t + 6.0, kind) for kind, _, t in self.fake.heard]
        for (end, kind), (_, _, start) in zip(ends, self.fake.heard[1:]):
            self.assertGreaterEqual(start - end, phone.REST[kind] - 0.01)

    def test_rattle_heard_by_the_microphone(self):
        clean, code, why = self.sit(Speaker(rattle_from=14))
        self.assertEqual((clean, code), (13, 3))
        self.assertEqual(self.fake.heard[-1][:2], ('burst', 14))        # no noise after it
        self.assertIn('rattle', why)
        self.assert_quiet()

    def test_rattle_heard_by_the_person(self):
        for n, wrong in enumerate(('Were the beeps', 'Was the noise', 'Touch the phone')):
            with self.subTest(wrong):
                self.setUp()
                clean, code, _ = self.sit(answer=lambda q, w=wrong: 'n' if w in q and max(self.caps_heard()) == 12 else agreeable(q))
                self.assertEqual((clean, code, max(self.caps_heard())), (10, 3, 12))
                self.assertEqual(len(self.fake.heard), 5 if n == 0 else 6)
                self.assert_quiet()

    def test_nothing_louder_without_the_typed_number(self):
        for said in ('', 'y', '8', 'go'):
            with self.subTest(said):
                self.setUp()
                clean, code, _ = self.sit(answer=lambda q, s=said: s if 'Type 10 ' in q else agreeable(q))
                self.assertEqual((clean, code, max(self.caps_heard()), max(self.fake.loads)), (8, 0, 8, 8))

    def test_end_of_input_and_interrupt(self):
        for error in (sitting.Stopped('no more answers'), KeyboardInterrupt()):
            self.setUp()

            def answer(question, e=error):
                if 'Type 12 ' in question:
                    raise e
                return agreeable(question)
            clean, code, _ = self.sit(answer=answer)
            self.assertEqual((clean, code), (10, 3))
            self.assert_quiet()

    def test_stop_is_said_clearly_and_only_when_needed(self):
        for speaker, answer in ((Speaker(rattle_from=12), agreeable), (None, lambda q: 'n' if 'Touch the phone' in q else agreeable(q))):
            self.setUp()
            self.sit(speaker, answer)
            self.assertIn('STOP NOW. The test is over.', self.text)
            self.assertIn('The speaker is off.', self.text)
        self.setUp()
        self.sit(answer=lambda q: 's' if 'Type 10 ' in q else agreeable(q))
        self.assertNotIn('STOP NOW. The test is over.', self.text)
        self.assertIn('The speaker is off.', self.text)

    def test_every_sound_is_announced_with_the_way_to_stop(self):
        self.sit()
        self.assertEqual(self.text.count(sitting.CTRL_C), len(self.fake.heard))

    def test_more_interrupts_do_not_keep_the_speaker_on(self):
        asked, real = [], FakeLink.call

        def call(link, *args):
            if args[0] == 'quiet':
                signal.raise_signal(signal.SIGINT)
            return real(link, *args)

        def answer(question):
            asked.append(question)
            if 'Type 12 ' in question:
                raise KeyboardInterrupt
            return agreeable(question)
        with mock.patch.object(FakeLink, 'call', call):
            clean, code, _ = self.sit(answer=answer)
        self.assertEqual((clean, code), (10, 3))
        self.assertIn('Type 12 ', asked[-1])            # no more questions after Ctrl-C
        self.assert_quiet()
        self.assertIs(signal.getsignal(signal.SIGINT), signal.default_int_handler)

    def test_moved_phone_repeats_the_step_once(self):
        clean, code, why = self.sit(Speaker(moved={12: 7}))
        self.assertEqual((clean, code), (10, 3))
        self.assertEqual(self.caps_heard().count(12), 2)
        self.assertIn('twice', why)

    def test_stops_on_the_phone(self):
        def hot(f): f.board += 6000
        def amp(f): f.fired += 1
        def low(f): f.voltage = 3600000
        def warm(f): f.temp = 430
        def kernel(f): f.log.append('[ 9] cs35l41 2-0040: Over temperature warning')
        for action in (hot, amp, low, warm, kernel):
            with self.subTest(action.__name__):
                self.setUp()
                clean, code, _ = self.sit(edit=lambda f, a=action: f.hooks.update({5: a}))
                self.assertEqual((clean, code), (10, 3))
                self.assertLessEqual(len(self.fake.heard), 6)
                self.assert_quiet()

    def test_lost_phone(self):
        clean, code, why = self.sit(lost_at='quiet')
        self.assertEqual(code, 3)
        self.assertIn('not confirmed quiet', why)

    def test_time_is_over(self):
        def slow(question):
            self.fake.now += 60
            return agreeable(question)
        self.sit(answer=slow)
        last = max(t for *_, t in self.fake.heard)
        self.assertLess(last - 1000, sitting.LAST_START + 5 * 60)
        self.assertLess(max(self.caps_heard()), 17)

    def test_no_repeat_after_the_time(self):
        def slow(question):
            self.fake.now += 800 if 'Type 8 ' in question and not self.fake.heard else 0
            return agreeable(question)
        _, code, why = self.sit(Speaker(noise=4e-3), answer=slow)
        self.assertEqual((code, why, len(self.fake.heard)), (0, 'the time is over', 1))

    def test_rehearsal_stays_at_the_default(self):
        def nobody(_):
            raise AssertionError('asked')
        clean, code, _ = self.sit(answer=nobody, rehearsal=True)
        self.assertEqual((clean, code, set(self.caps_heard()), set(self.fake.loads)), (8, 0, {8}, {8}))

    def test_analyse_again(self):
        self.sit(Speaker(rattle_from=14))
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(analyse.main([str(self.dir / 'run')]), 1)
        self.assertIn('STOP', out.getvalue())


class PhoneScript(Base):
    def phone(self, *calls, edit=None):
        """Run commands in order; return the last (code, result)."""
        self.fake = getattr(self, 'fake', None) or FakePhone(self.dir)
        if edit:
            edit(self.fake)
        with self.fake.patches():
            analyse.main(['tones', str(self.fake.work)])
            for args in calls:
                last = FakeLink(self.fake).call(*args)
        return last

    def play(self, cap, kind='burst'):
        return ('play', cap, f'/tmp/x11/{kind}.wav', '/tmp/x11/out.wav')

    def test_louder_needs_a_fresh_matching_confirmation(self):
        self.assertEqual(self.phone(('prepare',), ('load', 10))[0], 1)
        self.assertEqual(self.phone(('confirm', 10), ('load', 12))[0], 1)
        self.assertEqual(self.phone(('confirm', 11))[0], 1)             # not a step
        self.assertEqual(self.phone(('confirm', 18))[0], 1)
        self.assertEqual(self.phone(('confirm', 10), ('load', 10), self.play(10))[0], 0)
        self.assertEqual(self.phone(self.play(10))[0], 1)               # once per confirmation
        self.assertEqual(self.phone(self.play(10, 'noise'))[0], 0)
        self.assertEqual(self.phone(('confirm', 10), edit=None)[0], 0)
        self.fake.now += 200
        self.assertEqual(self.phone(self.play(10))[0], 1)               # too old
        self.assertEqual([c for _, c, _ in self.fake.heard], [10, 10])
        self.assertEqual(self.phone(self.play(8))[0], 1)                # card is loaded with 10

    def test_nothing_before_prepare(self):
        for call in (('gates',), ('load', 8), self.play(8)):
            self.assertEqual(self.phone(call)[0], 1)
        self.assertEqual(self.fake.heard, [])

    def test_phone_is_kept_awake_past_the_reboot_timer(self):
        real, seen = FakePhone.run, []

        def run(fake, *cmd, **more):
            seen.append(cmd)
            return (3, '') if cmd[:2] == ('systemctl', 'is-active') else real(fake, *cmd, **more)
        with mock.patch.object(FakePhone, 'run', run):
            self.assertEqual(self.phone(('prepare',))[0], 0)
        started = [c for c in seen if c[0] == 'systemd-run']
        self.assertEqual(len(started), 2)
        self.assertIn('--what=sleep:idle', started[1])
        self.assertGreater(int(started[1][-1]), phone.REBOOT_S)

    def test_gates(self):
        code, result = self.phone(('prepare',), ('gates',))
        self.assertEqual((code, len(result['gates'])), (0, 8))
        self.assertEqual((self.fake.heard, self.fake.cap), ([], 8))
        self.assertEqual(self.fake.loads, [8, 17, 8])

    def test_gates_catch_a_kernel_that_accepts_everything(self):
        self.assertEqual(self.phone(('prepare',), ('gates',), edit=lambda f: setattr(f, 'accept_all', True))[0], 3)

    def test_another_cap_moved(self):
        self.phone(('prepare',))
        with mock.patch.object(self.fake, 'top', lambda n: 150 if n == 'HPOUT1 Digital Volume' else 8 if n == 'SPK Analog PCM Volume' else phone.OTHER_CAPS.get(n, 1)):
            code, result = self.phone(('load', 8))
        self.assertEqual(code, 3)
        self.assertIn('HPOUT1', result['stop'])

    def test_held_card(self):
        self.phone(('prepare',))
        code, result = self.phone(('load', 8), edit=lambda f: setattr(f, 'pulse', True))
        self.assertEqual(code, 3)
        self.assertIn('held', result['stop'])

    def test_quiet_from_a_raised_cap(self):
        self.phone(('prepare',), ('confirm', 12), ('load', 12))
        self.assertEqual(self.fake.cap, 12)
        self.assertEqual(self.phone(('quiet',))[0], 0)
        self.assertEqual(self.fake.cap, 8)

    def test_kernel_lines(self):
        fine = ['river-madera-snd sound: speaker analog cap raised from 8 to 10 without protection firmware',
                'Setting dangerous option spk_unprotected - tainting kernel', 'cpu hotplug ready', 'WARNING: at clk-rcg2.c:136']
        self.assertEqual(phone.kernel_faults(fine), [])
        bad = ['cs35l41 2-0040: Amp short error', 'cs35l41 2-0040: VBST Over Voltage error', 'cs35l41 2-0040: Over temperature warning',
               'cs35l41 2-0040: LBST error: powering off!', 'i2c_qup 78b7000.i2c: i2c timeout', 'WARNING: CPU: 0 at x', 'ASoC: error at x']
        self.assertEqual(len(phone.kernel_faults(bad)), len(bad))

    def test_forbidden_words(self):
        code = (HERE / 'river_speaker_phone.py').read_text().split('"""', 2)[2]
        for word in ('regmap', 'pinctrl', 'debugfs', '/sys/kernel/debug', 'i2cget', 'i2cset', 'i2cdetect', '/dev/i2c', '/dev/mmc', 'fastboot', '/etc/'):
            self.assertNotIn(word, code)

    def test_numbers_agree(self):
        self.assertEqual((phone.STEPS[0], phone.STEPS[-1]), (phone.DEFAULT, phone.HARD))
        self.assertTrue(all(0 < b - a <= 2 for a, b in zip(phone.STEPS, phone.STEPS[1:])))
        self.assertEqual(analyse.DEFAULT, phone.DEFAULT)
        self.assertGreaterEqual(phone.MAX_PEAK, 10 ** (analyse.PEAK / 20))


class RealProcess(Base):
    def test_quiet_stops_a_running_command(self):
        """The lock file names the running helper; only a real helper process is signalled."""
        with mock.patch.object(phone, 'WORK', self.dir), mock.patch.object(phone.os, 'kill') as kill:
            (self.dir / 'lock').write_text('1')
            phone.end_running()
            kill.assert_not_called()
            real = phone.read
            with mock.patch.object(phone, 'read', lambda p, d='': 'python3 river_speaker_phone.py' if 'cmdline' in str(p) else real(p, d)):
                phone.end_running()
            kill.assert_called_once_with(1, phone.signal.SIGTERM)


if __name__ == '__main__':
    unittest.main()
