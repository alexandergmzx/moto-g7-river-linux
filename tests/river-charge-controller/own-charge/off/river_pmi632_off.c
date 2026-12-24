// SPDX-License-Identifier: GPL-2.0
/*
 * River only: charging off, without the charger driver. Writes 0x1042 = 00 (charge enable of the PMI632),
 * reads it back, up to 20 times, and nothing else. No parameter, no way to switch anything on.
 * Loads if the register reads 00 afterwards, else fails with an error. Remove it right after.
 */
#include <linux/delay.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/of_platform.h>
#include <linux/platform_device.h>
#include <linux/regmap.h>

#define PMI632_CHARGE_ENABLE	0x1042
#define TRIES			20

static int river_off_run(struct regmap *map)
{
	unsigned int value = 0xff;
	int rc, tries = TRIES;

	do {
		rc = regmap_write(map, PMI632_CHARGE_ENABLE, 0);
		if (!rc)
			rc = regmap_read(map, PMI632_CHARGE_ENABLE, &value);
		if (!rc && !value) {
			pr_info("river off: 1042 reads 00\n");
			return 0;
		}
		msleep(50);
	} while (--tries);
	pr_err("river off: COULD NOT VERIFY CHARGING OFF rc=%d value=%02x: pull the cable\n", rc, value);
	return rc ? rc : -EIO;
}

/* The gauge is a child of the same chip on every kernel here, also without a charger node. */
static int __init river_off_init(void)
{
	struct platform_device *gauge;
	struct device_node *node;
	struct regmap *map = NULL;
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
	if (gauge->dev.parent && of_device_is_compatible(gauge->dev.parent->of_node, "qcom,pmi632"))
		map = dev_get_regmap(gauge->dev.parent, NULL);
	if (map)
		rc = river_off_run(map);
	put_device(&gauge->dev);
	return rc;
}

static void __exit river_off_exit(void)
{
}

module_init(river_off_init);
module_exit(river_off_exit);
MODULE_DESCRIPTION("Moto G7 River: PMI632 charging off, read back");
MODULE_LICENSE("GPL");
