#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Run the real aw8695.c of riverX10 on the PC against a simulated AW8691.

Usage: python3 tests/river-vibration/test_driver.py
Needs the kernel clone and the riverX10 worktree (both untracked); skipped without them.
Checks: the default makes the same register accesses as river29's driver, register 0x00 is only
read at probe and never written, 0x02 is never touched, no level is above stock's, the boost
voltage goes back after every kick, and errors end with the motor held in reset.
"""
import math
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NEW = ROOT / 'build/riverX10/linux/drivers/input/misc/aw8695.c'
CLONE = ROOT / 'src/linux-msm8953'

STUB = r'''
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdbool.h>
#include <stdarg.h>
#include <stdint.h>
typedef uint8_t u8; typedef int8_t s8; typedef uint16_t u16; typedef uint32_t u32; typedef uint16_t __be16;
typedef long long ktime_t; typedef unsigned short umode_t; typedef int irqreturn_t;
#define __packed __attribute__((packed))
#define EINVAL 22
#define EIO 5
#define ENODEV 19
#define ENOMEM 12
#define ETIMEDOUT 110
#define BIT(n) (1u << (n))
#define GENMASK(h, l) (((~0u) >> (31 - (h))) & ((~0u) << (l)))
#define FIELD_PREP(m, v) (((v) << __builtin_ctz(m)) & (m))
#define FIELD_GET(m, v) (((v) & (m)) >> __builtin_ctz(m))
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define DIV_ROUND_UP(a, b) (((a) + (b) - 1) / (b))
#define DIV_ROUND_CLOSEST(x, d) ({ __typeof__(x) x_ = (x); __typeof__(d) d_ = (d); ((x_ > 0) == (d_ > 0)) ? (x_ + d_ / 2) / d_ : (x_ - d_ / 2) / d_; })
#define cpu_to_be16(x) ((u16)((((x) & 0xff) << 8) | (((x) >> 8) & 0xff)))
#define min(a, b) ((a) < (b) ? (a) : (b))
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x, v) ((x) = (v))
#define container_of(p, t, m) ((t *)((char *)(p) - offsetof(t, m)))
#include <stddef.h>
#define MODULE_PARM_DESC(a, b)
#define MODULE_DEVICE_TABLE(a, b)
#define MODULE_DESCRIPTION(a)
#define MODULE_LICENSE(a)
#define MODULE_AUTHOR(a)
#define GFP_KERNEL 0
#define kmalloc(n, f) malloc(n)
#define kfree free
#define IS_ERR(p) ((unsigned long)(p) > -4096UL)
#define PTR_ERR(p) ((long)(p))
struct kernel_param { const char *name; void *arg; };
struct kernel_param_ops { int (*set)(const char *, const struct kernel_param *); int (*get)(char *, const struct kernel_param *); };
static int param_get_uint(char *b, const struct kernel_param *k) { return 0; }
static int param_set_uint_minmax(const char *v, const struct kernel_param *k, unsigned lo, unsigned hi) {
  unsigned n = strtoul(v, 0, 0); if (n < lo || n > hi) return -EINVAL; *(unsigned *)k->arg = n; return 0; }
static struct { struct kernel_param kp; const struct kernel_param_ops *ops; } params[8]; static int nparams;
#define module_param_cb(n, o, p, m) static void __attribute__((constructor)) reg_##n(void) { \
  params[nparams].kp.name = #n; params[nparams].kp.arg = p; params[nparams++].ops = o; }
struct kobject { int x; }; struct device { struct kobject kobj; void *drv; }; struct attribute { umode_t mode; };
struct device_attribute { struct attribute attr; ssize_t (*show)(struct device *, struct device_attribute *, char *); };
#define DEVICE_ATTR_RO(n) struct device_attribute dev_attr_##n = { { 0444 }, n##_show }
struct attribute_group { struct attribute **attrs; umode_t (*is_visible)(struct kobject *, struct attribute *, int); };
#define __ATTRIBUTE_GROUPS(n) static const struct attribute_group *n##_groups[] = { &n##_group, NULL }
#define kobj_to_dev(k) container_of(k, struct device, kobj)
#define dev_get_drvdata(d) ((d)->drv)
struct mutex { int held; };
static void mutex_lock(struct mutex *m) { if (m->held++) abort(); }
static void mutex_unlock(struct mutex *m) { if (--m->held) abort(); }
#define devm_mutex_init(d, m) 0
struct i2c_client { struct device dev; int irq; };
#define i2c_set_clientdata(c, d) ((c)->dev.drv = (d))
#define i2c_get_clientdata(c) ((c)->dev.drv)
static void say(const char *k, const char *f, ...) { va_list a; va_start(a, f); printf("%s ", k); vprintf(f, a); va_end(a); }
#define dev_info(d, ...) ((void)(d), say("info", __VA_ARGS__))
#define dev_warn(d, ...) ((void)(d), say("warn", __VA_ARGS__))
#define dev_err(d, ...) ((void)(d), say("err", __VA_ARGS__))
#define dev_err_ratelimited dev_err
#define dev_dbg(d, ...) ((void)(d))
#define dev_dbg_ratelimited(d, ...) ((void)(d))
#define dev_err_probe(d, e, ...) ({ say("err", __VA_ARGS__); (int)(e); })
#define devm_kzalloc(d, n, f) calloc(1, n)
/* time and work */
static long now_ms;
static ktime_t ktime_get(void) { return now_ms; }
#define ktime_add_ms(t, n) ((t) + (n))
#define ktime_before(a, b) ((a) < (b))
#define msecs_to_jiffies(x) (x)
#define usleep_range(a, b) ((void)(a))
struct work_struct { void (*f)(struct work_struct *); int off; };
struct delayed_work { struct work_struct work; long due; };
static struct delayed_work *timers[4]; static int ntimers;
#define to_delayed_work(w) container_of(w, struct delayed_work, work)
#define INIT_WORK(w, fn) ((w)->f = (fn))
#define INIT_DELAYED_WORK(w, fn) ((w)->work.f = (fn), (w)->due = -1, timers[ntimers++] = (w))
static void schedule_work(struct work_struct *w) { if (!w->off) w->f(w); }
static void schedule_delayed_work(struct delayed_work *w, long d) { if (!w->work.off && w->due < 0) w->due = now_ms + d; }
static void cancel_delayed_work(struct delayed_work *w) { w->due = -1; }
#define cancel_work_sync(w) ((void)(w))
#define disable_work_sync(w) ((w)->off++)
#define enable_work(w) ((w)->off--)
#define disable_delayed_work_sync(w) ((w)->work.off++, (w)->due = -1)
/* input */
struct input_dev; struct ff_effect { struct { struct { u16 strong_magnitude, weak_magnitude; } rumble; } u; };
struct input_dev { const char *name; void (*close)(struct input_dev *); void *drv;
  int (*play)(struct input_dev *, void *, struct ff_effect *); };
static struct input_dev the_input;
#define devm_input_allocate_device(d) (&the_input)
#define input_set_drvdata(i, d) ((i)->drv = (d))
#define input_get_drvdata(i) ((i)->drv)
#define EV_FF 0x15
#define FF_RUMBLE 0x50
#define input_set_capability(i, a, b) ((void)(i))
static int input_ff_create_memless(struct input_dev *i, void *d, int (*p)(struct input_dev *, void *, struct ff_effect *)) { i->play = p; return 0; }
#define input_register_device(i) 0
#define IRQF_ONESHOT 0
#define IRQ_NONE 0
#define IRQ_HANDLED 1
#define devm_request_threaded_irq(...) (abort(), 0)
/* chip: registers, waveform RAM, reset line */
static u8 reg[256], ram[0x10000]; static int in_reset = 1, fail_reg = -1, fail_load = -1, stuck;
static void chip_reset(void) { memset(reg, 0, 256); reg[0] = 0x91; reg[1] = 0x20; reg[3] = 0x7f; reg[4] = 0x05;
  reg[0x20] = 0xe3; reg[0x2e] = 0x01; reg[0x34] = 0x45; reg[0x39] = 0x80; }
struct gpio_desc { int x; }; static struct gpio_desc gpio_;
#define GPIOD_OUT_HIGH 1
static struct gpio_desc *devm_gpiod_get(struct device *d, const char *n, int f) { return &gpio_; }
static void gpiod_set_value_cansleep(struct gpio_desc *g, int v) { printf("reset %d\n", v); in_reset = v; if (v) chip_reset(); }
enum { REGCACHE_NONE };
struct regmap_config { int reg_bits, val_bits, max_register, cache_type;
  bool (*readable_reg)(struct device *, unsigned); bool (*writeable_reg)(struct device *, unsigned); };
struct regmap { const struct regmap_config *c; }; static struct regmap map_;
#define devm_regmap_init_i2c(cl, cf) (map_.c = (cf), &map_)
struct reg_sequence { unsigned reg, def; };
static int regmap_read(struct regmap *m, unsigned r, unsigned *v) {
  if (r > (unsigned)m->c->max_register || (m->c->readable_reg && !m->c->readable_reg(0, r)) || in_reset) { printf("refused r %02x\n", r); return -EIO; }
  printf("r %02x\n", r); *v = reg[r]; return 0; }
static void go(void) {
  int i, k;
  unsigned base = reg[0x21] << 8 | reg[0x22];
  printf("go t=%ld bst=%d gain=%d repeat=%d boost=%d", now_ms, reg[0x34] >> 3, reg[0x39], !!(reg[0x2b] & 8), !!(reg[4] & 4));
  for (i = 0; i < 4; i++) {
    unsigned n = reg[7 + i]; u8 *e; if (!n) break;
    e = ram + base + 1 + 4 * (n - 1); printf(" |");
    for (k = e[0] << 8 | e[1]; k <= (e[2] << 8 | e[3]); k++) printf(" %d", (s8)ram[k]); }
  printf("\n"); }
static int regmap_write(struct regmap *m, unsigned r, unsigned v) {
  if (!m->c->writeable_reg(0, r) || in_reset || r == (unsigned)fail_reg) { printf("refused w %02x\n", r); return -EIO; }
  printf("w %02x %02x\n", r, v);
  if (r == 0x42 && fail_load >= 0 && fail_load-- == 0) { printf("refused w 42\n"); return -EIO; }
  if (r == 0x42) { unsigned a = reg[0x40] << 8 | reg[0x41]; if (!(reg[4] & 0x20)) abort(); ram[a++] = v; reg[0x40] = a >> 8; reg[0x41] = a; return 0; }
  if (r == 4 && stuck) v &= ~1u;
  reg[r] = v;
  if (r == 5 && v == 1) { if (reg[4] & 1) abort(); go(); }
  return 0; }
static int regmap_update_bits(struct regmap *m, unsigned r, unsigned mask, unsigned v) {
  unsigned old, n; int e = regmap_read(m, r, &old); if (e) return e;
  n = (old & ~mask) | (v & mask); return n == old ? 0 : regmap_write(m, r, n); }
#define regmap_multi_reg_write(m, s, n) ({ int e_ = 0; unsigned i_; for (i_ = 0; i_ < (n) && !e_; i_++) e_ = regmap_write(m, (s)[i_].reg, (s)[i_].def); e_; })
static int regmap_noinc_write(struct regmap *m, unsigned r, const void *d, size_t n) { abort(); }
#define regmap_read_poll_timeout(m, r, v, c, a, b) ({ (void)(v); abort(); 0; })
static int sysfs_emit_at(char *b, int at, const char *f, ...) { va_list a; va_start(a, f); int n = vsnprintf(b + at, 4096 - at, f, a); va_end(a); return n; }
#define sysfs_emit(b, ...) sysfs_emit_at(b, 0, __VA_ARGS__)
struct of_device_id { const char *compatible; const void *data; };
struct dev_pm_ops { int (*suspend)(struct device *); int (*resume)(struct device *); };
#define DEFINE_SIMPLE_DEV_PM_OPS(n, s, r) const struct dev_pm_ops n = { s, r }
#define pm_sleep_ptr(p) (p)
struct i2c_driver { struct { const char *name; const struct dev_pm_ops *pm; const struct of_device_id *of_match_table;
  const struct attribute_group **dev_groups; } driver; int (*probe)(struct i2c_client *); void (*shutdown)(struct i2c_client *); };
static const struct i2c_driver *drv;
#define module_i2c_driver(d) static void __attribute__((constructor)) reg_drv(void) { drv = &d; }
#define i2c_get_match_data(c) (drv->driver.of_match_table[0].data)
static void (*undo)(void *); static void *undo_arg;
#define devm_add_action_or_reset(d, f_, a_) (undo = (f_), undo_arg = (a_), 0)
'''
MAIN = r'''
int main(int argc, char **argv) {
  static struct i2c_client client; static char buf[4096]; struct ff_effect e; int i, j;
  for (i = 1; i < argc; i++) {
    char *a = argv[i], *v = strchr(a, '='); if (v) *v++ = 0;
    printf("# %s %s\n", a, v ? v : "");
    if (!strcmp(a, "probe")) { printf("probe %d\n", drv->probe(&client)); continue; }
    if (!strcmp(a, "play")) { e.u.rumble.strong_magnitude = atoi(v); e.u.rumble.weak_magnitude = 0; the_input.play(&the_input, 0, &e); continue; }
    if (!strcmp(a, "wait")) { long end = now_ms + atoi(v);
      for (; now_ms < end; now_ms++) for (j = 0; j < ntimers; j++)
        if (timers[j]->due >= 0 && now_ms >= timers[j]->due) { timers[j]->due = -1; timers[j]->work.f(&timers[j]->work); }
      continue; }
    if (!strcmp(a, "fail")) { fail_reg = strtol(v, 0, 16); continue; }
    if (!strcmp(a, "failload")) { fail_load = atoi(v); continue; }   /* one error after v waveform bytes */
    if (!strcmp(a, "stuck")) { stuck = 1; continue; }
    if (!strcmp(a, "sysst")) { reg[1] = strtol(v, 0, 16); continue; }
    if (!strcmp(a, "close")) { the_input.close(&the_input); continue; }
    if (!strcmp(a, "suspend")) { drv->driver.pm->suspend(&client.dev); continue; }
    if (!strcmp(a, "resume")) { drv->driver.pm->resume(&client.dev); continue; }
    if (!strcmp(a, "shutdown")) { drv->shutdown(&client); continue; }
    if (!strcmp(a, "remove")) { undo(undo_arg); continue; }
#ifdef STATUS
    if (!strcmp(a, "status")) { j = drive_status_show(&client.dev, &dev_attr_drive_status, buf); printf("status %s\n", j < 0 ? "error" : buf); continue; }
#endif
    for (j = 0; j < nparams; j++) if (!strcmp(params[j].kp.name, a)) { printf("param %d\n", params[j].ops->set(v, &params[j].kp)); break; }
    if (j == nparams) return 9;
  }
  printf("end bst=%d reset=%d\n", reg[0x34] >> 3, in_reset);
  return 0; }
'''
FULL = 65535
VOLT = {1: 6.25, 8: 8.0, 11: 8.75}


def plays(out):
    """Every GO: time, boost voltage, gain, repeat and the samples of the queue."""
    found = []
    for line in out:
        m = re.match(r'go t=(\d+) bst=(\d+) gain=(\d+) repeat=(\d) boost=(\d)', line)
        if m:
            parts = [[int(x) for x in p.split()] for p in line.split('|')[1:]]
            found.append({'t': int(m[1]), 'volt': VOLT[int(m[2])], 'gain': int(m[3]), 'repeat': m[4] == '1',
                          'boost': m[5] == '1', 'parts': parts, 'data': sum(parts, [])})
    return found


def drive(p):
    """Relative motor voltage per sample: boost voltage x gain x sample."""
    return [p['volt'] * p['gain'] / 128 * x / 128 for x in p['data']]


def resonator(x, q, f0=205.0, rate=12000):
    """Largest amplitude of a motor with resonance f0 and quality q driven by x."""
    decay, a, top = math.exp(-math.pi * f0 / (q * rate)), 0j, 0.0
    for n, v in enumerate(x):
        a = decay * a + (1 - decay) * v * complex(math.cos(2 * math.pi * f0 * n / rate), -math.sin(2 * math.pi * f0 * n / rate))
        top = max(top, 2 * abs(a))
    return top


def stock_short():
    """Stock's strongest short effect from its description: 2.5 full-scale periods of 59 samples,
    then 3 periods of braking in opposite phase; 8.75 V, gain 0x20."""
    sine = [round(127 * math.sin(2 * math.pi * n / 59)) for n in range(325)]
    wave = sine[:147] + [-v * (1 - n / 177) for n, v in enumerate(sine[147:324])]
    return [8.75 * 0x20 / 128 * v / 128 for v in wave]


@unittest.skipUnless(NEW.exists() and CLONE.exists(), 'kernel sources not here')
class Driver(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        old = subprocess.run(['git', '-C', str(CLONE), 'show', '8437cb0261ec:drivers/input/misc/aw8695.c'],
                             check=True, capture_output=True, text=True).stdout
        cls.bins = {}
        for name, text, flags in (('old', old, []), ('new', NEW.read_text(), ['-DSTATUS'])):
            body = '\n'.join(line for line in text.splitlines() if not line.startswith('#include'))
            c = Path(cls.tmp.name, name + '.c')
            c.write_text(STUB + body + MAIN)
            cls.bins[name] = Path(cls.tmp.name, name)
            subprocess.run(['cc', '-std=gnu11', '-w', '-fsanitize=address,undefined', '-fno-sanitize-recover=all',
                            *flags, '-o', str(cls.bins[name]), str(c)], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def go(self, *steps, which='new'):
        p = subprocess.run([str(self.bins[which]), 'probe', *steps], capture_output=True, text=True, check=True,
                           env={'ASAN_OPTIONS': 'detect_leaks=0'})
        return p.stdout.splitlines()

    def test_default_equals_river29(self):
        """Same register accesses in the same order, probe included."""
        for steps in ([f'play={FULL}', 'wait=300', 'play=0', 'remove'],
                      ['play=30000', 'wait=20', 'play=60000', 'wait=20', 'play=0', 'wait=50', f'play={FULL}', 'wait=6000', 'remove'],
                      ['max_play_ms=300', 'aw8691_max_gain=0x20', f'play={FULL}', 'wait=400', f'play={FULL}', 'close', 'shutdown'],
                      [f'play={FULL}', 'suspend', f'play={FULL}', 'resume', 'play=40000', 'wait=10', 'play=0', 'remove'],
                      [f'play={FULL}', 'fail=04', 'play=0', f'play={FULL}', 'remove']):
            with self.subTest(steps):
                self.assertEqual(self.go(*steps), self.go(*steps, which='old'))

    def test_id_register(self):
        """0x00: one read at probe, no write. 0x02: nothing. With every function in use."""
        steps = ['status']
        for d in (0, 1, 2):
            steps += [f'aw8691_drive={d}', f'play={FULL}', 'wait=50', 'status', 'wait=200', 'status', 'play=0', 'wait=200']
        out = self.go(*steps, 'suspend', 'resume', 'remove')
        begin = out.index('probe 0')
        self.assertEqual(out[:begin].count('r 00'), 1)
        self.assertNotIn('r 00', out[begin:])
        self.assertFalse([x for x in out if x.startswith(('w 00', 'w 01', 'w 02', 'r 02', 'refused'))])
        self.assertEqual(self.go(which='old').count('r 00'), 1)

    def test_kick_then_long_level(self):
        for d, volt in ((1, 8.0), (2, 8.75)):
            out = self.go(f'aw8691_drive={d}', f'play={FULL}', 'wait=1000', 'play=0', 'remove')
            kick, rest = plays(out)
            self.assertEqual((kick['volt'], kick['gain'], kick['repeat'], kick['boost']), (volt, 0x20, False, True))
            self.assertEqual([len(p) for p in kick['parts']], [148, 590, 590, 590])
            self.assertEqual(max(map(abs, kick['parts'][0])), 127)
            self.assertEqual(max(map(abs, kick['data'][148:])), 39)
            self.assertEqual((rest['t'], rest['volt'], rest['gain'], rest['repeat']), (100, 6.25, 0x0e, True))
            # one sine without a phase jump, also at the joins
            for n, v in enumerate(kick['data']):
                self.assertAlmostEqual(v, (127 if n < 148 else 39) * math.sin(2 * math.pi * n / 59), delta=0.8)

    def test_never_above_stock(self):
        short, long_level = stock_short(), 6.25 * 0x0e / 128 * 127 / 128
        for d in (1, 2):
            kick = plays(self.go(f'aw8691_drive={d}', f'play={FULL}', 'wait=50', 'play=0'))[0]
            x = drive(kick)
            self.assertLessEqual(max(map(abs, x[:148])), max(map(abs, short)) + 1e-9)
            self.assertLessEqual(max(map(abs, x[148:])), long_level)
            for q in (5, 10, 20, 32, 60):
                limit = max(resonator(short, q), resonator([long_level * math.sin(2 * math.pi * n / 59) for n in range(9600)], q))
                self.assertLessEqual(resonator(x, q), limit * 1.02, f'drive {d}, Q {q}')

    def test_magnitude_scales(self):
        for d in (0, 1, 2):
            half = plays(self.go(f'aw8691_drive={d}', 'play=32768', 'wait=200', 'play=0'))
            self.assertEqual([p['gain'] for p in half], [8] if d == 0 else [17, 8])

    def test_tap_ends_at_the_daily_voltage(self):
        out = self.go('aw8691_drive=2', f'play={FULL}', 'wait=40', 'play=0', 'wait=500')
        self.assertEqual(len(plays(out)), 1)
        self.assertEqual(out[-1], 'end bst=1 reset=0')
        self.assertFalse([x for x in out if x.startswith(('warn', 'err'))])

    def test_kicks_need_a_gap(self):
        out = self.go('aw8691_drive=2', f'play={FULL}', 'wait=20', 'play=0', 'wait=10', f'play={FULL}', 'wait=20',
                      'play=0', 'wait=40', f'play={FULL}')
        self.assertEqual([p['volt'] for p in plays(out)], [8.75, 6.25, 8.75])

    def test_level_change_goes_on_at_the_long_level(self):
        out = self.go('aw8691_drive=2', f'play={FULL}', 'wait=20', 'play=40000', 'wait=300', 'play=0')
        self.assertEqual([p['volt'] for p in plays(out)], [8.75, 6.25])

    def test_waveforms_loaded_once(self):
        out = self.go('aw8691_drive=2', *([f'play={FULL}', 'wait=30', 'play=0', 'wait=100'] * 3), 'aw8691_drive=0', f'play={FULL}')
        self.assertEqual(len([x for x in out if x.startswith('w 42')]), 5 + 59 + 13 + 59 + 148 + 590)
        self.assertEqual(plays(out)[-1]['parts'], plays(self.go(f'play={FULL}'))[0]['parts'])

    def test_failed_waveform_load(self):
        """One I2C error half way through the load: plain starts and later kicks play the right data."""
        plain = plays(self.go(f'play={FULL}'))[0]['parts']
        kick = plays(self.go('aw8691_drive=2', f'play={FULL}'))[0]['parts']
        for n in (0, 1, 3, 12, 40, 300, 809):
            out = self.go('aw8691_drive=2', f'failload={n}', f'play={FULL}', 'wait=50', 'play=0', 'wait=100',
                          'aw8691_drive=0', f'play={FULL}', 'wait=200', 'play=0', 'wait=100', 'aw8691_drive=2', f'play={FULL}')
            self.assertIn('err Failed to start playback: -5', out)
            self.assertEqual([p['parts'] for p in plays(out)], [plain, kick], n)

    def test_chip_fault_ends_the_kicks(self):
        for bits in ('04', '02'):
            out = self.go('aw8691_drive=2', f'play={FULL}', 'wait=20', f'sysst={bits}', 'play=0', 'sysst=00', 'wait=100',
                          f'play={FULL}', 'wait=30', 'play=0', 'wait=100', 'aw8691_drive=0', f'play={FULL}', 'play=0',
                          'wait=100', 'aw8691_drive=2', f'play={FULL}')
            self.assertEqual([p['volt'] for p in plays(out)], [8.75, 6.25, 6.25, 8.75])
            self.assertEqual(len([x for x in out if x.startswith('warn Fault')]), 1)

    def test_time_limit_holds(self):
        out = self.go('aw8691_drive=2', 'max_play_ms=50', f'play={FULL}', 'wait=1000')
        self.assertEqual(len(plays(out)), 1)
        self.assertIn('warn Play time limit (50 ms) reached, stopping', out)
        self.assertEqual(out[-1], 'end bst=1 reset=0')

    def test_errors_hold_the_chip_in_reset(self):
        for steps in (['fail=34', f'play={FULL}', 'wait=20', 'play=0'], [f'play={FULL}', 'wait=20', 'fail=34', 'wait=200'],
                      [f'play={FULL}', 'wait=20', 'stuck', 'wait=200'], [f'play={FULL}', 'wait=20', 'stuck', 'play=0']):
            out = self.go('aw8691_drive=2', *steps)
            # A refused boost write before GO leaves the old voltage and a chip in standby
            self.assertTrue(out[-1] in ('end bst=1 reset=0',) and not plays(out) or out[-1].endswith('reset=1'), (steps, out[-1]))

    def test_suspend_and_removal_during_a_kick(self):
        for end in ('suspend', 'remove', 'shutdown', 'close'):
            out = self.go('aw8691_drive=2', f'play={FULL}', 'wait=20', end, 'wait=500')
            self.assertEqual(len(plays(out)), 1, end)
            self.assertIn('w 34 0d', out)

    def test_parameter_range(self):
        for value in ('3', '8', '-1'):
            out = self.go(f'aw8691_drive={value}', f'play={FULL}')
            self.assertIn('param -22', out)
            self.assertEqual(plays(out)[0]['volt'], 6.25)

    def test_peak_current_and_protection_bits_untouched(self):
        out = self.go('aw8691_drive=2', f'play={FULL}', 'wait=300', 'play=0')
        self.assertEqual({int(x.split()[2], 16) & 7 for x in out if x.startswith('w 34')}, {5})
        written = {x.split()[1] for x in out if x.startswith('w ')}
        self.assertFalse(written & {'20', '2c', '2d', '2f', '30', '31', '32', '33', '35', '37', '38'})
        self.assertEqual(written, {x.split()[1] for x in self.go(f'play={FULL}', 'play=0', which='old') if x.startswith('w ')})


if __name__ == '__main__':
    unittest.main()
