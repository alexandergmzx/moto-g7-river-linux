#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Exercise the PMI632 driver's disable and timeout paths with fake I/O."""

import argparse
from pathlib import Path
import re
import subprocess
import tempfile


MOCKS = r"""
#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
#include <errno.h>
#include <stdio.h>
#include <sys/types.h>

#define CHARGING_ENABLE_CMD 0x42
#define CHARGING_ENABLE_CMD_BIT 1
#define PMI632_LOCAL_DISABLE_TRIES 3
#define PMI632_LOCAL_CHECK_MS 5000
#define container_of(p, type, member) ((type *)((char *)(p) - offsetof(type, member)))
#define guard(type) (void)
#define lockdep_assert_held(lock) ((void)(lock))
#define msleep(ms) ((void)(ms))
#define dev_warn(dev, ...) do { if (0) printf(__VA_ARGS__); } while (0)
#define dev_err(dev, ...) ((void)(dev), errors++)
#define dev_info(...) ((void)0)
#define WD_CFG 0x651
#define WDOG_TIMER_EN_BIT 1
#define WDOG_TIMER_EN_ON_PLUGIN_BIT 2
#define dev_err_probe(dev, error, ...) ((void)(dev), (error))
#define FLOAT_VOLTAGE_CFG 0x70
#define FAST_CHARGE_CURRENT_CFG 0x61
#define USBIN_CURRENT_LIMIT_CFG 0x370
#define MSEC_PER_SEC 1000
#define PMI632_LOCAL_BACKSTOP_EXTRA_MS 5000
#define jiffies 0
#define mod_timer(timer, deadline) ((void)(timer), (void)(deadline))
#define smb_local_is_latched(chip) ((chip)->local_latched || smb_local_tripped)
#define timer_delete(timer) ((void)(timer), deletes++)
#define atomic_set(ptr, value) (*(ptr) = (value))
#define atomic_read(ptr) (*(ptr))
#define smb_local_confirm_ms() 20000
#define ktime_get_boottime() now
#define ktime_ms_delta(a, b) ((a) - (b))
#define BATTERY_CHARGER_STATUS_MASK 7
enum {
    SMB5_INHIBIT_CHARGE, SMB5_TRICKLE_CHARGE, SMB5_PRE_CHARGE,
    SMB5_FULLON_CHARGE, SMB5_TAPER_CHARGE, SMB5_TERMINATE_CHARGE,
    SMB5_PAUSE_CHARGE, SMB5_DISABLE_CHARGE,
};
static unsigned int charger_status = SMB5_FULLON_CHARGE;
#define smb_local_check(chip) smb_local_check_charge_state(chip, charger_status)
#define min_t(type, a, b) ((a) < (b) ? (a) : (b))
#define msecs_to_jiffies(ms) (ms)
#define schedule_delayed_work(work, delay) ((void)(work), scheduled = (delay))

typedef long long s64;
struct work_struct { int unused; };
struct smb_saved_reg { unsigned int addr, mask, val; bool irq_cfg; };
struct mock_match_data { bool local_strict; };
typedef int irqreturn_t;
#define IRQ_HANDLED 1
#define BARK_BITE_WDOG_PET 0x643
#define BARK_BITE_WDOG_PET_BIT 1
struct smb_chip {
    void *dev, *chg_psy;
    const struct mock_match_data *match_data;
    int local_num_saved;
    struct smb_saved_reg local_saved[6];
    bool local_charging, local_disable_failed, local_latched;
    unsigned int base;
    int local_lock, local_backstop;
    void *regmap;
    s64 local_confirm;
    struct { struct work_struct work; } local_check_work;
};

struct device { struct smb_chip *chip; };
struct device_attribute { int unused; };

#define dev_get_drvdata(dev) ((dev)->chip)

static int kstrtobool(const char *value, bool *result)
{
    if (value[0] != '0' && value[0] != '1')
        return -EINVAL;
    *result = value[0] == '1';
    return 0;
}

static bool smb_local_tripped, write_fails, read_fails, stuck;
static unsigned int enabled = 1;
static int writes, reads, deletes, errors, scheduled;
static s64 now;
static unsigned int pets, notifications, enable_writes;
static bool ignore_enable;

static void power_supply_changed(void *supply)
{
    (void)supply;
    notifications++;
}

static int regmap_write(void *map, unsigned int address, unsigned int value)
{
    (void)map;
    assert(address == 0x1643 && value == 1);
    pets++;
    return 0;
}
static unsigned int registers[0x400];
static unsigned int restore_error_address, watchdog_config;
static bool watchdog_read_fails;

static int regmap_update_bits(void *map, unsigned int address,
                             unsigned int mask, unsigned int value)
{
    (void)map;
    if (address != 0x1042) {
        assert(address >= 0x1000 && address < 0x1400);
        if (address == restore_error_address)
            return -EIO;
        unsigned int *reg = &registers[address - 0x1000];
        *reg = (*reg & ~mask) | (value & mask);
        return 0;
    }
    assert(mask == 1 && value <= 1);
    if (value) {
        enable_writes++;
        if (!ignore_enable)
            enabled = 1;
        return 0;
    }
    writes++;
    if (write_fails)
        return -EIO;
    if (!stuck)
        enabled = 0;
    return 0;
}

static int regmap_read(void *map, unsigned int address, unsigned int *value)
{
    (void)map;
    if (address == 0x1651) {
        if (watchdog_read_fails)
            return -EIO;
        *value = watchdog_config;
        return 0;
    }
    if (address != 0x1042) {
        assert(address >= 0x1000 && address < 0x1400);
        *value = registers[address - 0x1000];
        return 0;
    }
    reads++;
    if (read_fails)
        return -EIO;
    *value = enabled;
    return 0;
}
#define smb_local_read(chip, addr, val) regmap_read((chip)->regmap, (chip)->base + (addr), (val))

"""

CHECKS = r"""
int main(void)
{
    struct smb_chip chip = { .base = 0x1000, .local_charging = true };
    struct work_struct *work = &chip.local_check_work.work;

    assert(smb_local_check_watchdog(&chip) == 0);
    watchdog_config = WDOG_TIMER_EN_BIT;
    assert(smb_local_check_watchdog(&chip) == -EBUSY);
    watchdog_config = WDOG_TIMER_EN_ON_PLUGIN_BIT;
    assert(smb_local_check_watchdog(&chip) == -EBUSY);
    watchdog_read_fails = true;
    assert(smb_local_check_watchdog(&chip) == -EIO);
    assert(writes == 0);

    now = 19999;
    smb_local_check_work(work);
    assert(scheduled == 1 && !writes && enabled);
    now++;
    smb_local_check_work(work);
    assert(writes == 1 && reads == 2 && deletes == 1);
    assert(!enabled && !chip.local_charging && chip.local_latched);
    assert(smb_local_tripped);

    /* Start an independent session for the register failure cases. */
    chip.local_latched = false;
    smb_local_tripped = false;

    enabled = 1;
    chip.local_charging = true;
    write_fails = true;
    smb_local_check_work(work);
    assert(writes == 4 && reads == 2 && deletes == 1);
    assert(chip.local_disable_failed && enabled && chip.local_latched);

    smb_local_check_work(work);
    assert(writes == 7 && scheduled == 5000);
    write_fails = false;
    read_fails = true;
    smb_local_check_work(work);
    assert(writes == 10 && reads == 5 && deletes == 1);
    assert(chip.local_disable_failed);

    read_fails = false;
    enabled = 1;
    stuck = true;
    smb_local_check_work(work);
    assert(writes == 13 && reads == 8);
    assert(chip.local_disable_failed && deletes == 1);

    chip.local_saved[0] = (struct smb_saved_reg){ FLOAT_VOLTAGE_CFG, 0xff, 0x3c, false };
    chip.local_num_saved = 1;
    stuck = false;
    smb_local_check_work(work);
    assert(writes == 14 && reads == 9 && deletes == 2);
    assert(!enabled && !chip.local_disable_failed && !chip.local_charging);
    assert(registers[FLOAT_VOLTAGE_CFG] == 0x3c);

    chip.local_saved[1] = (struct smb_saved_reg){ FAST_CHARGE_CURRENT_CFG, 0xff, 0x14, false };
    chip.local_saved[2] = (struct smb_saved_reg){ USBIN_CURRENT_LIMIT_CFG, 0xff, 0x0a, false };
    chip.local_saved[3] = (struct smb_saved_reg){ 0x20, 0x0f, 0xa4, false };
    chip.local_saved[4] = (struct smb_saved_reg){ 0x21, 0xff, 0x11, true };
    chip.local_saved[5] = (struct smb_saved_reg){ CHARGING_ENABLE_CMD, 1, 1, false };
    chip.local_num_saved = 6;
    registers[0x20] = 0xa9;
    registers[FLOAT_VOLTAGE_CFG] = 0;
    smb_local_restore(&chip, false, false);
    assert(registers[FLOAT_VOLTAGE_CFG] == 0);
    assert(registers[FAST_CHARGE_CURRENT_CFG] == 0);
    assert(registers[USBIN_CURRENT_LIMIT_CFG] == 0);
    assert(registers[0x20] == 0xa4 && registers[0x21] == 0);

    restore_error_address = 0x1000 + FAST_CHARGE_CURRENT_CFG;
    int errors_before = errors;
    smb_local_restore(&chip, true, true);
    assert(errors == errors_before + 2);
    assert(registers[FLOAT_VOLTAGE_CFG] == 0x3c);
    assert(registers[FAST_CHARGE_CURRENT_CFG] == 0);
    assert(registers[USBIN_CURRENT_LIMIT_CFG] == 0x0a);
    assert(registers[0x21] == 0x11 && !enabled);

    /* A late heartbeat may arrive before the scheduled check has run. */
    struct device dev = { &chip };
    struct device_attribute attr = { 0 };
    chip.local_num_saved = 0;
    chip.local_latched = false;
    smb_local_tripped = false;
    chip.local_charging = true;
    enabled = 1;
    assert(river_confirm_store(&dev, &attr, "1", 1) == -ETIMEDOUT);
    assert(!enabled && chip.local_latched && smb_local_tripped);
    assert(river_confirm_store(&dev, &attr, "1", 1) == -EPERM);

    struct mock_match_data match = { .local_strict = true };
    chip.match_data = &match;
    chip.local_latched = false;
    smb_local_tripped = false;
    chip.local_charging = true;
    enabled = 1;
    assert(smb_handle_wdog_bark(0, &chip) == IRQ_HANDLED);
    assert(!pets && !notifications && !enabled && chip.local_latched);
    assert(smb_local_tripped);

    match.local_strict = false;
    assert(smb_handle_wdog_bark(0, &chip) == IRQ_HANDLED);
    assert(pets == 1 && notifications == 1);

    chip.local_latched = false;
    smb_local_tripped = false;
    chip.local_charging = true;
    chip.local_confirm = now;
    enabled = 0;
    assert(river_confirm_store(&dev, &attr, "1", 1) == -EIO);
    assert(!enabled && chip.local_latched && !enable_writes);
    assert(river_confirm_store(&dev, &attr, "1", 1) == -EPERM);

    chip.local_latched = false;
    smb_local_tripped = false;
    ignore_enable = true;
    assert(river_confirm_store(&dev, &attr, "1", 1) == -EIO);
    assert(!enabled && chip.local_latched && enable_writes == 1);

    /* Never accept a new session when the PMIC already reports charging. */
    chip.local_latched = false;
    smb_local_tripped = false;
    ignore_enable = false;
    enabled = 1;
    assert(river_confirm_store(&dev, &attr, "1", 1) == -EIO);
    assert(!enabled && chip.local_latched && enable_writes == 1);

    /* A periodic check must also latch a cutoff without a new confirmation. */
    chip.local_latched = false;
    smb_local_tripped = false;
    chip.local_confirm = now;
    chip.local_charging = true;
    assert(!enabled);
    smb_local_check_work(&chip.local_check_work.work);
    assert(!chip.local_charging && chip.local_latched && !enabled);
    assert(enable_writes == 1);

    /* Termination ends the software session without a percentage threshold. */
    chip.local_latched = false;
    smb_local_tripped = false;
    chip.local_charging = true;
    chip.local_confirm = now;
    enabled = 1;
    charger_status = 0x40 | SMB5_TERMINATE_CHARGE;
    smb_local_check_work(&chip.local_check_work.work);
    assert(!chip.local_charging && chip.local_latched && !enabled);
    assert(river_confirm_store(&dev, &attr, "1", 1) == -EPERM);
    assert(!smb_local_check_charge_state(&chip, SMB5_DISABLE_CHARGE));
    chip.local_charging = true;
    assert(smb_local_check_charge_state(&chip, SMB5_INHIBIT_CHARGE) == -EIO);
    assert(!smb_local_check_charge_state(&chip, SMB5_TAPER_CHARGE));
}
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kernel", type=Path)
    source = (parser.parse_args().kernel / "drivers/power/supply/qcom_smbx.c").read_text()
    functions = []
    for name in ("smb_local_check_watchdog", "smb_local_disable", "smb_local_latch", "smb_local_restore", "smb_local_stop",
                 "smb_local_pause", "smb_local_check_charge_state", "smb_local_verify_enable", "smb_local_guard", "smb_local_check_work", "river_confirm_store", "smb_handle_wdog_bark"):
        match = re.search(rf"^static (?:int|void|ssize_t|irqreturn_t) {name}\([^;]*?\n\{{.*?^\}}", source, re.M | re.S)
        if match is None:
            raise SystemExit(f"Missing driver function smb_local_{name}")
        functions.append(match.group())

    with tempfile.TemporaryDirectory() as directory:
        binary = Path(directory) / "test"
        subprocess.run(
            ["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-Wno-unused-parameter", "-x", "c", "-", "-o", binary],
            input="\n".join([MOCKS, *functions, CHECKS]),
            text=True,
            check=True,
        )
        subprocess.run([binary], check=True, cwd=directory)

    print("PASS: termination stop, charge-command readback, watchdog handover and bark handling, late confirmation rejection, latched timeout, failed write/read, stuck enable bit, verified retry, register restoration")


if __name__ == "__main__":
    main()
