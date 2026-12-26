#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Run the amplifier code of riverX15 and riverX17 on the PC against a made-up amplifier (stand_in.h) and compare them.

Usage: python3 -B tests/river-x17/test_driver.py      needs a C compiler and the two source trees; skipped without them
Without the option riverX17 must do the same bus accesses as riverX15, in the same order. With it: stock's order, and never a
sound that the protection firmware has not let through ("HEARD"), whatever goes wrong.
"""
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OLD, NEW = ROOT / 'build/riverX15/linux', ROOT / 'build/riverX17/linux'
BASE = 'dfd7223a42f1'
AMP, LIB, CARD = 'sound/soc/codecs/cs35l41.c', 'sound/soc/codecs/cs35l41-lib.c', 'sound/soc/qcom/river-madera.c'
CHANGED = {AMP, 'sound/soc/codecs/cs35l41.h', CARD, 'include/sound/cs35l41.h'}

MAIN = r'''
static struct cs35l41_private chip;
static struct device dev;
static struct regmap map;
static struct snd_soc_component comp = { &chip };
static struct snd_soc_dapm_context dapm = { &comp };
static struct snd_soc_dapm_widget w = { &dapm };
static bool playing, dsp_on;

static void ev(int (*f)(struct snd_soc_dapm_widget *, struct snd_kcontrol *, int), int flags, int event)
{
	int ret = flags & event ? f(&w, NULL, event) : 0;

	if (ret)
		printf("event failed %d\n", ret);
}
static void reg(unsigned int r, unsigned int set, unsigned int clear) { regmap_write(&map, r, (*at(r) & ~clear) | set); }
static void dsp_up(void)
{
	ev(cs35l41_dsp_preload_ev, 5, SND_SOC_DAPM_PRE_PMU);
	if (!chip.dsp.cs_dsp.booted && !IS("no file"))
		load(&chip.dsp), chip.dsp.preloaded = false;
	reg(CS35L41_PWR_CTRL2, 0x3700, 0);
	ev(cs35l41_dsp_audio_ev, DSP_FLAGS, SND_SOC_DAPM_POST_PMU);
	dsp_on = true;
}
/* The order of soc-dapm.c: DSP1 before Main AMP both ways, the preloader last on the way down */
static void start(void)
{
	printf("== start\n");
	playing = true;
	if (*at(CS35L41_DAC_PCM1_SRC) == 0x32)
		dsp_up();
	ev(cs35l41_main_amp_event, AMP_FLAGS, SND_SOC_DAPM_PRE_PMU);
	reg(CS35L41_PWR_CTRL2, 1, 0);
	ev(cs35l41_main_amp_event, AMP_FLAGS, SND_SOC_DAPM_POST_PMU);
}
static void stop(void)
{
	printf("== stop\n");
	if (dsp_on)
		ev(cs35l41_dsp_audio_ev, DSP_FLAGS, SND_SOC_DAPM_PRE_PMD);
	ev(cs35l41_main_amp_event, AMP_FLAGS, SND_SOC_DAPM_PRE_PMD);
	reg(CS35L41_PWR_CTRL2, 0, 1);
	ev(cs35l41_main_amp_event, AMP_FLAGS, SND_SOC_DAPM_POST_PMD);
	reg(CS35L41_PWR_CTRL2, 0, 0x3700);
	if (dsp_on)
		ev(cs35l41_dsp_preload_ev, 5, SND_SOC_DAPM_PRE_PMD);
	playing = dsp_on = false;
}
static void source(unsigned int val)
{
	SOURCE_EVENT
	reg(CS35L41_DAC_PCM1_SRC, val, 0xffffffff);
	if (playing && val == 0x32 && !dsp_on)
		dsp_up();
}
static void interrupt(int n, unsigned int bit)
{
	*at(CS35L41_IRQ1_STATUS1 + 4 * n) |= bit;
	if (bit & ~*at(CS35L41_IRQ1_MASK1 + 4 * n))
		printf("irq returns %d\n", cs35l41_irq(1, &chip));
	else
		printf("irq masked\n");
}
int main(int argc, char **argv)
{
	int i;

	chip.dev = &dev; chip.regmap = &map; chip.hw_cfg.bst_type = CS35L41_INT_BOOST;
	*at(CS35L41_DAC_PCM1_SRC) = 8; *at(CS35L41_DSP1_RX6_SRC) = 0x29; *at(CS35L41_PWR_CTRL2) = 0x20;
	*at(CS35L41_IRQ1_MASK1) = CS35L41_INT1_MASK_DEFAULT;
	*at(CS35L41_IRQ1_MASK2) = *at(CS35L41_IRQ1_MASK3) = *at(CS35L41_IRQ1_MASK4) = *at(CS35L41_IRQ2_MASK2) = 0xffffffff;
	fault = argv[1];
	for (i = 2; i < argc; i++) {
		char *op = argv[i];
#define OP(x) else if (!strcmp(op, x))
		if (!strcmp(op, "clock")) printf("ret %d\n", cs35l41_component_set_sysclk(&comp, 0, 0, 1536000, 0));
		OP("option") printf("ret %d\n", cs35l41_component_set_sysclk(&comp, 0x5258, 0, 0, 0));
		OP("load") load(&chip.dsp);
		OP("unload") { chip.dsp.preloaded = false; ev(cs35l41_dsp_preload_ev, 5, SND_SOC_DAPM_PRE_PMD); }
		OP("start") start();
		OP("stop") stop();
		OP("dsp") source(0x32);
		OP("asp") source(0x08);
		OP("look") { struct delayed_work *q = queued; printf("== look\n"); usleep_range(500000, 0); queued = NULL; if (q) q->work.f(&q->work); }
		OP("crash") fw.dead = true;
		OP("violation") *at(0x2bc310c) = 0x00020000;
		OP("watchdog") interrupt(1, BIT(4));
		OP("short") interrupt(0, 0x80000000);
		OP("suspend") printf("suspend %d\n", cs35l41_runtime_suspend(&dev));
		OP("resume") printf("resume %d\n", cs35l41_runtime_resume(&dev));
		OP("remove") cs35l41_component_remove(&comp);
		OP("fix") fault = "";
		else { printf("unknown %s\n", op); return 2; }
	}
	printf("== end muted %d amp %d enable %d input6 %x mask2 %x work %d\n", !!(*at(0x2024) & 0x10), *at(0x2018) & 1, *at(0x2014) & 1, *at(0x4c54), *at(0x10114), !!queued);
	return 0;
}
'''
GLUE = r'''
static int cs35l41_exit_hibernate(struct device *d, struct regmap *m) { printf("EXIT HIBERNATE\n"); return 0; }
static int cs35l41_enter_hibernate(struct device *d, struct regmap *m, enum cs35l41_boost_type b) { printf("ENTER HIBERNATE\n"); return 0; }
static int cs35l41_test_key_unlock(struct device *d, struct regmap *m) { return 0; }
static int cs35l41_test_key_lock(struct device *d, struct regmap *m) { return 0; }
static int cs35l41_init_boost(struct device *d, struct regmap *m, struct cs35l41_hw_cfg *h) { return 0; }
static void *dev_get_drvdata(struct device *d);
'''


def between(text, a, b):
    i = text.index(a)
    return text[i:text.index(b, i)]


def function(text, name):
    return re.search(rf'^(?:static )?[a-z][^\n;=]*\b{name}\([^;{{]*\)\n\{{.*?^\}}\n', text, re.M | re.S)[0]


def program(tree):
    amp, lib = (tree / AMP).read_text(), (tree / LIB).read_text()
    public = (tree / 'include/sound/cs35l41.h').read_text()
    public = public[:public.index('int cs35l41_test_key_unlock(')] + '#endif\n'
    private = (tree / 'sound/soc/codecs/cs35l41.h').read_text()
    own = 'river_fw_source_event' in amp
    flags = re.search(r'OUT_DRV_E\("Main AMP".*?cs35l41_main_amp_event,(.*?)\),', amp, re.S)[1]
    dsp_flags = re.search(r'OUT_DRV_E\("DSP1".*?cs35l41_dsp_audio_ev,(.*?)\),', amp, re.S)[1]
    enable = function(lib, 'cs35l41_global_enable')
    return '\n'.join((
        '#include "stand_in.h"', re.sub(r'#include <linux.*', '', public), re.search(r'struct cs35l41_private \{.*?\n\};\n', private, re.S)[0], GLUE,
        *re.findall(r'^static const struct reg_sequence cs35l41_(?:safe_to|active_to)_\w+\[\] = \{.*?^\};\n', lib, re.M | re.S), *re.findall(r'^#define CS35L41_FIRMWARE_OLD_VERSION.*', lib, re.M),
        'static ' + function(lib, 'cs35l41_mdsync_up'), function(lib, 'cs35l41_check_cspl_mbox_sts'), 'static ' + function(lib, 'cs35l41_set_cspl_mbox_cmd'), 'static ' + enable,
        between(amp, 'struct cs35l41_pll_sysclk_config {', 'struct cs35l41_fs_mon_config {'),
        between(amp, 'static int cs35l41_dsp_preload_ev(', 'static const char * const cs35l41_pcm_source_texts'),
        between(amp, 'static void cs35l41_boost_enable(', 'static const struct snd_soc_dapm_widget cs35l41_dapm_widgets[]'),
        between(amp, 'static int cs35l41_get_clk_config(', 'static int cs35l41_dai_set_sysclk('),
        function(amp, 'cs35l41_component_remove'), function(amp, 'cs35l41_runtime_suspend'), function(amp, 'cs35l41_runtime_resume'),
        '#define AMP_FLAGS (%s)' % ' '.join(flags.split()), '#define DSP_FLAGS (%s)' % ' '.join(dsp_flags.split()),
        '#define SOURCE_EVENT ' + ('ev(river_fw_source_event, SND_SOC_DAPM_PRE_REG, SND_SOC_DAPM_PRE_REG);' if own else ''),
        MAIN, 'static void *dev_get_drvdata(struct device *d) { return &chip; }\n'))


@unittest.skipUnless((NEW / AMP).exists() and (OLD / AMP).exists(), 'no kernel sources here')
class Driver(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.dir.cleanup)
        cls.bin = {}
        for name, tree in (('old', OLD), ('new', NEW)):
            source, cls.bin[name] = Path(cls.dir.name) / f'{name}.c', Path(cls.dir.name) / name
            source.write_text(program(tree))
            p = subprocess.run(['cc', '-std=gnu11', '-g', '-fsanitize=address,undefined', '-Wall', '-Wno-unused-function', '-Wno-unused-variable', '-Wno-unused-value',
                                '-I', str(HERE), '-o', str(cls.bin[name]), str(source)], capture_output=True, text=True)
            if p.returncode or 'warning' in p.stderr:
                raise AssertionError(p.stderr[-4000:])

    def play(self, which, fault, *ops):
        p = subprocess.run([str(self.bin[which]), fault, *ops], capture_output=True, text=True, timeout=30)
        self.assertEqual(p.returncode, 0, p.stdout[-3000:] + p.stderr[-3000:])
        self.assertNotIn('NOT LOCKED', p.stdout)
        return p.stdout

    def on(self, *ops, fault='', heard=False):
        out = self.play('new', fault, 'clock', 'option', *ops)
        if not heard:
            self.assertNotIn('HEARD', out)
        self.assertNotIn('HIBERNATE', out)
        return out

    # --- the option off -----------------------------------------------------------------------------------------------
    def test_option_off_is_riverX15(self):
        for ops in (('clock', 'start', 'stop', 'start', 'stop'), ('start', 'suspend', 'resume', 'stop', 'suspend', 'resume'), ('start', 'short', 'stop'),
                    ('start', 'look', 'watchdog', 'stop'), ('start', 'stop', 'remove', 'clock', 'start', 'stop'),
                    ('dsp', 'asp', 'start', 'stop'), ('start', 'dsp', 'asp', 'stop'),
                    # the firmware as mainline runs it, which the card cuts off without the option
                    ('load', 'dsp', 'start', 'stop', 'start', 'stop', 'suspend', 'resume'), ('dsp', 'start', 'stop')):
            for fault in ('', 'no power up', 'no RESUME'):
                old, new = self.play('old', fault, *ops), self.play('new', fault, *ops)
                self.assertEqual(old, new, (fault, ops))
                self.assertNotIn('w 2024', new)
        self.assertIn('irq masked', self.play('new', '', 'start', 'watchdog'))
        self.assertIn('ERR Invalid CLK Config', self.play('old', '', 'option'))

    def test_riverX15_mistakes_are_seen_here(self):
        """The reason for all this: mainline's order lets the first playback out before the firmware is awake"""
        self.assertIn('HEARD', self.play('old', '', 'load', 'dsp', 'start', 'stop'))

    # --- the option on --------------------------------------------------------------------------------------------------
    START = '''w 40=55|w 40=aa|w 2084=2f1aa0|w 40=cc|w 40=33|w 1303c=0|w 2014=1|w 10814=100000|w 10014=200000|w 10914=ffefffff|w 13020=2|w 10014=200000|w 10914=ffffffff|w 2024=0'''
    STOP = '''w 2024=10|w 2018=3720|w 10814=100000|w 10014=200000|w 10914=ffefffff|w 13020=1|w 10014=200000|w 10914=ffffffff|w 1303c=0|w 2014=0|w 40=55|w 40=aa|w 2084=2f1aa3|w 40=cc|w 40=33'''
    # Ours, not in stock's trace: old faults cleared, the watchdog bit, the done bits of mainline's power sequence
    OURS = ('w 2bc3104=0', 'w 2bc310c=0', 'w 2bc3114=0', 'w 10014=10', 'w 10114=ffffffef', 'w 10114=ffffffff', 'w 10010=1000000', 'w 10010=800000')

    def writes(self, text, name):
        return [[x for x in part.splitlines() if x.startswith('w ') and x not in self.OURS] for part in re.split(r'^== ', text, flags=re.M) if part.startswith(name)]

    def test_order_of_stock(self):
        out = self.on('load', 'dsp', 'start', 'look', 'look', 'stop', 'start', 'stop')
        starts, stops = self.writes(out, 'start'), self.writes(out, 'stop')
        self.assertEqual(len(starts), 2)
        for first in starts:        # the second one is the same: RESUME also on the first playback
            i = first.index('w 2018=3721')
            self.assertEqual(first[:i], ['w 2018=3720', 'w 2024=10'])
            self.assertEqual('|'.join(first[i + 1:]), self.START)
        for last in stops:
            self.assertEqual('|'.join(last), self.STOP + '|w 2018=20')
        self.assertEqual(out.count('core starts'), 1)
        self.assertEqual(out.count('INFO amp start: 4c00=32 2018=3721 4c54=21 13004=0, through the firmware, not muted'), 2)
        self.assertEqual(out.count('INFO amp stop: 4c00=32 2018=3720 4c54=21 13004=1, through the firmware, muted'), 2)
        self.assertNotIn('ERR', out)
        self.assertIn('== end muted 1 amp 0 enable 0 input6 21 mask2 ffffffff work 0', out)

    def test_muted_until_the_answer(self):
        lines = self.on('load', 'dsp', 'start').splitlines()
        self.assertLess(lines.index('w 2024=10'), lines.index('w 2018=3721'))
        self.assertLess(lines.index('r 13004=0'), lines.index('w 2024=0'))
        self.assertEqual([x for x in lines if x.startswith('w 2024')], ['w 2024=10', 'w 2024=10', 'w 2024=0'])   # option, start, answer
        self.assertIn('through the firmware, not muted', self.on('load', 'dsp', 'start', fault='slow answer'))

    def silent(self, fault, *ops, word, end='muted 1', times=1):
        out = self.on(*ops, fault=fault)
        errors = [x for x in out.splitlines() if x.startswith('ERR amp firmware')]
        self.assertEqual(len(errors), times, out)
        self.assertIn(word, errors[0])
        self.assertIn(end, out.splitlines()[-1], out)
        return out

    def test_failures_stay_silent(self):
        play = ('load', 'dsp', 'start')
        for fault, word in (('no RESUME', 'RESUME was not answered'), ('RESUME error', 'RESUME failed (0xffffff)'), ('no power up', 'did not power up'), ('core hangs', 'the core does not run')):
            extra = 2 if fault == 'core hangs' else 1
            out = self.silent(fault, *play, word=word, times=extra)
            self.assertNotIn('w 2024=0', out)
            self.assertIn('muted', out.split('INFO amp start')[1])
            # The next start stays silent too, and says so in one line; a fresh start of the firmware is right again
            out = self.on(*play, 'stop', 'fix', 'start', 'stop', 'unload', 'load', 'start', fault=fault)
            self.assertIn('the firmware had a fault before, speaker stays off', out)
            self.assertIn('not muted', out.split('== start')[-1])
        for fault in ('other firmware', 'other version', 'other algorithm', 'no algorithm'):
            out = self.silent(fault, *play, word='amp firmware refused', times=2)
            self.assertIn('no firmware is running, speaker stays off', out)
            self.assertNotIn('w 2014=1', out)
            self.assertNotIn('core starts', out)
        for fault in ('no .bin', 'no file'):
            out = self.silent(fault, 'dsp', 'start', word='no firmware is running, speaker stays off')
            self.assertNotIn('w 2014=1', out)

    def test_no_mute_no_power(self):
        out = self.play('new', 'no mute', 'option')
        self.assertIn('ret -5', out)            # the card does not come up
        self.assertIn('input6 29', out)
        out = self.on('load', 'dsp', 'start', 'stop', 'start', fault='')
        self.assertIn('not muted', out)

    def test_crash_during_playback(self):
        play = ('load', 'dsp', 'start', 'look')
        for fault, ops, word in (('', ('crash', 'watchdog'), 'watchdog interrupt'), ('', ('crash', 'look'), 'the heartbeat stopped'), ('', ('violation', 'look'), 'bus error (0x20000)'),
                                 ('heartbeat stops', (), 'the heartbeat stopped')):
            out = self.play('new', fault, 'clock', 'option', *play, *ops, 'look', 'stop')
            after = out[out.index('ERR amp firmware fault'):]
            self.assertNotIn('HEARD', after)
            self.assertIn(word, after.splitlines()[0])
            self.assertIn('speaker muted until the firmware is started again', after.splitlines()[0])
            self.assertEqual(out.count('ERR amp firmware'), 1, out)
            self.assertNotIn('w 13020=1', after)    # no PAUSE to a dead firmware
            self.assertIn('w 2014=0', after)
            self.assertIn('muted 1 amp 0 enable 0', after)
        out = self.play('new', '', 'option', *play, 'crash', 'watchdog', 'watchdog', 'stop')
        self.assertIn('irq returns 1\nirq masked', out)
        self.assertIn('watchdog report', out)
        self.assertIn('bus error report', self.play('new', '', 'option', *play, 'violation', 'look'))

    def test_no_mute_in_a_crash(self):
        out = self.play('new', 'no mute in a crash', 'option', 'load', 'dsp', 'start', 'crash', 'look')
        self.assertIn('speaker switched off', out)
        self.assertIn('enable 0', out.splitlines()[-1])

    def test_pause_fails(self):
        out = self.silent('no PAUSE', 'load', 'dsp', 'start', 'stop', word='PAUSE was not answered', end='muted 1 amp 0 enable 0')
        self.assertIn('w 2014=0', out)

    def test_bus_gone(self):
        out = self.play('new', 'bus gone', 'option', 'load', 'dsp', 'start', 'look')
        self.assertEqual(out.count('ERR amp firmware'), 1, out)

    def test_source_asp_and_changes(self):
        out = self.on('start', 'stop')              # source ASP with the option on: riverX15's order, plus our lines
        self.assertIn('no firmware in the path, not muted', out)
        old = [x for x in self.play('old', '', 'start', 'stop').splitlines() if x[0] == 'w']
        new = [x for x in out.split('== start')[1].splitlines() if x.startswith('w ') and 'w 2024' not in x]
        self.assertEqual(old, new)
        for ops in (('start', 'dsp'), ('load', 'dsp', 'start', 'asp'), ('load', 'dsp', 'start', 'asp', 'dsp')):
            out = self.on(*ops)
            self.assertIn('WARN amp source changed during playback: muted until the next start', out)
            self.assertIn('muted 1', out.splitlines()[-1])
        out = self.on('load', 'start', 'dsp', 'stop', 'start', 'stop')
        self.assertIn('through the firmware, not muted', out)
        out = self.on('load', 'dsp', 'start', 'asp', 'stop', 'start')
        self.assertIn('no firmware in the path, not muted', out)

    def test_no_hibernation(self):
        out = self.on('load', 'dsp', 'start', 'stop', 'suspend', 'resume', 'start', 'stop')       # on() looks for the word
        self.assertIn('suspend 0\nresume 0', out)
        self.assertIn('HIBERNATE', self.play('old', '', 'load', 'dsp', 'start', 'stop', 'suspend'))

    def test_card_goes_and_comes(self):
        out = self.on('load', 'dsp', 'start', 'stop', 'remove', fault='')
        self.assertIn('controls forgotten', out)
        self.assertIn('== end muted 0 amp 0 enable 0 input6 29 mask2 ffffffff work 0', out)      # as riverX15 leaves it
        again = self.on('load', 'dsp', 'start', 'stop', 'remove', 'option', 'load', 'start', 'stop')
        self.assertNotIn('ret -16', again)
        self.assertEqual(again.count('through the firmware, not muted'), 2)
        plain = self.play('new', '', 'option', 'load', 'dsp', 'start', 'stop', 'asp', 'remove', 'start', 'stop').split('== start')[-1]
        self.assertEqual([x for x in plain.splitlines() if x[:2] in ('w ', 'r ')], [x for x in self.play('old', '', 'start', 'stop').splitlines() if x[:2] in ('w ', 'r ')])
        self.assertIn('ret -16', self.play('new', '', 'load', 'option'))        # a firmware from before is not taken over


@unittest.skipUnless((NEW / AMP).exists(), 'no kernel source here')
class Source(unittest.TestCase):
    def git(self, *args):
        return subprocess.run(['git', '-C', str(NEW), *args], capture_output=True, text=True, check=True).stdout

    def test_only_these_files(self):
        self.assertTrue(self.git('rev-parse', 'HEAD').startswith(BASE))
        self.assertEqual({x[3:] for x in self.git('status', '--porcelain').splitlines()}, CHANGED)
        self.assertEqual(self.git('diff', BASE), (ROOT / 'build/riverX17/riverX17.patch').read_text())
        self.assertEqual(subprocess.run(['git', '-C', str(OLD), 'status', '--porcelain'], capture_output=True, text=True, check=True).stdout, '')

    def test_card(self):
        old, new = (OLD / CARD).read_text(), (NEW / CARD).read_text()
        diff = self.git('diff', '-U0', BASE, '--', CARD)
        gone = [x[1:].strip() for x in diff.splitlines() if x.startswith('-') and not x.startswith('---')]
        self.assertEqual(gone, ['"speaker caps: digital %d, analog %d, AIF1TX inputs %d; DSP preloader cut\\n",', 'RIVER_AIF1TX_VOL_MAX);'])
        added = '\n'.join(x[1:] for x in diff.splitlines() if x.startswith('+') and not x.startswith('+++'))
        self.assertNotRegex(added, r'_MAX\s+\d|limit_volume|cap_sx|platform_max')
        for text in (old, new):             # the ceilings themselves
            for name, value in (('RIVER_SPK_DIG_VOL_MAX', 817), ('RIVER_SPK_ANA_VOL_MAX', 8), ('RIVER_AIF1TX_VOL_MAX', 32)):
                self.assertRegex(text, rf'#define {name}\s+{value}\n')
        self.assertIn('static bool amp_fw;\nmodule_param(amp_fw, bool, 0444);', new)     # off by default, fixed at load
        self.assertEqual(new.count('module_param'), 1)      # no option raises a ceiling
        late = function(new, 'river_amp_late_probe')
        self.assertEqual(late.count('return 0;'), 1)        # the ceilings cannot be jumped over
        self.assertLess(late.index('goto caps;'), late.index('caps:'))
        self.assertLess(late.index('caps:'), late.index('river_cap_sx_volume('))
        self.assertEqual(late.split('caps:\n')[1].split('	dev_info(')[0], function(old, 'river_amp_late_probe').split('	}\n\n	ret = river_cap_sx')[1].join(('	ret = river_cap_sx', '')).split('	dev_info(')[0])

    def test_untouched(self):
        for name in ('sound/soc/codecs/wm_adsp.c', 'drivers/firmware/cirrus/cs_dsp.c', LIB, 'drivers/i2c/busses/i2c-qup.c', 'arch/arm64/boot/dts/qcom/sdm632-motorola-river.dts'):
            self.assertEqual((OLD / name).read_bytes(), (NEW / name).read_bytes(), name)


if __name__ == '__main__':
    unittest.main()
