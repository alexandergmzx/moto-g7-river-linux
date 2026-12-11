#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# U1: long runs for the stock Android session, after the hands-on sitting.
#
#   u1.sh sleep [--minutes N]    sleep test: stats before, the PC cable out for N minutes
#                                (default 30; SMS and call from a second phone at the middle),
#                                stats after; one unplug and one replug by hand
#   u1.sh charge [--interval S] [--hours H] [--samples N]
#                                charge log: every S seconds (default 60) the power_supply
#                                uevents, battery thermal and the charger/fuel-gauge registers
#                                (list group "charge"); stops at status Full, after H hours
#                                (default 6) or N samples. A missed sample (cable swapped,
#                                phone busy) is logged as "offline" and the log goes on.
#   u1.sh final                  last snapshots, pull of the photos/videos/recordings made in
#                                the sitting (read only), checksums of the whole run
# Common options: --dry-run, --run DIR, --serial S. Guide: docs/guides/android-harvest.md
set -uo pipefail
. "$(dirname "${BASH_SOURCE[0]}")/common.sh"

mode="${1:-}"; [[ $# -gt 0 ]] && shift
minutes=30 interval=60 hours=6 samples=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run) HV_DRY=1 ;;
    --run) HV_RUN="$2"; shift ;;
    --serial) export ANDROID_SERIAL="$2"; shift ;;
    --minutes) minutes="$2"; shift ;;
    --interval) interval="$2"; shift ;;
    --hours) hours="$2"; shift ;;
    --samples) samples="$2"; shift ;;
    *) echo "u1.sh: unknown option $1" >&2; exit 2 ;;
  esac
  shift
done
case "$mode" in sleep|charge|final) ;; *) sed -n '2,19p' "$0"; exit 2 ;; esac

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
  hv_snap "$1/snap" power,charge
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
charge)
  hv_log "U1 charge log every $interval s, at most $hours h${samples:+ / $samples samples}"
  T="$HV_OUT/charge"; mkdir -p "$T"; tsv="$T/charge-log.tsv"
  [[ -f $tsv ]] || printf 'utc\tsample\tstate\tbatt_status\tcapacity\tvoltage_now\tcurrent_now\ttemp\tusb_type\n' >"$tsv"
  end=$(( $(date +%s) + hours * 3600 )); n=0
  while :; do
    n=$((n + 1)); d="$T/$(printf '%05d' $n)"
    if [[ $(hv_state) == device ]]; then
      save="$HV_OUT"; HV_OUT="$d"
      hv_cap_each power_supply.txt 30 '/sys/class/power_supply/*/uevent'
      HV_OUT="$save"
      hv_regmaps "$d" charge
      ps="$d/power_supply.txt"
      # value of KEY inside one supply's section ("== /sys/class/power_supply/<s>/uevent")
      g() { awk -v s="/$1/uevent" -v k="POWER_SUPPLY_$2=" 'index($0, "== ")==1 {in_s = (substr($0, length($0)-length(s)+1) == s); next}
                in_s && index($0, k)==1 {print substr($0, length(k)+1); exit}' "$ps" 2>/dev/null; }
      ut="$(g usb REAL_TYPE)"; [[ -n $ut ]] || ut="$(g usb TYPE)"
      bs="$(g battery STATUS)"
      printf '%s\t%d\tonline\t%s\t%s\t%s\t%s\t%s\t%s\n' "$(hv_utc)" "$n" "$bs" "$(g battery CAPACITY)" \
        "$(g battery VOLTAGE_NOW)" "$(g battery CURRENT_NOW)" "$(g battery TEMP)" "$ut" >>"$tsv"
      [[ $bs == Full ]] && { hv_log "battery reports Full at sample $n"; break; }
    else
      printf '%s\t%d\toffline\t\t\t\t\t\t\n' "$(hv_utc)" "$n" >>"$tsv"
    fi
    [[ $samples -gt 0 && $n -ge $samples ]] && break
    (( $(date +%s) >= end )) && { hv_log "time limit reached"; break; }
    [[ $HV_DRY == 1 ]] && break
    sleep "$interval"
  done
  hv_snap charge-final power,charge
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
