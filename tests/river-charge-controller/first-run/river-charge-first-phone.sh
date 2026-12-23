#!/bin/sh
# SPDX-License-Identifier: MIT
# Phone side of the charge controller's first run (root, BusyBox ash). WITHOUT CHARGING: no charger
# driver, no module loaded, no restart. See devices/river/approvals/riverX13-controller.md.
#   setup             refuse unless nothing here can charge; then the folders and the unit in /run
#   look SECONDS      one line of readings a second: battery, charger, USB state, the program's verdict
#   record SECONDS    the same into a file, in a unit of its own with a sleep blocker; prints its first 5
#                     ("recorder" is what the unit runs)
#   recording         end the recorder and print the file
#   controller        the real program under systemd: status, stop, start, sleep, wake, a kill, a hang,
#                     a fault and its clearing, an orderly end. About a minute
#   cleanup           end both units and remove every file of this run
# The programs are the unchanged files of devices/river/fixes/charge/, staged next to this script.
# RIVER_ROOT is for the host test only.
set -u
S=${RIVER_ROOT:-}
DAILY=7.1.3-riverX12-g91c551eeacd7
T=$S/tmp/river-charge-first          # staged by the PC
B=$S/run/river-charge-first          # everything this run writes
ROOT=$B/root                         # what the program takes for /; its sys is the real one
UNIT=river-charge-first
UFILE=$S/run/systemd/system/$UNIT.service
REC=$UNIT-rec
LOG=$B/log
STATUS=$ROOT/run/river-charge/status
KEEP=$ROOT/var/lib/river-charge
NOTOFF="charging is not verified off: PULL THE CABLE"

no() { echo "REFUSED: $*$(warn)"; exit 1; }
warn() { r=$(enable); [ "$r" = "1042: 00" ] || echo "; charge enable reads '$r', not 00: PULL THE CABLE"; }     # with every refusal and failure
ctl() { RIVER_ROOT=$ROOT python3 -B "$T/river-charge.py" "$@"; }
enable() { dd if="$S/sys/kernel/debug/regmap/0-02/registers" bs=9 skip=$((0x1042)) count=1 2>/dev/null; }
nothing_can_charge() { # the only switch is a driver's, and there is no driver, loaded or on disk
	[ "$(enable)" = "1042: 00" ] || no "$NOTOFF"
	[ "$(cat "$S/proc/sys/kernel/osrelease")" = $DAILY ] || no "not on $DAILY"
	for m in "$S"/sys/module/qcom_smbx "$S"/sys/module/river_pmi632_*; do
		[ ! -e "$m" ] || no "a charger module is loaded"
	done
	[ ! -e "$S/sys/class/power_supply/pmi632-charger" ] || no "there is a charger driver"
	found=$(find "$S/lib/modules/$DAILY/" -name 'qcom_smbx*') || no "cannot search the modules"
	[ -z "$found" ] || no "the charger driver is among the installed modules"
}

LOOK='
import importlib.util, sys, time
spec = importlib.util.spec_from_file_location("rc", sys.argv[1])
rc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rc)
p = rc.Phone(sys.argv[2])
def usb(pattern):
    found = [f.read_text().strip().replace(" ", "-") for f in p.sys.glob("class/udc/*/" + pattern)]
    return ",".join(found) or "none"
def show(name, get, *args):
    try:
        return f"{name}={get(*args)}"
    except (rc.ReadError, OSError):
        return f"{name}=X"
for n in range(int(sys.argv[3])):
    if n:
        time.sleep(1)
    line = [f"up={p.now():.1f}"]
    line += [show(k, p.number, p.gauge / f) for k, f in (("v", "voltage_now"), ("i", "current_now"), ("temp", "temp"))]
    line += [show(f"{a:04x}", lambda: f"{p.reg(a):02x}") for a in (0x1042, 0x1006, 0x1310, 0x1307, 0x1308)]
    line += [show("state", usb, "state"), show("suspended", usb, "device/gadget.*/suspended")]
    line += [show("pc", lambda: int(p.pc())), show("port", p.port)]
    print(" ".join(line), flush=True)
'
look() { python3 -B -c "$LOOK" "$T/river-charge.py" "$ROOT" "$1"; }

# --- the controller under systemd --------------------------------------------------------------
fail() { echo "FAIL $*$(warn)"; exit 1; }     # the exit trap ends the unit and prints the log
good() { # after every step: the register, and the program never thought it was charging
	[ "$(enable)" = "1042: 00" ] || fail "$1: $NOTOFF"
	! grep -qE "^charging (on|off:)|^charging:|^measure:|PULL" "$LOG" || fail "$1: the log speaks of charging"
	echo "ok $1"
}
up() { cut -d. -f1 /proc/uptime; }
within() { # SECONDS COMMAND...
	end=$(($(up) + $1)); shift
	until "$@"; do [ "$(up)" -le "$end" ] || return 1; sleep 0.2; done
}
recorded() { n=$(grep -c "^up=" "$B/record" 2>/dev/null); [ "${n:-0}" -ge "$1" ]; }
says() { grep -qF "$1" "$STATUS" 2>/dev/null; }
offs() { grep -cxF "charging off verified" "$LOG"; }
more_offs() { [ "$(offs)" -gt "$1" ]; }
pid() { systemctl show -p MainPID --value $UNIT; }
NODRV="why=the charger driver is not loaded"

ended_by() { # SIGNAL SECONDS: the program ends without a word; the off script, then a new start
	n=$(offs) old=$(pid) t=$(up)
	[ "${old:-0}" -gt 1 ] || fail "$1: no process"
	kill -"$1" "$old"
	within "$2" more_offs "$n" || fail "$1: no off script within $2 s"
	echo "after $1: charging off verified by the off script in $(($(up) - t)) s"
	rm -f "$STATUS"
	within 20 test -s "$STATUS" || fail "$1: not started again"
	[ "$(pid)" != "$old" ] || fail "$1: the same process"
}

controller() {
	nothing_can_charge
	trap 'rc=$?; systemctl stop $UNIT; echo "--- log"; cat "$LOG"; exit $rc' EXIT
	trap 'exit 1' HUP INT TERM
	: > "$LOG"
	ctl status | grep -x "the controller is not running" > /dev/null || fail "status before the start"
	good "status without the controller"

	systemctl start $UNIT || fail "start"
	within 8 says "$NODRV" || fail "no waiting state"
	ctl status || fail "status"
	good "run: waits without a driver"

	ctl stop || fail "stop"
	within 8 says "state=stopped" || fail "not stopped"
	ctl start && within 8 says "$NODRV" || fail "start after stop"
	good "stop and start"

	ctl sleep || fail "sleep"
	within 8 says "why=going to sleep" || fail "sleep order not seen"
	ctl wake && within 8 says "$NODRV" || fail "wake"
	good "sleep and wake orders"

	ended_by KILL 5
	within 8 says "$NODRV" || fail "after the kill"
	good "killed: off script, started again, no fault"

	# As if it hung during a charge: the marker is made by hand, nothing charges
	echo "made by hand" > "$KEEP/session"
	ended_by STOP 19     # WatchdogSec=12 plus the off script, before the driver's 20 s
	within 8 says "why=the last charge did not end in an orderly way" || fail "no fault after the hang"
	ctl faults | grep "^blocks charging: the last charge" || fail "faults"
	good "hung: ended by systemd, off script, fault"

	systemctl restart $UNIT || fail "restart"
	rm -f "$STATUS"
	within 8 says "state=fault" || fail "a restart cleared the fault"
	ctl faults clear && within 8 says "$NODRV" || fail "faults clear"
	ctl faults | grep -x "none blocks charging now" || fail "still blocked"
	good "the fault outlives a restart and ends with faults clear"

	n=$(offs)
	systemctl stop $UNIT || fail "systemctl stop"
	more_offs "$n" || fail "no off script after an orderly end"
	[ "$(systemctl show -p Result --value $UNIT)" = success ] || fail "the end was not orderly"
	RIVER_ROOT=$ROOT sh "$T/river-charge-off.sh" || fail "off script by hand"
	[ ! -e "$KEEP/session" ] && [ ! -e "$KEEP/fault" ] || fail "a marker or fault is left"
	good "orderly end"
	nothing_can_charge
	echo "CONTROLLER PASSED"
}

cleanup() {
	systemctl stop $UNIT $REC 2>/dev/null
	systemctl reset-failed $UNIT $REC 2>/dev/null
	rm -f "$UFILE"
	systemctl daemon-reload
	[ ! -d "$B" ] || rm -r "$B" || exit 1
}

case ${1:-} in
setup)
	cleanup
	[ ! -e "$S/usr/local/sbin/river-charge" ] || no "the controller is installed"
	nothing_can_charge
	v=$(cat "$S/sys/class/power_supply/qcom-qg/voltage_now") && i=$(cat "$S/sys/class/power_supply/qcom-qg/current_now") || no "battery not read"
	[ $((v + ${i#-} / 4)) -ge 3700000 ] || no "battery at $v uV, below 3.70 V"     # as river-battery-check.sh round
	umask 077
	mkdir -p "$ROOT/run/river-charge" "$KEEP" "${UFILE%/*}" && ln -s "$S/sys" "$ROOT/sys" || exit 1
	: > "$LOG"
	# The tracked unit with other paths; LimitCORE: the hang test must not leave a core file on the disk
	sed -e "s|^ExecStart=.*|ExecStart=$(command -v python3) -B $T/river-charge.py run|" \
		-e "s|^ExecStopPost=.*|ExecStopPost=/bin/sh $T/river-charge-off.sh|" \
		-e '/^StateDirectory=/d' -e '/^RuntimeDirectory/d' -e '/^\[Install\]/,$d' \
		-e "s|^\[Service\]|[Service]\nEnvironment=RIVER_ROOT=$ROOT\nLimitCORE=0\nStandardOutput=append:$LOG|" \
		"$T/river-charge.service" > "$UFILE" && systemctl daemon-reload || exit 1
	echo "SETUP OK" ;;
look | record | recorder)
	case ${2:-} in '' | *[!0-9]*) echo "SECONDS" >&2; exit 2 ;; esac
	[ "$2" -le 600 ] || exit 2
	case $1 in look) look "$2"; exit ;; recorder) look "$2" > "$B/record"; exit ;; esac
	nothing_can_charge
	systemd-run --unit=$REC --collect -p RuntimeMaxSec=$(($2 + 30)) systemd-inhibit --what=sleep:idle --mode=block \
		--who=$UNIT --why="USB state recording" sh "$0" recorder "$2" || no "the recorder did not start"
	within 20 recorded 5 || no "the recorder does not write"
	head -n 5 "$B/record" ;;
recording) systemctl stop $REC 2>/dev/null; cat "$B/record" ;;
controller) controller ;;
cleanup) cleanup; [ ! -d "$T" ] || rm -r "$T" ;;
*) sed -n '3,/^set /{/^#/p}' "$0"; exit 2 ;;
esac
