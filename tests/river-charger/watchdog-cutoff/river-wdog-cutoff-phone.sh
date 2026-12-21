#!/bin/sh
# SPDX-License-Identifier: MIT
# Phone side of the watchdog cutoff test (root, BusyBox ash). The PC drives it; see
# devices/river/approvals/river29-watchdog-cutoff.md.
#   regs                    charger registers and battery, one read each
#   mark TEXT               a line in the kernel log
#   kmsg NAME SECONDS       stream the kernel log to stdout, at most SECONDS
#   kmsg-stop               end all streams
#   start ID MODE           load the module in a unit of its own: report (reads only), pulse
#                           (charging, run A) or pulse-b (charging with Motorola's input settings,
#                           run B). Both pulses need a one-use pass for this ID and this boot,
#                           which the PC writes only after it has checked the records.
#   load ID MODE            what the unit runs
#   trace                   the trace of the last load, then its per-CPU statistics
#   cleanup                 remove the module and the trace setup
#   sitting-on SECONDS      for the sitting: an idle and sleep blocker for SECONDS (a unit of its
#                           own, nothing saved to disk), then the screen off by command
#   sitting-check           panel state and blocker; fails unless the screen is off and the
#                           blocker holds
#   sitting-off             screen back on, blocker ended (a restart also clears both)
# RIVER_ROOT is for the host test only.
set -u
S=${RIVER_ROOT:-}
KO=$S/tmp/river_pmi632_wdog_cutoff.ko
MOD=river_pmi632_wdog_cutoff
UNIT=river-cutoff
PASS=$S/tmp/river-cutoff-pass
Q=$S/sys/class/power_supply/qcom-qg
REGS=$S/sys/kernel/debug/regmap/0-02/registers
TR=$S/sys/kernel/tracing; [ -d $TR/instances ] || TR=$S/sys/kernel/debug/tracing
IN=$TR/instances/river-cutoff
KMSG=$S/dev/kmsg

mark() { echo "river-cutoff-run $*" > "$KMSG"; }
val() { x=$(cat "$1" 2>/dev/null); echo "${x:-X}"; }
usb_file() { # the first readable file of these ADC channels, or a name that never reads
	for f in "$@"; do
		[ -r "$f" ] && { echo "$f"; return; }
	done
	echo /nonexistent
}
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
SIT=river-cutoff-sitting
session() { # run a command in the user's graphical session (as scripts/river-unplugged.sh does)
	runuser -u user -- env XDG_RUNTIME_DIR=/run/user/10000 \
		DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/10000/bus timeout 10 "$@"
}
powersave() { # 3 = screen off, 0 = on
	session busctl --user set-property org.gnome.Mutter.DisplayConfig /org/gnome/Mutter/DisplayConfig \
		org.gnome.Mutter.DisplayConfig PowerSaveMode i "$1"
}
blocker_on() { systemctl is-active -q $SIT && systemd-inhibit --list --no-legend 2>/dev/null | grep -q "$SIT"; }
sampler() { # each reading into the trace; about once a second also into the kernel log
	# (rate-limited), with the panel state. Since 2026-12-21 it never reads the USB input ADC
	# (voltage or current sense): reads of it are the leading suspect for the short input dropouts
	# of 2026-12-20, so usb= and usb_i= read X. The module's samples carry the input state instead
	# (0x1310 plug-in, 0x1107, 0x110b, 0x1110).
	u=/nonexistent c=/nonexistent n=0
	while :; do
		i=$(val $Q/current_now); b=$(val "$u")
		echo "river_cutoff_sample current_ua=$i usb_uv=$b" > $IN/trace_marker
		[ $((n % 4)) -eq 0 ] &&
			echo "river-cutoff-battery i=$i v=$(val $Q/voltage_now) temp=$(val $Q/temp) usb=$b usb_i=$(val "$c") panel=$(panel_state)" > "$KMSG"
		n=$((n + 1))
		sleep 0.25 || sleep 1
	done
}
trace_off() {
	[ ! -d $IN ] || { echo 0 > $IN/tracing_on; rmdir $IN || return 1; }
	! grep -q 'river/river_cutoff_update' $TR/kprobe_events || echo '-:river/river_cutoff_update' >> $TR/kprobe_events
}
trace_on() { # writes to charge enable, every attempt at one, and the markers, on one clock
	trace_off && mkdir $IN && echo 0 > $IN/tracing_on && echo boot > $IN/trace_clock &&
	echo 'reg == 4162 && name == "0-02"' > $IN/events/regmap/regmap_reg_write/filter &&
	echo 1 > $IN/events/regmap/regmap_reg_write/enable &&
	echo 'p:river/river_cutoff_update regmap_write reg=%x1:x32 mask=\1:x32 val=%x2:x32' >> $TR/kprobe_events &&
	echo 'p:river/river_cutoff_update regmap_update_bits_base reg=%x1:x32 mask=%x2:x32 val=%x3:x32' >> $TR/kprobe_events &&
	[ "$(grep -c 'river/river_cutoff_update' $TR/kprobe_events)" = 2 ] &&
	echo 'reg == 4162 && mask & 1' > $IN/events/river/river_cutoff_update/filter &&
	echo 1 > $IN/events/river/river_cutoff_update/enable &&
	echo 1 > $IN/tracing_on
}
pass_ok() { # ID: one use, this run, this boot, and a kernel whose oops runs the panic stop
	want="$1 $(cat "$S/proc/sys/kernel/random/boot_id")"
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
		line=$(dd if="$REGS" bs=9 skip=$((0x$a)) count=1 2>/dev/null)
		case $line in
		"$a: "[0-9a-f][0-9a-f]) echo "$line" ;;
		*) echo "could not read register $a" >&2; exit 1 ;;
		esac
	done
	for p in voltage_now current_now temp health capacity; do echo "$p $(val $Q/$p)"; done ;;
mark) shift; mark "$*" ;;
kmsg)
	timeout "$3" cat "$KMSG" &
	echo $! > "$S/tmp/river-cutoff-kmsg.$2.pid"
	wait ;;
kmsg-stop)
	for f in "$S"/tmp/river-cutoff-kmsg.*.pid; do
		[ -r "$f" ] && kill "$(cat "$f")" 2>/dev/null
		rm -f "$f"
	done
	exit 0 ;;
start)
	case ${3:-} in pulse | pulse-b) pass_ok "$2" || exit 1 ;; report) ;; *) exit 2 ;; esac
	[ ! -d "$S/sys/module/$MOD" ] || { echo "module already loaded" >&2; exit 1; }
	[ "$3" = report ] || echo "$2" > "$S/run/river-cutoff-armed"
	exec systemd-run --unit=$UNIT --collect -p RuntimeMaxSec=75 -p TimeoutStopSec=30 \
		systemd-inhibit --what=sleep:idle --who=river-cutoff --why="charger test" --mode=block \
		sh "$0" load "$2" "$3" ;;
load)
	if [ "$3" != report ]; then
		got=$(cat "$S/run/river-cutoff-armed" 2>/dev/null); rm -f "$S/run/river-cutoff-armed"
		[ -n "$got" ] && [ "$got" = "$2" ] || { mark "$2 exit rc=refused"; exit 1; }
	fi
	mark "$2 start mode=$3"
	trace_on || { trace_off; mark "$2 exit rc=trace"; exit 1; }
	echo river_cutoff_begin > $IN/trace_marker
	sampler & s=$!
	sleep 2
	case $3 in
	report) insmod $KO; rc=$?; sleep 6 ;;
	pulse) insmod $KO arm=1; rc=$? ;;
	pulse-b) insmod $KO arm=1 motorola_input=1; rc=$? ;;
	esac
	sleep 3
	kill $s
	echo river_cutoff_end > $IN/trace_marker
	echo 0 > $IN/tracing_on
	mark "$2 exit rc=$rc" ;;
trace)
	cat $IN/trace && echo '=== per-CPU statistics' && cat $IN/per_cpu/cpu*/stats ;;
cleanup)
	if systemctl is-active -q $UNIT; then echo "still running" >&2; exit 1; fi
	[ ! -d "$S/sys/module/$MOD" ] || rmmod $MOD || exit 1
	rm -f "$PASS" "$S/run/river-cutoff-armed"
	trace_off ;;
sitting-on)
	case ${2:-} in '' | *[!0-9]*) echo "sitting-on needs SECONDS" >&2; exit 2 ;; esac
	systemctl stop $SIT 2> /dev/null
	systemd-run --unit=$SIT --collect -p RuntimeMaxSec=$(($2 + 30)) \
		systemd-inhibit --what=idle:sleep --who=$SIT --why="charging step 2 sitting" --mode=block \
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
