#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Run the cap code of river29's and riverX11's river-madera.c on the PC and compare them.

Usage: python3 tests/river-speaker/test_driver.py
Needs a C compiler, the kernel clone and the river-testX11 branch; skipped without them.
The real source of late_probe, the parameters and the module's init runs against a stand-in
for the mixer that records every limit. Also: the source differs only where the record says.
"""
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CLONE = ROOT / 'src/linux-msm8953'
FILE = 'sound/soc/qcom/river-madera.c'
OLD, NEW = '8437cb0261ec', 'river-testX11'

STUB = r'''
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdbool.h>
#include <stdarg.h>
#define EINVAL 22
#define ENOENT 2
#define ENOMEM 12
#define EPERM 1
#define GFP_KERNEL 0
#define __init
#define __exit
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define MODULE_PARM_DESC(a, b)
#define module_param_cb(name, ops, arg, perm) const int perm_##name = perm
#define module_param_unsafe(name, type, perm) const int perm_##name = perm
#define module_init(f)
#define module_exit(f)
struct kernel_param { const char *name; void *arg; };
struct kernel_param_ops { int (*set)(const char *, const struct kernel_param *); int (*get)(char *, const struct kernel_param *); };
static int param_get_uint(char *b, const struct kernel_param *k) { return 0; }
static int param_set_uint_minmax(const char *v, const struct kernel_param *kp, unsigned a, unsigned b)
{ char *e; long n = strtol(v, &e, 0); if (*e || e == v || *v == '-' || n < a || n > b) return -EINVAL; *(unsigned *)kp->arg = n; return 0; }
struct device { int x; };
static struct device the_dev;
struct list_head { int x; };
struct snd_soc_card { struct device *dev; struct list_head paths; void *data; const char *components; };
struct snd_soc_component { int x; };
struct river_card_data { struct snd_soc_component *codec, *amp; bool clocks_set; };
struct snd_soc_dapm_route { const char *a, *b, *c; };
struct snd_soc_dapm_widget { const char *name; };
struct snd_soc_dapm_path { struct snd_soc_dapm_widget *source, *sink; };
struct soc_mixer_control { int max, platform_max; };
struct snd_ctl_elem_value { struct { struct { long value[2]; } integer; } value; };
struct snd_kcontrol { void *info; unsigned long private_value; int (*get)(struct snd_kcontrol *, struct snd_ctl_elem_value *);
	int (*put)(struct snd_kcontrol *, struct snd_ctl_elem_value *); };
#define list_for_each_entry(p, h, m) for (p = NULL; p; )
static void out(const char *kind, const char *f, ...) { va_list a; va_start(a, f); printf("%s ", kind); vprintf(f, a); va_end(a); }
#define dev_err(d, ...) out("err", __VA_ARGS__)
#define dev_info(d, ...) out("info", __VA_ARGS__)
#define dev_warn(d, ...) out("warn", __VA_ARGS__)
#define pr_err(...) out("err", __VA_ARGS__)
#define kzalloc(n, f) calloc(1, n)
#define kfree free
static char *devm_kasprintf(struct device *d, int g, const char *f, ...) { static char b[200]; va_list a; va_start(a, f); vsnprintf(b, 200, f, a); va_end(a); return b; }
static void snd_soc_info_volsw_sx(void) {}
static bool snd_soc_volsw_is_stereo(struct soc_mixer_control *m) { return false; }
static long digital = 900;
static int sx_get(struct snd_kcontrol *k, struct snd_ctl_elem_value *v) { v->value.integer.value[0] = digital; return 0; }
static int sx_put(struct snd_kcontrol *k, struct snd_ctl_elem_value *v) { digital = v->value.integer.value[0]; return 1; }
static struct soc_mixer_control sx = { 913, 0 };
static struct snd_kcontrol *snd_soc_card_get_kcontrol(struct snd_soc_card *c, const char *n)
{ static struct snd_kcontrol k; k.info = snd_soc_info_volsw_sx; k.private_value = (unsigned long)&sx; k.get = sx_get; k.put = sx_put; printf("sx %s\n", n); return &k; }
static int snd_soc_limit_volume(struct snd_soc_card *c, const char *n, int max) { printf("limit %s %d\n", n, max); return 1; }
static struct river_card_data *snd_soc_card_get_drvdata(struct snd_soc_card *c) { return c->data; }
static int snd_soc_component_to_dapm(struct snd_soc_component *c) { return 0; }
static int snd_soc_dapm_del_routes(int d, const struct snd_soc_dapm_route *r, int n) { printf("del_routes %d\n", n); return 0; }
static int river_madera_driver;
static int platform_driver_register(int *d) { printf("registered\n"); return 0; }
static void platform_driver_unregister(int *d) {}
'''

MAIN = r'''
int main(int argc, char **argv)
{
	struct river_card_data data = { .amp = (void *)1 };
	struct snd_soc_card c = { .dev = &the_dev, .data = &data }, *card = &c;
	struct device *dev = card->dev;
	int ret = PARSE;

	if (!ret)
		ret = INIT;
	if (ret) { printf("load %d\n", ret); return 0; }
	ret = 1;
	ret = components(card, dev, ret);
	printf("components %s\n", card->components);
	ret = river_card_late_probe(card);
	printf("late_probe %d digital %ld/%d\n", ret, digital, sx.platform_max);
	return 0;
}
'''


def source(revision):
    return subprocess.run(['git', '-C', str(CLONE), 'show', f'{revision}:{FILE}'], capture_output=True, text=True, check=True).stdout


def function(text, name):
    return re.search(rf'^static [^\n;]*\b{name}\([^;{{]*\)\n\{{.*?^\}}\n', text, re.M | re.S)[0]


def program(text, new):
    body = text[text.index('#define RIVER_HPOUT1_VOL_CTL'):text.index('static const struct snd_soc_pcm_stream river_amp_params')]
    body += ''.join(function(text, n) for n in ('river_cap_sx_volume', 'river_amp_late_probe', 'river_card_late_probe'))
    piece = text[text.index('	card->components = ret ?'):text.index('	river_add_be_ops(card);\n\n	return devm')]
    body += 'static int components(struct snd_soc_card *card, struct device *dev, int ret)\n{\n' + piece + '\treturn 0;\n}\n'
    parse = init = '0'
    if new:
        body += function(text, '__init river_madera_init')
        body += '''static int parse(int argc, char **argv) { int i, r; for (i = 1; i < argc; i++) {
	struct kernel_param k = { "spk_ana_cap", &spk_ana_cap };
	if (!strncmp(argv[i], "spk_ana_cap=", 12)) { r = river_spk_ana_cap_ops.set(argv[i] + 12, &k); if (r) return r; }
	else if (!strcmp(argv[i], "spk_unprotected=1")) spk_unprotected = true; } return perm_spk_ana_cap == 0444 && perm_spk_unprotected == 0444 ? 0 : -99; }
'''
        parse, init = 'parse(argc, argv)', 'river_madera_init()'
    return STUB + body + MAIN.replace('PARSE', parse).replace('INIT', init)


def present():
    return subprocess.run(['git', '-C', str(CLONE), 'cat-file', '-e', f'{NEW}:{FILE}'], capture_output=True, check=False).returncode == 0


@unittest.skipUnless(CLONE.exists() and present(), 'no kernel clone with the riverX11 branch')
class Driver(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.dir.cleanup)
        cls.old, cls.new = source(OLD), source(NEW)
        for name, text in (('old', program(cls.old, False)), ('new', program(cls.new, True))):
            c = Path(cls.dir.name, name + '.c')
            c.write_text(text)
            subprocess.run(['cc', '-w', '-o', str(c.with_suffix('')), str(c)], check=True)

    def load(self, *options, which='new'):
        return subprocess.run([f'{self.dir.name}/{which}', *options], capture_output=True, text=True, check=True).stdout.replace('registered\n', '')

    def test_default_is_river29(self):
        old = self.load(which='old')
        self.assertIn('limit SPK Analog PCM Volume 8\n', old)
        self.assertIn('components river-hpcap:120 river-incap:128 river-epcap:104 river-spkcap:817:8\n', old)
        for options in ((), ('spk_ana_cap=8',), ('spk_unprotected=1',)):
            self.assertEqual(self.load(*options), old)

    def test_each_step_needs_the_switch(self):
        for cap in range(9, 18):
            self.assertIn('load -1\n', self.load(f'spk_ana_cap={cap}'))
            for order in ((f'spk_ana_cap={cap}', 'spk_unprotected=1'), ('spk_unprotected=1', f'spk_ana_cap={cap}')):
                out = self.load(*order)
                self.assertIn(f'limit SPK Analog PCM Volume {cap}\n', out)
                self.assertIn(f'cap raised from 8 to {cap}', out)
                self.assertIn(f'river-spkcap:817:{cap}\n', out)

    def test_only_the_analog_cap_moves(self):
        def rest(text):
            return [x for x in text.splitlines() if not re.search(r'SPK Analog|components|speaker caps|cap raised', x)]
        self.assertEqual(rest(self.load('spk_ana_cap=17', 'spk_unprotected=1')), rest(self.load(which='old')))

    def test_outside_the_range(self):
        for value in ('0', '7', '18', '20', '-1', '99999999999', 'x', ''):
            for extra in ((), ('spk_unprotected=1',)):
                self.assertEqual(self.load(f'spk_ana_cap={value}', *extra), 'load -22\n')

    def test_the_installed_profile_offers_no_speaker_above_the_default(self):
        profile = (ROOT / 'devices/river/fixes/ucm-drafts/mics-spk-ep/usr/share/alsa/ucm2/Motorola/river/HiFi.conf').read_text()
        self.assertIn('Needle "river-spkcap:817:8"', profile)
        for cap in range(9, 18):
            self.assertNotIn('river-spkcap:817:8', self.load(f'spk_ana_cap={cap}', 'spk_unprotected=1'))

    def test_the_other_caps_are_the_same_text(self):
        def caps(text):
            return re.findall(r'^#define RIVER_\w*(?:MAX|VOL_CTL|COMPONENTS\w*)\s.*$', text, re.M)
        added = [x for x in caps(self.new) if x not in caps(self.old)]
        self.assertEqual(added, ['#define RIVER_SPK_ANA_VOL_HARD_MAX\t17'])
        self.assertEqual([x for x in caps(self.old) if x not in caps(self.new)], [])
        self.assertEqual(function(self.old, 'river_card_late_probe'), function(self.new, 'river_card_late_probe'))
        self.assertEqual(function(self.old, 'river_cap_sx_volume'), function(self.new, 'river_cap_sx_volume'))

    def test_one_file_changed(self):
        names = subprocess.run(['git', '-C', str(CLONE), 'diff', '--name-only', OLD, NEW], capture_output=True, text=True, check=True).stdout
        self.assertEqual(names, FILE + '\n')


if __name__ == '__main__':
    unittest.main()
