#!/bin/sh
# SPDX-License-Identifier: MIT
# Battery watchdog for unplugged runs on river (runs on the phone, as root, from /tmp).
# River's Linux gauge freezes the percentage, so upower never acts on a low battery: this
# guard is the only low-battery protection during an unplugged test. It reads only, every
# 10 s, and acts on the estimated rest voltage V_est = V + |I| x 0.25 ohm:
#   V_est < 3.80 V                                       WARN (one buzz if -a)
#   V_est < 3.75 V, or V < 3.55 V twice, or battery > 42 C, or 3 failed reads   STOP
#   V_est < 3.65 V twice in a row while discharging (I < 0) and no USB          POWEROFF
# STOP: stops the test unit named by -u (no wait), writes /tmp/battguard/STOP, three buzzes.
# Every STOP/POWEROFF/failure also goes to the journal (logger -t battguard), which survives
# the poweroff; /tmp does not.
# Start (needs Alexander's yes or a sheet that lists it):
#   sudo systemd-run --unit=river-battguard -p RuntimeMaxSec=6h \
#        sh /tmp/river-batt-guard.sh -u <system test unit> [-a]
#   -u unit   system unit to stop on STOP (user units are not handled)
#   -a        attended: buzz on WARN/STOP (only when Alexander is present)
#   -n        dry run: log decisions, never stop a unit or power off
# When the guard ends (RuntimeMaxSec or a kill) it stops the test unit too, so a test never
# runs on without it.
unit= att=0 dry=0
while getopts u:an o; do
	case $o in u) unit=$OPTARG ;; a) att=1 ;; n) dry=1 ;; *) exit 2 ;; esac
done
[ -n "$unit" ] || [ "$dry" = 1 ] || { echo "need -u <unit> (or -n for a dry run)"; exit 2; }
D=/tmp/battguard; mkdir -p "$D"; L=$D/log.tsv
S=$D/STOP; [ "$dry" = 1 ] && S=$D/STOP.dry
Q=/sys/class/power_supply/qcom-qg
note() { echo "$(date -u +%FT%TZ) $*" >> "$S"; logger -t battguard "$*" 2>/dev/null; }
U=
for d in /sys/bus/iio/devices/iio:device*; do
	[ -r "$d/in_voltage_usb_in_v_div_16_input" ] && U=$d/in_voltage_usb_in_v_div_16_input && break
done
[ -n "$U" ] || note "USB voltage channel not found: USB treated as unknown (no poweroff)"
[ -s "$L" ] && mv "$L" "$L.$(date -u +%Y%m%dT%H%M%SZ)"
echo "utc	v_uV	i_uA	vest_uV	temp_dC	usb_uV	state" > "$L"
note "start unit=${unit:--} attended=$att dry=$dry"
buzz() { # n separate buzzes of 300 ms through the AW8691 (FF_RUMBLE), only when attended
	[ "$att" = 1 ] || return 0
	command -v python3 >/dev/null || { note "no python3: cannot buzz"; return 0; }
	timeout 8 python3 -I - "$1" <<'EOF' 2>>"$D/buzz.err" || note "buzz failed"
import fcntl, glob, os, struct, sys, time
n = int(sys.argv[1])
ev = None
for p in glob.glob('/sys/class/input/input*/name'):
    if open(p).read().strip() == 'aw8691':
        e = [x for x in os.listdir(os.path.dirname(p)) if x.startswith('event')]
        ev = '/dev/input/' + e[0]
if not ev:
    sys.exit("no aw8691")
eff = bytearray(48)
struct.pack_into('<HhHHHHH', eff, 0, 0x50, -1, 0, 0, 0, 300, 0)   # FF_RUMBLE, 300 ms
struct.pack_into('<HH', eff, 16, 0xFFFF, 0)
fd = os.open(ev, os.O_RDWR)
fcntl.ioctl(fd, 0x40304580, eff, True)                            # EVIOCSFF
eid = struct.unpack_from('<h', eff, 2)[0]
for _ in range(n):   # start, wait, stop explicitly: the driver's own limit may be 5 s
    os.write(fd, struct.pack('<qqHHi', 0, 0, 0x15, eid, 1)); time.sleep(0.3)
    os.write(fd, struct.pack('<qqHHi', 0, 0, 0x15, eid, 0)); time.sleep(0.5)
fcntl.ioctl(fd, 0x40044581, eid)                                  # EVIOCRMFF
os.close(fd)
EOF
}
stop_test() {
	note "STOP: $1"
	[ "$dry" = 1 ] && return
	[ -n "$unit" ] && { systemctl --no-block stop "$unit"; note "stop $unit rc=$?"; }
}
trap 'stop_test "guard ending (signal)"; exit 0' TERM INT HUP
num() { case $1 in ''|*[!0-9]*) return 1 ;; esac; }
fails=0 low=0 po=0 warned=0 stopped=0 off=0
while :; do
	v=$(cat $Q/voltage_now 2>/dev/null); i=$(cat $Q/current_now 2>/dev/null)
	t=$(cat $Q/temp 2>/dev/null)
	u=-1; [ -n "$U" ] && { u=$(cat "$U" 2>/dev/null); num "${u#-}" || u=-1; }
	if ! num "$v" || ! num "${i#-}" || ! num "${t#-}"; then
		fails=$((fails + 1))
		echo "$(date -u +%FT%TZ)	$v	$i	-	$t	$u	READFAIL" >> "$L"
		[ $fails -ge 3 ] && [ $stopped = 0 ] && { stopped=1; stop_test "3 failed reads"; buzz 3; }
		sleep 10; continue
	fi
	fails=0
	ai=${i#-}; vest=$((v + ai / 4)); st=ok
	if [ "$v" -lt 3550000 ]; then low=$((low + 1)); else low=0; fi
	# no USB = channel readable and below 4.5 V, and the battery is discharging (I < 0)
	nousb=0; [ "$u" -ge 0 ] && [ "$u" -lt 4500000 ] && [ "$i" -lt 0 ] && nousb=1
	if [ "$vest" -lt 3650000 ] && [ $nousb = 1 ]; then po=$((po + 1)); else po=0; fi
	if [ $po -ge 2 ]; then
		st=POWEROFF
	elif [ "$vest" -lt 3750000 ] || [ $low -ge 2 ] || [ "$t" -gt 420 ] || [ $po = 1 ]; then
		st=STOP
	elif [ "$vest" -lt 3800000 ]; then
		st=WARN
	fi
	echo "$(date -u +%FT%TZ)	$v	$i	$vest	$t	$u	$st" >> "$L"
	case $st in
	WARN) [ $warned = 0 ] && { warned=1; note "WARN: V_est $vest V $v T $t"; buzz 1; } ;;
	STOP) [ $stopped = 0 ] && { stopped=1; stop_test "V_est $vest V $v T $t low=$low"; buzz 3; } ;;
	POWEROFF)
		if [ $off = 0 ]; then
			off=1; [ $stopped = 0 ] && { stopped=1; stop_test "before poweroff"; }
			note "POWEROFF: V_est $vest V $v I $i T $t USB $u"
			if [ "$dry" != 1 ]; then
				sync; systemctl poweroff || { note "poweroff failed rc=$?"; sleep 5; systemctl poweroff --force; }
			fi
		fi ;;
	esac
	sleep 10
done
