#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Run the real tmd3702.c of riverX08 on the PC against a simulated chip and supply.

Usage: python3 tests/river-proximity/test_driver.py
Needs the kernel clone and the riverX08 worktree (both untracked); skipped without them.
Checks: the defaults write the same registers as river29's driver, every variant stays inside
the datasheet's ranges, and the chip sleeps before its supply goes off.
"""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
from river_prox_phone import VARIANTS   # noqa: E402

NEW = ROOT / 'build/riverX08/linux/drivers/iio/light/tmd3702.c'
CLONE = ROOT / 'src/linux-msm8953'

STUB = r'''
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdbool.h>
#include <stdarg.h>
typedef unsigned char u8; typedef unsigned int uint; typedef long ssize_t_;
#define ssize_t ssize_t_
#define EINVAL 22
#define EIO 5
#define ENODEV 19
#define ENOMEM 12
#define EOPNOTSUPP 95
#define ETIMEDOUT 110
#define BIT(n) (1u << (n))
#define GENMASK(h, l) (((~0u) >> (31 - (h))) & ((~0u) << (l)))
#define FIELD_PREP(m, v) (((v) << __builtin_ctz(m)) & (m))
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define MODULE_PARM_DESC(a, b)
#define MODULE_DEVICE_TABLE(a, b)
#define MODULE_DESCRIPTION(a)
#define MODULE_LICENSE(a)
#define module_param(n, t, p) static void __attribute__((constructor)) reg_##n(void) { add_param(#n, &n, sizeof(n)); }
#define IS_ERR(p) ((unsigned long)(p) > -4096UL)
#define PTR_ERR(p) ((long)(p))
#define IIO_LIGHT 0
#define IIO_INTENSITY 1
#define IIO_PROXIMITY 2
#define IIO_MOD_LIGHT_CLEAR 0
#define IIO_MOD_LIGHT_RED 1
#define IIO_MOD_LIGHT_GREEN 2
#define IIO_MOD_LIGHT_BLUE 3
#define IIO_CHAN_INFO_RAW 0
#define IIO_VAL_INT 1
#define INDIO_DIRECT_MODE 1
#define I2C_FUNC_SMBUS_BYTE_DATA 1
#define I2C_FUNC_SMBUS_READ_I2C_BLOCK 2
struct param { const char *name; void *p; size_t size; } params[32]; int nparams;
static void add_param(const char *n, void *p, size_t s) { params[nparams++] = (struct param){ n, p, s }; }
struct device { int x; }; struct device_attribute { int x; }; struct attribute { int x; };
struct attribute_group { struct attribute **attrs; };
struct mutex { int held; };
static void mutex_lock(struct mutex *m) { if (m->held++) abort(); }
static void mutex_unlock(struct mutex *m) { if (--m->held) abort(); }
#define devm_mutex_init(d, m) 0
struct i2c_client { struct device dev; int adapter; };
struct iio_chan_spec { int type, modified, channel2, address, info_mask_separate; };
struct iio_dev; struct iio_info { const struct attribute_group *attrs;
  int (*read_raw)(struct iio_dev *, struct iio_chan_spec const *, int *, int *, long); };
struct iio_dev { struct device dev; const char *name; const struct iio_info *info; const struct iio_chan_spec *channels;
  int num_channels, modes; char priv[256]; };
static struct iio_dev the_dev;
#define iio_priv(d) ((void *)(d)->priv)
#define dev_to_iio_dev(d) ((struct iio_dev *)(d))
#define devm_iio_device_alloc(d, s) (memset(&the_dev, 0, sizeof the_dev), (s) > 256 ? NULL : &the_dev)
#define devm_iio_device_register(d, i) 0
struct iio_dev_attr { struct device_attribute dev_attr_; struct { struct attribute attr; } dev_attr; };
#define IIO_DEVICE_ATTR_RO(n, a) struct iio_dev_attr iio_dev_attr_##n; ssize_t (*detail_show)(struct device *, struct device_attribute *, char *) = n##_show
struct of_device_id { const char *compatible; }; struct i2c_device_id { const char name[20]; };
struct i2c_driver { struct { const char *name; const struct of_device_id *of_match_table; } driver;
  int (*probe)(struct i2c_client *); const struct i2c_device_id *id_table; };
static const struct i2c_driver *the_driver;
#define module_i2c_driver(d) static void __attribute__((constructor)) reg_drv(void) { the_driver = &d; }
#define i2c_check_functionality(a, f) 1
#define dev_info(d, ...) ((void)(d))
#define dev_warn(d, ...) printf("warn\n")
#define dev_warn_ratelimited(d, ...) printf("warn\n")
#define dev_err_probe(d, e, ...) ((int)(e))
/* devm actions, run in reverse order on removal */
static struct { void (*f)(void *); void *a; } act[8]; static int nact;
#define devm_add_action_or_reset(d, f_, a_) (act[nact].f = f_, act[nact++].a = a_, 0)
/* supply */
struct regulator { int uv, on; }; static struct regulator vled_;
static struct regulator *devm_regulator_get_optional(struct device *d, const char *n) { printf("get %s\n", n); return &vled_; }
static int regulator_set_voltage(struct regulator *r, int a, int b) { printf("uv %d %d\n", a, b); r->uv = a; return 0; }
static int regulator_get_voltage(struct regulator *r) { return r->uv; }
static int regulator_enable(struct regulator *r) { r->on++; printf("supply on\n"); return 0; }
static int regulator_disable(struct regulator *r) { r->on--; printf("supply off\n"); return 0; }
/* chip */
static u8 reg[256]; static int cal_timeout;
static void chip_reset(void) { memset(reg, 0, 256); reg[0x82] = 0x1f; reg[0x8d] = 0x40; reg[0x8e] = 0x4f; reg[0x8f] = 0x80;
  reg[0x90] = 9; reg[0x91] = 1; reg[0x92] = 0x10; reg[0x9e] = 7; reg[0xab] = 4; reg[0xac] = 0x3f; reg[0xae] = 0x3f; reg[0xd9] = 0x50; reg[0xf2] = 0x44; }
static int i2c_smbus_read_byte_data(struct i2c_client *c, u8 r) { return reg[r]; }
static int i2c_smbus_write_byte_data(struct i2c_client *c, u8 r, u8 v) {
  printf("w %02x %02x\n", r, v);
  if (r == 0xa0 && v == 1) { chip_reset(); return 0; }
  if (r == 0x93) { reg[r] &= ~v; return 0; }
  reg[r] = v;
  if (r == 0xd7 && (v & 1) && !cal_timeout) { reg[0x93] |= 8; reg[0xc0] = 87; }
  return 0; }
static int i2c_smbus_read_i2c_block_data(struct i2c_client *c, u8 r, u8 n, u8 *b) { reg[0x9c] = 0x66; memcpy(b, reg + r, n); return n; }
#define msleep(x) ((void)(x))
#define usleep_range(a, b) ((void)(a))
static int sysfs_emit_at(char *b, int at, const char *f, ...) { va_list a; va_start(a, f); int n = vsnprintf(b + at, 4096 - at, f, a); va_end(a); return n; }
#define sysfs_emit(b, ...) sysfs_emit_at(b, 0, __VA_ARGS__)
'''
MAIN = r'''
int main(int argc, char **argv) {
  static struct i2c_client client; static char buf[4096]; int i, j, v = 0, v2, ret;
  for (i = 1; i < argc; i++) {
    char *eq = strchr(argv[i], '='); int found = 0; *eq = 0;
    if (!strcmp(argv[i], "cal_timeout")) { cal_timeout = 1; continue; }
    for (j = 0; j < nparams; j++) if (!strcmp(params[j].name, argv[i])) {
      unsigned val = strtoul(eq + 1, 0, 0); found = 1;
      if (params[j].size == 1) *(bool *)params[j].p = val; else *(unsigned *)params[j].p = val; }
    if (!found) return 9; }
  chip_reset();
  ret = the_driver->probe(&client); printf("probe %d\n", ret);
  if (!ret) {
    for (i = 0; i < the_dev.num_channels; i++) {
      ret = the_dev.info->read_raw(&the_dev, &the_dev.channels[i], &v, &v2, 0); printf("read %d %d %d\n", i, ret, v); }
#ifdef DETAIL
    detail_show(&the_dev.dev, 0, buf); printf("detail %s", buf);
#endif
  }
  printf("remove\n");
  while (nact--) act[nact].f(act[nact].a);
  printf("balance %d enable %02x\n", vled_.on, reg[0x80]);
  return 0; }
'''


@unittest.skipUnless(NEW.exists() and CLONE.exists(), 'kernel sources not here')
class Driver(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        old = subprocess.run(['git', '-C', str(CLONE), 'show', '8437cb0261ec:drivers/iio/light/tmd3702.c'],
                             check=True, capture_output=True, text=True).stdout
        cls.bins = {}
        for name, text, flags in (('old', old, []), ('new', NEW.read_text(), ['-DDETAIL'])):
            body = '\n'.join(line for line in text.splitlines() if not line.startswith('#include'))
            c = Path(cls.tmp.name, name + '.c')
            c.write_text(STUB + body + MAIN)
            cls.bins[name] = Path(cls.tmp.name, name)
            subprocess.run(['cc', '-std=gnu11', '-w', '-fsanitize=address,undefined', *flags, '-o',
                            str(cls.bins[name]), str(c)], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def go(self, which='new', **params):
        p = subprocess.run([str(self.bins[which]), *(f'{k}={v}' for k, v in params.items())],
                           capture_output=True, text=True, check=True)
        return p.stdout.splitlines()

    def test_defaults_equal_river29(self):
        new = self.go()
        cut = next(i for i, line in enumerate(new) if line.startswith('detail'))
        # the detailed reading is the only addition: its own measurement is 3 writes
        self.assertEqual([x.split()[0] for x in new[cut - 3:cut]], ['w'] * 3)
        self.assertEqual(new[:cut - 3] + new[cut + 1:], self.go('old')[:-1] + [new[-1]])
        self.assertFalse([line for line in new if 'supply' in line or line.startswith(('get', 'uv'))])

    def test_every_variant_is_inside_the_datasheet(self):
        writable = {0x80, 0x81, 0x82, 0x8e, 0x8f, 0x90, 0x93, 0xa0, 0xac, 0xd7, 0xdd, 0xf2}
        for name, params in VARIANTS.items():
            with self.subTest(name):
                out = self.go(**params)
                self.assertIn('probe 0', out)
                self.assertEqual(out[-1], 'balance 0 enable 00')
                self.assertNotIn('warn', out)
                for line in out:
                    if line.startswith('uv'):
                        self.assertTrue(all(2800000 <= int(v) <= 3000000 for v in line.split()[1:]))
                    if not line.startswith('w '):
                        continue
                    r, v = (int(x, 16) for x in line.split()[1:])
                    self.assertIn(r, writable)
                    if r == 0x8f:
                        self.assertFalse(v & 0x30)
                        self.assertLessEqual(v & 0x0f, 6)
                    if r == 0x90:
                        self.assertEqual(v, 0x25)       # bit 5 set: nominal current, not double
                    if r == 0x80:
                        self.assertFalse(v & 0xf8)
                    if r == 0xd7:
                        self.assertIn(v, (0x01, 0x21))

    def test_chip_sleeps_before_the_supply_goes(self):
        for params in ({'vled_mode': 1}, {'vled_mode': 2}, {'vled_mode': 1, 'continuous': 1},
                       {'vled_mode': 2, 'offset_cal': 2}, {'vled_mode': 2, 'offset_cal': 2, 'cal_timeout': 1}):
            with self.subTest(params):
                out = [x for x in self.go(**params) if x.startswith(('w 80', 'supply'))]
                offs = [i for i, x in enumerate(out) if x == 'supply off']
                self.assertTrue(offs)
                for i in offs:
                    self.assertEqual(out[i - 1], 'w 80 00')

    def test_supply_only_during_proximity_readings(self):
        out = self.go(vled_mode=2)
        self.assertEqual(out.count('supply on'), 2)     # in_proximity_raw and the detailed reading

    def test_calibration(self):
        out = self.go(offset_cal=1)
        self.assertIn('w d7 21', out)
        self.assertIn('poffl=0x57', ''.join(out))
        late = self.go(offset_cal=1, cal_timeout=1)
        self.assertIn('probe 0', late)                  # the readings go on without it
        self.assertIn('cal_ret=-110', ''.join(late))
        self.assertIn('w d7 00', late)

    def test_bad_parameters_write_nothing(self):
        for params in ({'drive': 7}, {'drive': 8}, {'vled_uv': 3100000, 'vled_mode': 1}, {'vled_uv': 2700000},
                       {'pulses': 0}, {'pulses': 65}, {'pulse_len': 3}, {'pgain': 4}, {'prate': 30}, {'prate': 256},
                       {'offset_cal': 3}, {'vled_mode': 3}, {'vled_mode': 2, 'continuous': 1}):
            with self.subTest(params):
                out = self.go(**params)
                self.assertIn('probe -22', out)
                self.assertFalse([x for x in out if x.startswith(('w ', 'supply', 'get'))])


if __name__ == '__main__':
    unittest.main()
