#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The amplifier code of riverX18 on the PC: all tests of tests/river-x17/test_driver.py, and the two corrections:
the driver removed during playback, and a mute that fails at a change of source, at the stop and at the end.
riverX17's own code must fail these, so that the tests are known to see the mistakes.
Usage: python3 -I -B tests/river-x18-sound/test_driver.py"""
import difflib
import importlib.util
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('x17_driver', ROOT / 'tests/river-x17/test_driver.py')
x = importlib.util.module_from_spec(spec)
spec.loader.exec_module(x)
BEFORE, x.NEW = x.NEW, ROOT / 'build/riverX18-sound/linux'
PATCH = ROOT / 'build/riverX18/riverX18.patch'
CALLS16, AMP17 = ROOT / 'build/riverX16-voice/riverX16.patch', ROOT / 'build/riverX17-sound/linux'     # the two sources that riverX18 joins
GLUE = r'''
#define kfree(p) do { } while (0)
static void pm_runtime_get_sync(struct device *d) { }
static void pm_runtime_dont_use_autosuspend(struct device *d) { }
static void pm_runtime_disable(struct device *d) { }
static void pm_runtime_put_noidle(struct device *d) { }
#define regulator_bulk_disable(n, s) printf("supplies off\n")
#define gpiod_set_value_cansleep(g, v) printf("reset line\n")
static int cs35l41_safe_reset(struct regmap *m, enum cs35l41_boost_type b) { printf("chip reset\n"); *at(0x2014) = 0; return 0; }
'''
program, MAIN = x.program, x.MAIN.replace('		OP("fix") fault = "";', '		OP("fix") fault = "";\n		OP("nomute") fault = "no mute";\n		OP("gone") fault = "bus gone";\n		OP("unbind") cs35l41_remove(&chip);')
assert MAIN != x.MAIN


def with_remove(tree):
    x.MAIN = GLUE + x.function((tree / x.AMP).read_text(), 'cs35l41_remove') + MAIN
    return program(tree)


x.program = with_remove


class Driver(x.Driver):
    def order(self, out, *words):
        lines = out.splitlines()
        at = -1
        for w in words:
            self.assertIn(w, lines[at + 1:], out)
            at = lines.index(w, at + 1)

    def check_unbind(self, play, ops=('load', 'dsp', 'start', 'look')):
        out = play('new', '', 'clock', 'option', *ops, 'unbind')
        end = out[out.rindex('ctl HALO_HEARTBEAT'):]
        self.order(end, 'w 2024=10', 'w 2014=0', 'core stops', 'chip reset')
        self.assertNotIn('w 2024=0', end)
        self.assertNotIn('HEARD', out)
        self.assertNotIn('ERR', out)

    def test_driver_removed_during_playback(self):
        self.check_unbind(self.play)

    def test_driver_removed_during_playback_past_the_firmware(self):
        out = self.play('new', '', 'clock', 'option', 'start', 'unbind')
        end = out[out.index('INFO amp start'):]
        self.order(end, 'w 2024=10', 'w 2014=0', 'chip reset')
        self.assertNotIn('w 2024=0', end)

    def test_card_removed_during_playback(self):
        out = self.on('load', 'dsp', 'start', 'remove')
        end = out[out.index('INFO amp start'):]
        self.order(end, 'w 2024=10', 'w 2014=0', 'core stops', 'w 2024=0')      # lifted only after the power was off
        self.assertEqual(end.count('w 2024=0'), 1)

    def test_no_mute_at_the_end(self):
        out = self.play('new', '', 'clock', 'option', 'load', 'dsp', 'start', 'look', 'nomute', 'unbind')
        self.order(out, 'w 2014=1', 'w 2014=0', 'core stops', 'chip reset')
        self.assertRegex(out, r'ERR amp firmware: no mute at the end \(-5\), speaker switched off')
        self.assertNotIn('HEARD', out)

    def test_both_ways_in_turn(self):
        """As the session plays: today's way with the firmware loaded and awake before, then the firmware again"""
        out = self.on('load', 'asp', 'start', 'stop', 'dsp', 'start', 'look', 'stop', 'asp', 'start', 'stop', 'dsp', 'start', 'look', 'stop')
        self.assertEqual(out.count('through the firmware, not muted'), 2)
        self.assertEqual(out.count('INFO amp start: 4c00=8'), 2)
        self.assertEqual(out.count('no firmware in the path, not muted'), 4)
        self.assertNotIn('ERR', out)
        self.assertNotIn('WARN', out)

    def check_source(self, play):
        for ops, new in ((('load', 'start', 'nomute', 'dsp'), 'w 4c00=32'), (('start', 'nomute', 'dsp'), 'w 4c00=32'), (('load', 'dsp', 'start', 'nomute', 'asp'), 'w 4c00=8')):
            out = play('new', '', 'clock', 'option', *ops)
            self.order(out, 'w 2014=1', 'w 2014=0', new)            # off before the source changes
            self.assertRegex(out, r'ERR amp source changed during playback: no mute \(-5\), speaker switched off')
            self.assertNotIn('muted until the next start', out)
            self.assertNotIn('HEARD', out)
            self.assertIn('enable 0', out.splitlines()[-1])
            again = play('new', '', 'clock', 'option', *ops, 'fix', 'stop', 'start', 'stop')
            self.assertNotIn('HEARD', again)
            self.assertIn('amp 0 enable 0', again.splitlines()[-1])

    def test_no_mute_at_a_source_change(self):
        self.check_source(self.play)

    def test_no_mute_at_the_stop(self):
        out = self.play('new', '', 'clock', 'option', 'load', 'dsp', 'start', 'look', 'nomute', 'stop')
        self.order(out, 'w 2018=3721', 'w 2014=0', 'w 2018=3720')       # power off comes before the amplifier's own switch
        self.assertRegex(out, r'ERR amp firmware: no mute at the stop \(-5\), speaker switched off until the firmware is started again')
        self.assertNotIn('w 13020=1', out)
        self.assertNotIn('HEARD', out)
        again = self.play('new', '', 'clock', 'option', 'load', 'dsp', 'start', 'nomute', 'stop', 'fix', 'start', 'stop', 'unload', 'load', 'start')
        self.assertIn('the firmware had a fault before, speaker stays off', again)
        self.assertIn('not muted', again.split('== start')[-1])

    def test_a_dead_bus_is_said(self):
        for op, words in (('stop', 'no mute at the stop'), ('unbind', 'no mute at the end'), ('asp', 'no mute')):
            out = self.play('new', '', 'clock', 'option', 'load', 'dsp', 'start', 'look', 'gone', op)
            self.assertRegex(out, words + r' \(-5\), speaker NOT shown to be off')

    def test_the_mistakes_of_riverX17_are_seen(self):
        with tempfile.TemporaryDirectory() as d:
            source, binary = Path(d) / 'x17.c', Path(d) / 'x17'
            source.write_text(with_remove(BEFORE))
            subprocess.run(['cc', '-std=gnu11', '-w', '-I', str(x.HERE), '-o', str(binary), str(source)], check=True)

            def play(_which, fault, *ops):
                return subprocess.run([str(binary), fault, *ops], capture_output=True, text=True, timeout=30).stdout
            for check in (self.check_unbind, self.check_source):
                with self.assertRaises(AssertionError):
                    check(play)
            self.assertIn('HEARD', play('', '', 'clock', 'option', 'load', 'dsp', 'start', 'unbind'))


def changed(tree):
    out = subprocess.run(['git', '-C', str(tree), 'status', '--porcelain'], capture_output=True, text=True, check=True).stdout
    return {n[3:] for n in out.splitlines()}


def delta(old, new):
    """Lines that go and come, without the comment at the top of the file"""
    d = [n for n in difflib.unified_diff(old.read_text().splitlines(), new.read_text().splitlines(), lineterm='', n=0) if n[:3] not in ('---', '+++') and n[:2] != '@@']
    return sorted(n for n in d if n.strip('+- ') and not n[1:].startswith('//'))


class Source(x.Source):
    @classmethod
    def setUpClass(cls):
        """riverX16's files, made again from riverX15's and the reviewed patch"""
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.calls = Path(cls.temp.name)
        cls.names16 = set(re.findall(r'^\+\+\+ b/(\S+)', CALLS16.read_text(), re.M))
        for name in cls.names16:
            (cls.calls / name).parent.mkdir(parents=True, exist_ok=True)
            (cls.calls / name).write_bytes((x.OLD / name).read_bytes())
        subprocess.run(['patch', '-s', '-p1', '-d', str(cls.calls), '-i', str(CALLS16)], check=True)

    def test_only_these_files(self):
        self.assertTrue(self.git('rev-parse', 'HEAD').startswith(x.BASE))
        self.assertEqual(changed(x.NEW), self.names16 | changed(AMP17))
        self.assertEqual(self.git('diff', x.BASE), PATCH.read_text())

    def test_each_file_is_one_of_the_two(self):
        for name in changed(AMP17) - {x.CARD}:
            self.assertEqual((AMP17 / name).read_bytes(), (x.NEW / name).read_bytes(), name)
        for name in self.names16 - {x.CARD}:
            self.assertEqual((self.calls / name).read_bytes(), (x.NEW / name).read_bytes(), name)

    def test_card(self):
        """The one file that both change: riverX17's lines come on top of riverX16's, and nothing else"""
        self.assertEqual(changed(AMP17) & self.names16, {x.CARD})
        self.assertEqual(delta(self.calls / x.CARD, x.NEW / x.CARD), delta(x.OLD / x.CARD, AMP17 / x.CARD))
        self.assertEqual(delta(AMP17 / x.CARD, x.NEW / x.CARD), delta(x.OLD / x.CARD, self.calls / x.CARD))
        text = (x.NEW / x.CARD).read_text()
        for name, value in (('RIVER_SPK_DIG_VOL_MAX', 817), ('RIVER_SPK_ANA_VOL_MAX', 8), ('RIVER_AIF1TX_VOL_MAX', 32)):
            self.assertRegex(text, rf'#define {name}\s+{value}\n')
        self.assertIn('static bool amp_fw;\nmodule_param(amp_fw, bool, 0444);', text)

    def test_untouched(self):
        for name in ('sound/soc/codecs/wm_adsp.c', 'drivers/firmware/cirrus/cs_dsp.c', x.LIB, 'drivers/i2c/busses/i2c-qup.c'):
            self.assertEqual((x.OLD / name).read_bytes(), (x.NEW / name).read_bytes(), name)


if __name__ == '__main__':
    unittest.main()
