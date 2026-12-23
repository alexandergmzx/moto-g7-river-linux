#!/bin/sh
# SPDX-License-Identifier: MIT
# Keep river awake and reachable while USB power is present, and only then (root, BusyBox ash).
#   cable in   hold a sleep blocker
#   otherwise  (cable out, no power from the port, battery below FLOOR_UV whatever the cable says,
#              or a state that cannot be read) let the blocker go; then, if no sound plays and
#              the screen stays off for OFF_ROUNDS rounds in a row (30 of 30 s: 15 min awake),
#              suspend, and try again every round while that is refused. Without this the phone could stay awake on battery: a desktop whose idle
#              suspend was refused once does not have to ask again. Rounds and not the clock, so
#              time asleep does not count and a phone just woken is not sent back at once.
# The screen may blank as usual. Reads the PMI632 plug-in bit (0x1310 bit 4) through regmap, never
# the USB input ADC: reading that one restarts the charger's input (2026-12-21).
# Start (a restart of the phone removes it). It has no time limit and comes back if it dies: with
# the script gone and an idle suspend refused before, nothing would put the phone to sleep:
#   systemd-run --unit=river-usb-awake -p Restart=always -p RestartSec=5 sh /tmp/river-usb-awake.sh
# Stop: systemctl stop river-usb-awake; then suspend the phone, or wake it and let it go idle
# RIVER_ROOT, EVERY_S and OFF_ROUNDS are for the host test.
set -u
S=${RIVER_ROOT:-}
EVERY_S=${EVERY_S:-30}
OFF_ROUNDS=${OFF_ROUNDS:-30}
FLOOR_UV=3700000
MAP=$S/sys/kernel/debug/regmap/0-02/registers
hold='' off=0

say() { echo "river-usb-awake: $*"; }
usb() { # in, out, low or unknown
	v=$(cat "$S/sys/class/power_supply/qcom-qg/voltage_now" 2>/dev/null)
	case $v in '' | *[!0-9]*) echo unknown; return ;; esac
	[ "$v" -ge $FLOOR_UV ] || { echo low; return; }
	line=$(dd if="$MAP" bs=9 skip=$((0x1310)) count=1 2>/dev/null)
	case $line in
	"1310: "[0-9a-f][0-9a-f]) if [ $((0x${line#1310: } & 0x10)) -ne 0 ]; then echo in; else echo out; fi ;;
	*) echo unknown ;;
	esac
}
sound() { grep -qs '^state: RUNNING' "$S"/proc/asound/card*/pcm*/sub*/status; }
screen_on() { grep -qsx enabled "$S"/sys/class/drm/card*-DSI-*/enabled; }
take() {
	[ -z "$hold" ] || kill -0 "$hold" 2>/dev/null || hold=''
	[ -z "$hold" ] || return 0
	systemd-inhibit --what=sleep --mode=block --who=river-usb-awake --why="USB power present" sleep 86400 &
	hold=$!
	say "USB in: taking the sleep blocker"
}
release() {
	[ -n "$hold" ] || return 0
	kill "$hold" 2>/dev/null; wait "$hold" 2>/dev/null; hold=''
	say "USB $1: sleep blocker released"
}
trap 'release stop; exit 0' INT TERM

while :; do
	u=$(usb)
	if [ "$u" = in ]; then
		take; off=0
	else
		release "$u"
		if screen_on || sound; then off=0; else off=$((off + 1)); fi
		if [ "$off" -ge "$OFF_ROUNDS" ]; then
			say "USB $u and the screen off for $off rounds: suspend"
			if systemctl suspend; then off=0; else say "suspend refused, again next round"; fi
		fi
	fi
	sleep "$EVERY_S" &
	wait $!
done
