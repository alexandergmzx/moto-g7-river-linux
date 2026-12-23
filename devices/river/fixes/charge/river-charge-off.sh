#!/bin/sh
# SPDX-License-Identifier: MIT
# Charging off, without the controller: what systemd runs after river-charge.service ended, however it
# ended. Writes 0 to the driver and reads charge enable (0x1042) back as 0, up to 5 times.
# Exit 1 = not verified. RIVER_ROOT is for the host test.
CTL=${RIVER_ROOT:-}/sys/class/power_supply/pmi632-charger/device/river_confirm
MAP=${RIVER_ROOT:-}/sys/kernel/debug/regmap/0-02/registers
n=0
while [ $n -lt 5 ]; do
	[ ! -w "$CTL" ] || echo 0 > "$CTL" 2>/dev/null
	line=$(dd if="$MAP" bs=9 skip=$((0x1042)) count=1 2>/dev/null)
	case $line in "1042: "[0-9a-f][02468ace]) echo "charging off verified"; exit 0 ;; esac
	n=$((n + 1)); sleep 0.2
done
echo "COULD NOT VERIFY CHARGING OFF: PULL THE CABLE"
exit 1
