#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""phone/sound17.py of build/riverX17-sound on the made-up phone of tests/river-x17/test_silent.py, with files, recordings and a warming coil.
Every command as its own start, as on the phone. A right phone passes; every single fault stops with the speaker path off.
Usage: python3 -I -B tests/river-x17-sound/test_phone.py"""
import hashlib
import importlib.util
import io
import json
import re
import shutil
import signal
import subprocess
import tempfile
import unittest
import wave
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


T = module('x17_silent', ROOT / 'tests/river-x17/test_silent.py')
KIT = ROOT / 'build/riverX17-sound'
T.LINUX = KIT / 'linux'
MORE = {'LHPF1 Mode': 'High-pass', 'LHPF1 Coefficients': '0xf0,0xc4', 'LHPF1 Input 1 Volume': '26', 'LHPF1 Input 2 Volume': '26', 'LHPF1 Input 2': 'SLIMRX2',
        'MultiMedia2 Mixer SLIMBUS_0_TX': 'on', 'IN HPF Cutoff Frequency': '40Hz', 'IN1L Analog Mux': 'A', 'IN1L HPF Switch': 'on', 'IN2L HPF Switch': 'off', 'IN2R HPF Switch': 'off',
        **{f'IN{n} Volume': '12' if n == '1L' else '0' for n in ('1L', '1R', '2L', '2R')}, **{f'IN{n} Digital Volume': '128' for n in ('1L', '1R', '2L', '2R')},
        'SLIMTX1 Input 1': 'IN1L', 'SLIMTX2 Input 1': 'IN1L', 'SLIMTX1 Input 1 Volume': '32', 'SLIMTX2 Input 1 Volume': '32', 'AIF1TX1 Input 1 Volume': '32',
        **{f'SPKOUT Input {i} Volume': '32' for i in (1, 2, 3, 4)}}
TOPS = {**{f'IN{n} Volume': 18 for n in ('1L', '1R', '2L', '2R')}, **{f'IN{n} Digital Volume': 128 for n in ('1L', '1R', '2L', '2R')}, **{f'SPKOUT Input {i} Volume': 32 for i in (1, 2, 3, 4)},
        'SLIMTX1 Input 1 Volume': 48, 'SLIMTX2 Input 1 Volume': 48}


class Player:
    """aplay or arecord: lives in the made-up time"""
    def __init__(self, phone, cmd, stderr=None):
        self.p, self.cmd, self.returncode, self.sound = phone, cmd, None, cmd[0] == 'aplay'
        with_file = cmd[-1]
        self.seconds = wave_seconds(with_file) if self.sound else float(cmd[cmd.index('-d') + 1])
        phone.plays.append((dict(phone.c), cmd))
        if self.sound and phone.is_('underrun'):
            stderr.write('underrun!!! (at least 12.345 ms long)\n' * 2)
        self.end = phone.now + self.seconds
        if self.sound:
            phone.start()
        else:
            phone.recording = True
            Path(with_file).write_bytes(b'x' * 100)

    def poll(self):
        if self.returncode is None and self.p.now >= self.end and not (self.sound and self.p.is_('player hangs')):
            self.done(1 if self.p.is_('player fails' if self.sound else 'recorder fails') else 0)
        return self.returncode

    def done(self, rc):
        self.returncode = rc
        if self.sound:
            self.p.stop()
        else:
            self.p.recording = False

    def wait(self, timeout=None):
        if self.poll() is None:
            self.p.now = max(self.p.now, self.end)
            if self.poll() is None:
                raise subprocess.TimeoutExpired(self.cmd[0], timeout)
        return self.returncode

    def kill(self):
        if self.returncode is None:
            self.done(-9)


def wave_seconds(path):
    with wave.open(str(path), 'rb') as w:
        return w.getnframes() / w.getframerate()


class Phone(T.Phone):
    recording, coil, irq = False, 31.0, 0

    def __init__(self, faults, tmp):
        super().__init__(faults, tmp)
        self.c.update(MORE)
        self.release = '7.1.3-riverX17b'
        self.zone = 30000

    def kernel(self, level, text, *args, dsp=''):
        """riverX17b says itself how long the speaker stays off"""
        if text.endswith(', speaker %s until the firmware is started again'):
            text, args = text.replace(' until the firmware is started again', ''), (*args[:-1], args[-1] + ' until the firmware is started again')
        super().kernel(level, text, *args, dsp=dsp)

    def value(self, name):
        if name in ('SLIMTX1 Input 1 Volume', 'SLIMTX2 Input 1 Volume') and self.recording and self.is_('profile'):
            return '32', 48
        n = name.split()[-1]
        if name.startswith('SPK DSP1 Protection') and self.booted and self.core and self.playing:
            r = self.cal['CAL_R'] or 1
            v = None
            if n == 'CSPL_TEMPERATURE':
                a = 0.00393
                t = 100 if self.is_('hot') else 20 + (0x26c9 * (1 + a * (self.coil - 20)) / r - 1) / a if 'deaf' not in self.faults else 23
                v = None if self.is_('no temperature') else round(t * 16384)
                if v is None:
                    return None
            if n in ('BDLOG_MAX_EXC', 'BDLOG_MAX_TEMP'):
                v = 0x3333
            if n == 'CAL_SET_STATUS':
                v = 3 if self.is_('calibration') or ('guards' in self.faults and r != 0x26c9) else 2
            if v is not None:
                return ','.join(f'0x{b:02x}' for b in v.to_bytes(4, 'big')), None
        got = super().value(name)
        return (got[0] if got else self.c[name], TOPS[name]) if name in TOPS and self.card else got

    def start(self):
        if self.c['SPK PCM Source'] == 'ASP' and self.option:
            self.playing = True
            self.starts += 1
            self.kernel('info', 'amp %s: 4c00=%x 2018=%x 4c54=%x 13004=%x, %s, %s', 'start', 8, 0x21, 0x21, 1, 'no firmware in the path', 'muted' if self.is_('asp muted') else 'not muted')
            return
        super().start()
        if self.is_('short'):
            self.say(self.amp + 'amp short error')
        if self.is_('irq'):
            self.irq += 1
        if self.is_('warm'):
            self.zone += 6000

    def stop(self):
        if self.c['SPK PCM Source'] == 'ASP' and self.option:
            self.playing = False
            if self.c['AIF1TX1 Input 1'] != 'None':
                self.kernel('info', 'amp %s: 4c00=%x 2018=%x 4c54=%x 13004=%x, %s, %s', 'stop', 8, 0x20, 0x21, 1, 'no firmware in the path', 'not muted')
            return
        super().stop()

    def set(self, name, value):
        if name in ('MultiMedia2 Mixer SLIMBUS_0_TX',):
            value = {'1': 'on', '0': 'off'}.get(value, value)
        return super().set(name, value)

    def run(self, *cmd, timeout=30):
        got = super().run(*cmd, timeout=timeout)
        if cmd[0] == 'modprobe' and self.card:
            self.c.update(MORE)
        return got

    def read(self, path, default=''):
        path = str(path)
        if path == '/proc/interrupts':
            return f' 55:   {self.irq}   0   0  msmgpio  63 Edge  cs35l41 IRQ1 Controller'
        if path.endswith('thermal_zone0/type'):
            return 'pmi632-thermal'
        if path.endswith('thermal_zone0/temp'):
            return str(self.zone)
        if '/tmp' in path or path.startswith(str(self.t)):
            return Path(path).read_text().strip() if Path(path).exists() and Path(path) != self.search else super().read(path, default)
        return super().read(path, default)


def write_wav(path, peak=0.3, seconds=1.0, lead=0.5, rate=48000):
    n = int(seconds * rate)
    top = int(peak * 32768)
    data = b'\0\0\0\0' * int(lead * rate) + (top.to_bytes(2, 'little', signed=True) * 2 + (-top).to_bytes(2, 'little', signed=True) * 2) * (n // 2) + b'\0\0\0\0' * int(lead * rate)
    with wave.open(str(path), 'wb') as w:
        w.setnchannels(2), w.setsampwidth(2), w.setframerate(rate)
        w.writeframes(data)


class Lab:
    def __init__(self, case, *names, **at):
        d = tempfile.TemporaryDirectory()
        case.addCleanup(d.cleanup)
        self.t = Path(d.name)
        (self.t / 'fw').mkdir()
        self.phone = Phone({**{n: 0 for n in names}, **{k.replace('_', ' '): v for k, v in at.items()}}, self.t)
        for n in (KIT / 'phone/sound17.py', ROOT / 'build/riverX17/phone/silent17.py', ROOT / 'tests/river-speaker/river_speaker_phone.py'):
            shutil.copy(n, self.t)
        write_wav(self.t / 'a.wav', seconds=4, lead=2)

    def __call__(self, *args, change=None):
        phone = self.phone
        m = module('sound17', self.t / 'sound17.py')
        for name in m.s.FIRMWARE:
            (self.t / 'fw' / name).write_bytes(name.encode())
        m.s.FIRMWARE = {n: hashlib.sha256(n.encode()).hexdigest() for n in m.s.FIRMWARE}
        m.HERE, m.s.SEARCH, m.s.DYNDBG = self.t, phone.search, phone.dyndbg
        exists = m.os.path.exists
        os_ = m.os
        clock = type('t', (), {'sleep': staticmethod(lambda x: setattr(phone, 'now', phone.now + x)), 'monotonic': staticmethod(lambda: phone.now)})
        sub = type('s', (), {'Popen': staticmethod(lambda cmd, stderr=None, **k: Player(phone, cmd, stderr)), 'DEVNULL': -3, 'TimeoutExpired': subprocess.TimeoutExpired, 'SubprocessError': subprocess.SubprocessError})
        sig = type('g', (), {'signal': staticmethod(lambda *a: None), **{n: getattr(signal, n) for n in ('SIGTERM', 'SIGINT', 'SIGHUP', 'SIGKILL', 'SIG_IGN')}})

        class Os:
            path = type('path', (), {'exists': staticmethod(lambda p: phone.card if 'snd_soc_river_madera' in str(p) else exists(p))})
            uname = staticmethod(lambda: type('u', (), {'release': phone.release})())
            geteuid, getpid, kill = staticmethod(lambda: 0), staticmethod(lambda: 1), staticmethod(lambda *a: None)
            listdir = staticmethod(lambda p: ['qcom_smbx'] if 'charger' in phone.faults else ['snd'])
        del os_
        for x in (m, m.s, m.x11):
            x.os, x.time, x.subprocess, x.signal = Os, clock, sub, sig
        for x in (m.s, m.x11):
            x.run, x.read = phone.run, phone.read
            x.holders = lambda: (['pulseaudio'] if phone.pulse else []) + (['aplay'] if phone.playing else [])
        m.s.card_there = m.x11.card_present = lambda: phone.card
        m.s.glob = type('g', (), {'glob': staticmethod(lambda p: [p.replace('*', 'x')])})
        m.x11.glob = type('g', (), {'glob': staticmethod(lambda p: [p.replace('*', '0')])})
        if change:
            change(m)
        text = io.StringIO()
        with redirect_stdout(text):
            code = m.main([str(a) for a in args])
        lines = text.getvalue().splitlines()
        return code, json.loads(lines[-1][7:]) if lines and lines[-1].startswith('RESULT ') else {}, text.getvalue()

    def play(self, path='dsp', file='a.wav', out='r.wav'):
        return self('play', path, self.t / file, out if out == '-' else self.t / out)


@unittest.skipUnless((KIT / 'phone/sound17.py').exists(), 'no kit here')
class Sound(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        T.formats()

    def lab(self, *names, **at):
        lab = Lab(self, *names, **at)
        code, got, text = lab('prepare')
        self.assertEqual(code, 0, text)
        return lab

    def silent_now(self, lab, out=''):
        p = lab.phone
        self.assertFalse(p.playing or p.recording, out)
        self.assertEqual((p.c['AIF1TX1 Input 1'], p.c['SPK Analog PCM Volume']), ('None', '0'), out)

    def levels(self, lab):
        """Never above riverX15's level, whatever was played"""
        for c, cmd in lab.phone.plays:
            self.assertLessEqual(int(c['SPK Analog PCM Volume']), 8)
            self.assertLessEqual(int(c['SPK Digital PCM Volume']), 817)

    def test_a_right_phone(self):
        lab = self.lab()
        for path in ('asp', 'dsp', 'asp', 'dsp'):
            code, got, out = lab.play(path)
            self.assertEqual(code, 0, out)
            self.assertEqual(bool(got['readings']), path == 'dsp')
            self.assertEqual((lab.phone.plays[-1][0]['SPK Analog PCM Volume'], lab.phone.plays[-1][0]['SPK Digital PCM Volume'], lab.phone.plays[-1][0]['SPK PCM Source'],
                              lab.phone.plays[-1][0]['LHPF1 Coefficients']), ('8', '817', path.upper(), '0xf0,0xc4'))
            self.assertEqual(lab.phone.plays[-1][0]['SLIMTX1 Input 1'], 'IN2L')         # the top microphone records
            self.silent_now(lab, out)
        r = got['readings']
        self.assertGreater(len(r), 6)
        self.assertTrue(all(abs(x['temp'] - 31) < 0.01 and x['exc'] > 0 for x in r), r)
        self.assertLess(r[0]['t'], 2)
        code, got, out = lab.play(out='-')
        self.assertEqual(code, 0, out)
        for volume in (32, 44):
            code, got, out = lab('mic', volume, 7, lab.t / 'm.wav')
            self.assertEqual((code, got['volume']), (0, volume), out)
            self.assertIn('OPEN\n', out)
            self.assertGreater(got['reads'], 10)
            c = lab.phone.plays[-1][0]
            self.assertEqual((c['SLIMTX1 Input 1 Volume'], c['SLIMTX1 Input 1'], c['IN1L Volume'], c['AIF1TX1 Input 1']), ('32', 'IN1L', '12', 'None'))      # 44 only once it is open
            self.assertEqual((lab.phone.c['SLIMTX1 Input 1 Volume'], lab.phone.c['SLIMTX2 Input 1 Volume']), ('32', '32'))
        code, got, out = lab('off')
        self.assertEqual((code, got), (0, {'off': True}), out)
        p = lab.phone
        self.assertEqual((p.option, p.booted, p.c), (False, False, {**T.FOUND, **MORE}))
        self.assertEqual(p.search.read_text().strip('\0'), '/lib/firmware/target')
        self.levels(lab)

    def test_the_calibration_moves_the_temperature(self):
        lab = self.lab()
        mean = []
        for which, r in (('true', 0x26c9), ('low', 0x2602), ('true', 0x26c9)):
            code, got, out = lab('cal', which)
            self.assertEqual((code, got['cal_r']), (0, r), out)
            self.assertEqual(lab.phone.cal, dict(CAL_R=r, CAL_AMBIENT=0x1c, CAL_STATUS=1, CAL_CHECKSUM=r + 1))
            code, got, out = lab.play()
            self.assertEqual((code, got['refused']), (0, False), out)
            mean.append(got['readings'][-1]['temp'])
        self.assertAlmostEqual(mean[1] - mean[0], 5.4, delta=0.15)
        self.assertAlmostEqual(mean[2], mean[0], places=3)

    def test_a_firmware_that_guards_its_calibration(self):
        lab = self.lab('guards')
        lab('cal', 'low')
        code, got, out = lab.play()
        self.assertEqual((code, got['refused']), (0, True), out)            # said, no stop
        lab('cal', 'true')
        self.assertEqual(lab.play()[1]['refused'], False)

    def test_faults_stop_and_are_silent(self):
        for path, at, want in (('dsp', {'no_RESUME': 1}, "start line .*'muted'"), ('dsp', {'state': 1}, 'CSPL_STATE'), ('dsp', {'errorno': 1}, 'ERRORNO'), ('dsp', {'calibration': 1}, 'CAL_SET_STATUS 3'),
                               ('dsp', {'heartbeat': 1}, 'heartbeat'), ('dsp', {'crash': 1}, 'heartbeat stopped'), ('dsp', {'no_PAUSE': 1}, 'stop line'), ('dsp', {'no_stop': 1}, 'stop line None'),
                               ('dsp', {'input_6': 1}, "start line .*'29'"), ('dsp', {'player_fails': 1}, 'aplay ended with 1'), ('dsp', {'player_hangs': 1}, 'aplay did not end'),
                               ('dsp', {'recorder_fails': 1}, 'arecord ended with 1'), ('dsp', {'short': 1}, 'amp short'), ('dsp', {'warm': 1}, 'rose from 30.0 to 36.0 C'), ('dsp', {'hot': 1}, 'reports 100 C'),
                               ('asp', {'asp_muted': 1}, 'start line')):
            with self.subTest(at=at):
                lab = self.lab(**at)
                code, got, out = lab.play(path)
                self.assertEqual(code, 3, out)
                self.assertRegex(got['stop'], want)
                self.silent_now(lab, out)
                self.assertEqual(lab('off')[0], 0)
                self.assertFalse(lab.phone.option or lab.phone.booted)

    def test_heartbeat_that_stops_later(self):
        lab = self.lab()
        heart = lab.phone.heart
        lab.phone.heart = lambda: heart() if lab.phone.now < lab.phone.stops else 7
        lab.phone.stops = lab.phone.now + 12
        for _ in range(4):
            code, got, out = lab.play()
            if code:
                break
        self.assertRegex(got.get('stop', ''), 'heartbeat stands still|heartbeat 7 then 7', out)
        self.silent_now(lab)

    def test_faults_are_seen_during_the_sound(self):
        """Not only after it: a kernel line, a changed level, a warm board. By both ways, and at the slower pace of listening too"""
        def line(p):
            p.say(p.amp + 'amp short error')

        def level(p):
            p.c['SPK Analog PCM Volume'] = '5'

        def warm(p):
            p.zone += 6000
        for path in ('asp', 'dsp'):
            for out in ('r.wav', '-'):
                for change, want in ((line, 'amp short'), (level, 'level changed'), (warm, 'rose from')):
                    with self.subTest(path=path, out=out, want=want):
                        lab = self.lab()
                        write_wav(lab.t / 'a.wav', seconds=15, lead=2)
                        p, start = lab.phone, lab.phone.start

                        def begin():
                            start()
                            p.began = p.now
                            change(p)
                        p.start = begin
                        code, got, text = lab.play(path, out=out)
                        self.assertEqual(code, 3, text)
                        self.assertRegex(got['stop'], want)
                        self.assertLess(p.now - p.began, 15)
                        self.silent_now(lab, text)

    def test_a_temperature_that_cannot_be_read(self):
        lab = self.lab('no temperature')
        code, got, out = lab.play()
        self.assertEqual(code, 3, out)
        self.assertRegex(got['stop'], 'temperature cannot be read')
        self.silent_now(lab, out)

    def test_dropouts_are_counted(self):
        lab = self.lab('underrun')
        self.assertEqual([lab.play(path, out='-')[1]['underruns'] for path in ('asp', 'dsp')], [2, 2])
        self.assertEqual(self.lab().play('asp', out='-')[1]['underruns'], 0)

    def test_a_stop_that_overtakes_the_sound(self):
        lab = self.lab()
        self.assertEqual(lab('stop')[0], 0)
        for do in (lambda: lab.play('asp'), lambda: lab('mic', 44, 5, lab.t / 'm.wav'), lambda: lab('cal', 'low')):
            code, got, out = do()
            self.assertEqual((code, len(lab.phone.plays)), (1, 0), out)
            self.assertIn('the session was stopped', got['refused'])
        self.assertEqual(lab('off')[0], 0)
        lab = self.lab()                        # it comes after the command's first look, before the sound

        def late(m):
            m.audible = lambda path, a=m.audible: ((lab.t / 'stopped').write_text(''), a(path))[1]
        code, got, out = lab('play', 'asp', lab.t / 'a.wav', '-', change=late)
        self.assertEqual((code, len(lab.phone.plays)), (1, 0), out)
        self.silent_now(lab, out)

    def test_battery_and_interrupt(self):
        lab = self.lab()
        lab.phone.faults['battery'] = 0
        code, got, out = lab.play()
        self.assertEqual((code, len(lab.phone.plays)), (3, 0), out)
        lab = self.lab(irq=1)
        self.assertEqual(lab.play()[1]['interrupts'], 1)

    def test_files_that_are_refused(self):
        lab = self.lab()
        for kw in (dict(peak=0.75), dict(seconds=21), dict(rate=44100)):
            write_wav(lab.t / 'b.wav', **kw)
            code, got, out = lab.play(file='b.wav')
            self.assertEqual((code, len(lab.phone.plays)), (1, 0), out)
        self.assertEqual(lab.play('both')[0], 1)
        self.assertEqual(lab('mic', 45, 5, 'x')[0], 1)
        self.assertEqual(lab('mic', 44, 60, 'x')[0], 1)

    def test_the_time_of_sound_is_limited(self):
        lab = self.lab()
        write_wav(lab.t / 'long.wav', seconds=19, lead=0)
        n = 0
        while True:
            code, got, out = lab.play(file='long.wav', out='-')
            if code:
                break
            n += 1
        self.assertEqual((code, n), (1, 12), out)       # 12 x 19 s = 228 s, one more would be 247
        self.assertIn('240 s', got['refused'])

    def test_a_profile_that_rewrites_the_microphone(self):
        lab = self.lab('profile')
        code, got, out = lab('mic', 44, 7, lab.t / 'm.wav')
        self.assertEqual(code, 3, out)
        self.assertRegex(got['stop'], 'reads 32, not 44')
        self.assertFalse(lab.phone.recording)
        self.assertEqual(lab.phone.c['SLIMTX1 Input 1 Volume'], '32')

    def test_order_of_commands_and_release(self):
        lab = Lab(self)
        self.assertEqual(lab.play()[0], 1)
        self.assertEqual(lab('cal', 'low')[0], 1)
        self.assertEqual(lab('mic', 44, 5, 'x')[0], 1)
        self.assertEqual(lab('off')[1]['note'], 'nothing had been changed')
        self.assertEqual(lab('stop')[0], 0)
        lab.phone.release = '7.1.3-riverX17'
        self.assertEqual(lab('prepare')[0], 1)
        self.assertEqual((lab.phone.plays, lab.phone.loads), ([], 0))
        self.assertEqual(lab('prepare', 'x')[0], 1)

    def test_prepare_stops(self):
        for name in ('charger', 'battery', 'cap', 'version', 'i2c', 'pulse', 'modprobe', 'driver'):
            lab = Lab(self, name)
            code, got, out = lab('prepare')
            self.assertEqual((code, lab.phone.plays), (3, []), (name, out))
            self.assertEqual(lab.play()[0], 1, name)

    def test_the_limits_in_the_script(self):
        text = (KIT / 'phone/sound17.py').read_text()
        self.assertIn("LEVELS = (('SPK Digital PCM Volume', '817'), ('SPK Analog PCM Volume', '8'))", text)
        self.assertEqual(re.findall(r'spk_ana|unprotected', text), [])


if __name__ == '__main__':
    unittest.main()
