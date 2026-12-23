#!/bin/sh
# SPDX-License-Identifier: MIT
# Phone side of the charge-reset test (root, BusyBox ash). The PC drives it; see
# devices/river/approvals/river29-charge-reset.md.
#   regs                    charger registers and battery, one read each. Never the USB voltage: that
#                           read restarts the charger's input; 0x1310 bit 4 shows the cable
#   pon                     raw power-on/reset reason bytes of both power chips (reads only)
#   pstore ID               this run's lines from the saved kernel logs, after a reset
#   mark TEXT               a line in the kernel log
#   kmsg NAME SECONDS       stream the kernel log to stdout, at most SECONDS
#   kmsg-stop               end all streams
#   start ID KIND           load the module in a unit of its own: report (reads only), or crash,
#                           reboot or power (CHARGING, then that reset). These three need a
#                           one-use pass for this ID, kind and boot, which the PC writes only
#                           after it has checked the records.
#   load ID KIND            what the unit runs
#   cleanup                 remove the module
#   sitting-on SECONDS      as in step 2 (watchdog cutoff): an idle and sleep blocker for SECONDS (a
#                           unit of its own, nothing saved to disk), then the screen off by command
#   sitting-check           panel state and blocker; fails unless the screen is off and the
#                           blocker holds
#   sitting-off             screen back on, blocker ended (a restart also clears both)
# RIVER_ROOT is for the host test only.
set -u
S=${RIVER_ROOT:-}
KO=$S/tmp/river_pmi632_charge_reset.ko
MOD=river_pmi632_charge_reset
UNIT=river-charge-reset
PASS=$S/tmp/river-charge-reset-pass
ARMED=$S/run/river-charge-reset-armed
Q=$S/sys/class/power_supply/qcom-qg
MAPS=$S/sys/kernel/debug/regmap
KMSG=$S/dev/kmsg

mark() { echo "river-charge-reset-run $*" > "$KMSG"; }
val() { x=$(cat "$1" 2>/dev/null); echo "${x:-X}"; }
reg() { dd if="$MAPS/$1/registers" bs=9 skip=$((0x$2)) count=1 2>/dev/null; }     # MAP ADDRESS
panel_state() { # bl_power/brightness of each backlight, comma-separated; "none" without one.
	# Never actual_brightness: reading it reaches the panel and caused display errors.
	p=""
	for b in "$S"/sys/class/backlight/*; do
		[ -d "$b" ] || continue
		p="$p${p:+,}$(val "$b/bl_power")/$(val "$b/brightness")"
	done
	echo "${p:-none}"
}
panel_off() { # at least one backlight, and every one powered down (bl_power 1 to 4; 4 seen on river)
	st=$(panel_state)
	[ "$st" != none ] || return 1
	for x in $(echo "$st" | tr , ' '); do
		case ${x%%/*} in [1-4]) ;; *) return 1 ;; esac
	done
}
SIT=river-reset-sitting
powersave() { # 3 = screen off, 0 = on, in the user's graphical session
	runuser -u user -- env XDG_RUNTIME_DIR=/run/user/10000 \
		DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/10000/bus timeout 10 \
		busctl --user set-property org.gnome.Mutter.DisplayConfig /org/gnome/Mutter/DisplayConfig \
		org.gnome.Mutter.DisplayConfig PowerSaveMode i "$1"
}
blocker_on() { systemctl is-active -q $SIT && systemd-inhibit --list --no-legend 2>/dev/null | grep -q "$SIT"; }
pass_ok() { # ID KIND: one use, this run, this boot, and a kernel whose oops runs the panic stop
	want="$1 $2 $(cat "$S/proc/sys/kernel/random/boot_id")"
	got=$(cat "$PASS" 2>/dev/null); rm -f "$PASS"
	[ -n "$got" ] && [ "$got" = "$want" ] || { echo "no pass for this run" >&2; return 1; }
	[ "$(cat "$S/proc/sys/kernel/panic_on_oops")" = 1 ] || { echo "panic_on_oops is not 1" >&2; return 1; }
}

case ${1:-} in
regs)
	[ ! -d "$S/sys/module/qcom_smbx" ] || { echo "charger module present" >&2; exit 1; }
	echo "panic_on_oops $(val "$S/proc/sys/kernel/panic_on_oops")"
	for a in 1004 1005 1006 1007 100d 1010 1042 1051 1060 1061 1067 1068 1069 106a 106b 1070 1072 \
		107d 107e 107f 1090 1092 1093 1094 1095 1096 1097 1098 1099 109a 109b 109c 109d 109e 109f \
		10a0 10a1 10a2 10a3 10c0 1106 1107 1108 110b 1211 1212 1213 1215 1282 1307 1308 1310 1311 \
		1312 1313 1315 1340 1341 1342 1362 1365 1366 1370 1380 1610 1611 1612 1613 1615 1618 1650 \
		1651 1652 1653; do
		line=$(reg 0-02 $a)
		case $line in
		"$a: "[0-9a-f][0-9a-f]) echo "$line" ;;
		*) echo "could not read register $a" >&2; exit 1 ;;
		esac
	done
	for p in voltage_now current_now temp health capacity; do echo "$p $(val $Q/$p)"; done
	echo "uptime $(cut -d' ' -f1 "$S/proc/uptime" 2>/dev/null)" ;;
pon) # evidence only: not decoded here, and a byte that does not read is no error
	for m in 0-00 0-02; do
		for a in 0808 0809 080a 080b 080c 080d 080e 080f; do
			line=$(reg $m $a)
			case $line in "$a: "*) echo "$m $line" ;; *) echo "$m $a: ??" ;; esac
		done
	done ;;
pstore) # only the module's and the marker lines: old logs can hold anything
	for f in $(grep -rlF "river-charge-reset-run $2 " "$S/sys/fs/pstore" "$S/var/lib/systemd/pstore" 2>/dev/null); do
		echo "file ${f##*/}"
		grep -hoE 'river-charge-reset-run .*|river reset: .*|Kernel panic - .*' "$f"
	done ;;
mark) shift; mark "$*" ;;
kmsg)
	timeout "$3" cat "$KMSG" &
	echo $! > "$S/tmp/river-charge-reset-kmsg.$2.pid"
	wait ;;
kmsg-stop)
	for f in "$S"/tmp/river-charge-reset-kmsg.*.pid; do
		[ -r "$f" ] && kill "$(cat "$f")" 2>/dev/null
		rm -f "$f"
	done
	exit 0 ;;
start)
	case ${3:-} in crash | reboot | power) pass_ok "$2" "$3" || exit 1 ;; report) ;; *) exit 2 ;; esac
	[ ! -d "$S/sys/module/$MOD" ] || { echo "module already loaded" >&2; exit 1; }
	[ "$3" = report ] || echo "$2 $3" > "$ARMED"
	# The long press must not put the phone to sleep or open a shutdown.
	exec systemd-run --unit=$UNIT --collect -p RuntimeMaxSec=75 -p TimeoutStopSec=30 \
		systemd-inhibit --what=sleep:idle:handle-power-key --who=river-charge-reset --why="charger test" \
		--mode=block sh "$0" load "$2" "$3" ;;
load)
	if [ "$3" != report ]; then
		got=$(cat "$ARMED" 2>/dev/null); rm -f "$ARMED"
		[ -n "$got" ] && [ "$got" = "$2 $3" ] || { mark "$2 exit rc=refused"; exit 1; }
	fi
	mark "$2 start kind=$3"
	case $3 in
	report) insmod "$KO"; rc=$? ;;
	*)
		sync     # the root file system is in use and this boot ends without an unmount
		old=$(cat "$S/proc/sys/kernel/panic")
		echo -1 > "$S/proc/sys/kernel/panic"     # after a panic: reset at once, not after 10 s
		insmod "$KO" arm=1 kind="$3"; rc=$?
		echo "$old" > "$S/proc/sys/kernel/panic" ;;
	esac
	mark "$2 exit rc=$rc" ;;
cleanup)
	if systemctl is-active -q $UNIT; then echo "still running" >&2; exit 1; fi
	[ ! -d "$S/sys/module/$MOD" ] || rmmod $MOD || exit 1
	rm -f "$PASS" "$ARMED" ;;
sitting-on)
	case ${2:-} in '' | *[!0-9]*) echo "sitting-on needs SECONDS" >&2; exit 2 ;; esac
	systemctl stop $SIT 2> /dev/null
	systemd-run --unit=$SIT --collect -p RuntimeMaxSec=$(($2 + 30)) \
		systemd-inhibit --what=idle:sleep --who=$SIT --why="charging step 3 sitting" --mode=block \
		sleep "$2" || { echo "the blocker did not start" >&2; exit 1; }
	powersave 3 || { systemctl stop $SIT 2> /dev/null; echo "the screen-off call failed; blocker ended" >&2; exit 1; }
	sleep 2
	echo "panel=$(panel_state)" ;;
sitting-check)
	if blocker_on; then k=on; else k=off; fi
	echo "panel=$(panel_state) blocker=$k"
	panel_off || { echo "the screen is not off" >&2; exit 1; }
	[ $k = on ] || { echo "the idle and sleep blocker is not held" >&2; exit 1; } ;;
sitting-off)
	powersave 0; r=$?
	systemctl stop $SIT 2> /dev/null
	sleep 2
	echo "panel=$(panel_state)"
	exit $r ;;
*) echo "usage: see the header" >&2; exit 2 ;;
esac
