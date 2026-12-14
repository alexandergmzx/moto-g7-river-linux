#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Check Madera callback IRQ calls against an unpatched kernel source file."""
from pathlib import Path
import argparse
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]
SOURCE = Path('drivers/irqchip/irq-madera.c')
PATCH = ROOT / 'patches/madera/0001-balance-wake-irq.patch'

# Compile only the system sleep callbacks. Record outgoing IRQ calls, leaving
# the kernel's IRQ policy and the actual controller to the hardware test.
PRELUDE = r"""
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <assert.h>

struct device { struct device *parent; };
struct madera { int irq; };
struct irq_data { bool enabled_by_pm; };
static struct madera codec = { .irq = 17 };
static struct irq_data data;
static char calls[16];
static struct madera *dev_get_drvdata(struct device *p)
{
    assert(p);
    return &codec;
}
#define dev_dbg(...) ((void)0)
#define irq_get_irq_data(n) (assert((n) == codec.irq), &data)
#define irqd_is_enabled_on_suspend(d) ((d)->enabled_by_pm)
#define disable_irq(n) do { assert((n) == codec.irq); strcat(calls, "D"); } while (0)
#define enable_irq(n) do { assert((n) == codec.irq); strcat(calls, "E"); } while (0)
"""
CHECK = r"""
int main(void)
{
    struct device parent = {0}, dev = { .parent = &parent };
    int failed = 0;
    for (int i = 0; i < 3; ++i) {
        const char *expected = i == 0 ? "DEDE" : "DE";
        calls[0] = 0;
        assert(!madera_suspend(&dev));
        if (i != 2) { /* Last case: suspend aborted before noirq. */
            data.enabled_by_pm = i == 1;
            assert(!madera_suspend_noirq(&dev));
            assert(!madera_resume_noirq(&dev));
            data.enabled_by_pm = false;
        }
        assert(!madera_resume(&dev));
        if (strcmp(calls, expected)) {
            printf("case %d expected %s got %s\n", i, expected, calls);
            failed = 1;
        }
    }
    return failed;
}
"""


def check(work):
    text = (work / SOURCE).read_text()
    start = text.index('static int madera_suspend(')
    callbacks = text[start:text.index('#endif', start)]
    subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-x', 'c',
                    '-', '-o', 'check'], input=PRELUDE + callbacks + CHECK,
                   cwd=work, text=True, check=True)
    return subprocess.run(['./check'], cwd=work, text=True, capture_output=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('kernel', type=Path, help='unpatched v7.1.3-r0 or X03 tree')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        (work / SOURCE).parent.mkdir(parents=True)
        (work / SOURCE).write_bytes((args.kernel / SOURCE).read_bytes())
        before = check(work)
        if before.returncode != 1 or before.stdout.strip() != 'case 1 expected DE got DEDE':
            raise SystemExit('Unexpected baseline: ' + before.stdout + before.stderr)
        print('Baseline reproduced the extra enable/disable pair')
        subprocess.run(['git', 'apply', '--whitespace=error', PATCH], cwd=work, check=True)
        after = check(work)
        if after.returncode:
            raise SystemExit(after.stdout + after.stderr)
        print('PASS: ordinary IRQ, core-managed wake IRQ, suspend aborted before noirq')


if __name__ == '__main__':
    main()
