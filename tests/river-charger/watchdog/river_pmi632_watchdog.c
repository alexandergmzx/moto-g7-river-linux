// SPDX-License-Identifier: GPL-2.0
/*
 * River-only watchdog bark observation. This module never enables charging,
 * pets the watchdog, clears interrupts or changes charge limits.
 */
#include <linux/atomic.h>
#include <linux/bitops.h>
#include <linux/delay.h>
#include <linux/device.h>
#include <linux/init.h>
#include <linux/interrupt.h>
#include <linux/ktime.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/of_irq.h>
#include <linux/of_platform.h>
#include <linux/platform_device.h>
#include <linux/regmap.h>

#define PMI632_CHARGE_ENABLE	0x1042
#define PMI632_USB_REALTIME	0x1310
#define PMI632_MISC_REALTIME	0x1610
#define PMI632_MISC_IRQ_TYPE	0x1611
#define PMI632_MISC_IRQ_HIGH	0x1612
#define PMI632_MISC_IRQ_LOW	0x1613
#define PMI632_MISC_IRQ_ENABLE	0x1615
#define PMI632_MISC_LATCHED	0x1618
#define PMI632_WATCHDOG_CONTROL	0x1651
#define PMI632_WATCHDOG_CONFIG	0x1653

#define USB_PLUGIN		BIT(4)
#define CHARGE_ENABLE		BIT(0)
#define WATCHDOG_SNARL		BIT(0)
#define WATCHDOG_BARK		BIT(1)
#define WATCHDOG_ON_PLUGIN	BIT(1)
#define WATCHDOG_BARK_IRQ	BIT(6)
#define WATCHDOG_BARK_TIMEOUT_MASK	(BIT(3) | BIT(2))
#define RECONNECT_WINDOW_MS	120000
#define AFTER_RECONNECT_MS	150000
#define OBSERVE_INTERVAL_MS	250

static bool short_bark;
module_param(short_bark, bool, 0400);
MODULE_PARM_DESC(short_bark, "Test the 16-second bark selection with charging off");

static bool observe;
module_param(observe, bool, 0400);
MODULE_PARM_DESC(observe, "Enable the bounded watchdog bark observation");

static irqreturn_t river_watchdog_bark(int irq, void *data)
{
	atomic_inc(data);
	return IRQ_HANDLED;
}

static int river_watchdog_request_irq(struct device_node *parent, atomic_t *count)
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

	rc = request_irq(irq, river_watchdog_bark, 0, "river-watchdog-bark", count);
	return rc ? rc : irq;
}

static int river_watchdog_observe(struct regmap *map, struct device_node *parent)
{
	unsigned int charge, pending, control, config, restored, usb, realtime;
	unsigned int mask = WATCHDOG_ON_PLUGIN | WATCHDOG_BARK_IRQ;
	bool usb_present, disconnected = false, reconnected = false;
	atomic_t bark_count = ATOMIC_INIT(0);
	unsigned int irq_enable, irq_type, irq_high, irq_low;
	ktime_t deadline;
	int rc, restore_rc, irq, irq_rc, i;

	rc = regmap_read(map, PMI632_CHARGE_ENABLE, &charge);
	if (rc)
		return rc;
	rc = regmap_read(map, PMI632_USB_REALTIME, &usb);
	if (rc)
		return rc;
	usb_present = usb & USB_PLUGIN;
	rc = regmap_read(map, PMI632_MISC_REALTIME, &realtime);
	if (rc)
		return rc;
	rc = regmap_read(map, PMI632_MISC_LATCHED, &pending);
	if (rc)
		return rc;
	rc = regmap_read(map, PMI632_WATCHDOG_CONTROL, &control);
	if (rc)
		return rc;
	rc = regmap_read(map, PMI632_WATCHDOG_CONFIG, &config);
	if (rc)
		return rc;

	pr_info("river watchdog baseline: charge=%02x usb=%02x realtime=%02x latched=%02x control=%02x config=%02x\n",
		charge, usb, realtime, pending, control, config);

	if (!observe)
		return 0;

	/* Require the handover state measured on River and an attached cable. */
	if ((charge & CHARGE_ENABLE) ||
	    ((pending | realtime) & (WATCHDOG_SNARL | WATCHDOG_BARK)) ||
	    !usb_present ||
	    control != 0 || config != 0x8f)
		return -EBUSY;

	rc = regmap_read(map, PMI632_MISC_IRQ_TYPE, &irq_type);
	if (rc)
		return rc;
	rc = regmap_read(map, PMI632_MISC_IRQ_HIGH, &irq_high);
	if (rc)
		return rc;
	rc = regmap_read(map, PMI632_MISC_IRQ_LOW, &irq_low);
	if (rc)
		return rc;
	rc = regmap_read(map, PMI632_MISC_IRQ_ENABLE, &irq_enable);
	if (rc)
		return rc;
	/* IRQ mapping must not change the existing rising-edge settings. */
	if (!(irq_type & irq_high & WATCHDOG_BARK) ||
	    ((irq_enable | irq_low) & WATCHDOG_BARK))
		return -EBUSY;

	irq = river_watchdog_request_irq(parent, &bark_count);
	if (irq < 0)
		return irq;

	rc = regmap_read(map, PMI632_MISC_IRQ_ENABLE, &restored);
	if (rc)
		goto release;
	if (!(restored & WATCHDOG_BARK)) {
		rc = -EIO;
		goto release;
	}

	if (short_bark) {
		rc = regmap_update_bits(map, PMI632_WATCHDOG_CONFIG,
					WATCHDOG_BARK_TIMEOUT_MASK, 0);
		if (rc)
			goto restore_config;
		rc = regmap_read(map, PMI632_WATCHDOG_CONFIG, &restored);
		if (rc)
			goto restore_config;
		if (restored != (config & ~WATCHDOG_BARK_TIMEOUT_MASK)) {
			rc = -EIO;
			goto restore_config;
		}
		pr_info("river watchdog: selected short bark config=%02x\n", restored);
	}

	rc = regmap_update_bits(map, PMI632_WATCHDOG_CONTROL, mask, mask);
	if (rc)
		goto restore;

	rc = regmap_read(map, PMI632_WATCHDOG_CONTROL, &restored);
	if (rc)
		goto restore;
	if (restored != mask) {
		rc = -EIO;
		goto restore;
	}

	deadline = ktime_add_ms(ktime_get_boottime(), RECONNECT_WINDOW_MS);
	pr_info("river watchdog waiting up to 120 seconds for USB reconnect\n");
	for (i = 0; ktime_before(ktime_get_boottime(), deadline); i++) {
		rc = regmap_read(map, PMI632_CHARGE_ENABLE, &charge);
		if (rc)
			goto restore;
		if (charge & CHARGE_ENABLE) {
			pr_err("river watchdog: charge enable changed\n");
			rc = -EBUSY;
			goto restore;
		}
		rc = regmap_read(map, PMI632_USB_REALTIME, &usb);
		if (rc)
			goto restore;
		if (!!(usb & USB_PLUGIN) != usb_present) {
			usb_present = usb & USB_PLUGIN;
			if (!usb_present)
				disconnected = true;
			else if (disconnected && !reconnected) {
				reconnected = true;
				deadline = ktime_add_ms(ktime_get_boottime(),
							short_bark ? 35000 : AFTER_RECONNECT_MS);
			}
			pr_info("river watchdog: PMIC USB %s at sample %d\n",
				usb_present ? "present" : "absent", i);
		}
		rc = regmap_read(map, PMI632_MISC_REALTIME, &realtime);
		if (rc)
			goto restore;
		rc = regmap_read(map, PMI632_MISC_LATCHED, &pending);
		if (rc)
			goto restore;
		if (((pending | realtime) & WATCHDOG_BARK) || atomic_read(&bark_count)) {
			pr_info("river watchdog: bark at sample %d realtime=%02x latched=%02x reconnected=%u irq_count=%d\n",
				i, realtime, pending, reconnected, atomic_read(&bark_count));
			goto restore;
		}
		if (msleep_interruptible(OBSERVE_INTERVAL_MS)) {
			rc = -EINTR;
			goto restore;
		}
	}
	pr_warn("river watchdog: no bark before timeout, disconnected=%u reconnected=%u\n",
		disconnected, reconnected);
	rc = -ETIMEDOUT;

restore:
	/* An unsuccessful update may still have reached the hardware. */
	restore_rc = regmap_update_bits(map, PMI632_WATCHDOG_CONTROL, mask, control);
	if (!restore_rc)
		restore_rc = regmap_read(map, PMI632_WATCHDOG_CONTROL, &restored);
	if (restore_rc || restored != control) {
		pr_err("river watchdog: could not verify restoration\n");
		rc = restore_rc ? restore_rc : -EIO;
	} else {
		pr_info("river watchdog: restored control=%02x\n", restored);
	}
restore_config:
	if (short_bark) {
		restore_rc = regmap_update_bits(map, PMI632_WATCHDOG_CONFIG,
						WATCHDOG_BARK_TIMEOUT_MASK, config);
		if (!restore_rc)
			restore_rc = regmap_read(map, PMI632_WATCHDOG_CONFIG, &restored);
		if (restore_rc || restored != config) {
			pr_err("river watchdog: could not verify timeout config restoration\n");
			rc = restore_rc ? restore_rc : -EIO;
		} else {
			pr_info("river watchdog: restored timeout config=%02x\n", restored);
		}
	}
release:
	free_irq(irq, &bark_count);
	irq_rc = regmap_read(map, PMI632_MISC_IRQ_ENABLE, &restored);
	if (irq_rc || (restored & WATCHDOG_BARK)) {
		pr_err("river watchdog: could not verify bark IRQ masked\n");
		return irq_rc ? irq_rc : -EIO;
	}
	pr_info("river watchdog: bark IRQ masked, count=%d\n", atomic_read(&bark_count));
	return rc;
}

static int __init river_watchdog_init(void)
{
	struct device_node *node;
	struct platform_device *gauge;
	struct regmap *map;
	int rc = -ENODEV;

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
		goto out;
	map = dev_get_regmap(gauge->dev.parent, NULL);
	if (map)
		rc = river_watchdog_observe(map, gauge->dev.parent->of_node);

out:
	put_device(&gauge->dev);
	return rc;
}

static void __exit river_watchdog_exit(void)
{
}

module_init(river_watchdog_init);
module_exit(river_watchdog_exit);
MODULE_DESCRIPTION("Moto G7 River PMI632 watchdog bark diagnostic");
MODULE_LICENSE("GPL");
