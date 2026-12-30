#!/bin/sh
# SPDX-License-Identifier: MIT
# Loads River's battery gauge driver at the start, as /usr/local/sbin/river-gauge from river-gauge.service. Root; dash or BusyBox ash.
#
# /etc/modprobe.d/river-gauge.conf keeps the driver from being loaded by itself, on every kernel. So whatever goes wrong here,
# the last step is always the kernel's own driver by name: without a gauge there is no low-battery switch-off and no charging.
# A driver that is already there is never taken out; the only one removed is the new one, if it brought no gauge.
# The kernel restarts the phone when a driver crashes, and then this script would load the same driver again. So every load of
# the new one is counted on disk first. The count goes away 2 minutes later, when the gauge still answers, and at an orderly
# shutdown. After two loads that ended without either, only the kernel's own driver, until river-gauge-setup.sh install.
# A driver that crashes later, in the first sleep for one, would still come back for ever. So a second count goes away only at
# an orderly shutdown: after five starts in a row that ended without one, whatever the reason, the same.
#
#   (nothing)   at the start of the phone
#   settled     2 minutes later, from a timer of its own
#   stop        at an orderly shutdown
#
# RIVER_ROOT and TICK are for the test on the PC.
set -u
S=${RIVER_ROOT:-}
TICK=${TICK:-1}
KERNEL=7.1.3-riverX18
LIB=$S/usr/local/lib/river-gauge
SUPPLY=$S/sys/class/power_supply/qcom-qg
MODULE=$S/sys/module/qcom_qg
RUN=$S/run/river-gauge
TRIES=$S/var/lib/river-gauge/tries
TRIES_MAX=2
ENDS=$S/var/lib/river-gauge/ends
ENDS_MAX=5

say() { echo "$*"; }
result() { # new | old | none, for whoever looks later
	mkdir -p "$RUN" && echo "$1" > "$RUN/driver"
}
gauge() { cat "$SUPPLY/voltage_now" > /dev/null 2>&1; }
gauge_within() { # TRIES
	n=0
	until gauge; do n=$((n + 1)); [ $n -lt "$1" ] || return 1; sleep "$TICK"; done
}
settle() { rm -f "$TRIES"; sync; }
forget() { rm -f "$TRIES" "$ENDS"; sync; }
read_count() { # FILE MAX: a damaged one counts as too many
	[ -e "$1" ] || { echo 0; return; }
	c=$(cat "$1" 2>/dev/null)
	case $c in [0-9]) echo "$c" ;; *) echo "$2" ;; esac
}
more() { # FILE COUNT: on disk when this returns
	mkdir -p "${1%/*}" && echo $(($2 + 1)) > "$1.new" && mv -f "$1.new" "$1" && sync && [ "$(cat "$1")" = $(($2 + 1)) ]
} 2>/dev/null
count() { more "$TRIES" "$tries" && more "$ENDS" "$ends"; }     # one more load, before it happens
adc() { grep -qs 'pmic@2:adc@3100$' "$S"/sys/bus/iio/devices/iio:device*/name; }

new_driver() {
	[ "$(cat "$S/proc/sys/kernel/osrelease")" = "$KERNEL" ] || { say "not $KERNEL: the kernel's own gauge driver"; return 1; }
	(cd "$LIB" && sha256sum -c qcom_qg.ko.sha256) > /dev/null 2>&1 || { say "the new gauge driver is missing or not the tested file"; return 1; }
	tries=$(read_count "$TRIES" $TRIES_MAX) ends=$(read_count "$ENDS" $ENDS_MAX)
	[ "$ends" -lt $ENDS_MAX ] || { say "$ends starts in a row ended without an orderly shutdown: the new gauge driver is not tried again"; return 1; }
	if [ "$tries" -gt 0 ]; then
		say "the phone went down soon after the new gauge driver was loaded, $tries in a row"
		[ "$tries" -lt $TRIES_MAX ] || { say "it is not tried again"; return 1; }
	fi
	# The gauge waits for the thermistor's ADC. That wait must not count as the new driver's fault
	n=0
	until adc; do n=$((n + 1)); [ $n -lt 30 ] || { say "no ADC after 30 s, going on"; break; }; sleep "$TICK"; done
	count || { say "the load cannot be noted on disk: the new gauge driver is not tried"; return 1; }
	# insmod does not read the kernel command line: both settings have to be given
	timeout 20 insmod "$LIB/qcom_qg.ko" follow_current=1 follow_volt=1 || { say "the new gauge driver did not load"; forget; return 1; }
	if gauge_within 10; then
		timeout 5 systemd-run --quiet --no-block --collect --unit=river-gauge-settled --on-active=120 /usr/local/sbin/river-gauge settled ||
			say "no timer for the count: it stays until an orderly shutdown"
		return 0
	fi
	say "no gauge from the new driver within 10 s"
	# Else modprobe would find a driver of that name and do nothing
	if timeout 20 rmmod qcom_qg; then forget; else say "the new driver could not be taken out"; fi
	return 1
}

case ${1:-} in
"") ;;
settled)
	if [ -e "$MODULE/parameters/follow_volt" ] && gauge; then settle; say "the new gauge driver has run for 2 minutes"
	else say "the new gauge driver does not answer: the count stays"; fi
	exit 0 ;;
stop) # with the kernel's own driver the counts stay, or the next start would try the new one again
	[ ! -e "$MODULE/parameters/follow_volt" ] || forget
	exit 0 ;;
*) say "usage: river-gauge [settled | stop]"; exit 2 ;;
esac
if [ -d "$MODULE" ]; then
	if [ -e "$MODULE/parameters/follow_volt" ]; then say "the new gauge driver is already loaded"; result new
	else say "the kernel's own gauge driver is already loaded and stays"; result old; fi
	exit 0
fi
if new_driver; then
	say "new gauge driver loaded, $(cat "$SUPPLY/voltage_now") uV"
	result new
	exit 0
fi
timeout 20 modprobe qcom_qg follow_current=1 || say "modprobe qcom_qg failed"
if gauge_within 10; then
	say "the kernel's own gauge driver loaded"
	result old
	exit 0
fi
say "NO BATTERY GAUGE: no low-battery switch-off, no charging. Restart River"
result none
exit 1
