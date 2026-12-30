#!/bin/sh
# SPDX-License-Identifier: MIT
# ExecStopPost of the river-radio-audio user unit: whatever happened, unroute the FM input, give
# MultiMedia2 its profile input back, resume the mic source and restore the card profile that
# river-radio-audio.sh found at its start (it keeps it in /tmp/radio/profile-before; without that
# file it never touched the profile, so nothing is restored).
# Then stops the river-radio daemon (its SIGTERM path disables the receiver), as fm-live-post.sh
# stopped river-fmlisten. Works as the user or as root; as the user it needs RIVER_PIN (the
# phone's sudo PIN) in its environment.
#
# App mode (FM_V4L2_PID set, ExecStopPost of river-fm-audio): only what the files in $RUNTIME_DIRECTORY say
# was changed is put back, and nothing at all if river-radio-audio.sh finished its own cleanup.
if [ -n "${FM_V4L2_PID:-}" ]; then
	O=${RUNTIME_DIRECTORY:?}
	[ -e "$O/dirty" ] || exit 0
	export XDG_RUNTIME_DIR=/run/user/$(id -u) DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$(id -u)/bus
	get() { head -n1 "$O/$1" 2>/dev/null; }
	rc=0
	slimbus=$(get slimbus-before)
	if [ -n "$slimbus" ]; then
		/usr/bin/amixer -q -c0 cset name='MultiMedia2 Mixer INTERNAL_FM_TX' 0 || rc=1
		/usr/bin/amixer -q -c0 cset name='MultiMedia2 Mixer SLIMBUS_0_TX' "$slimbus" || rc=1
	fi
	volume=$(get volume-before)
	# saved on the headphones only: on the speaker the volume is the user's. Unquoted: one value per channel
	[ -z "$volume" ] || pactl set-sink-volume "$(get sink)" $volume || rc=1
	src=$(get source-resumed)
	[ -z "$src" ] || pactl suspend-source "$src" 0 || rc=1
	prof=$(get profile-before)
	[ -z "$prof" ] || pactl set-card-profile alsa_card.platform-sound "$prof" || rc=1
	[ $rc != 0 ] || rm -f "$O/dirty"
	exit $rc
fi
/usr/bin/amixer -q -c0 cset name='MultiMedia2 Mixer INTERNAL_FM_TX' 0
/usr/bin/amixer -q -c0 cset name='MultiMedia2 Mixer SLIMBUS_0_TX' 1
pa() {
	if [ "$(id -u)" = 0 ]; then
		runuser -u user -- env XDG_RUNTIME_DIR=/run/user/10000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/10000/bus pactl "$@"
	else
		XDG_RUNTIME_DIR=/run/user/$(id -u) DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$(id -u)/bus pactl "$@"
	fi
}
for s in $(pa list short sources 2>/dev/null | awk '/platform-sound/ && !/monitor/ {print $2}'); do
	pa suspend-source "$s" 0 2>/dev/null
done
before=/tmp/radio/profile-before
prof=$(head -n1 "$before" 2>/dev/null)
if [ -n "$prof" ]; then
	pa set-card-profile alsa_card.platform-sound "$prof" 2>/dev/null && rm -f "$before"
fi
if [ "$(id -u)" = 0 ]; then systemctl stop river-radio 2>/dev/null
elif [ -n "${RIVER_PIN:-}" ]; then echo "$RIVER_PIN" | sudo -S -p '' systemctl stop river-radio 2>/dev/null
else echo "river-radio-post: RIVER_PIN is not set: cannot stop the river-radio unit (sudo)" >&2; exit 2; fi
exit 0
