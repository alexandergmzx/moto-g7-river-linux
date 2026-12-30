#!/bin/sh
# SPDX-License-Identifier: MIT
# Low-battery guard for daily use of river (runs on the phone as root, from systemd).
# Nothing else is known to power the phone off in time. The percentage moves on the newer kernels
# but can be more than ten points wrong, and near empty the phone was suspended by upower, not
# powered off (seen once, record of 2026-12-21 to 23). On river29 the percentage stays frozen.
# river-lowbatt.timer wakes the phone and starts one short check every 30 minutes. It never looks at
# the percentage, only at V_est, the estimated voltage at rest: V + |I| x 0.35 ohm. It powers off if
#   V_est is below the threshold twice: 3.65 V here, 3.75 V in river's /etc/river-lowbatt.conf, or
#   the measured voltage_now is below 3.35 V twice, whatever V_est says (hard floor),
# and both times the gauge is readable, the plug-in bit is readable and clear, and the battery is not
# charging.  Anything else, failed reads included, only logs.
# 0.35 ohm: about 0.31 ohm in fast load steps, more in slow ones. With 0.25 ohm the guard read "low"
# once at about half charge (2026-12-28). Not measured in the cold or much above 1 A.
# The first V_est uses the gauge's means (voltage_avg, current_avg). The driver takes them about
# every 30 s while awake and once at the wake-up, then over the sleep. In between it returns the same
# numbers, so the second V_est, 5 s later, uses voltage_now and current_now: both must be low. The
# first one uses these too when the means cannot be trusted: missing, not plausible, charging though
# no cable is in, more than 0.15 V above the single reading, or the very same numbers for 60 s.
# If the means are fine but the single reading is low, the 5-minute checks start and find out.
# USB power is the charger's plug-in bit (PMI632 0x1310 bit 4, through regmap debugfs), never the
# USB input ADC: reading that one restarts the charger's input (2026-12-21). The bit follows the
# voltage on the cable, not the plug: a cable in a port without power should read as no USB. It does
# not say that the battery charges: a powered cable may only feed the phone.
# No reading in the first 90 s after a start: the startup load distorts the voltage.
# It stands down while a hold exists or a test's own guard (river-batt-guard.sh) runs.
# Silent notices to the user's session (tell), without a sound, a buzz or a light:
#   below the threshold + 0.04 V, no cable: once "Battery low"; again only after a cable was seen in.
#   before a power-off with the screen on: 30 s to plug in. Screen off, no session or a notice that
#     failed: power off at once.
# Closer checks: below the threshold + 0.10 V, or measured below 3.45 V, no cable: from then on
# river-lowbatt-soon.timer adds a check every 5 minutes while the phone is awake anyway. It never
# wakes the phone and never suspends it. Half an hour of heavy use can take more than 0.04 V.
# After the check, river-lowbatt-sleep.service suspends the phone again, but only if this
# timer is what woke it and no key was pressed since. With the cable in it does so too, unless
# river-usb-awake.service runs and the battery is at that script's floor or above: then that
# script is about to take its sleep blocker. Without it nothing would put the phone back to sleep.
# Usage:
#   river-lowbatt check      one check (river-lowbatt.service)
#   river-lowbatt soon       the same check in between (river-lowbatt-soon.service)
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
R_MOHM=350                 # battery and path
FLOOR=3350000              # uV, measured: Motorola's own cutoff on river
STALE=60                   # seconds after which unchanged means are old: the driver renews them every 30 s
FAR=150000                 # uV by which the means may lie above the single reading
NOTICE=40000               # uV above the threshold at which the first notice comes
CLOSER=100000              # uV above the threshold at which the checks every 5 minutes start
NEAR=3450000               # uV, measured: they start here too, whatever V_est says
COUNT=30                   # seconds to plug in, screen on
Q=$SYS/class/power_supply/qcom-qg
MAP=$SYS/kernel/debug/regmap/0-02/registers   # 9 bytes a line: "1310: 10"
HOLD=$RUN/river-lowbatt.hold
D=$RUN/river-lowbatt       # state: started, before, resumed, poweroff, told, mean
SOON=river-lowbatt-soon.timer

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
tell() { # URGENCY SUMMARY BODY: a silent notice in the user's session; 1 = not shown
	for bus in "$RUN"/user/[1-9][0-9][0-9][0-9]*/bus; do
		[ -e "$bus" ] || continue
		who=$(stat -c %U "$bus") || continue
		# Phosh gives no feedback at all for the profile "none". Not suppress-sound as well: that
		# hint sets the profile to "quiet", which may still buzz.
		timeout -k 1 3 runuser -u "$who" -- env DBUS_SESSION_BUS_ADDRESS="unix:path=$bus" \
			notify-send -a Battery -i battery-caution-symbolic -u "$1" \
			-h string:x-phosh-fb-profile:none "$2" "$3" < /dev/null > /dev/null 2>&1 && return 0
	done
	return 1
}
stay_awake() { # no sleep while a notice is shown: river-lowbatt.timer is not armed until the check ends
	timeout 50 systemd-inhibit --what=sleep --who=river-lowbatt --why="battery notice" --mode=block sleep 45 > /dev/null 2>&1 &
	blocker=$!
}
may_sleep() { kill "$blocker" 2>/dev/null; }
screen_on() { # certain that it is lit
	for b in "$SYS"/class/backlight/*/bl_power; do [ "$(rd "$b")" = 0 ] && return 0; done
	return 1
}
sane() { # V I: a gauge that answers nonsense (0 V, 100 A) is not a readable gauge
	[ "$1" -ge 2500000 ] && [ "$1" -le 5000000 ] && [ "${2#-}" -le 10000000 ]
}
at_rest() { echo $(($1 + ${2#-} * R_MOHM / 1000)); }
means() { # the gauge's means into $mv, $mi and $mest; 1 = do not use them, $mean says why
	mv=$(rd $Q/voltage_avg) mi=$(rd $Q/current_avg) mean=none
	num "$mv" && num "${mi#-}" || return 1
	mean="$mv/$mi"
	sane "$mv" "$mi" || { mean="$mean,implausible"; return 1; }
	# the cable is out by now: then this window is from before
	[ "$mi" -le 0 ] || { mean="$mean,charging"; return 1; }
	mest=$(at_rest "$mv" "$mi")
	[ $((mest - $1)) -le $FAR ] || { mean="$mean,far"; return 1; }
	at=$(uptime_s) pv= pi= pt=
	[ -r "$D/mean" ] && read -r pv pi pt < "$D/mean"
	if [ "$mv $mi" = "$pv $pi" ]; then
		num "$at" && num "$pt" && [ $((at - pt)) -lt $STALE ] || { mean="$mean,old"; return 1; }
	elif [ "$2" = keep ]; then
		# without a note the next check could not tell old means from new ones
		{ echo "$mv $mi $at" > "$D/mean"; } 2>/dev/null || { mean="$mean,no-note"; return 1; }
	fi
}
judge() { # [means [keep]]: one reading into $line; 0 = low, 1 = not low or not certain
	v=$(rd $Q/voltage_now) i=$(rd $Q/current_now) u=$(usb)
	line="V=${v:--} I=${i:--} USB=$u" vest= low=0 floor=0 dip=0
	if ! num "$v" || ! num "${i#-}"; then line="read failed: $line"; return 1; fi
	sane "$v" "$i" || { line="read not plausible: $line"; return 1; }
	vest=$(at_rest "$v" "$i")
	[ "$vest" -ge "$thr" ] || dip=1
	if [ "${1:-}" = means ]; then
		means "$vest" "${2:-}" && vest=$mest
		line="V=$v I=$i mean=$mean USB=$u"
	fi
	line="V_est=$vest $line"
	[ "$vest" -ge "$thr" ] || low=1
	[ "$v" -ge $FLOOR ] || floor=1 dip=1
	[ $low$floor != 00 ] || { line="ok: $line"; return 1; }
	case $u in
	out) ;;
	in) line="low, USB present: $line"; return 1 ;;
	*) line="low, USB unknown: $line"; return 1 ;;
	esac
	[ "$i" -le 0 ] || { line="low, charging: $line"; return 1; }
	if [ $floor = 1 ]; then line="LOW, below the floor: $line"; else line="LOW: $line"; fi
}

early() { # no power-off: the notice, and the checks in between
	if [ "$u" = in ]; then
		rm -f "$D/told"
		timeout 3 systemctl stop --no-block $SOON
		return
	fi
	[ "$u" = out ] && num "$vest" || return
	near=0
	num "$v" && [ "$v" -lt $NEAR ] && near=1
	[ "$vest" -lt $((thr + CLOSER)) ] || [ $dip$near != 00 ] || return
	timeout 3 systemctl start --no-block $SOON
	# neither one dip nor a high load is a reason for a notice
	[ "$vest" -lt $((thr + NOTICE)) ] || { note "no notice yet: a check every 5 minutes"; return; }
	[ ! -e "$D/told" ] || return
	stay_awake
	if tell normal "Battery low" "River switches off soon. Plug in to go on."; then
		echo 1 > "$D/told"
		note "notice: battery low"
	else
		note "notice not shown"
	fi
	may_sleep
}
countdown() { # 0 = go on with the power-off, 1 = a cable is in, or the bit cannot be read
	screen_on || return 0
	stay_awake
	tell critical "Switching off in $COUNT seconds" "Battery empty. Plug in to stop." ||
		{ note "notice not shown: no countdown"; may_sleep; return 0; }
	note "countdown: $COUNT s"
	from=$(uptime_s) n=0
	while [ $n -lt $COUNT ]; do
		sleep 2
		n=$((n + 2))
		u=$(usb)
		[ "$u" != in ] || { tell normal "Switch-off stopped" "River is plugged in."; break; }
		now=$(uptime_s)
		! num "$now" || ! num "$from" || [ $((now - from)) -lt $COUNT ] || break
	done
	[ "$u" != out ] || return 0
	note "no power-off: USB $u in the countdown"
	may_sleep
	if [ "$u" = in ]; then early; else timeout 3 systemctl start --no-block $SOON; fi
	return 1
}
check() { # [soon]
	mkdir -p "$D" || note "no state folder: no suspend after this check"
	if [ "${1:-}" = soon ]; then
		# A oneshot unit at work is "activating", so is-active says no. An unknown answer: check.
		case $(timeout 3 systemctl show river-lowbatt.service -p ActiveState --value 2>/dev/null) in
		active | activating | deactivating) note "the main check runs"; return ;;
		esac
	else
		# only the main check notes its start: the suspend after it goes by that
		uptime_s > "$D/started"
		rm -f "$D/poweroff"
	fi
	why=$(stand_down) && { note "stand down: $why"; return; }
	up=$(uptime_s)
	if ! num "$up" || [ "$up" -lt $MIN_UP ]; then
		note "no reading: up ${up:--} s, less than $MIN_UP s"; return
	fi
	judge means keep; rc=$?
	note "$line threshold=$thr dry=$dry"
	[ $rc = 0 ] || { early; return; }
	low1=$low floor1=$floor vest1=$vest
	# No suspend between the readings: the timer is not armed again until this check ends.
	timeout 8 systemd-inhibit --what=sleep --who=river-lowbatt --why="second battery reading" \
		--mode=block sleep $GAP 2>/dev/null || sleep $GAP
	judge; rc=$?
	note "second reading: $line"
	twice=
	[ $rc$low1$low != 011 ] || twice="battery low"
	[ $rc$floor1$floor != 011 ] || twice="battery below the floor"
	if [ -z "$twice" ]; then
		# the first reading was low: it counts for the notice, also if the second one failed
		dip=1
		[ $rc != 0 ] || note "not twice by the same rule: no power-off"
		num "$vest" && [ "$vest" -lt "$vest1" ] || vest=$vest1
		early
		return
	fi
	countdown || return
	why=$(stand_down) && { note "stand down: $why"; return; }
	if [ $dry = 1 ]; then note "DRY RUN: would power off now"; return; fi
	note "POWEROFF: $twice twice, no USB"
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
soon) check soon ;;
suspending) suspending ;;
resumed) resumed ;;
resleep) resleep ;;
hold)
	shift
	echo "${*:-no reason given}" > "$HOLD" || exit 1
	systemctl stop river-lowbatt.timer $SOON river-lowbatt.service river-lowbatt-soon.service || exit 1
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
	judge means
	note "$line threshold=$thr dry=$dry"
	if why=$(stand_down); then note "standing down: $why"; else note "not standing down"; fi
	note "timer: $(systemctl is-active river-lowbatt.timer)" ;;
*) echo "usage: $0 check|soon|resleep|suspending|resumed|hold [why]|release|status" >&2; exit 2 ;;
esac
exit 0
