#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# U0: unattended collector for the stock Android 10 session on river (rooted with Magisk,
# booted from RAM). Reads only; streams everything into the run folder on the PC:
#   backups/river/<UTC>-android-harvest/u0/
# and ends with a readiness report (u0/READINESS.txt) for the hands-on driver h.sh.
#
# Usage: scripts/android-harvest/u0.sh [--dry-run] [--run DIR] [--serial S] [--boot-logs-only]
#   --dry-run         print every adb command (and write them to dry-run-commands.txt), run none
#   --run DIR         use this run folder (default: a new <UTC>-android-harvest)
#   --boot-logs-only  only the boot logs, into u0/boot-<UTC>/ (for the second cold boot, after
#                     Alexander has booted the phone again; the kit never reboots it)
# Guide: docs/guides/android-harvest.md
set -uo pipefail
. "$(dirname "${BASH_SOURCE[0]}")/common.sh"

boot_only=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run) HV_DRY=1 ;;
    --run) HV_RUN="$2"; shift ;;
    --serial) export ANDROID_SERIAL="$2"; shift ;;
    --boot-logs-only) boot_only=1 ;;
    -h|--help) sed -n '2,14p' "$0"; exit 0 ;;
    *) echo "u0.sh: unknown option $1" >&2; exit 2 ;;
  esac
  shift
done

hv_init_run u0 new
hv_load_list

# ---------------------------------------------------------------- 0. connection and root
st="$(hv_state)"
[[ $st == device ]] || hv_die "adb state is '$st' (need 'device'); check the cable and USB debugging"
rootid="$(hv_su 30 'id' | tr -d '\r')" || true
[[ $HV_DRY == 1 || $rootid == *"uid=0("* ]] || hv_die "su does not give root ('$rootid'); grant root in Magisk"
hv_detect

boot_logs() { # <subdir>
  local save="$HV_OUT"; HV_OUT="$HV_OUT/$1"
  hv_cap_cmd dmesg.txt 60 dmesg
  hv_cap_cmd logcat-all.txt 120 logcat -d -b all -v threadtime -v UTC -v year
  hv_cap_file last_kmsg.txt /proc/last_kmsg
  hv_cap_each pstore.txt 30 '/sys/fs/pstore/*'
  hv_cap_file cmdline.txt /proc/cmdline
  hv_cap_cmd bootprops.txt 20 getprop ro.boot.bootreason
  hv_cap time.txt 15 'date -u +%Y-%m-%dT%H:%M:%SZ; cat /proc/uptime'
  HV_OUT="$save"
}

if [[ $boot_only == 1 ]]; then
  boot_logs "boot-$(hv_stamp)"
  hv_sums; exit 0
fi

hv_log "U0 start"
# ---------------------------------------------------------------- 1. boot logs first (before they roll)
boot_logs boot-1

# ---------------------------------------------------------------- 2. identity (private: serials)
hv_cap_cmd id/getprop.txt 30 getprop
hv_cap_cmd id/uname.txt 15 uname -a
hv_cap_file id/proc-version.txt /proc/version
hv_cap_file id/cpuinfo.txt /proc/cpuinfo
hv_cap_each id/soc0.txt 20 '/sys/devices/soc0/*'
hv_cap_each id/hardware_revisions.txt 20 '/data/vendor/hardware_revisions/*' '/sys/hardware_revisions/*'
hv_cap_file id/bootinfo.txt /proc/bootinfo
hv_cap_file id/partitions.txt /proc/partitions
hv_cap id/by-name.txt 20 'if [ -d /dev/block/bootdevice/by-name ]; then ls -l /dev/block/bootdevice/by-name/; else printf '"$HV_MARK"'; fi'
hv_cap_file id/mounts.txt /proc/mounts
hv_cap_cmd id/getenforce.txt 10 getenforce
hv_cap_cmd id/packages.txt 60 pm list packages -f

# ---------------------------------------------------------------- 3. kernel, device tree, modules
hv_cap_file kernel/config.gz /proc/config.gz
hv_cap_file kernel/fdt.dtb /sys/firmware/fdt
hv_cap kernel/device-tree.tar 120 'if [ -d /sys/firmware/devicetree/base ]; then tar -cf - -C /sys/firmware/devicetree base 2>/dev/null; else printf '"$HV_MARK"'; fi'
hv_cap_file kernel/modules.txt /proc/modules
hv_cap kernel/module-params.txt 60 'n=0; for f in /sys/module/*/parameters/*; do [ -f "$f" ] || continue; n=1; printf "%s=%s\n" "$f" "$(cat "$f" 2>/dev/null)"; done; [ $n = 1 ] || printf '"$HV_MARK"
hv_cap_file kernel/iomem.txt /proc/iomem
hv_cap_file kernel/interrupts-boot.txt /proc/interrupts
hv_cap kernel/debugfs-ls.txt 20 "if [ -n '$HV_DBG' ] && [ -d '$HV_DBG' ]; then ls -l $HV_DBG/; else printf $HV_MARK; fi"
hv_cap kernel/tracefs-events.txt 20 "if [ -n '$HV_TRACE' ] && [ -d '$HV_TRACE/events' ]; then ls $HV_TRACE/events/regmap $HV_TRACE/events/i2c 2>&1; else printf $HV_MARK; fi"
hv_cap kernel/asoc-ls.txt 20 "if [ -d $HV_DBG/asoc ]; then find $HV_DBG/asoc -maxdepth 2; else printf $HV_MARK; fi"
hv_cap kernel/i2c-devices.txt 20 'n=0; for d in /sys/bus/i2c/devices/*; do [ -f $d/name ] || continue; n=1; printf "%s %s\n" "${d##*/}" "$(cat $d/name)"; done; [ $n = 1 ] || printf '"$HV_MARK"
hv_cap kernel/spi-devices.txt 20 'n=0; for d in /sys/bus/spi/devices/*; do [ -f $d/modalias ] || continue; n=1; printf "%s %s\n" "${d##*/}" "$(cat $d/modalias)"; done; [ $n = 1 ] || printf '"$HV_MARK"
hv_cap kernel/i2c-drivers.txt 20 'if [ -d /sys/bus/i2c/drivers ]; then ls /sys/bus/i2c/drivers/; else printf '"$HV_MARK"'; fi'
hv_rm_dirs
cp -f "$HV_RUN/layout/regmap-dirs.tsv" "$HV_OUT/kernel/regmap-dirs.tsv" 2>/dev/null || true

# ---------------------------------------------------------------- 4. services and userspace
hv_cap_cmd svc/service-list.txt 30 service list
hv_cap_cmd svc/dumpsys-l.txt 30 dumpsys -l
hv_cap_cmd svc/ps.txt 30 ps -A -o PID,PPID,USER,NAME
hv_cap_cmd svc/lshal.txt 60 lshal
hv_cap svc/vendor-init-ls.txt 20 'if [ -d /vendor/etc/init ]; then ls -l /vendor/etc/init/ /vendor/etc/init/hw/ 2>&1; else printf '"$HV_MARK"'; fi'

# ---------------------------------------------------------------- 5. per subsystem, static
hv_cap audio/asound-tree.txt 20 'if [ -d /proc/asound ]; then ls -lR /proc/asound/; else printf '"$HV_MARK"'; fi'
hv_cap_each audio/asound-info.txt 20 '/proc/asound/cards' '/proc/asound/pcm' '/proc/asound/devices' '/proc/asound/card*/id'
hv_cap_cmd audio/dumpsys-audio.txt 60 dumpsys audio
hv_cap_cmd audio/dumpsys-audio_policy.txt 60 dumpsys media.audio_policy
hv_cap audio/firmware-ls.txt 30 'n=0; for d in /vendor/firmware /vendor/firmware_mnt/image /firmware/image; do [ -d $d ] || continue; n=1; echo "== $d"; ls -l $d/; done; [ $n = 1 ] || printf '"$HV_MARK"
hv_cap_cmd input/getevent-lp.txt 30 getevent -lp
hv_cap_file input/devices.txt /proc/bus/input/devices
hv_cap_cmd sensors/dumpsys-sensorservice.txt 60 dumpsys sensorservice
hv_cap sensors/persist-ls.txt 20 'n=0; for d in /mnt/vendor/persist /persist; do [ -d $d ] || continue; n=1; ls -lR $d 2>&1; done; [ $n = 1 ] || printf '"$HV_MARK"
hv_cap_cmd camera/dumpsys-camera.txt 60 dumpsys media.camera
hv_cap camera/video-nodes.txt 20 'n=0; for d in /sys/class/video4linux/*; do [ -f $d/name ] || continue; n=1; printf "%s %s\n" "${d##*/}" "$(cat $d/name)"; done; [ $n = 1 ] || printf '"$HV_MARK"
hv_cap_each display/fb0.txt 20 '/sys/class/graphics/fb0/msm_fb_panel_info' '/sys/class/graphics/fb0/modes' '/sys/class/graphics/fb0/msm_fb_type'
hv_cap_cmd display/dumpsys-display.txt 60 dumpsys display
hv_cap usb/typec-dp-nodes.txt 20 'for d in /sys/class/typec /sys/class/dual_role_usb /sys/class/drm /sys/class/extcon /sys/class/usbpd; do echo "== $d"; [ -d $d ] && ls -l $d/; done; echo "== altmodes"; for f in /sys/class/typec/*/*/svid /sys/class/typec/*/*/*/svid; do [ -f "$f" ] && echo "$f $(cat $f)"; done; echo end'
hv_cap thermal/zones.txt 30 'for z in /sys/class/thermal/thermal_zone*; do [ -d $z ] || continue; echo "== ${z##*/} $(cat $z/type 2>/dev/null) $(cat $z/temp 2>/dev/null) $(cat $z/mode 2>/dev/null)"; for t in $z/trip_point_*_temp; do [ -f $t ] && echo "$t $(cat $t)"; done; done; for c in /sys/class/thermal/cooling_device*; do [ -d $c ] && echo "${c##*/} $(cat $c/type) $(cat $c/cur_state)/$(cat $c/max_state)"; done; true'
hv_cap_each power/sys-power.txt 20 '/sys/power/state' '/sys/power/mem_sleep' '/sys/power/wake_lock' '/sys/power/wakeup_count'
hv_cap_cmd power/dumpsys-battery.txt 30 dumpsys battery

# ---------------------------------------------------------------- 6. registers and idle snapshot
for grp in boot; do hv_regmaps "$HV_OUT/regmap-idle" "$grp"; done
hv_snap snap-idle audio,power,usb,sensors,camera,haptics,display

# ---------------------------------------------------------------- 7. readiness report for h.sh
R="$HV_OUT/READINESS.txt"; fail=0; warn=0
check() { # <PASS|FAIL|WARN> <text>
  printf '%-4s %s\n' "$1" "$2" >>"$R"
  [[ $1 == FAIL ]] && fail=$((fail + 1)); [[ $1 == WARN ]] && warn=$((warn + 1)); return 0
}
: >"$R"
{ echo "Readiness for h.sh, $(hv_utc), run $(basename "$HV_RUN")"; echo; } >>"$R"
if [[ $HV_DRY == 1 ]]; then
  echo "dry run: nothing was checked" >>"$R"
else
  check PASS "adb device and Magisk root ($rootid)"
  [[ -n $HV_DBG ]] && check PASS "debugfs at $HV_DBG" || check FAIL "debugfs with regmap not found (mounted? see the guide)"
  [[ -n $HV_TRACE ]] && check PASS "tracefs at $HV_TRACE" || check FAIL "tracefs with instances/ not found"
  probe="$(hv_su 30 "T=$HV_TRACE; for e in regmap/regmap_reg_write i2c/i2c_write; do if [ -f \$T/events/\$e/enable ] && [ -f \$T/events/\$e/filter ]; then echo ok:\$e; else echo missing:\$e; fi; done; [ -w \$T/instances ] && echo ok:instances-writable || echo missing:instances-writable; [ -e \$T/instances/$HV_INSTANCE_NAME ] && echo stale:instance; for t in dd timeout tar date getevent dumpsys logcat getprop sm; do command -v \$t >/dev/null 2>&1 && echo ok:tool-\$t || echo missing:tool-\$t; done; e=regmap/regmap_reg_read; [ -f \$T/events/\$e/filter ] && echo ok:\$e || echo optmissing:\$e; command -v setsid >/dev/null 2>&1 && echo ok:tool-setsid || echo optmissing:tool-setsid; date +%s >/dev/null 2>&1 && echo ok:date-epoch; [ -d /sys/class/power_supply ] && echo ok:power_supply; cap=\$(cat /sys/class/power_supply/battery/capacity 2>/dev/null); echo battery:\$cap" | tr -d '\r')" || true
  while read -r l; do
    case "$l" in
      ok:*) check PASS "${l#ok:}" ;;
      missing:tool-*|missing:instances*|missing:regmap*) check FAIL "missing: ${l#missing:}" ;;
      missing:*) check WARN "missing: ${l#missing:}" ;;
      optmissing:*) check WARN "missing (optional, offline-step sampling only): ${l#optmissing:}" ;;
      stale:instance) check WARN "a trace instance '$HV_INSTANCE_NAME' already exists (left by an earlier run); h.sh reuses and clears it" ;;
      battery:*) b="${l#battery:}"
        if [[ -z $b ]]; then check WARN "battery capacity unreadable"
        elif ((b < 50)); then check WARN "battery at $b % (the sitting wants 50 % or more)"
        else check PASS "battery at $b %"; fi ;;
    esac
  done <<<"$probe"
  [[ -n $HV_TINYMIX ]] && check PASS "tinymix at $HV_TINYMIX" || check FAIL "no tinymix on the phone"
  if [[ -s $HV_OUT/snap-idle/tinymix.txt ]] && (( $(wc -l <"$HV_OUT/snap-idle/tinymix.txt") > 20 )); then
    check PASS "tinymix lists $(wc -l <"$HV_OUT/snap-idle/tinymix.txt") lines"
  else check FAIL "tinymix listing empty or too short"; fi
  [[ -s $HV_OUT/snap-idle/dapm.txt ]] && check PASS "DAPM state readable" || check WARN "no DAPM state under $HV_DBG/asoc"
  for i in "${!RM_LABEL[@]}"; do
    d="$(hv_rm_resolve "$i")"
    if [[ -z $d ]]; then
      lvl=WARN; [[ ${RM_KIND[i]} == pmic || ${RM_KIND[i]} == codec ]] && lvl=FAIL
      check "$lvl" "regmap ${RM_LABEL[i]}: no map matches ${RM_GLOBS[i]}"
    elif [[ -e $HV_RUN/layout/$d.bad ]]; then
      check FAIL "regmap ${RM_LABEL[i]} ($d): unusable ($(cat "$HV_RUN/layout/$d.bad"))"
    elif [[ -s $HV_RUN/layout/$d.width ]]; then
      check PASS "regmap ${RM_LABEL[i]} ($d), line width $(cat "$HV_RUN/layout/$d.width")"
    else
      check WARN "regmap ${RM_LABEL[i]} ($d) resolved but not read yet"
    fi
  done
  absent="$(awk -F'\t' '$3=="absent"' "$HV_RUN/index.tsv" | wc -l)"
  errors="$(awk -F'\t' '$3=="error"||$3=="timeout"||$3=="refused"' "$HV_RUN/index.tsv" | wc -l)"
  check "$([[ $errors == 0 ]] && echo PASS || echo WARN)" "captures: $errors errors/timeouts/refusals, $absent absent (see index.tsv)"
  free_kb="$(df -Pk "$HV_RUN" | awk 'NR==2{print $4}')"
  ((free_kb > 2 * 1024 * 1024)) && check PASS "PC disk: $((free_kb / 1024)) MB free" || check FAIL "PC disk: less than 2 GB free"
  { echo; if ((fail == 0)); then echo "RESULT: READY ($warn warnings). Next: scripts/android-harvest/h.sh --rehearse"
    else echo "RESULT: NOT READY ($fail failures, $warn warnings)"; fi; } >>"$R"
fi
cat "$R" >&2
hv_log "U0 done"
hv_sums
[[ $HV_DRY == 1 ]] || ((fail == 0))
