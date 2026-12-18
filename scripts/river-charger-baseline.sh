#!/bin/sh
# SPDX-License-Identifier: MIT
# Read the River PMI632 handover state on the phone. Requires root and debugfs.
set -eu

registers=/sys/kernel/debug/regmap/0-02/registers
gauge=/sys/class/power_supply/qcom-qg

if [ -d /sys/module/qcom_smbx ]; then
    echo "Expected the charger module to be absent" >&2
    exit 1
fi

read_register() {
    if ! line=$(dd if="$registers" bs=9 skip="$((0x$1))" count=1 2>/dev/null); then
        printf 'Could not read register %s\n' "$1" >&2
        return 1
    fi
    case "$line" in
        "$1: "[0-9a-fA-F][0-9a-fA-F]) printf '%s\n' "${line#*: }" ;;
        *) printf 'Unexpected register record for %s\n' "$1" >&2; return 1 ;;
    esac
}

watch_registers() {
    case "$1" in
        ''|*[!0-9]*|0*) echo "Sample count must be 1 to 120" >&2; return 2 ;;
    esac
    if [ "$1" -gt 120 ]; then
        echo "Sample count must be 1 to 120" >&2
        return 2
    fi
    printf 'uptime_s charge_cmd usb_rt misc_rt misc_irq_enable misc_latched watchdog_control watchdog_config\n'
    remaining=$1
    while [ "$remaining" -gt 0 ]; do
        if [ -d /sys/module/qcom_smbx ]; then
            echo "Charger module appeared during observation" >&2
            return 1
        fi
        read -r uptime unused < /proc/uptime
        charge=$(read_register 1042)
        usb=$(read_register 1310)
        realtime=$(read_register 1610)
        irq_enable=$(read_register 1615)
        latched=$(read_register 1618)
        control=$(read_register 1651)
        config=$(read_register 1653)
        printf '%s %s %s %s %s %s %s %s\n' "$uptime" "$charge" "$usb" "$realtime" "$irq_enable" "$latched" "$control" "$config"
        if [ "$((0x$charge & 1))" -ne 0 ]; then
            echo "Charge enable set during watchdog observation" >&2
            return 1
        fi
        remaining=$((remaining - 1))
        if [ "$remaining" -gt 0 ]; then
            sleep 1
        fi
    done
}

case "$#" in
    0) ;;
    2) if [ "$1" = --watch ]; then watch_registers "$2"; exit; fi
       echo "Usage: $0 [--watch samples]" >&2; exit 2 ;;
    *) echo "Usage: $0 [--watch samples]" >&2; exit 2 ;;
esac

printf 'kernel %s\n' "$(uname -r)"
for address in 1004 1005 1006 1007 100d 1010 1042 1051 1061 1070 1090 1310 1340 1370 1610 1611 1612 1613 1615 1618 1650 1651 1652 1653; do
    value=$(read_register "$address")
    printf '%s: %s\n' "$address" "$value"
done

for property in voltage_now current_now temp; do
    value=$(cat "$gauge/$property")
    printf '%s %s\n' "$property" "$value"
done
