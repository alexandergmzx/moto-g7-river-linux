// SPDX-License-Identifier: GPL-2.0
/*
 * River-only observation of the PMI632 charger watchdog's second stage ("bite") with
 * charging off. Without arm=1 it only reads and logs.
 *
 *   arm=1 mode=bite  16 s bark selection, timer on, keep it on past the bark for a bounded
 *                    window, then put everything back.
 *   arm=1 mode=pet   the same, with one pet before the expected bark; everything is put back
 *                    as soon as the bark arrives, so before the second stage is due.
 *
 * Writes: 0x1653 = 83 then 8f, 0x1651 = 42 then 00, 0x1643 = 1 (mode=pet, once), and through
 * the interrupt chip the bark enable (0x1615/0x1616 bit 1 and its trigger setup). The baseline
 * must read exactly 8f and 00, so these are whole values: no write depends on a read, and
 * restoring works even while reads fail. It never writes charge enable (0x1042) or a charge
 * limit, and stops at once if charge enable reads nonzero, the charger state says charging,
 * 0x1651 bit 7 reads set or a register cannot be read.
 */
#include <linux/atomic.h>
#include <linux/bitops.h>
#include <linux/delay.h>
#include <linux/device.h>
#include <linux/init.h>
#include <linux/interrupt.h>
#include <linux/kernel.h>
#include <linux/ktime.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/of_irq.h>
#include <linux/of_platform.h>
#include <linux/platform_device.h>
#include <linux/regmap.h>
#include <linux/string.h>

static bool arm;
module_param(arm, bool, 0400);
MODULE_PARM_DESC(arm, "Start the bounded watchdog test (default: read and log only)");

static char *mode = "";
module_param(mode, charp, 0400);
MODULE_PARM_DESC(mode, "bite or pet; required with arm=1");

/* --- host test starts here --- */
#define PMI632_MISC_STATUS	0x1600	/* 16 registers, read only */
#define PMI632_MISC_IRQ_TYPE	0x1611
#define PMI632_MISC_IRQ_HIGH	0x1612
#define PMI632_MISC_IRQ_LOW	0x1613
#define PMI632_MISC_IRQ_ENABLE	0x1615
#define PMI632_WATCHDOG_PET	0x1643
#define PMI632_WATCHDOG_CONTROL	0x1651
#define PMI632_WATCHDOG_CONFIG	0x1653

#define USB_PLUGIN		BIT(4)
#define WATCHDOG_SNARL		BIT(0)
#define WATCHDOG_BARK		BIT(1)
#define WATCHDOG_ON_PLUGIN	BIT(1)
#define WATCHDOG_BARK_IRQ	BIT(6)
#define WATCHDOG_AFP		BIT(7)
#define WATCHDOG_ARMED		(WATCHDOG_ON_PLUGIN | WATCHDOG_BARK_IRQ)
#define WATCHDOG_CONFIG_HANDOVER	0x8f	/* 128 s bark, 8 s bite, bite stops charging */
#define WATCHDOG_CONFIG_TEST		0x83	/* the same with a 16 s bark */

#define BARK_MS			16000
#define BITE_MS			8000	/* code 3, counted from the bark (inferred) */
#define NO_BARK_MS		22000	/* mode=bite: the bark was measured at 16.4 s */
/* Past the bite and past a possible repeat of the bark in either way of counting. */
#define AFTER_BARK_MS		(BITE_MS + BARK_MS + 6000)
#define PET_MS			10000
#define NO_BARK_PET_MS		29000	/* before the earliest bite after a counted pet, 34 s */
#define OBSERVE_INTERVAL_MS	250
#define RESTORE_TRIES		3
#define MAX_BARKS		8

/* The first seven decide about refusing or stopping; the rest is recorded. */
enum { CHARGE, CONTROL, CONFIG, USB, REALTIME, LATCHED, STATE, SAMPLED = 14 };
static const unsigned int river_bite_regs[SAMPLED] = {
	0x1042, 0x1651, 0x1653, 0x1310, 0x1610, 0x1618, 0x1006,
	0x1007, 0x100d, 0x1010, 0x1107, 0x110b, 0x1340, 0x160c,
};

/* Charger state 0x1006 bits 2:0: 1 trickle, 2 pre-charge, 3 full-on, 4 taper. */
static bool river_bite_charging(const unsigned int *value)
{
	unsigned int state = value[STATE] & 7;

	return value[CHARGE] || (state >= 1 && state <= 4);
}

struct river_bite_barks {
	atomic_t count;
	ktime_t time[MAX_BARKS];
};

static irqreturn_t river_bite_bark(int irq, void *data)
{
	struct river_bite_barks *barks = data;
	int n = atomic_read(&barks->count);

	if (n < MAX_BARKS)
		barks->time[n] = ktime_get_boottime();
	atomic_inc_return_release(&barks->count);
	return IRQ_HANDLED;
}

static int river_bite_request_irq(struct device_node *parent, struct river_bite_barks *barks)
{
	struct device_node *charger;
	int irq, rc;

	charger = of_get_compatible_child(parent, "qcom,pmi632-charger");
	if (!charger)
		return -ENODEV;
	irq = of_irq_get_byname(charger, "wdog-bark");
	of_node_put(charger);
	if (irq <= 0)
		return irq ? irq : -ENXIO;
	if (irq_get_trigger_type(irq) != IRQ_TYPE_EDGE_RISING)
		return -EINVAL;

	rc = request_irq(irq, river_bite_bark, 0, "river-watchdog-bite", barks);
	return rc ? rc : irq;
}

static int river_bite_sample(struct regmap *map, const char *label, int number, long long ms,
			     unsigned int *value)
{
	char line[SAMPLED * 8 + 1];
	int i, rc, len = 0;

	for (i = 0; i < SAMPLED; i++) {
		rc = regmap_read(map, river_bite_regs[i], &value[i]);
		if (rc) {
			pr_err("river bite: ABORT read of %04x failed (%d)\n",
			       river_bite_regs[i], rc);
			return rc;
		}
		len += scnprintf(line + len, sizeof(line) - len, " %04x=%02x",
				 river_bite_regs[i], value[i]);
	}
	pr_info("river bite: %s %d t=%lld%s\n", label, number, ms, line);
	return 0;
}

static int river_bite_status(struct regmap *map, const char *label)
{
	unsigned int value;
	char line[16 * 3 + 1];
	int i, rc, len = 0;

	for (i = 0; i < 16; i++) {
		rc = regmap_read(map, PMI632_MISC_STATUS + i, &value);
		if (rc) {
			pr_err("river bite: ABORT read of %04x failed (%d)\n",
			       PMI632_MISC_STATUS + i, rc);
			return rc;
		}
		len += scnprintf(line + len, sizeof(line) - len, " %02x", value);
	}
	pr_info("river bite: status %s 1600:%s\n", label, line);
	return 0;
}

/* Write with readback of the whole register, tried again if it does not take. */
static int river_bite_set(struct regmap *map, unsigned int reg, unsigned int want, int tries)
{
	unsigned int value = 0;
	int rc;

	do {
		rc = regmap_write(map, reg, want);
		if (!rc)
			rc = regmap_read(map, reg, &value);
		if (!rc && value != want)
			rc = -EIO;
		if (!rc) {
			pr_info("river bite: set %04x=%02x\n", reg, value);
			return 0;
		}
		pr_err("river bite: %04x not verified: rc=%d value=%02x wanted=%02x\n",
		       reg, rc, value, want);
		if (--tries)
			msleep(20);
	} while (tries);
	return rc;
}

static int river_bite_watch(struct regmap *map, struct river_bite_barks *barks, bool pet,
			    ktime_t armed)
{
	unsigned int value[SAMPLED];
	int i, rc, seen, reported = 0;
	long long now, first_bark = 0;
	bool petted = false;

	for (i = 0; ; i++) {
		now = ktime_to_ms(ktime_sub(ktime_get_boottime(), armed));
		rc = river_bite_sample(map, "sample", i, now, value);
		if (rc)
			return rc;
		if (river_bite_charging(value)) {
			pr_err("river bite: ABORT charging 1042=%02x 1006=%02x\n",
			       value[CHARGE], value[STATE]);
			return -EBUSY;
		}
		if (value[CONTROL] & WATCHDOG_AFP) {
			pr_err("river bite: ABORT watchdog AFP bit 1651=%02x\n", value[CONTROL]);
			return -EIO;
		}

		seen = min(atomic_read_acquire(&barks->count), MAX_BARKS);
		if (seen && !reported) {
			first_bark = ktime_to_ms(ktime_sub(barks->time[0], armed));
			rc = river_bite_status(map, "after-bark");
			if (rc)
				return rc;
		}
		for (; reported < seen; reported++)
			pr_info("river bite: bark %d t=%lld\n", reported + 1,
				(long long)ktime_to_ms(ktime_sub(barks->time[reported], armed)));
		if (seen && pet)
			return 0;
		if (seen && now >= first_bark + AFTER_BARK_MS)
			return river_bite_status(map, "after-window");
		if (!seen && now >= (pet ? NO_BARK_PET_MS : NO_BARK_MS)) {
			pr_warn("river bite: ABORT no bark by t=%lld\n", now);
			return -ETIMEDOUT;
		}

		if (pet && !petted && now >= PET_MS) {
			rc = regmap_write(map, PMI632_WATCHDOG_PET, 1);
			if (rc) {
				pr_err("river bite: ABORT pet failed (%d)\n", rc);
				return rc;
			}
			petted = true;
			pr_info("river bite: pet t=%lld\n",
				(long long)ktime_to_ms(ktime_sub(ktime_get_boottime(), armed)));
		}
		if (msleep_interruptible(OBSERVE_INTERVAL_MS)) {
			pr_warn("river bite: ABORT signal\n");
			return -EINTR;
		}
	}
}

/* Both registers are tried even if the first one fails. */
static int river_bite_restore(struct regmap *map)
{
	int control, config;

	control = river_bite_set(map, PMI632_WATCHDOG_CONTROL, 0, RESTORE_TRIES);
	config = river_bite_set(map, PMI632_WATCHDOG_CONFIG, WATCHDOG_CONFIG_HANDOVER, RESTORE_TRIES);
	if (control || config) {
		pr_err("river bite: COULD NOT VERIFY RESTORATION\n");
		return control ? control : config;
	}
	pr_info("river bite: restored\n");
	return 0;
}

static int river_bite_run(struct regmap *map, struct device_node *parent, bool start, bool pet)
{
	struct river_bite_barks barks = { .count = ATOMIC_INIT(0) };
	unsigned int value[SAMPLED], type, high, low, enable;
	ktime_t armed;
	int rc, restore_rc, irq;

	rc = river_bite_sample(map, "baseline", 0, 0, value);
	if (!rc)
		rc = river_bite_status(map, "before");
	if (rc)
		return rc;
	if (river_bite_charging(value) || value[CONTROL] || value[CONFIG] != WATCHDOG_CONFIG_HANDOVER ||
	    !(value[USB] & USB_PLUGIN) ||
	    ((value[REALTIME] | value[LATCHED]) & (WATCHDOG_SNARL | WATCHDOG_BARK))) {
		pr_err("river bite: REFUSED not at handover values or no USB\n");
		return start ? -EBUSY : 0;
	}
	if (!start) {
		pr_info("river bite: read only, not armed\n");
		return 0;
	}

	rc = regmap_read(map, PMI632_MISC_IRQ_TYPE, &type);
	if (!rc)
		rc = regmap_read(map, PMI632_MISC_IRQ_HIGH, &high);
	if (!rc)
		rc = regmap_read(map, PMI632_MISC_IRQ_LOW, &low);
	if (!rc)
		rc = regmap_read(map, PMI632_MISC_IRQ_ENABLE, &enable);
	if (rc)
		return rc;
	/* Routing the interrupt must not change its rising-edge setting. */
	if (!(type & high & WATCHDOG_BARK) || ((enable | low) & WATCHDOG_BARK)) {
		pr_err("river bite: REFUSED bark interrupt setup %02x %02x %02x %02x\n",
		       type, high, low, enable);
		return -EBUSY;
	}

	irq = river_bite_request_irq(parent, &barks);
	if (irq < 0)
		return irq;
	rc = regmap_read(map, PMI632_MISC_IRQ_ENABLE, &enable);
	if (!rc && !(enable & WATCHDOG_BARK))
		rc = -EIO;
	if (rc)
		goto release;

	rc = river_bite_set(map, PMI632_WATCHDOG_CONFIG, WATCHDOG_CONFIG_TEST, 1);
	if (!rc) {
		armed = ktime_get_boottime();
		rc = river_bite_set(map, PMI632_WATCHDOG_CONTROL, WATCHDOG_ARMED, 1);
	}
	if (!rc) {
		pr_info("river bite: armed mode=%s\n", pet ? "pet" : "bite");
		rc = river_bite_watch(map, &barks, pet, armed);
	}

	/* A write that reported an error may still have reached the chip: always restore. */
	restore_rc = river_bite_restore(map);
	if (restore_rc)
		rc = restore_rc;
release:
	free_irq(irq, &barks);
	restore_rc = regmap_read(map, PMI632_MISC_IRQ_ENABLE, &enable);
	if (restore_rc || (enable & WATCHDOG_BARK)) {
		pr_err("river bite: COULD NOT VERIFY the bark interrupt is off\n");
		rc = restore_rc ? restore_rc : -EIO;
	}
	restore_rc = river_bite_sample(map, "after", 0, 0, value);
	if (!restore_rc)
		restore_rc = river_bite_status(map, "after");
	if (!restore_rc && river_bite_charging(value)) {
		pr_err("river bite: ABORT charging 1042=%02x 1006=%02x after the test\n",
		       value[CHARGE], value[STATE]);
		restore_rc = -EBUSY;
	}
	if (!rc)
		rc = restore_rc;
	pr_info("river bite: finished rc=%d barks=%d\n", rc, atomic_read(&barks.count));
	return rc;
}
/* --- host test ends here --- */

static int __init river_bite_init(void)
{
	struct device_node *node;
	struct platform_device *gauge;
	struct regmap *map;
	bool pet = !strcmp(mode, "pet");
	int rc = -ENODEV;

	if (arm && !pet && strcmp(mode, "bite"))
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

	if (gauge->dev.parent &&
	    of_device_is_compatible(gauge->dev.parent->of_node, "qcom,pmi632")) {
		map = dev_get_regmap(gauge->dev.parent, NULL);
		if (map)
			rc = river_bite_run(map, gauge->dev.parent->of_node, arm, pet);
	}
	put_device(&gauge->dev);
	return rc;
}

static void __exit river_bite_exit(void)
{
}

module_init(river_bite_init);
module_exit(river_bite_exit);
MODULE_DESCRIPTION("Moto G7 River PMI632 charger watchdog second-stage diagnostic");
MODULE_LICENSE("GPL");
