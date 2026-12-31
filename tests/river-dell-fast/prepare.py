#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Builds build/river-dell-fast from the recorded kit build/riverX18-steps: one charge at the Dell, as high as the battery takes it.
Every change against that kit is in this file; a kit that is not the recorded one is refused. Prints the new sums."""
import hashlib
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[2]
FROM, TO = ROOT / "build/riverX18-steps", ROOT / "build/river-dell-fast"
SUMS = {
    "phone.sh": "34468ab6b166992de746ccdd9a4628261586086964eb515371293ea4591df9cb",
    "session.sh": "824442d1f27d913153056776d7bc3b54ec3b2e31f352fa646e7ac488320fc0d3",
    "qcom_smbx.ko": "efd1206f3ce0dcc8fb1302e728d109f44a92384985ece4c6af20a51f2bdd81e9",
}


def between(text, a, b, new):
    """Replace from a up to (not including) b. Both must be there once."""
    assert text.count(a) == 1, a
    i = text.index(a)
    j = text.index(b, i + len(a))
    return text[:i] + new + text[j:]


def swap(text, pairs):
    for a, b in pairs:
        assert text.count(a) == 1, (text.count(a), a)
        text = text.replace(a, b)
    return text


HEAD = '''#!/bin/sh
# SPDX-License-Identifier: MIT
# One charge from a wall charger in steps of more current on riverX18, phone side (root, dash or BusyBox ash), with no PC.
# Made by tests/river-dell-fast/prepare.py from build/riverX18-steps/phone.sh; record: devices/river/approvals/riverX18-dell-fast.md.
#   run MAX HOLD SECONDS MAH REST ID   charge in ONE session, confirmed every 5 s. It begins at 300 mA and goes up one step
#             (500, 1000, 1500, 2000, 3000 mA, at most MAX) after HOLD seconds each, while the reading is below 4.335 V and the current comes.
#             Then it stays at the highest step the battery takes, in the chip's held voltage, and goes up again when the battery takes more.
#             It ends after SECONDS or MAH (both as planned) or at a limit. Then charging off, read back, and REST seconds of rest voltage
#   dry MAX HOLD SECONDS MAH REST ID   the same with the driver loaded, never a confirmation (no charging, no step)
#   run-pc, dry-pc            rehearsal at a PC port, at most 120 s: there the driver refuses every step, so 300 mA at most
#   wall                      is this the expected charger, at 5 V as far as the chip tells? Status 0 or 1
#   sensors                   one line with the battery's and the four board sensors; fails if one is missing
# The driver ends a charge by itself 20 s after the last confirmation, so a script that dies ends the charge too.
# A pause by the driver is confirmed again after 15 s, at most three times. A stop for good is final.
# It never reads the USB input ADC. RIVER_ROOT is for the host test only.
'''

HEAT = '''heat() { # the temperatures decide: sets why. The driver itself stops at 45 C
	[ "$t" -ge 150 ] && [ "$t" -lt 440 ] || why="battery temperature $t"
	[ "$hot" -lt 55000 ] || why="board temperature $hot"
}
ctl() { dd if="$CTL" bs=200 count=1 2>/dev/null | tr -d '\\000'; }     # what the driver says about the charge
paused() { case $(ctl) in *"charging=0 latched=0 disable_failed=0 "*) return 0 ;; *) return 1 ;; esac; }
outside_off() { own_lines | grep -q 'charger@1000: charging disabled: river_confirm 0'; }     # somebody else wrote 0: that is an end, not a pause
last_words() { own_lines | grep 'charger@1000: ' | tail -n 2 | sed 's/.*charger@1000: //' | tr '\\n' ';'; }
fell() { # the driver went down by itself: go on from there
	say "NOTE the driver went from $asked to $step mA by itself; $(last_words)"
	falls=$((falls + 1)) was=$asked asked=$step since=$now strikes=0 calm=0 top=
	[ $falls -lt 6 ] || top="the driver went down $falls times"
	[ "$was:$step" != 3000:2000 ] || top="the driver keeps 3000 mA only below 4.25 V"
}
'''

JUDGE = '''judge() { # after a sample: 0 = go on, 1 = end, with result and why
	result=STOPPED
	why=
	[ "$v" -ge 3400000 ] && [ "$v" -le 4400000 ] || why="battery voltage $v"
	most=$asked                                            # just after a step down the gauge may still show the old current
	[ $((now - since)) -ge 11 ] || [ "$was" -le "$asked" ] || most=$was
	[ "$i" -le $((most ? most * 1100 + 100000 : 450000)) ] || why="charge current $i"
	[ "$fv" = 49 ] || { [ -n "$confirmed" ] && [ "$ce" = 00 ]; } || why="the voltage setting reads $fv"
	heat
	had=$why
	# With charge enable off again, the driver's own words below say why
	if wall; then odd=0
	elif [ -n "$confirmed" ] && [ "$ce" = 00 ] && [ $((0x$usb & 0x18)) -eq 16 ]; then why=$had
	else
		odd=$((odd + 1))
		case $why in over-voltage* | Quick*) odd=2 ;; esac
		[ $odd -ge 2 ] || { say "ODD LOOK $why"; why=$had; }
	fi
	[ $((now - last)) -le 15 ] || why="no round for $((now - last)) s"
	# Single low readings are known (145 instead of 292 mA): a discharge counts from the third in a row.
	if [ "$el" -ge 10 ] && [ "$i" -lt -150000 ]; then drain=$((drain + 1)); else drain=0; fi
	[ $drain -lt 3 ] || why="battery current $i, three times"
	if [ "$v $i" = "$seen" ] && [ $mode = run ]; then same=$((same + 1)); else same=0; fi
	seen="$v $i"
	[ $same -lt 11 ] || why="the gauge shows the same values 12 times"
	[ -z "$why" ] || return 1
	if [ $mode = dry ]; then
		[ "$ce" = 00 ] || { why="charge enable reads $ce in a rehearsal"; return 1; }
	fi
	if [ $mode = run ] && outside_off; then why="switched off from outside"; return 1; fi
	if [ $mode = run ] && [ -n "$confirmed" ]; then
		n=$(($(starts) - 1))
		[ $n -le $again ] || again=$n     # paused and confirmed again between two looks
		[ $again -le 3 ] || { why="the driver switched charging on more than four times"; return 1; }
		if [ "$ce" != 01 ]; then
			if paused && [ $again -lt 3 ]; then     # not for good: wait a little, then once more from 300 mA
				again=$((again + 1))
				say "PAUSE $again: $(last_words)"
				confirmed= was=$asked asked=0 since=$now strikes=0 calm=0 top= resume=$((now + 15)) stuck=0 differs=0
				return 0
			fi
			driver_stop "charge enable reads $ce"; return 1     # a stop for good also puts 1061 back
		fi
		[ "$step" -le "$asked" ] || { why="the driver went from $asked to $step mA by itself"; return 1; }
		[ "$step" = "$asked" ] || fell
		case $step in 0) set=060a ;; 500) set=0a0e ;; 1000) set=1418 ;; 1500) set=1e22 ;; 2000) set=282c ;; 3000) set=3c3c ;; *) set= ;; esac
		if [ "$fcc$lim" = "$set" ]; then differs=0; else differs=$((differs + 1)); fi
		[ $differs -lt 2 ] || { why="a current setting changed: 1061 $fcc, 1370 $lim"; return 1; }
		[ $st -ne 5 ] || { result=FULL why="charger state 5"; return 1; }
		case $st in 0 | 6 | 7) stuck=$((stuck + 1)) ;; *) stuck=0 ;; esac     # the driver looks too, and pauses or stops
		[ $stuck -lt 3 ] || { why="charger state $st"; return 1; }
		[ "$i" -le 100000 ] || flowed=1
		[ -n "$flowed" ] || [ "$el" -lt 60 ] || { why="no charge current after 60 s ($i)"; return 1; }
		if [ "$i" -lt 80000 ]; then low=$((low + 1)); else low=0; fi
		[ $low -lt 120 ] || { result=NOT-TERMINATED why="less than 80 mA for 10 min in charger state $st"; return 1; }
	fi
	[ $((q / 3600000)) -lt "$cap" ] || { result=CHARGE-LIMIT why="$cap mAh"; return 1; }
	[ "$el" -lt "$secs" ] || { result=TIME-LIMIT why="$secs s"; return 1; }
}
reasons() { # why not the next step now: sets next and no
	case $asked in 0) next=500 ;; 500) next=1000 ;; 1000) next=1500 ;; 1500) next=2000 ;; *) next=3000 ;; esac
	m=0 no=
	[ "$v" -le "$v0" ] || m=$(((v - v0) / (i / 1000)))     # milliohm: all the rise since the start, so also what the charge itself has added
	expect=$((v0 + m * next))
	die=$(field die) fsw=$(field fsw)
	case $die in [0-9a-f][0-9a-f]) ;; *) die=00 ;; esac     # unreadable: the driver decides
	if [ "$v" -ge 4335000 ]; then no="the voltage is held at $v uV, the battery takes $((i / 1000)) mA"
	elif [ $next -eq 3000 ] && [ $expect -gt 4240000 ]; then no="$next mA would give about $expect uV"     # the driver goes back to 2000 mA above 4.25 V
	elif [ $((i / 800)) -lt "$asked" ]; then no="only $((i / 1000)) mA of $asked come: more is not to be had"
	elif [ "$t" -ge 400 ] || [ "$hot" -ge 48000 ]; then no="warm already: battery $t, board $hot"
	elif [ $((0x$die & 0x0c)) -ne 0 ]; then no="the charger chip is warm, status $die"; fi     # the bits the driver stops on
}
climb() { # one step up, when its time has come and nothing speaks against it three times in a row. Whatever does is written down as the top
	[ "$asked" -lt "$max" ] && [ $((now - since)) -ge "$hold" ] && [ "$i" -ge 100000 ] || return 0
	reasons
	if [ -n "$top" ]; then     # a minute with room: the battery takes more now
		if [ -z "$no" ] && [ "$v" -lt 4320000 ] && [ $((i / 900)) -ge "$asked" ] && [ "$t" -lt 390 ] && [ "$hot" -lt 47000 ]; then calm=$((calm + 1)); else calm=0; fi
		[ $calm -ge 12 ] || return 0
		say "LIFT $asked mA: room for a minute"
		top= calm=0 strikes=0 refusals=0
	fi
	if [ -n "$no" ]; then
		strikes=$((strikes + 1))
		[ $strikes -ge 3 ] || return 0
		top=$no
	else
		strikes=0
		say "HELD step=$asked for $((now - since)) s: v=$v i=$i milliohm=$m temp=$t board=$hot fsw=$fsw die=$die"
		if said=$( (echo $next > "$CUR") 2>&1); then
			was=$asked asked=$next since=$now refusals=0
			say "STEP $next mA"
		else
			case $said in *temporarily* | *"ry again"*) return 0 ;; esac
			refusals=$((refusals + 1)) since=$now
			say "NOTE $next mA refused, $refusals: ${said##*: }; $(last_words)"
			[ $refusals -lt 3 ] || top="the driver refused $next mA: ${said##*: }"
		fi
	fi
	[ -z "$top" ] || say "TOP $asked mA: $top"
}
ease() { # hot: one step down, not below 1000 mA, and 30 s to see what it does
	[ "$asked" -gt 1000 ] && [ $((now - since)) -ge 30 ] && { [ "$t" -ge 425 ] || [ "$hot" -ge 52000 ]; } || return 0
	case $asked in 3000) next=2000 ;; 2000) next=1500 ;; *) next=1000 ;; esac
	(echo $next > "$CUR") 2>/dev/null || return 0
	was=$asked asked=$next since=$now strikes=0 calm=0 top="warm: battery $t, board $hot"
	say "DOWN $next mA: $top"
}
'''

LOOP = '''while :; do
	now=$(up)
	el=$((now - start))
	if sample sample "$el"; then fails=0
	else
		fails=$((fails + 1))
		[ $fails -lt 3 ] || { result=STOPPED why="a read failed"; break; }
		sleep 1; continue
	fi
	[ "$i" -lt 0 ] || q=$((q + i * (now - last)))
	[ "$i" -le 1000000 ] || over=$((over + now - last))
	[ "$v" -le "$peak" ] || peak=$v
	judge || break
	last=$now
	if [ "$mode" = run ] && [ "$now" -ge "$resume" ] && { [ -z "$confirmed" ] || ! paused; }; then     # a pause just now: the next look deals with it
		! outside_off || { result=STOPPED why="switched off from outside"; break; }
		if (echo 1 > "$CTL") 2>/dev/null; then
			confirmed=1 refused=0
			ease
			climb
		else
			refused=$((refused + 1))
			paused && [ $refused -lt 3 ] || { driver_stop "the confirmation was refused"; break; }
		fi
	fi
	sleep 5
done
say "ended $result $why"
say "highest step now: $asked mA${top:+; $top}"
say "above 1000 mA for $over s, $((q / 3600000)) mAh, highest reading $peak uV, pauses $again, steps down by the driver $falls"
'''

END = '''sleep 1     # the driver puts its registers back a moment after it stops
why=
# After a stop for good this driver has put the limits back and keeps Quick Charge off while the cable is in, so the rest can be measured all the same
case $(ctl) in *latched=1*) say "NOTE the driver has stopped for good: $(last_words)" ;; esac
wall || { [ -n "$in" ] && [ $((0x$in & 0x10)) -eq 0 ]; } || { say "PULL THE CHARGER'S CABLE OUT NOW: $why"; exit 1; }
'''


def phone(text):
    text = between(text, "#!/bin/sh", "set -u\n", HEAD)
    text = swap(text, [
        # a PC is one that talks: any other state of the data side may be a wall charger's
        ('''		[ "$d" = "not attached" ] || { why="a PC may be on the data lines ($d), 1308 $c8"; return 1; }
''', '''		case $d in *configured* | *addressed* | *default* | unread) why="a PC may be on the data lines ($d), 1308 $c8"; return 1 ;; esac
'''),
        ('''	[ $((0x$c7 & 0x01)) -ne 0 ] || {''', '''	[ -z "$pc" ] || [ "$(data_lines)" != configured ] || return 0     # a rehearsal only
	[ $((0x$c7 & 0x01)) -ne 0 ] || {'''),
        ("\nmode=${1:-}\n", '''
mode=${1:-} pc= in=
case $mode in run-pc | dry-pc) pc=1 mode=${mode%-pc} ;; esac
'''),
        ('''	agree || { echo "the sensors do not agree"; exit 1; }
''', ""),
        ('''	{ echo "30 to 600 s a step, at most 3600 s, 1500 mAh, 1800 s of rest" >&2; exit 2; }
''', '''	{ echo "30 to 600 s a step, at most 3600 s, 1500 mAh, 1800 s of rest" >&2; exit 2; }
[ -z "$pc" ] || [ "$secs" -le 120 ] || { echo "a rehearsal at a PC: at most 120 s" >&2; exit 2; }
'''),
        ('''			[ "$v" -le 4330000 ] || fault="battery voltage $v"
''', '''			[ "$v" -le 4330000 ] || { [ "$el" -lt 15 ] && [ "$v" -le 4400000 ]; } || fault="battery voltage $v"
			if [ -z "$pc$fault" ] && [ "$ce" = 00 ] && [ $((0x$usb & 0x18)) -eq 16 ] && [ "$(data_lines)" = configured ]; then
				say "rest ended after $el s: PC cable in"; return 0
			fi
'''),
        ('''agree || { say "REFUSED the sensors do not agree: battery $t, board $cool to $hot"; exit 1; }
t0=$t hot0=$hot
{ [ "$t" -ge 170 ] && [ "$t" -le 280 ] && [ "$hot" -le 34000 ]; }''', '''{ [ "$t" -ge 150 ] && [ "$t" -le 400 ] && [ "$hot" -le 48000 ]; }'''),
        ('''[ "$v0" -ge 3760000 ] && [ "$v0" -le 3960000 ] || { say "REFUSED battery at $v0 uV, to begin between 3.76 and 3.96 V"''',
         '''[ "$v0" -ge 3500000 ] && [ "$v0" -le 3960000 ] || { say "REFUSED battery at $v0 uV, to begin between 3.50 and 3.96 V"'''),
        ("temp0=$t0 board0=$hot0", "temp0=$t board0=$hot${pc:+ REHEARSAL AT A PC}"),
        ("same=0 low=0 high=0 had=\n", "same=0 low=0 had= odd=0 again=0 falls=0 refusals=0 refused=0 strikes=0 calm=0 stuck=0 differs=0 fails=0 was=0 resume=0 over=0 peak=0\n"),
        ("watch || { rc=4; exit 4; }", "watch || { off; rc=4; exit 4; }"),
        # the driver's own lines only, not this script's copies of them
        ("starts() { own_lines | grep -c 'charging enabled; next confirmation'; }", "starts() { own_lines | grep -c 'charger@1000: charging enabled; next confirmation'; }"),
        ("stops() { own_lines | grep -E 'stopping session at charger state [0-7]|the chip holds the charge, state [0-7]'; }     # the driver's own words for a stop or a pause by state",
         """stops() { # the driver's own words for a stop or a pause by state, since charging was last switched on
	own_lines | awk '/charger@1000: charging enabled;/ { x = ""; next } /charger@1000: (stopping session at charger state|the chip holds the charge, state) [0-7]/ { x = $0 } END { if (x != "") print x }'
}"""),
        ('"$T.csv" "$T.t-board" "$T.t-battery" "$T.t-chg" "$T.t-msm" "$T.t-pa" "$T.t-xo"\n', '"$T.csv"\n'),
        ("case $mode:$result in dry:TIME-LIMIT | run:TARGET | run:TIME-LIMIT | run:CHARGE-LIMIT) rc=0 ;; esac", "case $mode:$result in dry:TIME-LIMIT | run:TIME-LIMIT | run:CHARGE-LIMIT) rc=0 ;; esac"),
    ])
    text = between(text, "agree() {", "reg() {", "")
    text = between(text, "moved() {", "judge() {", HEAT)
    text = between(text, "judge() {", "watch() {", JUDGE)
    text = between(text, "while :; do\n\tnow=$(up)\n\tel=$((now - start))\n", "off || { rc=4; is_off=no; exit 4; }", LOOP)
    text = between(text, "# A charger that is not as expected, or a stop for good", "watch || {", END)
    return text


def session(text):
    text = between(text, "# DRAFT, not approved.", "# The driver is never unloaded", '''# Around phone.sh, on River itself (root), with no PC. Made by tests/river-dell-fast/prepare.py from build/riverX18-steps/session.sh;
# record: devices/river/approvals/riverX18-dell-fast.md. PC charging has to be paused before it and stays paused after it.
#   session.sh go run|dry MAX HOLD SECONDS MAH REST     begin with the PC cable in, then change to the charger within 60 min
#   session.sh go rehearse MAX HOLD SECONDS MAH REST    all of it at the PC, no hands: 20 s of waiting, no charging, then 300 mA for a moment
#   session.sh back                            after an end that left the driver in: the cable out or in the PC first
''')
    text = between(text, "own_on() {", "\ncase ${1:-} in\n", '''finish() { mend_limits && [ -e "$S/var/lib/river-charge/stopped" ] && say "all put back. PC charging stays paused"; }
trap 'say "stopped from outside: the driver may still be loaded. Cable out or in the PC, then: session.sh back"; exit 1' HUP INT TERM
clock() { read -r c _ < "$S/proc/uptime" && echo "${c%%.*}"; }
''')
    text = swap(text, [
        ("low_limits() { # what the driver leaves behind: at most 1 A and 500 mA, as River has before any driver\n", "low_limits() { # what the driver leaves behind: at most 1 A and 500 mA, as River has before any driver\n	x= y=\n"),
        ("# The driver is never unloaded while a wall charger is connected: unloading switches Quick Charge on again.",
         "# The driver is unloaded only with the cable out or at a PC, never at a wall charger: unloading may switch Quick Charge on again."),
        ("unload() { # only with the cable out: 5 looks in a row", """safe() { # out, or at a PC that talks and does not look like the 3 A wall charger
	cable_out || { at_pc && x=$(reg 1308) && y=$(reg 1506) && [ $((0x$x & 0x68)) -eq 0 ] && { [ $((0x$x & 2)) -eq 0 ] || [ $((0x$y & 15)) -ne 2 ]; }; }
}
"""
         "unload() { # only with the cable out or at a PC: 5 looks in a row"),
        ("		if cable_out; then n=$((n + 1)); else n=0; fi\n", "		if safe; then n=$((n + 1)); else n=0; fi\n"),
        ('say "cable out, driver out, charging off"', 'say "driver out, charging off"'),
        ("this driver in and out once, cable out", "this driver in and out once"),
        ("! loaded && cable_out && insmod", "! loaded && safe && [ \"$(reg 1651)\" = 00 ] && insmod"),
        ("run | dry) ;; *) sed -n '4,5p' \"$0\"; exit 2 ;; esac", "run | dry | rehearse) ;; *) sed -n '5,8p' \"$0\"; exit 2 ;; esac"),
        ('''	[ ! -e "$S/var/lib/river-charging/off" ] && [ ! -e "$S/var/lib/river-charge/stopped" ] || stop "River's own charging is not on: look first why"
''', '''	[ -e "$S/var/lib/river-charge/stopped" ] || stop "pause PC charging first"
	[ "$(reg 1042)" = 00 ] || stop "charge enable must be off at entry"
	! loaded || [ "$mode" != rehearse ] || say "River's own driver is loaded: it goes out first"
'''),
        ('''[ "$v" -ge 3800000 ] && [ "$v" -le 3920000 ] || stop "battery at about $v uV at rest, to begin between 3.80 and 3.92 V"''',
         '''[ "$v" -ge 3550000 ] && [ "$v" -le 3960000 ] || stop "battery at about $v uV at rest, to begin between 3.55 and 3.96 V"'''),
        ('[ "$t" -ge 170 ] && [ "$t" -le 280 ]', '[ "$t" -ge 150 ] && [ "$t" -le 400 ]'),
        ('''	say "READY: PC cable out, wait 10 s, charger in, within 10 min or not at all"
	n=0 w=0 rc=1''', '''	limit=3600
	[ "$mode" != rehearse ] || limit=20
	say "READY: PC cable out, wait 10 s, charger in, within $limit s or not at all"
	n=0 w=$(clock) rc=1'''),
        ('*"(configured)"*) odd=0 ;;', '*"(configured)"* | *"(addressed)"* | *"(default)"*) odd=0 ;;'),
        ("		[ $w -lt 600 ] || break\n		w=$((w + 1)); sleep 1\n", "		[ $(($(clock) - w)) -lt $limit ] || break\n		sleep 1\n"),
        ('''	else
		say "no wall charger was accepted: $r"
	fi
	say "PULL THE CABLE OUT NOW, at the phone, not at the socket"
''', '''	elif [ "$mode" = rehearse ]; then
		say "no wall charger, as expected: $r. Now the same script at the PC"
		sh "$HERE/phone.sh" dry-pc "$max" "$hold" 30 50 15 rehearse-dry; rc=$?
		cp "$S/tmp/x18-ceiling.log" "$S/tmp/x18-rehearse-dry.log"
		say "without charging, status $rc: $(grep '^ended\\|^REFUSED' "$S/tmp/x18-ceiling.log" | tr '\\n' ' ')"
		if [ $rc -eq 0 ]; then
			sh "$HERE/phone.sh" run-pc "$max" "$hold" 100 50 15 rehearse-run; rc=$?
			say "300 mA from the PC, status $rc: $(grep '^ended\\|^TOP\\|^REFUSED' "$S/tmp/x18-ceiling.log" | tr '\\n' ' ')"
		fi
	else
		say "no wall charger was accepted: $r"
	fi
	[ "$mode" = rehearse ] || say "PULL THE CABLE OUT NOW, at the phone, not at the socket"
'''),
        ('''	[ $rc -eq 0 ] || { say "River's own charging stays off until somebody has looked: session.sh back"; exit $rc; }
	own_on ;;''', '''	finish || exit 4
	exit $rc ;;'''),
        ('	cable_out || { echo "the cable has to be out first"; exit 1; }', '	safe || { echo "the cable has to be out, or in the PC, first"; exit 1; }'),
        ("	unload && own_on; r=$?", "	unload && finish; r=$?"),
        ("*) sed -n '4,5p' \"$0\"; exit 2 ;;\nesac", "*) sed -n '5,8p' \"$0\"; exit 2 ;;\nesac"),
    ])
    return text


def main():
    for name, digest in SUMS.items():
        if hashlib.sha256((FROM / name).read_bytes()).hexdigest() != digest:
            sys.exit(f"{name} is not the recorded one: look at the change before building on it")
    TO.mkdir(exist_ok=True)
    (TO / "phone.sh").write_text(phone((FROM / "phone.sh").read_text()))
    (TO / "session.sh").write_text(session((FROM / "session.sh").read_text()))
    shutil.copyfile(FROM / "qcom_smbx.ko", TO / "qcom_smbx.ko")
    for name in SUMS:
        print(f"| `build/river-dell-fast/{name}` | `{hashlib.sha256((TO / name).read_bytes()).hexdigest()}` |")


if __name__ == "__main__":
    if not FROM.exists():
        sys.exit(print("skipped: the kit is not part of the repository"))
    main()
