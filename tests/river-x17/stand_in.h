/* SPDX-License-Identifier: MIT */
/*
 * Stand-in for the kernel, the amplifier and its firmware, for test_driver.py: the real functions of cs35l41.c are compiled
 * against it on the PC. Every bus access is printed. "HEARD" is printed when the made-up speaker would get anything that the
 * protection firmware has not let through.
 */
#include <stdarg.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef uint32_t u32, __be32;
typedef uint8_t u8;
typedef int irqreturn_t;
#define U32_MAX 0xffffffffu
#define EIO 5
#define ENOENT 2
#define EPERM 1
#define EBUSY 16
#define EINVAL 22
#define ENOMSG 42
#define ETIMEDOUT 110
#define IRQ_NONE 0
#define IRQ_HANDLED 1
#define BIT(n) (1u << (n))
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define container_of(p, t, m) ((t *)((char *)(p) - offsetof(t, m)))
#define be32_to_cpu(x) __builtin_bswap32(x)
#define cpu_to_be32(x) __builtin_bswap32(x)
#define __func__ "f"

static const char *fault = "";			/* what goes wrong in this run */
#define IS(x) (!strcmp(fault, x))
static void out(const char *k, const char *f, ...) { va_list a; va_start(a, f); printf("%s ", k); vprintf(f, a); va_end(a); }
#define dev_err(d, ...) out("ERR", __VA_ARGS__)
#define dev_warn(d, ...) out("WARN", __VA_ARGS__)
#define dev_info(d, ...) out("INFO", __VA_ARGS__)
#define dev_crit_ratelimited(d, ...) out("CRIT", __VA_ARGS__)
#define dev_dbg(d, ...) do { } while (0)

struct device { int x; };
struct reg_sequence { unsigned int reg, def, delay_us; };
struct regmap { int x; };
struct list_head { bool full; };
static bool list_empty(struct list_head *l) { return !l->full; }

/* --- the amplifier ------------------------------------------------------------------------------ */
#define NREG 400
static struct { unsigned int reg, val; } file[NREG];
static int nreg;
static unsigned int *at(unsigned int reg)
{
	int i;

	for (i = 0; i < nreg; i++)
		if (file[i].reg == reg)
			return &file[i].val;
	if (nreg == NREG)
		abort();
	file[nreg].reg = reg;
	return &file[nreg++].val;
}
static struct { bool loaded, core, awake, dead, hears; unsigned int beat, cmd, later; } fw;

static void heard(void)
{
	bool on = (*at(0x2014) & 1) && (*at(0x2018) & 1) && !(*at(0x2024) & 0x10);

	if (on && *at(0x4c00) != 0x08 && (!fw.core || !fw.awake || fw.dead))
		printf("HEARD\n");
}
static int chip_write(unsigned int reg, unsigned int val)
{
	if (IS("bus gone") && fw.awake)
		return -EIO;
	if (reg == 0x2024 && (IS("no mute") || (IS("no mute in a crash") && fw.dead)))
		return 0;			/* the write is lost */
	if ((reg & ~0x80c) == 0x10010) {	/* interrupt status: a written 1 clears */
		*at(reg) &= ~val;
		return 0;
	}
	if (reg == 0x2014 && (val & 1) != (*at(0x2014) & 1) && !IS("no power up"))
		*at(0x10010) |= val & 1 ? 0x01000000 : 0x00800000;	/* PUP/PDN done */
	*at(reg) = val;
	if (reg == 0x13020 && fw.core && !fw.dead && !(*at(0x10914) & BIT(20))) {
		fw.cmd = val;
		fw.later = IS("slow answer") ? 4 : 1;
	}
	heard();
	return 0;
}
static void firmware_runs(void)			/* one millisecond */
{
	if (fw.core && !fw.dead && fw.awake && !IS("heartbeat stops"))
		fw.beat += 48;
	if (!fw.later || --fw.later)
		return;
	if ((IS("no RESUME") && fw.cmd == 2) || (IS("no PAUSE") && fw.cmd == 1))
		return;
	if (IS("RESUME error") && fw.cmd == 2) {
		*at(0x13004) = 0xffffff;
	} else {
		fw.awake = fw.cmd == 2;
		*at(0x13004) = fw.awake ? 0 : 1;
	}
	*at(0x10014) |= BIT(21);
}
static void usleep_range(int a, int b) { int i; for (i = 0; i < a / 1000; i++) firmware_runs(); }

static int regmap_read(struct regmap *m, unsigned int reg, unsigned int *val)
{
	if (IS("bus gone") && fw.awake) { printf("r %x fails\n", reg); return -EIO; }
	*val = *at(reg);
	printf("r %x=%x\n", reg, *val);
	return 0;
}
static int regmap_read_bypassed(struct regmap *m, unsigned int reg, unsigned int *val) { return regmap_read(m, reg, val); }
static int regmap_write(struct regmap *m, unsigned int reg, unsigned int val) { printf("w %x=%x\n", reg, val); return chip_write(reg, val); }
static int regmap_update_bits(struct regmap *m, unsigned int reg, unsigned int mask, unsigned int val)
{
	unsigned int now = *at(reg), want = (now & ~mask) | (val & mask);

	return want == now ? 0 : regmap_write(m, reg, want);
}
static int regmap_multi_reg_write(struct regmap *m, const struct reg_sequence *s, int n) { while (n--) { regmap_write(m, s->reg, s->def); s++; } return 0; }
#define regmap_multi_reg_write_bypassed regmap_multi_reg_write
#define regmap_read_poll_timeout(map, reg, val, cond, sleep, timeout) ({ int _t = (timeout) / 1000; \
	do { *&(val) = *at(reg); if (cond) break; usleep_range(1000, 1000); } while (_t--); printf("poll %x %s\n", reg, (cond) ? "ok" : "timeout"); (cond) ? 0 : -ETIMEDOUT; })
static void regcache_cache_only(struct regmap *m, bool on) { printf("cache only %d\n", on); }
static void regcache_mark_dirty(struct regmap *m) { printf("cache dirty\n"); }
static int regcache_sync(struct regmap *m) { printf("cache sync\n"); return 0; }

/* --- locks, work, power management ---------------------------------------------------------------- */
struct mutex { int held; };
static void mutex_init(struct mutex *m) { m->held = 0; }
static void mutex_lock(struct mutex *m) { if (m->held++) { printf("DEADLOCK\n"); exit(9); } }
static void mutex_unlock(struct mutex *m) { m->held--; }
struct work_struct { void (*f)(struct work_struct *); };
struct delayed_work { struct work_struct work; };
#define to_delayed_work(w) container_of(w, struct delayed_work, work)
#define INIT_DELAYED_WORK(w, fn) ((w)->work.f = (fn))
#define msecs_to_jiffies(x) (x)
static int system_freezable_wq;
static struct delayed_work *queued;
static void queue_delayed_work(int q, struct delayed_work *w, int ms) { queued = w; }
static void cancel_delayed_work_sync(struct delayed_work *w) { queued = NULL; }
static void flush_work(struct work_struct *w) { }
static int pm_runtime_resume_and_get(struct device *d) { return 0; }
static void pm_runtime_put_autosuspend(struct device *d) { }

/* --- ASoC and the DSP loader -------------------------------------------------------------------------- */
#define SND_SOC_DAPM_PRE_PMU 0x1
#define SND_SOC_DAPM_POST_PMU 0x2
#define SND_SOC_DAPM_PRE_PMD 0x4
#define SND_SOC_DAPM_POST_PMD 0x8
#define SND_SOC_DAPM_PRE_REG 0x10
#define SND_SOC_DAPM_POST_REG 0x20
#define WMFW_ADSP2_XM 5
struct snd_kcontrol;
struct snd_soc_component { void *data; };
struct snd_soc_dapm_context { struct snd_soc_component *component; };
struct snd_soc_dapm_widget { struct snd_soc_dapm_context *dapm; int shift; };
static struct snd_soc_component *snd_soc_dapm_to_component(struct snd_soc_dapm_context *d) { return d->component; }
static void *snd_soc_component_get_drvdata(struct snd_soc_component *c) { return c->data; }
struct cs_dsp_alg_region { unsigned int ver; };
struct cs_dsp { bool booted, running; unsigned int fw_id, fw_id_version; struct list_head ctl_list; struct mutex pwr_lock; };
struct wm_adsp { struct cs_dsp cs_dsp; bool preloaded, bin_mandatory; struct work_struct boot_work; int (*pre_run)(struct wm_adsp *); const char *system_name; };
static struct cs_dsp_alg_region alg = { 0x110001 };
static struct cs_dsp_alg_region *cs_dsp_find_alg_region(struct cs_dsp *d, int type, unsigned int id)
{
	if (!d->pwr_lock.held)
		printf("NOT LOCKED\n");
	return type == WMFW_ADSP2_XM && id == 0xcd && !IS("no algorithm") ? &alg : NULL;
}
static void load(struct wm_adsp *d)		/* "SPK DSP1 Preload Switch" on */
{
	if (d->bin_mandatory && IS("no .bin")) { printf("load refused: no .bin\n"); return; }
	d->cs_dsp.fw_id = IS("other firmware") ? 0x400dc : 0x400a4;
	d->cs_dsp.fw_id_version = IS("other version") ? 0x200 : 0x100;
	alg.ver = IS("other algorithm") ? 0x120000 : 0x110001;
	d->cs_dsp.booted = d->preloaded = d->cs_dsp.ctl_list.full = true;
	printf("loaded\n");
}
static int wm_adsp_event(struct snd_soc_dapm_widget *w, struct snd_kcontrol *k, int event)
{
	struct wm_adsp *d = snd_soc_component_get_drvdata(w->dapm->component);
	int ret = 0;

	if (event == SND_SOC_DAPM_POST_PMU) {
		if (!d->cs_dsp.booted) { printf("core: nothing loaded\n"); return -EIO; }
		mutex_lock(&d->cs_dsp.pwr_lock);
		if (d->pre_run)
			ret = d->pre_run(d);
		mutex_unlock(&d->cs_dsp.pwr_lock);
		if (ret) { printf("core refused\n"); return ret; }
		printf("core starts\n");
		d->cs_dsp.running = fw.core = true;
		fw.dead = IS("core hangs");
		*at(0x13004) = 1;
	} else {
		printf("core stops\n");
		d->cs_dsp.running = fw.core = fw.awake = false;
	}
	return 0;
}
static int wm_adsp_early_event(struct snd_soc_dapm_widget *w, struct snd_kcontrol *k, int event)
{
	struct wm_adsp *d = snd_soc_component_get_drvdata(w->dapm->component);

	printf(event == SND_SOC_DAPM_PRE_PMU ? "load asked\n" : "power down\n");
	if (event == SND_SOC_DAPM_PRE_PMD)
		d->cs_dsp.booted = false;
	return 0;
}
static void wm_adsp_stop(struct wm_adsp *d) { printf("core stops\n"); d->cs_dsp.running = fw.core = fw.awake = false; }
static void wm_adsp_power_down(struct wm_adsp *d) { printf("power down\n"); d->cs_dsp.booted = false; }
static void wm_adsp2_remove(struct wm_adsp *d) { printf("controls forgotten\n"); d->cs_dsp.ctl_list.full = false; }
static int wm_adsp2_component_remove(struct wm_adsp *d, struct snd_soc_component *c) { return 0; }
static void wm_adsp_hibernate(struct wm_adsp *d, bool on) { printf("HIBERNATE %d\n", on); }
static int wm_adsp_read_ctl(struct wm_adsp *d, const char *name, int type, unsigned int id, void *buf, size_t len)
{
	u32 val = strcmp(name, "HALO_HEARTBEAT") ? (fw.dead ? 1 : 2) : fw.beat;

	mutex_lock(&d->cs_dsp.pwr_lock);
	mutex_unlock(&d->cs_dsp.pwr_lock);
	if (type != WMFW_ADSP2_XM || id != 0x400a4 || len != 4 || (IS("bus gone") && fw.awake))
		return -EIO;
	if (!d->cs_dsp.running)
		return -EPERM;
	*(u32 *)buf = cpu_to_be32(val);
	printf("ctl %s\n", name);
	return 0;
}
static irqreturn_t wm_halo_bus_error(int irq, void *data) { struct wm_adsp *d = data; mutex_lock(&d->cs_dsp.pwr_lock); mutex_unlock(&d->cs_dsp.pwr_lock); printf("bus error report\n"); return IRQ_HANDLED; }
static irqreturn_t wm_halo_wdt_expire(int irq, void *data) { struct wm_adsp *d = data; mutex_lock(&d->cs_dsp.pwr_lock); mutex_unlock(&d->cs_dsp.pwr_lock); printf("watchdog report\n"); return IRQ_HANDLED; }

/* What the real <sound/cs35l41.h> wants from its includes */
struct gpio_desc;
struct regmap_config;
struct snd_soc_codec;
struct regulator_bulk_data { int x; };
