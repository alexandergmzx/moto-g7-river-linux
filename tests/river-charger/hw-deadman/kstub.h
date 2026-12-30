/* SPDX-License-Identifier: MIT */
/*
 * Just enough of the kernel to compile the whole of qcom_smbx.c on a PC and run
 * it against a simulated charger. Every bus access, log line, work and timer is
 * printed, so two versions of the driver can be compared line by line.
 */
#ifndef KSTUB_H
#define KSTUB_H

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

typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef int64_t s64;
typedef s64 ktime_t;
typedef int irqreturn_t;

#define BIT(n) (1U << (n))
#define GENMASK(h, l) ((~0U << (l)) & (~0U >> (31 - (h))))
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define min(a, b) ((a) < (b) ? (a) : (b))
#define max(a, b) ((a) > (b) ? (a) : (b))
#define min_t(t, a, b) ((t)(a) < (t)(b) ? (t)(a) : (t)(b))
#define clamp(v, lo, hi) ((v) < (lo) ? (lo) : (v) > (hi) ? (hi) : (v))
#define container_of(p, type, member) \
	((type *)((char *)(p) - offsetof(type, member)))
#define timer_container_of(var, t, field) container_of(t, typeof(*var), field)
#define MSEC_PER_SEC 1000L
#define IS_ERR(p) ((unsigned long)(p) >= (unsigned long)-4095)
#define PTR_ERR(p) ((long)(p))
#define pm_sleep_ptr(p) (p)
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x, v) ((x) = (v))
#define module_param(...)
#define module_param_array(...)
#define MODULE_PARM_DESC(...)
#define MODULE_DEVICE_TABLE(...)
#define MODULE_AUTHOR(...)
#define MODULE_DESCRIPTION(...)
#define MODULE_LICENSE(...)
#define IRQ_HANDLED 1
#define IRQF_ONESHOT 0
#define GFP_KERNEL 0
#define NOTIFY_DONE 0
#define DIE_OOPS 1
#define SYS_OFF_PRIO_HIGH 1
#define SYS_OFF_MODE_RESTART 1
#define SYS_OFF_MODE_POWER_OFF 2

/* --- output and the clock -------------------------------------------------- */

static s64 now;			/* ms, boot clock */
static bool quiet;		/* long simulated runs print no bus traffic */

#define out(...) do { if (!quiet) printf(__VA_ARGS__); } while (0)

struct fwnode_handle { int x; };
struct device;
struct device { struct device *parent; void *drvdata; struct fwnode_handle fw; };

static char last_log[512];
static void klog(const char *level, const char *fmt, ...)
{
	va_list ap;

	va_start(ap, fmt);
	vsnprintf(last_log, sizeof(last_log), fmt, ap);
	va_end(ap);
	out("  log %s: %s%s", level, last_log,
	    last_log[0] && last_log[strlen(last_log) - 1] == '\n' ? "" : "\n");
}
#define dev_err(d, ...) ((void)(d), klog("err", __VA_ARGS__))
#define dev_warn(d, ...) ((void)(d), klog("warn", __VA_ARGS__))
#define dev_info(d, ...) ((void)(d), klog("info", __VA_ARGS__))
#define dev_dbg(d, ...) do { if (0) klog("dbg", __VA_ARGS__); } while (0)
#define dev_err_probe(d, rc, ...) ((void)(d), klog("err", __VA_ARGS__), (int)(rc))

static void msleep(unsigned int ms) { now += ms; }
static ktime_t ktime_get_boottime(void) { return now; }
#define ktime_ms_delta(a, b) ((a) - (b))
#define jiffies ((unsigned long)now)
#define msecs_to_jiffies(ms) ((unsigned long)(ms))

/* --- locking: no recursion, and lockdep really checks ----------------------- */

struct mutex { bool held; };
static void mutex_init(struct mutex *m) { m->held = false; }
static struct mutex *mutex_take(struct mutex *m)
{
	assert(!m->held);
	m->held = true;
	return m;
}
static void mutex_drop(struct mutex **m) { if (*m) (*m)->held = false; }
#define CAT_(a, b) a##b
#define CAT(a, b) CAT_(a, b)
#define guard(type) struct type *CAT(guard_, __LINE__) \
	__attribute__((cleanup(mutex_drop), unused)) = mutex_take
#define scoped_guard(type, lock) \
	for (struct type *g_ __attribute__((cleanup(mutex_drop))) = mutex_take(lock), \
	     *once_ = g_; once_; once_ = NULL)
#define lockdep_assert_held(l) assert((l)->held)

typedef struct { int v; } atomic_t;
#define atomic_set(a, n) ((a)->v = (n))
#define atomic_read(a) ((a)->v)

/* --- works and timers, run by advance() ------------------------------------- */

struct work_struct { int x; };
struct delayed_work {
	struct work_struct work;
	void (*fn)(struct work_struct *);
	bool pending;
	s64 due;
};
struct timer_list {
	void (*fn)(struct timer_list *);
	bool pending, dead;
	s64 due;
};
static struct delayed_work *works[4];
static struct timer_list *timers[2];
static int nworks, ntimers;

static bool schedule_delayed_work(struct delayed_work *w, unsigned long ms)
{
	out("  work in %lu ms%s\n", ms, w->pending ? " (already pending)" : "");
	if (w->pending)
		return false;
	w->pending = true;
	w->due = now + (s64)ms;
	return true;
}
static void cancel_delayed_work_sync(struct delayed_work *w) { w->pending = false; }
static void timer_setup(struct timer_list *t, void (*fn)(struct timer_list *), int f)
{
	(void)f;
	t->fn = fn;
	t->pending = t->dead = false;
	timers[ntimers++] = t;
}
static void mod_timer(struct timer_list *t, unsigned long due)
{
	out("  backstop in %lld ms\n", (long long)due - (long long)now);
	if (!t->dead) {
		t->pending = true;
		t->due = (s64)due;
	}
}
static void timer_delete(struct timer_list *t) { t->pending = false; }
static void timer_shutdown_sync(struct timer_list *t) { t->pending = false; t->dead = true; }

/* --- notifiers ------------------------------------------------------------- */

struct notifier_block {
	int (*notifier_call)(struct notifier_block *, unsigned long, void *);
};
static struct notifier_block *panic_notifier_list, *die_list;
static void atomic_notifier_chain_register(struct notifier_block **l, struct notifier_block *n) { *l = n; }
static void atomic_notifier_chain_unregister(struct notifier_block **l, struct notifier_block *n) { (void)n; *l = NULL; }
static void register_die_notifier(struct notifier_block *n) { die_list = n; }
static void unregister_die_notifier(struct notifier_block *n) { (void)n; die_list = NULL; }
struct sys_off_data { void *cb_data; };
static int (*sys_off_fn)(struct sys_off_data *);

/* --- the simulated charger --------------------------------------------------- */

struct regmap { int x; };
static struct regmap the_map;
static u8 regs[0x800];		/* 0x1000 to 0x17ff */
static int usb_present = 1, state_override = -1;
static int accesses, fail_from, fail_to;	/* these accesses fail */
static bool fail_lands;		/* a write in that range reports an error, but reaches the chip */
static bool fail_read[0x800], fail_write[0x800], stuck[0x800];

/*
 * Model of the PMIC timer. MODEL ONLY: the bark time is measured; that a pet
 * before the bark restarts the count (step 1) and that a bite exists and cuts
 * the charge (step 2) are assumptions, each with a switch.
 */
static bool pet_restarts = true, bite_cuts = true;
static bool cut, barked, bitten;
static s64 wdog_from;
static int (*bark_irq)(int, void *);
static void *bark_data;

static void (*on_write)(u16 addr, u8 old, u8 val);	/* the test's rules */
static void (*on_read)(u16 addr, u8 val, bool ok);

static bool faulty(void)
{
	accesses++;
	return fail_from && accesses >= fail_from && accesses <= fail_to;
}
static bool charge_flows(void) { return (regs[0x042] & 1) && usb_present && !cut; }

static bool input_restarts;	/* the power path reads no input, the plug is in */
static bool source_goes;		/* without a cable the source's registers read 0 */
static u8 reg_value(unsigned int off)
{
	if (source_goes && !usb_present && (off == 0x307 || off == 0x308 || off == 0x506))
		return 0;
	if (source_goes && !usb_present && off == 0x310)
		return regs[off] & ~0x10;
	if (off == 0x10b && input_restarts)
		return 0;
	if (off == 0x10b)
		return usb_present ? 0x11 : 0x00;
	if (off == 0x006)
		return state_override >= 0 ? (u8)state_override : charge_flows() ? 0x43 : 0x47;
	return regs[off];
}

static int regmap_read(struct regmap *m, unsigned int addr, unsigned int *val)
{
	unsigned int off = addr - 0x1000;

	(void)m;
	assert(off < sizeof(regs));
	if (faulty() || fail_read[off]) {
		out("  R %04x FAILS\n", addr);
		if (on_read)
			on_read((u16)addr, 0, false);
		return -EIO;
	}
	*val = reg_value(off);
	out("  R %04x = %02x\n", addr, *val);
	if (on_read)
		on_read((u16)addr, (u8)*val, true);
	return 0;
}

static int regmap_write(struct regmap *m, unsigned int addr, unsigned int val)
{
	unsigned int off = addr - 0x1000;
	bool bus_error;

	(void)m;
	assert(off < sizeof(regs) && val <= 0xff);
	if (on_write)
		on_write((u16)addr, regs[off], (u8)val);
	bus_error = faulty();
	if (fail_write[off] || (bus_error && !fail_lands)) {
		out("  W %04x = %02x FAILS\n", addr, val);
		return -EIO;
	}
	out("  W %04x = %02x%s\n", addr, val, bus_error ? " FAILS but lands" :
	    stuck[off] ? " (no effect)" : "");
	if (stuck[off])
		return bus_error ? -EIO : 0;
	if (off == 0x643) {
		if (pet_restarts || barked) {
			wdog_from = now;
			barked = false;
		}
		return bus_error ? -EIO : 0;
	}
	if (off == 0x651 && (val & 2) && !(regs[off] & 2)) {
		wdog_from = now;
		barked = false;
	}
	regs[off] = (u8)val;
	return bus_error ? -EIO : 0;
}

/* As in the kernel: a read, then a write only if a bit changes. */
static int regmap_update_bits(struct regmap *m, unsigned int addr,
			      unsigned int mask, unsigned int val)
{
	unsigned int old, new;
	int rc = regmap_read(m, addr, &old);

	if (rc)
		return rc;
	new = (old & ~mask) | (val & mask);
	return new == old ? 0 : regmap_write(m, addr, new);
}

static void wdog_tick(void)
{
	if (!(regs[0x651] & 2) || !usb_present)
		return;
	if (!barked && now - wdog_from >= 128000) {
		barked = true;
		out("t=%lld model: bark\n", (long long)now);
		if (bark_irq)
			bark_irq(0, bark_data);
	} else if (barked && !bitten && now - wdog_from >= 136000) {
		bitten = true;
		if ((regs[0x653] & 0x80) && bite_cuts)
			cut = true;
		out("t=%lld model: bite, charge current %s\n", (long long)now,
		    charge_flows() ? "flows" : "is cut");
	}
}

static void cable(int present)
{
	out("t=%lld cable %s\n", (long long)now, present ? "in" : "out");
	if (present && !usb_present) {
		wdog_from = now;
		barked = bitten = cut = false;
	}
	usb_present = present;
}

/* hung: nothing in software runs any more, only the chip. */
static bool works_dead, hung;
static void advance(s64 ms)
{
	s64 end = now + ms;

	while (now < end) {
		now += 10;
		if (!hung) {
			for (int i = 0; i < nworks && !works_dead; i++)
				if (works[i]->pending && now >= works[i]->due) {
					works[i]->pending = false;
					out("t=%lld work runs\n", (long long)now);
					works[i]->fn(&works[i]->work);
				}
			for (int i = 0; i < ntimers; i++)
				if (timers[i]->pending && now >= timers[i]->due) {
					timers[i]->pending = false;
					out("t=%lld backstop runs\n", (long long)now);
					timers[i]->fn(timers[i]);
				}
		}
		wdog_tick();
	}
}

/* --- devices ----------------------------------------------------------------- */

struct platform_device { struct device dev; const char *name; };
#define to_platform_device(d) container_of(d, struct platform_device, dev)
static void platform_set_drvdata(struct platform_device *p, void *d) { p->dev.drvdata = d; }
static void *platform_get_drvdata(struct platform_device *p) { return p->dev.drvdata; }
static void *dev_get_drvdata(struct device *d) { return d->drvdata; }

static struct { void (*fn)(void *); void *data; } actions[24];
static int nactions;
static int devm_add_action_or_reset(struct device *d, void (*fn)(void *), void *data)
{
	(void)d;
	assert(nactions < (int)ARRAY_SIZE(actions));
	actions[nactions].fn = fn;
	actions[nactions++].data = data;
	return 0;
}
static void devm_remove_action(struct device *d, void (*fn)(void *), void *data)
{ (void)d; (void)fn; (void)data; assert(!"not used by the PMI632 entry"); }
static void devres_release(void)
{
	while (nactions) {
		nactions--;
		actions[nactions].fn(actions[nactions].data);
	}
}
static void *devm_kzalloc(struct device *d, size_t n, int f)
{
	void *p = calloc(1, n);

	(void)f;
	devm_add_action_or_reset(d, free, p);
	return p;
}
static char *devm_kasprintf(struct device *d, int f, const char *fmt, const char *a)
{
	char *p = devm_kzalloc(d, 64, f);

	assert(!strcmp(fmt, "%s-charger"));
	snprintf(p, 64, "%s-charger", a);
	return p;
}
static void stub_cancel(void *w) { cancel_delayed_work_sync(w); }
static int devm_delayed_work_autocancel(struct device *d, struct delayed_work *w,
					void (*fn)(struct work_struct *))
{
	w->fn = fn;
	w->pending = false;
	works[nworks++] = w;
	return devm_add_action_or_reset(d, stub_cancel, w);
}
static int devm_register_sys_off_handler(struct device *d, int mode, int prio,
					 int (*fn)(struct sys_off_data *), void *data)
{ (void)d; (void)mode; (void)prio; (void)data; sys_off_fn = fn; return 0; }

static struct { const char *name; irqreturn_t (*fn)(int, void *); void *data; } irqs[4];
static int platform_get_irq_byname(struct platform_device *p, const char *name)
{
	static const char *const names[] = { "bat-ov", "usb-plugin", "usbin-icl-change", "wdog-bark" };

	(void)p;
	for (int i = 0; i < 4; i++)
		if (!strcmp(name, names[i]))
			return i;
	return -ENXIO;
}
static void devm_free_irq(struct device *d, int irq, void *data)
{
	(void)d; (void)data;
	irqs[irq].fn = NULL;
	if (irq == 3)
		bark_irq = NULL;
}
static void stub_free_irq(void *irq) { devm_free_irq(NULL, (int)(intptr_t)irq, NULL); }
static int devm_request_threaded_irq(struct device *d, int irq, void *hard,
				     irqreturn_t (*fn)(int, void *), int flags,
				     const char *name, void *data)
{
	(void)hard; (void)flags;
	irqs[irq].name = name;
	irqs[irq].fn = fn;
	irqs[irq].data = data;
	if (irq == 3) {
		bark_irq = fn;
		bark_data = data;
	}
	return devm_add_action_or_reset(d, stub_free_irq, (void *)(intptr_t)irq);
}
static void devm_device_init_wakeup(struct device *d) { (void)d; }
static int devm_pm_set_wake_irq(struct device *d, int irq) { (void)d; (void)irq; return 0; }
static struct regmap *dev_get_regmap(struct device *d, const char *n) { (void)d; (void)n; return &the_map; }
static struct fwnode_handle *dev_fwnode(struct device *d) { return &d->fw; }
static struct fwnode_handle *fwnode_find_reference(struct fwnode_handle *f, const char *n, int i)
{ (void)n; (void)i; return f; }
static void fwnode_handle_put(struct fwnode_handle *f) { (void)f; }
static bool fwnode_device_is_compatible(struct fwnode_handle *f, const char *c) { (void)f; (void)c; return true; }
#ifndef KSTUB_DESIGN_UV		/* a test may put a variable here */
#define KSTUB_DESIGN_UV 4400000
#endif
#ifndef KSTUB_FCC_UA
#define KSTUB_FCC_UA 1000000
#endif
static int fwnode_property_read_u32(struct fwnode_handle *f, const char *n, u32 *v)
{
	(void)f;
	if (!strcmp(n, "constant-charge-voltage-max-microvolt"))
		*v = 4200000;
	else if (!strcmp(n, "voltage-max-design-microvolt"))
		*v = KSTUB_DESIGN_UV;
	else if (!strcmp(n, "constant-charge-current-max-microamp"))
		*v = KSTUB_FCC_UA;
	else
		return -EINVAL;
	return 0;
}
static int device_property_read_u32(struct device *d, const char *n, u32 *v)
{ (void)d; assert(!strcmp(n, "reg")); *v = 0x1000; return 0; }
static const void *stub_match;
static const void *device_get_match_data(struct device *d) { (void)d; return stub_match; }

struct iio_channel { int x; };
static struct iio_channel the_chan;
static struct iio_channel *devm_iio_channel_get(struct device *d, const char *n) { (void)d; (void)n; return &the_chan; }
static int iio_read_channel_processed(struct iio_channel *c, int *v) { (void)c; *v = 0; return 0; }

/* --- power supplies: the charger itself and the fuel gauge -------------------- */

enum power_supply_property {
	POWER_SUPPLY_PROP_MANUFACTURER, POWER_SUPPLY_PROP_MODEL_NAME,
	POWER_SUPPLY_PROP_CURRENT_MAX, POWER_SUPPLY_PROP_CURRENT_NOW,
	POWER_SUPPLY_PROP_VOLTAGE_NOW, POWER_SUPPLY_PROP_STATUS,
	POWER_SUPPLY_PROP_HEALTH, POWER_SUPPLY_PROP_ONLINE,
	POWER_SUPPLY_PROP_USB_TYPE, POWER_SUPPLY_PROP_TEMP,
	POWER_SUPPLY_PROP_CONSTANT_CHARGE_VOLTAGE_MAX,
	POWER_SUPPLY_PROP_CONSTANT_CHARGE_CURRENT_MAX,
	POWER_SUPPLY_PROP_VOLTAGE_MAX_DESIGN,
};
enum { POWER_SUPPLY_USB_TYPE_UNKNOWN, POWER_SUPPLY_USB_TYPE_SDP, POWER_SUPPLY_USB_TYPE_DCP, POWER_SUPPLY_USB_TYPE_CDP };
enum { POWER_SUPPLY_STATUS_UNKNOWN, POWER_SUPPLY_STATUS_CHARGING, POWER_SUPPLY_STATUS_DISCHARGING,
       POWER_SUPPLY_STATUS_NOT_CHARGING, POWER_SUPPLY_STATUS_FULL };
enum { POWER_SUPPLY_HEALTH_GOOD, POWER_SUPPLY_HEALTH_COLD, POWER_SUPPLY_HEALTH_OVERHEAT,
       POWER_SUPPLY_HEALTH_COOL, POWER_SUPPLY_HEALTH_WARM, POWER_SUPPLY_HEALTH_OVERVOLTAGE };
enum { POWER_SUPPLY_TYPE_USB };
union power_supply_propval { int intval; const char *strval; };
struct power_supply;
struct power_supply_desc {
	const char *name;
	int type;
	u32 usb_types;
	const enum power_supply_property *properties;
	size_t num_properties;
	int (*get_property)(struct power_supply *, enum power_supply_property, union power_supply_propval *);
	int (*set_property)(struct power_supply *, enum power_supply_property, const union power_supply_propval *);
	int (*property_is_writeable)(struct power_supply *, enum power_supply_property);
	int (*init)(struct power_supply *);
};
struct power_supply_config { void *drv_data; struct fwnode_handle *fwnode; };
struct power_supply { void *drvdata; const struct power_supply_desc *desc; };
struct power_supply_battery_info {
	int constant_charge_voltage_max_uv, voltage_max_design_uv, constant_charge_current_max_ua;
};
static struct power_supply charger_psy, gauge_psy;
static struct power_supply_battery_info battery = { 4200000, 4400000, 1000000 };
static bool gauge_gone, gauge_fails, no_current;
static void (*on_gauge)(void);	/* something that happens during a check */
static int gauge_uv = 4050000, gauge_decic = 280, gauge_ua = 250000;

static void *power_supply_get_drvdata(struct power_supply *p) { return p->drvdata; }
static void power_supply_changed(struct power_supply *p) { (void)p; }
static int power_supply_get_battery_info(struct power_supply *p, struct power_supply_battery_info **i)
{ (void)p; *i = &battery; return 0; }
static void power_supply_put_battery_info(struct power_supply *p, struct power_supply_battery_info *i) { (void)p; (void)i; }
static bool power_supply_battery_info_has_prop(struct power_supply_battery_info *i, enum power_supply_property p)
{ (void)i; (void)p; return true; }
static struct power_supply *devm_power_supply_register(struct device *d, const struct power_supply_desc *desc,
						       const struct power_supply_config *cfg)
{
	int rc;

	(void)d;
	charger_psy.drvdata = cfg->drv_data;
	charger_psy.desc = desc;
	rc = desc->init(&charger_psy);
	return rc ? (struct power_supply *)(intptr_t)rc : &charger_psy;
}
static struct power_supply *power_supply_get_by_name(const char *n)
{ assert(!strcmp(n, "qcom-qg")); return gauge_gone ? NULL : &gauge_psy; }
static void power_supply_put(struct power_supply *p) { (void)p; }
static int power_supply_get_property(struct power_supply *p, enum power_supply_property prop,
				     union power_supply_propval *v)
{
	assert(p == &gauge_psy);
	if (on_gauge)
		on_gauge();
	if (gauge_fails || (no_current && prop == POWER_SUPPLY_PROP_CURRENT_NOW))
		return -EIO;
	v->intval = prop == POWER_SUPPLY_PROP_TEMP ? gauge_decic :
		    prop == POWER_SUPPLY_PROP_CURRENT_NOW ? gauge_ua : gauge_uv;
	return 0;
}

/* --- sysfs and the driver object ----------------------------------------------- */

struct attribute { const char *name; };
struct device_attribute {
	ssize_t (*show)(struct device *, struct device_attribute *, char *);
	ssize_t (*store)(struct device *, struct device_attribute *, const char *, size_t);
	struct attribute attr;
};
struct attribute_group { struct attribute **attrs; };
#define DEVICE_ATTR_RW(n) struct device_attribute dev_attr_##n = { n##_show, n##_store, { #n } }
static int devm_device_add_group(struct device *d, const struct attribute_group *g) { (void)d; (void)g; return 0; }
static int sysfs_emit_at(char *b, int at, const char *fmt, ...)
{
	va_list ap;
	int n;

	va_start(ap, fmt);
	n = vsnprintf(b + at, 4096 - (size_t)at, fmt, ap);
	va_end(ap);
	return n;
}
#define sysfs_emit(b, ...) sysfs_emit_at(b, 0, __VA_ARGS__)
#define scnprintf(b, n, ...) snprintf(b, n, __VA_ARGS__)
static int kstrtouint(const char *s, unsigned int base, unsigned int *r)
{
	char *end;
	unsigned long v = strtoul(s, &end, (int)base);

	if (end == s || (*end && strcmp(end, "\n")) || *s == '-')
		return -EINVAL;
	if (v > UINT_MAX)
		return -ERANGE;
	*r = (unsigned int)v;
	return 0;
}
static int kstrtobool(const char *s, bool *r)
{
	if (*s != '0' && *s != '1')
		return -EINVAL;
	*r = *s == '1';
	return 0;
}

struct dev_pm_ops { int (*suspend)(struct device *); int (*resume)(struct device *); };
#define DEFINE_SIMPLE_DEV_PM_OPS(n, s, r) const struct dev_pm_ops n = { s, r }
struct of_device_id { const char *compatible; const void *data; };
struct platform_driver {
	int (*probe)(struct platform_device *);
	void (*remove)(struct platform_device *);
	void (*shutdown)(struct platform_device *);
	struct { const char *name; const struct of_device_id *of_match_table; const struct dev_pm_ops *pm; } driver;
};
#define module_platform_driver(d) static struct platform_driver *const stub_driver = &d

#endif
