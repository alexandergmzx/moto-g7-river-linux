#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# H: prompted hands-on driver for the stock Android session. Prints one step at a time
# ("do X, press Enter"), takes before / during / after snapshots, runs the register-write
# trace (regmap and I2C writes, h.sh's own tracefs instance) over each step, and keeps a step
# log with UTC times (h/steps.tsv). Steps come from h-steps.txt.
#
# Usage: scripts/android-harvest/h.sh [--rehearse] [--only ID,ID] [--from ID] [--dry-run]
#                                      [--run DIR] [--serial S] [--steps FILE]
#   --rehearse   only step R0 (no hands): proves snapshots, trace and logs end to end
#   --fast       keep only the "during" snapshot (and "after" for offline steps), the trace
#                and the logs: much less waiting; idle state comes from U0
#   --only/--from  a subset of steps; default: every step except R0
# At each prompt: Enter = go on; s = skip the step; q = stop the sitting (cleanup still runs);
# any other text is kept as a note in steps.tsv. Guide: docs/guides/android-harvest.md
set -uo pipefail
. "$(dirname "${BASH_SOURCE[0]}")/common.sh"

steps_file="$HV_KIT/h-steps.txt" only="" from="" rehearse=0 fast=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run) HV_DRY=1 ;;
    --run) HV_RUN="$2"; shift ;;
    --serial) export ANDROID_SERIAL="$2"; shift ;;
    --steps) steps_file="$2"; shift ;;
    --only) only="$2"; shift ;;
    --from) from="$2"; shift ;;
    --rehearse) rehearse=1 ;;
    --fast) fast=1 ;;
    -h|--help) sed -n '2,14p' "$0"; exit 0 ;;
    *) echo "h.sh: unknown option $1" >&2; exit 2 ;;
  esac
  shift
done

hv_init_run h
hv_load_list
[[ $(hv_state) == device ]] || hv_die "no phone on adb"
hv_detect
[[ -n $HV_TRACE || $HV_DRY == 1 ]] || hv_log "WARNING: no tracefs; steps run without the write trace"
LOG="$HV_OUT/steps.tsv"
[[ -f $LOG ]] || printf 'utc\tstep\tphase\tnote\n' >"$LOG"
steplog() { printf '%s\t%s\t%s\t%s\n' "$(hv_utc)" "$1" "$2" "${3:-}" >>"$LOG"; }

bg_pids=()
# a background capture is a subshell running timeout -> adb: kill its children too (timeout
# passes the signal on to adb), or adb would keep appending to the step's file for minutes
stop_bg() {
  local p
  for p in "${bg_pids[@]}"; do pkill -TERM -P "$p" 2>/dev/null; kill "$p" 2>/dev/null; wait "$p" 2>/dev/null; done
  bg_pids=()
}
cleanup() { stop_bg; hv_trace_cleanup; hv_sums; }
trap cleanup EXIT
trap 'exit 130' INT TERM

# u0 readiness, if present, must say READY (a rehearsal may run anyway)
rd="$HV_RUN/u0/READINESS.txt"
if [[ $rehearse == 0 && $HV_DRY == 0 ]]; then
  [[ -f $rd ]] && grep -q '^RESULT: READY' "$rd" || hv_die "u0 readiness is not READY ($rd); run u0.sh first, then h.sh --rehearse"
  grep -qP '\tR0\tend\t' "$LOG" || hv_die "no completed rehearsal in $LOG; run h.sh --rehearse first"
fi

# before a snapshot: if adb lost the phone (cable knocked, USB reset), ask for it back instead
# of filling the step with failed captures
ensure_device() { # <step>
  [[ $HV_DRY == 1 || $(hv_state) == device ]] && return 0
  steplog "$1" device-lost
  hv_prompt "adb lost the phone. Check the PC cable (and any prompt on the phone's screen), then press Enter." >/dev/null
  hv_wait_device 120 || hv_die "phone still missing in step $1"
  steplog "$1" device-back
}
# offline steps: power_supply samples into the trace while the cable is out (hv_trace_sampler)
HV_SAMPLES="${HV_SAMPLES:-36}" HV_SAMPLE_S="${HV_SAMPLE_S:-10}"

phone_epoch() { [[ $HV_DRY == 1 ]] && { date +%s; return; }; hv_su 15 'date +%s' | tr -dc '0-9'; }

run_step() { # id kinds mode setup hold end
  local id="$1" kinds="$2" mode="$3" setup="$4" hold="$5" end="$6" a t0 S
  S="$id"; [[ -e $HV_OUT/$S ]] && S="$id-$(hv_stamp)"
  printf '\n==================== step %s (%s, %s) ====================\n' "$id" "$kinds" "$mode" >&9
  steplog "$id" start "$mode $kinds"
  if [[ $setup != - ]]; then
    a="$(hv_prompt "$setup")"
    case "$a" in q) steplog "$id" quit; return 2 ;; s) steplog "$id" skipped; return 0 ;; '') ;; *) steplog "$id" note "$a" ;; esac
  fi
  ensure_device "$id"
  if [[ $fast == 1 ]]; then steplog "$id" before-skipped-fast; else hv_snap "$S/before" "$kinds"; steplog "$id" before-snap; fi
  t0="$(phone_epoch)"; steplog "$id" phone-epoch "$t0"
  hv_trace_start >"$HV_OUT/$S.trace-events.txt" 2>&1 && steplog "$id" trace-on || steplog "$id" trace-failed
  if [[ $mode == offline ]]; then
    hv_trace_sampler "$HV_SAMPLES" "$HV_SAMPLE_S" >"$HV_OUT/$S.sampler.txt" 2>&1 && steplog "$id" sampler-on || steplog "$id" sampler-failed
  fi
  if [[ $mode == events ]]; then
    mkdir -p "$HV_OUT/$S"
    hv_su 900 'timeout 600 getevent -lt' >"$HV_OUT/$S/getevent.txt" 2>&1 &
    bg_pids+=($!); steplog "$id" getevent-on
  fi
  a="$(hv_prompt "$hold")"
  case "$a" in q|s|'') ;; *) steplog "$id" note "$a" ;; esac
  steplog "$id" hold-done
  if [[ $mode == offline ]]; then
    hv_wait_device 180 || { steplog "$id" device-missing; hv_prompt "The phone is not back on adb. Plug the PC cable in, check the screen, then press Enter." >/dev/null; hv_wait_device 120 || hv_die "phone still missing after step $id"; }
    steplog "$id" device-back
  elif [[ $a != s && $a != q ]]; then
    ensure_device "$id"
    hv_snap "$S/during" "$kinds"; steplog "$id" during-snap
  fi
  if [[ $mode != offline && $end != - && $a != q ]]; then
    a="$(hv_prompt "$end")"
    case "$a" in q|s|'') ;; *) steplog "$id" note "$a" ;; esac
  fi
  stop_bg
  ensure_device "$id"
  hv_trace_stop "$HV_OUT/$S/trace.txt"; steplog "$id" trace-off
  local save="$HV_OUT"; HV_OUT="$HV_OUT/$S"
  hv_cap_cmd dmesg.txt 60 dmesg
  hv_cap logcat.txt 120 "logcat -d -b all -v threadtime -v UTC -v year -T $t0.000 2>&1"
  HV_OUT="$save"
  if [[ $fast == 1 && $mode != offline ]]; then steplog "$id" after-skipped-fast; else hv_snap "$S/after" "$kinds"; steplog "$id" after-snap; fi
  steplog "$id" end
  [[ $a == q ]] && return 2
  return 0
}

declare -a ids=()
started=0; [[ -z $from ]] && started=1
while IFS='|' read -r id kinds mode setup hold end; do
  [[ -z $id || $id == \#* ]] && continue
  if [[ $rehearse == 1 ]]; then [[ $id == R0 ]] || continue
  elif [[ -n $only ]]; then [[ ,$only, == *,"$id",* ]] || continue
  else
    [[ $id == R0 ]] && continue
    [[ $id == "$from" ]] && started=1
    [[ $started == 1 ]] || continue
  fi
  ids+=("$id")
  printf '%s\0%s\0%s\0%s\0%s\0%s\0' "$id" "$kinds" "$mode" "$setup" "$hold" "$end" >>"$HV_RUN/layout/h-plan.$$"
done <"$steps_file"
[[ ${#ids[@]} -gt 0 ]] || hv_die "no steps selected"
hv_log "H: ${#ids[@]} steps: ${ids[*]}"

mapfile -d '' -t plan <"$HV_RUN/layout/h-plan.$$"; rm -f "$HV_RUN/layout/h-plan.$$"
for ((k = 0; k < ${#plan[@]}; k += 6)); do
  run_step "${plan[@]:k:6}"; rc=$?
  [[ $rc == 2 ]] && { hv_log "sitting stopped by the operator at ${plan[k]}"; break; }
done
hv_log "H done; step log $LOG"
