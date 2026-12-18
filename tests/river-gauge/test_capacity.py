#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Compile the kernel's capacity calculation against recorded River counters."""
import argparse
from pathlib import Path
import re
import subprocess
import tempfile

MOCKS = r"""
#include <assert.h>
#include <stdbool.h>
#include <errno.h>
#include <stdint.h>
#include <stddef.h>
typedef int64_t s64;
typedef int64_t ktime_t;
#define lockdep_assert_held(lock) ((void)0)
#define div_s64(a,b) ((a) / (b))
#define clamp(a,l,h) ((a) < (l) ? (l) : (a) > (h) ? (h) : (a))
#define clamp_t(t,a,l,h) clamp(a,l,h)
#define max_t(t,a,b) ((a) > (b) ? (a) : (b))
struct qg_follow {
    s64 uams, mean_ua;
    ktime_t last;
    unsigned int vavg_uv, v_rule, v_rule_uv;
    bool have_mean;
};
struct battery_info { int charge_full_design_uah; };
struct qcom_qg { struct qg_follow follow; struct battery_info *batt_info; };
static int base = 73, learned = 3047000;
static int qg_get_capacity(struct qcom_qg *qg, int *value)
{
    (void)qg;
    *value = base;
    return base < 0 ? -ENODATA : 0;
}
static int qg_get_charge_full(struct qcom_qg *qg, int *value)
{
    (void)qg;
    *value = learned;
    return learned < 0 ? -ENODATA : 0;
}
"""

CHECKS = r"""
int main(void)
{
    struct battery_info battery = { 3000000 };
    struct qcom_qg gauge = { .batt_info = &battery };
    int cap, charge;
    /* 2026-12-10 River3: initial, awake, extended awake, after sleep. */
    const int counter[] = { 0, -19672, -154640, -176370 };
    const int expected[] = { 73, 72, 68, 67 };
    for (int i = 0; i < 4; i++) {
        gauge.follow.uams = counter[i] * 3600000LL;
        assert(qg_follow_get(&gauge, &charge, &cap, true) == 0);
        assert(cap == expected[i]);
        assert(charge == 2224310 + counter[i]);
    }
    gauge.follow.uams = 4000000LL * 3600000;
    assert(!qg_follow_get(&gauge, &charge, &cap, true));
    assert(cap == 100 && charge == learned);
    gauge.follow.uams = -4000000LL * 3600000;
    assert(!qg_follow_get(&gauge, &charge, &cap, true));
    assert(cap == 0 && charge == 0);
    gauge.follow.have_mean = true;
    gauge.follow.mean_ua = -400000;
    gauge.follow.vavg_uv = 3450000;
    assert(!qg_follow_get(&gauge, &charge, &cap, false));
    assert(cap == 3 && gauge.follow.v_rule == 1);
    gauge.follow.vavg_uv = 3299999;
    assert(!qg_follow_get(&gauge, &charge, &cap, false));
    assert(cap == 0 && gauge.follow.v_rule == 2);
    learned = 8000000;
    assert(qg_follow_full_uah(&gauge) == 3000000);
    learned = -1;
    assert(qg_follow_full_uah(&gauge) == 3000000);
    gauge.follow.have_mean = true;
    gauge.follow.vavg_uv = 4000000;
    s64 counted_charge = gauge.follow.uams;
    qg_follow_discard(&gauge.follow, 1234);
    assert(gauge.follow.last == 1234);
    assert(!gauge.follow.have_mean && gauge.follow.vavg_uv == 0);
    assert(gauge.follow.uams == counted_charge);
    base = -1;
    assert(qg_follow_get(&gauge, &charge, &cap, false) == -ENODATA);
}
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kernel", type=Path)
    source = (parser.parse_args().kernel / "drivers/power/supply/qcom_qg.c").read_text()
    constants = re.findall(r"^#define QG_FOLLOW_(?:FLOOR_UV|EMPTY_UV|FLOOR_PCT|R_MOHM)\s+\d+", source, re.M)
    start = source.index("static int qg_follow_full_uah(")
    end = source.index("static bool qg_follow_update(", start)
    discard = source[source.index("static void qg_follow_discard("):
                     source.index("static int qg_follow_sample(")]
    program = "\n".join([MOCKS, *constants, discard, source[start:end], CHECKS])
    with tempfile.TemporaryDirectory() as temp:
        binary = Path(temp) / "capacity"
        subprocess.run(["cc", "-Wall", "-Wextra", "-Werror", "-std=c11", "-x", "c",
                        "-", "-o", binary], input=program, text=True, check=True)
        subprocess.run([binary], cwd=temp, check=True)
    print("PASS: River3 capacity replay, saturation, load compensation, fallback, discarded windows and missing OCV")


if __name__ == "__main__":
    main()
