#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# U1: after the hands-on sitting.
#
#   u1.sh sleep [--minutes N]    optional, short sleep test: stats before, the PC cable out for
#                                N minutes (default 10, at most 30; an SMS and a call from a
#                                second phone at the middle), stats after; one unplug, one replug
#   u1.sh final                  last snapshots, pull of the photos/videos/recordings made in
#                                the sitting (read only), checksums of the whole run
# There is no charge log: the battery gauge is not on the checklist and Linux charging stays
# parked (Alexander, 2026-12-11); the charger is read once in h.sh's USB-C steps u01 and u03.
# Common options: --dry-run, --run DIR, --serial S. Guide: docs/guides/android-harvest.md
set -uo pipefail
. "$(dirname "${BASH_SOURCE[0]}")/common.sh"

mode="${1:-}"; [[ $# -gt 0 ]] && shift
minutes=10
while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run) HV_DRY=1 ;;
    --run) HV_RUN="$2"; shift ;;
    --serial) export ANDROID_SERIAL="$2"; shift ;;
    --minutes) minutes="$2"; shift ;;
    *) echo "u1.sh: unknown option $1" >&2; exit 2 ;;
  esac
  shift
done
case "$mode" in sleep|final) ;; *) sed -n '2,12p' "$0"; exit 2 ;; esac
[[ $minutes =~ ^[0-9]+$ ]] && ((minutes <= 30)) || { echo "u1.sh: --minutes must be 0..30" >&2; exit 2; }

hv_init_run u1
hv_load_list
[[ $(hv_state) == device ]] || hv_die "no phone on adb"
hv_detect
trap 'hv_sums' EXIT

sleep_stats() { # <subdir>
  local save="$HV_OUT"; HV_OUT="$HV_OUT/$1"
  hv_cap_file rpm_stats.txt "$HV_DBG/rpm_stats"
  hv_cap_file rpm_master_stats.txt "$HV_DBG/rpm_master_stats"
  hv_cap_file wakeup_sources.txt "$HV_DBG/wakeup_sources"
  hv_cap_file suspend_stats.txt "$HV_DBG/suspend_stats"
  hv_cap_each sys-power.txt 20 '/sys/power/wakeup_count' '/sys/power/mem_sleep' '/sys/power/state'
  hv_cap_cmd batterystats.txt 120 dumpsys batterystats
  hv_cap_cmd dmesg.txt 60 dmesg
  HV_OUT="$save"
  hv_snap "$1/snap" power
}

wait_secs() { # <seconds> <message-at-middle>
  local s="$1" msg="$2" i
  [[ $HV_DRY == 1 ]] && { echo "DRY: wait $s s" >&9; return; }
  for ((i = 0; i < s; i++)); do
    ((i == s / 2)) && [[ -n $msg ]] && printf '\n>>> %s %s\n' "$(date +%H:%M)" "$msg" >&9
    ((i % 60 == 0)) && printf '  %d min left\n' $(((s - i) / 60)) >&9
    sleep 1
  done
}

case "$mode" in
sleep)
  hv_log "U1 sleep test, $minutes min"
  t0="$(hv_su 15 'date +%s' | tr -dc '0-9')"
  sleep_stats sleep-before
  a="$(hv_prompt "Unplug the PC cable now and press Power once (screen off). Do not touch the phone. Then press Enter here; the PC waits $minutes min.")"
  [[ $a == q ]] && exit 0
  hv_log "unplugged (by hand); waiting $minutes min"
  wait_secs $((minutes * 60)) "Now: send an SMS to the phone, then call it from the second phone and let it ring for one minute without answering."
  hv_prompt "Plug the PC cable back in (do not unlock), then press Enter." >/dev/null
  hv_wait_device 180 || hv_die "phone not back on adb"
  sleep_stats sleep-after
  save="$HV_OUT"; HV_OUT="$HV_OUT/sleep-after"
  hv_cap logcat.txt 120 "logcat -d -b all -v threadtime -v UTC -v year -T ${t0:-0}.000 2>&1"
  HV_OUT="$save"
  ;;
final)
  hv_log "U1 final snapshots and media pull"
  hv_snap final audio,power,usb,sensors,camera,haptics,display
  save="$HV_OUT"; HV_OUT="$HV_OUT/final"
  hv_cap_cmd dmesg.txt 60 dmesg
  hv_cap_cmd logcat-all.txt 120 logcat -d -b all -v threadtime -v UTC -v year
  hv_cap media-list.txt 60 'n=0; for d in /sdcard/DCIM /sdcard/Recordings /sdcard/Music /sdcard/Movies /sdcard/Sounds /sdcard/Pictures; do [ -d $d ] || continue; n=1; ls -lR $d; done; [ $n = 1 ] || printf '"$HV_MARK"
  hv_cap media.tar 900 'set --; for d in DCIM Recordings Music Movies Sounds Pictures; do [ -d /sdcard/$d ] && set -- "$@" $d; done; if [ $# -gt 0 ]; then tar -cf - -C /sdcard "$@" 2>/dev/null; else printf '"$HV_MARK"'; fi'
  HV_OUT="$save"
  ;;
esac
hv_log "U1 $mode done"
