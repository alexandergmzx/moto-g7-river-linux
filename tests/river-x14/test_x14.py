#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Host tests for riverX14: kernel source, phone rounds, judge, and the PC scripts against stand-ins.
Usage: python3 tests/river-x14/test_x14.py [-v] [CLASS...]     about a minute; no phone, no sound.
Needs the untracked kit in build/riverX14 and the kernel worktree; skipped without them."""
import hashlib
import importlib.util
import json
import os
import re
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import time
import unittest
import wave
from pathlib import Path
from unittest import mock

import numpy as np

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
KIT = ROOT / 'build/riverX14'
SRC = KIT / 'linux'
HANDSON = ROOT / 'build/handson'
X12, X14 = 'river-testX12', 'river-testX14'
MADERA, AW, TMD = 'sound/soc/qcom/river-madera.c', 'drivers/input/misc/aw8695.c', 'drivers/iio/light/tmd3702.c'


def load(path, name=None):
    spec = importlib.util.spec_from_file_location(name or Path(path).stem.replace('-', '_'), path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def git(*args):
    return subprocess.run(['git', '-C', str(SRC), *args], check=True, capture_output=True, text=True).stdout


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def judge(what, folder):
    p = subprocess.run([sys.executable, str(KIT / 'judge.py'), what, str(folder)], capture_output=True, text=True, check=False)
    return p.stdout + p.stderr


@unittest.skipUnless(SRC.exists(), 'no kernel worktree')
class Kernel(unittest.TestCase):
    def test_only_the_four_files_changed(self):
        self.assertEqual(git('diff', '--name-only', X12, X14).split(),
                         ['arch/arm64/boot/dts/qcom/sdm632-motorola-river.dts', TMD, AW, MADERA])

    def test_caps_are_riverX12s(self):
        cap = re.compile(r'VOL_MAX|_PGA_MAX|_DIG_MAX|limit_volume|cap_sx|COMPONENTS|river-.*cap')
        old, new = (git('show', f'{v}:{MADERA}') for v in (X12, X14))
        lines = [[x for x in s.splitlines() if cap.search(x)] for s in (old, new)]
        self.assertGreater(len(lines[0]), 10)
        self.assertEqual(*lines)
        for name in ('river_cap_sx_volume', 'river_amp_late_probe'):
            body = [re.search(rf'^static int {name}\(.*?^}}', s, re.M | re.S)[0] for s in (old, new)]
            self.assertEqual(*body)

    def test_the_tested_drivers_are_unchanged(self):
        self.assertEqual(git('rev-parse', f'{X14}:{AW}'), git('rev-parse', f'river-testX10:{AW}'))
        jack = [re.search(r'^/\* Read the pin.*?(?=^static int river_card_remove)', git('show', f'{v}:{MADERA}'), re.M | re.S)[0]
                for v in ('river-testX09', X14)]
        self.assertEqual(*jack)
        irq = 'drivers/irqchip/irq-madera.c'
        self.assertEqual(git('rev-parse', f'{X14}:{irq}'), git('rev-parse', f'river-testX09:{irq}'))

    def test_proximity_supply(self):
        """The real driver on riverX08's simulated chip: riverX12's register writes, supply on before, off after."""
        h = load(ROOT / 'tests/river-proximity/test_driver.py', 'prox_harness')
        out = {}
        with tempfile.TemporaryDirectory() as d:
            for v in (X12, X14):
                body = '\n'.join(x for x in git('show', f'{v}:{TMD}').splitlines() if not x.startswith('#include'))
                c = Path(d, v + '.c')
                c.write_text(h.STUB + body + h.MAIN)
                subprocess.run(['cc', '-std=gnu11', '-w', '-fsanitize=address,undefined', '-o', c.with_suffix(''), c], check=True)
                out[v] = subprocess.run([c.with_suffix('')], check=True, capture_output=True, text=True).stdout.splitlines()
        new = out[X14]
        supply = [x for x in new if x.startswith(('get', 'uv', 'supply'))]
        self.assertEqual(supply, ['get vled', 'uv 3000000 3000000', 'supply on', 'supply off'])
        self.assertEqual([x for x in new if x not in supply], out[X12])
        self.assertLess(new.index('supply on'), next(i for i, x in enumerate(new) if x.startswith('w ')))
        self.assertEqual(new[-3:], ['w 80 00', 'supply off', 'balance 0 enable 00'])


# One file for every faked phone command. BusyBox prefers its applets to the PATH, so they are functions too
STUB = r'''#!/bin/sh
n=${0##*/}; echo "$n $*" >> @D@/calls
case $n in
runuser) while [ "$1" != env ]; do shift; done; exec "$@" ;;
uname) echo ${RELEASE:-7.1.3-riverX14-g0123456789ab} ;;
udevadm) echo "E: PROXIMITY_NEAR_LEVEL=150" ;;
busctl) case "$*" in *GetActive*) echo "b ${LOCKED:-false}" ;; *set-property*) [ "${*##* }" = 0 ] && echo enabled > @D@/panel || echo disabled > @D@/panel ;; esac ;;
dmesg) echo "[1.0] hello" ;;
amixer) echo "  ; type=INTEGER,access=rw,values=2,min=0,max=120,step=0"; echo "  : values=${RAW:-96,96}" ;;
pulseaudio) echo "flat-volumes = no" ;;
pactl) case "$*" in
  "list cards") printf 'Card #0\n\tName: alsa_card.platform-sound\n\t\tHiFi (Headphones, Mic): x\n\tActive Profile: HiFi (Headphones, Mic)\n' ;;
  "list short sinks") printf '0\talsa_output.platform-sound.HiFi__Headphones__sink\tm\tS16\tRUNNING\n' ;;
  get-default-sink) echo alsa_output.platform-sound.HiFi__Headphones__sink ;;
  get-sink-volume*) echo "Volume: front-left: 52429 /  80% / -5.81 dB,   front-right: 52429 /  80% / -5.81 dB" ;;
  get-sink-mute*) echo "Mute: no" ;;
  esac ;;
esac
'''


@unittest.skipUnless((KIT / 'phone').exists(), 'no kit')
class Rounds(unittest.TestCase):
    def run_round(self, shell, part, env=None, script='x14.sh'):
        d = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for p in ('bin', 'h', 'sys/class/input/input3', 'sys/bus/iio/devices/iio:device9', 'sys/class/drm/card0-DSI-1', 'asound/pcm0p/sub0'):
            (d / p).mkdir(parents=True)
        (d / 'sys/class/input/input3/name').write_text('river Headphone Jack\n')
        (d / 'sys/bus/iio/devices/iio:device9/name').write_text('tmd3702\n')
        (d / 'sys/bus/iio/devices/iio:device9/in_proximity_raw').write_text('300\n')
        (d / 'panel').write_text('enabled\n')
        (d / 'sys/class/drm/card0-DSI-1/enabled').symlink_to(d / 'panel')
        (d / 'asound/pcm0p/sub0/status').write_text('closed\n')
        (d / 'stub').write_text(STUB.replace('@D@', str(d)))
        (d / 'stub').chmod(0o755)
        names = 'runuser uname udevadm busctl dmesg amixer pulseaudio pactl paplay chown journalctl systemd-inhibit'.split()
        for n in names:
            (d / 'bin' / n).symlink_to(d / 'stub')
        def put(src, name, extra=''):
            t = src.read_text().replace('/tmp/handson', str(d / 'h')).replace('/sys/', f'{d}/sys/').replace('/proc/asound/card0', f'{d}/asound')
            (d / 'h' / name).write_text(t + extra)
        put(HANDSON / 'phone/lib.sh', 'lib-base.sh', ''.join(f'{n}() {{ {d}/bin/{n} "$@"; }}\n' for n in ('uname', 'dmesg', 'chown')))
        put(HANDSON / 'phone/audio.sh', 'audio.sh')
        for f in ('lib.sh', 'x14.sh', 'plug.sh', 'rotation.sh'):
            put(KIT / 'phone' / f, f)
        (d / 'h/tone.py').write_text("print('tone')")
        (d / 'h/plug_watch.py').write_text(
            'import signal, sys, time\nsignal.signal(15, lambda *a: sys.exit(0))\nt = time.clock_gettime(7)\n'
            "open(sys.argv[1] + '/jack.txt', 'w').write(f'{t} sw 1\\n{t} ctl 1\\n{t} irq 1 0 5\\n')\ntime.sleep(60)\n")
        p = subprocess.run([*shell, str(d / 'h' / script), part], capture_output=True, text=True, timeout=60, check=False,
                           env={**os.environ, 'PATH': f'{d}/bin:{os.environ["PATH"]}', 'SCALE': '0.4', 'DRY': '1', **(env or {})})
        out = d / 'h' / part
        return p.returncode, (out / 'marks.txt').read_text(), out, d

    SHELLS = (['dash'], ['busybox', 'sh'])

    def test_quiet(self):
        for sh in self.SHELLS[1:]:
            with self.subTest(sh):
                rc, marks, out, _ = self.run_round(sh, 'quiet')
                self.assertEqual(rc, 0, marks)
                self.assertEqual(len(re.findall(r'pccue 1 (Pull the audio plug out|Push the plug back in)', marks)), 4)
                self.assertIn('watcher rc=0', marks)
                self.assertIn('VERDICT: no action seen', judge('quiet', out))

    def test_prox_puts_the_panel_back(self):
        for sh in self.SHELLS[1:]:
            with self.subTest(sh):
                rc, marks, out, d = self.run_round(sh, 'prox', {'SCALE': '0.5'})
                self.assertEqual(rc, 0, marks)
                self.assertIn('set-property', (d / 'calls').read_text())
                self.assertEqual((d / 'panel').read_text(), 'enabled\n')
                self.assertRegex(marks, r'panel disabled[\s\S]*panel enabled\n[\d.]+ end\n')
                self.assertIn('VERDICT: no action seen', judge('prox', out))

    def test_tone_and_its_cap(self):
        for sh in self.SHELLS:
            with self.subTest(sh):
                rc, marks, *_ = self.run_round(sh, 'tone')
                self.assertEqual(rc, 0, marks)
                self.assertIn('tone 100 off rc=0', marks)
                self.assertIn('restored volume', marks)
                rc, marks, _, d = self.run_round(sh, 'tone', {'RAW': '121,96'})
                self.assertEqual(rc, 1)
                self.assertIn('refused: HPOUT1 raw 121', marks)
                self.assertNotIn('paplay', (d / 'calls').read_text())

    def test_refusals(self):
        self.assertIn('refused: not a riverX14', self.run_round(['dash'], 'quiet', {'RELEASE': '7.1.3-riverX12-g1'})[1])
        self.assertIn('refused: not a riverX14', self.run_round(['dash'], 'plug', {'RELEASE': '7.1.3-riverX12-g1'}, 'plug.sh')[1])

    def test_unlock(self):
        self.assertNotIn('refused', self.run_round(['dash'], 'unlock', {'DRY': '0'})[1])
        self.assertNotIn('refused', self.run_round(['dash'], 'unlock', {'LOCKED': 'true'})[1])

    def test_plug_runs_with_the_new_cues(self):
        rc, marks, out, _ = self.run_round(['busybox', 'sh'], 'plug', {'HOLD': '1', 'CYCLES': '1'}, 'plug.sh')
        self.assertEqual(rc, 0, marks)
        self.assertIn('pccue 1 Pull the audio plug out', marks)
        self.assertRegex((out / 'buzz-times.txt').read_text(), r'^[\d.]+ 1 pull 1\n[\d.]+ 1 push 1\n[\d.]+ 2 done\n$')

    def test_derived_files_differ_only_as_meant(self):
        for f, most in (('plug.sh', 12), ('rotation.sh', 14)):
            a, b = ((p / f).read_text().splitlines() for p in (HANDSON / 'phone', KIT / 'phone'))
            self.assertLessEqual(len(set(b) - set(a)), most)


class Judge(unittest.TestCase):
    def folder(self, **files):
        d = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for k, v in files.items():
            (d / (k + '.txt')).write_text(v)
        return d

    AUDIO = ('1.0 saved profile=HiFi (Headphones, Mic) default=s flat-volumes=no\n2.0 volume 80 sink=52428 raw=96,96 max=120\n'
             '2.1 tone 80 on\n8.1 tone 80 off rc=0\n10.0 volume 100 sink=65536 raw={raw} max=120\n10.1 tone 100 on\n16.1 tone 100 off rc=0\n'
             '17.0 restored profile HiFi (Headphones, Mic)\n17.1 after profile=HiFi (Headphones, Mic) default=s volume=1 mute=0\n18.0 end\n')

    def tone(self, low, high, raw='120,120', left_only=False):
        d = self.folder(marks=self.AUDIO.format(raw=raw))
        t = np.arange(48000 * 24) / 48000
        x = np.random.default_rng(1).normal(0, 1e-5, (len(t), 2))
        for start, level in ((5, low), (13, high)):
            on = (t >= start) & (t < start + 6)
            x[on, :1 if left_only else 2] += (10 ** (level / 20) * 2 ** 0.5 * np.sin(2 * np.pi * 997 * t[on]))[:, None]
        with wave.open(str(d / 'linein.wav'), 'wb') as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(48000)
            w.writeframes((x * 32767).astype('<i2').tobytes())
        return judge('tone', d)

    def test_tone(self):
        self.assertIn('VERDICT: PASS', self.tone(-42.8, -36))
        self.assertIn('NOT PASSED', self.tone(-42.8, -42.8))
        self.assertIn('NOT PASSED', self.tone(-50, -44))
        self.assertIn('0 of 2 tones', self.tone(-42.8, -36, left_only=True))
        self.assertIn('NOT PASSED: 100 %: HPOUT1 at 121,121', self.tone(-42.8, -36, raw='121,121'))

    def quiet(self, miss=(), dry=0):
        cues = [(10, 'pull 1', 0), (19, 'push 1', 1), (28, 'pull 2', 0), (37, 'push 2', 1)]
        marks = f'1.0 start quiet dry={dry}\n' + ''.join(f'{t}.0 cue 1 {n}\n{t}.5 pcm open 0\n' for t, n, _ in cues) + '46.0 cue 2 done\n47.0 end\n'
        jack = '5.0 sw 1\n5.0 ctl 1\n5.0 irq 1 0 3\n'
        jack += ''.join(f'{t + 3}.0 sw {v}\n{t + 3}.0 ctl {v}\n' for t, n, v in cues if n not in miss and not dry)
        return judge('quiet', self.folder(marks=marks, jack=jack + f'45.0 irq {1 if dry else 5} 0 9\n'))

    def test_quiet(self):
        self.assertIn('VERDICT: PASS: 4 of 4', self.quiet())
        self.assertIn("not: ['pull 2']", self.quiet(miss=('pull 2', 'push 2')))
        self.assertIn('VERDICT: no action seen', self.quiet(dry=1))

    def prox(self, away, cover, hover, back=None, dry=0):
        marks = f'1.0 start prox dry={dry}\n1.0 near-level 150\n' + ''.join(
            f'{10 * (i + 1)}.0 win {n}\n' for i, n in enumerate(('away-1', 'cover', 'hover', 'away-2', 'end'))) + '51.0 end\n'
        levels = (away, cover, hover, back or away)
        lines = [f'{10 + k / 5:.2f} {levels[k // 50] + (k * 7) % 11 - 5}\n' for k in range(200)]
        return judge('prox', self.folder(marks=marks, prox=''.join(lines)))

    def test_prox(self):
        self.assertRegex(self.prox(60, 3000, 400), r'level 150 fits too\n(?s:.*)VERDICT: PASS: near level 1[56]\d \(from hover\)')
        self.assertRegex(self.prox(500, 5000, 520), r'does NOT fit(?s:.*)too weak(?s:.*)PASS: near level 15\d\d \(from cover\)')
        self.assertIn('NOT PASSED: a covered sensor', self.prox(100, 103, 101))
        self.assertIn('NOT PASSED: the free reading', self.prox(100, 3000, 900, back=400))
        self.assertIn('VERDICT: no action seen', self.prox(780, 780, 780, dry=1))

    def vib(self, wrong=0, rattle='down', dry=0, bst=0x5b):
        seen = [{'at_ms': 41, 'kicking': 1, 'bstcfg': bst, 'gain': 25}, {'at_ms': 181, 'kicking': 0, 'bstcfg': 0x0b, 'gain': 11}]
        s = f'1 start vib dry={dry}\n2 status {json.dumps(seen)}\n'
        for n, o in enumerate(('02', '20', '20', '02'), 1):
            a = 'none' if dry else {'02': 'down', '20': 'up'}[o] if n > wrong else 'none'
            s += f'{n + 2} pair {n} order {o}\n{n + 2} answer {n} {a}\n'
        return judge('vib', self.folder(marks=s + f'8 rattle {rattle}\n9 keep up\n10 drive at the end 0\n11 end\n'))

    def test_vib(self):
        self.assertIn('VERDICT: PASS: FELT, 4 of 4; every day: yes', self.vib())
        for bad in (self.vib(wrong=1), self.vib(rattle='up'), self.vib(rattle='none'), self.vib(bst=0x0b)):
            self.assertIn('NOT PASSED', bad)
        self.assertIn('VERDICT: no action seen', self.vib(dry=1))

    @unittest.skipUnless((HANDSON / 'results').exists(), 'no earlier results')
    def test_the_reused_analysers_on_earlier_rounds(self):
        rot, plug = (sorted((HANDSON / 'results').glob(p)) for p in ('rotation-20261218T18*', 'plug-20261219*'))
        self.assertIn('display never rotated', judge('rotation', rot[-1]))
        self.assertIn('VERDICT: no action seen (rehearsal, dry=1)', judge('plug', plug[-1]))


@unittest.skipUnless((KIT / 'phone.py').exists(), 'no kit')
class PhoneSide(unittest.TestCase):
    def module(self):
        d = Path(self.enterContext(tempfile.TemporaryDirectory()))
        shutil.copy(KIT / 'phone.py', d)
        shutil.copy(ROOT / 'build/riverX12/accept-phone.py', d / 'x12.py')
        shutil.copy(HANDSON / 'phone/plug_watch.py', d)
        return load(d / 'phone.py', 'x14_phone')

    def jack(self, switch=1, control=1, log='headphone jack: plug in (0x29)', fired=1, clamp='0014'):
        m = self.module()
        watch = mock.Mock(jack_event=lambda: '/dev/null', switch_state=lambda fd: switch, irqs=lambda t: [fired, 0, 9])
        files = {'/proc/interrupts': '110: 1 madera IRQ 10 Edge JACKDET rise\n111: 0 madera IRQ 11 Edge JACKDET fall',
                 'R': f'02c6: {clamp}\n02d3: 0001\n1886: XXXX'}
        with mock.patch.multiple(m, load=lambda n: watch, card_control=lambda n: control, read=lambda p, d='': files[p],
                                 glob=mock.Mock(glob=lambda p: ['R'])), mock.patch.object(m.x12, 'run', lambda *a: (0, log)), \
                mock.patch('builtins.print'):
            m.jack('1')
        return m.x12.failed

    def test_jack(self):
        self.assertFalse(self.jack())
        for k in ({'switch': 0}, {'control': 0}, {'log': 'headphone jack: plug out (0x1a)'}, {'fired': 11}, {'clamp': '0010'}):
            self.assertTrue(self.jack(**k), k)

    def parts(self, **change):
        m = self.module()
        # /q is the PMI632's regulator of the same name, always off
        files = {'/q/name': 'l10', '/q/state': 'disabled', '/q/microvolts': '2800000', '/q/num_users': '0',
                 '/r/name': 'l10', '/r/state': 'enabled', '/r/microvolts': '3000000', '/r/num_users': '1', '/p/in_proximity_raw': '640',
                 '/sys/module/aw8695/parameters/aw8691_drive': '0', '/s': 'drive=0 playing=0 kicking=0 boosted=0 fault=0', **change}
        found = lambda p: ['/q/name', '/r/name'] if 'regulator' in p else ['/s']      # noqa: E731
        with mock.patch.multiple(m, read=lambda p, d='': files[p], glob=mock.Mock(glob=found)), \
                mock.patch.object(m.x12, 'sensor', lambda n: '/p'), mock.patch('builtins.print'), \
                mock.patch.object(m.os.path, 'realpath', lambda p: p.replace('/r', '/remoteproc:smd-edge:rpm-requests:regulators')):
            m.parts()
        return m.x12.failed

    def test_parts(self):
        self.assertFalse(self.parts())
        for k in ({'/r/state': 'disabled'}, {'/r/microvolts': '2800000'}, {'/p/in_proximity_raw': ''}, {'/s': ''},
                  {'/sys/module/aw8695/parameters/aw8691_drive': '2'}):
            self.assertTrue(self.parts(**k), k)

    def vib_round(self, answers):
        m = load(KIT / 'phone/x14_vib.py')
        m.OUT = str(Path(self.enterContext(tempfile.TemporaryDirectory()), 'vib'))
        seen = [{'at_ms': 41, 'kicking': 1, 'bstcfg': 0x5b, 'gain': 25}, {'at_ms': 181, 'kicking': 0, 'bstcfg': 0x0b, 'gain': 11}]
        played = []
        def play(*a):
            if answers is None:
                raise RuntimeError('the chip\nreports a fault')
            played.append(a)
            return json.dumps(seen)
        given = iter(answers or [])
        def answer(_keys, _s):
            a = next(given)
            return {'right': 'down' if played[-1][1] == '02' else 'up'}.get(a, a)
        real = open
        def fake_open(p, *a, **k):
            return real('/dev/null' if 'aw8691_drive' in str(p) else p, *a, **k)
        with mock.patch.multiple(m, play=play, answer=answer, volume_keys=lambda: [1, 2]), mock.patch('time.sleep'), \
                mock.patch('signal.signal'), mock.patch('builtins.open', fake_open):
            rc = m.run()
        text = Path(m.OUT, 'marks.txt').read_text()
        Path(m.OUT, 'marks.txt').write_text(text.replace('drive at the end ', 'drive at the end 0'))
        return rc, text, judge('vib', m.OUT)

    def test_vibration_round(self):
        rc, _, said = self.vib_round(['right'] * 4 + ['down', 'down'])
        self.assertEqual(rc, 0)
        self.assertIn('PASS: FELT, 4 of 4; every day: no', said)
        rc, text, said = self.vib_round(None)
        self.assertEqual(rc, 1)
        self.assertIn('pccue 3', text)
        self.assertIn('drive at the end', text)
        self.assertIn('NOT PASSED: refused: the chip reports a fault', said)

    def test_volume_keys(self):
        m = load(KIT / 'phone/x14_vib.py')
        self.assertTrue(m.has_key('8000000000000 0', 115))
        self.assertFalse(m.has_key('8000000000000 0', 114))
        self.assertFalse(m.has_key('0', 115))
        r, w = os.pipe()
        os.set_blocking(r, False)
        self.addCleanup(os.close, r)
        self.addCleanup(os.close, w)
        os.write(w, struct.pack('qqHHi', 0, 0, 1, 115, 1))      # pressed before the question: ignored
        self.assertEqual(m.answer([r], 0.1), 'none')


# --- the PC scripts, with ssh, fastboot and the line-in replaced ---------------------------------
SSH = r'''#!/bin/bash
# The made-up phone. State: kernel in $F/kernel (none = down), files under $F/tmp
F=@F@
until [[ $1 == user@* ]]; do shift; done; shift; cmd=$*
[[ $cmd == 'sudo -S -p "" '* ]] && { read -r _pin; cmd=${cmd#'sudo -S -p "" '}; }
echo "$cmd" | head -n1 >> $F/calls
k=$(cat $F/kernel); [[ $k == none ]] && exit 255
file() { sed -E 's/.*cat > ([^;]*);.*/\1/' <<<"$cmd"; }
case $cmd in
  "uname -r") echo "$k" ;;
  'uname -r; echo'*) echo "$k"; echo "failed services: 0" ;;
  "reboot bootloader") echo none > $F/kernel; echo river > $F/fastboot; exit 255 ;;
  reboot) if [[ -e $F/sticks ]]; then echo none > $F/kernel; echo river > $F/fastboot; else echo @HOME@ > $F/kernel; fi; exit 255 ;;
  umask*) f=$F$(file); mkdir -p "${f%/*}"; cat > "$f"; sha256sum "$f" ;;
  'for m in'*) cat $F/busy 2>/dev/null; echo answered ;;
  *'phone.py '*) w=$(sed -E 's/.*phone.py ([a-z]+).*/\1/' <<<"$cmd"); r=0; [[ -e $F/fail-$w ]] && r=$(cat $F/fail-$w)
     [[ $r == 0 ]] && echo "ok   $w" || echo "FAIL $w"
     if [[ $cmd == *sleep.txt* ]]; then echo "helper-exit $r" > $F/sleep; else echo "helper-exit $r"; fi ;;
  "grep -q ^helper-exit"*) test -e $F/sleep ;;
  "cat /tmp/x14/sleep.txt") cat $F/sleep ;;
  "sed -n 's/^helper-exit"*) sed -n 's/^helper-exit //p' $F/sleep ;;
  dmesg) echo "[1.0] hello"; cat $F/dmesg 2>/dev/null; true ;;
  *--unit=x14-hands\ *) p=$(sed -E 's/.*handson\/(plug|rotation)\.sh.*/\1/; s/.*x14\.sh ([a-z]+).*/\1/; s/.*x14_vib.*/vib/' <<<"$cmd")
     mkdir -p $F/r/$p; printf '1.00 start %s dry=1\n2.00 pccue 1 Do it\n3.00 end\n' $p > $F/r/$p/marks.txt
     [[ -e $F/holds ]] && sed -i '/ end$/d' $F/r/$p/marks.txt
     [[ -e $F/locked && $p == unlock ]] && echo "2.5 refused: the lock screen is still there" >> $F/r/$p/marks.txt; true ;;
  *'tail -n +1 -f'*) p=$(sed -E 's/.*handson\/([a-z]+)\/marks.txt$/\1/' <<<"$cmd"); cat $F/r/$p/marks.txt; [[ -e $F/holds ]] && exec /bin/sleep 20; sleep 0.1 ;;
  "cd /tmp/handson/"*) p=$(sed -E 's/.*handson\/([a-z]+) .*/\1/' <<<"$cmd"); tar -C $F/r/$p -cf - . ;;
  "systemctl is-active x14-hands") echo inactive ;;
  "systemctl is-active --quiet river-usb-awake") test -e $F/awake || grep -q 'unit=river-usb-awake' $F/calls ;;
esac
'''
FASTBOOT = r'''#!/bin/bash
F=@F@; s=$(cat $F/fastboot); echo "fastboot $*" >> $F/calls
case $* in
  devices) [[ $s == none ]] || echo "x fastboot" ;;
  "getvar product") echo "product: $s" >&2 ;;
  "getvar current-slot") echo "current-slot: $(cat $F/slot 2>/dev/null || echo a)" >&2 ;;
  boot*lk2nd*) echo lk2nd-msm8953 > $F/fastboot ;;
  boot*) echo none > $F/fastboot; echo @RELEASE@ > $F/kernel ;;
  reboot) echo none > $F/fastboot; echo @HOME@ > $F/kernel ;;
esac
'''
LIB = (KIT / 'lib.sh').read_text() if (KIT / 'lib.sh').exists() else ''


@unittest.skipUnless(LIB and '@' not in re.search(r'^release=.*$', LIB, re.M)[0], 'the kit is not finished')
class Desk(unittest.TestCase):
    def setUp(self):
        self.t = t = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.f = f = t / 'phone'
        kit = t / 'build/riverX14'
        for p in (f, t / 'bin', kit, t / 'devices/river/fixes/awake', t / 'build/river-charger', t / 'scripts', t / 'build/handson/pc'):
            p.mkdir(parents=True)
        release, home = (re.search(rf'^{k}=(.*)$', LIB, re.M)[1] for k in ('release', 'home'))
        self.home, self.release = home, release
        for name, text in (('ssh', SSH), ('fastboot', FASTBOOT), ('sleep', '#!/bin/bash\n[[ $1 == 0* || $1 == 1 || $1 == 2 ]] && exec /bin/sleep 0.05\nexit 0\n'),
                           ('date', '#!/bin/bash\necho "run-$(/bin/date +%s%N)"\n'),
                           ('paplay', f'#!/bin/bash\necho paplay >> {f}/sound\n'), ('spd-say', f'#!/bin/bash\necho say >> {f}/sound\n'),
                           ('pgrep', f'#!/bin/bash\ncat {f}/other 2>/dev/null\n'), ('systemctl', '#!/bin/bash\nexit 3\n'), ('systemd-inhibit', '#!/bin/bash\nwhile [[ $1 == --* ]]; do shift; done\nexec "$@"\n')):
            (t / 'bin' / name).write_text(text.replace('@F@', str(f)).replace('@HOME@', home).replace('@RELEASE@', release))
            (t / 'bin' / name).chmod(0o755)
        # The kit is copied, everything else it reads is linked; no private file is used
        for n in ('lib.sh', 'acceptance.sh', 'hands.sh', 'phone.py', 'window.py', 'SHA256SUMS'):
            shutil.copy(KIT / n, kit / n)
        (kit / 'judge.py').write_text(f'import os\nw = os.sys.argv[1]\nprint("VERDICT: " + (open("{f}/verdict-" + w).read() if os.path.exists("{f}/verdict-" + w)'
                                      ' else "PASS" if w == "tone" else "no action seen (rehearsal, dry=1)"))\n')
        (t / 'judge-real').write_bytes((KIT / 'judge.py').read_bytes())
        (kit / 'out').symlink_to(KIT / 'out')
        (kit / 'phone').symlink_to(KIT / 'phone')
        # the made-up files have other sums than the recorded ones: leave them out here; the real list has its own test
        sums = (kit / 'SHA256SUMS').read_text().splitlines(True)
        made_up = ('judge.py', 'linein-during.sh', 'pc-linein-record.sh', 'river-battery-check.sh')
        (kit / 'SHA256SUMS').write_text(''.join(x for x in sums if not x.strip().endswith(made_up)))
        (t / 'devices/river/approvals').mkdir()
        self.record = t / 'devices/river/approvals/riverX14.md'
        self.record.write_text(f'| `SHA256SUMS`, test | | `{sha(kit / "SHA256SUMS")}` |\n')
        for p in ('artifacts', 'backups', 'tests'):
            (t / p).symlink_to(ROOT / p)
        (t / 'build/riverX12').symlink_to(ROOT / 'build/riverX12')
        (t / 'build/handson/phone').symlink_to(HANDSON / 'phone')
        for n in ('audiolib', 'analyse_plug', 'analyse_rotation'):
            (t / f'build/handson/pc/{n}.py').symlink_to(HANDSON / f'pc/{n}.py')
        shutil.copy(ROOT / 'build/river-charger/bite-sudo.py', t / 'build/river-charger')
        shutil.copy(ROOT / 'devices/river/fixes/awake/river-usb-awake.sh', t / 'devices/river/fixes/awake')
        (t / 'devices/river/private.md').write_text('- sudo PIN: `0000`\n')
        (t / 'scripts/river-battery-check.sh').write_text(f'#!/bin/bash\n[[ ! -e {f}/battery-low ]]\n')
        (t / 'scripts/pc-linein-record.sh').write_text('#!/bin/bash\necho line-in ok\n')
        (t / 'build/handson/pc/linein-during.sh').write_text(
            '#!/bin/bash\nmkdir -p $1; echo x > $1/linein.wav; echo x > $1/times.txt\nuntil [[ -e $1/stop ]]; do /bin/sleep 0.05; done\n')
        for p in ('scripts/river-battery-check.sh', 'scripts/pc-linein-record.sh', 'build/handson/pc/linein-during.sh'):
            (t / p).chmod(0o755)
        (f / 'kernel').write_text(home + '\n')
        (f / 'fastboot').write_text('none\n')

    def go(self, script, *args):
        p = subprocess.run([str(self.t / 'build/riverX14' / script), *args], capture_output=True, text=True, timeout=60, check=False,
                           stdin=subprocess.DEVNULL, env={**os.environ, 'PATH': f'{self.t}/bin:{os.environ["PATH"]}'})
        return p.returncode, p.stdout + p.stderr

    def state(self):
        return (self.f / 'kernel').read_text().strip()

    def calls(self):
        return (self.f / 'calls').read_text() if (self.f / 'calls').exists() else ''

    def test_acceptance_passes_and_comes_back(self):
        (self.f / 'awake').touch()
        (self.f / 'sticks').touch()     # the way back stops in Motorola's fastboot, as seen before
        rc, out = self.go('acceptance.sh')
        self.assertEqual(rc, 0, out)
        self.assertIn('RESULT: PASS', out)
        self.assertEqual(len(re.findall(r'^PASS ', out, re.M)), 11)
        self.assertIn('one fastboot reboot', out)
        self.assertIn('stay-awake helper runs again', out)
        self.assertEqual(self.state(), self.home)
        self.assertFalse((self.f / 'sound').exists())

    def test_acceptance_failures(self):
        for name, content, rc_want, text in (('fail-jack', '1', 1, 'FAIL jack '), ('fail-caps', '3', 3, 'STOP: the phone helper'),
                                             ('fail-boot', '1', 3, 'FAIL boot'), ('dmesg', '[9.0] tmd3702 7-0049: no vled supply\n', 3, 'no vled'),
                                             ('verdict-tone', 'NOT PASSED: x', 1, 'FAIL tone')):
            with self.subTest(name):
                (self.f / name).write_text(content)
                rc, out = self.go('acceptance.sh', '--stay')
                self.assertEqual(rc, rc_want, out)
                self.assertIn(text, out)
                self.assertIn('RESULT: FAIL', out)
                self.assertEqual(self.state(), self.home)       # also with --stay: a failed run comes back
                (self.f / name).unlink()

    def test_acceptance_refuses_before_any_restart(self):
        for name, content, why in (('busy', 'qcom_smbx\n', 'busy on the phone: qcom_smbx'), ('battery-low', '', 'battery check refused'),
                                   ('busy', 'river-handson.service\n', 'busy on the phone: river-handson'),
                                   ('other', '77 bash build/river-charge-own/own.sh go\n', 'another phone run is active')):
            with self.subTest(content):
                (self.f / name).write_text(content)
                rc, out = self.go('acceptance.sh')
                self.assertEqual(rc, 3, out)
                self.assertIn(why, out)
                self.assertNotIn('reboot', self.calls())
                (self.f / name).unlink()

    def test_wrong_slot_boots_nothing(self):
        (self.f / 'slot').write_text('b')
        rc, out = self.go('acceptance.sh')
        self.assertEqual(rc, 3, out)
        self.assertIn('slot is not a', out)
        self.assertNotIn('fastboot boot', self.calls())
        self.assertEqual(self.state(), self.home)

    def test_hands(self):
        rc, out = self.go('hands.sh', 'rehearse')
        self.assertEqual(rc, 3)
        self.assertIn('does not run riverX14', out)
        (self.f / 'kernel').write_text(self.release + '\n')
        (self.f / 'verdict-rotation').write_text('NOT PASSED (no action seen)')
        rc, out = self.go('hands.sh', 'rehearse')
        self.assertEqual(rc, 0, out)
        self.assertEqual(len(re.findall('^SUMMARY', out, re.M)), 5)
        self.assertIn('DRY=1', self.calls())
        self.assertFalse((self.f / 'sound').exists())
        rc, out = self.go('hands.sh', 'go', 'prox', 'vib')      # nobody acted: with a person that is a failure
        self.assertEqual(rc, 1, out)
        self.assertIn('paplay', (self.f / 'sound').read_text())
        (self.f / 'verdict-prox').write_text('PASS: near level 300 (from hover)')
        self.assertEqual(self.go('hands.sh', 'go', 'prox')[0], 0)
        (self.f / 'locked').touch()
        rc, out = self.go('hands.sh', 'go', 'rotation')
        self.assertEqual(rc, 1)
        self.assertIn('NOT RUN: refused: the lock screen', out)
        self.assertEqual(self.go('hands.sh', 'go', 'dance')[0], 2)
        self.assertEqual(self.go('hands.sh', 'back')[0], 0)
        self.assertEqual(self.state(), self.home)

    def test_ctrl_c(self):
        # As the terminal does it: the signal goes to every process of the group, tee and the recorder too
        (self.f / 'kernel').write_text(self.release + '\n')
        (self.f / 'holds').touch()
        for sig in (signal.SIGINT, signal.SIGHUP):
            with self.subTest(sig), (self.t / 'screen').open('w+') as screen:
                for n in ('calls', 'sound'):
                    (self.f / n).write_text('')
                p = subprocess.Popen([str(self.t / 'build/riverX14/hands.sh'), 'go', 'plug'], stdin=subprocess.DEVNULL, stdout=screen,
                                     stderr=screen, start_new_session=True, env={**os.environ, 'PATH': f'{self.t}/bin:{os.environ["PATH"]}'})
                try:
                    end = time.monotonic() + 20
                    while 'say' not in (self.f / 'sound').read_text() and time.monotonic() < end:
                        time.sleep(0.05)
                    time.sleep(0.5)
                    os.killpg(p.pid, sig)
                    rc = p.wait(20)
                    time.sleep(1)
                    left = subprocess.run(['/usr/bin/pgrep', '-a', '-g', str(p.pid)], capture_output=True, text=True, check=False).stdout
                finally:
                    try:
                        os.killpg(p.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                screen.seek(0)
                out = screen.read()
                log = max((self.t / 'build/riverX14').glob('hands-*/run.log')).read_text()
                self.assertIn('systemctl stop x14-hands', self.calls())
                self.assertNotIn('linein-during', left)
                self.assertEqual((self.f / 'sound').read_text().split(), ['paplay', 'say', *['paplay'] * 3, 'say'], out)
                self.assertIn('pccue 3 Stopped', out)
                self.assertIn('pccue 3 Stopped', log)
                self.assertEqual(rc, 3)
                self.assertEqual(left, '')

    def test_a_changed_file_stops_the_kit(self):
        with (self.t / 'build/riverX14/phone.py').open('a') as f:
            f.write('#\n')
        rc, out = self.go('acceptance.sh', '--check')
        self.assertEqual(rc, 1, out)
        self.assertIn('not the recorded one', out)
        self.assertEqual(self.go('hands.sh', 'back')[0], 1)
        sums = self.t / 'build/riverX14/SHA256SUMS'     # new sums without a new record do not help
        sums.write_text(re.sub(r'\w+(  build/riverX14/phone.py)', sha(self.t / 'build/riverX14/phone.py') + r'\1', sums.read_text()))
        rc, out = self.go('acceptance.sh', '--check')
        self.assertEqual(rc, 1, out)
        self.assertIn('SHA256SUMS is not the one in', out)
        self.assertEqual(self.calls(), '')
        self.record.write_text(f'| `SHA256SUMS`, test | | `{sha(sums)}` |\n')
        rc, out = self.go('acceptance.sh', '--check')
        self.assertEqual(rc, 0, out)
        self.assertIn('audio services are stopped', out)

    def test_the_real_sums_and_record(self):
        lines = [x.split() for x in (KIT / 'SHA256SUMS').read_text().splitlines()]
        for want, name in lines:
            self.assertEqual(sha(ROOT / name), want, name)
        self.assertIn(f'| `{sha(KIT / "SHA256SUMS")}` |', (ROOT / 'devices/river/approvals/riverX14.md').read_text())
        names = {n for _, n in lines}       # every script that the PC scripts name is in the list
        text = ''.join((KIT / n).read_text() for n in ('lib.sh', 'acceptance.sh', 'hands.sh'))
        for n in re.findall(r'(?<![\w/$])(?:build|scripts|tests|devices)/[\w./-]+\.(?:py|sh)', text):
            self.assertIn(n, names)


if __name__ == '__main__':
    unittest.main()
