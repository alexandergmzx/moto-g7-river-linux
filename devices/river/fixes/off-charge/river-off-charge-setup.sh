#!/bin/sh
# SPDX-License-Identifier: MIT
# Puts the log of River's starts in place, or takes it away again. Root, on the phone, from the folder with the three files.
#   install   the program and the service. Writes no line: that happens at the next start, or with
#             systemctl start river-off-charge-log.service
#   undo      removes both. The log itself stays; the command to delete it is shown
#   status    what is in place, and the last lines of the log (reads only)
# RIVER_ROOT is for the test on the PC.
set -u
S=${RIVER_ROOT:-}
HERE=$(cd "$(dirname "$0")" && pwd)
NAME=river-off-charge-log.service
BIN=$S/usr/local/sbin/river-off-charge
UNIT=$S/etc/systemd/system/$NAME
LOG=$S/var/lib/river-off-charge/log

die() { echo "river-off-charge-setup: $*" >&2; exit 1; }
put() { # MODE FILE TARGET: whole or not at all
	mkdir -p "${3%/*}" && cp "$HERE/$2" "$3.new" && chmod "$1" "$3.new" && mv -f "$3.new" "$3" && cmp -s "$HERE/$2" "$3" ||
		{ rm -f "$3.new"; die "could not write $3; run undo"; }
}
root() { [ -n "$S" ] || [ "$(id -u)" = 0 ] || die "only as root"; }

case ${1:-} in
install)
	root
	for f in river-off-charge $NAME; do [ -s "$HERE/$f" ] || die "$f is not in $HERE; nothing was changed"; done
	# Another version in that place: not ours to overwrite, and undo would delete it
	[ ! -e "$BIN" ] || cmp -s "$HERE/river-off-charge" "$BIN" || die "another $BIN is already there; nothing was changed"
	put 755 river-off-charge "$BIN"
	put 644 $NAME "$UNIT"
	systemctl daemon-reload || die "systemctl daemon-reload failed; run undo"
	systemctl enable $NAME || die "the service could not be enabled; run undo"
	sync
	echo "in place; one line at every start from now on, in ${LOG#"$S"}"
	;;
undo)
	root
	if [ -e "$UNIT" ]; then systemctl disable --now $NAME || die "the service could not be disabled; run undo again"; fi
	rm -f "$UNIT" "$UNIT.new" "$BIN.new"
	if [ -e "$BIN" ] && ! cmp -s "$HERE/river-off-charge" "$BIN"; then echo "$BIN is another version and stays"
	else rm -f "$BIN"; [ ! -e "$BIN" ] || die "$BIN is still there"; fi
	[ ! -e "$UNIT" ] || die "$UNIT is still there"
	systemctl daemon-reload || die "the files are gone, but systemctl daemon-reload failed"
	sync
	echo "removed"
	[ ! -e "$LOG" ] || echo "the log stays; to delete it: rm $LOG"
	;;
status)
	for f in "$UNIT" "$BIN"; do
		if [ -e "$f" ]; then echo "there    ${f#"$S"}"; else echo "missing  ${f#"$S"}"; fi
	done
	echo "service  $(systemctl is-enabled $NAME 2>/dev/null || echo "not enabled")"
	if [ -s "$LOG" ]; then echo "lines    $(wc -l < "$LOG")"; tail -n 5 "$LOG"; else echo "lines    0"; fi
	;;
*) die "usage: river-off-charge-setup.sh install | undo | status" ;;
esac
