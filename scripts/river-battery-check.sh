#!/bin/bash
# SPDX-License-Identifier: MIT
# Read river's battery over SSH (reads only) and judge it by voltage, never by percentage.
# The Linux gauge sets the percentage once at boot and Linux never charges the battery, so
# only the voltage tells the truth. Estimated rest voltage: V_est = V + |I| x 0.25 ohm.
#
# Usage: scripts/river-battery-check.sh [write|start|round]
#   write  (default) before any write to the phone: V_est >= 3.80 V and USB present
#   start  before an unplugged run: V_est >= 3.85 V and the watchdog unit river-battguard active
#   round  before a hands-on round or a load step: V_est >= 3.70 V
# All modes refuse above 42 C battery temperature.
# Exit 0 = go, 1 = refuse, 2 = could not read, 3 = bad usage.
set -uo pipefail
mode=${1:-write}
case $mode in
	write) floor=3800000 ;;
	start) floor=3850000 ;;
	round) floor=3700000 ;;
	*) echo "usage: $0 [write|start|round]"; exit 3 ;;
esac
here=$(cd "$(dirname "$0")/.." && pwd)
OPTS=(-o UserKnownHostsFile="$here/devices/river/.known_hosts" -o IdentitiesOnly=yes
      -i "$HOME/.ssh/id_ed25519" -o ConnectTimeout=5 -o BatchMode=yes)
err=$(mktemp); trap 'rm -f "$err"' EXIT
out=$(ssh "${OPTS[@]}" user@172.16.42.1 '
r() { cat "$1" 2>/dev/null || echo X; }
Q=/sys/class/power_supply/qcom-qg
u=X
for d in /sys/bus/iio/devices/iio:device*; do
	[ -r "$d/in_voltage_usb_in_v_div_16_input" ] && u=$(r "$d/in_voltage_usb_in_v_div_16_input") && break
done
g=$(systemctl is-active river-battguard 2>/dev/null)
echo "$(r $Q/voltage_now) $(r $Q/current_now) $(r $Q/temp) $u $(r $Q/capacity) ${g:-none}"' 2>"$err") \
	|| { echo "battery: could not read over SSH: $(tr '\n' ' ' < "$err")"; exit 2; }
set -- $out
(( $# == 6 )) || { echo "battery: bad reading '$out'"; exit 2; }
v=$1 i=$2 t=$3 u=$4 cap=$5 guard=$6
[[ $v =~ ^[0-9]+$ && $i =~ ^-?[0-9]+$ && $t =~ ^-?[0-9]+$ && $u =~ ^-?[0-9]+$ ]] \
	|| { echo "battery: bad reading '$out'"; exit 2; }
ai=${i#-}
vest=$(( v + ai / 4 ))      # uA x 0.25 ohm = uV / 4
usb=no; (( u >= 4500000 )) && usb=yes
printf 'battery: V %.3f V, I %d mA, V_est %.3f V, temp %.1f C, USB %s (%.2f V), watchdog %s; gauge %s %% (frozen, not used)\n' \
	"$(bc -l <<<"$v/1000000")" $(( i / 1000 )) "$(bc -l <<<"$vest/1000000")" "$(bc -l <<<"$t/10")" \
	$usb "$(bc -l <<<"$u/1000000")" "$guard" "$cap"
if (( t > 420 )); then echo "battery: REFUSE ($mode): battery above 42 C"; exit 1; fi
if (( vest < floor )); then
	printf 'battery: REFUSE (%s): V_est below %.2f V\n' "$mode" "$(bc -l <<<"$floor/1000000")"; exit 1
fi
if [[ $mode == write && $usb != yes ]]; then
	echo "battery: REFUSE (write): no USB power; writes only with the cable in"; exit 1
fi
if [[ $mode == start && $guard != active ]]; then
	echo "battery: REFUSE (start): the watchdog river-battguard is not running"; exit 1
fi
echo "battery: OK ($mode)"
