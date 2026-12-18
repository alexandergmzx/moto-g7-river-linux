#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Check the recovery module's reads, writes and refusals against fake registers."""
from pathlib import Path
import subprocess
import tempfile

source = Path(__file__).with_name("river_pmi632_wdog_restore.c").read_text()
body = source[source.index("#define PMI632_CHARGE_ENABLE"):source.index("static int __init")]
body = body.replace(body[body.index("module_param("):body.index("static int river_wdog_restore")],
                    "static bool apply;\n")

mocks = r"""
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdio.h>
#define BIT(n) (1u << (n))
#define pr_info(...) printf(__VA_ARGS__)
struct regmap { int unused; };
static unsigned int reg[0x2000];
static int writes, fail_write_at;
static int regmap_read(struct regmap *m, unsigned int a, unsigned int *v)
{ (void)m; assert(a == 0x1042 || a == 0x1615 || a == 0x1651 || a == 0x1653); *v = reg[a]; return 0; }
static int regmap_update_bits(struct regmap *m, unsigned int a, unsigned int mask, unsigned int v)
{
    (void)m;
    assert((a == 0x1651 && mask == 0x42 && v == 0) || (a == 0x1653 && mask == 0x0c && v == 0x0c));
    if (++writes == fail_write_at) return -EIO;
    reg[a] = (reg[a] & ~mask) | (v & mask);
    return 0;
}
static int regmap_write(struct regmap *m, unsigned int a, unsigned int v)
{
    (void)m;
    assert(a == 0x1616 && v == 2);
    if (++writes == fail_write_at) return -EIO;
    reg[0x1615] &= ~v;
    return 0;
}
static void set(unsigned c, unsigned ctl, unsigned cfg, unsigned en)
{ reg[0x1042] = c; reg[0x1651] = ctl; reg[0x1653] = cfg; reg[0x1615] = en; writes = 0; fail_write_at = 0; }
"""

checks = r"""
int main(void)
{
    struct regmap m;
    set(0, 0x42, 0x83, 2);                 /* read-only by default */
    assert(river_wdog_restore(&m) == 0 && writes == 0 && reg[0x1651] == 0x42);
    apply = true;
    set(1, 0x42, 0x83, 2);                 /* charge enable set: refuse, no write */
    assert(river_wdog_restore(&m) == -EBUSY && writes == 0);
    set(0, 0x42, 0x83, 2);                 /* full leftover state */
    assert(river_wdog_restore(&m) == 0 && writes == 3);
    assert(reg[0x1651] == 0 && reg[0x1653] == 0x8f && reg[0x1615] == 0);
    set(0, 0, 0x8f, 0);                    /* nothing changed: no write */
    assert(river_wdog_restore(&m) == 0 && writes == 0);
    set(0, 0x40, 0x8f, 0);                 /* only one bit left over */
    assert(river_wdog_restore(&m) == 0 && writes == 1 && reg[0x1651] == 0);
    set(0, 0x42, 0x83, 2); fail_write_at = 1;   /* failed write is reported */
    assert(river_wdog_restore(&m) == -EIO && reg[0x1653] == 0x83);
    set(0, 0, 0x83, 0);
    assert(river_wdog_restore(&m) == 0 && writes == 1 && reg[0x1653] == 0x8f);
    puts("restore host test: all cases passed");
    return 0;
}
"""

with tempfile.TemporaryDirectory() as d:
    c = Path(d) / "t.c"
    c.write_text(mocks + body + checks)
    subprocess.run(["cc", "-Wall", "-Werror", "-Wno-unused-function", "-o", str(Path(d) / "t"), str(c)], check=True)
    subprocess.run([str(Path(d) / "t")], check=True)
