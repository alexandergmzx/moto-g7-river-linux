#!/bin/sh
# SPDX-License-Identifier: MIT
# Low-battery guard for daily use of river (runs on the phone as root, from systemd).
# Nothing else is known to power the phone off in time. On riverX12, the installed kernel, the
# percentage moves, but near empty the phone was suspended by upower, not powered off (seen once,
# record of 2026-12-21 to 23). On river29, the second boot entry, the percentage stays frozen.
# river-lowbatt.timer wakes the phone and starts one short check every 30 minutes:
#   V_est = V + |I| x 0.25 ohm
#   V_est < 3.65 V twice, 5 s apart, gauge readable, plug-in bit readable and clear, not
#   charging: power off.  Anything else, failed reads included, only logs.
# USB power is the charger's plug-in bit (PMI632 0x1310 bit 4, through regmap debugfs), never the
# USB input ADC: reading that one restarts the charger's input (2026-12-21). The bit follows the
# voltage on the cable, not the plug: a cable in a port without power should read as no USB. It does
# not say that the battery charges: on riverX12 a powered cable only feeds the phone.
# No reading in the first 90 s after a start: the startup load distorts the voltage.
# It stands down while a hold exists or a test's own guard (river-batt-guard.sh) runs.
# After the check, river-lowbatt-sleep.service suspends the phone again, but only if this
# timer is what woke it and no key was pressed since. With the cable in it does so too, unless
# river-usb-awake.service runs and the battery is at that script's floor or above: then that
# script is about to take its sleep blocker. Without it nothing would put the phone back to sleep.
# Usage:
#   river-lowbatt check      one check (river-lowbatt.service)
#   river-lowbatt resleep    suspend again after an own wake (river-lowbatt-sleep.service)
#   river-lowbatt suspending / resumed    note the alarm and key interrupts before a suspend
#                            and the alarm's after it (drop-in of systemd-suspend.service)
#   river-lowbatt hold [why] / release    for tests: no checks and no wakes until release,
#                            or until a reboot (the hold file is under /run)
#   river-lowbatt status     threshold, mode, hold and one reading; changes nothing
# Settings: /etc/river-lowbatt.conf, then /run/river-lowbatt.conf (wins; gone after a reboot):
#   LOWBATT_DRY=1            only log: no power-off and no suspend
#   LOWBATT_UV=3650000       threshold in uV, 3000000 to 4450000; other values: the default
# Log: journalctl -t river-lowbatt
SYS=/sys PROC=/proc RUN=/run ETC=/etc
DEF_UV=3650000
AWAKE_FLOOR=3700000        # FLOOR_UV of river-usb-awake.sh
MIN_UP=90                  # seconds after the start before a reading counts
GAP=5                      # seconds between the two readings
Q=$SYS/class/power_supply/qcom-qg
MAP=$SYS/kernel/debug/regmap/0-02/registers   # 9 bytes a line: "1310: 10"
HOLD=$RUN/river-lowbatt.hold
D=$RUN/river-lowbatt       # state: started, before, resumed, poweroff

note() { echo "$*"; }
num() { case $1 in '' | *[!0-9]*) return 1 ;; esac; }
rd() { timeout 2 cat "$1" 2>/dev/null; }
uptime_s() { cut -d. -f1 "$PROC/uptime"; }   # counts suspended time too

conf() { # last value of a setting; read as text, so a typo cannot stop the guard
	sed -n "s/^$1=//p" "$ETC/river-lowbatt.conf" "$RUN/river-lowbatt.conf" 2>/dev/null | tail -n 1
}
LOWBATT_DRY=$(conf LOWBATT_DRY) LOWBATT_UV=$(conf LOWBATT_UV)
dry=1
case ${LOWBATT_DRY:-0} in 0) dry=0 ;; esac   # anything but 0 or empty means dry
thr=${LOWBATT_UV:-$DEF_UV}
if ! num "$thr" || [ "${#thr}" -ne 7 ] || [ "$thr" -lt 3000000 ] || [ "$thr" -gt 4450000 ]; then
	note "bad LOWBATT_UV [$thr]: using $DEF_UV"
	thr=$DEF_UV
fi

stand_down() { # prints the reason; 1 = nothing to stand down for
	if [ -e "$HOLD" ]; then echo "hold file: $(head -n 1 "$HOLD" 2>/dev/null)"; return 0; fi
	if timeout 3 systemctl is-active --quiet river-battguard.service; then
		echo "river-battguard.service is running"; return 0
	fi
	# the same guard under another unit name; [d] keeps grep from finding itself
	if grep -qs 'river-batt-guar[d]\.sh' "$PROC"/[0-9]*/cmdline; then
		echo "river-batt-guard.sh is running"; return 0
	fi
	return 1
}
usb() { # in, out or unknown
	reg=$(timeout 2 dd if="$MAP" bs=9 skip=$((0x1310)) count=1 2>/dev/null)
	case $reg in
	"1310: "[0-9a-f][0-9a-f]) if [ $((0x${reg#1310: } & 0x10)) -ne 0 ]; then echo in; else echo out; fi ;;
	*) echo unknown ;;
	esac
}
irqs() { # interrupts so far on the lines whose name matches $1; nothing if there is no line
	awk -v re="$1" 'tolower($0) ~ re { found = 1
		for (i = 2; i <= NF && $i ~ /^[0-9]+$/; i++) n += $i } END { if (found) print n + 0 }' \
		"$PROC/interrupts" 2>/dev/null
}
keys() { irqs 'pwrkey|resin|volume|gpio-keys'; }   # power and volume keys
alarms() { irqs 'rtc_alarm'; }
judge() { # one reading into $line; 0 = low, 1 = not low or not certain
	v=$(rd $Q/voltage_now) i=$(rd $Q/current_now) u=$(usb)
	line="V=${v:--} I=${i:--} USB=$u"
	if ! num "$v" || ! num "${i#-}"; then line="read failed: $line"; return 1; fi
	# a gauge that answers nonsense (0 V, 100 A) is not a readable gauge
	if [ "$v" -lt 2500000 ] || [ "$v" -gt 5000000 ] || [ "${i#-}" -gt 10000000 ]; then
		line="read not plausible: $line"; return 1
	fi
	vest=$((v + ${i#-} / 4))
	line="V_est=$vest $line"
	[ "$vest" -lt "$thr" ] || { line="ok: $line"; return 1; }
	case $u in
	out) ;;
	in) line="low, USB present: $line"; return 1 ;;
	*) line="low, USB unknown: $line"; return 1 ;;
	esac
	[ "$i" -le 0 ] || { line="low, charging: $line"; return 1; }
	line="LOW: $line"
}

check() {
	mkdir -p "$D" || note "no state folder: no suspend after this check"
	rm -f "$D/poweroff"
	uptime_s > "$D/started"
	why=$(stand_down) && { note "stand down: $why"; return; }
	up=$(uptime_s)
	if ! num "$up" || [ "$up" -lt $MIN_UP ]; then
		note "no reading: up ${up:--} s, less than $MIN_UP s"; return
	fi
	judge; rc=$?
	note "$line threshold=$thr dry=$dry"
	[ $rc = 0 ] || return
	# No suspend between the readings: the timer is not armed again until this check ends.
	timeout 8 systemd-inhibit --what=sleep --who=river-lowbatt --why="second battery reading" \
		--mode=block sleep $GAP 2>/dev/null || sleep $GAP
	judge; rc=$?
	note "second reading: $line"
	[ $rc = 0 ] || return
	why=$(stand_down) && { note "stand down: $why"; return; }
	if [ $dry = 1 ]; then note "DRY RUN: would power off now"; return; fi
	note "POWEROFF: battery low twice, no USB"
	echo 1 > "$D/poweroff"   # not ":", whose failed redirection would end the script in dash
	sync &                   # a slow disk must not use up this unit's time before the next line
	timeout 5 systemctl poweroff && return
	note "poweroff failed, forcing"
	timeout 5 systemctl poweroff --force || { note "forced poweroff failed too"; rm -f "$D/poweroff"; }
}

suspending() { # runs just before systemd-suspend.service suspends
	mkdir -p "$D" || exit 0
	rm -f "$D/resumed"
	echo "$(alarms) $(keys)" > "$D/before"
}
resumed() { # runs at the end of systemd-suspend.service, only after a real suspend
	mkdir -p "$D" || exit 0
	echo "$(uptime_s) $(alarms)" > "$D/resumed.new"
	mv "$D/resumed.new" "$D/resumed"
}
own_wake() { # the alarm ended a suspend together with the start of this check; sets $why
	# River's kernels have no /sys/power/pm_wakeup_irq (CONFIG_PM_DEBUG is off), so the
	# interrupt counts before and after the suspend tell an alarm from a key.
	s=$(cat "$D/started" 2>/dev/null)
	r= a1= a0= k0=
	[ -r "$D/resumed" ] && read -r r a1 < "$D/resumed"
	[ -r "$D/before" ] && read -r a0 k0 < "$D/before"
	num "$s" || { why="no check start noted"; return 1; }
	num "$r" || { why="no suspend ended since the boot"; return 1; }
	[ "$r" -ge $((s - 3)) ] && [ "$r" -le $((s + 10)) ] ||
		{ why="phone was already awake (check at $s s, last resume at $r s)"; return 1; }
	num "$a0" && num "$a1" && num "$k0" || { why="alarm or key interrupts unknown"; return 1; }
	[ "$a1" -gt "$a0" ] || { why="not woken by the alarm"; return 1; }
	[ "$(keys)" = "$k0" ] || { why="key pressed"; return 1; }
	why="own wake (alarm interrupts $a0 to $a1)"
}
usb_awake() { # the condition under which river-usb-awake.sh holds its blocker, or soon will
	[ "$(usb)" = in ] || return 1
	timeout 3 systemctl is-active --quiet river-usb-awake.service || return 1
	v=$(rd $Q/voltage_now)
	num "$v" && [ "$v" -ge $AWAKE_FLOOR ]
}
can_sleep() { # sets $why
	[ ! -e "$D/poweroff" ] || { why="powering off"; return 1; }
	why=$(stand_down) && { why="stand down: $why"; return 1; }
	# never sleep without the next wake armed (also covers a timer stopped meanwhile)
	[ "$(timeout 3 systemctl show river-lowbatt.timer -p SubState --value 2>/dev/null)" = waiting ] ||
		{ why="timer not waiting"; return 1; }
	usb_awake && { why="USB present, river-usb-awake keeps the phone awake"; return 1; }
	b=$(timeout 3 busctl get-property org.freedesktop.login1 /org/freedesktop/login1 \
		org.freedesktop.login1.Manager BlockInhibited 2>/dev/null) ||
		{ why="inhibitors unknown"; return 1; }
	case $b in *sleep*) why="sleep is inhibited"; return 1 ;; esac
	own_wake
}
resleep() {
	# logind refuses while it still finishes the last resume: try up to three times
	for try in 1 2 3; do
		can_sleep || { note "stay awake: $why"; return; }
		if [ $dry = 1 ]; then note "DRY RUN: would suspend again: $why"; return; fi
		note "suspend again: $why"
		timeout 3 systemctl suspend && return
		[ $try = 3 ] || sleep 1
	done
	note "suspend refused three times: staying awake"
}

case $1 in
check) check ;;
suspending) suspending ;;
resumed) resumed ;;
resleep) resleep ;;
hold)
	shift
	echo "${*:-no reason given}" > "$HOLD" || exit 1
	systemctl stop river-lowbatt.timer river-lowbatt.service || exit 1
	note "hold: ${*:-no reason given}" ;;
release)
	rm -f "$HOLD" || exit 1
	if systemctl is-enabled --quiet river-lowbatt.timer; then
		systemctl start river-lowbatt.timer || exit 1
		note "released: next check within 2 minutes"
	else
		note "released, but the timer is not enabled"
	fi ;;
status)
	judge
	note "$line threshold=$thr dry=$dry"
	if why=$(stand_down); then note "standing down: $why"; else note "not standing down"; fi
	note "timer: $(systemctl is-active river-lowbatt.timer)" ;;
*) echo "usage: $0 check|resleep|suspending|resumed|hold [why]|release|status" >&2; exit 2 ;;
esac
exit 0
