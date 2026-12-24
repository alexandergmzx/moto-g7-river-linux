#!/bin/sh
# SPDX-License-Identifier: MIT
# Phone side of the charges with nobody at the phone (root, dash or BusyBox ash). The PC script
# build/river-charge-own/own.sh drives it; record: devices/river/approvals/riverX13-controller-charge.md.
#
# DERIVED COPY of ../own-charge/own-phone.sh for riverX15, driven by build/riverX15-charge/charge.sh. Three changes, shown by
# "diff ../own-charge/own-phone.sh own-phone.sh": the kernel's name; setup refuses if the driver is not the image's own; each sample
# ends with what the battery display says. That is only written down: nothing here is decided by it.
#
#   setup unarmed|armed|hold   on riverX13, charging ruled out: folders and units in /run, driver loaded.
#                      unarmed: cannot touch the charger; armed: the controller's driver; hold: the
#                      test driver in which only the chip's timer ends a charge that nobody confirms
#   start MODE ID      the watcher as a unit. MODE dry (240 s, no charging) or charge: it starts the
#                      controller, and systemd ends the controller when the watcher ends.
#                      chip: three confirmations, then only the chip's timer, no controller
#   poll N             "the PC is there", then the log from line N on
#   out                THE WAY OUT: charging off, one step after the other until a reading proves it
#   unload             driver out
#   cleanup            units and folder of this kit away
# "watch MODE ID" is what the unit runs. However it ends, systemd runs "after": the way out, then the line "session end".
# The watcher does not run the way out itself: it takes longer than the unit's WatchdogSec.
# It never reads the USB input ADC and writes no register itself. RIVER_ROOT is for the host test only.
set -u
S=${RIVER_ROOT:-}
T=$S/tmp/river-own                  # staged by the PC
B=$S/run/river-own                  # everything this kit writes
ROOT=$B/root                        # what the controller takes for /; its sys is the real one
LOG=$B/log
LEASE=$B/lease
CHARGE=river-own-charge
WATCH=river-own-watch
UNITS=$S/run/systemd/system
STATUS=$ROOT/run/river-charge/status
KEEP=$ROOT/var/lib/river-charge
CTL=$S/sys/class/power_supply/pmi632-charger/device/river_confirm
Q=$S/sys/class/power_supply/qcom-qg
MAP=$S/sys/kernel/debug/regmap/0-02/registers
TRIAL=7.1.3-riverX15-gdfd7223a42f1
# Limits. uV, uA, 0.1 C, 0.001 C, s, mAh
V_MAX=4220000 V_MIN=3400000 I_MAX=450000 T_MIN=150 T_MAX=380 T_RISE=60
BOARD_MAX=43000                     # stock's own limit for the thermistor next to the charger
SECS=10800 MAH=900 REST=1800 START=900 PC_S=120 DRY=240
HOLD=158 WINDOW=152                 # chip: s after the last confirmation, driver's deadline and this script's stop

up() { read -r u _ < "$S/proc/uptime" && echo "${u%%.*}"; }
number() { for n in "$@"; do case $n in '' | *[!0-9-]* | ?*-* | -) return 1 ;; esac; done; }
no() { echo "REFUSED: $*"; exit 1; }
note() { [ ! -d "$B" ] || echo "$*" >> "$LOG"; }
say() { echo "$*"; note "$*"; echo "river-own $*" > "$S/dev/kmsg"; }     # samples go only into the log: they would push the driver's lines out
reg() { # ADDR -> two hex digits, or fail
	line=$(dd if="$MAP" bs=9 skip="$((0x$1))" count=1 2>/dev/null)
	case $line in "$1: "[0-9a-f][0-9a-f]) echo "${line#*: }" ;; *) return 1 ;; esac
}
loaded() { for m in "$S"/sys/module/qcom_smbx "$S"/sys/module/river_pmi632*; do [ ! -d "$m" ] || return 0; done; return 1; }
is_off() { # one reading: charge enable 00, no charging state, at most 50 mA into the battery
	c=$(reg 1042) && s=$(reg 1006) && a=$(cat "$Q/current_now") && number "$a" && [ "$c" = 00 ] && [ "$a" -le 50000 ] || return 1
	case $((0x$s & 7)) in [1-4]) return 1 ;; esac
}
verified() { # SECONDS STEP: state and current may show old values for some seconds after a stop
	end=$(($(up) + $1))
	until is_off; do [ "$(up)" -lt "$end" ] || return 1; sleep 1; done
	say "charging off verified: $2"
}

zeroed() { # charge enable must read 00 at once after the 0. Later it could be the driver's own 20 s stop
	for n in 1 2 3; do c=$(reg 1042) && [ "$c" = 00 ] && return 0; sleep 1; done
	return 1
}
out() {
	[ ! -d "$KEEP" ] || : > "$KEEP/stopped"                     # the controller confirms nothing from here on
	[ ! -w "$CTL" ] || echo 0 2>/dev/null > "$CTL"
	[ ! -d "$B" ] || timeout 15 systemctl stop $CHARGE 2>/dev/null
	[ ! -w "$CTL" ] || echo 0 2>/dev/null > "$CTL"
	if zeroed; then verified 15 "controller off, 0 to the driver" && return 0
	else say "charge enable is not 00 after the 0"; fi
	if [ -d "$S/sys/module/qcom_smbx" ]; then
		say "still not off: waiting for the driver's own stop"
		verified 30 "the driver's own stop" && return 0
		say "still not off: unloading the driver"
		timeout 20 rmmod qcom_smbx
		verified 15 "driver unloaded" && return 0
	fi
	if [ -s "$T/river_pmi632_off.ko" ]; then
		say "still not off: the module that only switches off"
		timeout 20 insmod "$T/river_pmi632_off.ko" || say "that module failed"
		timeout 10 rmmod river_pmi632_off 2>/dev/null
		verified 15 "the module that only switches off" && return 0
	else say "still not off, and no switch-off module for this kernel here"; fi
	say "COULD NOT VERIFY CHARGING OFF: pull the cable"
	if loaded; then say "a charger module is still loaded: no restart"; return 1; fi
	say "LAST STEP: into Motorola's fastboot in 30 s"
	sleep 30
	is_off && { say "charging off verified: late"; return 0; }
	reboot bootloader
	return 1
}

# --- the watcher ------------------------------------------------------------------------------
status() { sed -n "s/^$1=//p" "$STATUS" 2>/dev/null; }
zones() { # four thermistors on the board. Not the fifth, "quiet": it sits on the charger chip's own ADC
	board=
	for z in "$S"/sys/class/thermal/thermal_zone*; do
		case $(cat "$z/type" 2>/dev/null) in chg-thermal | msm-thermal | pa-thermal | xo-thermal) board="$board $z/temp" ;; esac
	done
	set -- $board
	[ $# -eq 4 ]
}
shown() { # FILE: the status a supply shows, as one word
	w=$(cat "$1/status" 2>/dev/null) || w=
	echo "${w:-none}" | tr ' ' _
}
sample() { # one line; v i t ce st icl lim usb fc fv hottest. Charge enable after the state: a start in between must not look like charging at 00
	v=$(cat "$Q/voltage_now") && i=$(cat "$Q/current_now") && t=$(cat "$Q/temp") && number "$v" "$i" "$t" &&
		s6=$(reg 1006) && ce=$(reg 1042) && icl=$(reg 1107) && pp=$(reg 110b) && usb=$(reg 1310) &&
		fc=$(reg 1061) && fv=$(reg 1070) && lim=$(reg 1370) || return 1
	hottest=-99000
	for z in $board; do b=$(cat "$z") && number "$b" || return 1; [ "$b" -le $hottest ] || hottest=$b; done
	st=$((0x$s6 & 7))
	note "sample t=$now v=$v i=$i temp=$t 1042=$ce 1006=$s6 1107=$icl 110b=$pp 1310=$usb 1061=$fc board=$hottest mah=$((q / 3600000)) state=$(status state) gauge=$(shown "$Q") charger=$(shown "$S/sys/class/power_supply/pmi632-charger")"
}
stop() { result=$1; shift; why=$*; }     # the first reason stays: the caller returns at once
limits() { # 1 = end
	[ $gap -le 20 ] || { stop LIMIT "no round for $gap s"; return 1; }
	[ "$v" -ge $V_MIN ] && [ "$v" -le $V_MAX ] || { stop LIMIT "battery voltage $v"; return 1; }
	[ "$i" -le $I_MAX ] || { stop LIMIT "charge current $i"; return 1; }
	[ "$t" -ge $T_MIN ] && [ "$t" -le $T_MAX ] && [ "$t" -le $((t0 + T_RISE)) ] || { stop LIMIT "battery temperature $t, $t0 at the start"; return 1; }
	if [ $hottest -gt $BOARD_MAX ]; then hot=$((hot + 1)); else hot=0; fi
	[ $hot -lt 2 ] || { stop LIMIT "board temperature $hottest, twice"; return 1; }
	[ $((0x$usb & 0x10)) -ne 0 ] || { stop LIMIT "the cable is out"; return 1; }
	[ $((0x$icl)) -le 10 ] && [ $((0x$lim)) -le 10 ] || { stop LIMIT "input limit $icl $lim, above 500 mA"; return 1; }
	[ "$fv" = 3c ] || { stop LIMIT "float setting $fv"; return 1; }
	[ "$ce" = 00 ] || [ "$fc" = 06 ] || { stop LIMIT "charge current setting $fc"; return 1; }
	pc=$(cat "$LEASE" 2>/dev/null)
	number "$pc" && [ $((now - pc)) -le $PC_S ] || { stop PC-SILENT "no word from the PC for $PC_S s"; return 1; }
	[ $((q / 3600000)) -lt $MAH ] || { stop LIMIT "$MAH mAh"; return 1; }
	[ -z "$first" ] || [ -n "$topped" ] || [ $((now - first)) -lt $SECS ] || { stop LIMIT "$SECS s"; return 1; }
	# signs of charging although charge enable is 00
	if [ "$ce" != 00 ]; then off_from= into=0; return 0; fi
	[ -n "$off_from" ] || off_from=$now
	[ $((now - off_from)) -ge 15 ] || return 0
	case $st in [1-4]) stop ALARM "charger state $st with charge enable 00"; return 1 ;; esac
	if [ "$i" -gt 50000 ]; then into=$((into + 1)); else into=0; fi
	[ $into -lt 3 ] || { stop ALARM "$i uA into the battery with charge enable 00"; return 1; }
}
alive() { # the controller writes its status every round
	at=$(status at)
	number "$at" || [ $((now - began)) -lt 30 ] || { stop FAULT "the controller does not start"; return 1; }
	[ -z "$at" ] || [ $((now - at)) -le 30 ] || { stop FAULT "the controller is silent"; return 1; }
}
follow_dry() {
	[ "$ce" = 00 ] || { stop ALARM "charge enable $ce in a run without charging"; return 1; }
	alive || return 1
	[ $((now - began)) -ge $DRY ] || return 0
	case "$(status state) $(status why)" in
	"wait the charger driver is not loaded") stop DRY-OK "the controller waits: the unarmed driver offers it nothing" ;;
	*) stop FAULT "the controller says $(status state): $(status why)" ;;
	esac
	return 1
}
follow_charge() { # what the controller does; it decides everything
	[ -z "$(status held)" ] && [ "$(status state)" != fault ] || { stop FAULT "the controller: $(status why)"; return 1; }
	alive || return 1
	if [ "$ce" != 00 ]; then
		[ -z "$topped" ] || { stop AGAIN "a new charge $((now - topped)) s after the end"; return 1; }
		[ "$was" != 00 ] || { starts=$((starts + 1)); say "charging on, start $starts, at $now"; }
		[ -n "$first" ] || first=$now
	elif [ -n "$first" ]; then
		if [ -z "$topped" ]; then
			case $(status last_end) in
			*" mV while charging" | "about "*" mV at rest") topped=$now; say "the controller ended the charge at $now: $(status last_end)" ;;
			esac
		elif [ $((now - topped)) -ge $REST ]; then stop DONE "off for $REST s after the controller's own end, starts: $starts"; return 1
		fi
	elif [ "$(status state)" = hold ]; then stop ENOUGH "the controller needs no charge: $(status why)"; return 1
	elif [ $((now - began)) -ge $START ]; then stop NO-START "not started in $START s: $(status why)"; return 1
	fi
	was=$ce
}
follow_chip() {
	[ -n "$first" ] || first=$now
	if [ $confirms -gt 0 ]; then
		[ "$ce" = 01 ] || { stop STOPPED "charge enable reads $ce: the driver stopped"; return 1; }
		[ "$i" -le 100000 ] || flow=$((flow + 1))
		[ $((now - first)) -lt 30 ] || [ $flow -ge 3 ] || { stop STOPPED "no charge current"; return 1; }
	fi
	if [ $confirms -lt 3 ] && [ "$now" -ge $next ]; then
		echo 1 2>/dev/null > "$CTL" || { stop STOPPED "the confirmation was refused"; return 1; }
		confirms=$((confirms + 1)) next=$((now + 5)) last_ok=$(cut -d' ' -f1 "$S/proc/uptime")
		say "confirmation $confirms at $last_ok"
	fi
	[ $confirms -eq 3 ] || return 0
	since=$((now - ${last_ok%%.*}))
	if [ $st -eq 7 ] && [ "$i" -le 50000 ]; then cut=$((cut + 1)); else cut=0; fi
	[ $cut -lt 5 ] || { stop CUT "charger state 7 and no current with charge enable 01, $since s after the last confirmation"; return 1; }
	[ $since -lt $WINDOW ] || { stop NO-CUT "still charging $since s after the last confirmation"; return 1; }
}
watch() {
	mode=$1 q=0 hot=0 into=0 bad=0 starts=0 confirms=0 flow=0 cut=0 next=0
	first= topped= off_from= was=00 logger= blocker= result= why= last_ok= pc=
	trap 'say "ended SIGNAL the watcher was stopped"; exit 1' HUP INT TERM               # systemd then runs "after"
	trap '[ -z "$logger$blocker" ] || kill $logger $blocker 2>/dev/null' EXIT
	[ "$(cat "$S/proc/sys/kernel/panic_on_oops")" = 1 ] || { say "session end REFUSED panic_on_oops is not 1"; exit 1; }
	is_off || { say "session end REFUSED charging is not ruled out"; exit 1; }
	zones || { say "session end REFUSED not all four board thermistors"; exit 1; }
	if [ "$mode" = dry ]; then [ ! -e "$CTL" ]; else [ -w "$CTL" ]; fi || { say "session end REFUSED the driver is not loaded as this run needs it"; exit 1; }
	t0=$(cat "$Q/temp") && number "$t0" || { say "session end REFUSED no temperature"; exit 1; }
	began=$(up) last=$began step=5
	# Beside the watcher and not around it: systemd-inhibit drops NOTIFY_SOCKET, so no sign of life would reach systemd
	systemd-inhibit --what=sleep:idle --mode=block --who=river-own --why=charging sleep 15000 > /dev/null 2>&1 & blocker=$!
	say "session start mode=$mode temp0=$t0 id=$2"
	if [ "$mode" = chip ]; then
		step=1
		python3 -I "$T/ceiling-log.py" "$S" "$B/fast.csv" "$B/states" > /dev/null 2>&1 &
		logger=$!
	else systemctl start --no-block $CHARGE || { say "session end REFUSED the controller did not start"; exit 1; }
	fi
	while :; do
		systemd-notify WATCHDOG=1
		now=$(up) gap=$((now - last)) last=$now
		kill -0 $blocker 2>/dev/null || { stop LIMIT "the sleep blocker has ended"; break; }
		if sample; then
			bad=0
			[ "$i" -le 0 ] || q=$((q + i * gap))
			limits && follow_$mode || break
		else
			bad=$((bad + 1))
			note "a reading failed at $now"
			[ $bad -lt 2 ] || { stop LIMIT "readings fail"; break; }
		fi
		sleep $step
	done
	say "ended $result $why"
}
after() { # systemd runs it however the watcher ended. No line "ended": it was killed, also by WatchdogSec
	word=$(sed -n 's/^ended \([A-Z-]*\).*/\1/p' "$LOG" | head -n 1)
	systemd-inhibit --what=sleep:idle --mode=block --who=river-own --why="charging off" sleep 240 > /dev/null 2>&1 & keep=$!     # the watcher's own block is gone
	out || word=NOT-OFF
	kill $keep 2>/dev/null
	grep -q '^session end' "$LOG" || say "session end ${word:-KILLED}"
}

cleanup() {
	systemctl stop $WATCH $CHARGE 2>/dev/null
	systemctl reset-failed $WATCH $CHARGE 2>/dev/null
	rm -f "${UNITS:?}/river-own-watch.service" "${UNITS:?}/river-own-charge.service"
	systemctl daemon-reload
	[ ! -d "$B" ] || rm -r "${S:-}/run/river-own"
}
setup() {
	[ "$(cat "$S/proc/sys/kernel/osrelease")" = $TRIAL ] || no "not on $TRIAL"
	! loaded || no "a charger module is loaded"
	is_off || no "charging is not ruled out"
	[ ! -e "$S/usr/local/sbin/river-charge" ] || no "a controller is installed"
	ko=$S/usr/lib/modules/$TRIAL/kernel/drivers/power/supply/qcom_smbx.ko
	[ -s "$ko" ] && [ "$(sha256sum < "$ko")" = "$(sha256sum < "$T/qcom_smbx.ko")" ] || no "the driver is not the one of the image"
	cleanup
	umask 077
	mkdir -p "$ROOT/run/river-charge" "$KEEP" "$UNITS" && ln -s "$S/sys" "$ROOT/sys" && : > "$LOG" || exit 1
	# The tracked unit with other paths, tied to the watcher
	sed -e "s|^ExecStart=.*|ExecStart=$(command -v python3) -B $T/river-charge.py run|" \
		-e "s|^ExecStopPost=.*|ExecStopPost=/bin/sh $T/river-charge-off.sh|" \
		-e '/^StateDirectory=/d' -e '/^RuntimeDirectory/d' -e '/^\[Install\]/,$d' \
		-e "s|^\[Unit\]|[Unit]\nBindsTo=$WATCH.service\nAfter=$WATCH.service|" \
		-e "s|^\[Service\]|[Service]\nEnvironment=RIVER_ROOT=$ROOT\nLimitCORE=0\nStandardOutput=append:$B/controller.log|" \
		"$T/river-charge.service" > "$UNITS/$CHARGE.service" || exit 1
	case $1 in
	unarmed) insmod "$T/qcom_smbx.ko" ;;
	armed) insmod "$T/qcom_smbx.ko" river_arm=1 river_hw_deadman=1 ;;
	hold) insmod "$T/qcom_smbx-hold.ko" river_arm=1 river_hw_deadman=1 river_test_hold_s=$HOLD ;;
	*) exit 2 ;;
	esac || no "insmod"
	sleep 3
	if [ "$1" = unarmed ]; then
		[ ! -e "$CTL" ] && dmesg | grep -q 'charger@1000: LOCAL TEST ONLY: not armed (river_arm=1 not given); charger not touched' || no "the unarmed driver did not say that it leaves the charger alone"
	else [ -w "$CTL" ] || no "the driver did not arm: $(dmesg | grep 'charger@1000' | tail -n 1)"
	fi
	echo "SETUP OK"
}
start() {
	case $1 in dry | charge | chip) ;; *) exit 2 ;; esac
	case $2 in '' | *[!0-9A-Za-z-]*) exit 2 ;; esac
	[ -d "$B" ] || no "no setup"
	up > "$LEASE"
	cat > "$UNITS/$WATCH.service" <<END
# SPDX-License-Identifier: MIT
[Unit]
Description=River: watcher of a charge with nobody at the phone
[Service]
NotifyAccess=all
WatchdogSec=40
RuntimeMaxSec=15000
TimeoutStopSec=240
LimitCORE=0
StandardOutput=append:$B/unit.log
StandardError=append:$B/unit.log
Environment=RIVER_ROOT=$S
ExecStart=/bin/sh $T/own-phone.sh watch $1 $2
ExecStopPost=/bin/sh $T/own-phone.sh after
END
	systemctl daemon-reload && systemctl start $WATCH && echo "STARTED"
}

case ${1:-} in
setup) setup "${2:-}" ;;
start) start "${2:-}" "${3:-}" ;;
watch) watch "$2" "$3" ;;
poll)
	case ${2:-} in '' | *[!0-9]*) exit 2 ;; esac
	up > "$LEASE.new" && mv "$LEASE.new" "$LEASE" || exit 1
	s=$(systemctl show -p ActiveState --value $WATCH)            # before the log: "after" writes its line first
	case $s in inactive | failed) grep -q '^session end' "$LOG" || say "session end GONE" ;; esac
	tail -n +"$2" "$LOG" ;;
after) after ;;
out) out ;;
unload) [ ! -d "$S/sys/module/qcom_smbx" ] || timeout 30 rmmod qcom_smbx; [ ! -d "$S/sys/module/qcom_smbx" ] ;;
cleanup) cleanup ;;
*) sed -n '3,/^set /{/^#/p}' "$0"; exit 2 ;;
esac
