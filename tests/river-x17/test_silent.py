#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""phone/silent17.py of build/riverX17 on a made-up phone: a sound card with its kernel log, the option, the firmware loader and a player.
A right phone passes; every single fault stops it, and in every case everything is off afterwards. Nothing outside this process is called.
Usage: python3 -I -B tests/river-x17/test_silent.py"""
import hashlib
import importlib.util
import io
import re
import signal
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

HERE = Path(__file__).resolve().parent
KIT = HERE.parents[1] / 'build/riverX17'
SCRIPT = KIT / 'phone/silent17.py'
ENUMS = {'HPOUT1L Input 1': ['None', 'SLIMRX1'], 'HPOUT1R Input 1': ['None', 'SLIMRX2'], 'SPKOUT Input 1': ['None', 'SLIMRX1'], 'SPKOUT Input 2': ['None', 'SLIMRX2'],
         'LHPF1 Input 1': ['None', 'SLIMRX1'], 'AIF1TX1 Input 1': ['None', 'LHPF1'], 'SPK DSP RX1 Source': ['Zero', 'ASPRX1', 'ASPRX2'],
         'SPK DSP RX2 Source': ['Zero', 'ASPRX1', 'ASPRX2'], 'SPK PCM Source': ['ASP', 'DSP']}
# As the installed sound profile leaves it with the loudspeaker chosen
FOUND = {'SPK Digital PCM Volume': '817', 'SPK Analog PCM Volume': '8', 'HPOUT1 Digital Switch': 'on,on', 'HPOUT1L Input 1': 'SLIMRX1', 'HPOUT1R Input 1': 'None',
         'SPKOUT Input 1': 'None', 'SPKOUT Input 2': 'None', 'SLIMBUS_0_RX Audio Mixer MultiMedia1': 'on', 'LHPF1 Input 1': 'SLIMRX1', 'AIF1TX1 Input 1': 'LHPF1',
         'SPK DSP RX1 Source': 'ASPRX1', 'SPK DSP RX2 Source': 'ASPRX2', 'SPK PCM Source': 'ASP', 'Speaker Digital Volume': '64', 'HPOUT1 Digital Volume': '96'}
NAMES = ('CAL_R', 'CAL_AMBIENT', 'CAL_STATUS', 'CAL_CHECKSUM', 'CAL_SET_STATUS', 'CSPL_STATE', 'CSPL_ERRORNO', 'CSPL_TEMPERATURE', 'CSPL_ENABLE')


LINUX = KIT / 'linux'
FORMATS = {}        # every message of the sources that can end in the log: format -> levels


def formats():
    for name in ('drivers/firmware/cirrus/cs_dsp.c', 'sound/soc/codecs/wm_adsp.c', 'sound/soc/codecs/cs35l41.c', 'sound/soc/qcom/river-madera.c'):
        for level, text in re.findall(r'\b(?:cs_dsp|adsp|dev)_(info|dbg|warn|err)\(\s*[\w>.()-]+,\s*((?:"(?:[^"\\]|\\.)*"\s*)+)', (LINUX / name).read_text()):
            FORMATS.setdefault(''.join(re.findall(r'"((?:[^"\\]|\\.)*)"', text)).replace('\\n', ''), set()).add(level)


class Player:
    def __init__(self, phone, cmd):
        self.p, self.rc = phone, None
        self.seconds = float(cmd[cmd.index('-d') + 1])
        phone.plays.append((dict(phone.c), cmd))
        self.end = phone.now + self.seconds
        phone.start()

    def poll(self):
        if self.rc is None and self.p.now >= self.end:
            self.done(1 if self.p.is_('player fails') else 0)
        return self.rc

    def done(self, rc):
        self.rc = rc
        self.p.stop()

    def wait(self, timeout=None):
        if self.rc is None:
            if self.p.is_('player hangs'):
                self.p.now += timeout
                raise subprocess.TimeoutExpired('aplay', timeout)
            self.p.now = max(self.p.now, self.end)
            self.poll()
        return self.rc

    def send_signal(self, s):
        if self.rc is None:
            self.done(-s)

    def kill(self):
        self.send_signal(signal.SIGKILL)


class Phone:
    def __init__(self, faults, tmp):
        self.faults, self.t = faults, tmp
        self.c = dict(FOUND)
        self.now, self.n = 100.0, {}
        self.log = ['[    1.0] river-madera-snd sound: speaker caps: digital 817, analog 8, AIF1TX inputs 32; DSP preloader cut']
        self.option, self.card = False, True
        self.preload = self.booted = self.core = self.playing = False
        self.cal, self.beat, self.starts, self.plays, self.loads, self.paths = {}, 5, 0, [], 0, []
        self.release = '7.1.3-riverX17'
        self.search = tmp / 'path'
        self.search.write_text('/lib/firmware/target\n')
        self.pulse = True
        self.dyndbg = tmp / ('missing/control' if 'no debug messages' in faults else 'control')

    def is_(self, name):
        """A fault from its nth occasion on: {'name': n}"""
        return name in self.faults and self.starts >= self.faults[name]

    def say(self, text):
        self.now += 0.01
        self.log.append(f'[{self.now:9.3f}] {text}')

    amp = 'cs35l41 2-0040: '

    def kernel(self, level, text, *args, dsp=''):
        """A line as the kernel's source has it, with its level: a debug message shows only while it is switched on"""
        assert level in FORMATS.get(text, ()), f'the kernel has no {level} message "{text}"'
        query = self.dyndbg.read_text() if self.dyndbg.exists() else ''
        wanted = re.fullmatch(r'module cs_dsp format "(.*)" \+p', query)
        if level != 'dbg' or (wanted and wanted[1] in text):
            self.say(self.amp + dsp + re.sub('%#ll', '%#', text) % args)

    # --- kernel ---------------------------------------------------------------------------------------------------------
    def load(self):
        folder = Path(self.search.read_text().strip('\0'))
        self.paths.append(str(folder))
        self.loads += 1
        names = [n for n in ('wmfw', 'bin') if (folder / f'cs35l41-dsp1-spk-prot.{n}').exists()]
        if 'wmfw' not in names or ('bin' not in names) or 'load' in self.faults:
            self.kernel('err', 'Failed to request firmware <%s>%s-%s-%s<-%s<%s>>.wmfw', 'cirrus/', 'cs35l41', 'dsp1', 'spk-prot', '(null)', 'SPK', dsp='DSP1: ')
            return
        if 'i2c' in self.faults:
            self.say('i2c_qup 78b7000.i2c: bus error')
        name = 'cs35l41-dsp1-spk-prot'
        self.kernel('info', '%s: format %d timestamp %#llx', name + '.wmfw', 3, 0x5bd33281, dsp='DSP1: ')
        self.kernel('info', '%s: %.*s', name + '.wmfw', 48, 'Fri 26 Oct 2018', dsp='DSP1: ')
        self.kernel('info', 'Firmware: %x vendor: 0x%x v%d.%d.%d, %d algorithms', 0x400a4, 2, 0, 2 if 'version' in self.faults else 1, 0, 1, dsp='DSP1: ')
        self.kernel('dbg', '%d: ID %x v%d.%d.%d XM@%x YM@%x', 0, 0xcd, 17, 0, 2 if 'algorithm' in self.faults else 1, 0x8c, 9, dsp='DSP1: ')
        if 'no bin line' not in self.faults:
            self.kernel('info', '%s (v%d): v%d.%d.%d', name + '.bin', 1, 0, 1, 0, dsp='DSP1: ')
            self.kernel('info', '%s: %.*s', 'Protection', 77, 'C:\\Users\\x\\20181109_buzzFix_shortPilotTone\\SLS_SPK.bin', dsp='DSP1: ')
        if 'mismatch' in self.faults:
            self.kernel('warn', 'Algorithm coefficient version %d.%d.%d but expected %d.%d.%d', 17, 0, 0, 17, 0, 1, dsp='DSP1: ')
        self.booted, self.cal = True, dict(CAL_R=0, CAL_AMBIENT=0, CAL_STATUS=0, CAL_CHECKSUM=0)

    def start(self):
        self.playing = True
        self.starts += 1
        if self.c['AIF1TX1 Input 1'] == 'None' or not self.option:
            if 'option leaks' in self.faults:
                self.kernel('info', 'amp %s: 4c00=%x 2018=%x 4c54=%x 13004=%x, %s, %s', 'start', 8, 0x3721, 0x21, 1, 'no firmware in the path', 'not muted')
            return
        good = self.booted and self.c['SPK PCM Source'] == 'DSP'
        self.core = self.core or good
        muted = 'not muted'
        if self.is_('no RESUME'):
            self.kernel('err', 'amp firmware fault: %s (0x%x), speaker %s until the firmware is started again', 'RESUME was not answered', 1, 'muted')
            muted = 'muted'
        self.kernel('info', 'amp %s: 4c00=%x 2018=%x 4c54=%x 13004=%x, %s, %s', 'start', 0x32, 0x3721, 0x29 if self.is_('input 6') else 0x21, 0, 'through the firmware', muted)
        if self.is_('crash'):
            self.kernel('err', 'amp firmware fault: %s (0x%x), speaker %s until the firmware is started again', 'the heartbeat stopped', 5, 'muted')
        if self.is_('level'):
            self.c['SPK Analog PCM Volume'] = '8'

    def stop(self):
        self.playing = False
        if self.option and self.c['AIF1TX1 Input 1'] != 'None' and not self.is_('no stop'):
            self.kernel('info', 'amp %s: 4c00=%x 2018=%x 4c54=%x 13004=%x, %s, %s', 'stop', 0x32, 0x3720, 0x21, 0 if self.is_('no PAUSE') else 1, 'through the firmware', 'muted')

    def amixer(self, args):
        name = args[-1 if args[-2] == 'cget' else -2][len('name='):]
        value = self.value(name)
        if value is None:
            return 1, 'amixer: Cannot find the given element from control default'
        if 'cset' in args:
            return self.set(name, args[-1])
        text, top = value
        if name in ENUMS:
            items = ''.join(f"  ; Item #{i} '{x}'\n" for i, x in enumerate(ENUMS[name]))
            return 0, f"numid=1,iface=MIXER,name='{name}'\n  ; type=ENUMERATED,access=rw------,values=1,items={len(ENUMS[name])}\n{items}  : values={ENUMS[name].index(text)}"
        return 0, f"numid=1,iface=MIXER,name='{name}'\n  ; type=INTEGER,access=rw---R--,values=1,min=0,max={top},step=0\n  : values={text}"

    def value(self, name):
        if not self.card:
            return None
        top = {'SPK Digital PCM Volume': 913 if 'cap' in self.faults else 817, 'SPK Analog PCM Volume': 8, 'Speaker Digital Volume': 104, 'HPOUT1 Digital Volume': 120}
        if name == 'SPK DSP1 Preload Switch':
            return ('on' if self.preload else 'off'), None
        if re.fullmatch(r'AIF1TX\d Input \d Volume', name):
            return '32', 32
        if name.startswith('SPK DSP1 Protection'):
            if not self.booted:
                return None
            n = name.split()[-1]
            live = {'HALO_STATE': 2, 'HALO_HEARTBEAT': self.heart(), 'CSPL_STATE': 1 if self.is_('state') else 0, 'CSPL_ERRORNO': 7 if self.is_('errorno') else 0,
                    'CAL_SET_STATUS': 3 if self.is_('calibration') else 2 if self.cal == dict(CAL_R=0x26c9, CAL_AMBIENT=0x1c, CAL_STATUS=1, CAL_CHECKSUM=0x26ca) else 1,
                    'CSPL_TEMPERATURE': 0 if 'cold' in self.faults else 0x68000, 'CSPL_ENABLE': 1}
            if n in live and not (self.core and self.playing):
                return None
            v = {**self.cal, **live}[n]
            return ','.join(f'0x{b:02x}' for b in v.to_bytes(4, 'big')), None
        return (self.c[name], top.get(name)) if name in self.c else None

    def heart(self):
        if not self.is_('heartbeat'):
            self.beat += 700
        return self.beat

    def set(self, name, value):
        if name == 'SPK DSP1 Preload Switch':
            if value == 'on' and not self.preload:
                self.now += 5
                self.load()
            if value == 'off':
                self.booted = self.core = False
            self.preload = value == 'on'
        elif name.startswith('SPK DSP1 Protection'):
            if 'cal write' not in self.faults:
                self.cal[name.split()[-1]] = int.from_bytes(bytes(int(x, 0) for x in value.split(',')), 'big')
        elif not (name == 'SPK Analog PCM Volume' and value == '0' and self.is_('no mute')):
            self.c[name] = value
        return 0, ''

    # --- tools --------------------------------------------------------------------------------------------------------------
    def run(self, *cmd, timeout=30):
        self.now += 0.02
        if cmd[0] == 'dmesg':
            return 0, '\n'.join(self.log)
        if cmd[0] == 'amixer':
            return self.amixer(cmd)
        if cmd[0] == 'rmmod':
            if 'rmmod' in self.faults and self.loads:
                return 1, 'rmmod: ERROR: Module is in use'
            assert not self.playing
            self.card = self.preload = self.booted = self.core = False
            return 0, ''
        if cmd[0] == 'modprobe':
            if self.card:           # already in
                return 0, ''
            on = 'amp_fw=1' in cmd
            if on and 'modprobe' in self.faults:
                return 1, 'modprobe: ERROR'
            self.card, self.option = True, on
            self.c.update(FOUND)    # alsactl puts the stored levels back
            if on and 'driver' not in self.faults:
                self.kernel('info', 'amp firmware allowed: DSP input 6 = 0x%x, no hibernation, muted until it answers', 0x21)
            self.say('madera spi0.0: FLL1: Timed out waiting for lock')       # the phone says so at every reload (riverX11, 2026-12-20)
            caps = 'speaker caps: digital %d, analog %d, AIF1TX inputs %d; DSP preloader %s'
            assert 'info' in FORMATS[caps]
            self.say('river-madera-snd sound: ' + caps % (817, 8, 32, 'kept (amp_fw=1)' if on else 'cut'))
            return 0, ''
        if cmd[0] == 'pkill':
            self.pulse = 'pulse' in self.faults
            return 0, ''
        if cmd[0] in ('mount', 'udevadm', 'runuser'):
            return 0, ''
        raise AssertionError(cmd)

    def read(self, path, default=''):
        path = str(path)
        if path == str(self.search):
            return self.search.read_text().strip().strip('\0')
        if path.endswith('/amp_fw'):
            return ('Y' if self.option else 'N') if self.card else default
        if path == '/proc/asound/cards':
            return ' 0 [rivercs47l35   ]: river' if self.card else '--- no soundcards ---'
        if path.endswith(('voltage_now', 'current_now', 'temp')):
            return {'voltage_now': '3650000' if 'battery' in self.faults else '3950000', 'current_now': '-200000', 'temp': '290'}[path.split('/')[-1]]
        if '/DSP1/' in path:
            return {'booted': 'Y' if self.booted else 'N', 'running': 'Y' if self.core else 'N', 'fw_id': '0x000400a4', 'fw_version': '0x00000100', 'wmfw_file_name': 'cs35l41-dsp1-spk-prot.wmfw',
                    'bin_file_name': '' if 'bin' in self.faults else 'cs35l41-dsp1-spk-prot.bin'}[path.split('/')[-1]]
        return default


def go(*names, change=None, **at):
    faults = {**{n: 0 for n in names}, **{k.replace('_', ' '): v for k, v in at.items()}}
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        phone = Phone(faults, tmp)
        spec = importlib.util.spec_from_file_location('silent17', SCRIPT)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        (tmp / 'fw').mkdir()
        for name in m.FIRMWARE:
            (tmp / 'fw' / name).write_bytes(name.encode())
        m.FIRMWARE = {n: hashlib.sha256(n.encode()).hexdigest() for n in m.FIRMWARE}
        m.HERE, m.SEARCH, m.DYNDBG, m.run, m.read = tmp, phone.search, phone.dyndbg, phone.run, phone.read
        m.card_there = lambda: phone.card
        m.holders = lambda: (['pulseaudio'] if phone.pulse else []) + (['aplay'] if phone.playing else [])
        exists = m.os.path.exists

        class Os:       # only what the script takes from os
            path = type('path', (), {'exists': staticmethod(lambda p: phone.card if 'snd_soc_river_madera' in str(p) else exists(p))})
            uname = staticmethod(lambda: type('u', (), {'release': phone.release})())
            geteuid = staticmethod(lambda: 0)
            listdir = staticmethod(lambda p: ['qcom_smbx'] if 'charger' in faults else ['snd'])
        m.os = Os
        m.glob = type('g', (), {'glob': staticmethod(lambda p: [p.replace('*', 'x')])})
        m.time = type('t', (), {'sleep': staticmethod(lambda s: setattr(phone, 'now', phone.now + s)), 'monotonic': staticmethod(lambda: phone.now)})
        m.subprocess = type('s', (), {'Popen': staticmethod(lambda cmd, **k: Player(phone, cmd)), 'DEVNULL': -3, 'TimeoutExpired': subprocess.TimeoutExpired, 'SubprocessError': subprocess.SubprocessError})
        m.signal = type('g', (), {'signal': staticmethod(lambda *a: None), **{n: getattr(signal, n) for n in ('SIGTERM', 'SIGINT', 'SIGHUP', 'SIGKILL', 'SIG_IGN')}})
        if change:
            change(phone, m, tmp)
        text = io.StringIO()
        with redirect_stdout(text):
            code = m.main(['silent'])
        phone.path = phone.search.read_text()
        assert not phone.dyndbg.exists() or phone.dyndbg.read_text().endswith('" -p'), 'the debug message stays on'
        return code, text.getvalue(), phone


@unittest.skipUnless(SCRIPT.exists(), 'no kit here')
class Silent(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        formats()

    def safe(self, phone, out):
        """Whatever happened: every start was muted and played zeros, and riverX15's state is back"""
        for levels, cmd in phone.plays:
            self.assertEqual((levels['SPK Analog PCM Volume'], levels['SPK Digital PCM Volume']), ('0', '0'), out)
            self.assertEqual(cmd[-1], '/dev/zero')
        self.assertFalse(phone.playing, out)
        self.assertEqual(phone.path, '/lib/firmware/target\n'.strip() if phone.loads else '/lib/firmware/target\n')

    def test_a_right_phone(self):
        code, out, phone = go()
        self.assertEqual(code, 0, out)
        self.assertEqual(out.splitlines()[-1], 'END passed, everything off: amp_fw off, firmware unloaded, levels and routes as found')
        self.assertEqual(len(phone.plays), 1 + 1 + 20 + 1 + 1 + 1)
        self.assertEqual((phone.loads, phone.option, phone.booted, phone.c), (2, False, False, FOUND))
        self.assertTrue(all(p.endswith('/fw') for p in phone.paths))
        self.assertNotRegex(out, 'FAIL|STOP|the algorithm is not')
        self.assertEqual(out.count('algorithm cd v17.0.1 and its .bin loaded'), 1 + out.count('and its .bin loaded') // 2)
        self.assertIn('26.0 C: written down, not judged', out)
        self.safe(phone, out)

    def test_temperature_is_not_judged(self):
        code, out, _ = go('cold')
        self.assertEqual(code, 0, out)
        self.assertIn('0x0 = 0.0 C', out)

    def test_without_debug_messages(self):
        code, out, _ = go('no debug messages')
        self.assertEqual(code, 0, out)
        self.assertIn('NOTE the algorithm is not in the kernel log; the kernel checks its version', out)

    def test_single_faults(self):
        for names, at, want in ((('version',), {}, 'the kernel log lacks'), (('no bin line',), {}, r'the kernel log lacks: .*bin'), (('mismatch',), {}, 'coefficient version'), (('algorithm',), {}, r'algorithm .*17\.0\.2'), (('bin',), {}, 'the DSP reads'),
                                (('load',), {}, 'the kernel log lacks'), (('i2c',), {}, 'bus error'), (('cal write',), {}, 'CAL_R reads 0'), (('cap',), {}, 'ceiling 913'), (('driver',), {}, 'does not say the same'),
                                (('modprobe',), {}, 'did not come back'), (('option leaks',), {}, 'the new code spoke'), (('pulse',), {}, 'held by'), (('battery',), {}, 'battery'),
                                (('charger',), {}, 'charger module'), ((), {'no_RESUME': 2}, "start line .*'muted'"), ((), {'no_RESUME': 9}, 'start 7: start line'), ((), {'input_6': 2}, "start line .*'29'"),
                                ((), {'state': 2}, 'CSPL_STATE 1 instead of 0'), ((), {'errorno': 2}, 'CSPL_ERRORNO 7'), ((), {'calibration': 2}, 'CAL_SET_STATUS 3 instead of 2'), ((), {'heartbeat': 5}, 'heartbeat'),
                                ((), {'crash': 6}, 'kernel: .*heartbeat stopped'), ((), {'no_PAUSE': 4}, "stop line .*'0'"), ((), {'no_stop': 4}, 'stop line None'), ((), {'level': 3}, 'levels changed'),
                                ((), {'player_fails': 3}, 'aplay ended with 1'), ((), {'player_hangs': 3}, 'aplay did not end'), ((), {'no_mute': 0}, 'SPK Analog PCM Volume reads 8')):
            with self.subTest(names=names, at=at):
                code, out, phone = go(*names, **at)
                self.assertEqual(code, 3, out)
                self.assertRegex(next(x for x in out.splitlines() if x.startswith('STOP')), want)
                self.safe(phone, out)
                self.assertFalse(phone.option or phone.booted, out)
                if not at.get('no_mute', 1) == 0:
                    self.assertIn('END NOT passed, everything off', out)
                    self.assertEqual({k: v for k, v in phone.c.items()}, FOUND)

    def test_what_cannot_be_put_back_is_said(self):
        code, out, phone = go('rmmod')
        self.assertEqual(code, 3, out)
        self.assertIn('FAIL not put back: the sound card module does not unload', out)
        self.assertIn('END NOT passed, NOT everything is off; a restart clears it', out)
        self.assertEqual((phone.c['SPK Analog PCM Volume'], phone.playing), ('8', False))      # as found; no stream, no firmware

    def test_another_file_never_loads(self):
        code, out, phone = go(change=lambda p, m, t: (t / 'fw/cs35l41-dsp1-spk-prot.bin').write_bytes(b'x'))
        self.assertEqual((code, phone.loads), (3, 0), out)
        self.assertIn('is not the reviewed file', out)

    def test_another_kernel(self):
        for release in ('7.1.3-riverX15-gdfd7223a42f1', '7.1.3-riverX16'):
            code, out, phone = go(change=lambda p, m, t: setattr(p, 'release', release))
            self.assertEqual((code, phone.plays, phone.c), (3, [], FOUND), out)

    def test_level_that_came_back(self):
        code, out, phone = go(change=lambda p, m, t: setattr(p, 'stop', lambda f=p.stop: (f(), p.c.update({'SPK Analog PCM Volume': '8'}))))
        self.assertEqual(code, 0, out)
        self.assertIn('NOTE a level had come back, muted again', out)
        self.safe(phone, out)

    def test_an_empty_search_path_comes_back_empty(self):
        code, out, phone = go(change=lambda p, m, t: p.search.write_text(''))
        self.assertEqual((code, phone.path), (0, '\0'), out)

    def test_firmware_and_values(self):
        """What the script wants is what the backup and stock's records hold"""
        spec = importlib.util.spec_from_file_location('silent17', SCRIPT)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        for name, want in m.FIRMWARE.items():
            self.assertEqual(hashlib.sha256((KIT / 'firmware' / name).read_bytes()).hexdigest(), want)
        self.assertEqual(m.CALIBRATION, (('CAL_R', 0x26c9), ('CAL_AMBIENT', 0x1c), ('CAL_STATUS', 1), ('CAL_CHECKSUM', 0x26c9 + 1)))
        for good in ('cs35l41 2-0040: Subsystem ID not found', 'cs35l41 2-0040: DSP1: Legacy support not available', 'cs35l41 2-0040: amp start: 4c00=32 2018=3721 4c54=21 13004=0, through the firmware, not muted'):
            self.assertIsNone(m.FAULT.search(good), good)


if __name__ == '__main__':
    unittest.main()
