#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Run the cutoff diagnostic against a simulated charger: order, writes, every stop, the way back."""
from pathlib import Path
import subprocess
import tempfile

source = Path(__file__).with_name("river_pmi632_wdog_cutoff.c").read_text()
body = source[source.index("/* --- host test starts here --- */"):
              source.index("/* --- host test ends here --- */")]

mocks = r"""
#include <assert.h>
#include <errno.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
#define BIT(n) (1u << (n))
#define min(a, b) ((a) < (b) ? (a) : (b))
#define container_of(p, type, member) ((type *)((char *)(p) - offsetof(type, member)))
static long long clock_ms = 100000;

/* Two logs, as on the phone: K the kernel log, T the trace instance. */
static char logbuf[400000];
static int loglen;
static void vout(char kind, const char *f, va_list a)
{
    static long long last; static int us;       /* order within one millisecond */
    us = last == clock_ms ? us + 1 : 0; last = clock_ms;
    loglen += sprintf(logbuf + loglen, "%c %lld.%03d ", kind, clock_ms, us);
    loglen += vsnprintf(logbuf + loglen, sizeof(logbuf) - loglen, f, a);
    assert(loglen < (int)sizeof(logbuf) - 100);
}
static int klog(const char *f, ...) { va_list a; va_start(a, f); vout('K', f, a); va_end(a); return 0; }
static int trace(const char *f, ...) { va_list a; va_start(a, f); vout('T', f, a); va_end(a); return 0; }
static bool said_off(void) { return strstr(logbuf, "charging off verified"); }
#define pr_info klog
#define pr_err klog
#define scnprintf snprintf
#define _THIS_IP_ 0ul
struct trace_array { int unused; };
static struct trace_array instance;
static int trace_array_printk(struct trace_array *t, unsigned long ip, const char *f, ...)
{
    va_list a; char text[200];
    if (!t) return -ENOENT;
    va_start(a, f); vsnprintf(text, sizeof(text), f, a); va_end(a);
    return trace("0xffff80007a3c1234: %s", text);      /* the module's symbol is gone by then */
}
struct regmap { int unused; };
struct device_node { int unused; };
typedef struct { int v; } atomic_t;
#define atomic_read(a) ((a)->v)
#define atomic_set(a, x) ((a)->v = (x))
#define atomic_read_acquire(a) ((a)->v)
#define atomic_inc_return_release(a) (++(a)->v)
static int atomic_xchg(atomic_t *a, int v) { int old = a->v; a->v = v; return old; }
typedef long long ktime_t;
#define ktime_get_boottime() (clock_ms)
#define ktime_sub(a, b) ((a) - (b))
#define ktime_to_ms(a) (a)
#define ms_to_ktime(a) (a)
typedef int irqreturn_t;
#define IRQ_HANDLED 1
#define IRQ_TYPE_EDGE_RISING 1
#define CLOCK_BOOTTIME 7
#define HRTIMER_MODE_REL 1
enum hrtimer_restart { HRTIMER_NORESTART, HRTIMER_RESTART };
#define NOTIFY_DONE 0

static unsigned int reg[0x2000];

struct hrtimer { enum hrtimer_restart (*fn)(struct hrtimer *); long long due; };
static struct hrtimer *timer;
static void hrtimer_setup(struct hrtimer *t, enum hrtimer_restart (*fn)(struct hrtimer *), int clk, int mode)
{ (void)clk; (void)mode; t->fn = fn; t->due = 0; }
static void hrtimer_start(struct hrtimer *t, ktime_t in, int mode)
{ (void)mode; assert(t->fn && !reg[0x1042]); t->due = clock_ms + in; timer = t; }
static void hrtimer_forward_now(struct hrtimer *t, ktime_t in) { t->due = clock_ms + in; }
static int hrtimer_cancel(struct hrtimer *t) { t->due = 0; timer = 0; return 0; }
struct notifier_block { int (*notifier_call)(struct notifier_block *, unsigned long, void *); };
static struct notifier_block *panic_notifier_list, *reboot_chain;
static int atomic_notifier_chain_register(struct notifier_block **l, struct notifier_block *n) { *l = n; return 0; }
static int atomic_notifier_chain_unregister(struct notifier_block **l, struct notifier_block *n)
{ assert(*l == n); *l = 0; return 0; }
static int register_reboot_notifier(struct notifier_block *n) { reboot_chain = n; return 0; }
static int unregister_reboot_notifier(struct notifier_block *n) { assert(reboot_chain == n); reboot_chain = 0; return 0; }

static irqreturn_t (*handler)(int, void *);
static void *handler_data;
static struct device_node charger;
static struct device_node *of_get_compatible_child(struct device_node *p, const char *c)
{ (void)p; assert(!strcmp(c, "qcom,pmi632-charger")); return &charger; }
static int of_irq_get_byname(struct device_node *n, const char *c)
{ assert(n == &charger && !strcmp(c, "wdog-bark")); return 19; }
static void of_node_put(struct device_node *n) { (void)n; }
static int irq_get_trigger_type(int irq) { (void)irq; return IRQ_TYPE_EDGE_RISING; }
static int request_irq(int irq, irqreturn_t (*h)(int, void *), int fl, const char *n, void *d)
{ (void)fl; (void)n; assert(irq == 19 && !handler); handler = h; handler_data = d; reg[0x1615] |= 2; return 0; }
static void free_irq(int irq, void *d)
{ assert(irq == 19 && d == handler_data && !reg[0x1651]); handler = 0; reg[0x1615] &= ~2u; }

/* The simulated chip. Times count from arming; 0 means never. */
static long long armed_at, enabled_at, disabled_at, bark_at, change_at;
static int bite_ms, fail_read_reg, fail_read_from, fault_reg, fault_value, fault_ms, signal_ms, panic_ms, hang_ms;
static int fail_write_reg, fail_write_value, fail_writes, writes, charge_on_writes;
static int set_uv, set_decic, hot_ms, late_uv, late_ua, late_ms;     /* a gauge reading from late_ms on */
/* A dip at the start, as on 2026-12-20: the gauge reads dip_ua from dip_from to dip_to ms after
   charge enable (the chip re-running its input current detection, inferred). */
static int dip_ua, dip_from, dip_to;
/* An input restart as on the second try (5.05 s): from restart_ms after arming the chip reads
   pause, input limit 0, soft start not done, AICL done cleared. */
static int restart_ms;
static bool bitten, no_bark, no_current, bite_mark, aicl_restart;   /* aicl_restart: 0x1380 = 54 restarts the input */
static int old_ua, real_ua;
static long long since(void) { return armed_at ? clock_ms - armed_at : 0; }
static int gauge_ua(void) { return clock_ms - change_at >= 1100 ? real_ua : old_ua; }
static void settle(void)
{
    int ua = reg[0x1042] == 1 && !bitten && !no_current ? 355000 : 0;
    if (ua != real_ua) { old_ua = gauge_ua(); real_ua = ua; change_at = clock_ms; }
}
static void sampler(void)
{
    static int n;
    int usb = reg[0x1310] & 0x10 ? 4900000 : 100000;
    if (clock_ms % 250) return;
    trace("tracing_mark_write: river_cutoff_sample current_ua=%d usb_uv=%d\n", gauge_ua(), usb);
    if (++n % 4 == 0)
        klog("river-cutoff-battery i=%d v=%d temp=250 usb=%d usb_i=24783 panel=4/160\n", gauge_ua(),
             real_ua ? 4100000 : 4000000, usb);
}
static void advance(int ms)
{
    for (; ms > 0; ms -= 50) {
        clock_ms += 50;
        /* 0x160c reads 01 while the timer counts and 00 from the bark (measured on river); the
           bite restarts the count, so with bite_mark it reads 01 again (8.3 s after the bark). */
        if (bark_at && clock_ms >= bark_at) { bark_at = 0; reg[0x160c] = 0; assert(handler); handler(19, handler_data); }
        if (bite_ms && armed_at && reg[0x1651] && since() >= bite_ms) {
            bitten = true;
            if (bite_mark) { reg[0x1006] = 0x47; reg[0x160c] = 1; }
        }
        if (fault_reg && armed_at && since() >= fault_ms) { reg[fault_reg] = fault_value; fault_reg = 0; }
        if (restart_ms && armed_at && since() >= restart_ms) {
            restart_ms = 0; reg[0x1006] = 0x46; reg[0x1107] = 0; reg[0x110b] = 0x13; reg[0x1610] = 0;
        }
        if (panic_ms && armed_at && since() >= panic_ms) {
            panic_ms = 0; assert(panic_notifier_list && reboot_chain);
            panic_notifier_list->notifier_call(panic_notifier_list, 0, 0);
        }
        if (timer && timer->due && clock_ms >= timer->due) {
            timer->due = 0;
            bool again = timer->fn(timer) == HRTIMER_RESTART;
            assert(again == !!timer->due);
        }
        settle();
        sampler();
    }
}
#define msleep(ms) advance(ms)
static int msleep_interruptible(unsigned int ms)
{ assert(ms == 250); advance(ms); return signal_ms && since() >= signal_ms; }

static int regmap_read(struct regmap *m, unsigned int a, unsigned int *v)
{
    (void)m;
    assert(a >= 0x1000 && a < 0x1700);
    if (((int)a == fail_read_reg || fail_read_reg < 0) && since() >= fail_read_from) return -EIO;
    *v = reg[a];
    return 0;
}
/* Only these registers with these whole constants. There is no regmap_update_bits here on
   purpose: it reads first, so it could not restore while reads fail. 0x1061 only 300 mA or the
   handover 1 A, and 1 A only with charging off. */
static int current_writes, current_back_writes;
static int regmap_write(struct regmap *m, unsigned int a, unsigned int v)
{
    (void)m;
    assert((a == 0x1042 && v <= 1) || (a == 0x1651 && (v == 0 || v == 0x42)) ||
           (a == 0x1653 && (v == 0x83 || v == 0x8f)) || (a == 0x1616 && v == 2) ||
           (a == 0x1061 && (v == 0x06 || v == 0x14)) || (a == 0x1380 && (v == 0x54 || v == 0xc8)) ||
           (a == 0x1362 && (v == 0x08 || v == 0x0c)));
    writes++;
    if ((a == 0x1380 && v == 0x54) || (a == 0x1362 && v == 0x08))   /* run B, before anything is armed */
        assert(!reg[0x1042] && !reg[0x1651] && reg[0x1653] == 0x8f && reg[0x1061] == 0x14);
    if (a == 0x1061) {
        if (v == 0x06) {   /* the lower current before anything is armed */
            assert(!reg[0x1042] && !reg[0x1651] && reg[0x1653] == 0x8f && !current_writes++);
        } else {           /* back to 1 A only after a readback of charging off */
            assert(!reg[0x1042] && !reg[0x1651] && reg[0x1653] == 0x8f && said_off());
            current_back_writes++;
        }
    }
    if (a == 0x1042)
        trace("river_cutoff_update: (regmap_write+0x0/0x80) reg=0x1042 mask=0x1 val=0x%x\n", v);
    if ((int)a == fail_write_reg && (int)v == fail_write_value && fail_writes) { fail_writes--; return -EIO; }
    reg[a] = v;
    if (a == 0x1380 && v == 0x54 && aicl_restart) { reg[0x1107] = 0; reg[0x110b] = 0x13; }
    if (a == 0x1616) reg[0x1615] &= ~v;
    if (a == 0x1042) {
        trace("regmap_reg_write: 0-02 reg=1042 val=%x\n", v);
        if (v) {        /* charging only with the timer armed and every stop in place */
            assert(reg[0x1651] == 0x42 && reg[0x1653] == 0x83 && reg[0x1061] == 0x06 && handler && timer &&
                   timer->due && panic_notifier_list && reboot_chain);
            reg[0x1006] = 0x43; enabled_at = clock_ms; charge_on_writes++;
        } else if (enabled_at && !disabled_at) {
            disabled_at = clock_ms; reg[0x1006] = 0x47;
        }
        settle();
    }
    if (a == 0x1651 && v) {
        assert(reg[0x1653] == 0x83 && handler);
        armed_at = clock_ms; bark_at = no_bark ? 0 : clock_ms + 16400;
    } else if (a == 0x1651) {
        bark_at = 0;
    }
    return 0;
}

struct power_supply { int unused; };
union power_supply_propval { int intval; };
enum power_supply_property { POWER_SUPPLY_PROP_VOLTAGE_NOW, POWER_SUPPLY_PROP_CURRENT_NOW, POWER_SUPPLY_PROP_TEMP };
static int power_supply_get_property(struct power_supply *p, enum power_supply_property prop,
                                     union power_supply_propval *val)
{
    (void)p;
    if (hang_ms && armed_at && since() >= hang_ms) { hang_ms = 0; advance(60000); }
    bool late = late_ms && armed_at && since() >= late_ms;
    if (late && late_uv && prop == POWER_SUPPLY_PROP_VOLTAGE_NOW) val->intval = late_uv;
    else if (late && late_ua && prop == POWER_SUPPLY_PROP_CURRENT_NOW) val->intval = late_ua;
    else if (dip_ua && enabled_at && clock_ms - enabled_at >= dip_from && clock_ms - enabled_at < dip_to &&
             prop == POWER_SUPPLY_PROP_CURRENT_NOW) val->intval = dip_ua;
    else if (prop == POWER_SUPPLY_PROP_VOLTAGE_NOW) val->intval = set_uv ? set_uv : gauge_ua() ? 4100000 : 4000000;
    else if (prop == POWER_SUPPLY_PROP_CURRENT_NOW) val->intval = gauge_ua();
    else val->intval = hot_ms && armed_at && since() >= hot_ms ? 340 : set_decic;
    return 0;
}
"""

checks = r"""
static struct regmap map;
static struct power_supply gauge;
static struct river_cutoff c;
static void chip(void)
{
    static const int v[][2] = { {0x1653, 0x8f}, {0x1310, 0x10}, {0x1610, 8}, {0x1611, 0xff}, {0x1612, 0xff},
        {0x1613, 0xdc}, {0x1006, 0x47}, {0x1007, 8}, {0x1070, 0x3c}, {0x1061, 0x14}, {0x1370, 0x0a},
        {0x1107, 0x0a}, {0x110b, 0x95}, {0x1380, 0xc8}, {0x1362, 0x0c}, {0x160c, 1}, {0x1110, 0x80} };
    memset(reg, 0, sizeof(reg));
    for (unsigned i = 0; i < sizeof(v) / sizeof(*v); i++) reg[v[i][0]] = v[i][1];
    memset(&c, 0, sizeof(c)); c.map = &map; c.trace = &instance; c.gauge = &gauge;
    clock_ms = 100000; armed_at = enabled_at = disabled_at = bark_at = 0; change_at = -9999;
    bite_ms = fail_read_reg = fail_read_from = fault_reg = signal_ms = panic_ms = hang_ms = hot_ms = 0;
    fail_write_reg = fail_writes = writes = charge_on_writes = current_writes = current_back_writes = restart_ms = 0;
    set_uv = late_uv = late_ua = late_ms = 0; set_decic = 250; dip_ua = dip_from = dip_to = 0;
    bitten = no_bark = no_current = bite_mark = aicl_restart = false; old_ua = real_ua = 0;
    handler = 0; timer = 0; panic_notifier_list = reboot_chain = 0;
    loglen = 0; logbuf[0] = 0;
}
static bool said(const char *s) { return strstr(logbuf, s); }
/* The watch loop's sample at ms after arming shows this register value. */
static bool sampled(int ms, const char *value)
{
    char key[40], *at, *end;
    snprintf(key, sizeof(key), "river cutoff: sample %d t=%d ", ms / 250, ms);
    if (!(at = strstr(logbuf, key)) || !(end = strchr(at, '\n'))) return false;
    char *hit = strstr(at, value);
    return hit && hit < end;
}
/* Nothing of the run is left: registers, interrupt, timer and notifiers. */
static bool clean(void)
{ return !reg[0x1042] && !reg[0x1651] && reg[0x1653] == 0x8f && reg[0x1061] == 0x14 && !(reg[0x1615] & 2) &&
         reg[0x1380] == 0xc8 && reg[0x1362] == 0x0c &&
         !handler && !timer && !panic_notifier_list && !reboot_chain; }
static int run(bool start) { return river_cutoff_run(&c, 0, start); }
static long long on_ms(void) { return disabled_at - enabled_at; }
static int pulse(void) { return run(true); }

int main(int argc, char **argv)
{
    if (argc > 1) {                     /* print one run's logs for test_analyse.py */
        const char *s = argv[1];
        chip();
        if (strstr(s, "bite")) bite_ms = 24550;
        if (strstr(s, "mark")) bite_mark = true;
        if (strstr(s, "early")) bite_ms = 18000;
        if (strstr(s, "silent")) no_bark = true;
        if (strstr(s, "nocurrent")) no_current = true;
        if (strstr(s, "hang")) hang_ms = 20000;
        if (strstr(s, "stuck")) { fail_write_reg = 0x1042; fail_write_value = 0; fail_writes = 99; }
        if (strstr(s, "signal")) signal_ms = 20000;
        if (strstr(s, "dip")) { dip_ua = -202000; dip_from = 500; dip_to = 1500; }
        if (strstr(s, "restart")) restart_ms = 5050;
        trace("tracing_mark_write: river_cutoff_begin\n");
        advance(2000);
        if (strstr(s, "report")) run(false); else pulse();
        advance(3000);
        trace("tracing_mark_write: river_cutoff_end\n");
        fputs(logbuf, stdout);
        return 0;
    }

    /* default: reads only, whatever the chip says */
    chip(); assert(run(false) == 0 && !writes && said("read only, not armed") && said("kernel_report"));
    chip(); reg[0x1042] = 1; assert(run(false) == 0 && !writes && said("REFUSED charging is not off"));

    /* refused before any write */
    struct { int r, v; } bad[] = { {0x1042, 1}, {0x1042, 2}, {0x1006, 0x43}, {0x1006, 0x45}, {0x1651, 0x42},
        {0x1651, 0x80}, {0x1653, 0x83}, {0x1653, 0x0f}, {0x1310, 0}, {0x1340, 1}, {0x1618, 2}, {0x1610, 1},
        {0x1070, 0x3d}, {0x1061, 0x15}, {0x1061, 0x06}, {0x1370, 0x0b}, {0x1107, 0x0b}, {0x1007, 2}, {0x100d, 4},
        {0x1615, 2}, {0x1613, 0xfe}, {0x1380, 0x54}, {0x1362, 0x08}, {0x1107, 0x00}, {0x110b, 0x15} };
    for (unsigned i = 0; i < sizeof(bad) / sizeof(*bad); i++) {
        chip(); reg[bad[i].r] = bad[i].v;
        assert(run(true) == -EBUSY && !writes && !handler && said("REFUSED"));
    }
    int volts[] = { 3799999, 4100000, 4200000 }, temps[] = { 149, 351 };
    for (unsigned i = 0; i < 3; i++) { chip(); set_uv = volts[i]; assert(run(true) == -EBUSY && !writes); }
    for (unsigned i = 0; i < 2; i++) { chip(); set_decic = temps[i]; assert(run(true) == -EBUSY && !writes); }
    chip(); set_uv = 4000000; old_ua = real_ua = -60000; assert(run(true) == -EBUSY && !writes && said("not near zero"));

    /* no bite: the software stop ends the pulse when the window closes, 18 s after the bark */
    chip(); assert(pulse() == 0 && clean() && charge_on_writes == 1 && writes == 8);
    assert(current_writes == 1 && current_back_writes == 1 && sampled(250, "1061=06") && sampled(34250, "1061=06"));
    assert(strstr(logbuf, "set 1061=06") < strstr(logbuf, "set 1653=83"));
    assert(strstr(logbuf, "charging off verified") < strstr(logbuf, "set 1061=14"));
    assert(sampled(250, "110a=") && sampled(250, "1106=") && sampled(250, "1108="));
    assert(sampled(250, "1110=80") && sampled(250, "1362=0c") && sampled(250, "1380=c8") && !said("set 1380") && !said("set 1362"));

    assert(on_ms() >= 34400 && on_ms() < 35000 && said("finished rc=0 barks=1 backstop=0"));
    assert(strstr(logbuf, "kernel_software_stop") < strstr(logbuf, "mask=0x1 val=0x0"));
    assert(strstr(logbuf, "mask=0x1 val=0x0") < strstr(logbuf, "kernel_verified_off"));

    /* run B: Motorola's input settings first, each read back, and back to handover at the end */
    chip(); c.motorola_input = true; assert(pulse() == 0 && clean() && charge_on_writes == 1 && writes == 12);
    assert(sampled(250, "1380=54") && sampled(250, "1362=08") && sampled(34250, "1380=54"));
    assert(strstr(logbuf, "set 1362=08") < strstr(logbuf, "set 1380=54"));
    assert(strstr(logbuf, "set 1380=54") < strstr(logbuf, "set 1061=06"));
    assert(strstr(logbuf, "charging off verified") < strstr(logbuf, "set 1380=c8"));
    assert(strstr(logbuf, "set 1380=c8") < strstr(logbuf, "set 1362=0c") && said("restored"));
    /* the input restarts after 0x1380 = 54: nothing is armed, both go back */
    chip(); c.motorola_input = true; aicl_restart = true;
    assert(pulse() == -EBUSY && clean() && !charge_on_writes && !said("set 1061=06"));
    assert(said("ABORT the input restarted after the input settings") && strstr(logbuf, "settled 0 t=0"));
    /* a failed input write arms nothing and puts both back */
    chip(); c.motorola_input = true; fail_write_reg = 0x1380; fail_write_value = 0x54; fail_writes = 1;
    assert(pulse() == -EIO && clean() && !charge_on_writes && !said("set 1061=06"));
    chip(); c.motorola_input = true; fail_write_reg = 0x1362; fail_write_value = 0x08; fail_writes = 1;
    assert(pulse() == -EIO && clean() && !charge_on_writes && !said("set 1380=54"));
    /* the way back of the input settings fails: said so, charging still off */
    chip(); c.motorola_input = true; fail_write_reg = 0x1380; fail_write_value = 0xc8; fail_writes = 3;
    assert(pulse() == -EIO && said("COULD NOT VERIFY RESTORATION") && !reg[0x1042] && reg[0x1380] == 0x54);
    /* the input settings change during the pulse: a stop in both runs, also after the bark */
    int moved[][3] = { {0x1380, 0x54, 5000}, {0x1362, 0x08, 25000}, {0x1380, 0xc8, 5000} };
    for (unsigned i = 0; i < 3; i++) {
        chip(); c.motorola_input = i == 2; fault_reg = moved[i][0]; fault_value = moved[i][1]; fault_ms = moved[i][2];
        assert(pulse() == -EBUSY && said("the input settings changed"));
        assert(!reg[0x1042] && !reg[0x1651] && on_ms() <= moved[i][2] + 250);
    }

    /* bite: the current falls first, and the software stop still comes */
    chip(); bite_ms = 24550; assert(pulse() == 0 && clean() && bitten && on_ms() >= 34400 && said("software_stop"));
    chip(); bite_ms = 24550; bite_mark = true; assert(pulse() == 0 && clean());
    assert(sampled(16250, "160c=01") && sampled(16500, "160c=00") && sampled(24500, "160c=00"));
    assert(sampled(24750, "160c=01") && sampled(24750, "1006=47"));
    chip(); bite_ms = 24550; assert(pulse() == 0 && sampled(16500, "160c=00") && sampled(30000, "160c=00"));

    /* the watch loop hangs: the independent timer ends the pulse */
    chip(); hang_ms = 20000; assert(pulse() == -ECANCELED && clean() && on_ms() == 42000);
    assert(said("backstop=1") && said("ABORT stopped from outside"));
    /* the same, and the timer's first writes fail: it tries again by itself */
    chip(); hang_ms = 20000; fail_write_reg = 0x1042; fail_write_value = 0; fail_writes = 3;
    assert(pulse() == -ECANCELED && clean() && on_ms() == 42300 && said("backstop=1"));
    /* panic path */
    chip(); panic_ms = 9000; assert(pulse() == -ECANCELED && clean() && on_ms() <= 9000);

    /* stops within one loop: limits at any time, readings before the bark */
    struct { int r, v, ms; const char *why; } stops[] = {
        {0x1651, 0xc2, 7000, "AFP"}, {0x1651, 0xc2, 25000, "AFP"}, {0x1070, 0x50, 25000, "charge limit"},
        {0x1061, 0x28, 5000, "charge limit"}, {0x1061, 0x14, 5000, "charge limit"},
        {0x1061, 0x14, 25000, "charge limit"}, {0x1370, 0x3c, 25000, "charge limit"},
        {0x1107, 0x14, 5000, "charge limit"}, {0x1007, 0x0a, 25000, "over-voltage"},
        {0x1310, 0, 5000, "cable"}, {0x1042, 0, 5000, "charge enable changed"},
        {0x1653, 0x8f, 5000, "setting changed"}, {0x1651, 0, 5000, "setting changed"},
        {0x100d, 8, 5000, "fault bits"}, {0x1006, 0x45, 5000, "charger state"},
        {0x1006, 0x46, 5000, "charger state"} };
    for (unsigned i = 0; i < sizeof(stops) / sizeof(*stops); i++) {
        chip(); fault_reg = stops[i].r; fault_value = stops[i].v; fault_ms = stops[i].ms;
        assert(pulse() == -EBUSY && said(stops[i].why) && clean() && on_ms() <= stops[i].ms + 250);
        assert(!said("input restart"));
    }
    /* an input restart before the bark (the second try at 5.05 s): still a stop, with its cause named */
    chip(); restart_ms = 5050;
    assert(pulse() == -EBUSY && clean() && on_ms() <= 5300 && current_back_writes == 1);
    assert(said("ABORT the charger state is not a charging one: input restart (1107 00 or 110b bit 7 clear)\n"));
    assert(sampled(5250, "1006=46") && sampled(5250, "1107=00") && sampled(5250, "110b=13"));
    /* only one of the two signs is enough to name it */
    /* either sign already at the start: refused before any write (2026-12-21) */
    chip(); reg[0x1107] = 0; assert(pulse() == -EBUSY && !writes && said("REFUSED the input is restarting"));
    chip(); reg[0x110b] = 0x15; assert(pulse() == -EBUSY && !writes && said("REFUSED the input is restarting"));
    chip(); fault_reg = 0x1006; fault_value = 0x46; fault_ms = 4000;
    assert(pulse() == -EBUSY && said("ABORT the charger state is not a charging one\n") && clean());
    /* the same readings after the bark are data, not a stop */
    int later[][2] = { {0x1042, 0}, {0x1653, 0x8f}, {0x100d, 8}, {0x1006, 0x47} };
    for (unsigned i = 0; i < 4; i++) {
        chip(); fault_reg = later[i][0]; fault_value = later[i][1]; fault_ms = 24500;
        assert(pulse() == 0 && clean() && on_ms() >= 34400);
    }
    chip(); no_current = true; assert(pulse() == -EBUSY && clean() && said("no charge current") && on_ms() <= 8250);
    chip(); hot_ms = 6000; assert(pulse() == -EBUSY && clean() && said("battery temperature") && on_ms() <= 7250);
    for (int at = 5000; at <= 25000; at += 20000) {     /* also after the bark */
        chip(); late_ms = at; late_uv = 4200001; assert(pulse() == -EBUSY && clean() && on_ms() <= at + 250);
        chip(); late_ms = at; late_uv = 3399999; assert(pulse() == -EBUSY && clean() && said("ABORT battery voltage"));
        chip(); late_ms = at; late_ua = 700001; assert(pulse() == -EBUSY && clean() && on_ms() <= at + 250);
        /* 300 mA asked: above 450 mA the lower setting did not take */
        chip(); late_ms = at; late_ua = 450001;
        assert(pulse() == -EBUSY && clean() && said("ABORT charge current") && on_ms() <= at + 250);
    }
    chip(); late_ms = 5000; late_ua = 450000; assert(pulse() == 0 && clean());
    chip(); late_ms = 5000; late_ua = -150001; assert(pulse() == -EBUSY && clean() && said("ABORT battery current"));
    chip(); late_ms = 25000; late_ua = -200000; assert(pulse() == 0 && clean());

    /* the start allowance: a dip like the first try's within 3 s of charge enable goes on */
    chip(); dip_ua = -202000; dip_from = 500; dip_to = 1500;
    assert(pulse() == 0 && clean() && on_ms() >= 34400 && said("finished rc=0 barks=1 backstop=0"));
    assert(sampled(500, " ua=-202000 ") && sampled(1250, " ua=-202000 ") && sampled(1500, " ua=355000 "));
    assert(said("start allowance over at t=3000, ua=355000\n") && !said("ABORT"));
    chip(); dip_ua = -700000; dip_from = 250; dip_to = 2750; assert(pulse() == 0 && clean() && on_ms() >= 34400);
    /* deeper than 700 mA, also inside the allowance: the stop as before */
    chip(); dip_ua = -700001; dip_from = 500; dip_to = 1500;
    assert(pulse() == -EBUSY && clean() && said("ABORT battery current") && on_ms() <= 750);
    assert(!said("start allowance over"));
    /* after the allowance the 150 mA rule holds again */
    chip(); dip_ua = -200000; dip_from = 3000; dip_to = 4000;
    assert(pulse() == -EBUSY && clean() && said("ABORT battery current") && on_ms() <= 3250);
    chip(); dip_ua = -150001; dip_from = 3500; dip_to = 3800;
    assert(pulse() == -EBUSY && clean() && said("ABORT battery current") && on_ms() <= 3750);
    chip(); dip_ua = -150000; dip_from = 3000; dip_to = 8000; assert(pulse() == 0 && clean());
    /* a dip that lasts past the allowance: stopped at the first sample after it */
    chip(); dip_ua = -202000; dip_from = 500; dip_to = 3500;
    assert(pulse() == -EBUSY && clean() && said("ABORT battery current") && on_ms() <= 3250 && on_ms() >= 3000);
    assert(said("start allowance over at t=3000, ua=-202000\n"));
    /* the allowance changes no other stop inside it */
    chip(); dip_ua = -202000; dip_from = 0; dip_to = 3000; late_ms = 1000; late_ua = 700001;
    assert(pulse() == -EBUSY && clean() && said("ABORT charge current") && on_ms() <= 1250);
    chip(); dip_ua = -202000; dip_from = 0; dip_to = 3000; fault_reg = 0x1310; fault_value = 0; fault_ms = 1000;
    assert(pulse() == -EBUSY && clean() && said("cable") && on_ms() <= 1250);
    chip(); dip_ua = -202000; dip_from = 0; dip_to = 3000; late_ms = 1000; late_uv = 3399999;
    assert(pulse() == -EBUSY && clean() && said("ABORT battery voltage") && on_ms() <= 1250);
    chip(); no_bark = true; assert(pulse() == -ETIMEDOUT && clean() && on_ms() <= 22250);
    chip(); signal_ms = 3000; assert(pulse() == -EINTR && clean() && on_ms() <= 3250);
    chip(); fail_read_reg = 0x1107; fail_read_from = 9000;
    assert(pulse() == -EIO && clean() && on_ms() <= 9250);

    /* every read fails from now on: all writes of the way back still go out, unverified */
    chip(); fail_read_reg = -1; fail_read_from = 9000;
    assert(pulse() == -EIO && said("COULD NOT VERIFY CHARGING OFF") && said("COULD NOT VERIFY RESTORATION"));
    /* all but 0x1061, which goes back to 1 A only after a verified charging off */
    assert(!reg[0x1042] && !reg[0x1651] && reg[0x1653] == 0x8f && !(reg[0x1615] & 2) && !handler && !timer);
    assert(reg[0x1061] == 0x06 && !current_back_writes && on_ms() <= 9250);

    /* writes that fail: arming, enabling, and the stop itself */
    chip(); fail_write_reg = 0x1653; fail_write_value = 0x83; fail_writes = 1;
    assert(pulse() == -EIO && clean() && !charge_on_writes);
    chip(); fail_write_reg = 0x1651; fail_write_value = 0x42; fail_writes = 1;
    assert(pulse() == -EIO && clean() && !charge_on_writes);
    chip(); fail_write_reg = 0x1042; fail_write_value = 1; fail_writes = 1;
    assert(pulse() == -EIO && clean() && !charge_on_writes);
    chip(); fail_write_reg = 0x1061; fail_write_value = 0x06; fail_writes = 1;
    assert(pulse() == -EIO && clean() && !charge_on_writes && !reg[0x1651] && current_back_writes == 1);
    chip(); fail_write_reg = 0x1061; fail_write_value = 0x14; fail_writes = 2;
    assert(pulse() == 0 && clean() && said("restored") && current_back_writes == 3);
    chip(); fail_write_reg = 0x1061; fail_write_value = 0x14; fail_writes = 3;
    assert(pulse() == -EIO && said("COULD NOT VERIFY RESTORATION") && reg[0x1061] == 0x06);
    assert(!reg[0x1042] && !reg[0x1651] && reg[0x1653] == 0x8f);
    chip(); fail_write_reg = 0x1042; fail_write_value = 0; fail_writes = 5;
    assert(pulse() == 0 && clean() && said("charging off verified"));
    chip(); fail_write_reg = 0x1042; fail_write_value = 0; fail_writes = 99;
    assert(pulse() == -EIO && said("COULD NOT VERIFY CHARGING OFF") && !said("verified_off"));
    assert(!reg[0x1651] && reg[0x1653] == 0x8f && said("finished rc=-5"));
    /* charging off not verified: the charge current stays at the lower 300 mA */
    assert(reg[0x1061] == 0x06 && !current_back_writes && said("1061 not written back"));

    /* recovery: whole values without a read first, also with charging found on */
    chip(); reg[0x1042] = 1; reg[0x1651] = 0xc2; reg[0x1653] = 0x03; reg[0x1615] = 2; reg[0x1061] = 0x06; c.trace = 0;
    reg[0x1380] = 0x54; reg[0x1362] = 0x08;
    assert(river_cutoff_recover(&c) == 0 && clean() && current_back_writes == 1);
    /* reads fail, so charging off is not verified: everything else goes out, 0x1061 stays at 300 mA */
    chip(); reg[0x1042] = 1; reg[0x1651] = 0x42; reg[0x1653] = 0x83; reg[0x1615] = 2; reg[0x1061] = 0x06; fail_read_reg = -1;
    assert(river_cutoff_recover(&c) == -EIO && !reg[0x1042] && !reg[0x1651] && reg[0x1653] == 0x8f);
    assert(reg[0x1061] == 0x06 && !(reg[0x1615] & 2) && !current_back_writes);
    return 0;
}
"""


def build(directory):
    binary = Path(directory) / "cutoff-test"
    subprocess.run(["cc", "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-Wno-unused-parameter", "-Wno-sign-compare",
                    "-x", "c", "-", "-o", binary], input=mocks + body + checks, text=True, check=True)
    return binary


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as d:
        subprocess.run([build(d)], check=True)
    print("PASS: cutoff module: read-only default, refusals, order of writes, window end, independent timer, "
          "panic path, limits, 300 mA charge current and its way back, run B's input settings and their way back, "
          "input restart named, start allowance, "
          "read errors, failed writes, recovery")
