#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Replay suspend, resume and gauge interrupts through the driver's follow_current code.

The functions that sample the QG FIFO, anchor on a good OCV and book sleeps are cut out of
qcom_qg.c and compiled with cc against a register file in an array, a settable
CLOCK_BOOTTIME and no-op locks. Each case prints the debugfs "follow" file after every
step; the checks compare those fields between steps.

Usage: tests/river-gauge/test_follow.py [path/to/qcom_qg.c]
The default is the overnight kernel tree, build/overnight/linux (git-ignored); without it
the test is skipped (exit 77).
"""
import argparse
from pathlib import Path
import re
import subprocess
import sys
import tempfile

REPO = Path(__file__).resolve().parents[2]
DEFAULT = REPO / "build/overnight/linux/drivers/power/supply/qcom_qg.c"

MOCKS = r"""
#include <assert.h>
#include <stdbool.h>
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef uint8_t u8;
typedef uint16_t u16;
typedef int16_t s16;
typedef uint32_t u32;
typedef uint64_t u64;
typedef long long s64;
typedef long long ktime_t;
typedef long long time64_t;
typedef uint16_t __le16;
typedef int irqreturn_t;
#define IRQ_HANDLED 1
#define BIT(n) (1u << (n))
#define GENMASK(h, l) (((~0u) << (l)) & (~0u >> (31 - (h))))
#define FIELD_GET(mask, reg) (((reg) & (mask)) / ((mask) & -(mask)))
#define le16_to_cpu(x) (x)
#define div_u64(a, b) ((u64)(a) / (b))
#define div_s64(a, b) ((s64)(a) / (b))
#define min_t(t, a, b) ((t)(a) < (t)(b) ? (t)(a) : (t)(b))
#define max_t(t, a, b) ((t)(a) > (t)(b) ? (t)(a) : (t)(b))
#define max(a, b) ((a) > (b) ? (a) : (b))
#define clamp(a, l, h) ((a) < (l) ? (l) : (a) > (h) ? (h) : (a))
#define clamp_t(t, a, l, h) clamp((t)(a), (t)(l), (t)(h))
static inline int32_t sign_extend32(uint32_t v, int index)
{
    uint8_t shift = 31 - index;
    return (int32_t)(v << shift) >> shift;
}
struct mutex { int unused; };
#define guard(type) (void)
#define scoped_guard(type, lock) for (int _scoped = ((void)(lock), 1); _scoped; _scoped = 0)
#define lockdep_assert_held(lock) ((void)(lock))
#define lockdep_assert_not_held(lock) ((void)(lock))
#define dev_warn_once(dev, ...) ((void)(dev))
#define dev_dbg(dev, ...) ((void)(dev))
#define module_param(name, type, perm)
#define MODULE_PARM_DESC(name, text)
struct device { int unused; };
struct power_supply { int unused; };
struct power_supply_battery_info { int charge_full_design_uah; };
struct iio_channel { int unused; };
struct nvmem_device { int unused; };
struct dentry { int unused; };
struct work_struct { int unused; };
struct delayed_work { struct work_struct work; };
struct seq_file { void *private; };
#define secs_to_jiffies(s) ((unsigned long)(s) * 100)
static void power_supply_changed(struct power_supply *psy) { (void)psy; }
static bool cancel_delayed_work_sync(struct delayed_work *w) { (void)w; return true; }
static bool schedule_delayed_work(struct delayed_work *w, unsigned long d) { (void)w; (void)d; return true; }

/* CLOCK_BOOTTIME in ms, set by the cases */
static s64 now_ms;
#define NSEC_PER_MSEC 1000000LL
static ktime_t ktime_get_boottime(void) { return now_ms * NSEC_PER_MSEC; }
static time64_t ktime_get_seconds(void) { return now_ms / 1000; }
#define ktime_ms_delta(a, b) (((a) - (b)) / NSEC_PER_MSEC)

/* The QG peripheral: base 0, one byte per register */
struct regmap { int unused; };
static u8 regs[0x100];
static int regmap_read(struct regmap *map, unsigned int reg, unsigned int *val)
{
    (void)map;
    assert(reg < sizeof(regs));
    *val = regs[reg];
    return 0;
}
static int regmap_write(struct regmap *map, unsigned int reg, unsigned int val)
{
    (void)map;
    assert(reg == 0x09 && val == 0);    /* only STATUS2 is written back */
    regs[reg] = val;
    return 0;
}
static int regmap_bulk_read(struct regmap *map, unsigned int reg, void *val, size_t len)
{
    (void)map;
    assert(reg + len <= sizeof(regs));
    memcpy(val, regs + reg, len);
    return 0;
}
static int regmap_update_bits(struct regmap *map, unsigned int reg, unsigned int mask,
                              unsigned int val)
{
    (void)map;
    assert(reg == 0x41 && mask == 1);   /* only the master hold */
    if ((regs[reg] & 1) && !(val & 1)) {
        /* Releasing the hold restarts the FIFO; old slots keep their data */
        regs[0x0a] = 0;
        regs[0x8e] = 0;
        memset(regs + 0x88, 0, 6);
    }
    regs[reg] = (regs[reg] & ~mask) | (val & mask);
    return 0;
}

static void seq_printf(struct seq_file *s, const char *fmt, ...) __attribute__((format(printf, 2, 3)));
#include <stdarg.h>
static void seq_printf(struct seq_file *s, const char *fmt, ...)
{
    va_list ap;
    (void)s;
    va_start(ap, fmt);
    vprintf(fmt, ap);
    va_end(ap);
}
#define seq_puts(s, str) fputs(str, stdout)
#define seq_putc(s, c) putchar(c)
#define DEFINE_SHOW_ATTRIBUTE(name)
"""

STUBS = r"""
/* Capacity is not under test here: test_capacity.py covers qg_follow_get. */
static int qg_get_capacity(struct qcom_qg *qg, int *capacity)
{
    if (!qg->ocv_uv)
        return -ENODATA;
    *capacity = 50;
    return 0;
}
static int qg_follow_full_uah(struct qcom_qg *qg) { (void)qg; return 3000000; }
static int qg_follow_get(struct qcom_qg *qg, int *charge_uah, int *capacity, bool saturate)
{
    (void)saturate;
    if (!qg->ocv_uv)
        return -ENODATA;
    if (charge_uah)
        *charge_uah = 1500000 + (int)div_s64(qg->follow.uams, 3600000);
    if (capacity)
        *capacity = 50;
    return 0;
}
static unsigned long qg_follow_poll_jiffies(void) { return 3000; }
static struct qcom_qg *the_qg;
#define dev_get_drvdata(dev) ((void)(dev), the_qg)
/* There is one gauge */
#define to_delayed_work(work) (work)
#define container_of(ptr, type, member) ((void)(ptr), the_qg)
"""

CASES = r"""
/* 8 slots of 256 samples, 0.3 s apart: 76.8 s a slot, a whole FIFO + 1 slot = 691.2 s */
#define CTL2 ((7 << 3) | 7)
#define CTL3 30
#define I_RAW 200       /* about -30.5 mA (discharge) */
#define V_RAW 20000     /* about 3.89 V */

static struct qcom_qg qg;
static struct device dev;
static struct seq_file seq = { &qg };

static void put16(unsigned int reg, u16 v) { regs[reg] = v & 0xff; regs[reg + 1] = v >> 8; }
static void put24(unsigned int reg, u32 v) { regs[reg] = v; regs[reg + 1] = v >> 8; regs[reg + 2] = v >> 16; }

/* What the PMIC holds at the next hold: rt slots since the release, acc samples after */
static void fifo(unsigned int rt, unsigned int slots_written, unsigned int acc)
{
    for (unsigned int i = 0; i < 8; i++) {
        bool w = i < slots_written;
        put16(0xa0 + 2 * i, w ? I_RAW : 0x8000);
        put16(0x90 + 2 * i, w ? V_RAW : 0x8000);
    }
    regs[0x0a] = rt;
    regs[0x8e] = acc;
    put24(0x8b, acc * I_RAW);
    put24(0x88, acc * V_RAW);
}

static void good_ocv(void)
{
    regs[0x09] |= 2;
    put16(0x74, 20500);
}

static void show(const char *step)
{
    printf("== %s\n", step);
    qg_follow_show(&seq, NULL);
}

static void boot(void)
{
    memset(regs, 0, sizeof(regs));
    regs[0x51] = CTL2;
    regs[0x52] = CTL3;
    put16(0xc0, V_RAW);
    fifo(0, 0, 0);
    now_ms = 1000000;
    the_qg = &qg;
    qg.follow_en = true;
    qg.ocv_uv = 4000000;    /* the probe's anchor */
    qg.follow.last_cap = -1;
    qg_follow_sample(&qg, QG_FOLLOW_INIT);
    /* 60 s awake, one poll */
    now_ms += 60000;
    fifo(0, 0, 0);
    regs[0x0a] = 0;
    put16(0xa0, I_RAW); put16(0x90, V_RAW);
    regs[0x8e] = 12; put24(0x8b, 12 * I_RAW); put24(0x88, 12 * V_RAW);
    qg_follow_work(&qg.follow_work.work);
}

static void suspend(void)
{
    now_ms += 1000;
    fifo(0, 0, 0);
    regs[0x8e] = 2; put24(0x8b, 2 * I_RAW); put24(0x88, 2 * V_RAW);
    show("before-suspend");
    qcom_qg_suspend(&dev);
    show("suspended");
}

int main(int argc, char **argv)
{
    const char *c = argc > 1 ? argv[1] : "";

    (void)follow_current;
    (void)follow_poll_secs;

    boot();
    if (!strcmp(c, "sleep120")) {
        suspend();
        now_ms += 120000;
        fifo(1, 1, 9);
        qcom_qg_resume(&dev);
        show("resumed");
    } else if (!strcmp(c, "sleep900-ocv")) {
        suspend();
        now_ms += 900000;
        fifo(0, 8, 3);      /* whole FIFO from the sleep, the wake-up in acc */
        good_ocv();
        qcom_qg_resume(&dev);
        show("resumed");
    } else if (!strcmp(c, "sleep900-rest")) {
        suspend();
        now_ms += 900000;
        fifo(0, 8, 0);      /* S3 as measured 2026-12-20: both counters zero, old slots */
        good_ocv();
        qcom_qg_resume(&dev);
        show("resumed");
    } else if (!strcmp(c, "sleep541-empty")) {
        suspend();
        now_ms += 541000;
        fifo(0, 0, 0);      /* S3: no S2 slot, nothing accumulated */
        qcom_qg_resume(&dev);
        show("resumed");
    } else if (!strcmp(c, "fifo-done-first")) {
        suspend();
        now_ms += 120000;
        fifo(1, 1, 9);
        qg_fifo_done_irq(0, &qg);
        show("fifo-done");
        now_ms += 50;
        fifo(0, 0, 1);      /* the release restarted the FIFO 50 ms ago */
        qcom_qg_resume(&dev);
        show("resumed");
    } else if (!strcmp(c, "ocv-awake")) {
        show("awake");
        now_ms += 5000;     /* 5 s after the poll's release: the sample is skipped */
        good_ocv();
        qg_good_ocv_irq(0, &qg);
        show("ocv-skipped");
        now_ms += 25000;
        fifo(0, 0, 5);
        good_ocv();
        qg_good_ocv_irq(0, &qg);
        show("ocv-sampled");
    } else {
        fprintf(stderr, "unknown case %s\n", c);
        return 2;
    }
    return 0;
}
"""

FUNCTIONS = ["qg_raw_to_uv", "qg_raw_to_ua", "qg_read16", "qg_master_hold", "qg_read_vbat",
             "qg_read_ocv", "qg_read_fifo_vbat", "qg_update_ocv", "qg_follow_discard",
             "qg_follow_sample", "qg_follow_update", "qg_follow_work", "qg_follow_show",
             "qg_fifo_done_irq", "qg_good_ocv_irq", "qcom_qg_suspend", "qcom_qg_resume"]


def function(source, name):
    m = re.search(r"^static [^;{]*?\b" + name + r"\(", source, re.M)
    if not m:
        sys.exit(f"{name} not found in the source")
    end = source.index("\n}\n", m.start()) + 3
    return source[m.start():end]


def program(source):
    # Register defines, module parameters, the mode enum and both structs
    head = source[source.index("/* Peripheral type register */"):
                  source.index("static inline unsigned int qg_raw_to_uv")]
    head = head.replace("#include", "// #include")
    parts = [MOCKS, head, STUBS]
    parts += [function(source, name) for name in FUNCTIONS]
    parts.append(CASES)
    return "\n".join(parts)


def parse(output):
    steps, cur = {}, None
    for line in output.splitlines():
        if line.startswith("== "):
            cur = steps.setdefault(line[3:], {})
        elif cur is not None and " " in line:
            key, value = line.split(" ", 1)
            try:
                cur[key] = int(value)
            except ValueError:
                cur[key] = value
    return steps


def delta(steps, a, b, key):
    if key not in steps[b]:
        raise AssertionError(f"debugfs has no {key}")
    return steps[b][key] - steps[a][key]


def same_if_present(steps, a, b, keys):
    for key in keys:
        if key in steps[b]:
            assert delta(steps, a, b, key) == 0, f"{key} changed by {delta(steps, a, b, key)}"


def check_sleep120(s):
    # Unchanged behaviour: a sleep with fresh slots and no OCV is booked at resume
    assert delta(s, "suspended", "resumed", "sleep_ms") == 120000, s["resumed"]["sleep_ms"]
    assert delta(s, "suspended", "resumed", "resumes") == 1
    assert delta(s, "suspended", "resumed", "anchors") == 0
    assert delta(s, "suspended", "resumed", "samples") == 1
    # (200 * 256 + 200 * 9) / 265 raw = 200 = -30517 uA; 120 s of it is -1017 uAh
    assert delta(s, "suspended", "resumed", "sleep_uah") == -1017, s["resumed"]["sleep_uah"]
    same_if_present(s, "suspended", "resumed", ["sleep_empty_ms", "sleep_anchors"])


def check_sleep900(s):
    assert s["resumed"]["last_whole"] == 1 and s["resumed"]["last_acc_dropped"] == 1
    assert delta(s, "suspended", "resumed", "anchors") == 1
    assert s["resumed"]["counter_uah"] == 0, "the anchor must zero the counter afterwards"
    got = delta(s, "suspended", "resumed", "sleep_ms")
    assert got == 900000, f"sleep_ms +{got}, want +900000 (sleep lost to the anchor)"
    assert delta(s, "suspended", "resumed", "sleep_uah") == -7629
    assert delta(s, "suspended", "resumed", "sleep_anchors") == 1


def check_rest900(s):
    """Fails on kernels before riverX12: they count the old slots as 900 s of readings."""
    got = delta(s, "suspended", "resumed", "sleep_ms")
    assert got == 0, f"old slots booked as {got} ms of sleep"
    got = delta(s, "suspended", "resumed", "sleep_empty_ms")
    assert got == 900000, f"sleep_empty_ms +{got}"
    assert delta(s, "suspended", "resumed", "anchors") == 1


def check_sleep541(s):
    assert delta(s, "suspended", "resumed", "empty") == 1
    assert delta(s, "suspended", "resumed", "sleep_ms") == 0
    got = delta(s, "suspended", "resumed", "sleep_empty_ms")
    assert got == 541000, f"sleep_empty_ms +{got}"


def check_fifo_done(s):
    got = delta(s, "suspended", "fifo-done", "sleep_ms")
    assert got == 120000, f"sleep_ms +{got} at the fifo-done thread, want +120000"
    assert delta(s, "fifo-done", "resumed", "resumes") == 1
    got = delta(s, "fifo-done", "resumed", "sleep_ms")
    assert got == 0, f"the resume sample was booked as sleep too (+{got} ms)"
    assert delta(s, "suspended", "resumed", "samples") == 2
    same_if_present(s, "suspended", "resumed", ["sleep_empty_ms", "sleep_anchors"])


def check_ocv_awake(s):
    assert delta(s, "awake", "ocv-skipped", "anchors") == 1
    assert delta(s, "awake", "ocv-skipped", "skipped") == 1
    assert delta(s, "ocv-skipped", "ocv-sampled", "anchors") == 1
    assert delta(s, "ocv-skipped", "ocv-sampled", "samples") == 1
    assert s["ocv-sampled"]["counter_uah"] == 0
    for b in ("ocv-skipped", "ocv-sampled"):
        same_if_present(s, "awake", b, ["sleep_ms", "sleep_uah", "resumes",
                                        "sleep_empty_ms", "sleep_anchors"])


CHECKS = {
    "sleep120": ("120 s sleep, one fresh slot, no OCV (regression)", check_sleep120),
    "sleep900-ocv": ("900 s sleep, whole FIFO + good OCV: booked, then anchored", check_sleep900),
    "sleep900-rest": ("900 s sleep with the gauge at rest: empty, not old slots", check_rest900),
    "sleep541-empty": ("541 s sleep with no samples: sleep_empty_ms", check_sleep541),
    "fifo-done-first": ("fifo-done thread before resume: sleep booked once", check_fifo_done),
    "ocv-awake": ("good OCV while awake: anchors rise, sleep fields unchanged", check_ocv_awake),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("source", type=Path, nargs="?", default=DEFAULT)
    parser.add_argument("-v", "--verbose", action="store_true", help="print the debugfs steps")
    args = parser.parse_args()
    if not args.source.is_file():
        print(f"SKIP: {args.source} not found")
        return 77
    text = program(args.source.read_text())
    failed = 0
    with tempfile.TemporaryDirectory() as temp:
        binary = Path(temp) / "follow"
        (Path(temp) / "follow.c").write_text(text)
        subprocess.run(["cc", "-Wall", "-Wextra", "-Wno-unused-parameter", "-Wno-unused-function",
                        "-Wno-sign-compare",
                        "-Werror", "-std=gnu11", Path(temp) / "follow.c", "-o", binary], check=True)
        for case, (title, check) in CHECKS.items():
            run = subprocess.run([binary, case], capture_output=True, text=True)
            if run.returncode:
                print(f"FAIL: {title}: harness exit {run.returncode}\n{run.stderr}")
                failed += 1
                continue
            steps = parse(run.stdout)
            if args.verbose:
                print(run.stdout)
            try:
                check(steps)
                print(f"PASS: {title}")
            except AssertionError as e:
                print(f"FAIL: {title}: {e}")
                failed += 1
    print(f"{len(CHECKS) - failed} passed, {failed} failed ({args.source})")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
