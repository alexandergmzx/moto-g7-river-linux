#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# river-mic-harness.sh: desktop driver for the river24 microphone harness (mic-run.sh).
# Runs only under an approved river24 sheet, with the phone on river24 and reachable over SSH.
#
# Usage: scripts/river-mic-harness.sh <selftest|loopdigital|matrix|acoustic>
#          [--runid ID] [--budget S] [--args 'key=value ...'] [--out DIR] [--dry-run]
#          [--fetch-only]
#
#   --runid   [a-z0-9_-], default <mode>-<UTC time>; the unit is rmic-<runid>
#   --budget  RuntimeMaxSec of the unit (defaults: loopdigital 90, matrix 600, acoustic 300)
#   --args    passed to mic-run.sh (krel= floor= pga= inputs= sets= spkdig= spkana=)
#   --out     NEW local folder for the run (default captures/river/mic/<runid>; must not exist)
#   --dry-run print every command that would reach the phone, contact nothing
#   --fetch-only  (with --runid) copy an earlier run folder and its journal again, check and
#             analyse it; starts nothing on the phone (after a failed fetch, for example)
#
# Before the run (sheet pre-step, not done here): on the phone stop and mask
# pipewire.socket, pipewire-pulse.socket, wireplumber and feedbackd, and pkill pulseaudio, as
# river23 B0 did by hand; mic-run.sh checks /dev/snd free at the start and before every take.
#
# Steps: lint gate (busybox ash -n, dash -n), local sums of the three files, push them to
# the phone's /tmp/rmic-files, then (as root, one command) copy them into the root-owned run
# folder /tmp/rmic/<runid>/files/ and compare the sha256 of those copies: everything that
# runs as root, the ExecStopPost cleanup included, runs from there. Selftest (no mixer
# writes), the transient unit (systemd-run, RuntimeMaxSec, TimeoutStopSec=60, ExecStopPost =
# mic-run.sh cleanup), poll its status every 2 s up to budget + 30 s, stopping early when the
# unit is gone without a final status; on FAIL or timeout: systemctl stop the unit and fetch
# the run folder and its journal; on DONE: copy it to the new local folder, run
# scripts/mic-manifest-check.py, then scripts/mic-analyse.py.
# Every remote call: timeout N ssh -o BatchMode=yes -o ConnectTimeout=5 -o ServerAliveInterval=5.
# sudo reads the PIN from ~/.config/nura-river/sudo-pin on stdin; it never appears in argv or logs.
#
# Writes on the phone: files in /tmp/rmic-files, the run folders /tmp/rmic/<runid> and
# /tmp/rmic/<runid>-st, and the mixer changes mic-run.sh makes (it leaves the mixer quiet).
# Nothing else.
set -uo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo="$(dirname "$here")"

HOST=${MIC_HARNESS_HOST:-user@172.16.42.1}
PIN_FILE=${MIC_HARNESS_PIN_FILE:-$HOME/.config/nura-river/sudo-pin}
PHONE_DIR=${MIC_HARNESS_PHONE_DIR:-/tmp/rmic-files}
RUN_BASE=${MIC_HARNESS_RUN_BASE:-/tmp/rmic}
FILES=${MIC_HARNESS_FILES:-$repo/artifacts/river/river24/test-files}
POLL=${MIC_HARNESS_POLL:-2}
GONE_WAIT=${MIC_HARNESS_GONE_WAIT:-60}
LOOP_WAV=$repo/artifacts/river/river9/sine997_-20dBFS_48k_s16_5s.wav
SPK_WAV=$repo/artifacts/river/river23/test-files/spk-997-m20-2s.wav
LOOP_SUM=446dcbac2f9668f602e6636a6511e7f5f15235e472f7cefb4e02f9ab899bfcb6
SPK_SUM=8b1a11bd89ad590e4ade574c1cc2a383663a4e95555693d227db9e298d341905
SSH_OPTS=(-o BatchMode=yes -o ConnectTimeout=5 -o ServerAliveInterval=5
	-o UserKnownHostsFile="$repo/devices/river/.known_hosts" -o IdentitiesOnly=yes
	-i "$HOME/.ssh/id_ed25519")

die() { echo "river-mic-harness: $*" >&2; exit 1; }
say() { echo "t+${SECONDS}s $*"; }   # offsets, not clock times (docs/privacy-policy.md)
usage() { sed -n '3,17p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 1; }

mode=${1:-}
[[ $mode =~ ^(selftest|loopdigital|matrix|acoustic)$ ]] || usage
shift
runid= budget= args= out= dry=0 fetch_only=0
while [[ $# -gt 0 ]]; do
	case $1 in
	--runid) runid=$2; shift 2 ;;
	--budget) budget=$2; shift 2 ;;
	--args) args=$2; shift 2 ;;
	--out) out=$2; shift 2 ;;
	--dry-run) dry=1; shift ;;
	--fetch-only) fetch_only=1; shift ;;
	*) usage ;;
	esac
done
[[ $fetch_only == 1 && -z $runid ]] && die "--fetch-only needs --runid"
[[ -n $runid ]] || runid=$mode-$(date -u +%Y%m%d)-$$
[[ $runid =~ ^[a-z0-9_-]{1,40}$ ]] || die "run id '$runid': only [a-z0-9_-], at most 40"
# the phone paths go into remote shell commands unquoted by the remote side
for p in "$PHONE_DIR" "$RUN_BASE"; do
	[[ $p =~ ^/[A-Za-z0-9/._-]+$ ]] || die "phone path '$p': only [A-Za-z0-9/._-]"
done
if [[ -z $budget ]]; then
	case $mode in selftest) budget=60 ;; loopdigital) budget=90 ;; matrix) budget=600 ;; acoustic) budget=300 ;; esac
fi
[[ $budget =~ ^[0-9]+$ && $budget -ge 30 && $budget -le 1800 ]] || die "budget must be 30..1800 s"
[[ $GONE_WAIT =~ ^[0-9]+$ ]] || die "MIC_HARNESS_GONE_WAIT must be a number of seconds"
read -r -a argv_run <<<"$args"
for a in "${argv_run[@]}"; do
	[[ $a =~ ^(krel|floor|pga|inputs|sets|spkdig|spkana)=[A-Za-z0-9:,._*+-]+$ ]] || die "bad --args item '$a'"
done
qargs=
for a in "${argv_run[@]}"; do qargs+=" '$a'"; done
[[ -n $out ]] || out=$repo/captures/river/mic/$runid
[[ -e $out ]] && die "$out exists: pick a new run id or --out"
unit=rmic-$runid
stage=$RUN_BASE/$runid/files
script=$stage/mic-run.sh

# ---------------------------------------------------------------- remote helpers
rsh() { # seconds command  (stdin passes through)
	local t=$1
	shift
	if [[ $dry == 1 ]]; then
		printf '  timeout %s ssh [opts] %s "%s"\n' "$t" "$HOST" "$*" >&2
		return 0
	fi
	timeout "$t" ssh "${SSH_OPTS[@]}" "$HOST" "$*"
}
rsudo() { # seconds command: sudo with the PIN on stdin
	local t=$1
	shift
	if [[ $dry == 1 ]]; then
		printf '  timeout %s ssh [opts] %s "%s"   (sudo PIN on stdin)\n' "$t" "$HOST" "sudo -S -p '' $*" >&2
		return 0
	fi
	timeout "$t" ssh "${SSH_OPTS[@]}" "$HOST" "sudo -S -p '' $*" <"$PIN_FILE"
}
# the one wait primitive: wait_for MAX_S INTERVAL_S FUNCTION -> 0 done, 2 aborted, 124 timeout
# FUNCTION returns 0 = done, 1 = not yet, 2 = abort
wait_for() {
	local max=$1 iv=$2 fn=$3 start r
	start=$(date +%s)
	while :; do
		"$fn"
		r=$?
		[[ $r == 0 ]] && return 0
		[[ $r == 2 ]] && return 2
		(($(date +%s) - start >= max)) && return 124
		sleep "$iv"
	done
}
# unit_state -> prints active/inactive/failed/...; rc 1 when ssh itself failed or said nothing
# (an ssh failure is never taken for "gone")
unit_state() {
	local a
	a=$(rsh 15 "systemctl is-active '$unit' 2>/dev/null; true") || return 1
	a=${a%%$'\n'*}
	[[ -n $a ]] || return 1
	echo "$a"
}
fetch_run() { # remote run folder -> $1 (new folder); tolerant: used on failure too
	local dst=$1 tmpd
	mkdir -p "$(dirname "$dst")"
	mkdir "$dst" || return 1
	tmpd=$(mktemp -d "$dst.part.XXXX") || { rmdir "$dst"; return 1; }
	if rsh 120 "tar -C '$RUN_BASE' -cf - '$runid'" | tar -C "$tmpd" -xf - && [[ -d $tmpd/$runid ]]; then
		mv "$tmpd/$runid"/* "$dst"/ 2>/dev/null
		rm -rf "$tmpd"
	else
		rm -rf "$tmpd"
		rmdir "$dst" 2>/dev/null # leave nothing behind, so --fetch-only can try again
		return 1
	fi
}
journal() { rsudo 30 "journalctl -u '$unit' --no-pager -o short-iso-precise" >"$1/journal.txt" 2>&1; }
check_and_analyse() { # folder: manifest check, then analysis; dies on failure
	python3 -I "$here/mic-manifest-check.py" "$1" || die "manifest check FAILED: no analysis"
	python3 -I "$here/mic-analyse.py" "$1" -o "$1/analysis" || die "analysis failed"
	say "analysis in $1/analysis"
}

# ---------------------------------------------------------------- fetch only
if [[ $fetch_only == 1 ]]; then
	say "fetch only: run $runid, unit $unit"
	if [[ $dry == 1 ]]; then
		rsh 15 "systemctl is-active '$unit'"
		rsh 120 "tar -C '$RUN_BASE' -cf - '$runid'"
		exit 0
	fi
	[[ -r $PIN_FILE && $(stat -c %a "$PIN_FILE") == 600 ]] || die "PIN file $PIN_FILE missing or not mode 0600"
	if st=$(unit_state); then
		case $st in active | activating | deactivating | reloading) die "unit $unit is still $st: wait for it" ;; esac
	else
		die "phone not reachable (ssh failed)"
	fi
	fetch_run "$out" || die "fetch failed"
	journal "$out"
	say "copied to $out"
	status=$(cat "$out/status" 2>/dev/null)
	say "status: ${status:-none}"
	if [[ $status != state=DONE*rc=0* ]]; then
		python3 -I "$here/mic-manifest-check.py" --allow-fail "$out"
		die "run $runid did not complete; logs in $out"
	fi
	check_and_analyse "$out"
	exit 0
fi

# ---------------------------------------------------------------- 1. local gates
say "mode $mode, run $runid, unit $unit, budget $budget s, args:${qargs:- none}"
[[ -r $FILES/mic-run.sh ]] || die "no $FILES/mic-run.sh"
for sh in "busybox ash" dash; do
	$sh -n "$FILES/mic-run.sh" || die "lint: $sh -n mic-run.sh failed"
done
say "lint: busybox ash -n and dash -n clean"
sum() { sha256sum "$1" | cut -d' ' -f1; }
[[ $(sum "$LOOP_WAV") == "$LOOP_SUM" ]] || die "$LOOP_WAV: sum differs"
[[ $(sum "$SPK_WAV") == "$SPK_SUM" ]] || die "$SPK_WAV: sum differs"
run_sum=$(sum "$FILES/mic-run.sh")
say "mic-run.sh sha256 $run_sum"
if [[ $dry == 0 ]]; then
	[[ -r $PIN_FILE ]] || die "no PIN file $PIN_FILE"
	[[ $(stat -c %a "$PIN_FILE") == 600 ]] || die "$PIN_FILE must be mode 0600"
fi

# ---------------------------------------------------------------- 2. push, stage as root, compare
[[ $dry == 1 ]] && echo "commands that would reach the phone:" >&2
rsh 15 true || die "phone not reachable"
rsh 15 "mkdir -p '$PHONE_DIR'" || die "mkdir $PHONE_DIR failed"
for f in "$FILES/mic-run.sh" "$LOOP_WAV" "$SPK_WAV"; do
	b=$(basename "$f")
	rsh 60 "cat > '$PHONE_DIR/.$b.part' && mv -f '$PHONE_DIR/.$b.part' '$PHONE_DIR/$b'" <"$f" || die "push $b failed"
done
lb=$(basename "$LOOP_WAV")
sb=$(basename "$SPK_WAV")
# one root command: a new root-owned run folder with copies, and the sums of those copies
# (what is compared is what will run; the user-writable push folder is not used again)
staged=$(rsudo 30 "/bin/sh -c 'umask 022 && mkdir -p $RUN_BASE && test -O $RUN_BASE && test ! -L $RUN_BASE && mkdir $RUN_BASE/$runid && mkdir $stage && cp $PHONE_DIR/mic-run.sh $PHONE_DIR/$lb $PHONE_DIR/$sb $stage/ && cd $stage && sha256sum mic-run.sh $lb $sb'") ||
	{ [[ $dry == 1 ]] || die "staging in $stage failed (run id used before, or $RUN_BASE not root's?)"; }
if [[ $dry == 0 ]]; then
	want=$(printf '%s  mic-run.sh\n%s  %s\n%s  %s' "$run_sum" "$LOOP_SUM" "$lb" "$SPK_SUM" "$sb")
	[[ $staged == "$want" ]] || die "sums of the staged copies differ:"$'\n'"$staged"
	say "files staged in $stage (root-owned), sums match"
fi

# ---------------------------------------------------------------- 3. selftest
strun=$runid-st
[[ $mode == selftest ]] && strun=$runid
rsudo 60 "/bin/sh '$script' selftest '$strun'$qargs"
strc=$?
if [[ $dry == 0 ]]; then
	rsh 15 "cat '$RUN_BASE/$strun/selftest.txt' 2>/dev/null; cat '$RUN_BASE/$strun/status'" | sed 's/^/  selftest: /'
	if [[ $mode == selftest ]]; then
		fetch_run "$out" && say "copied to $out"
		[[ $strc == 0 ]] && say "selftest PASS" || die "selftest FAILED (rc $strc)"
		exit 0
	fi
	[[ $strc == 0 ]] || die "selftest FAILED (rc $strc): not starting the run"
	say "selftest PASS"
fi

# ---------------------------------------------------------------- 4. the unit
rsudo 30 "systemd-run --unit='$unit' --collect -p RuntimeMaxSec=$budget -p TimeoutStopSec=60 -p 'ExecStopPost=/bin/sh $script cleanup $runid' /bin/sh '$script' '$mode' '$runid'$qargs" ||
	{ [[ $dry == 1 ]] || die "systemd-run failed"; }
if [[ $dry == 1 ]]; then
	echo "  (then polls: timeout 15 ssh $HOST \"cat '$RUN_BASE/$runid/status'\" and" >&2
	echo "   \"systemctl is-active '$unit'\" every ${POLL} s, up to $((budget + 30)) s;" >&2
	echo "   on FAIL, timeout or the unit gone without status: sudo systemctl stop '$unit'" >&2
	echo "   and journalctl -u '$unit')" >&2
	exit 0
fi
say "unit $unit started"

last=
gone_note=
# rc != 0 only when ssh itself failed: a missing status file is an empty answer, not a failure
read_status() { rsh 15 "cat '$RUN_BASE/$runid/status' 2>/dev/null; true"; }
final_rc() { # status line -> 0 DONE, 2 FAIL, 1 other
	case $1 in
	state=DONE*) return 0 ;;
	state=FAIL*) return 2 ;;
	esac
	return 1
}
poll_status() {
	local s st
	s=$(read_status) || return 1 # ssh failed: not yet
	if [[ -n $s && $s != "$last" ]]; then
		[[ ${s% t=*} != "${last% t=*}" ]] && say "  $s"
		last=$s
	fi
	final_rc "$s" && return 0
	[[ $s == state=FAIL* ]] && return 2
	# not final: is the unit still there? (an ssh failure says nothing)
	st=$(unit_state) || return 1
	case $st in active | activating | deactivating | reloading) return 1 ;; esac
	# gone: the status may have been written just after it was read
	s=$(read_status) || return 1
	[[ -n $s ]] && last=$s
	final_rc "$s"
	case $? in 0) return 0 ;; 2) return 2 ;; esac
	gone_note="unit $st without a final status (${s:-no status file})"
	return 2
}
wait_for $((budget + 30)) "$POLL" poll_status
w=$?
if [[ $w != 0 ]]; then
	if [[ $w == 124 ]]; then say "no DONE within $((budget + 30)) s"
	elif [[ -n $gone_note ]]; then say "run FAILED: $gone_note"
	else say "run FAILED: $last"; fi
	rsudo 30 "systemctl stop '$unit'" >/dev/null 2>&1
	sleep 2
	fetch_run "$out" || say "could not fetch the run folder (later: --fetch-only --runid $runid)"
	[[ -d $out ]] && journal "$out"
	[[ -d $out ]] && python3 -I "$here/mic-manifest-check.py" --allow-fail "$out"
	die "run $runid did not complete; logs in $out"
fi
say "DONE: $last"
unit_gone() { # the ExecStopPost cleanup has finished; an ssh failure is "not known", not gone
	local a
	a=$(unit_state) || return 1
	case $a in active | activating | deactivating | reloading) return 1 ;; esac
	return 0
}
wait_for "$GONE_WAIT" "$POLL" unit_gone || say "unit not seen gone within $GONE_WAIT s; copying anyway"
fetch_run "$out" || die "fetch failed: try again with --fetch-only --runid $runid"
journal "$out"
say "copied to $out"
check_and_analyse "$out"
