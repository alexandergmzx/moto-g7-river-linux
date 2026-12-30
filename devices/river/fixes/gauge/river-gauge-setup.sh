#!/bin/sh
# SPDX-License-Identifier: MIT
# Puts River's new gauge driver in place, or takes it away again. Root, on the phone, from the folder with the five files.
# Loads and unloads nothing: both only count from the next start.
#
#   install   the files, the service, and the blacklist file last
#   undo      the blacklist file first, then the rest; the kernel's own driver was never touched
#   status    what is in place and which driver runs (reads only)
#
# RIVER_ROOT is for the test on the PC.
set -u
S=${RIVER_ROOT:-}
HERE=$(cd "$(dirname "$0")" && pwd)
KERNEL=7.1.3-riverX18
LIB=$S/usr/local/lib/river-gauge
BIN=$S/usr/local/sbin/river-gauge
UNIT=$S/etc/systemd/system/river-gauge.service
CONF=$S/etc/modprobe.d/river-gauge.conf
OWN=$S/var/lib/river-gauge               # the counts of loads that did not end well

die() { echo "river-gauge-setup: $*" >&2; exit 1; }
put() { # MODE FILE TARGET: whole or not at all
	mkdir -p "${3%/*}" && cp "$HERE/$2" "$3.new" && chmod "$1" "$3.new" && mv -f "$3.new" "$3" && cmp -s "$HERE/$2" "$3" ||
		{ rm -f "$3.new"; die "could not write $3"; }
}

case ${1:-} in
install)
	[ "$(cat "$S/proc/sys/kernel/osrelease")" = "$KERNEL" ] || die "only on $KERNEL"
	(cd "$HERE" && sha256sum -c qcom_qg.ko.sha256) > /dev/null 2>&1 || die "qcom_qg.ko is not the tested file"
	# The way back has to be there before the new one goes in
	find "$S/usr/lib/modules/$KERNEL" -name 'qcom_qg.ko*' 2>/dev/null | grep -q . || die "the kernel's own gauge driver is missing"
	rm -f "$OWN/tries" "$OWN/ends"
	put 644 qcom_qg.ko "$LIB/qcom_qg.ko"
	put 644 qcom_qg.ko.sha256 "$LIB/qcom_qg.ko.sha256"
	put 755 river-gauge.sh "$BIN"
	put 644 river-gauge.service "$UNIT"
	systemctl daemon-reload || die "systemctl daemon-reload failed"
	systemctl enable river-gauge.service || die "the service could not be enabled; the blacklist file was not written"
	sync
	put 644 river-gauge.conf "$CONF"
	sync
	echo "in place; from the next start on"
	;;
undo)
	rm -f "$CONF"
	[ ! -e "$CONF" ] || die "could not remove $CONF; nothing else was removed"
	sync
	if [ -e "$UNIT" ]; then systemctl disable river-gauge.service || die "the service could not be disabled; run undo again"; fi
	rm -f "$UNIT" "$BIN" "$LIB/qcom_qg.ko" "$LIB/qcom_qg.ko.sha256" "$OWN/tries" "$OWN/tries.new" "$OWN/ends" "$OWN/ends.new"
	rmdir "$LIB" "$OWN" 2>/dev/null
	systemctl daemon-reload
	sync
	for f in "$UNIT" "$BIN" "$LIB" "$OWN"; do [ ! -e "$f" ] || die "$f is still there"; done
	echo "removed; the kernel's own driver is used from the next start on"
	;;
status)
	for f in "$CONF" "$UNIT" "$BIN" "$LIB/qcom_qg.ko" "$LIB/qcom_qg.ko.sha256"; do
		if [ -e "$f" ]; then echo "there    ${f#"$S"}"; else echo "missing  ${f#"$S"}"; fi
	done
	echo "loads that did not end well: $(cat "$OWN/tries" 2>/dev/null || echo 0)"
	echo "starts without an orderly shutdown since: $(cat "$OWN/ends" 2>/dev/null || echo 0)"
	echo "running  $(cat "$S/run/river-gauge/driver" 2>/dev/null || echo unknown)"
	for p in follow_current follow_volt; do echo "$p $(cat "$S/sys/module/qcom_qg/parameters/$p" 2>/dev/null || echo -)"; done
	;;
*) die "usage: river-gauge-setup.sh install | undo | status" ;;
esac
