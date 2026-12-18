// SPDX-License-Identifier: GPL-2.0
/*
 * River-only recovery for the watchdog bark diagnostic. Without arguments it only reads
 * and logs. With apply=1 it puts back what the diagnostic changes, and only bits that are
 * found changed: watchdog control 0x1651 bits 6 and 1 cleared, timeout configuration 0x1653
 * bits 3:2 set (bark code 11), the misc bark interrupt enable (0x1615 bit 1) cleared through
 * its enable-clear register 0x1616. It never touches charge enable or limits and refuses to
 * act if charge enable reads set.
 */
#include <linux/bitops.h>
#include <linux/device.h>
#include <linux/init.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/of_platform.h>
#include <linux/platform_device.h>
#include <linux/regmap.h>

#define PMI632_CHARGE_ENABLE	0x1042
#define PMI632_MISC_IRQ_ENABLE	0x1615
#define PMI632_MISC_IRQ_EN_CLR	0x1616
#define PMI632_WATCHDOG_CONTROL	0x1651
#define PMI632_WATCHDOG_CONFIG	0x1653

#define CHARGE_ENABLE		BIT(0)
#define WATCHDOG_BARK		BIT(1)
#define WATCHDOG_CONTROL_MASK	(BIT(6) | BIT(1))
#define WATCHDOG_BARK_TIMEOUT_MASK	(BIT(3) | BIT(2))

static bool apply;
module_param(apply, bool, 0400);
MODULE_PARM_DESC(apply, "Write back the diagnostic's watchdog settings if found changed");

static int river_wdog_restore(struct regmap *map)
{
	unsigned int charge, control, config, irq_enable;
	int rc, changed = 0;

	rc = regmap_read(map, PMI632_CHARGE_ENABLE, &charge);
	if (!rc)
		rc = regmap_read(map, PMI632_WATCHDOG_CONTROL, &control);
	if (!rc)
		rc = regmap_read(map, PMI632_WATCHDOG_CONFIG, &config);
	if (!rc)
		rc = regmap_read(map, PMI632_MISC_IRQ_ENABLE, &irq_enable);
	if (rc)
		return rc;
	pr_info("river wdog restore: found charge=%02x control=%02x config=%02x irq_enable=%02x\n",
		charge, control, config, irq_enable);
	if (charge & CHARGE_ENABLE)
		return -EBUSY;
	if (!apply)
		return 0;

	if (control & WATCHDOG_CONTROL_MASK) {
		rc = regmap_update_bits(map, PMI632_WATCHDOG_CONTROL, WATCHDOG_CONTROL_MASK, 0);
		if (!rc)
			rc = regmap_read(map, PMI632_WATCHDOG_CONTROL, &control);
		if (rc || (control & WATCHDOG_CONTROL_MASK))
			return rc ? rc : -EIO;
		changed++;
	}
	if ((config & WATCHDOG_BARK_TIMEOUT_MASK) != WATCHDOG_BARK_TIMEOUT_MASK) {
		rc = regmap_update_bits(map, PMI632_WATCHDOG_CONFIG, WATCHDOG_BARK_TIMEOUT_MASK,
					WATCHDOG_BARK_TIMEOUT_MASK);
		if (!rc)
			rc = regmap_read(map, PMI632_WATCHDOG_CONFIG, &config);
		if (rc || (config & WATCHDOG_BARK_TIMEOUT_MASK) != WATCHDOG_BARK_TIMEOUT_MASK)
			return rc ? rc : -EIO;
		changed++;
	}
	if (irq_enable & WATCHDOG_BARK) {
		rc = regmap_write(map, PMI632_MISC_IRQ_EN_CLR, WATCHDOG_BARK);
		if (!rc)
			rc = regmap_read(map, PMI632_MISC_IRQ_ENABLE, &irq_enable);
		if (rc || (irq_enable & WATCHDOG_BARK))
			return rc ? rc : -EIO;
		changed++;
	}
	rc = regmap_read(map, PMI632_CHARGE_ENABLE, &charge);
	if (rc)
		return rc;
	pr_info("river wdog restore: %s, now charge=%02x control=%02x config=%02x irq_enable=%02x\n",
		changed ? "restored" : "nothing to restore", charge, control, config, irq_enable);
	return 0;
}

static int __init river_wdog_restore_init(void)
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
	if (gauge->dev.parent &&
	    of_device_is_compatible(gauge->dev.parent->of_node, "qcom,pmi632")) {
		map = dev_get_regmap(gauge->dev.parent, NULL);
		if (map)
			rc = river_wdog_restore(map);
	}
	put_device(&gauge->dev);
	return rc;
}

static void __exit river_wdog_restore_exit(void)
{
}

module_init(river_wdog_restore_init);
module_exit(river_wdog_restore_exit);
MODULE_DESCRIPTION("Moto G7 River PMI632 watchdog diagnostic recovery");
MODULE_LICENSE("GPL");
