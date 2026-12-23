#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Run the charge-reset diagnostic against a simulated charger: writes, every stop, each reset."""
from pathlib import Path
import subprocess
import tempfile

source = Path(__file__).with_name("river_pmi632_charge_reset.c").read_text()
body = source[source.index("/* --- host test starts here --- */"):
              source.index("/* --- host test ends here --- */")]

mocks = r"""
#include <assert.h>
#include <errno.h>
#include <setjmp.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
#define BIT(n) (1u << (n))
#define container_of(p, type, member) ((type *)((char *)(p) - offsetof(type, member)))
static long long clock_ms = 100000;
static char logbuf[400000];
static int loglen;
static int klog(const char *f, ...)
{
    va_list a;
    loglen += sprintf(logbuf + loglen, "%lld ", clock_ms);
    va_start(a, f); loglen += vsnprintf(logbuf + loglen, sizeof(logbuf) - loglen, f, a); va_end(a);
    assert(loglen < (int)sizeof(logbuf) - 100);
    return 0;
}
#define pr_info klog
#define pr_err klog
#define scnprintf snprintf
struct regmap { int unused; };
typedef struct { int v; } atomic_t;
#define atomic_read(a) ((a)->v)
static int atomic_xchg(atomic_t *a, int v) { int old = a->v; a->v = v; return old; }
typedef long long ktime_t;
#define ktime_get_boottime() (clock_ms)
#define ktime_sub(a, b) ((a) - (b))
#define ktime_to_ms(a) (a)
#define ms_to_ktime(a) (a)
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

/* The end of the kernel: as in the kernel, a panic runs its notifiers, an emergency restart none. */
static jmp_buf gone;
static bool reset_fails;
static int panics, restarts;
static void panic(const char *f)
{
    klog("Kernel panic - not syncing: %s", f);
    assert(panic_notifier_list);
    panic_notifier_list->notifier_call(panic_notifier_list, 0, 0);
    panics++;
    longjmp(gone, 1);
}
static void emergency_restart(void)
{
    restarts++;
    if (!reset_fails) longjmp(gone, 2);
}

/* The simulated chip and gauge. Times count from charge enable. */
static long long on_at, off_at;
static int fault_reg, fault_value, fault_ms, fail_read_reg, fail_read_from, signal_ms, hang_ms, key_ms, orderly_ms;
static int fail_write_value, fail_writes, writes, on_writes, set_uv, set_decic, late_ms, late_uv, late_ua, late_decic;
static int charge_writes, fail_current_value, fail_current;
static bool no_current;
static long long since(void) { return on_at ? clock_ms - on_at : 0; }
static void advance(int ms)
{
    for (; ms > 0; ms -= 50) {
        clock_ms += 50;
        if (fault_reg && on_at && since() >= fault_ms) { reg[fault_reg] = fault_value; fault_reg = 0; }
        if (orderly_ms && on_at && since() >= orderly_ms) { orderly_ms = 0; reboot_chain->notifier_call(reboot_chain, 0, 0); }
        if (key_ms && on_at && since() >= key_ms) longjmp(gone, 3);
        if (timer && timer->due && clock_ms >= timer->due) {
            timer->due = 0;
            bool again = timer->fn(timer) == HRTIMER_RESTART;
            assert(again == !!timer->due);
        }
    }
}
#define msleep(ms) advance(ms)
static int msleep_interruptible(unsigned int ms)
{ assert(ms == 250); advance(ms); return signal_ms && since() >= signal_ms; }
static int regmap_read(struct regmap *m, unsigned int a, unsigned int *v)
{
    (void)m; assert(a >= 0x1000 && a < 0x1700);
    if (((int)a == fail_read_reg || fail_read_reg < 0) && since() >= fail_read_from) return -EIO;
    *v = reg[a];
    return 0;
}
static int regmap_write(struct regmap *m, unsigned int a, unsigned int v)
{
    (void)m; writes++;
    if (a == 0x1061) {      /* 300 mA only before charging, 1 A only with charging verified off */
        assert((v == 0x06 || v == 0x14) && !reg[0x1042]);
        charge_writes++;
        if ((int)v == fail_current_value && fail_current) { fail_current--; return -EIO; }
        reg[a] = v;
        return 0;
    }
    assert(a == 0x1042 && v <= 1);      /* the other register, whole constants */
    if ((int)v == fail_write_value && fail_writes) { fail_writes--; return -EIO; }
    if (v) {            /* charging only with every stop in place */
        assert(timer && timer->due && panic_notifier_list && reboot_chain && reg[0x1061] == 0x06);
        on_at = clock_ms; on_writes++;
    } else if (on_at && !off_at) {
        off_at = clock_ms;
    }
    reg[a] = v; reg[0x1006] = v ? 0x43 : 0x47;
    return 0;
}
struct power_supply { int unused; };
union power_supply_propval { int intval; };
enum power_supply_property { POWER_SUPPLY_PROP_VOLTAGE_NOW, POWER_SUPPLY_PROP_CURRENT_NOW, POWER_SUPPLY_PROP_TEMP };
static int power_supply_get_property(struct power_supply *p, enum power_supply_property prop, union power_supply_propval *val)
{
    (void)p;
    if (hang_ms && on_at && since() >= hang_ms) { hang_ms = 0; advance(60000); }
    bool flows = reg[0x1042] == 1 && !no_current && since() >= 1000, late = late_ms && on_at && since() >= late_ms;
    if (prop == POWER_SUPPLY_PROP_VOLTAGE_NOW) val->intval = late && late_uv ? late_uv : set_uv ? set_uv : flows ? 3903000 : 3814000;
    else if (prop == POWER_SUPPLY_PROP_CURRENT_NOW) val->intval = late && late_ua ? late_ua : flows ? 289000 : 0;
    else val->intval = late && late_decic ? late_decic : set_decic;
    return 0;
}
"""

checks = r"""
static struct regmap map;
static struct power_supply gauge;
static struct river_reset c;
static void chip(void)
{
    static const int v[][2] = { {0x1653, 0x8f}, {0x1310, 0x10}, {0x1006, 0x47}, {0x1007, 8}, {0x1070, 0x3c},
        {0x1061, 0x14}, {0x1370, 0x0a}, {0x1107, 0x0a}, {0x110b, 0x95}, {0x1380, 0xc8}, {0x1362, 0x0c} };
    memset(reg, 0, sizeof(reg));
    for (unsigned i = 0; i < sizeof(v) / sizeof(*v); i++) reg[v[i][0]] = v[i][1];
    memset(&c, 0, sizeof(c)); c.map = &map; c.gauge = &gauge;
    clock_ms = 100000; on_at = off_at = 0; timer = 0; panic_notifier_list = reboot_chain = 0;
    fault_reg = fail_read_reg = fail_read_from = signal_ms = hang_ms = key_ms = orderly_ms = 0;
    charge_writes = fail_current_value = fail_current = 0;
    fail_write_value = fail_writes = writes = on_writes = set_uv = late_ms = late_uv = late_ua = late_decic = 0;
    set_decic = 250; no_current = reset_fails = false; panics = restarts = 0;
    loglen = 0; logbuf[0] = 0;
}
static bool said(const char *s) { return strstr(logbuf, s); }
static bool clean(void) { return !reg[0x1042] && reg[0x1061] == 0x14 && !timer && !panic_notifier_list && !reboot_chain; }
static int how;         /* which end of the kernel, 0 if none */
static int run(bool start, const char *kind)
{
    how = setjmp(gone);
    return how ? 1000 : river_reset_run(&c, start, kind);
}
static long long on_ms(void) { return off_at - on_at; }

int main(int argc, char **argv)
{
    if (argc > 2) {             /* print one run's log: KIND VARIANT */
        chip();
        if (!strcmp(argv[2], "key")) key_ms = 18000;
        if (!strcmp(argv[2], "nocurrent")) no_current = true;
        if (!strcmp(argv[2], "stuck")) { fail_writes = 99; late_ms = 6000; late_ua = 0; signal_ms = 5000; }
        run(strcmp(argv[1], "report"), argv[1]);
        fputs(logbuf, stdout);
        return 0;
    }
    /* default: reads only, whatever the chip says */
    chip(); assert(run(false, "") == 0 && !writes && said("read only, not armed"));
    chip(); reg[0x1042] = 1; assert(run(false, "") == 0 && !writes && said("REFUSED charging is not off"));
    chip(); assert(run(true, "") == -EINVAL && run(true, "bite") == -EINVAL && !writes);

    /* refused before any write */
    struct { int r, v; } bad[] = { {0x1042, 1}, {0x1042, 2}, {0x1006, 0x43}, {0x1006, 0x45}, {0x1651, 0x42}, {0x1651, 0x80},
        {0x1653, 0x83}, {0x1310, 0}, {0x1340, 1}, {0x1070, 0x3d}, {0x1061, 0x15}, {0x1370, 0x0b}, {0x1107, 0x0b},
        {0x1007, 2}, {0x100d, 4}, {0x1061, 0x06}, {0x1380, 0x54}, {0x1362, 0x08}, {0x1107, 0}, {0x110b, 0x13} };
    for (unsigned i = 0; i < sizeof(bad) / sizeof(*bad); i++) {
        chip(); reg[bad[i].r] = bad[i].v;
        assert(run(true, "crash") == -EBUSY && !writes && !how && said("REFUSED"));
    }
    int volts[] = { 3799999, 4020001, 4200000 }, temps[] = { 149, 351 };
    for (unsigned i = 0; i < 3; i++) { chip(); set_uv = volts[i]; assert(run(true, "reboot") == -EBUSY && !writes); }
    for (unsigned i = 0; i < 2; i++) { chip(); set_decic = temps[i]; assert(run(true, "reboot") == -EBUSY && !writes); }

    chip(); set_uv = 4020000; run(true, "reboot"); assert(how == 2);

    /* crash: the panic stop writes 0 before the reset */
    chip(); run(true, "crash");
    assert(how == 1 && panics == 1 && !restarts && !reg[0x1042] && said("software stop by the panic notifier"));
    assert(reg[0x1061] == 0x06);        /* stays, to show whether the reset renews it */
    assert(on_ms() >= 5000 && on_ms() <= 6000 && strstr(logbuf, "charging proven, next: crash") < strstr(logbuf, "Kernel panic"));
    /* reboot: nothing writes 0; the simulated chip keeps charging, which is the question */
    chip(); run(true, "reboot");
    assert(how == 2 && restarts == 1 && !panics && reg[0x1042] == 1 && !off_at && !said("software stop") && writes == 2 && reg[0x1061] == 0x06 && since() <= 6000);
    /* power: the module waits, and never resets by itself */
    chip(); key_ms = 18000; run(true, "power");
    assert(how == 3 && !restarts && !panics && reg[0x1042] == 1 && said("next: power") && !said("software stop"));
    /* no key press: charging ends after the window */
    chip(); assert(run(true, "power") == -ETIMEDOUT && clean() && !restarts && said("no reset in the window"));
    assert(on_ms() >= 34000 && on_ms() <= 34500);
    /* the restart does not happen */
    chip(); reset_fails = true; assert(run(true, "reboot") == -EIO && clean() && said("the reset did not happen"));

    const char *kinds[] = { "crash", "reboot", "power" };
    for (int k = 0; k < 3; k++) {
        /* never a wanted reset without proven current */
        chip(); no_current = true; assert(run(true, kinds[k]) == -ETIMEDOUT && clean() && !panics && !restarts && on_ms() <= 10250);
        struct { int r, v; } stops[] = { {0x1651, 0x80}, {0x1653, 0x83}, {0x1070, 0x50}, {0x1061, 0x28}, {0x1061, 0x14}, {0x1370, 0x3c}, {0x1380, 0x54}, {0x1362, 0x08},
            {0x1107, 0x14}, {0x1007, 0x0a}, {0x100d, 8}, {0x1310, 0}, {0x1042, 0}, {0x1006, 0x45} };
        for (unsigned i = 0; i < sizeof(stops) / sizeof(*stops); i++) {
            chip(); fault_reg = stops[i].r; fault_value = stops[i].v; fault_ms = 3500;
            assert(run(true, kinds[k]) == -EBUSY && !how && clean() && on_ms() <= 3750);
        }
        int late[][3] = { {4200001, 0, 0}, {3399999, 0, 0}, {0, 450001, 0}, {0, -150001, 0}, {0, 0, 331}, {0, 0, 149} };
        for (unsigned i = 0; i < 6; i++) {
            chip(); late_ms = 2500; late_uv = late[i][0]; late_ua = late[i][1]; late_decic = late[i][2];
            assert(run(true, kinds[k]) == -EBUSY && !how && clean() && on_ms() <= 3750);
        }
        chip(); signal_ms = 3000; assert(run(true, kinds[k]) == -EINTR && clean() && on_ms() <= 3250);
        chip(); fail_read_reg = 0x1107; fail_read_from = 3000; assert(run(true, kinds[k]) == -EIO && clean() && on_ms() <= 3250);
        chip(); fail_read_reg = -1; fail_read_from = 3000;      /* every read fails: the 0 still goes out */
        assert(run(true, kinds[k]) == -EIO && !reg[0x1042] && reg[0x1061] == 0x06 && on_ms() <= 3250);
        assert(said("COULD NOT VERIFY CHARGING OFF") && said("1061 not written back"));
        chip(); orderly_ms = 3000; assert(run(true, kinds[k]) == -ECANCELED && clean() && said("by the reboot notifier"));
        chip(); fail_write_value = 1; fail_writes = 1; assert(run(true, kinds[k]) == -EIO && clean() && !on_writes);
        chip(); hang_ms = 3000; assert(run(true, kinds[k]) < 0 && clean() && on_ms() == 45000 && said("backstop timer") && !how);
    }
    /* 300 mA does not take: charging is never switched on */
    chip(); fail_current_value = 0x06; fail_current = 9;
    assert(run(true, "reboot") == -EIO && clean() && !on_writes && !how && said("charging not switched on"));
    /* 1 A does not come back at once, or not at all: the lower value stays */
    chip(); signal_ms = 3000; fail_current_value = 0x14; fail_current = 2; assert(run(true, "power") == -EINTR && clean());
    chip(); signal_ms = 3000; fail_current_value = 0x14; fail_current = 99;
    assert(run(true, "power") == -EIO && !reg[0x1042] && reg[0x1061] == 0x06 && charge_writes == 4 && said("COULD NOT VERIFY RESTORATION"));
    /* an input restart is named; the current's end alone stops it too */
    chip(); fault_reg = 0x1107; fault_value = 0; fault_ms = 3500; reg[0x1006] = 0x47;
    late_ms = 4500; late_ua = 1; assert(run(true, "power") == -EBUSY && clean());
    /* charge enable stays 01 but the chip stopped by itself, as after its watchdog's bite */
    chip(); fault_reg = 0x1006; fault_value = 0x47; fault_ms = 3500;
    assert(run(true, "reboot") == -EBUSY && !how && clean() && said("not a charging one"));
    chip(); reg[0x1107] = 0x0a; fault_reg = 0x110b; fault_value = 0x13; fault_ms = 200; no_current = true;
    assert(run(true, "reboot") < 0 && !how && clean());

    /* the current ends after it was proven */
    chip(); late_ms = 4500; late_ua = 60000; assert(run(true, "power") == -EBUSY && clean() && said("ended before the reset"));
    /* a hang, and the timer's first writes fail: it tries again by itself */
    chip(); hang_ms = 8000; fail_writes = 3; assert(run(true, "power") < 0 && clean() && on_ms() == 45300);
    /* the stop itself fails */
    chip(); signal_ms = 3000; fail_writes = 5; assert(run(true, "power") == -EINTR && clean() && said("charging off verified"));
    chip(); signal_ms = 3000; fail_writes = 99; assert(run(true, "power") == -EIO && reg[0x1042] == 1 && reg[0x1061] == 0x06 && said("COULD NOT VERIFY CHARGING OFF"));

    /* recovery: off without a read first, then 1 A only if off is verified */
    chip(); reg[0x1042] = 1; reg[0x1061] = 6;
    assert(river_reset_recover(&c) == 0 && !reg[0x1042] && reg[0x1061] == 0x14 && writes == 2 && !on_writes);
    chip(); reg[0x1042] = 1; reg[0x1061] = 6; fail_read_reg = -1;
    assert(river_reset_recover(&c) == -EIO && !reg[0x1042] && reg[0x1061] == 0x06 && !charge_writes);
    return 0;
}
"""


def build(directory):
    binary = Path(directory) / "reset-test"
    subprocess.run(["cc", "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-Wno-unused-parameter", "-Wno-sign-compare",
                    "-Wno-clobbered", "-x", "c", "-", "-o", binary], input=mocks + body + checks, text=True, check=True)
    return binary


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as d:
        subprocess.run([build(d)], check=True)
    print("PASS: charge-reset module: read-only default, refusals, two registers, 300 mA first and 1 A last, crash with and restart without a "
          "software stop, long-press window, limits, read and write errors, backstop, recovery")
