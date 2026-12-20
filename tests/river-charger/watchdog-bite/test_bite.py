#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Run the bite diagnostic against a simulated charger: windows, writes, stops, cleanup."""
from pathlib import Path
import subprocess
import tempfile

source = Path(__file__).with_name("river_pmi632_wdog_bite.c").read_text()
body = source[source.index("/* --- host test starts here --- */"):
              source.index("/* --- host test ends here --- */")]

mocks = r"""
#include <assert.h>
#include <errno.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#define BIT(n) (1u << (n))
#define min(a, b) ((a) < (b) ? (a) : (b))
static char logbuf[200000];
static int loglen;
static int out(const char *f, ...)
{ va_list a; va_start(a, f); loglen += vsnprintf(logbuf + loglen, sizeof(logbuf) - loglen, f, a);
  va_end(a); assert(loglen < (int)sizeof(logbuf) - 1); return 0; }
#define pr_info out
#define pr_warn out
#define pr_err out
#define scnprintf snprintf
struct regmap { int unused; };
struct device_node { int unused; };
typedef struct { int v; } atomic_t;
#define ATOMIC_INIT(x) { x }
#define atomic_read(a) ((a)->v)
#define atomic_read_acquire(a) ((a)->v)
#define atomic_inc_return_release(a) (++(a)->v)
typedef long long ktime_t;
static long long clock_ms = 100000;
#define ktime_get_boottime() (clock_ms)
#define ktime_sub(a, b) ((a) - (b))
#define ktime_to_ms(a) (a)
typedef int irqreturn_t;
#define IRQ_HANDLED 1
#define IRQ_TYPE_EDGE_RISING 1

static unsigned int reg[0x2000];
static irqreturn_t (*handler)(int, void *);
static void *handler_data;
static struct device_node charger;
static struct device_node *of_get_compatible_child(struct device_node *p, const char *c)
{ (void)p; assert(!strcmp(c, "qcom,pmi632-charger")); return &charger; }
static int of_irq_get_byname(struct device_node *n, const char *c)
{ assert(n == &charger && !strcmp(c, "wdog-bark")); return 19; }
static void of_node_put(struct device_node *n) { (void)n; }
static int irq_get_trigger_type(int irq) { (void)irq; return IRQ_TYPE_EDGE_RISING; }

/* Faults and behaviour of the simulated chip. */
static int fail_read_reg, fail_read_at;        /* fail this register from this time on */
static int fail_write_reg, fail_writes;        /* this many failing updates of a register */
static bool pet_counts, no_bark, keep_irq_on;
static long long charge_on_at, state_at, reset_at, afp_at, signal_at, bite_changes_at;
static long long armed_at, bark_at;            /* bark_at 0: none due */
static int pets, updates, armed_seen;
static long long pet_time, disarmed_at;

static int request_irq(int irq, irqreturn_t (*h)(int, void *), int fl, const char *n, void *d)
{ (void)fl; (void)n; assert(irq == 19 && !handler); handler = h; handler_data = d;
  reg[0x1615] |= 2; return 0; }
static void free_irq(int irq, void *d)
{ assert(irq == 19 && d == handler_data); handler = 0; if (!keep_irq_on) reg[0x1615] &= ~2u; }

static long long since(void) { return armed_at ? clock_ms - armed_at : 0; }

static int regmap_read(struct regmap *m, unsigned int a, unsigned int *v)
{
    (void)m;
    assert((a >= 0x1600 && a <= 0x1618) || a == 0x1042 || a == 0x1651 || a == 0x1653 ||
           a == 0x1310 || a == 0x1006 || a == 0x1007 || a == 0x100d || a == 0x1010 ||
           a == 0x1107 || a == 0x110b || a == 0x1340);
    if (((int)a == fail_read_reg || fail_read_reg < 0) && armed_at && since() >= fail_read_at) return -EIO;
    *v = reg[a];
    return 0;
}
/* Only these registers with these whole values. There is no regmap_update_bits here on
   purpose: the real one reads first, so it could not restore while reads fail. */
static int regmap_write(struct regmap *m, unsigned int a, unsigned int v)
{
    (void)m;
    if (a == 0x1643) {
        assert(v == 1);
        if (fail_write_reg == 0x1643) return -EIO;
        pets++; pet_time = since();
        if (pet_counts && bark_at) bark_at = clock_ms + 16400;
        return 0;
    }
    assert((a == 0x1651 && (v == 0 || v == 0x42)) || (a == 0x1653 && (v == 0x83 || v == 0x8f)));
    updates++;
    if ((int)a == fail_write_reg && fail_writes) { fail_writes--; return -EIO; }
    reg[a] = v;
    if (a == 0x1651 && v) {
        assert(reg[0x1653] == 0x83 && handler);
        armed_at = clock_ms; bark_at = no_bark ? 0 : clock_ms + 16400; armed_seen++;
    } else if (a == 0x1651 && armed_at && !disarmed_at) {
        disarmed_at = clock_ms; bark_at = 0;
    }
    return 0;
}
static void msleep(unsigned int ms) { clock_ms += ms; }
static int msleep_interruptible(unsigned int ms)
{
    assert(ms == 250);
    clock_ms += ms;
    /* 0x160c reads 01 while the timer counts and 00 from the bark (measured); the bite
       restarts the count, so it reads 01 again about 8 s later. */
    if (bark_at && clock_ms >= bark_at) { bark_at = 0; reg[0x160c] = 0; handler(19, handler_data); }
    if (charge_on_at && since() >= charge_on_at) reg[0x1042] = 1;
    if (state_at && since() >= state_at) reg[0x1006] = 0x43;
    if (reset_at && since() >= reset_at) { reg[0x1651] = 0; reg[0x1653] = 0x12; reset_at = 0; }
    if (afp_at && since() >= afp_at) reg[0x1651] |= 0x80;
    if (bite_changes_at && since() >= bite_changes_at) { reg[0x1006] = 0x40; reg[0x160c] = 1; }
    return signal_at && since() >= signal_at;
}
"""

checks = r"""
static struct regmap map;
static void chip(void)
{
    static const int addr[] = { 0x1042, 0x1651, 0x1653, 0x1310, 0x1610, 0x1611, 0x1612, 0x1613, 0x1006, 0x160c };
    static const int val[] = { 0, 0, 0x8f, 0x10, 0x08, 0xff, 0xff, 0xdc, 0x47, 1 };
    memset(reg, 0, sizeof(reg));
    for (unsigned i = 0; i < sizeof(addr) / sizeof(*addr); i++) reg[addr[i]] = val[i];
    fail_read_reg = fail_read_at = fail_write_reg = fail_writes = 0;
    pet_counts = no_bark = keep_irq_on = false;
    charge_on_at = state_at = reset_at = afp_at = signal_at = bite_changes_at = 0;
    armed_at = bark_at = disarmed_at = pet_time = 0;
    pets = updates = armed_seen = loglen = 0; logbuf[0] = 0;
    handler = 0;
}
static bool said(const char *s) { return strstr(logbuf, s); }
static bool at_handover(void)
{ return !reg[0x1042] && !reg[0x1651] && reg[0x1653] == 0x8f && !(reg[0x1615] & 2) && !handler; }
static int run(bool start, bool pet) { return river_bite_run(&map, 0, start, pet); }

int main(int argc, char **argv)
{
    if (argc > 1) {                            /* print one run's log for test_analyse.py */
        const char *s = argv[1];
        chip();
        if (strstr(s, "effect")) bite_changes_at = 24600;
        if (strstr(s, "charge")) charge_on_at = 5000;
        if (strstr(s, "counted")) pet_counts = true;
        if (strstr(s, "silent")) no_bark = true;
        if (strstr(s, "afp")) afp_at = 7000;
        if (strstr(s, "state")) state_at = 5000;
        if (strstr(s, "stuck")) { late_reg = 0x1651; late_count = 99; }
        run(!strstr(s, "report"), strstr(s, "pet"));
        fputs(logbuf, stdout);
        return 0;
    }
    /* default: reads only */
    chip(); assert(run(false, false) == 0 && !updates && !pets && said("read only, not armed"));
    chip(); reg[0x1651] = 0x42; assert(run(false, false) == 0 && !updates && said("REFUSED"));

    /* refused before any write */
    struct { int r, v; } bad[] = { {0x1042, 1}, {0x1042, 2}, {0x1006, 0x41}, {0x1006, 0x44}, {0x1651, 2}, {0x1651, 0x80},
        {0x1653, 0x83}, {0x1310, 0}, {0x1618, 2}, {0x1610, 1}, {0x1615, 2}, {0x1613, 0xfe} };
    for (unsigned i = 0; i < sizeof(bad) / sizeof(*bad); i++) {
        chip(); reg[bad[i].r] = bad[i].v;
        assert(run(true, false) == -EBUSY && !updates && !handler && said("REFUSED"));
    }

    /* normal window: the timer stays on 30 s past the bark, then all is restored */
    chip(); assert(run(true, false) == 0 && at_handover() && !pets && updates == 4);
    assert(disarmed_at - armed_at >= 46400 && disarmed_at - armed_at <= 47000);
    assert(said("bark 1 t=16500") && said("status after-window 1600:") && said("finished rc=0 barks=1"));

    /* a visible effect is recorded and does not stop the window */
    chip(); bite_changes_at = 24600; assert(run(true, false) == 0 && at_handover());
    assert(said("1006=40") && disarmed_at - armed_at >= 46400);
    assert(strstr(logbuf, " t=16500 ") < strstr(logbuf, "160c=00") && strstr(logbuf, "160c=00") < strstr(logbuf, "bark 1"));
    assert(strstr(logbuf, "160c=00") < strstr(logbuf, "t=24750 ") && strstr(strstr(logbuf, "t=24750 "), "160c=01"));

    /* no bark: stop before the earliest second stage counted from a missed bark */
    chip(); no_bark = true; assert(run(true, false) == -ETIMEDOUT && at_handover());
    assert(disarmed_at - armed_at <= 22250 && said("ABORT no bark"));

    /* pet that counts, pet that does not, pet after which no bark comes */
    chip(); pet_counts = true; assert(run(true, true) == 0 && at_handover() && pets == 1);
    assert(pet_time == 10000 && said("bark 1 t=26500") && disarmed_at - armed_at == 26500);
    chip(); assert(run(true, true) == 0 && at_handover() && pets == 1);
    assert(said("bark 1 t=16500") && disarmed_at - armed_at == 16500);
    chip(); no_bark = true; assert(run(true, true) == -ETIMEDOUT && at_handover());
    assert(disarmed_at - armed_at <= 29250);
    chip(); fail_write_reg = 0x1643; assert(run(true, true) == -EIO && at_handover());
    assert(said("ABORT pet failed"));

    /* stops while armed: restored within one sample */
    chip(); charge_on_at = 5000; assert(run(true, false) == -EBUSY);
    assert(said("ABORT charging 1042=01") && disarmed_at - armed_at == 5000);
    assert(!reg[0x1651] && reg[0x1653] == 0x8f && reg[0x1042] == 1);   /* never written */
    chip(); state_at = 5000; assert(run(true, false) == -EBUSY && at_handover());
    assert(said("ABORT charging 1042=00 1006=43") && disarmed_at - armed_at == 5000);
    chip(); signal_at = 3000; assert(run(true, false) == -EINTR && at_handover());
    int each[] = { 0x1042, 0x1006, 0x160c, 0x110b };
    for (unsigned i = 0; i < 4; i++) {
        chip(); fail_read_reg = each[i]; fail_read_at = 20000;
        assert(run(true, false) == -EIO && at_handover() && said("ABORT read of"));
        assert(disarmed_at - armed_at == 20000);
    }

    /* every read fails from now on: the restoring writes still go out, unverified */
    chip(); fail_read_reg = -1; fail_read_at = 20000;
    assert(run(true, false) == -EIO && said("COULD NOT VERIFY RESTORATION"));
    assert(!reg[0x1651] && reg[0x1653] == 0x8f && !(reg[0x1615] & 2) && !handler);

    /* the block falls back to other defaults at the bite: the handover values come back */
    chip(); reset_at = 24600; assert(run(true, false) == 0 && at_handover() && said("1653=12"));

    /* bit 7 set by the chip: stop, and the whole handover value comes back */
    chip(); afp_at = 7000; assert(run(true, false) == -EIO && said("ABORT watchdog AFP"));
    assert(at_handover() && !said("COULD NOT VERIFY"));

    /* failed writes: while arming, transient and lasting ones while restoring */
    chip(); fail_write_reg = 0x1653; fail_writes = 1;
    assert(run(true, false) == -EIO && !armed_seen && at_handover());
    chip(); fail_write_reg = 0x1651; fail_writes = 1;
    assert(run(true, false) == -EIO && !armed_seen && at_handover());
    chip(); fail_read_reg = 0x1651; fail_read_at = 20000;
    assert(run(true, false) == -EIO && said("COULD NOT VERIFY RESTORATION"));
    assert(!reg[0x1651] && reg[0x1653] == 0x8f);
    chip(); keep_irq_on = true; assert(run(true, false) == -EIO);
    assert(said("COULD NOT VERIFY the bark interrupt is off"));
    return 0;
}
"""

# A restore write that fails for good, and one that fails twice, need the fault to start late.
late = r"""
static int late_fail(int count, int which)
{
    int rc;
    chip(); no_bark = false; late_reg = which; late_count = count;
    rc = run(true, false); late_reg = 0;
    return rc;
}
"""
mocks = mocks.replace("    updates++;\n", "    updates++;\n"
                      "    if ((int)a == late_reg && armed_at && (a == 0x1651 ? !v : !!v) && late_count) "
                      "{ late_count--; return -EIO; }\n")
mocks = mocks.replace("static int pets,", "static int late_reg, late_count;\nstatic int pets,")
checks = checks.replace("int main(", late + "int main(").replace("    return 0;\n}\n", r"""
    assert(late_fail(2, 0x1651) == 0 && at_handover());
    assert(late_fail(2, 0x1653) == 0 && at_handover());
    assert(late_fail(9, 0x1651) == -EIO && reg[0x1651] == 0x42 && reg[0x1653] == 0x8f);
    assert(said("COULD NOT VERIFY RESTORATION") && said("finished rc=-5"));
    assert(late_fail(9, 0x1653) == -EIO && reg[0x1651] == 0 && reg[0x1653] == 0x83);
    assert(said("COULD NOT VERIFY RESTORATION"));
    return 0;
}
""")


def build(directory):
    binary = Path(directory) / "bite-test"
    subprocess.run(["cc", "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-Wno-unused-parameter",
                    "-x", "c", "-", "-o", binary], input=mocks + body + checks, text=True, check=True)
    return binary


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as d:
        subprocess.run([build(d)], check=True)
    print("PASS: bite module: read-only default, refusals, 30 s window, pet counted or not, "
          "no bark, charge enable, bit 7, read errors, signal, failed restores")
