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
# battery V_est drops below 3.75 V; the sink volume starts at 60 % and is capped at 70 %.
# On any exit: arecord stopped and hw:0,1 closed, paplay stopped, then FM unrouted, SLIMBUS_0_TX
# restored, mic source resumed, card profile restored, then the river-radio daemon stopped (its
# SIGTERM path disables the receiver). The run also stops if the sink or its port goes away.
# Output: FM_OUT=headphones (default) or FM_OUT=speaker (Speaker profile switched BEFORE any FM
# routing, gains checked against the caps). The earphones stay plugged in: they are the antenna.
# Log: /tmp/radio/audio.txt
# The foreground V4L2 client owns the receiver instead of the legacy daemon.
owner=${FM_V4L2_PID:-}
if [ -n "$owner" ]; then
	case "$owner" in *[!0-9]*) exit 2 ;; esac
	O=$(mktemp -d "${XDG_RUNTIME_DIR:-/tmp}/fm-audio.XXXXXX") || exit 2
else
	O=/tmp/radio; mkdir -p "$O"
fi
LOG=$O/audio.txt; : > "$LOG"
SOCK=/run/river-radio.sock
export XDG_RUNTIME_DIR=/run/user/$(id -u) DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$(id -u)/bus
# The phone's sudo PIN comes from RIVER_PIN (river-radio.py passes it to this unit).
PIN=${RIVER_PIN:-}
[ -n "$PIN" ] || { echo "RIVER_PIN is not set: export RIVER_PIN=<the phone's sudo PIN> first" | tee -a "$LOG" >&2; exit 2; }
su() { echo "$PIN" | sudo -S -p '' "$@"; }
say() { echo "$(cut -d' ' -f1 /proc/uptime) $*" | tee -a "$LOG"; }
g() { amixer -c0 cget name="$1" | sed -n 's/.*: values=//p'; }
c() { amixer -q -c0 cset name="$1" "$2" || { say "FAIL cset $1 = $2"; exit 3; }; }
vest() { v=$(cat /sys/class/power_supply/qcom-qg/voltage_now); i=$(cat /sys/class/power_supply/qcom-qg/current_now); echo $((v - i / 4)); }
vol() { v=$(pactl get-sink-volume "$SINK" | grep -o '[0-9]*%' | head -1 | tr -d %); echo "${v:-999}"; }
dsp() { su dmesg | tail -n +$((dm0 + 1)) | grep -v 'smd-edge: set_state(APPS_FM, [0-9])' \
	| grep -iE 'AFE enable for port 0x3005 failed|q6afe|q6adm|q6asm|apr|adsp|oops|bug:|warning|wcnss|pronto|remoteproc|APPS_FM.*busy|did not enter'; }
daemon_ok() {
	if [ -n "$owner" ]; then kill -0 "$owner" 2>/dev/null; return; fi
	[ -S "$SOCK" ] && systemctl is-active -q river-radio
}
OUT=${FM_OUT:-headphones}
case $OUT in headphones) PORT=Headphones ;; speaker) PORT=Speaker ;; *) echo "FM_OUT: headphones|speaker"; exit 2 ;; esac
daemon_ok || { say "river-radio daemon not running: stop"; exit 3; }
PROF0=$(pactl list cards | sed -n 's/^[[:space:]]*Active Profile: //p' | head -1)
PROF0=${PROF0:-HiFi (Headphones, Mic)}
if [ $OUT = speaker ]; then
	SP=$(pactl list cards | grep -oE 'HiFi \((Mic, Speaker|Speaker, Mic)\)' | head -1)
	[ -n "$SP" ] || { say "no Speaker profile"; exit 3; }
	pactl set-card-profile alsa_card.platform-sound "$SP" || { say "profile switch failed"; exit 3; }
	sleep 1
fi
SINK=$(pactl list short sinks | awk '$2 ~ /platform-sound/ {print $2; exit}')
pactl list sinks | grep -q "Active Port: .*$PORT" || SINK=
SRC=$(pactl list short sources | awk '/platform-sound/ && !/monitor/ {print $2; exit}')
[ -n "$SINK" ] || { say "no $PORT sink (profile?): stop"; [ $OUT = speaker ] && pactl set-card-profile alsa_card.platform-sound "$PROF0"; exit 3; }
FIFO=$O/fifo; rm -f "$FIFO"; mkfifo "$FIFO"
ar=; pp=; saved=; previous_volume=; resumed=; routed=

stop_audio() {
	if [ -n "$ar" ]; then kill $ar 2>/dev/null; wait $ar 2>/dev/null; ar=; fi
	k=0; while su fuser /dev/snd/pcmC0D1c >/dev/null 2>&1 && [ $k -lt 25 ]; do sleep 0.2; k=$((k + 1)); done
	if [ -n "$pp" ]; then
		k=0; while kill -0 $pp 2>/dev/null && [ $k -lt 10 ]; do sleep 0.2; k=$((k + 1)); done
		kill $pp 2>/dev/null; wait $pp 2>/dev/null; pp=
	fi
}
cleanup() {
	stop_audio
	[ -z "$routed" ] || amixer -q -c0 cset name='MultiMedia2 Mixer INTERNAL_FM_TX' 0
	[ -n "$saved" ] && amixer -q -c0 cset name='MultiMedia2 Mixer SLIMBUS_0_TX' "$saved"
	if [ -n "$owner" ] && [ -n "$previous_volume" ]; then
		# Restore the original per-channel volume before changing profiles.
		pactl set-sink-volume "$SINK" $previous_volume
	fi
	[ -n "$resumed" ] && pactl suspend-source "$SRC" 0 2>/dev/null
	[ $OUT = speaker ] && pactl set-card-profile alsa_card.platform-sound "$PROF0" 2>/dev/null
	rm -f "$FIFO"
	[ "$(g 'MultiMedia2 Mixer INTERNAL_FM_TX')" = off ] || say "WARNING: INTERNAL_FM_TX not off"
	say "cleanup: INTERNAL_FM_TX=$(g 'MultiMedia2 Mixer INTERNAL_FM_TX') SLIMBUS_0_TX=$(g 'MultiMedia2 Mixer SLIMBUS_0_TX') overruns $(grep -c -i overrun $O/arecord.err 2>/dev/null)"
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
dm0=$(su dmesg | wc -l)
if [ -n "$owner" ]; then
	previous_volume=$(LC_ALL=C pactl get-sink-volume "$SINK" | awk '/Volume:/ {for(i=1;i<=NF;i++) if($i=="/" && $(i-1) ~ /^[0-9]+$/) print $(i-1)}')
	[ -n "$previous_volume" ] || exit 3
fi
pactl set-sink-volume "$SINK" 60% || exit 3
if [ -n "$SRC" ]; then
	state=$(pactl list short sources | awk -v n="$SRC" '$2==n {print $NF}')
	[ -n "$state" ] || exit 3
	if [ "$state" != SUSPENDED ] || [ -z "$owner" ]; then
		pactl suspend-source "$SRC" 1 || exit 3
		resumed=1
	fi
fi
sleep 1
h=$(su fuser /dev/snd/pcmC0D1c 2>/dev/null); [ -z "$h" ] || { say "capture PCM held by $h: stop"; exit 3; }
saved=$(g 'MultiMedia2 Mixer SLIMBUS_0_TX')
[ -n "$saved" ] || exit 3
case $(g 'MultiMedia2 Mixer INTERNAL_FM_TX') in 0|off) ;; *) exit 3 ;; esac
routed=1
c 'MultiMedia2 Mixer SLIMBUS_0_TX' 0
bad=$(amixer -c0 controls | sed -n "s/.*name='\(MultiMedia2 Mixer [^']*\)'.*/\1/p" | while read -r n; do v=$(g "$n"); [ "$v" = 0 ] || [ "$v" = off ] || echo "$n=$v"; done)
[ -z "$bad" ] || { say "MultiMedia2 inputs not clear: $bad"; exit 3; }
c 'MultiMedia2 Mixer INTERNAL_FM_TX' 1
say "routed (SLIMBUS_0_TX saved as $saved); output $OUT, sink $SINK at $(vol) %; V_est $(vest)"

paplay --raw --format=s16le --rate=48000 --channels=2 --latency-msec=150 --volume=65536 -d "$SINK" < "$FIFO" & pp=$!
arecord -D hw:0,1 -f S16_LE -r 48000 -c 2 -t raw "$FIFO" 2>"$O/arecord.err" & ar=$!
say "live: until stopped"
while :; do
	sleep 2
	kill -0 $ar 2>/dev/null || { say "arecord ended: stop"; exit 3; }
	daemon_ok || { say "FM daemon gone: stop"; exit 0; }
	kill -0 "$pp" 2>/dev/null || { say "paplay ended: stop"; exit 3; }
	[ -z "$owner" ] && grep -v ' request: ' "$O/daemon.txt" 2>/dev/null | grep -qE "Traceback|EPIPE|endpoint gone|: (CC|CS|TIMEOUT) status .* FAIL$" && { say "FM daemon failure: stop"; exit 3; }
	pactl list sinks | grep -q "Active Port: .*$PORT" && [ "$(vol)" != 999 ] || { say "$PORT sink or port gone (earphones unplugged?): stop"; exit 3; }
	[ "$(g 'MultiMedia2 Mixer SLIMBUS_0_TX')" = 0 ] || [ "$(g 'MultiMedia2 Mixer SLIMBUS_0_TX')" = off ] || { say "SLIMBUS_0_TX re-routed: stop"; exit 3; }
	[ "$(vol)" -le 70 ] || { pactl set-sink-volume "$SINK" 70%; say "volume capped at 70 %"; }
	[ "$(vest)" -ge 3750000 ] || { say "V_est below 3.75 V: stop"; exit 3; }
	[ -z "$(dsp)" ] || { say "DSP/FM kernel message: stop [$(dsp | tr '\n' '|')]"; exit 3; }
done
