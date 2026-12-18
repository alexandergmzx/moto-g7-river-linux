#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Check the diagnostic's register access and cleanup against fake I/O."""

from pathlib import Path
import subprocess
import tempfile

source = Path(__file__).with_name("river_pmi632_watchdog.c").read_text()
diagnostic = source[source.index("#define PMI632_CHARGE_ENABLE"):source.index("static int __init")]
start = diagnostic.index("module_param(")
end = diagnostic.index("static int river_watchdog_observe")
diagnostic = diagnostic[:start] + "static bool observe;\n" + diagnostic[end:]

mocks = r"""
#include <assert.h>
#include <stdbool.h>
#include <errno.h>
#define BIT(n) (1u << (n))
#include <stdio.h>
#define pr_info(...) printf(__VA_ARGS__)
#define pr_warn(...) ((void)0)
#define pr_err(...) ((void)0)
struct regmap { int unused; };
struct device_node { int unused; };
typedef int atomic_t;
#define ATOMIC_INIT(value) (value)
#define atomic_read(value) (*(value))
typedef long long ktime_t;
#define ktime_get_boottime() ((ktime_t)sleeps * 250)
#define ktime_add_ms(time, ms) ((time) + (ms))
#define ktime_before(now, deadline) ((now) < (deadline))
static atomic_t *irq_count;
static unsigned int irq_enable;
static bool fail_unmask, fail_mask, raise_irq;

static int river_watchdog_request_irq(struct device_node *parent, atomic_t *count)
{
    (void)parent;
    assert(!irq_count);
    irq_count = count;
    if (!fail_unmask)
        irq_enable = 2;
    return 19;
}

static void free_irq(int irq, atomic_t *count)
{
    assert(irq == 19 && count == irq_count);
    irq_count = 0;
    if (!fail_mask)
        irq_enable = 0;
}
static unsigned int charge, pending, control, writes, sleeps;
static unsigned int usb = 0x10, realtime, config = 0x8f, config_writes;
static bool fail_config, fail_config_restore;
static unsigned int usb_return_sample = 2;
static bool cycle_usb, raise_live_bark, raise_bark, interrupt_sleep, fail_start, fail_restore;

static int regmap_read(struct regmap *map, unsigned int addr, unsigned int *value)
{
    (void)map;
    switch (addr) {
    case 0x1042: *value = charge; break;
    case 0x1310: *value = usb; break;
    case 0x1610: *value = realtime; break;
    case 0x1611: case 0x1612: *value = 2; break;
    case 0x1613: *value = 0; break;
    case 0x1615: *value = irq_enable; break;
    case 0x1618: *value = pending; break;
    case 0x1651: *value = control; break;
    case 0x1653: *value = config; break;
    default: assert(0);
    }
    return 0;
}

static int regmap_update_bits(struct regmap *map, unsigned int addr,
                              unsigned int mask, unsigned int value)
{
    (void)map;
    if (addr == 0x1653) {
        assert(mask == 0x0c);
        config_writes++;
        if (value && fail_config_restore)
            return -EIO;
        config = (config & ~mask) | (value & mask);
        return !value && fail_config ? -EIO : 0;
    }
    assert(addr == 0x1651 && mask == 0x42);
    writes++;
    if (!value && fail_restore)
        return -EIO;
    control = (control & ~mask) | (value & mask);
    return value && fail_start ? -EIO : 0;
}

static int msleep_interruptible(unsigned int ms)
{
    assert(ms == 250);
    sleeps++;
    if (cycle_usb && (sleeps == 1 || sleeps == usb_return_sample))
        usb = sleeps == 1 ? 0 : 0x10;
    if (raise_live_bark && sleeps == 2)
        realtime = 2;
    if (raise_irq && sleeps == 2)
        ++*irq_count;
    if (raise_bark)
        pending = 2;
    return interrupt_sleep;
}
"""

checks = r"""
int main(void)
{
    struct regmap map = {0};

    assert(river_watchdog_observe(&map, 0) == 0 && writes == 0);
    observe = true;
    pending = 2;
    assert(river_watchdog_observe(&map, 0) == -EBUSY && writes == 0);
    pending = 0;
    charge = 1;
    assert(river_watchdog_observe(&map, 0) == -EBUSY && writes == 0);

    charge = 0;
    raise_bark = true;
    assert(river_watchdog_observe(&map, 0) == 0 && writes == 2 && control == 0);

    pending = 0;
    raise_bark = false;
    interrupt_sleep = true;
    assert(river_watchdog_observe(&map, 0) == -EINTR && writes == 4 && control == 0);

    interrupt_sleep = false;
    sleeps = 0;
    assert(river_watchdog_observe(&map, 0) == -ETIMEDOUT);
    assert(sleeps == 480 && writes == 6 && control == 0);

    fail_start = true;
    assert(river_watchdog_observe(&map, 0) == -EIO && writes == 8 && control == 0);

    fail_start = false;
    fail_restore = true;
    raise_bark = true;
    assert(river_watchdog_observe(&map, 0) == -EIO && writes == 10 && control == 0x42);

    fail_restore = false;
    raise_bark = false;
    control = pending = 0;
    usb = 0;
    assert(river_watchdog_observe(&map, 0) == -EBUSY && writes == 10);

    usb = 0x10;
    cycle_usb = raise_live_bark = true;
    sleeps = 0;
    assert(river_watchdog_observe(&map, 0) == 0 && writes == 12 && control == 0);
    assert(sleeps == 2 && pending == 0 && realtime == 2);

    raise_live_bark = false;
    raise_irq = true;
    realtime = 0;
    sleeps = 0;
    assert(river_watchdog_observe(&map, 0) == 0 && writes == 14);
    assert(sleeps == 2 && !irq_enable && !irq_count && !control);

    fail_unmask = true;
    assert(river_watchdog_observe(&map, 0) == -EIO && writes == 14);
    assert(!irq_enable && !irq_count && !control);
    fail_unmask = false;
    fail_mask = true;
    sleeps = 0;
    assert(river_watchdog_observe(&map, 0) == -EIO && writes == 16);
    assert(irq_enable == 2 && !irq_count && !control);

    fail_mask = raise_irq = false;
    irq_enable = 0;
    sleeps = 0;
    usb_return_sample = 479;
    assert(river_watchdog_observe(&map, 0) == -ETIMEDOUT);
    assert(sleeps == 479 + 600 && writes == 18 && !irq_enable && !control);

    short_bark = true;
    sleeps = 0;
    usb_return_sample = 2;
    assert(river_watchdog_observe(&map, 0) == -ETIMEDOUT);
    assert(sleeps == 142 && config == 0x8f && config_writes == 2);
    assert(!irq_enable && !control && writes == 20);

    fail_config = true;
    assert(river_watchdog_observe(&map, 0) == -EIO);
    assert(config == 0x8f && config_writes == 4 && writes == 20);
    assert(!irq_enable && !control);

    fail_config = false;
    fail_config_restore = true;
    sleeps = 0;
    assert(river_watchdog_observe(&map, 0) == -EIO);
    assert(config == 0x83 && config_writes == 6 && !irq_enable && !control);
}
"""

with tempfile.TemporaryDirectory() as directory:
    binary = Path(directory) / "watchdog-test"
    subprocess.run(
        ["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-x", "c", "-", "-o", binary],
        input=mocks + diagnostic + checks,
        text=True,
        check=True,
    )
    result = subprocess.run([binary], check=True, capture_output=True, text=True)
    assert "PMIC USB absent at sample 1" in result.stdout
    assert "PMIC USB present at sample 2" in result.stdout
    assert "realtime=02 latched=00 reconnected=1 irq_count=0" in result.stdout
    assert "realtime=00 latched=00 reconnected=1 irq_count=1" in result.stdout

print("PASS: read-only default, stale event, charge guard, USB transitions, live, latched and IRQ bark, IRQ cleanup, timeout, interrupt, short bark, and restore failures")
