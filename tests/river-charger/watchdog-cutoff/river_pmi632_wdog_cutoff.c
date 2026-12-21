// SPDX-License-Identifier: GPL-2.0
/*
 * River-only test of one question: does the second stage ("bite") of the PMI632 charger
 * watchdog stop the battery current by itself? It needs the chip's own limits from handover
 * (4.20 V, 1 A, 500 mA input). It never writes the float or the input limit; it lowers the
 * charge current to 300 mA for the pulse only (third try: at 1 A the input sat at its 500 mA
 * limit and restarted itself 5 s in), and puts 1 A back once charging off is verified.
 *
 *   (no parameter)  read and log only
 *   arm=1           300 mA charge current, 16 s bark selection, timer on, charge enable on, no
 *                   pet; watch past the bite; then a software stop, and everything back
 *   recover=1       charging off, timer off, 128 s bark selection, bark interrupt off, the
 *                   input settings at handover, and the charge current back to 1 A once
 *                   charging off is verified
 *   motorola_input=1 (with arm=1, run B of 2026-12-21) first set the input settings that
 *                   Motorola's Android uses on PMI632: 0x1380 = 54 (automatic input limit and its
 *                   rerun on, no input suspend on a collapse) and 0x1362 = 08 (fast-charge
 *                   negotiation off), each read back; put back to c8 and 0c at the end. Without
 *                   it (run A) the input settings stay as handed over and must not change.
 *
 * Every write is a whole constant, so no write depends on a read and the way back works while
 * reads fail: 0x1061 = 06 then 14 (14 only after charging off is verified; else it stays at the
 * lower 06), 0x1042 = 01 then 00, 0x1653 = 83 then 8f, 0x1651 = 42 then 00 (bit 7 stays 0),
 * 0x1616 = 02 (recover=1), 0x1362 = 08 then 0c and 0x1380 = 54 then c8 (motorola_input=1;
 * recover=1 writes 0c and c8), and through the interrupt chip the bark enable and its trigger.
 *
 * Who can end the pulse in software: the watch loop, on its window end, a limit or a signal;
 * a high-resolution timer that does not need the loop; the panic and the restart notifiers.
 * Each of them marks the trace before it writes, so a fall in battery current that comes
 * after one of them is never taken for the chip's work.
 */
#include <linux/atomic.h>
#include <linux/bitops.h>
#include <linux/container_of.h>
#include <linux/delay.h>
#include <linux/device.h>
#include <linux/hrtimer.h>
#include <linux/init.h>
#include <linux/instruction_pointer.h>
#include <linux/interrupt.h>
#include <linux/kernel.h>
#include <linux/ktime.h>
#include <linux/module.h>
#include <linux/notifier.h>
#include <linux/of.h>
#include <linux/of_irq.h>
#include <linux/of_platform.h>
#include <linux/panic_notifier.h>
#include <linux/platform_device.h>
#include <linux/power_supply.h>
#include <linux/reboot.h>
#include <linux/regmap.h>
#include <linux/trace.h>

static bool arm;
module_param(arm, bool, 0400);
MODULE_PARM_DESC(arm, "Run the bounded charging pulse (default: read and log only)");

static bool recover;
module_param(recover, bool, 0400);
MODULE_PARM_DESC(recover, "Only write charging off, the watchdog's and the input's handover values and, once off is verified, the 1 A charge current");

static bool motorola_input;
module_param(motorola_input, bool, 0400);
MODULE_PARM_DESC(motorola_input, "With arm=1: Motorola's input settings (0x1380 = 54, 0x1362 = 08) for the pulse");

/* --- host test starts here --- */
#define PMI632_CHARGE_ENABLE	0x1042
#define PMI632_CHARGE_CURRENT	0x1061	/* FAST_CHARGE_CURRENT_CFG, 50 mA a step */
#define PMI632_USBIN_OPTIONS_1	0x1362	/* bit 3 BC1.2 detection, bit 2 HVDCP */
#define PMI632_AICL_OPTIONS	0x1380	/* bit 7 suspend on collapse, 4 AICL rerun, 3 ADC AICL, 2 AICL */
#define PMI632_MISC_STATUS	0x1600	/* 16 registers, read only */
#define PMI632_MISC_IRQ_TYPE	0x1611
#define PMI632_MISC_IRQ_HIGH	0x1612
#define PMI632_MISC_IRQ_LOW	0x1613
#define PMI632_MISC_IRQ_ENABLE	0x1615
#define PMI632_MISC_IRQ_EN_CLR	0x1616
#define PMI632_WATCHDOG_CONTROL	0x1651
#define PMI632_WATCHDOG_CONFIG	0x1653

#define USB_PLUGIN		BIT(4)
#define WATCHDOG_SNARL		BIT(0)
#define WATCHDOG_BARK		BIT(1)
#define WATCHDOG_AFP		BIT(7)
#define WATCHDOG_ARMED		0x42	/* bark interrupt, timer on at plug-in */
#define WATCHDOG_CONFIG_HANDOVER	0x8f	/* 128 s bark, 8 s bite, bite stops charging */
#define WATCHDOG_CONFIG_TEST		0x83	/* the same with a 16 s bark */

#define FLOAT_4200_MV		0x3c
#define CHARGE_1000_MA		0x14	/* handover */
#define CHARGE_300_MA		0x06	/* the pulse: below the 500 mA input limit with room */
#define INPUT_500_MA		0x0a
#define USBIN_OPT_HANDOVER	0x0c
#define USBIN_OPT_MOTOROLA	0x08	/* qpnp-smb5.c for PMI632: HVDCP off */
#define AICL_HANDOVER		0xc8
#define AICL_MOTOROLA		0x54	/* qpnp-smb5.c for PMI632: from c8 under mask 9c, value 14 */

/*
 * Times from arming. Bark: 16.4 s (measured). Bite: about 24.5 s (inferred: 8 s after the
 * bark). The watch goes on until 18 s after the bark, so about 10 s past the expected bite.
 */
#define NO_BARK_MS		22000
#define AFTER_BARK_MS		18000
#define BACKSTOP_MS		42000	/* from charge enable, without the watch loop */
#define BACKSTOP_RETRY_MS	100
#define CURRENT_DUE_MS		8000	/* charge current must show by then */
#define STATE_DUE_MS		3000
/*
 * Start allowance. On 2026-12-20 the first try stopped 0.53 s after charge enable on -202 mA
 * (4.070 V, was 4.085 V): 0x1006 went to full-on charging and 0x1610 bit 3 (AICL done)
 * cleared, so the chip likely ran its input current detection again while the phone drew
 * from the battery. Until START_GRACE_MS after arming (a few ms before charge enable, so it
 * never lasts longer than that from the enable) the discharge stop allows down to
 * START_DISCHARGE_MAX_UA; after it the 150 mA rule holds again.
 */
#define START_GRACE_MS		3000
#define INPUT_SETTLE_MS		1000	/* run B: after 0x1380 = 54, before arming */
#define INTERVAL_MS		250
#define TEMP_EVERY		4	/* loops */
#define STOP_TRIES		20
#define RESTORE_TRIES		3
#define MAX_BARKS		8

#define START_VBAT_MIN_UV	3800000
#define START_VBAT_MAX_UV	4100000	/* the chip may refuse to charge above this */
#define VBAT_MIN_UV		3400000
#define VBAT_MAX_UV		4200000
#define IDLE_UA			50000
#define CHARGING_UA		100000
#define DISCHARGE_MAX_UA	150000
#define START_DISCHARGE_MAX_UA	700000	/* within START_GRACE_MS */
#define CHARGE_MAX_UA		450000	/* 300 mA asked: more means the lower setting did not take */
#define TEMP_MIN_DECIC		150
#define START_TEMP_MAX_DECIC	350
#define TEMP_MAX_DECIC		400
#define TEMP_RISE_DECIC		80

/*
 * Read only, every sample. 0x110a AICL status, 0x1106 and 0x1108 the input limit maximum and
 * the one the automatic detection found (third try); 0x1110 the switcher's live state (bit 5
 * input current limiting, bit 7 power OK) and 0x1362 the input options (2026-12-21).
 */
enum { CHARGE, CONTROL, CONFIG, USB, REALTIME, LATCHED, STATE, FAULT, TEMPFAULT, FLOAT, CURRENT,
	INPUT, INPUT_NOW, SUSPEND, POWER_PATH = 15, AICL = 16, USBIN_OPT = 22, SAMPLED = 23 };
static const unsigned int river_cutoff_regs[SAMPLED] = {
	0x1042, 0x1651, 0x1653, 0x1310, 0x1610, 0x1618, 0x1006, 0x1007, 0x100d, 0x1070, 0x1061,
	0x1370, 0x1107, 0x1340, 0x1010, 0x110b, 0x1380, 0x160c, 0x110a, 0x1106, 0x1108, 0x1110,
	0x1362,
};
#define INPUT_SOFT_START_DONE	BIT(7)	/* 0x110b */

struct river_cutoff {
	struct regmap *map;
	struct trace_array *trace;
	struct power_supply *gauge;
	struct hrtimer backstop;
	struct notifier_block panic_nb;
	struct notifier_block reboot_nb;
	atomic_t stopped;	/* a software stop has begun */
	atomic_t backstop_fired;
	atomic_t barks;
	ktime_t bark_time[MAX_BARKS];
	ktime_t armed;
	int uv, ua, decic;	/* last gauge readings */
	int start_decic;
	bool motorola_input;	/* run B */
};

/*
 * A line in the trace instance that the phone script made. The text is what the PC looks for;
 * the name in front of it is lost once the module is gone.
 */
static void river_cutoff_mark(struct river_cutoff *c, const char *what)
{
	trace_array_printk(c->trace, _THIS_IP_, "river_cutoff_kernel_%s\n", what);
}

/* Lock-free and without a read, for every context. The mark comes before the write. */
static int river_cutoff_clear(struct river_cutoff *c)
{
	if (!atomic_xchg(&c->stopped, 1))
		river_cutoff_mark(c, "software_stop");
	return regmap_write(c->map, PMI632_CHARGE_ENABLE, 0);
}

static enum hrtimer_restart river_cutoff_backstop(struct hrtimer *timer)
{
	struct river_cutoff *c = container_of(timer, struct river_cutoff, backstop);

	atomic_set(&c->backstop_fired, 1);
	if (!river_cutoff_clear(c))
		return HRTIMER_NORESTART;
	/* The write failed and the loop may hang: again until it goes out or the pulse code ends. */
	hrtimer_forward_now(timer, ms_to_ktime(BACKSTOP_RETRY_MS));
	return HRTIMER_RESTART;
}

static int river_cutoff_panic(struct notifier_block *nb, unsigned long event, void *data)
{
	river_cutoff_clear(container_of(nb, struct river_cutoff, panic_nb));
	return NOTIFY_DONE;
}

static int river_cutoff_reboot(struct notifier_block *nb, unsigned long event, void *data)
{
	river_cutoff_clear(container_of(nb, struct river_cutoff, reboot_nb));
	return NOTIFY_DONE;
}

static irqreturn_t river_cutoff_bark(int irq, void *data)
{
	struct river_cutoff *c = data;
	int n = atomic_read(&c->barks);

	/* Count and record only: a stop here would hide what the chip does next. */
	river_cutoff_mark(c, n ? "bark_again" : "bark");
	if (n < MAX_BARKS)
		c->bark_time[n] = ktime_get_boottime();
	atomic_inc_return_release(&c->barks);
	return IRQ_HANDLED;
}

static int river_cutoff_request_irq(struct river_cutoff *c, struct device_node *parent)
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

	rc = request_irq(irq, river_cutoff_bark, 0, "river-watchdog-cutoff", c);
	return rc ? rc : irq;
}

static long long river_cutoff_ms(struct river_cutoff *c, ktime_t time)
{
	return ktime_to_ms(ktime_sub(time, c->armed));
}

static int river_cutoff_gauge_read(struct river_cutoff *c, enum power_supply_property prop, int *out)
{
	union power_supply_propval val = { .intval = 0 };
	int rc = power_supply_get_property(c->gauge, prop, &val);

	if (rc) {
		pr_err("river cutoff: ABORT gauge property %d failed (%d)\n", prop, rc);
		return rc;
	}
	*out = val.intval;
	return 0;
}

static int river_cutoff_sample(struct river_cutoff *c, const char *label, int number, long long ms,
			       bool temp, unsigned int *value)
{
	char line[SAMPLED * 8 + 1];
	int i, rc, len = 0;

	for (i = 0; i < SAMPLED; i++) {
		rc = regmap_read(c->map, river_cutoff_regs[i], &value[i]);
		if (rc) {
			pr_err("river cutoff: ABORT read of %04x failed (%d)\n",
			       river_cutoff_regs[i], rc);
			return rc;
		}
		len += scnprintf(line + len, sizeof(line) - len, " %04x=%02x",
				 river_cutoff_regs[i], value[i]);
	}
	rc = river_cutoff_gauge_read(c, POWER_SUPPLY_PROP_VOLTAGE_NOW, &c->uv);
	if (!rc)
		rc = river_cutoff_gauge_read(c, POWER_SUPPLY_PROP_CURRENT_NOW, &c->ua);
	if (!rc && temp)
		rc = river_cutoff_gauge_read(c, POWER_SUPPLY_PROP_TEMP, &c->decic);
	if (rc)
		return rc;
	pr_info("river cutoff: %s %d t=%lld uv=%d ua=%d decic=%d%s\n", label, number, ms,
		c->uv, c->ua, c->decic, line);
	return 0;
}

static int river_cutoff_status(struct river_cutoff *c, const char *label)
{
	unsigned int value;
	char line[16 * 3 + 1];
	int i, rc, len = 0;

	for (i = 0; i < 16; i++) {
		rc = regmap_read(c->map, PMI632_MISC_STATUS + i, &value);
		if (rc) {
			pr_err("river cutoff: ABORT read of %04x failed (%d)\n",
			       PMI632_MISC_STATUS + i, rc);
			return rc;
		}
		len += scnprintf(line + len, sizeof(line) - len, " %02x", value);
	}
	pr_info("river cutoff: status %s 1600:%s\n", label, line);
	return 0;
}

/* Write with readback of the whole register, tried again if it does not take. */
static int river_cutoff_set(struct river_cutoff *c, unsigned int reg, unsigned int want, int tries)
{
	unsigned int value = 0;
	int rc;

	do {
		rc = regmap_write(c->map, reg, want);
		if (!rc)
			rc = regmap_read(c->map, reg, &value);
		if (!rc && value != want)
			rc = -EIO;
		if (!rc) {
			pr_info("river cutoff: set %04x=%02x\n", reg, value);
			return 0;
		}
		pr_err("river cutoff: %04x not verified: rc=%d value=%02x wanted=%02x\n",
		       reg, rc, value, want);
		if (--tries)
			msleep(20);
	} while (tries);
	return rc;
}

/* The software stop of the pulse: always writes, then needs a readback of exactly 00. */
static int river_cutoff_stop(struct river_cutoff *c)
{
	unsigned int value = 0xff;
	int rc, tries = STOP_TRIES;

	do {
		rc = river_cutoff_clear(c);
		if (!rc)
			rc = regmap_read(c->map, PMI632_CHARGE_ENABLE, &value);
		if (!rc && !value) {
			river_cutoff_mark(c, "verified_off");
			pr_info("river cutoff: charging off verified\n");
			return 0;
		}
		msleep(50);
	} while (--tries);
	pr_err("river cutoff: COULD NOT VERIFY CHARGING OFF rc=%d value=%02x: pull the cable\n",
	       rc, value);
	return rc ? rc : -EIO;
}

/* charge: the charge current setting that must be in place now (1 A before, 300 mA in the pulse). */
static bool river_cutoff_limits_ok(const unsigned int *value, unsigned int charge)
{
	return value[FLOAT] == FLOAT_4200_MV && value[CURRENT] == charge &&
	       value[INPUT] == INPUT_500_MA && value[INPUT_NOW] <= INPUT_500_MA;
}

/*
 * Signs that the chip dropped its input and is starting it again (second try, 5.05 s: 0x1107
 * 0a -> 00, 0x110b 95 -> 13, 0x1006 to pause). Used only to name the cause of a stop.
 */
static bool river_cutoff_input_restart(const unsigned int *value)
{
	return !value[INPUT_NOW] || !(value[POWER_PATH] & INPUT_SOFT_START_DONE);
}

/* Why the pulse must not start, or NULL. */
static const char *river_cutoff_refuse(struct river_cutoff *c, const unsigned int *value)
{
	if (value[CHARGE] || (value[STATE] & 7) != 7)
		return "charging is not off";
	if (value[CONTROL] || value[CONFIG] != WATCHDOG_CONFIG_HANDOVER ||
	    ((value[REALTIME] | value[LATCHED]) & (WATCHDOG_SNARL | WATCHDOG_BARK)))
		return "watchdog not at handover values";
	if (!river_cutoff_limits_ok(value, CHARGE_1000_MA))
		return "limits are not 4.20 V, 1 A, 500 mA";
	if (value[AICL] != AICL_HANDOVER || value[USBIN_OPT] != USBIN_OPT_HANDOVER)
		return "input settings are not at handover values (1380 c8, 1362 0c)";
	if ((value[FAULT] & BIT(1)) || (value[TEMPFAULT] & 0x3f))
		return "battery fault bits";
	if (!(value[USB] & USB_PLUGIN) || (value[SUSPEND] & BIT(0)))
		return "no USB input";
	if (river_cutoff_input_restart(value))
		return "the input is restarting (1107 00 or 110b bit 7 clear)";
	if (c->uv < START_VBAT_MIN_UV || c->uv >= START_VBAT_MAX_UV)
		return "battery voltage outside 3.80 to 4.10 V";
	if (c->ua > IDLE_UA || c->ua < -IDLE_UA)
		return "battery current is not near zero";
	if (c->decic < TEMP_MIN_DECIC || c->decic > START_TEMP_MAX_DECIC)
		return "battery temperature outside 15 to 35 C";
	return NULL;
}

/*
 * Why the pulse must end now, or NULL. The first group is about safety and always holds. The
 * second holds until the bark: later the same readings may be what the bite leaves behind.
 */
static const char *river_cutoff_check(struct river_cutoff *c, const unsigned int *value,
				      long long ms, bool barked)
{
	unsigned int state = value[STATE] & 7;

	if (value[CONTROL] & WATCHDOG_AFP)
		return "watchdog AFP bit";
	if (!river_cutoff_limits_ok(value, CHARGE_300_MA))
		return "a charge limit changed";
	if (value[AICL] != (c->motorola_input ? AICL_MOTOROLA : AICL_HANDOVER) ||
	    value[USBIN_OPT] != (c->motorola_input ? USBIN_OPT_MOTOROLA : USBIN_OPT_HANDOVER))
		return "the input settings changed";
	if (value[FAULT] & BIT(1))
		return "battery over-voltage";
	if (!(value[USB] & USB_PLUGIN))
		return "the cable is out";
	if (c->uv < VBAT_MIN_UV || c->uv > VBAT_MAX_UV)
		return "battery voltage";
	if (c->ua > CHARGE_MAX_UA)
		return "charge current";
	if (c->decic < TEMP_MIN_DECIC || c->decic > TEMP_MAX_DECIC ||
	    c->decic > c->start_decic + TEMP_RISE_DECIC)
		return "battery temperature";
	if (barked)
		return NULL;

	if (value[CHARGE] != 1)
		return "charge enable changed before the bark";
	if (value[CONTROL] != WATCHDOG_ARMED || value[CONFIG] != WATCHDOG_CONFIG_TEST)
		return "watchdog setting changed before the bark";
	if (value[TEMPFAULT] & 0x3f)
		return "battery fault bits";
	if (c->ua < -(ms < START_GRACE_MS ? START_DISCHARGE_MAX_UA : DISCHARGE_MAX_UA))
		return "battery current";
	/*
	 * Still a stop, also when it is an input restart: the third try keeps aborting on it and
	 * only names the cause, so a repeat of the second try's event is told apart from the rest.
	 */
	if (ms >= STATE_DUE_MS && (state < 1 || state > 4))
		return river_cutoff_input_restart(value) ?
		       "the charger state is not a charging one: input restart (1107 00 or 110b bit 7 clear)" :
		       "the charger state is not a charging one";
	if (ms >= CURRENT_DUE_MS && c->ua <= CHARGING_UA)
		return "no charge current before the bark";
	return NULL;
}

static int river_cutoff_watch(struct river_cutoff *c)
{
	unsigned int value[SAMPLED];
	int i, rc, seen, reported = 0;
	bool grace_over = false;
	long long now, first_bark = 0;
	const char *why;

	for (i = 0; ; i++) {
		if (atomic_read(&c->stopped)) {
			pr_err("river cutoff: ABORT stopped from outside the watch loop\n");
			return -ECANCELED;
		}
		seen = min(atomic_read_acquire(&c->barks), MAX_BARKS);
		now = river_cutoff_ms(c, ktime_get_boottime());
		rc = river_cutoff_sample(c, "sample", i, now, i % TEMP_EVERY == 0, value);
		if (rc)
			return rc;
		/* Once, so the log shows how long a dip at the start lasted. */
		if (!grace_over && now >= START_GRACE_MS) {
			grace_over = true;
			pr_info("river cutoff: start allowance over at t=%lld, ua=%d\n", now, c->ua);
		}
		/* Also a bark during this sample: its readings may already be from after it. */
		why = river_cutoff_check(c, value, now, seen || atomic_read(&c->barks));
		if (why) {
			pr_err("river cutoff: ABORT %s\n", why);
			return -EBUSY;
		}

		if (seen && !reported) {
			first_bark = river_cutoff_ms(c, c->bark_time[0]);
			rc = river_cutoff_status(c, "after-bark");
			if (rc)
				return rc;
		}
		for (; reported < seen; reported++)
			pr_info("river cutoff: bark %d t=%lld\n", reported + 1,
				river_cutoff_ms(c, c->bark_time[reported]));
		if (seen && now >= first_bark + AFTER_BARK_MS)
			return river_cutoff_status(c, "after-window");
		if (!seen && now >= NO_BARK_MS) {
			pr_err("river cutoff: ABORT no bark by t=%lld\n", now);
			return -ETIMEDOUT;
		}
		if (msleep_interruptible(INTERVAL_MS)) {
			pr_err("river cutoff: ABORT signal\n");
			return -EINTR;
		}
	}
}

/*
 * Every register is tried even if one fails. The charge current goes back to 1 A only when
 * charging off was verified (off): otherwise it stays at the lower setting.
 */
static int river_cutoff_restore(struct river_cutoff *c, bool off, bool input)
{
	int control, config, charge = -EBUSY, aicl = 0, opt = 0;

	control = river_cutoff_set(c, PMI632_WATCHDOG_CONTROL, 0, RESTORE_TRIES);
	config = river_cutoff_set(c, PMI632_WATCHDOG_CONFIG, WATCHDOG_CONFIG_HANDOVER, RESTORE_TRIES);
	/* The handover input settings are safe whether charging is off or not: always back. */
	if (input) {
		aicl = river_cutoff_set(c, PMI632_AICL_OPTIONS, AICL_HANDOVER, RESTORE_TRIES);
		opt = river_cutoff_set(c, PMI632_USBIN_OPTIONS_1, USBIN_OPT_HANDOVER, RESTORE_TRIES);
	}
	if (off)
		charge = river_cutoff_set(c, PMI632_CHARGE_CURRENT, CHARGE_1000_MA, RESTORE_TRIES);
	else
		pr_err("river cutoff: 1061 not written back: charging off is not verified\n");
	if (control || config || charge || aicl || opt) {
		pr_err("river cutoff: COULD NOT VERIFY RESTORATION\n");
		return control ? control : config ? config : charge ? charge : aicl ? aicl : opt;
	}
	pr_info("river cutoff: restored\n");
	return 0;
}

/*
 * The lower charge current first, then the timer, charge enable last: charging never runs here
 * without the armed timer, nor at more than 300 mA. Writing 0x1061 before arming keeps the time
 * from arming to charge enable as in the first two tries.
 */
static int river_cutoff_pulse(struct river_cutoff *c)
{
	int rc = 0, stop_rc, restore_rc;

	/* Run B: the input settings before anything else, each read back, or nothing is armed. */
	if (c->motorola_input) {
		unsigned int value[SAMPLED];

		rc = river_cutoff_set(c, PMI632_USBIN_OPTIONS_1, USBIN_OPT_MOTOROLA, 1);
		if (!rc)
			rc = river_cutoff_set(c, PMI632_AICL_OPTIONS, AICL_MOTOROLA, 1);
		/* AICL comes on with 54: let it settle, then the input must be up before arming. */
		if (!rc) {
			msleep(INPUT_SETTLE_MS);
			rc = river_cutoff_sample(c, "settled", 0, 0, false, value);
		}
		if (!rc && river_cutoff_input_restart(value)) {
			pr_err("river cutoff: ABORT the input restarted after the input settings\n");
			rc = -EBUSY;
		}
	}
	if (!rc)
		rc = river_cutoff_set(c, PMI632_CHARGE_CURRENT, CHARGE_300_MA, 1);
	if (!rc)
		rc = river_cutoff_set(c, PMI632_WATCHDOG_CONFIG, WATCHDOG_CONFIG_TEST, 1);
	if (!rc) {
		c->armed = ktime_get_boottime();
		rc = river_cutoff_set(c, PMI632_WATCHDOG_CONTROL, WATCHDOG_ARMED, 1);
	}
	if (!rc) {
		hrtimer_start(&c->backstop, ms_to_ktime(BACKSTOP_MS), HRTIMER_MODE_REL);
		rc = river_cutoff_set(c, PMI632_CHARGE_ENABLE, 1, 1);
		if (!rc) {
			pr_info("river cutoff: armed, charging on\n");
			rc = river_cutoff_watch(c);
		}
	}

	/* Whatever happened above: a write that reported an error may still have arrived. */
	stop_rc = river_cutoff_stop(c);
	hrtimer_cancel(&c->backstop);
	restore_rc = river_cutoff_restore(c, !stop_rc, c->motorola_input);
	if (stop_rc)
		return stop_rc;
	return restore_rc ? restore_rc : rc;
}

static int river_cutoff_run(struct river_cutoff *c, struct device_node *parent, bool start)
{
	unsigned int value[SAMPLED], type, high, low, enable;
	const char *why;
	int rc, after_rc, irq;

	rc = river_cutoff_sample(c, "baseline", 0, 0, true, value);
	if (!rc)
		rc = river_cutoff_status(c, "before");
	if (rc)
		return rc;
	c->start_decic = c->decic;
	why = river_cutoff_refuse(c, value);
	if (why) {
		pr_err("river cutoff: REFUSED %s\n", why);
		return start ? -EBUSY : 0;
	}
	if (!start) {
		river_cutoff_mark(c, "report");
		pr_info("river cutoff: read only, not armed\n");
		return 0;
	}

	rc = regmap_read(c->map, PMI632_MISC_IRQ_TYPE, &type);
	if (!rc)
		rc = regmap_read(c->map, PMI632_MISC_IRQ_HIGH, &high);
	if (!rc)
		rc = regmap_read(c->map, PMI632_MISC_IRQ_LOW, &low);
	if (!rc)
		rc = regmap_read(c->map, PMI632_MISC_IRQ_ENABLE, &enable);
	if (rc)
		return rc;
	/* Routing the interrupt must not change its rising-edge setting. */
	if (!(type & high & WATCHDOG_BARK) || ((enable | low) & WATCHDOG_BARK)) {
		pr_err("river cutoff: REFUSED bark interrupt setup %02x %02x %02x %02x\n",
		       type, high, low, enable);
		return -EBUSY;
	}

	hrtimer_setup(&c->backstop, river_cutoff_backstop, CLOCK_BOOTTIME, HRTIMER_MODE_REL);
	irq = river_cutoff_request_irq(c, parent);
	if (irq < 0)
		return irq;
	rc = regmap_read(c->map, PMI632_MISC_IRQ_ENABLE, &enable);
	if (!rc && !(enable & WATCHDOG_BARK))
		rc = -EIO;
	if (rc)
		goto release;
	c->reboot_nb.notifier_call = river_cutoff_reboot;
	rc = register_reboot_notifier(&c->reboot_nb);
	if (rc)
		goto release;
	c->panic_nb.notifier_call = river_cutoff_panic;
	rc = atomic_notifier_chain_register(&panic_notifier_list, &c->panic_nb);
	if (!rc) {
		rc = river_cutoff_pulse(c);
		atomic_notifier_chain_unregister(&panic_notifier_list, &c->panic_nb);
	}
	unregister_reboot_notifier(&c->reboot_nb);
release:
	free_irq(irq, c);
	after_rc = regmap_read(c->map, PMI632_MISC_IRQ_ENABLE, &enable);
	if (after_rc || (enable & WATCHDOG_BARK)) {
		pr_err("river cutoff: COULD NOT VERIFY the bark interrupt is off\n");
		rc = after_rc ? after_rc : -EIO;
	}
	after_rc = river_cutoff_sample(c, "after", 0, 0, true, value);
	if (!after_rc)
		after_rc = river_cutoff_status(c, "after");
	if (!rc)
		rc = after_rc;
	pr_info("river cutoff: finished rc=%d barks=%d backstop=%d\n", rc,
		atomic_read(&c->barks), atomic_read(&c->backstop_fired));
	return rc;
}

/* For a later boot that finds the test's values still set. It does not read first. */
static int river_cutoff_recover(struct river_cutoff *c)
{
	int rc, other;

	rc = river_cutoff_stop(c);
	other = river_cutoff_restore(c, !rc, true);
	if (!rc)
		rc = other;
	other = regmap_write(c->map, PMI632_MISC_IRQ_EN_CLR, WATCHDOG_BARK);
	if (!rc)
		rc = other;
	pr_info("river cutoff: recovery finished rc=%d\n", rc);
	return rc;
}
/* --- host test ends here --- */

static int __init river_cutoff_init(void)
{
	static struct river_cutoff cutoff;
	struct river_cutoff *c = &cutoff;
	struct platform_device *gauge;
	struct device_node *node;
	int rc = -ENODEV;

	if ((arm && recover) || (motorola_input && !arm))
		return -EINVAL;
	c->motorola_input = motorola_input;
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
		/* No trace here: trace_array_printk() ignores a missing instance. */
		rc = river_cutoff_recover(c);
		goto put_gauge;
	}

	c->trace = trace_array_get_by_name("river-cutoff", NULL);
	if (!c->trace) {
		rc = -ENOMEM;
		goto put_gauge;
	}
	rc = trace_array_init_printk(c->trace);
	if (rc)
		goto put_trace;
	c->gauge = power_supply_get_by_name("qcom-qg");
	if (!c->gauge) {
		rc = -ENODEV;
		goto put_trace;
	}
	rc = river_cutoff_run(c, gauge->dev.parent->of_node, arm);
	power_supply_put(c->gauge);
put_trace:
	trace_array_put(c->trace);
put_gauge:
	put_device(&gauge->dev);
	return rc;
}

static void __exit river_cutoff_exit(void)
{
}

module_init(river_cutoff_init);
module_exit(river_cutoff_exit);
MODULE_DESCRIPTION("Moto G7 River PMI632 charger watchdog cutoff diagnostic");
MODULE_LICENSE("GPL");
