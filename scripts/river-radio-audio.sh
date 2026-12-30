#!/bin/sh
# SPDX-License-Identifier: MIT
# Audio side of river-radio.py on river31: the FM core's audio (INT_FM_TX, hw:0,1) is captured by
# arecord into a FIFO and played by paplay to the PulseAudio Headphones or Speaker sink. Derived
# from fm-live.sh (river31-live sheet) without the per-station loop; it never talks to the FM
# receiver (the river-radio daemon owns it). Started by `river-radio.py start` as the user unit
# river-radio-audio (KillMode=mixed, ExecStopPost river-radio-post.sh); runs until SIGTERM or
# until the daemon's socket goes away.
# Routing as in fm-live.sh: MultiMedia2's SLIMBUS_0_TX input is cleared, only INTERNAL_FM_TX is
# connected, PulseAudio's mic source is suspended so hw:0,1 is free. A poll every 2 s stops the run
# if the daemon is gone or failed, the routing changes, a DSP/FM kernel message appears, or the
# battery V_est drops below 3.75 V.
# Volume: on the headphones the sink starts at 60 % and is capped at 70 % (hearing). On the speaker this script
# never sets, saves or restores it: the phone's own slider decides, also while playing.
# FM_BOOST=1 (default 0) is for a weak station on the speaker: about +12 dB in the player. It lifts the hiss by the
# same amount and distorts a strong station. It does nothing on the headphones. If the phone's own sound settings
# switch to them while it plays, PulseAudio takes the boosted sound along: the output is then looked at 4 times a second.
# On any exit: arecord stopped and hw:0,1 closed, paplay stopped, then FM unrouted, SLIMBUS_0_TX
# restored, mic source resumed, card profile restored, then the river-radio daemon stopped (its
# SIGTERM path disables the receiver). The run also stops if the sink or its port goes away.
# Output: FM_OUT=headphones (default; the Headphones profile is selected first when another output
# is active) or FM_OUT=speaker (Speaker profile). Either switch comes BEFORE any FM routing, and
# the speaker gains are checked against the caps. The profile found at the start is restored at
# the end; it is also kept in profile-before, next to the log, for river-radio-post.sh.
# The earphones stay plugged in: they are the antenna.
# Log: /tmp/radio/audio.txt
# App mode: with FM_V4L2_PID a V4L2 client owns the receiver instead of the legacy daemon. Then no PIN and
# no sudo are needed; the kernel-log watch runs only if RIVER_PIN is set. What must be put back is kept as
# files in $RUNTIME_DIRECTORY (of the user unit river-fm-audio), so that river-radio-post.sh can restore it
# after a hard kill. "dirty" is there from the first change until cleanup
# has put everything back; if one step fails, it stays and river-radio-post.sh tries again.
owner=${FM_V4L2_PID:-}
if [ -n "$owner" ]; then
	case "$owner" in *[!0-9]*) exit 2 ;; esac
	O=${RUNTIME_DIRECTORY:-}
	[ -n "$O" ] || O=$(mktemp -d "${XDG_RUNTIME_DIR:-/tmp}/fm-audio.XXXXXX") || exit 2
else
	O=/tmp/radio; mkdir -p "$O"
fi
LOG=$O/audio.txt; : > "$LOG"
rm -f "$O/profile-before" "$O/dirty" "$O/volume-before" "$O/slimbus-before" "$O/sink" "$O/source-resumed"   # old ones must not be restored
SOCK=/run/river-radio.sock
export XDG_RUNTIME_DIR=/run/user/$(id -u) DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$(id -u)/bus
# The phone's sudo PIN comes from RIVER_PIN (river-radio.py passes it to this unit).
PIN=${RIVER_PIN:-}
[ -n "$PIN" ] || [ -n "$owner" ] || { echo "RIVER_PIN is not set: export RIVER_PIN=<the phone's sudo PIN> first" | tee -a "$LOG" >&2; exit 2; }
su() { echo "$PIN" | sudo -S -p '' "$@"; }
say() { echo "$(cut -d' ' -f1 /proc/uptime) $*" | tee -a "$LOG"; }
g() { amixer -c0 cget name="$1" | sed -n 's/.*: values=//p'; }
c() { amixer -q -c0 cset name="$1" "$2" || { say "FAIL cset $1 = $2"; exit 3; }; }
vest() { v=$(cat /sys/class/power_supply/qcom-qg/voltage_now); i=$(cat /sys/class/power_supply/qcom-qg/current_now); echo $((v - i * OHM / 100)); }
vol() { v=$(pactl get-sink-volume "$SINK" | grep -o '[0-9]*%' | head -1 | tr -d %); echo "${v:-999}"; }
# Is the capture device open? Readable without root, unlike other users' files for fuser
pcm_busy() { s=$(head -n1 /proc/asound/card0/pcm1c/sub0/status) && [ "$s" != closed ]; }
dsp() { [ -n "$PIN" ] || return 0; su dmesg | tail -n +$((dm0 + 1)) | grep -v 'smd-edge: set_state(APPS_FM, [0-9])' \
	| grep -iE 'AFE enable for port 0x3005 failed|q6afe|q6adm|q6asm|apr|adsp|oops|bug:|warning|wcnss|pronto|remoteproc|APPS_FM.*busy|did not enter'; }
daemon_ok() {
	if [ -n "$owner" ]; then kill -0 "$owner" 2>/dev/null; return; fi
	[ -S "$SOCK" ] && systemctl is-active -q river-radio
}
OUT=${FM_OUT:-headphones}
# OHM: battery resistance in 1/100 ohm, for V_est. GAIN: paplay's volume, 65536 = unchanged; the scale is cubic, so
# 103000 is 60 * log10(103000 / 65536) = +11.8 dB.
GAIN=65536
case $OUT in headphones) PORT=Headphones OHM=25 ;; speaker) PORT=Speaker OHM=35 ;; *) echo "FM_OUT: headphones|speaker"; exit 2 ;; esac
case ${FM_BOOST:-0} in 0) ;; 1) [ $OUT != speaker ] || GAIN=103000 ;; *) echo "FM_BOOST: 0|1"; exit 2 ;; esac
daemon_ok || { say "river-radio daemon not running: stop"; exit 3; }
# the sound card only: a Bluetooth device is a card with an active profile too
PROF0=$(LC_ALL=C pactl list cards | awk '/^Card #/ { f = 0 } $1 == "Name:" && $2 == "alsa_card.platform-sound" { f = 1 } f' \
	| sed -n 's/^[[:space:]]*Active Profile: //p' | head -1)
[ -z "$PROF0" ] || printf '%s\n' "$PROF0" > "$O/profile-before"
PROF0=${PROF0:-HiFi (Headphones, Mic)}
switched=; failed=
restore_profile() {
	[ -z "$switched" ] || pactl set-card-profile alsa_card.platform-sound "$PROF0" 2>/dev/null \
		|| { say "WARNING: sound output not restored, it was $PROF0"; failed=1; }
}
undo() { "$@" 2>/dev/null || { say "WARNING: not restored: $*"; failed=1; }; }
want=
case $OUT:$PROF0 in
speaker:*) want='Mic, Speaker|Speaker, Mic' ;;
headphones:*Headphones*) ;;   # already there, with whichever microphone
headphones:*) want='Headphones, Mic|Mic, Headphones' ;;
esac
if [ -n "$want" ]; then
	SP=$(pactl list cards | grep -oE "HiFi \\(($want)\\)" | head -1)
	[ -n "$SP" ] || { say "no $PORT profile"; exit 3; }
	trap 'exit 0' TERM HUP INT
	trap restore_profile EXIT   # until cleanup takes over below
	switched=1; : > "$O/dirty"
	pactl set-card-profile alsa_card.platform-sound "$SP" || { say "profile switch failed"; exit 3; }
	sleep 1
fi
SINK=$(pactl list short sinks | awk '$2 ~ /platform-sound/ {print $2; exit}')
pactl list sinks | grep -q "Active Port: .*$PORT" || SINK=
SRC=$(pactl list short sources | awk '/platform-sound/ && !/monitor/ {print $2; exit}')
[ -n "$SINK" ] || { say "no $PORT sink (profile?): stop"; exit 3; }
FIFO=$O/fifo; rm -f "$FIFO"; mkfifo "$FIFO"
ar=; pp=; saved=; previous_volume=; resumed=; routed=

stop_audio() {
	if [ -n "$ar" ]; then kill $ar 2>/dev/null; wait $ar 2>/dev/null; ar=; fi
	k=0; while pcm_busy && [ $k -lt 25 ]; do sleep 0.2; k=$((k + 1)); done
	if [ -n "$pp" ]; then
		k=0; while kill -0 $pp 2>/dev/null && [ $k -lt 10 ]; do sleep 0.2; k=$((k + 1)); done
		kill $pp 2>/dev/null; wait $pp 2>/dev/null; pp=
	fi
}
cleanup() {
	stop_audio
	[ -z "$routed" ] || undo amixer -q -c0 cset name='MultiMedia2 Mixer INTERNAL_FM_TX' 0
	[ -z "$saved" ] || undo amixer -q -c0 cset name='MultiMedia2 Mixer SLIMBUS_0_TX' "$saved"
	if [ -n "$owner" ] && [ -n "$previous_volume" ]; then
		# Restore the original per-channel volume before changing profiles.
		undo pactl set-sink-volume "$SINK" $previous_volume
	fi
	[ -z "$resumed" ] || undo pactl suspend-source "$SRC" 0
	# after a failure the profile is left to river-radio-post.sh: the volume belongs to this profile's sink
	[ -n "$owner" ] && [ -n "$failed" ] || restore_profile
	rm -f "$FIFO"
	[ "$(g 'MultiMedia2 Mixer INTERNAL_FM_TX')" = off ] || say "WARNING: INTERNAL_FM_TX not off"
	say "cleanup: INTERNAL_FM_TX=$(g 'MultiMedia2 Mixer INTERNAL_FM_TX') SLIMBUS_0_TX=$(g 'MultiMedia2 Mixer SLIMBUS_0_TX') overruns $(grep -c -i overrun $O/arecord.err 2>/dev/null)"
	[ -n "$failed" ] || rm -f "$O/dirty"
	if [ -n "$owner" ]; then
		return
	fi
	# no audio, no receiver: stop the daemon too (its SIGTERM path disables the receiver)
	python3 -I -c 'import socket;s=socket.socket(socket.AF_UNIX);s.settimeout(45);s.connect("/run/river-radio.sock");s.sendall(b"stop\n");s.recv(64)' 2>/dev/null
	su systemctl stop river-radio 2>/dev/null
	su systemctl is-active -q river-radio && say "WARNING: FM daemon still active"
}
trap 'say "stop requested"; exit 0' TERM HUP INT
trap cleanup EXIT

if [ $OUT = headphones ]; then
	[ "$(g 'AIF1TX1 Input 1')" = 0 ] || { say "AIF1TX1 routed: stop"; exit 3; }
else
	[ "$(g 'SPK Analog PCM Volume')" -le 8 ] && [ "$(g 'SPK Digital PCM Volume')" -le 817 ] || { say "speaker gains above the caps: stop"; exit 3; }
	[ "$(g 'AIF1TX1 Input 1')" != 0 ] || { say "Speaker device not routed: stop"; exit 3; }
fi
[ "$(vest)" -ge 3750000 ] || { say "V_est below 3.75 V: stop"; exit 3; }
dm0=0; [ -z "$PIN" ] || dm0=$(su dmesg | wc -l)
if [ -n "$owner" ] && [ $OUT = headphones ]; then
	previous_volume=$(LC_ALL=C pactl get-sink-volume "$SINK" | awk '/Volume:/ {for(i=1;i<=NF;i++) if($i=="/" && $(i-1) ~ /^[0-9]+$/) print $(i-1)}')
	[ -n "$previous_volume" ] || exit 3
	printf '%s\n' "$SINK" > "$O/sink"; echo $previous_volume > "$O/volume-before"
fi
: > "$O/dirty"
[ $OUT != headphones ] || pactl set-sink-volume "$SINK" 60% || exit 3
if [ -n "$SRC" ]; then
	state=$(pactl list short sources | awk -v n="$SRC" '$2==n {print $NF}')
	[ -n "$state" ] || exit 3
	if [ "$state" != SUSPENDED ] || [ -z "$owner" ]; then
		printf '%s\n' "$SRC" > "$O/source-resumed"
		pactl suspend-source "$SRC" 1 || exit 3
		resumed=1
	fi
fi
sleep 1
if pcm_busy; then say "capture PCM held by another program: stop"; exit 3; fi
saved=$(g 'MultiMedia2 Mixer SLIMBUS_0_TX')
[ -n "$saved" ] || exit 3
echo "$saved" > "$O/slimbus-before"
case $(g 'MultiMedia2 Mixer INTERNAL_FM_TX') in 0|off) ;; *) exit 3 ;; esac
routed=1
c 'MultiMedia2 Mixer SLIMBUS_0_TX' 0
bad=$(amixer -c0 controls | sed -n "s/.*name='\(MultiMedia2 Mixer [^']*\)'.*/\1/p" | while read -r n; do v=$(g "$n"); [ "$v" = 0 ] || [ "$v" = off ] || echo "$n=$v"; done)
[ -z "$bad" ] || { say "MultiMedia2 inputs not clear: $bad"; exit 3; }
c 'MultiMedia2 Mixer INTERNAL_FM_TX' 1
say "routed (SLIMBUS_0_TX saved as $saved); output $OUT, sink $SINK at $(vol) %; V_est $(vest)"

paplay --raw --format=s16le --rate=48000 --channels=2 --latency-msec=150 --volume=$GAIN -d "$SINK" < "$FIFO" & pp=$!
arecord -D hw:0,1 -f S16_LE -r 48000 -c 2 -t raw "$FIFO" 2>"$O/arecord.err" & ar=$!
[ $GAIN = 65536 ] || say "boost on: +12 dB, hiss included"
say "live: until stopped"
on_port() { pactl list sinks | grep -q "Active Port: .*$PORT"; }
while :; do
	if [ $GAIN = 65536 ]; then
		sleep 2
	else
		k=0
		while [ $k -lt 8 ]; do
			sleep 0.25
			on_port || { kill "$pp" 2>/dev/null; say "boost stopped at once"; break; }
			k=$((k + 1))
		done
	fi
	on_port && [ "$(vol)" != 999 ] || { say "$PORT sink or port gone (earphones unplugged?): stop"; exit 3; }
	kill -0 $ar 2>/dev/null || { say "arecord ended: stop"; exit 3; }
	daemon_ok || { say "FM daemon gone: stop"; exit 0; }
	kill -0 "$pp" 2>/dev/null || { say "paplay ended: stop"; exit 3; }
	[ -z "$owner" ] && grep -v ' request: ' "$O/daemon.txt" 2>/dev/null | grep -qE "Traceback|EPIPE|endpoint gone|: (CC|CS|TIMEOUT) status .* FAIL$" && { say "FM daemon failure: stop"; exit 3; }
	[ "$(g 'MultiMedia2 Mixer SLIMBUS_0_TX')" = 0 ] || [ "$(g 'MultiMedia2 Mixer SLIMBUS_0_TX')" = off ] || { say "SLIMBUS_0_TX re-routed: stop"; exit 3; }
	[ $OUT != headphones ] || [ "$(vol)" -le 70 ] || { pactl set-sink-volume "$SINK" 70%; say "volume capped at 70 %"; }
	[ "$(vest)" -ge 3750000 ] || { say "V_est below 3.75 V: stop"; exit 3; }
	[ -z "$(dsp)" ] || { say "DSP/FM kernel message: stop [$(dsp | tr '\n' '|')]"; exit 3; }
done
