#!/bin/sh
# SPDX-License-Identifier: MIT
# Phone side of the watchdog bite test (root, BusyBox ash). The PC drives it; see
# devices/river/approvals/river29-watchdog-bite.md.
#   ident                   boot id, uptime and release
#   regs                    charger registers and battery, one read each
#   usb                     USB input voltage in uV
#   mark TEXT               a line in the kernel log
#   kmsg NAME SECONDS       stream the kernel log to stdout, at most SECONDS
#   kmsg-stop               end all streams
#   start ID MODE           load the module in a unit of its own: MODE bite, pet or report
#                           (report = no arm parameter, reads only)
#   load ID MODE            what the unit runs
#   unload                  remove the module if present
set -u
KO=/tmp/river_pmi632_wdog_bite.ko
MOD=river_pmi632_wdog_bite
UNIT=river-bite
Q=/sys/class/power_supply/qcom-qg
REGS=/sys/kernel/debug/regmap/0-02/registers

usb() {
	for f in /sys/bus/iio/devices/iio:device*/in_voltage_usb_in_v_div_16_input; do
		[ -r "$f" ] && { cat "$f"; return; }
	done
	echo X
}
mark() { echo "river-bite-run $*" > /dev/kmsg; }
val() { x=$(cat "$1" 2>/dev/null); echo "${x:-X}"; }
sampler() { # one line a second in the kernel log, so both streams carry it
	while :; do
		echo "river-bite-battery i=$(val $Q/current_now) v=$(val $Q/voltage_now) temp=$(val $Q/temp) usb=$(usb)" > /dev/kmsg
		sleep 1
	done
}

case ${1:-} in
ident)
	echo "boot=$(cat /proc/sys/kernel/random/boot_id) uptime=$(cut -d' ' -f1 /proc/uptime) release=$(uname -r)" ;;
regs)
	[ ! -d /sys/module/qcom_smbx ] || { echo "charger module present" >&2; exit 1; }
	for a in 1004 1005 1006 1007 100d 1010 1042 1051 1060 1061 1067 1068 1069 106a 106b 1070 1072 \
		107d 107e 107f 1090 1092 1093 1094 1095 1096 1097 1098 1099 109a 109b 109c 109d 109e 109f \
		10a0 10a1 10a2 10a3 10c0 1106 1107 1108 110b 1307 1308 1310 1340 1341 1342 1362 1365 1366 \
		1370 1380 1610 1611 1612 1613 1615 1618 1650 1651 1652 1653; do
		line=$(dd if=$REGS bs=9 skip=$((0x$a)) count=1 2>/dev/null)
		case $line in
		"$a: "[0-9a-f][0-9a-f]) echo "$line" ;;
		*) echo "could not read register $a" >&2; exit 1 ;;
		esac
	done
	for p in voltage_now current_now temp; do echo "$p $(val $Q/$p)"; done ;;
usb) usb ;;
mark) shift; mark "$*" ;;
kmsg)
	timeout "$3" cat /dev/kmsg &
	echo $! > "/tmp/river-bite-kmsg.$2.pid"
	wait ;;
kmsg-stop)
	for f in /tmp/river-bite-kmsg.*.pid; do
		[ -r "$f" ] && kill "$(cat "$f")" 2>/dev/null
		rm -f "$f"
	done
	exit 0 ;;
start)
	case $3 in bite | pet | report) ;; *) exit 2 ;; esac
	[ ! -d /sys/module/$MOD ] || { echo "module already loaded" >&2; exit 1; }
	exec systemd-run --unit=$UNIT --collect -p RuntimeMaxSec=120 -p TimeoutStopSec=30 \
		systemd-inhibit --what=sleep:idle --who=river-bite --why="watchdog test" --mode=block \
		sh "$0" load "$2" "$3" ;;
load)
	mark "$2 start mode=$3"
	sampler & s=$!
	sleep 2
	case $3 in
	report) insmod $KO; rc=$?; sleep 8 ;;
	*) insmod $KO arm=1 mode="$3"; rc=$? ;;
	esac
	sleep 2
	kill $s
	mark "$2 exit rc=$rc" ;;
unload)
	if systemctl is-active -q $UNIT; then echo "still running" >&2; exit 1; fi
	[ ! -d /sys/module/$MOD ] || rmmod $MOD ;;
*) echo "usage: see the header" >&2; exit 2 ;;
esac
