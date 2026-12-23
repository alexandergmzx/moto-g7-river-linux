#!/bin/sh
# SPDX-License-Identifier: MIT
# Phone side of the charge-stops test (root, BusyBox ash). The PC drives it; see
# devices/river/approvals/river29-charge-stops.md.
#   regs             charger registers and battery, one read each (only without the charger module)
#   start ID RUN     one load of the charger module in a unit of its own. RUN is
#                      report  loads WITHOUT river_arm: the driver reads and writes nothing
#                      0 control  1 loop voltage  2 loop temperature  3 loop rise
#                      4 cable pull  5 driver voltage  6 driver temperature: these CHARGE
#                    0 to 6 need a one-use pass for this ID, run and boot, which the PC writes only
#                    after it has checked the records.
#   load ID RUN      what the unit runs
#   follow ID NAME   stream the run's samples to stdout, at most 170 s; follow-stop ends all streams
#   get ID NAME      samples, trace or kernel
#   cleanup          remove the module and an unused pass. The run files go with the next restart
# Every stop of the loop writes 0 to river_confirm and reads charge enable back. The driver's own
# 20 s dead-man, its checks every 5 s and the unload stop charging without this script, and with
# river_hw_deadman=1 (always given here) the chip's own timer does if the kernel hangs.
# USB presence is register 0x1310 bit 4. Nothing here reads the USB input ADC: on 2026-12-21 its
# reads were found to interrupt the charger's input.
# RIVER_ROOT is for the host test only.
set -u
S=${RIVER_ROOT:-}
KO=$S/tmp/river-charge-stops.ko
D=$S/tmp/river-charge-stops
MOD=$S/sys/module/qcom_smbx
UNIT=river-charge-stops
PASS=$S/tmp/river-charge-stops-pass
ARMED=$S/run/river-charge-stops-armed
Q=$S/sys/class/power_supply/qcom-qg
MAP=$S/sys/kernel/debug/regmap/0-02/registers
CTL=$S/sys/class/power_supply/pmi632-charger/device/river_confirm
KMSG=$S/dev/kmsg

# The loop's normal limits, as in riverX13's first long charge. Runs 1 to 3 can only lower them.
V_MIN=3400000 V_MAX=4200000 I_MIN=-150000 I_MAX=450000 T_MIN=150 T_MAX=400 RISE=80 ICL_MAX=10
REST_MIN=3800000 REST_MAX=4020000     # start window; charging adds about 0.1 V
UP_MIN=90          # before that the start-up load distorts the battery readings
PULL_S=40          # run 4: at most this long until the cable pull
GONE_S=8           # run 4: the driver must stop well before this, counted from the pull

mark() { echo "river-charge-stops-run $*" >> "$KMSG"; }
val() { x=$(cat "$1" 2>/dev/null); echo "${x:-X}"; }
num() { case ${1#-} in '' | *[!0-9]*) return 1 ;; esac; }
up() { cut -d' ' -f1 "$S/proc/uptime"; }
reg() { # ADDRESS: two hex digits, or a failure
	line=$(dd if="$MAP" bs=9 skip=$((0x$1)) count=1 2>/dev/null)
	case $line in "$1: "[0-9a-f][0-9a-f]) echo "${line#*: }" ;; *) return 1 ;; esac
}
usb() { # 1 = the cable is in, 0 = out
	p=$(reg 1310) || { echo X; return; }
	echo $((0x$p >> 4 & 1))
}
pass_ok() { # ID RUN: one use, this run, this boot, and a kernel whose oops runs the panic stop
	want="$1 $2 $(cat "$S/proc/sys/kernel/random/boot_id")"
	got=$(cat "$PASS" 2>/dev/null); rm -f "$PASS"
	[ -n "$got" ] && [ "$got" = "$want" ] || { echo "no pass for this run" >&2; return 1; }
	[ "$(cat "$S/proc/sys/kernel/panic_on_oops")" = 1 ] || { echo "panic_on_oops is not 1" >&2; return 1; }
}

sample() { # one line "s UPTIME V I T ENABLE INPUT-LIMIT STATE USB"; fails if anything does not read
	u=$(usb); v=$(val "$Q/voltage_now"); i=$(val "$Q/current_now"); t=$(val "$Q/temp")
	en=$(reg 1042) || en=X
	icl=$(reg 1107) || icl=X
	st=$(reg 1006) || st=X
	echo "s $(up) $v $i $t $en $icl $st $u"
	num "$v" && num "$i" && num "$t" && num "$u" && [ "$en" != X ] && [ "$icl" != X ] && [ "$st" != X ]
}
judge() { # the last sample against this run's limits; sets why
	why=
	if [ "$v" -gt "$v_max" ]; then why="voltage $v above $v_max"
	elif [ "$v" -lt $V_MIN ]; then why="voltage $v below $V_MIN"
	elif [ "$t" -gt "$t_max" ]; then why="temperature $t above $t_max"
	elif [ "$t" -lt $T_MIN ]; then why="temperature $t below $T_MIN"
	elif [ "$t" -gt $((t0 + rise)) ]; then why="temperature rise to $t, start $t0, allowed $rise"
	elif [ "$i" -gt $I_MAX ]; then why="current $i above $I_MAX"
	# With the cable out the battery supplies the phone: logged in run 4, not acted on.
	elif [ "$i" -lt $I_MIN ] && [ "$run" != 4 ]; then why="current $i below $I_MIN"
	elif [ $((0x$icl)) -gt $ICL_MAX ]; then why="input limit $icl above $ICL_MAX"
	fi
	[ -z "$why" ]
}
min() { if [ "$1" -lt "$2" ]; then echo "$1"; else echo "$2"; fi; }
state() { echo "state $(tr '\n' ' ' < "$CTL" 2>/dev/null)"; }
confirm() { # 0 only if the driver took it and charges
	echo "confirm $(up)"
	touched=1
	if echo 1 | dd of="$CTL" bs=2 count=1 2>/dev/null && grep -q 'charging=1 latched=0' "$CTL"; then return 0; fi
	echo "refused $(up)"
	state
	return 1
}
off() { [ "$(reg 1042)" = 00 ]; }
switch_off() { # REASON: what the loop's stops do
	echo "stop $(up) $*"
	echo 0 | dd of="$CTL" bs=2 count=1 2>/dev/null
	if off; then echo "zero $(up)"; else echo "COULD NOT VERIFY CHARGING OFF"; return 1; fi
}
finish() {
	rc=$?
	trap '' HUP INT TERM
	trap - EXIT
	if [ "$run" != report ] && ! off; then
		for n in 1 2 3; do switch_off "leaving the run" && break; sleep 1; done
	fi
	! off || echo "off verified"
	if [ $touched = 1 ]; then
		for n in 1 2 3 4 5 6 7 8; do sample; sleep 1; done
		state
	fi
	if [ -d "$MOD" ]; then rmmod qcom_smbx; fi
	if [ ! -d "$MOD" ] && off; then echo "unloaded, charge enable 00"
	else rc=1; echo "COULD NOT VERIFY CHARGING OFF after the unload"; fi
	if [ -d "$I" ]; then
		echo 0 > "$I/tracing_on"
		{ cat "$I/trace"; cat "$I"/per_cpu/cpu*/stats; } > "$D/$id/trace"
		rmdir "$I"
	fi
	mark "$id exit rc=$rc"
	dmesg | sed -n "/river-charge-stops-run $id start/,\$p" | grep -E 'smbx|river-charge-stops-run|WARNING:|BUG:' > "$D/$id/kernel"
	echo "exit rc=$rc"
	exit "$rc"
}
trace_on() { # every register write on the power chip's map, not only the charger's
	T=$S/sys/kernel/tracing
	[ -d "$T/instances" ] || T=$S/sys/kernel/debug/tracing
	I=$T/instances/river-charge-stops
	[ ! -d "$I" ] || rmdir "$I"
	mkdir "$I" || return 1
	echo 0 > "$I/tracing_on"
	echo boot > "$I/trace_clock"
	for e in regmap_reg_write regmap_bulk_write; do
		echo 'name == "0-02"' > "$I/events/regmap/$e/filter" &&
		echo 1 > "$I/events/regmap/$e/enable" || return 1
	done
	echo 1 > "$I/tracing_on"
	echo "river-charge-stops $id begin" > "$I/trace_marker"
}
rest() { # three readings without charging; the last one is the run's start
	now=$(up)
	[ "${now%.*}" -ge $UP_MIN ] || { echo "refused: up for only $now s, the battery is not at rest"; return 1; }
	for n in 1 2 3; do
		sample || { echo "refused: a reading failed"; return 1; }
		if [ "$v" -lt $REST_MIN ] || [ "$v" -gt $REST_MAX ]; then echo "refused: $v uV is outside 3.80 to 4.02 V"; return 1; fi
		if [ "$i" -lt -50000 ] || [ "$i" -gt 50000 ]; then echo "refused: $i uA is not at rest"; return 1; fi
		if [ "$t" -lt $T_MIN ] || [ "$t" -gt 350 ]; then echo "refused: temperature $t"; return 1; fi
		if [ "$u" != 1 ]; then echo "refused: no USB power"; return 1; fi
		[ "$en" = 00 ] || { echo "refused: charge enable is $en"; return 1; }
		sleep 1
	done
	v0=$v t0=$t
	echo "rest $v0 $t0"
}
param() { [ "$(val "$MOD/parameters/$1")" = "$2" ] || { echo "refused: $1 is not $2"; return 1; }; }
pulse() {
	n=0 proven=0 gone=0 began=$(up)
	began=${began%.*}
	while :; do
		sample || { switch_off "a reading failed"; return 1; }
		if [ "$en" != 01 ]; then echo "driver-off $(up)"; return 0; fi
		judge || { switch_off "$why"; [ "$run" != 4 ]; return; }     # run 4 ends only by the driver
		if [ "$i" -gt 50000 ]; then
			proven=$((proven + 1))
			[ $proven != 3 ] || echo "proven $(up)"
		fi
		now=$(up)
		case $run in
		0) [ $n -lt 7 ] || { switch_off "by hand"; return 0; } ;;
		4)
			# The driver looks every 5 s: a shorter pull can pass unseen, and then this run shows nothing.
			if [ "$u" != 1 ]; then
				[ $gone != 0 ] || gone=${now%.*}
				[ $((${now%.*} - gone)) -lt $GONE_S ] || { switch_off "the driver did not stop at the cable pull"; return 1; }
			elif [ $gone != 0 ]; then switch_off "the cable came back too soon"; return 1
			elif [ $((${now%.*} - began)) -ge $PULL_S ]; then switch_off "no cable pull seen"; return 1; fi
			# A confirmation makes the driver look too, and would then hide that its own 5 s check is dead:
			# none with the cable out, and the cable is read again right before. The last one is then at
			# most about 6 s old, so the 20 s hold does not come before GONE_S.
			if [ $n -gt 0 ] && [ $((n % 5)) = 0 ] && [ "$u" = 1 ] && [ "$(usb)" = 1 ]; then
				# Then the state: a confirmation after a pause would charge again.
				grep -q 'charging=1' "$CTL" || { echo "driver-off $(up)"; return 0; }
				confirm || return 0
			fi ;;
		# Past the driver's second check at 10 s: a short dip can hide the voltage from the first.
		5) [ $n -lt 12 ] || { switch_off "the limit was not reached"; return 1; } ;;
		*) [ $n -lt 10 ] || { switch_off "the limit was not reached"; return 1; } ;;
		esac
		n=$((n + 1))
		sleep 1
	done
}
replug() { # run 4: no confirmation here. 30 s with the cable back, and nothing may charge
	echo "watch $(up)"
	n=0 back=0
	while [ $back -lt 30 ]; do
		sample || { echo "a reading failed"; return 1; }
		[ "$en" = 00 ] || { switch_off "CHARGING AGAIN without a confirmation"; return 1; }
		if [ "$u" = 1 ]; then
			[ $back != 0 ] || echo "back $(up)"
			back=$((back + 1))
		else back=0; fi
		n=$((n + 1))
		[ $n -lt 70 ] || { echo "the cable did not come back"; return 1; }
		sleep 1
	done
	echo "watched $(up)"
}

load() { # ID RUN
	id=$1 run=$2 touched=0 I=/nonexistent
	mkdir -p "$D" && mkdir "$D/$id" || exit 1
	exec > "$D/$id/samples" 2>&1
	if [ "$run" != report ]; then
		got=$(cat "$ARMED" 2>/dev/null); rm -f "$ARMED"
		[ -n "$got" ] && [ "$got" = "$id $run" ] || { echo "refused: not armed for this run"; echo "exit rc=1"; exit 1; }
	fi
	echo "run $id $run"
	[ ! -d "$MOD" ] || { echo "refused: the charger module is loaded"; echo "exit rc=1"; exit 1; }
	off || { echo "COULD NOT VERIFY CHARGING OFF before the load"; echo "exit rc=1"; exit 1; }
	trap finish EXIT
	trap 'exit 1' HUP INT TERM
	mark "$id start run=$run"
	trace_on || { echo "refused: no write trace"; exit 1; }
	if [ "$run" = report ]; then
		sample
		insmod "$KO" river_hw_deadman=1 river_test_vbat_max_uv=4060000 river_test_temp_max_decic=265 || { echo "refused: insmod"; exit 1; }
		param river_arm N && param river_hw_deadman Y && param river_test_vbat_max_uv 4060000 && param river_test_temp_max_decic 265 || exit 1
		[ ! -e "$CTL" ] || { echo "refused: the driver is bound without river_arm"; exit 1; }
		for n in 1 2 3 4 5; do sleep 1; sample || exit 1; done
		exit 0
	fi
	rest || exit 1
	v_max=$V_MAX t_max=$T_MAX rise=$RISE drv_v=0 drv_t=0
	case $run in
	1) v_max=$(min $V_MAX $((v0 + 50000))) ;;
	2) t_max=$(min $T_MAX $((t0 - 10))) ;;
	3) rise=-10 ;;
	5) drv_v=$((v0 + 50000)) ;;
	6) drv_t=$((t0 - 10)) ;;
	esac
	echo "limits v_max=$v_max t_max=$t_max rise=$rise driver_v=$drv_v driver_t=$drv_t"
	insmod "$KO" river_arm=1 river_hw_deadman=1 river_test_vbat_max_uv=$drv_v river_test_temp_max_decic=$drv_t || { echo "refused: insmod"; exit 1; }
	sleep 3     # the driver's first status work is done
	param river_arm Y && param river_hw_deadman Y && param river_test_vbat_max_uv $drv_v && param river_test_temp_max_decic $drv_t &&
		param river_confirm_s 20 || exit 1
	for want in 1042:00 1061:06 1070:3c 1370:0a 1651:00 1653:8f; do
		[ "$(reg ${want%:*})" = "${want#*:}" ] || { echo "refused: register ${want%:*} is not ${want#*:}"; exit 1; }
	done
	grep -q 'charging=0 latched=0 disable_failed=0' "$CTL" || { echo "refused: driver state"; state; exit 1; }
	confirm || exit 1
	pulse || exit 1
	if [ "$run" = 4 ]; then replug || exit 1; fi
	exit 0
}

case ${1:-} in
regs)
	[ ! -d "$MOD" ] || { echo "charger module present" >&2; exit 1; }
	echo "panic_on_oops $(val "$S/proc/sys/kernel/panic_on_oops")"
	for a in 1004 1005 1006 1007 100d 1010 1042 1051 1060 1061 1067 1068 1069 106a 106b 1070 1072 \
		107d 107e 107f 1090 1092 1093 1094 1095 1096 1097 1098 1099 109a 109b 109c 109d 109e 109f \
		10a0 10a1 10a2 10a3 10c0 1106 1107 1108 110b 1211 1212 1213 1215 1282 1307 1308 1310 1311 \
		1312 1313 1315 1340 1341 1342 1362 1365 1366 1370 1380 1610 1611 1612 1613 1615 1618 1650 \
		1651 1652 1653; do
		x=$(reg $a) || { echo "could not read register $a" >&2; exit 1; }
		echo "$a: $x"
	done
	for p in voltage_now current_now temp health capacity; do echo "$p $(val "$Q/$p")"; done
	echo "uptime $(up)" ;;
start)
	case ${3:-} in [0-6]) pass_ok "$2" "$3" || exit 1 ;; report) ;; *) exit 2 ;; esac
	[ ! -d "$MOD" ] || { echo "module already loaded" >&2; exit 1; }
	[ "$3" = report ] || echo "$2 $3" > "$ARMED"
	exec systemd-run --unit=$UNIT --collect -p RuntimeMaxSec=200 -p TimeoutStopSec=40 \
		systemd-inhibit --what=sleep:idle:handle-power-key --who=river-charge-stops --why="charger test" \
		--mode=block sh "$0" load "$2" "$3" ;;
load) load "$2" "$3" ;;
follow)
	for n in 1 2 3 4 5 6 7 8 9 10; do [ -e "$D/$2/samples" ] && break; sleep 1; done
	timeout 170 tail -n +1 -f "$D/$2/samples" &
	echo $! > "$S/tmp/river-charge-stops-follow.$3.pid"
	wait ;;
follow-stop)
	for f in "$S"/tmp/river-charge-stops-follow.*.pid; do
		[ -r "$f" ] && kill "$(cat "$f")" 2>/dev/null
		rm -f "$f"
	done
	exit 0 ;;
get) case ${3:-} in samples | trace | kernel) cat "$D/$2/$3" ;; *) exit 2 ;; esac ;;
cleanup)
	if systemctl is-active -q $UNIT; then echo "still running" >&2; exit 1; fi
	[ ! -d "$MOD" ] || rmmod qcom_smbx || exit 1
	rm -f "$PASS" "$ARMED" ;;
*) echo "usage: see the header" >&2; exit 2 ;;
esac
