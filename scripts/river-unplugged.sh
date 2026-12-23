#!/bin/sh
# SPDX-License-Identifier: MIT
# Unattended unplugged gauge and standby run on river (BusyBox ash, root, systemd unit).
#   run        wait on USB (ARMED); on unplug: floor check, 1 buzz, panel off, measure
#              (awake and timed RTC sleeps), then park (awake 60 s / sleep 540 s) until USB
#              returns; then 2 buzzes (finished) and HOLD awake until the PC stops the unit.
#   stop-hook  ExecStopPost: power off if USB is really absent (two ADC reads 1 s apart),
#              so the phone is never left awake on battery with nothing watching it.
# Start (from the PC, USB in):
#   systemd-run --unit=river-unplugged -p RuntimeMaxSec=24h -p TimeoutStopSec=30 \
#     -p ExecStopPost="/bin/sh /tmp/river-unplugged.sh stop-hook" \
#     systemd-inhibit --what=sleep:idle --who=river-unplugged --why="unplugged run" \
#     --mode=block sh /tmp/river-unplugged.sh run
# Settings (environment; defaults are the real run):
#   SCHED       measurement schedule, e.g. "awake:480 sleep:120 awake:180 sleep:540 ...";
#               "wifi:off" / "wifi:on" steps switch the Wi-Fi radio (restored on at the return);
#               "cmd:NAME" steps change one thing: bt-off/bt-on, audio-suspend/audio-resume,
#               cam-out/cam-in, sensors-out/sensors-in (modules), wcnss-stop/wcnss-start,
#               modem-stop/modem-start. Undone at the return (or by the stop hook). Any other
#               step is refused at start.
#   PARK_AWAKE / PARK_SLEEP   park cycle seconds (60 / 540)
#   FLOOR       start floor for V_est in uV (3950000)
#   REST_MIN    minutes of rest-voltage log after the return, then REST_DONE (60)
#   RUN_DIR     output folder: phases.log, samples.txt, snapshots.log (gauge, suspend counters),
#               states.log (modules, radios, audio, processors, wakeup sources), rest.txt
# Without the gauge's follow debugfs (river29) a snapshot holds the raw current FIFO instead:
# i_fifo_raw, 8 words, LSB 152.588 uA, signed, positive = discharge (as in qcom_qg.c).
#   FAKE_USB    file whose content replaces the USB ADC reading (dry runs only; the stop
#               hook always reads the real ADC). A rehearsal also reads the real ADC at every
#               step and ends with REHEARSAL STOP (exit 1) if the real cable is out or the file
#               is gone: Wi-Fi and the panel come back on, owed steps are undone, and the stop
#               hook then powers the phone off if USB is really absent, as after any run.
USB_TH=4500000
FLOOR=${FLOOR:-3950000}
SCHED=${SCHED:-"awake:480 sleep:120 awake:180 sleep:540 awake:180 sleep:900 awake:120"}
SCHED=$(echo "$SCHED" | tr ',' ' ')   # commas allowed (systemd-run --setenv)
PARK_AWAKE=${PARK_AWAKE:-60}
PARK_SLEEP=${PARK_SLEEP:-540}
D=${RUN_DIR:-/home/user/river-unplugged}
Q=/sys/class/power_supply/qcom-qg
FOLLOW=/sys/kernel/debug/qcom_qg/follow
SUSP=/sys/power/suspend_stats
REST_MIN=${REST_MIN:-60}
PEND=$D/pending        # undo steps still owed, oldest first
# PMI632 register file. Every line is 9 bytes ("48a0: 2b\n": max register 0xffff, 8-bit
# values) and no register is hidden, so line N is register N, and a 9-byte read at 9 * N
# reads that one register from the chip (drivers/base/regmap/regmap-debugfs.c). Never read
# the whole file: 0x4809 (gauge STATUS2) is probably cleared by a read.
REGS=/sys/kernel/debug/regmap/0-02/registers
RAW=0
CLASS=/sys/class
WAKEUPS=/sys/kernel/debug/wakeup_sources
CAM_MODS="qcom_camss s5k5e9 s5k4h7yx ov12a10" # camss first: while bound it holds the sensor modules
SENSOR_MODS="st_lsm6dsx_spi mmc5633 tmd3702"
WCNSS=a204000.remoteproc
MODEM=4080000.remoteproc

now() { cut -d' ' -f1 /proc/uptime; }
mark() { echo "$(now) $*" >> "$D/phases.log"; logger -t river-unplugged "$*" 2>/dev/null; }
adc_real() {
	for f in /sys/bus/iio/devices/iio:device*/in_voltage_usb_in_v_div_16_input; do
		[ -r "$f" ] && { cat "$f" 2>/dev/null; return; }
	done
	echo -1
}
adc() { if [ -n "$FAKE_USB" ] && [ -e "$FAKE_USB" ]; then cat "$FAKE_USB"; else adc_real; fi; }
num() { case $1 in ''|*[!0-9]*) return 1 ;; esac; }
usb_state() { # present | absent | unknown, from two reads 1 s apart
	a=$(adc); sleep 1; b=$(adc)
	num "$a" && num "$b" || { echo unknown; return; }
	if [ "$a" -lt $USB_TH ] && [ "$b" -lt $USB_TH ]; then echo absent
	elif [ "$a" -ge $USB_TH ] && [ "$b" -ge $USB_TH ]; then echo present
	else echo unknown; fi
}
vest() { v=$(cat $Q/voltage_now); i=$(cat $Q/current_now); echo $((v + ${i#-} / 4)); }
buzz() { python3 -I /tmp/handson/buzz.py "$1" > /dev/null 2>> "$D/errors.txt" || mark "buzz failed"; }
session() { # run a command in the user's graphical session
	runuser -u user -- env XDG_RUNTIME_DIR=/run/user/10000 \
		DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/10000/bus timeout 10 "$@"
}
panel() { # on|off
	case $1 in on) m=0 ;; off) m=3 ;; esac
	session busctl --user set-property org.gnome.Mutter.DisplayConfig /org/gnome/Mutter/DisplayConfig \
		org.gnome.Mutter.DisplayConfig PowerSaveMode i "$m" 2>> "$D/errors.txt" || mark "panel call failed $1"
	sleep 2; mark "panel $1 dsi=$(cat /sys/class/drm/card*-DSI-*/enabled 2>/dev/null)"
}
alarm() { rtcwake -m no -s "$1" > /dev/null 2>> "$D/errors.txt" || mark "alarm failed"; }
freeze() { rtcwake -m freeze -s "$1" > /dev/null 2>> "$D/errors.txt"; }
poweroff_now() { sync; systemctl --no-block poweroff; }
wifi() { nmcli radio wifi "$1" 2>> "$D/errors.txt" || mark "wifi $1 failed"; mark "wifi $1 now $(nmcli -t radio wifi 2>/dev/null)"; }
regs() { dd if="$REGS" bs=9 skip=$((0x$1)) count="$2" 2>/dev/null; } # FIRST(hex) COUNT, one read each
raw_check() { # raw reads only if the gauge's type register answers at its own address
	if [ -r "$FOLLOW" ]; then mark "gauge source: follow debugfs"; return; fi
	[ -r "$REGS" ] || { mark "gauge source: none (no register file), raw reads off"; return; }
	id=$(regs 4804 1) sub=$(regs 4805 1)
	case "$id/$sub" in
	"4804: 0d/4805: "[0-9a-f][0-9a-f]) RAW=1; mark "gauge source: raw FIFO (type [$id] subtype [$sub])" ;;
	*) mark "gauge source: none (type check failed: [$id] [$sub]), raw reads off" ;;
	esac
}
raw_fifo() { # 0x48a0-0x48af without the driver's hold: believe two equal passes in a row
	[ "$RAW" = 1 ] || { echo "i_fifo_raw off"; return; }
	w1=$(regs 48a0 16) same=0
	for pass in 1 2 3; do # a slot is written every 76.8 s, a pass takes milliseconds
		w2=$(regs 48a0 16)
		[ "$w1" = "$w2" ] && { same=1; break; }
		w1=$w2
	done
	[ $same = 1 ] || { echo "i_fifo_raw torn"; return; }
	echo "$w1" | awk 'BEGIN { split("0 1 2 3 4 5 6 7 8 9 a b c d e f", h, " ") }
		$1 != "48a" h[NR] ":" || $2 !~ /^[0-9a-f][0-9a-f]$/ { bad = 1 }
		NR % 2 { lo = $2; next } { out = out " " $2 lo }
		END { print "i_fifo_raw" (bad || NR != 16 ? " bad" : out) }'
}
snap() { # snap LABEL: gauge follow state (or the raw FIFO) and suspend counters
	{
		echo "== $1 uptime $(now)"
		cat $FOLLOW 2>/dev/null || raw_fifo
		echo "suspend_success $(cat $SUSP/success 2>/dev/null)"
		echo "suspend_fail $(cat $SUSP/fail 2>/dev/null)"
		echo "usb_uv $(adc_real) v_uv $(cat $Q/voltage_now) i_ua $(cat $Q/current_now)"
		echo "rtc_irq $(grep -i rtc /proc/interrupts | tr -s ' ' | cut -c1-80)"
	} >> "$D/snapshots.log"
}
sampler() { # 1 s: uptime current_uA counter_uAh usb_uV capacity dsi (X = failed read)
	while :; do
		r() { x=$(cat "$1" 2>/dev/null); echo "${x:-X}"; }
		echo "$(now) $(r $Q/current_now) $(r $Q/charge_counter) $(adc_real) $(r $Q/capacity) $(cat /sys/class/drm/card*-DSI-*/enabled 2>/dev/null || echo X)" >> "$D/samples.txt"
		sleep 1
	done
}
rest_tick() { # rest_tick LABEL: at most one line a minute
	tick_now=$(now); tick_now=${tick_now%.*}
	[ $((tick_now - ${REST_AT:--60})) -ge 60 ] || return 0
	REST_AT=$tick_now # uptime label voltage_uV current_uA temp_dC usb_uV
	echo "$tick_now $1 $(cat $Q/voltage_now) $(cat $Q/current_now) $(cat $Q/temp 2>/dev/null || echo X) $(adc)" >> "$D/rest.txt"
}

# state snapshots and cmd steps
bt() { busctl --timeout=5 "$1" org.bluez /org/bluez/hci0 org.bluez.Adapter1 Powered $2 2>/dev/null; }
bt_powered() { case $(bt get-property) in "b true") echo true ;; "b false") echo false ;; *) echo unknown ;; esac; }
bt_set() { # the adapter needs a moment after its processor starts
	for try in 1 2 3 4 5; do
		bt set-property "b $1"; [ "$(bt_powered)" = "$1" ] && return 0
		sleep 1
	done
	return 1
}
sink_state() { # class and state of the default sink, never its name (it can hold an address)
	sink=$(session pactl get-default-sink 2>/dev/null)
	session pactl list short sinks 2>/dev/null |
		awk -v d="$sink" '$2 == d { split(d, c, /[_.]/); print c[1], $NF; f = 1 } END { if (!f) print "unknown" }'
}
state() { # state LABEL: what is switched on, without device names or addresses
	{
		echo "== $1 uptime $(now)"
		echo "modules $(cut -d' ' -f1 /proc/modules | sort | tr '\n' ' ')"
		for x in $CLASS/rfkill/rfkill*; do
			echo "rfkill $(cat "$x/type") soft $(cat "$x/soft") hard $(cat "$x/hard")"
		done
		for x in $CLASS/remoteproc/remoteproc*; do
			echo "remoteproc $(cat "$x/name") $(cat "$x/state")"
		done
		echo "bluetooth_powered $(bt_powered)"
		echo "default_sink $(sink_state)"
		for x in /proc/asound/card*/pcm*/sub*/status; do
			[ -r "$x" ] && echo "pcm ${x#/proc/asound/} $(head -n 1 "$x")"
		done
		for x in "$SUSP"/*; do [ -f "$x" ] && echo "suspend_${x##*/} $(cat "$x")"; done
		echo "wakeup_source active event wakeup expire"
		awk -F '[\t]+' 'NR > 1 && $2 + $3 + $4 > 0 { gsub(/ +$/, "", $1); print "wakeup", $1, $2, $3, $4, $5 }' \
			$WAKEUPS
	} 2>/dev/null | sed -E 's/([0-9A-Fa-f]{2}[:_-]){5}[0-9A-Fa-f]{2}/ADDR/g' >> "$D/states.log"
}
mod_loaded() { grep -q "^$1 " /proc/modules; }
mods_out() { # mods_out GROUP MODULE...: unload those loaded, remember them
	group=$1 rc=0; shift
	for m in "$@"; do
		mod_loaded "$m" || continue
		echo "$m" >> "$D/mods.$group"
		modprobe -r "$m" 2>> "$D/errors.txt" || rc=1
	done
	return $rc
}
mods_in() { # reverse order: the camera sensors before camss
	rc=0
	for m in $(tac "$D/mods.$1" 2>/dev/null); do modprobe "$m" 2>> "$D/errors.txt" || rc=1; done
	[ $rc = 0 ] && rm -f "$D/mods.$1"
	return $rc
}
rproc() { # rproc NAME stop|start: 3 = already so
	for x in $CLASS/remoteproc/remoteproc*; do
		[ "$(cat "$x/name" 2>/dev/null)" = "$1" ] || continue
		case "$2 $(cat "$x/state")" in "stop offline" | "start running") return 3 ;; esac
		echo "$2" > "$x/state" 2>> "$D/errors.txt"; return
	done
	return 1
}
[ -n "$TEST_PRELUDE" ] && . "$TEST_PRELUDE"

undo_of() { # the undo step of a cmd step; empty for a step that is itself an undo
	case $1 in
	bt-off) echo bt-on ;;
	audio-suspend) echo audio-resume ;;
	cam-out) echo cam-in ;;
	sensors-out) echo sensors-in ;;
	wcnss-stop) echo wcnss-start ;;
	modem-stop) echo modem-start ;;
	bt-on | audio-resume | cam-in | sensors-in | wcnss-start | modem-start) ;;
	*) return 1 ;;
	esac
}
do_cmd() { # 3 = already so, nothing changed
	case $1 in
	bt-off) [ "$(bt_powered)" = true ] || return 3; bt_set false ;;
	bt-on) bt_set true ;;
	audio-suspend) session pactl suspend-sink @DEFAULT_SINK@ 1 2>> "$D/errors.txt" ;;
	audio-resume) session pactl suspend-sink @DEFAULT_SINK@ 0 2>> "$D/errors.txt" ;;
	cam-out) mods_out cam $CAM_MODS ;;
	cam-in) mods_in cam ;;
	sensors-out) mods_out sensors $SENSOR_MODS ;;
	sensors-in) mods_in sensors ;;
	wcnss-stop) rproc "$WCNSS" stop ;;
	wcnss-start) rproc "$WCNSS" start ;;
	modem-stop) rproc "$MODEM" stop ;;
	modem-start) rproc "$MODEM" start ;;
	*) return 1 ;;
	esac
}
settled() { grep -vx "$1" "$PEND" > "$PEND.new" 2>/dev/null; mv "$PEND.new" "$PEND"; }
cmd() { # the undo is written down before the change, so a stop in between still restores
	undo=$(undo_of "$1") owed=0
	if [ -n "$undo" ]; then
		grep -qsx "$undo" "$PEND" && owed=1 || echo "$undo" >> "$PEND"
	fi
	do_cmd "$1"; cmd_rc=$?
	mark "cmd $1 rc=$cmd_rc"
	if [ -z "$undo" ]; then
		case $cmd_rc in 0 | 3) settled "$1" ;; esac
	elif [ $cmd_rc = 3 ] && [ $owed = 0 ]; then
		settled "$undo"
	fi
}
restore() { # undo what is still owed, newest first
	[ -s "$PEND" ] || return 0
	for back in $(tac "$PEND"); do cmd "$back"; done
	[ -s "$PEND" ] && mark "RESTORE INCOMPLETE: $(tr '\n' ' ' < "$PEND")"
	return 0
}
check_sched() { # refuse a schedule with a step this script does not know
	for step in $SCHED; do
		case $step in
		awake:*[!0-9]* | sleep:*[!0-9]* | awake: | sleep:) ;;
		awake:* | sleep:* | wifi:on | wifi:off) continue ;;
		cmd:*) undo_of "${step#cmd:}" > /dev/null && continue ;;
		esac
		mark "REFUSED: unknown step [$step]"; return 1
	done
}

# A simulated unplug can outlive the controlling SSH connection.
# Check physical input on the phone before waiting or starting another phase.
check_rehearsal_usb() {
	[ -n "$FAKE_USB" ] || return 0
	real_usb=$(adc_real)
	if ! num "$real_usb" || [ "$real_usb" -lt "$USB_TH" ] || [ ! -r "$FAKE_USB" ]; then
		mark "REHEARSAL STOP: physical USB absent or unreadable, or simulation file missing"
		[ -n "$WIFI_CHANGED" ] && wifi on
		panel on
		restore
		exit 1
	fi
}

# wait N seconds awake, polling USB every second; return 1 as soon as USB is back
awake() {
	alarm $(( $1 + 120 ))
	t=0
	while [ $t -lt "$1" ]; do
		check_rehearsal_usb
		u=$(adc); num "$u" && [ "$u" -ge $USB_TH ] && [ "$(usb_state)" = present ] && return 1
		sleep 1; t=$((t + 1))
	done
	return 0
}
sleep_for() { # timed suspend; return 1 if USB is back after it
	s0=$(cat $SUSP/success 2>/dev/null); t0=$(now)
	check_rehearsal_usb
	snap "before sleep $1"
	freeze "$1" || mark "rtcwake rc=$?"
	check_rehearsal_usb
	snap "after sleep $1"
	# a non-RTC wake (key, USB or Type-C event) can turn the screen on: keep the windows screen-off
	grep -qsx enabled /sys/class/drm/card*-DSI-*/enabled && { mark "screen on after wake"; panel off; }
	s1=$(cat $SUSP/success 2>/dev/null)
	mark "slept $1 requested, uptime jump $(awk -v a="$t0" -v b="$(now)" 'BEGIN{printf "%.1f", b-a}') s, success $s0 -> $s1"
	[ "$(usb_state)" = present ] && return 1
	return 0
}
hold() { # USB back: stay awake (the unit holds the inhibitor) until the PC stops us
	mark "USB_BACK"
	[ -n "$WIFI_CHANGED" ] && wifi on
	panel on; buzz 2
	state "USB back"
	restore
	rest_from=$(now); rest_from=${rest_from%.*} REST_AT=
	while :; do
		if [ -n "$rest_from" ]; then
			rest_tick hold
			[ $((tick_now - rest_from)) -ge $((REST_MIN * 60)) ] && { mark "REST_DONE"; rest_from=; }
		fi
		sleep 5
		check_rehearsal_usb
		if [ "$(usb_state)" = absent ]; then mark "USB gone again: park"; panel off; park; return; fi
	done
}
park() {
	while :; do
		awake "$PARK_AWAKE" || { hold; return; }
		sleep_for "$PARK_SLEEP" || { hold; return; }
	done
}

case $1 in
stop-hook)
	mkdir -p "$D"
	a=$(adc_real); sleep 1; b=$(adc_real)
	if num "$a" && num "$b" && [ "$a" -lt $USB_TH ] && [ "$b" -lt $USB_TH ]; then
		mark "STOP_HOOK: unit stopped with USB absent ($a $b): power off"
		poweroff_now
	else
		mark "STOP_HOOK: USB present or unknown ($a $b): no power off"
		restore
	fi
	exit 0 ;;
run) ;;
*) echo "usage: $0 run|stop-hook"; exit 2 ;;
esac

mkdir -p "$D"
# keep one run per folder: an earlier run's files move aside (the PC has collected them)
if [ -e "$D/phases.log" ]; then old="$D.$(date -u +%Y%m%dT%H%M%SZ)"; mkdir -p "$old"; mv "$D"/* "$old"/; fi
check_sched || exit 2
raw_check
sampler &
mark "ARMED floor=$FLOOR th=$USB_TH sched=[$SCHED] park=$PARK_AWAKE/$PARK_SLEEP fake=${FAKE_USB:-none}"
state "ARMED"
while [ "$(usb_state)" != absent ]; do check_rehearsal_usb; rest_tick armed; done
check_rehearsal_usb
mark "T0 unplugged usb=$(adc) vest=$(vest)"
if [ "$(vest)" -lt "$FLOOR" ]; then
	mark "below start floor: not started"; buzz 3
	while [ "$(usb_state)" != present ]; do check_rehearsal_usb; sleep 1; done
	mark "USB back after refusal"; exit 0
fi
buzz 1        # started: go. 2 buzzes only ever mean finished, 3 mean stop
sleep 3; panel off
snap "T0"
state "T0"
for step in $SCHED; do
	check_rehearsal_usb
	kind=${step%%:*} n=${step#*:}
	mark "phase $kind $n"
	case $kind in
	awake) awake "$n" || { hold; exit 0; } ;;
	sleep) sleep_for "$n" || { hold; exit 0; } ;;
	wifi) WIFI_CHANGED=1; wifi "$n" ;;
	cmd) cmd "$n" ;;
	esac
done
mark "measurement done: park"
park
