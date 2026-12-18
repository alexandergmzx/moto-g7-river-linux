#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Replay the percentage the gauge reports while the temperature drifts and near empty.

Two cases, on the register file and clock of test_follow.py:

anchor-temperature  One resting-voltage anchor must keep one percentage: the battery warming
                    or cooling must not move it to another OCV table. A new anchor, and an
                    anchor whose temperature could not be read, must be looked up afresh.
floor-empty-resume  The 3 % floor must survive a resume whose window holds no samples, and
                    end at the next window or anchor with a low voltage.

The driver functions, the kernel's OCV table lookup and River's OCV tables are all cut out of
the given tree, so the degC conversion is covered too. The learned capacity is absent (the
3000 mAh design value is used).

Usage: tests/river-gauge/test_anchor_floor.py [path/to/linux]
The default is the riverX07 kernel tree, build/riverX07/linux (git-ignored); without it the
test is skipped (exit 77).
"""
import argparse
from pathlib import Path
import re
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
import test_follow as follow

DEFAULT = follow.REPO / "build/riverX07/linux"
DRIVER = "drivers/power/supply/qcom_qg.c"
CORE = "drivers/power/supply/power_supply_core.c"
FIXP = "include/linux/fixp-arith.h"
DTS = "arch/arm64/boot/dts/qcom/sdm632-motorola-river.dts"

OLD_INFO = "struct power_supply_battery_info { int charge_full_design_uah; };"
INFO = r"""
#include <limits.h>
#define POWER_SUPPLY_OCV_TEMP_MAX 20
#define DIV_ROUND_CLOSEST(x, d) (((x) < 0) ? ((x) - (d) / 2) / (d) : ((x) + (d) / 2) / (d))
struct power_supply_battery_ocv_table { int ocv; int capacity; };
struct power_supply_battery_info {
    int charge_full_design_uah;
    int ocv_temp[POWER_SUPPLY_OCV_TEMP_MAX];
    const struct power_supply_battery_ocv_table *ocv_table[POWER_SUPPLY_OCV_TEMP_MAX];
    int ocv_table_size[POWER_SUPPLY_OCV_TEMP_MAX];
};
"""

STUBS = r"""
/* The battery thermistor, in millidegrees like the SPMI ADC */
static int temp_mdegc, temp_err;
static int iio_read_channel_processed(struct iio_channel *chan, int *val)
{
    (void)chan;
    if (temp_err)
        return temp_err;
    *val = temp_mdegc;
    return 0;
}
static int qg_get_charge_full(struct qcom_qg *qg, int *charge_uah)
{
    (void)qg; (void)charge_uah;
    return -ENODATA;
}
static unsigned long qg_follow_poll_jiffies(void) { return 3000; }
static struct qcom_qg *the_qg;
#define dev_get_drvdata(dev) ((void)(dev), the_qg)
#define to_delayed_work(work) (work)
#define container_of(ptr, type, member) ((void)(ptr), the_qg)
"""

CASES = r"""
#define RAW_3V686 18937     /* 8 % in the 10 and 25 degC tables, 12 % in the 40 degC one */
#define RAW_3V45 17725      /* below the 3.55 V floor, above the 3.40 V empty limit */

static struct iio_channel therm;

static void report(const char *step)
{
    int cap = -1, charge = -1, ret;

    ret = qg_follow_get(&qg, &charge, &cap, false);
    printf("== %s\nret %d\ncap %d\ncharge_uah %d\nrule %d\nanchors %u\nempty %u\n", step, ret,
           cap, charge, qg.follow.v_rule, qg.follow.n_anchor, qg.follow.n_empty);
}

/* A good OCV while awake, with a usable window */
static void anchor(u16 raw)
{
    now_ms += 60000;
    fifo(0, 0, 5);
    good_ocv();
    put16(0x74, raw);
    qg_good_ocv_irq(0, &qg);
}

/* A sleep the PMIC took no samples in; ocv != 0 leaves a good OCV pending */
static void empty_sleep(u16 ocv)
{
    now_ms += 1000;
    fifo(0, 0, 2);
    qcom_qg_suspend(&dev);
    now_ms += 541000;
    fifo(0, 0, 0);
    if (ocv) {
        good_ocv();
        put16(0x74, ocv);
    }
    qcom_qg_resume(&dev);
}

static void window(u16 vraw)
{
    now_ms += 30000;
    fifo(0, 0, 9);
    put24(0x88, 9 * vraw);
    qg_follow_work(&qg.follow_work.work);
}

static void drain(void) { qg.follow.uams = -3000000LL * 3600000; }

int main(int argc, char **argv)
{
    const char *c = argc > 1 ? argv[1] : "";

    (void)follow_current;
    (void)follow_poll_secs;

    battery.charge_full_design_uah = 3000000;
    temp_mdegc = 32000;
    boot();
    qg.batt_info = &battery;
    qg.batt_therm = &therm;

    if (!strcmp(c, "anchor-temperature")) {
        anchor(RAW_3V686);
        report("32.0C");
        temp_mdegc = 33000;
        report("33.0C");
        temp_mdegc = 17000;
        report("17.0C");
        temp_mdegc = 33000;
        anchor(RAW_3V686);
        report("new-anchor-33.0C");
        temp_mdegc = 17000;
        report("cooled-17.0C");
        temp_mdegc = 33000;
        temp_err = -EIO;
        anchor(RAW_3V686);
        report("adc-error");
        temp_err = 0;
        report("adc-recovered");
    } else if (!strcmp(c, "floor-empty-resume")) {
        anchor(RAW_3V686);
        window(V_RAW);
        drain();
        report("floor");
        empty_sleep(0);
        report("empty-resume");
        report("read-again");
        window(V_RAW);
        report("good-window");
        window(RAW_3V45);
        report("low-window");
        window(V_RAW);
        report("floor-again");
        empty_sleep(RAW_3V45);
        report("low-anchor");
    } else {
        fprintf(stderr, "unknown case %s\n", c);
        return 2;
    }
    return 0;
}
"""

FUNCTIONS = ["qg_read_temperature", "qg_get_capacity", "qg_follow_full_uah", "qg_follow_vbat",
             "qg_follow_get"]


def core_function(source, name):
    """A non-static kernel function, from its return type to the closing brace."""
    m = re.search(r"^(?:const )?(?:struct )?\w+ \*?\n?" + name + r"\(", source, re.M)
    if not m:
        sys.exit(f"{name} not found in the source")
    return source[m.start():source.index("\n}\n", m.start()) + 3]


def battery(dts):
    """River's OCV tables as a C battery_info."""
    temps = re.search(r"ocv-capacity-celsius = <([^>]*)>;", dts)
    tables = re.findall(r"ocv-capacity-table-(\d+) = (.*?);", dts, re.S)
    if not temps or not tables:
        sys.exit("no OCV tables in the device tree")
    temps = [int(v.strip("()")) for v in temps[1].split()]
    assert [int(n) for n, _ in tables] == list(range(len(temps))), "tables and temperatures differ"
    out = []
    for n, body in tables:
        rows = ", ".join("{%s, %s}" % r for r in re.findall(r"<(\d+) (\d+)>", body))
        out.append(f"static const struct power_supply_battery_ocv_table ocv{n}[] = {{{rows}}};")
    count = range(len(temps))
    out.append("static struct power_supply_battery_info battery = {\n"
               f"    .ocv_temp = {{{', '.join(map(str, temps))}}},\n"
               f"    .ocv_table = {{{', '.join(f'ocv{n}' for n in count)}}},\n"
               "    .ocv_table_size = {"
               + ", ".join(f"sizeof(ocv{n}) / sizeof(ocv{n}[0])" for n in count) + "},\n};")
    return "\n".join(out)


def program(kernel):
    source, core, fixp, dts = ((kernel / p).read_text() for p in (DRIVER, CORE, FIXP, DTS))
    assert OLD_INFO in follow.MOCKS
    head = source[source.index("/* Peripheral type register */"):
                  source.index("static inline unsigned int qg_raw_to_uv")]
    parts = [follow.MOCKS.replace(OLD_INFO, INFO), head, STUBS]
    parts.append(follow.function(fixp, "fixp_linear_interpolate"))
    parts += [core_function(core, name) for name in (
        "power_supply_ocv2cap_simple", "power_supply_find_ocv2cap_table",
        "power_supply_batinfo_ocv2cap")]
    # In the driver's own order, so that callees come first
    names = sorted(follow.FUNCTIONS + FUNCTIONS,
                   key=lambda name: source.index(follow.function(source, name)))
    parts += [follow.function(source, name) for name in names]
    # The register helpers and boot() of test_follow, without its main
    parts.append(follow.CASES[:follow.CASES.index("int main(")])
    parts += [battery(dts), CASES]
    return "\n".join(parts)


def expect(steps, step, **want):
    got = {key: steps[step][key] for key in want}
    assert got == want, f"{step}: {got}, want {want}"


def check_anchor(s):
    expect(s, "32.0C", ret=0, cap=8, anchors=1)
    expect(s, "33.0C", cap=8, anchors=1)
    expect(s, "17.0C", cap=8, anchors=1)
    # Same voltage, new anchor: the other table gives 12 %, so the checks above mean something
    expect(s, "new-anchor-33.0C", cap=12, anchors=2)
    # The cooling check: a fresh lookup at 17 degC would give 8 %, as at 32 degC
    expect(s, "cooled-17.0C", cap=12, anchors=2)
    # 25 degC stands in for a failed reading, but is not kept for the anchor
    expect(s, "adc-error", cap=8, anchors=3)
    expect(s, "adc-recovered", cap=12, anchors=3)


def check_floor(s):
    expect(s, "floor", ret=0, cap=3, charge_uah=90000, rule=1, empty=0)
    expect(s, "empty-resume", cap=3, charge_uah=90000, rule=1, empty=1)
    expect(s, "read-again", cap=3, rule=1, empty=1)
    expect(s, "good-window", cap=3, rule=1)
    # The floor must not outlive the voltage that justified it
    expect(s, "low-window", cap=0, rule=0)
    expect(s, "floor-again", cap=3, rule=1, anchors=1)
    # 3.45 V is 2 % in the table: the new anchor speaks, not the old floor
    expect(s, "low-anchor", cap=2, rule=0, anchors=2, empty=2)


CHECKS = {
    "anchor-temperature": ("one anchor keeps one percentage while the temperature drifts",
                           check_anchor),
    "floor-empty-resume": ("3 % floor kept over a resume without samples, then released",
                           check_floor),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("kernel", type=Path, nargs="?", default=DEFAULT)
    parser.add_argument("-v", "--verbose", action="store_true", help="print every step")
    args = parser.parse_args()
    if not (args.kernel / DRIVER).is_file():
        print(f"SKIP: {args.kernel / DRIVER} not found")
        return 77
    text = program(args.kernel)
    failed = 0
    with tempfile.TemporaryDirectory() as temp:
        binary = Path(temp) / "anchor_floor"
        (Path(temp) / "anchor_floor.c").write_text(text)
        subprocess.run(["cc", "-Wall", "-Wextra", "-Wno-unused-parameter", "-Wno-unused-function",
                        "-Wno-sign-compare", "-Werror", "-std=gnu11",
                        Path(temp) / "anchor_floor.c", "-o", binary], check=True)
        for case, (title, check) in CHECKS.items():
            run = subprocess.run([binary, case], capture_output=True, text=True)
            if args.verbose:
                print(run.stdout)
            try:
                assert run.returncode == 0, f"harness exit {run.returncode}\n{run.stderr}"
                check(follow.parse(run.stdout))
                print(f"PASS: {title}")
            except AssertionError as e:
                print(f"FAIL: {title}: {e}")
                failed += 1
    print(f"{len(CHECKS) - failed} passed, {failed} failed ({args.kernel})")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
