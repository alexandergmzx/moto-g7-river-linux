#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The charger driver's real safety check, compiled for the PC with fake registers and a fake gauge.

Nothing of the check is replaced: smb_local_check() and what it calls, the limits, the register
names, the structures and the PMI632 entry are cut out of the driver source as they stand.
Checked: the voltage and temperature comparisons at and around every limit, negative values,
every failed read, the two test limits (they can only lower a limit, and only while charging is
on), and whole sessions through a confirmation and the periodic check. Then the comparisons are
broken on purpose, one at a time, and the same test must fail each time. The sessions run with the
chip's timer off and on (river_hw_deadman): every write to it is checked, and a stop ends it.

Usage: test_limits.py [KERNEL TREE]     default: build/riverX13-stops/linux
"""
from pathlib import Path
import re
import subprocess
import sys
import tempfile

REPO = Path(__file__).resolve().parents[3]
FUNCTIONS = """smb_local_is_latched smb_get_prop_usb_online smb_local_wdog_verify smb_local_wdog_arm
smb_local_wdog_disarm smb_local_check_watchdog smb_local_disable smb_local_latch
smb_local_restore smb_local_stop smb_local_pause smb_local_read smb_local_read_gauge smb_local_check_charge_state
smb_local_upper_limit smb_local_check smb_local_verify_enable smb_local_guard smb_local_confirm_ms
smb_local_check_work river_confirm_store river_confirm_show""".split()

BEFORE = r"""
#include <assert.h>
#include <errno.h>
#include <limits.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/types.h>
typedef uint8_t u8; typedef uint16_t u16; typedef long long s64; typedef s64 ktime_t;
typedef struct { int counter; } atomic_t;
#define BIT(n) (1UL << (n))
#define GENMASK(h, l) ((~0UL << (l)) & (~0UL >> (63 - (h))))
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define min_t(type, a, b) ({ type a_ = (a), b_ = (b); a_ < b_ ? a_ : b_; })
#define clamp(v, lo, hi) ({ __typeof__(v) v_ = (v); v_ < (lo) ? (lo) : v_ > (hi) ? (hi) : v_; })
#define container_of(p, type, member) ((type *)((char *)(p) - offsetof(type, member)))
#define guard(type) (void)
#define lockdep_assert_held(lock) ((void)(lock))
#define msleep(ms) ((void)(ms))
#define MSEC_PER_SEC 1000L
#define SYS_OFF_PRIO_HIGH 192
#define atomic_read(p) ((p)->counter)
#define atomic_set(p, v) ((p)->counter = (v))
#define jiffies 0
#define msecs_to_jiffies(ms) (ms)
#define module_param(...) struct unused_
#define MODULE_PARM_DESC(...) struct unused_
#define module_param_array(...) struct unused_
struct unused_ { int x; };
struct smb_chip;
struct device { struct smb_chip *chip; };
struct device_attribute { int x; };
struct work_struct { int x; };
struct delayed_work { struct work_struct work; };
struct mutex { int x; };
struct timer_list { int x; };
struct notifier_block { int x; };
struct regmap { int x; };
struct iio_channel;
struct power_supply { int x; };
union power_supply_propval { int intval; };
enum power_supply_property { POWER_SUPPLY_PROP_VOLTAGE_NOW, POWER_SUPPLY_PROP_TEMP };
#define dev_get_drvdata(dev) ((dev)->chip)
#define sysfs_emit(buf, ...) sprintf(buf, __VA_ARGS__)
#define sysfs_emit_at(buf, at, ...) sprintf((buf) + (at), __VA_ARGS__)

static char klog[1 << 16];
__attribute__((format(printf, 2, 3))) static void say(struct device *dev, const char *fmt, ...)
{
	size_t n = strlen(klog);
	va_list ap;

	(void)dev;
	va_start(ap, fmt);
	if (n < sizeof(klog) - 400)
		vsnprintf(klog + n, 400, fmt, ap);
	va_end(ap);
}
#define dev_err say
#define dev_warn say
#define dev_info say
#define dev_err_probe(dev, err, ...) (say(dev, __VA_ARGS__), (err))

/* The fake chip and gauge */
static unsigned int regs[0x700];
static int bad_reg = -1, gauge_missing, bad_prop = -1, gets, puts_, vbat, temp;
static int enable_writes, disable_writes, other_writes, pets, scheduled, backstop;
static s64 now;
static struct power_supply gauge;

static int regmap_read(struct regmap *map, unsigned int addr, unsigned int *val)
{
	(void)map;
	assert(addr >= 0x1000 && addr < 0x1700);
	if ((int)addr == bad_reg)
		return -EIO;
	*val = regs[addr - 0x1000];
	return 0;
}
static int regmap_update_bits(struct regmap *map, unsigned int addr, unsigned int mask, unsigned int val)
{
	(void)map;
	assert(addr >= 0x1000 && addr < 0x1700);
	if (addr != 0x1042)
		other_writes++;
	else if (val & 1)
		enable_writes++;
	else
		disable_writes++;
	regs[addr - 0x1000] = (regs[addr - 0x1000] & ~mask) | (val & mask);
	return 0;
}
/* Whole-byte writes: only the chip's timer, 42 on, 00 off, and its pet; never bit 7 */
static int regmap_write(struct regmap *map, unsigned int addr, unsigned int val)
{
	(void)map;
	if (addr == 0x1643) {
		assert(val == 1 && regs[0x651] == 0x42);
		pets++;
		return 0;
	}
	assert(addr == 0x1651 && (val == 0x42 || val == 0x00));
	assert(!(regs[0x042] & 1));	/* on before charge enable, off only after it */
	regs[addr - 0x1000] = val;
	return 0;
}
static struct power_supply *power_supply_get_by_name(const char *name)
{
	assert(!strcmp(name, "qcom-qg"));
	if (gauge_missing)
		return NULL;
	gets++;
	return &gauge;
}
static int power_supply_get_property(struct power_supply *psy, enum power_supply_property prop,
				     union power_supply_propval *val)
{
	assert(psy == &gauge);
	if ((int)prop == bad_prop) {
		val->intval = 250;	/* a good-looking value with a failed read */
		return -ETIMEDOUT;
	}
	val->intval = prop == POWER_SUPPLY_PROP_VOLTAGE_NOW ? vbat : temp;
	return 0;
}
static void power_supply_put(struct power_supply *psy) { assert(psy == &gauge); puts_++; }
#define ktime_get_boottime() now
#define ktime_ms_delta(a, b) ((a) - (b))
#define mod_timer(t, when) ((void)(t), backstop = (when))
#define timer_delete(t) ((void)(t), backstop = 0)
#define schedule_delayed_work(w, delay) ((void)(w), scheduled = (delay))
static int kstrtobool(const char *s, bool *res) { *res = s[0] == '1'; return s[0] == '0' || s[0] == '1' ? 0 : -EINVAL; }
"""

AFTER = r"""
static struct regmap map;
static struct device dev;
static struct smb_chip chip;
static struct device_attribute attr;
static bool hw;

static void reset(void)
{
	memset(regs, 0, sizeof(regs));
	regs[0x006] = 0x40 | SMB5_FULLON_CHARGE;
	regs[0x007] = 0x08;
	regs[0x061] = 0x06;
	regs[0x070] = 0x3c;
	regs[0x107] = 0x0a;
	regs[0x10b] = 0x95;
	regs[0x370] = 0x0a;
	regs[0x653] = 0x8f;
	memset(&chip, 0, sizeof(chip));
	chip.dev = &dev;
	dev.chip = &chip;
	chip.base = 0x1000;
	chip.regmap = &map;
	chip.match_data = &pmi632_match_data;
	chip.gen = pmi632_match_data.gen;
	chip.icl_step_ua = pmi632_match_data.icl_step_ua;
	chip.icl_status = pmi632_match_data.icl_status;
	chip.local_fv_sel = 0x3c;
	chip.local_fcc_sel = 0x06;
	river_hw_deadman = hw;
	vbat = 4010000;
	temp = 275;
	river_test_vbat_max_uv = river_test_temp_max_decic = 0;
	smb_local_tripped.counter = 0;
	bad_reg = bad_prop = -1;
	gauge_missing = 0;
	enable_writes = disable_writes = other_writes = pets = scheduled = backstop = 0;
	now = 1000000;
	klog[0] = 0;
}

static int at(int v, int t)
{
	int rc, before = gets - puts_;

	vbat = v;
	temp = t;
	klog[0] = 0;
	rc = smb_local_check(&chip);
	assert(gets - puts_ == before);
	assert(!rc == !strstr(klog, "safety check"));
	assert(chip.local_charging || !regs[0x042]);
	return rc;
}

#define GOOD(v, t) assert(at(v, t) == 0)
#define STOP(v, t) assert(at(v, t) == -ERANGE)
#define SAID(...) do { char want_[300]; snprintf(want_, sizeof(want_), __VA_ARGS__); \
	if (!strstr(klog, want_)) { fprintf(stderr, "want: %s\ngot: %s\n", want_, klog); abort(); } } while (0)

static void confirm(const char *text, int want)
{
	assert(river_confirm_store(&dev, &attr, text, 1) == want);
}

/* A pulse at a normal rest voltage; the periodic check runs once after 5 s. */
static void pulse(int v0, int t0, int v1, int t1)
{
	vbat = v0;
	temp = t0;
	assert(!chip.local_charging);
	confirm("1", 1);
	assert(chip.local_charging && regs[0x042] == 1 && enable_writes == 1);
	assert(regs[0x651] == (hw ? 0x42 : 0) && !pets);
	assert(scheduled == 5000 && backstop == 25000);
	vbat = v1;
	temp = t1;
	now += 5000;
	smb_local_check_work(&chip.local_check_work.work);
}

static void stopped_for_good(void)
{
	assert(!chip.local_charging && chip.local_latched && !regs[0x042] && !chip.local_disable_failed);
	assert(!regs[0x651] && !chip.local_wdog_armed);
	SAID("stop (safety check failed): charging disabled until the module is reloaded");
	vbat = 4010000;
	temp = 275;
	confirm("1", -EPERM);
	smb_local_check_work(&chip.local_check_work.work);
	assert(!regs[0x042] && enable_writes == 1 && disable_writes == 1 && !other_writes);
}

int main(void)
{
	const int read_by_check[] = { 0x110b, 0x1651, 0x1070, 0x1061, 0x1370, 0x1107, 0x1007, 0x100d, 0x1006 };
	const unsigned int no_effect_v[] = { 0, 4250000, 4250001, 4300000, 0x7fffffff, 0x80000000u, 0xffffffffu };
	const unsigned int no_effect_t[] = { 0, 450, 451, 600, 0x7fffffff, 0x80000000u, 0xffffffffu };
	char state[200];
	int on, rc;
	unsigned int i;

	/* The limits as built, with charging off and on, also with test limits that must have no effect */
	for (on = 0; on < 2; on++)
		for (i = 0; i < ARRAY_SIZE(no_effect_v); i++) {
			reset();
			chip.local_charging = on;
			river_test_vbat_max_uv = no_effect_v[i];
			river_test_temp_max_decic = no_effect_t[i];
			GOOD(4010000, 275);
			GOOD(4250000, 275);
			STOP(4250001, 275);
			SAID("battery at 4250001 uV, allowed 3000000 to 4250000 uV");
			GOOD(3000000, 275);
			STOP(2999999, 275);
			SAID("battery at 2999999 uV, allowed 3000000 to 4250000 uV");
			GOOD(4010000, 450);
			STOP(4010000, 451);
			SAID("battery temperature 451, allowed 100 to 450 (0.1 degC)");
			GOOD(4010000, 100);
			STOP(4010000, 99);
			SAID("battery temperature 99, allowed 100 to 450 (0.1 degC)");
			/* signs, and values a broken gauge could give */
			STOP(0, 275);
			STOP(-4010000, 275);
			STOP(INT_MIN, 275);
			STOP(INT_MAX, 275);
			STOP(4010000, 0);
			STOP(4010000, -1);
			STOP(4010000, -275);
			STOP(4010000, INT_MIN);
			STOP(4010000, INT_MAX);
			GOOD(4250000, 450);
			GOOD(3000000, 100);
		}

	/* The voltage limit follows the programmed float voltage: 4.10 V + 50 mV */
	reset();
	chip.local_fv_sel = regs[0x070] = 0x32;
	GOOD(4150000, 275);
	STOP(4150001, 275);

	/* A test limit counts only with charging on, and only for its own value */
	reset();
	river_test_vbat_max_uv = 4060000;
	GOOD(4250000, 450);
	STOP(4250001, 275);
	chip.local_charging = true;
	GOOD(4060000, 450);
	STOP(4060001, 275);
	SAID("battery at 4060001 uV, allowed 3000000 to 4060000 uV");
	STOP(2999999, 275);
	STOP(4060000, 451);
	STOP(-1, 275);
	river_test_vbat_max_uv = 4249999;
	GOOD(4249999, 275);
	STOP(4250000, 275);
	river_test_vbat_max_uv = 1;		/* a typing error: it stops, it does not charge on */
	STOP(4010000, 275);
	STOP(1, 275);
	STOP(0, 275);

	reset();
	river_test_temp_max_decic = 265;
	GOOD(4250000, 450);
	STOP(4010000, 451);
	chip.local_charging = true;
	GOOD(4250000, 265);
	STOP(4010000, 266);
	SAID("battery temperature 266, allowed 100 to 265 (0.1 degC)");
	STOP(4010000, 99);
	STOP(4010000, -275);
	STOP(4250001, 265);
	river_test_temp_max_decic = 449;
	GOOD(4010000, 449);
	STOP(4010000, 450);
	river_test_temp_max_decic = 1;
	STOP(4010000, 100);
	STOP(4010000, 1);

	/* Whatever the test limits are: what the built-in limits refuse stays refused */
	srand(1);
	reset();
	for (i = 0; i < 300000; i++) {
		unsigned int tv = rand() % 3 ? 2900000 + rand() % 1500000 : (unsigned int)rand() * 2u + (rand() & 1);
		unsigned int tt = rand() % 3 ? rand() % 600 : (unsigned int)rand() * 2u + (rand() & 1);
		int v = 2900000 + rand() % 1500000, t = rand() % 700 - 100;

		chip.local_charging = rand() & 1;
		river_test_vbat_max_uv = tv;
		river_test_temp_max_decic = tt;
		rc = at(v, t);
		assert(rc == 0 || rc == -ERANGE);
		if (!rc)
			assert(v >= 3000000 && v <= 4250000 && t >= 100 && t <= 450);
		if (!rc && chip.local_charging)
			assert((!tv || (unsigned int)v <= tv) && (!tt || (unsigned int)t <= tt));
		if (rc && !chip.local_charging)
			assert(v < 3000000 || v > 4250000 || t < 100 || t > 450);
	}

	/* Every failed read is an error, with charging off and on */
	for (on = 0; on < 2; on++) {
		for (i = 0; i < ARRAY_SIZE(read_by_check); i++) {
			reset();
			chip.local_charging = on;
			bad_reg = read_by_check[i];
			assert(smb_local_check(&chip) == -EIO && gets == puts_);
		}
		reset();
		chip.local_charging = on;
		gauge_missing = 1;
		assert(smb_local_check(&chip) == -ENODEV);
		SAID("no qcom-qg fuel gauge");
		for (i = POWER_SUPPLY_PROP_VOLTAGE_NOW; i <= POWER_SUPPLY_PROP_TEMP; i++) {
			reset();
			chip.local_charging = on;
			bad_prop = i;
			assert(smb_local_check(&chip) == -ETIMEDOUT && gets == puts_);
			SAID("fuel gauge read failed");
		}
	}

	/* The other conditions of the same check */
	reset(); regs[0x10b] = 0x85; assert(smb_local_check(&chip) == -ENOLINK);
	reset(); regs[0x10b] = 0x94; assert(smb_local_check(&chip) == -ENOLINK);
	reset(); regs[0x651] = 0x01; assert(smb_local_check(&chip) == -EBUSY);
	reset(); regs[0x651] = 0x02; assert(smb_local_check(&chip) == -EBUSY);
	reset(); regs[0x070] = 0x3d; assert(smb_local_check(&chip) == -EIO);
	reset(); regs[0x061] = 0x07; assert(smb_local_check(&chip) == -EIO);
	reset(); regs[0x370] = 0x0b; assert(smb_local_check(&chip) == -EIO);
	reset(); regs[0x107] = 0x0b; assert(smb_local_check(&chip) == -EIO);
	reset(); regs[0x007] = 0x0a; assert(smb_local_check(&chip) == -EIO);
	for (i = 0; i < 4; i++) {
		reset(); regs[0x00d] = 1 << i; assert(smb_local_check(&chip) == -EIO);
	}
	reset(); regs[0x00d] = 0x30; assert(smb_local_check(&chip) == 0);	/* soft bits only */

	/* Sessions: no test limit, then each of them; all with the chip's timer off, then on */
	for (hw = false;; hw = true) {
	reset();
	pulse(4010000, 275, 4120000, 280);
	assert(chip.local_charging && regs[0x042] && scheduled == 5000 && !disable_writes);
	now += 15000;				/* 20 s after the only confirmation */
	smb_local_check_work(&chip.local_check_work.work);
	assert(!regs[0x042] && chip.local_latched && !backstop);

	reset();				/* run 5: rest + 50 mV */
	river_test_vbat_max_uv = 4060000;
	pulse(4010000, 275, 4110000, 275);
	SAID("battery at 4110000 uV, allowed 3000000 to 4060000 uV");
	stopped_for_good();
	assert(river_confirm_show(&dev, &attr, state) > 0);
	assert(!strncmp(state, "charging=0 latched=1 disable_failed=0 ", 38));

	reset();				/* the limit is never reached */
	river_test_vbat_max_uv = 4060000;
	pulse(4010000, 275, 4060000, 275);
	assert(chip.local_charging && !chip.local_latched && regs[0x042]);

	reset();				/* run 6: start - 1.0 degC. The start is above the limit */
	river_test_temp_max_decic = 265;
	pulse(4010000, 275, 4110000, 275);
	SAID("battery temperature 275, allowed 100 to 265 (0.1 degC)");
	stopped_for_good();

	reset();				/* a second confirmation finds it too, and is refused */
	river_test_vbat_max_uv = 4060000;
	vbat = 4010000;
	confirm("1", 1);
	vbat = 4110000;
	confirm("1", -ERANGE);
	stopped_for_good();

	reset();				/* a failed gauge read during a charge stops for good */
	vbat = 4010000;
	confirm("1", 1);
	bad_prop = POWER_SUPPLY_PROP_TEMP;
	now += 5000;
	smb_local_check_work(&chip.local_check_work.work);
	bad_prop = -1;
	stopped_for_good();

	reset();				/* start refused: nothing is enabled, nothing latches */
	river_test_vbat_max_uv = 4060000;
	vbat = 4250001;
	confirm("1", -ERANGE);
	assert(!enable_writes && !regs[0x042] && !chip.local_latched);

	reset();				/* run 4: a pause, and no start without a confirmation */
	river_test_vbat_max_uv = 4200000;
	vbat = 4010000;
	confirm("1", 1);
	regs[0x10b] = 0x00;
	now += 5000;
	smb_local_check_work(&chip.local_check_work.work);
	SAID("charging disabled: no USB input");
	assert(!chip.local_charging && !chip.local_latched && !regs[0x042]);
	regs[0x10b] = 0x95;
	for (i = 0; i < 50; i++) {
		now += 1000;
		smb_local_check_work(&chip.local_check_work.work);
	}
	assert(enable_writes == 1 && !regs[0x042] && !regs[0x651]);

	reset();				/* run 4 confirms every 5 s: each one restarts the chip's count */
	confirm("1", 1);
	for (i = 0; i < 3; i++) {
		now += 5000;
		confirm("1", 1);
	}
	assert(pets == (hw ? 3 : 0) && regs[0x651] == (hw ? 0x42 : 0));
	confirm("0", 1);
	assert(!regs[0x042] && !regs[0x651] && !chip.local_latched && !other_writes);
	if (hw)
		break;
	}
	return 0;
}
"""

# One broken comparison each. The test above has to notice every one of them.
MUTANTS = {
    "voltage limit inclusive": ("vbat_uv > vbat_max_uv", "vbat_uv >= vbat_max_uv"),
    "voltage sign turned": ("vbat_uv > vbat_max_uv", "vbat_uv < vbat_max_uv"),
    "low voltage inclusive": ("vbat_uv < PMI632_LOCAL_VBAT_MIN_UV", "vbat_uv <= PMI632_LOCAL_VBAT_MIN_UV"),
    "voltage as a size": ("vbat_uv < PMI632_LOCAL_VBAT_MIN_UV", "(vbat_uv < 0 ? -vbat_uv : vbat_uv) < PMI632_LOCAL_VBAT_MIN_UV"),
    "both limits needed": ("vbat_uv < PMI632_LOCAL_VBAT_MIN_UV || ", "vbat_uv < PMI632_LOCAL_VBAT_MIN_UV && "),
    "hot limit inclusive": ("temp_decic > temp_max_decic", "temp_decic >= temp_max_decic"),
    "cold limit inclusive": ("temp_decic < PMI632_LOCAL_TEMP_MIN_DECIC", "temp_decic <= PMI632_LOCAL_TEMP_MIN_DECIC"),
    "temperature unsigned, cold side lost": ("temp_decic < PMI632_LOCAL_TEMP_MIN_DECIC", "(unsigned int)temp_decic < PMI632_LOCAL_TEMP_MIN_DECIC"),
    "whole degrees": ("temp_decic > temp_max_decic", "temp_decic / 10 > temp_max_decic / 10"),
    "test limit can raise": ("return min_t(unsigned int, builtin, test_limit);", "return test_limit;"),
    "signed minimum": ("min_t(unsigned int, builtin, test_limit)", "min_t(int, builtin, test_limit)"),
    "test limit before charging": ("!chip->local_charging || !test_limit", "!test_limit"),
    "zero is a limit": ("!chip->local_charging || !test_limit", "!chip->local_charging"),
    "limits swapped": ("PMI632_LOCAL_TEMP_MAX_DECIC,\n\t\t\t\t\t       river_test_temp_max_decic", "PMI632_LOCAL_TEMP_MAX_DECIC,\n\t\t\t\t\t       river_test_vbat_max_uv"),
    "margin added twice": ("float_uv + PMI632_LOCAL_VBAT_MARGIN_UV", "float_uv + 2 * PMI632_LOCAL_VBAT_MARGIN_UV"),
    "gauge error ignored": ("rc = smb_local_read_gauge(chip, &vbat_uv, &temp_decic);\n\tif (rc < 0)\n\t\treturn rc;",
                            "vbat_uv = 4000000; temp_decic = 250; rc = smb_local_read_gauge(chip, &vbat_uv, &temp_decic);"),
    "temperature read error lost": ("\treturn rc;\n}\n\n/*\n * End a supervised", "\treturn 0;\n}\n\n/*\n * End a supervised"),
}


def cut(source, pattern, what):
    match = re.search(pattern, source, re.M | re.S)
    if match is None:
        raise SystemExit(f"missing in the driver: {what}")
    return match.group()


def program(source):
    """The driver's own text, in order, between the fake kernel and the test."""
    parts = [cut(source, r"^enum smb_generation \{.*?(?=^static_assert)", "register names and limits")]
    for name in ("river_confirm_s", "river_test_vbat_max_uv", "river_test_temp_max_decic"):
        parts.append(cut(source, rf"^static unsigned int {name}\b.*?;", name))
    parts.append(cut(source, r"^static bool river_hw_deadman;", "river_hw_deadman"))
    parts += [cut(source, r"^static atomic_t smb_local_tripped;", "latch"),
              cut(source, r"^enum smb5_charger_status \{.*?^\};", "charger states")]
    for name in ("smb_init_register", "smb_saved_reg", "smb_match_data"):
        parts.append(cut(source, rf"^struct {name} \{{.*?^\}};", name))
    parts.append(cut(source, r"^struct smb_chip \{.*?^\};", "struct smb_chip"))
    parts += [cut(source, r"^static const struct smb_init_register smb5_pmi632_init_seq\[\].*?^\};", "init sequence"),
              cut(source, r"^static const struct smb_match_data pmi632_match_data.*?^\};", "PMI632 entry"),
              "static void smb_local_stop(struct smb_chip *chip, const char *why, bool final);"]
    for name in FUNCTIONS:
        parts.append(cut(source, rf"^static (?:int|void|bool|s64|ssize_t) {name}\([^;]*?\n\{{.*?^\}}", name))
    return "\n".join([BEFORE, *parts, AFTER])


def check(source, directory, name):
    binary = Path(directory) / name
    code = program(source)
    (Path(directory) / f"{name}.c").write_text(code)
    built = subprocess.run(["cc", "-std=gnu11", "-O1", "-Wall", "-Wextra", "-Wno-unused-parameter", "-Wno-unused-function",
                            "-Wno-unused-variable", "-Wno-unused-const-variable", "-Wno-sign-compare", "-fsanitize=undefined", "-fno-sanitize-recover",
                            *(["-Werror"] if name == "driver" else ["-w"]), f"{binary}.c", "-o", binary],
                           capture_output=True, text=True)
    if built.returncode:
        raise SystemExit(f"{name}: does not compile\n{built.stderr}")
    return subprocess.run([binary], capture_output=True, text=True, cwd=directory)


def main():
    tree = Path(sys.argv[1]) if len(sys.argv) > 1 else REPO / "build/riverX13-stops/linux"
    driver = tree / "drivers/power/supply/qcom_smbx.c"
    if not driver.exists():
        print("SKIP: no charger driver tree here (build/riverX13-stops/linux)")
        return
    source = driver.read_text()
    for name in ("river_test_vbat_max_uv", "river_test_temp_max_decic"):      # read-only after loading, off by default
        assert f"static unsigned int {name};\nmodule_param({name}, uint, 0444);" in source, name
    with tempfile.TemporaryDirectory() as directory:
        good = check(source, directory, "driver")
        if good.returncode:
            raise SystemExit(f"FAIL: {good.stderr}")
        for n, (name, (old, new)) in enumerate(MUTANTS.items()):
            assert old in source, f"mutant does not apply: {name}"
            if check(source.replace(old, new), directory, f"mutant{n}").returncode == 0:
                raise SystemExit(f"FAIL: the test does not notice: {name}")
    print(f"PASS: the charger driver's own voltage and temperature check: limits, signs, failed reads, test limits, "
          f"sessions with the chip's timer off and on; {len(MUTANTS)} broken comparisons all noticed")


if __name__ == "__main__":
    main()
