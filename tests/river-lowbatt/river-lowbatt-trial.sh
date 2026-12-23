#!/bin/sh
# SPDX-License-Identifier: MIT
# Trial copy of the low-battery guard on river (phone side, root, BusyBox ash), all under /run:
# nothing is installed, and a restart or power-off removes everything, the raised threshold too.
# Steps and what to expect: docs/research/river-lowbatt-phone-trial.md
#   setup         units and script from the folder of this file into /run, dry run, timer stopped.
#                 In the trial the timer runs every 3 minutes instead of 30.
#   conf DRY UV   DRY 1 = only log, 0 = real; UV = threshold in uV (3650000 is the normal one)
#                 A dry run does not protect the battery: it neither powers off nor suspends again,
#                 while its alarms keep waking the phone. Do not leave one running.
#   sleep         suspend in 3 s; refused unless the trial's timer is armed, so an alarm is set, and
#                 while a sleep blocker is held (river-usb-awake keeps its own for up to 30 s after
#                 the cable is out). A suspend that is refused later shows in the guard's log.
#   undo          stop the timer and remove the trial's files
RUN=/run ETC=/etc USR=/usr
P=$RUN/river-lowbatt-trial
U=$RUN/systemd/system
from=${FROM:-$(dirname "$0")}
units="river-lowbatt.service river-lowbatt-sleep.service river-lowbatt.timer"
drop=$U/systemd-suspend.service.d
die() { echo "REFUSED: $*" >&2; exit 1; }
DRY_NOTE="dry run: does not protect the battery, run undo when done"
conf() { printf 'LOWBATT_DRY=%s\nLOWBATT_UV=%s\n' "$1" "$2" > "$RUN/river-lowbatt.conf"; }

case $1 in
setup)
	[ ! -e "$USR/local/sbin/river-lowbatt" ] && [ ! -e "$ETC/systemd/system/river-lowbatt.timer" ] ||
		die "the guard is installed on this phone"
	[ ! -e "$ETC/river-lowbatt.conf" ] || die "$ETC/river-lowbatt.conf exists"
	for f in $units suspend-resumed.conf river-lowbatt.sh; do [ -s "$from/$f" ] || die "no $f"; done
	conf 1 3650000 || die "cannot write the settings"    # dry before anything can start
	mkdir -p "$P" "$U" "$drop" && cp "$from/river-lowbatt.sh" "$P/river-lowbatt" || die "copy failed"
	for f in $units suspend-resumed.conf; do
		d=$U; [ "$f" != suspend-resumed.conf ] || d=$drop
		sed -e "s|/usr/local/sbin/river-lowbatt|/bin/sh /run/river-lowbatt-trial/river-lowbatt|" \
			-e 's|^OnUnitInactiveSec=30min$|OnUnitInactiveSec=3min|' "$from/$f" > "$d/$f" || die "copy failed"
	done
	systemctl daemon-reload || die "daemon-reload failed"
	echo "trial copy ready, timer not started; $DRY_NOTE" ;;
conf)
	case $2 in 0 | 1) ;; *) die "DRY is 0 or 1" ;; esac
	case $3 in [34][0-9][0-9][0-9][0-9][0-9][0-9]) ;; *) die "UV is seven digits, 3000000 or more" ;; esac
	conf "$2" "$3" || die "cannot write the settings"
	echo "dry=$2 threshold=$3"
	[ "$2" = 0 ] || echo "$DRY_NOTE" ;;
sleep)
	[ "$(systemctl show river-lowbatt.timer -p SubState --value)" = waiting ] ||
		die "the timer is not armed: nothing would wake the phone"
	b=$(timeout 3 busctl get-property org.freedesktop.login1 /org/freedesktop/login1 \
		org.freedesktop.login1.Manager BlockInhibited) || die "cannot read the sleep blockers"
	case $b in *sleep*) die "a sleep blocker is held (systemd-inhibit --list): wait 30 s and try again" ;; esac
	systemd-run --quiet --on-active=3 --timer-property=AccuracySec=1s -p SyslogIdentifier=river-lowbatt \
		sh -c 'systemctl suspend || echo "trial suspend refused"' || die "systemd-run failed"
	echo "suspend in 3 s" ;;
undo)
	systemctl stop river-lowbatt.timer river-lowbatt.service
	for f in $units; do rm -f "$U/$f"; done
	rm -f "$drop/suspend-resumed.conf" "$RUN/river-lowbatt.conf" "$P/river-lowbatt"
	rmdir "$drop" "$P" 2>/dev/null
	systemctl daemon-reload
	echo "trial copy removed" ;;
*) echo "usage: $0 setup|conf DRY UV|sleep|undo" >&2; exit 2 ;;
esac
