// SPDX-License-Identifier: GPL-2.0
/*
 * River-only test of one question: what does a reset during charging leave in the PMI632's
 * charge enable register? It needs the chip's own limits from handover (4.20 V, 1 A, 500 mA
 * input), never writes the float or the input limit, and leaves the chip's watchdog off. For the
 * pulse it lowers the charge current to 300 mA, as the cutoff test of 2026-12-23 did.
 *
 *   (no parameter)         read and log only
 *   arm=1 kind=crash       charging on; when current is proven, a kernel panic. The panic
 *                          notifier below switches charging off before the reset
 *   arm=1 kind=reboot      the same, then an emergency restart: no software stop runs
 *   arm=1 kind=power       the same, then wait for the person's long Power press
 *   recover=1              charging off, without a read first; then 1 A back
 *
 * Registers written, whole constants only: 0x1061 = 06 before charging, 0x1042 = 01 and 00, and
 * 0x1061 = 14 once charging off is verified (else it stays at the lower 06). A wanted reset
 * leaves 0x1061 at 06: the next boot then shows whether the reset kept or renewed the settings.
 *
 * If the reset does not come, the pulse ends in software: the watch loop, on its window end, a
 * limit or a signal; a high-resolution timer that does not need the loop; the panic notifier;
 * the reboot notifier (an ordinary restart, not the emergency one).
 */
#include <linux/atomic.h>
#include <linux/bitops.h>
#include <linux/container_of.h>
#include <linux/delay.h>
#include <linux/device.h>
#include <linux/hrtimer.h>
#include <linux/init.h>
#include <linux/kernel.h>
#include <linux/ktime.h>
#include <linux/module.h>
#include <linux/notifier.h>
#include <linux/of.h>
#include <linux/of_platform.h>
#include <linux/panic.h>
#include <linux/panic_notifier.h>
#include <linux/platform_device.h>
#include <linux/power_supply.h>
#include <linux/reboot.h>
#include <linux/regmap.h>
#include <linux/string.h>

static bool arm;
module_param(arm, bool, 0400);
MODULE_PARM_DESC(arm, "Run the bounded charging pulse (default: read and log only)");

static char *kind = "";
module_param(kind, charp, 0400);
MODULE_PARM_DESC(kind, "With arm=1: crash, reboot or power");

static bool recover;
module_param(recover, bool, 0400);
MODULE_PARM_DESC(recover, "Only write charging off and, once verified, the 1 A charge current");

/* --- host test starts here --- */
#define PMI632_CHARGE_ENABLE	0x1042
#define PMI632_CHARGE_CURRENT	0x1061	/* 50 mA a step */

#define USB_PLUGIN		BIT(4)
#define WATCHDOG_CONFIG_HANDOVER	0x8f
#define FLOAT_4200_MV		0x3c
#define CHARGE_1000_MA		0x14	/* handover */
#define CHARGE_300_MA		0x06	/* the pulse */
#define INPUT_500_MA		0x0a
#define INPUT_STARTED		BIT(7)	/* 0x110b */
#define USBIN_OPT_HANDOVER	0x0c	/* 0x1362 */
#define AICL_HANDOVER		0xc8	/* 0x1380 */

/* Times from charge enable. */
#define STATE_DUE_MS		3000
#define PROVEN_MIN_MS		4000
#define PROVEN_SAMPLES		4	/* in a row with charge current */
#define PROVEN_DUE_MS		10000
#define NOTICE_MS		1000	/* from the announcement to the reset, so the PC gets it */
#define POWER_WINDOW_MS		30000	/* for the long Power press, from the announcement */
#define BACKSTOP_MS		45000	/* without the watch loop */
#define BACKSTOP_RETRY_MS	100
#define INTERVAL_MS		250
#define TEMP_EVERY		4	/* loops */
#define STOP_TRIES		20
#define RESTORE_TRIES		3

#define START_VBAT_MIN_UV	3800000
#define START_VBAT_MAX_UV	4020000	/* charging on USB adds about 0.1 V */
#define VBAT_MIN_UV		3400000
#define VBAT_MAX_UV		4200000
#define IDLE_UA			50000
#define CHARGING_UA		100000
#define DISCHARGE_MAX_UA	150000
#define CHARGE_MAX_UA		450000	/* 300 mA asked: more means it did not take */
#define TEMP_MIN_DECIC		150
#define START_TEMP_MAX_DECIC	350
#define TEMP_MAX_DECIC		400
#define TEMP_RISE_DECIC		80

enum { CHARGE, CONTROL, CONFIG, USB, STATE, FAULT, TEMPFAULT, FLOAT, CURRENT, INPUT, INPUT_NOW,
	SUSPEND, INPUT_PATH = 13, AICL, USBIN_OPT, SAMPLED };
static const unsigned int river_reset_regs[SAMPLED] = {
	0x1042, 0x1651, 0x1653, 0x1310, 0x1006, 0x1007, 0x100d, 0x1070, 0x1061, 0x1370, 0x1107,
	0x1340, 0x1010, 0x110b, 0x1380, 0x1362,
};

enum river_reset_kind { KIND_NONE, KIND_CRASH, KIND_REBOOT, KIND_POWER };

struct river_reset {
	struct regmap *map;
	struct power_supply *gauge;
	struct hrtimer backstop;
	struct notifier_block panic_nb;
	struct notifier_block reboot_nb;
	enum river_reset_kind kind;
	atomic_t stopped;	/* a software stop has begun */
	ktime_t enabled;
	int uv, ua, decic;	/* last gauge readings */
	int start_decic;
};

/* Lock-free and without a read, for every context. The line comes before the write. */
static int river_reset_clear(struct river_reset *c, const char *who)
{
	if (!atomic_xchg(&c->stopped, 1))
		pr_info("river reset: software stop by the %s\n", who);
	return regmap_write(c->map, PMI632_CHARGE_ENABLE, 0);
}

static enum hrtimer_restart river_reset_backstop(struct hrtimer *timer)
{
	struct river_reset *c = container_of(timer, struct river_reset, backstop);

	if (!river_reset_clear(c, "backstop timer"))
		return HRTIMER_NORESTART;
	/* The write failed and the loop may hang: again until it goes out or the pulse code ends. */
	hrtimer_forward_now(timer, ms_to_ktime(BACKSTOP_RETRY_MS));
	return HRTIMER_RESTART;
}

static int river_reset_panic(struct notifier_block *nb, unsigned long event, void *data)
{
	river_reset_clear(container_of(nb, struct river_reset, panic_nb), "panic notifier");
	return NOTIFY_DONE;
}

static int river_reset_reboot(struct notifier_block *nb, unsigned long event, void *data)
{
	river_reset_clear(container_of(nb, struct river_reset, reboot_nb), "reboot notifier");
	return NOTIFY_DONE;
}

static int river_reset_gauge_read(struct river_reset *c, enum power_supply_property prop, int *out)
{
	union power_supply_propval val = { .intval = 0 };
	int rc = power_supply_get_property(c->gauge, prop, &val);

	if (rc) {
		pr_err("river reset: ABORT gauge property %d failed (%d)\n", prop, rc);
		return rc;
	}
	*out = val.intval;
	return 0;
}

static int river_reset_sample(struct river_reset *c, const char *label, int number, long long ms,
			      bool temp, unsigned int *value)
{
	char line[SAMPLED * 8 + 1];
	int i, rc, len = 0;

	for (i = 0; i < SAMPLED; i++) {
		rc = regmap_read(c->map, river_reset_regs[i], &value[i]);
		if (rc) {
			pr_err("river reset: ABORT read of %04x failed (%d)\n", river_reset_regs[i], rc);
			return rc;
		}
		len += scnprintf(line + len, sizeof(line) - len, " %04x=%02x",
				 river_reset_regs[i], value[i]);
	}
	rc = river_reset_gauge_read(c, POWER_SUPPLY_PROP_VOLTAGE_NOW, &c->uv);
	if (!rc)
		rc = river_reset_gauge_read(c, POWER_SUPPLY_PROP_CURRENT_NOW, &c->ua);
	if (!rc && temp)
		rc = river_reset_gauge_read(c, POWER_SUPPLY_PROP_TEMP, &c->decic);
	if (rc)
		return rc;
	pr_info("river reset: %s %d t=%lld uv=%d ua=%d decic=%d%s\n", label, number, ms,
		c->uv, c->ua, c->decic, line);
	return 0;
}

/* The software stop: always writes, then needs a readback of exactly 00. */
static int river_reset_stop(struct river_reset *c)
{
	unsigned int value = 0xff;
	int rc, tries = STOP_TRIES;

	do {
		rc = river_reset_clear(c, "module");
		if (!rc)
			rc = regmap_read(c->map, PMI632_CHARGE_ENABLE, &value);
		if (!rc && !value) {
			pr_info("river reset: charging off verified\n");
			return 0;
		}
		msleep(50);
	} while (--tries);
	pr_err("river reset: COULD NOT VERIFY CHARGING OFF rc=%d value=%02x: pull the cable\n",
	       rc, value);
	return rc ? rc : -EIO;
}

/* Write with readback, tried again if it does not take. */
static int river_reset_set_current(struct river_reset *c, unsigned int want, int tries)
{
	unsigned int value = 0;
	int rc;

	do {
		rc = regmap_write(c->map, PMI632_CHARGE_CURRENT, want);
		if (!rc)
			rc = regmap_read(c->map, PMI632_CHARGE_CURRENT, &value);
		if (!rc && value != want)
			rc = -EIO;
		if (!rc) {
			pr_info("river reset: set 1061=%02x\n", value);
			return 0;
		}
		pr_err("river reset: 1061 not verified: rc=%d value=%02x wanted=%02x\n",
		       rc, value, want);
		if (--tries)
			msleep(20);
	} while (tries);
	return rc;
}

/* 1 A again, only after charging off was verified. */
static int river_reset_restore(struct river_reset *c, bool off)
{
	int rc;

	if (!off) {
		pr_err("river reset: 1061 not written back: charging off is not verified\n");
		return -EBUSY;
	}
	rc = river_reset_set_current(c, CHARGE_1000_MA, RESTORE_TRIES);
	if (rc)
		pr_err("river reset: COULD NOT VERIFY RESTORATION\n");
	return rc;
}

/* charge: the charge current setting that must be in place now. */
static bool river_reset_limits_ok(const unsigned int *value, unsigned int charge)
{
	return value[FLOAT] == FLOAT_4200_MV && value[CURRENT] == charge &&
	       value[INPUT] == INPUT_500_MA && value[INPUT_NOW] <= INPUT_500_MA;
}

/* The chip dropped its input and is starting it again: the current ends without any stop. */
static bool river_reset_input_restart(const unsigned int *value)
{
	return !value[INPUT_NOW] || !(value[INPUT_PATH] & INPUT_STARTED);
}

/* Why the pulse must not start, or NULL. */
static const char *river_reset_refuse(struct river_reset *c, const unsigned int *value)
{
	if (value[CHARGE] || (value[STATE] & 7) != 7)
		return "charging is not off";
	if (value[CONTROL] || value[CONFIG] != WATCHDOG_CONFIG_HANDOVER)
		return "watchdog not at handover values";
	if (!river_reset_limits_ok(value, CHARGE_1000_MA))
		return "limits are not 4.20 V, 1 A, 500 mA";
	if (value[AICL] != AICL_HANDOVER || value[USBIN_OPT] != USBIN_OPT_HANDOVER)
		return "input settings are not at handover values (1380 c8, 1362 0c)";
	if ((value[FAULT] & BIT(1)) || (value[TEMPFAULT] & 0x3f))
		return "battery fault bits";
	if (!(value[USB] & USB_PLUGIN) || (value[SUSPEND] & BIT(0)))
		return "no USB input";
	if (river_reset_input_restart(value))
		return "the input is restarting (1107 00 or 110b bit 7 clear)";
	if (c->uv < START_VBAT_MIN_UV || c->uv > START_VBAT_MAX_UV)
		return "battery voltage outside 3.80 to 4.02 V";
	if (c->ua > IDLE_UA || c->ua < -IDLE_UA)
		return "battery current is not near zero";
	if (c->decic < TEMP_MIN_DECIC || c->decic > START_TEMP_MAX_DECIC)
		return "battery temperature outside 15 to 35 C";
	return NULL;
}

/* Why the pulse must end now, or NULL. */
static const char *river_reset_check(struct river_reset *c, const unsigned int *value, long long ms)
{
	unsigned int state = value[STATE] & 7;

	if (value[CHARGE] != 1)
		return "charge enable changed";
	if (value[CONTROL] || value[CONFIG] != WATCHDOG_CONFIG_HANDOVER)
		return "watchdog setting changed";
	if (!river_reset_limits_ok(value, CHARGE_300_MA))
		return "a charge limit changed";
	if (value[AICL] != AICL_HANDOVER || value[USBIN_OPT] != USBIN_OPT_HANDOVER)
		return "the input settings changed";
	if ((value[FAULT] & BIT(1)) || (value[TEMPFAULT] & 0x3f))
		return "battery fault bits";
	if (!(value[USB] & USB_PLUGIN))
		return "the cable is out";
	if (c->uv < VBAT_MIN_UV || c->uv > VBAT_MAX_UV)
		return "battery voltage";
	if (c->ua < -DISCHARGE_MAX_UA || c->ua > CHARGE_MAX_UA)
		return "battery current";
	if (c->decic < TEMP_MIN_DECIC || c->decic > TEMP_MAX_DECIC ||
	    c->decic > c->start_decic + TEMP_RISE_DECIC)
		return "battery temperature";
	if (ms >= STATE_DUE_MS && (state < 1 || state > 4))
		return river_reset_input_restart(value) ?
		       "the charger state is not a charging one: input restart" :
		       "the charger state is not a charging one";
	return NULL;
}

static void river_reset_act(struct river_reset *c)
{
	if (c->kind == KIND_CRASH)
		panic("river reset: crash on purpose\n");
	emergency_restart();
}

static int river_reset_watch(struct river_reset *c)
{
	unsigned int value[SAMPLED];
	long long now, proven = 0;
	int i, rc, good = 0;
	const char *why;

	for (i = 0; ; i++) {
		if (atomic_read(&c->stopped)) {
			pr_err("river reset: ABORT stopped from outside the watch loop\n");
			return -ECANCELED;
		}
		now = ktime_to_ms(ktime_sub(ktime_get_boottime(), c->enabled));
		rc = river_reset_sample(c, "sample", i, now, i % TEMP_EVERY == 0, value);
		if (rc)
			return rc;
		why = river_reset_check(c, value, now);
		if (why) {
			pr_err("river reset: ABORT %s\n", why);
			return -EBUSY;
		}

		good = c->ua > CHARGING_UA ? good + 1 : 0;
		if (!proven && good >= PROVEN_SAMPLES && now >= PROVEN_MIN_MS) {
			proven = now;
			pr_info("river reset: charging proven, next: %s\n",
				c->kind == KIND_CRASH ? "crash" :
				c->kind == KIND_REBOOT ? "reboot" : "power");
		} else if (!proven && now >= PROVEN_DUE_MS) {
			pr_err("river reset: ABORT no charge current\n");
			return -ETIMEDOUT;
		} else if (proven && !good) {
			pr_err("river reset: ABORT the charge current ended before the reset\n");
			return -EBUSY;
		} else if (proven && c->kind == KIND_POWER && now >= proven + POWER_WINDOW_MS) {
			pr_err("river reset: ABORT no reset in the window\n");
			return -ETIMEDOUT;
		} else if (proven && c->kind != KIND_POWER && now >= proven + NOTICE_MS) {
			river_reset_act(c);
			pr_err("river reset: ABORT the reset did not happen\n");
			return -EIO;
		}
		if (msleep_interruptible(INTERVAL_MS)) {
			pr_err("river reset: ABORT signal\n");
			return -EINTR;
		}
	}
}

static int river_reset_pulse(struct river_reset *c)
{
	unsigned int value = 0;
	int rc, stop_rc, restore_rc;

	/* The lower current first: if it does not take, charging is never switched on. */
	rc = river_reset_set_current(c, CHARGE_300_MA, 1);
	if (rc) {
		pr_err("river reset: ABORT 300 mA not verified, charging not switched on\n");
	} else {
		c->enabled = ktime_get_boottime();
		hrtimer_start(&c->backstop, ms_to_ktime(BACKSTOP_MS), HRTIMER_MODE_REL);
		rc = regmap_write(c->map, PMI632_CHARGE_ENABLE, 1);
		if (!rc)
			rc = regmap_read(c->map, PMI632_CHARGE_ENABLE, &value);
		if (!rc && value != 1)
			rc = -EIO;
		if (rc) {
			pr_err("river reset: ABORT charge enable not verified rc=%d value=%02x\n",
			       rc, value);
		} else {
			pr_info("river reset: charging on\n");
			rc = river_reset_watch(c);
		}
	}

	/* Whatever happened above: a write that reported an error may still have arrived. */
	stop_rc = river_reset_stop(c);
	hrtimer_cancel(&c->backstop);
	restore_rc = river_reset_restore(c, !stop_rc);
	if (stop_rc)
		return stop_rc;
	return restore_rc ? restore_rc : rc;
}

static enum river_reset_kind river_reset_parse(const char *name)
{
	if (!strcmp(name, "crash"))
		return KIND_CRASH;
	if (!strcmp(name, "reboot"))
		return KIND_REBOOT;
	if (!strcmp(name, "power"))
		return KIND_POWER;
	return KIND_NONE;
}

static int river_reset_run(struct river_reset *c, bool start, const char *name)
{
	unsigned int value[SAMPLED];
	const char *why;
	int rc, after_rc;

	c->kind = river_reset_parse(name);
	if (start && c->kind == KIND_NONE) {
		pr_err("river reset: REFUSED kind is not crash, reboot or power\n");
		return -EINVAL;
	}
	rc = river_reset_sample(c, "baseline", 0, 0, true, value);
	if (rc)
		return rc;
	c->start_decic = c->decic;
	why = river_reset_refuse(c, value);
	if (why) {
		pr_err("river reset: REFUSED %s\n", why);
		return start ? -EBUSY : 0;
	}
	if (!start) {
		pr_info("river reset: read only, not armed\n");
		return 0;
	}

	hrtimer_setup(&c->backstop, river_reset_backstop, CLOCK_BOOTTIME, HRTIMER_MODE_REL);
	c->reboot_nb.notifier_call = river_reset_reboot;
	rc = register_reboot_notifier(&c->reboot_nb);
	if (rc)
		return rc;
	c->panic_nb.notifier_call = river_reset_panic;
	rc = atomic_notifier_chain_register(&panic_notifier_list, &c->panic_nb);
	if (!rc) {
		rc = river_reset_pulse(c);
		atomic_notifier_chain_unregister(&panic_notifier_list, &c->panic_nb);
	}
	unregister_reboot_notifier(&c->reboot_nb);
	after_rc = river_reset_sample(c, "after", 0, 0, true, value);
	if (!rc)
		rc = after_rc;
	pr_info("river reset: finished without a reset rc=%d\n", rc);
	return rc;
}

/* For a later boot that finds charge enable still set. It does not read first. */
static int river_reset_recover(struct river_reset *c)
{
	int rc = river_reset_stop(c), restore_rc = river_reset_restore(c, !rc);

	if (!rc)
		rc = restore_rc;
	pr_info("river reset: recovery finished rc=%d\n", rc);
	return rc;
}
/* --- host test ends here --- */

static int __init river_reset_init(void)
{
	static struct river_reset reset;
	struct river_reset *c = &reset;
	struct platform_device *gauge;
	struct device_node *node;
	int rc = -ENODEV;

	if (arm && recover)
		return -EINVAL;
	if (!of_machine_is_compatible("motorola,river"))
		return -ENODEV;

	node = of_find_compatible_node(NULL, NULL, "qcom,pmi632-qg");
	if (!node)
		return -ENODEV;
	gauge = of_find_device_by_node(node);
	of_node_put(node);
	if (!gauge)
		return -ENODEV;
	if (!gauge->dev.parent ||
	    !of_device_is_compatible(gauge->dev.parent->of_node, "qcom,pmi632"))
		goto put_gauge;
	c->map = dev_get_regmap(gauge->dev.parent, NULL);
	if (!c->map)
		goto put_gauge;
	if (recover) {
		rc = river_reset_recover(c);
		goto put_gauge;
	}
	c->gauge = power_supply_get_by_name("qcom-qg");
	if (!c->gauge)
		goto put_gauge;
	rc = river_reset_run(c, arm, kind);
	power_supply_put(c->gauge);
put_gauge:
	put_device(&gauge->dev);
	return rc;
}

static void __exit river_reset_exit(void)
{
}

module_init(river_reset_init);
module_exit(river_reset_exit);
MODULE_DESCRIPTION("Moto G7 River PMI632 charge enable after a reset, diagnostic");
MODULE_LICENSE("GPL");
