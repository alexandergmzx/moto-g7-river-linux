#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Self-test of scripts/android-harvest/ against a fake phone. Never touches a phone: a fake
# adb (tests/android-harvest/adb) runs the kit's root commands with a real POSIX shell on a
# fake tree (make-fake.sh), and a poisoned "adb" first in PATH catches any call to the real one.
#
# Usage: tests/android-harvest/run.sh [shell ...]
#   Shells that run the phone-side commands; default: dash, plus mksh if installed (Android's
#   shell is mksh, with toybox tools found through PATH). busybox ash is not used to run them:
#   it prefers its own applets over PATH, which would bypass the logging dd/cat stubs. Every
#   phone command is instead parsed (sh -n) by busybox ash and mksh when they are installed.
# Proves: u0, h (rehearsal and steps of each mode) and u1 (sleep, final) run end to
# end; missing paths are logged as absent; a wrong line width disables a map after one read;
# --dry-run calls nothing; the guard refuses forbidden commands; and no blocklisted read
# happens (asserted on the fake dd/cat read log and on the dry-run listing).
set -uo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo="$(cd "$here/../.." && pwd)"
kit="$repo/scripts/android-harvest"

shells=("$@")
if [[ ${#shells[@]} -eq 0 ]]; then
  shells=(dash)
  command -v mksh >/dev/null && shells+=(mksh)
fi

tmp="$(mktemp -d "${TMPDIR:-/tmp}/harvest-tests.XXXXXX")"
# HV_KEEP_TMP=1 keeps the fake trees, logs and run folders for inspection
if [[ ${HV_KEEP_TMP:-0} == 1 ]]; then echo "keeping $tmp"; else trap 'rm -rf "$tmp"' EXIT; fi
mkdir "$tmp/poison"
printf '#!/bin/sh\necho "REAL ADB CALLED: $*" >>"%s/real-calls"\nexit 99\n' "$tmp" >"$tmp/poison/adb"
chmod +x "$tmp/poison/adb"
export PATH="$tmp/poison:$PATH"
export ADB="$here/adb" HV_TEST_BIN="$here/bin" HV_NONINTERACTIVE=1 HV_T=20 HV_SAMPLES=3 HV_SAMPLE_S=1
unset ANDROID_SERIAL HV_RUN HV_DRY HV_LIST

pass=0 failn=0
ok() { pass=$((pass + 1)); printf '  ok   %s\n' "$1"; }
bad() { failn=$((failn + 1)); printf '  FAIL %s\n' "$1"; }
check() { if eval "$2"; then ok "$1"; else bad "$1"; fi; }

fresh() { # <name> [variant]: new fake tree, logs and backups folder
  export HV_TEST_FAKE="$tmp/$1/fake" HV_TEST_LOG="$tmp/$1/cmd.log" HV_BACKUPS="$tmp/$1/backups"
  mkdir -p "$tmp/$1" "$HV_BACKUPS"; : >"$HV_TEST_LOG"; : >"$HV_TEST_LOG.reads"; : >"$HV_TEST_LOG.adb"
  bash "$here/make-fake.sh" "$HV_TEST_FAKE" "${2:-full}"
}
run_dir() { ls -1d "$HV_BACKUPS"/*-android-harvest* 2>/dev/null | sort | tail -n 1; }
blocklist_ok() { python3 -I "$here/check-reads.py" --reads "$HV_TEST_LOG.reads" >"$tmp/violations.txt" 2>/dev/null; }

# ------------------------------------------------------------------ guard unit tests
echo "guard"
(
  . "$kit/common.sh"
  HV_TRACE=/sys/kernel/tracing
  n=0
  for c in 'cat /sys/kernel/debug/gpio' 'cat /d/gpio' 'cat /sys/kernel/debug/pinctrl/1000000.pinctrl/pinconf-pins' \
           'dumpsys battery set level 5' 'echo x; dumpsys battery unplug' 'if true; then dumpsys battery set level 5; fi' 'x=$(dumpsys battery unplug)' \
           'i2cdetect -y 1' 'i2cget -y 1 0x5b 0x02' 'devmem 0x1000' 'echo 1 > /sys/class/leds/vibrator/activate' \
           'cat /sys/class/leds/vibrator/f0' 'reboot' 'setprop a b' 'rm -rf /data/x' 'dd if=/dev/zero of=/sdcard/x' \
           'echo 0 > /sys/kernel/debug/regmap/0-02/registers' 'cat /sys/kernel/debug/regmap/0-02/registers' \
           'mkdir /sys/kernel/tracing/instances/other' '/vendor/bin/tinymix -D 0 "SPK Switch" 1' 'tinymix 12 1' \
           'tinyplay /sdcard/a.wav' 'cat /mnt/vendor/persist/sensors/sns.reg' 'dd if=/dev/block/by-name/utags bs=1' \
           'pm install x.apk' 'cmd wifi status' 'echo x >> /data/local/tmp/f' 'svc usb setFunctions mtp' \
           'cat /proc/x; insmod /data/x.ko' 'service call iphonesubinfo 1' \
           'cat /sys/kernel/debug/"gpio"' 'cat /d/g\pio' 'cat /d/regmap/0-02/regi"sters"' 'tar -cf - /sys/kernel/debug' \
           'tar -cf - -C /sys/kernel debug' 'grep -r . /d/' 'find / -type f' 'ls -lR /sys' 'cat /d/regmap/0-02/data' \
           'cat /sys/kernel/debug/spmi/spmi-0/data' 'for f in /sys/class/leds/*/f0; do cat $f; done' 'cat /sys/class/leds/vib*/duration'; do
    if hv_guard "$c" >/dev/null; then echo "  FAIL guard let through: $c"; n=$((n + 1)); fi
  done
  HV_FULL_OK=(spi7.0-cs47l35_16bit)
  for c in 'cat /proc/interrupts' 'if command -v dumpsys >/dev/null 2>&1; then dumpsys media.audio_flinger 2>&1; else printf X; fi' \
           'echo 1 > /sys/kernel/tracing/instances/harvest/tracing_on' 'mkdir /sys/kernel/tracing/instances/harvest' \
           'rmdir /sys/kernel/tracing/instances/harvest' '/vendor/bin/tinymix -D 0 2>&1' \
           'cat /sys/kernel/debug/regmap/spi7.0-cs47l35_16bit/registers' 'pm list packages -f' 'sm list-volumes all' \
           'dd if=/sys/kernel/debug/regmap/0-02/registers bs=9 count=1 2>/dev/null' \
           'ls -l /dev/block/bootdevice/by-name/' 'ls -l /sys/class/leds/vibrator/' \
           'cat /sys/class/leds/*flash*/brightness' 'tar -cf - -C /sys/firmware/devicetree base' \
           'echo "harvest-ps x" >> /sys/kernel/tracing/instances/harvest/trace_marker' \
           'for t in dd getevent dumpsys logcat getprop sm; do command -v $t >/dev/null 2>&1 && echo ok:tool-$t || echo missing:tool-$t; done'; do
    hv_guard "$c" >/dev/null || { echo "  FAIL guard refused: $c"; n=$((n + 1)); }
  done
  exit $n
) && ok "guard refuses 42 forbidden commands (quoted, recursive, globbed variants too) and passes 16 allowed ones" || bad "guard unit tests (see above)"

for sh in "${shells[@]}"; do
  export HV_TEST_SH="$sh"
  echo "phone shell: $sh"

  # ---------------------------------------------------------------- u0 end to end
  fresh "u0-${sh// /_}"
  "$kit/u0.sh" >"$tmp/u0.out" 2>&1; rc=$?
  R="$(run_dir)"
  check "u0 exits 0 (READY)" "[[ $rc == 0 ]]"
  check "u0 readiness says READY" "grep -q '^RESULT: READY' '$R/u0/READINESS.txt'"
  check "absent paths logged, not fatal (last_kmsg, typec, bootinfo, video4linux)" \
    "grep -P 'u0/boot-1/last_kmsg.txt\tabsent' '$R/index.tsv' >/dev/null && grep -P 'u0/id/bootinfo.txt\tabsent' '$R/index.tsv' >/dev/null && grep -P 'usb-typec.txt\tabsent' '$R/index.tsv' >/dev/null && grep -P 'camera/video-nodes.txt\tabsent' '$R/index.tsv' >/dev/null"
  check "no capture errors, timeouts or refusals" "! awk -F'\t' '\$3==\"error\"||\$3==\"timeout\"||\$3==\"refused\"' '$R/index.tsv' | grep -q ."
  check "PMIC charger registers read with the right values (1042: 42, 1070: 70)" \
    "grep -qx '1042: 42' '$R/u0/regmap-idle/regmap-pmi632-charger.txt' && grep -qx '1070: 70' '$R/u0/regmap-idle/regmap-pmi632-charger.txt'"
  check "fuel gauge (QG 0x48xx) never read, no QG file" "! grep -rqE '^48[0-9a-f]{2}: ' '$R' && [[ ! -e '$R/u0/regmap-idle/regmap-pmi632-qg.txt' ]]"
  check "interrupt strobes (0x..14/0x..16) never read" "! grep -rqE '^(1[0-6]|48|c[4-7])1[46]: ' '$R/u0/regmap-idle'"
  check "amplifier read through its sparse map (stride 4, auto width)" \
    "grep -qx '0002014: 00002014' '$R/u0/regmap-idle/regmap-cs35l41.txt' && grep -qx '0013004: 00013004' '$R/u0/regmap-idle/regmap-cs35l41.txt' && [[ \$(grep -c . '$R/u0/regmap-idle/regmap-cs35l41.txt') == 87 ]]"
  check "codec 16-bit map read whole, 32-bit map never" "grep -qx '00000218: 0218' '$R/u0/snap-idle/regmap-cs47l35.txt' && ! grep -q cs47l35_32bit/registers '$HV_TEST_LOG.reads'"
  check "PMIC GPIO 8 of PMI632 read (c740-c746)" "grep -qx 'c745: 45' '$R/u0/regmap-idle/regmap-pmi632-gpio7-8.txt'"
  check "snapshot has DAPM, tinymix, power_supply, thermal" "grep -q MICBIAS2A '$R/u0/snap-idle/dapm.txt' && grep -q 'Fake Control 39' '$R/u0/snap-idle/tinymix.txt' && grep -q POWER_SUPPLY_CAPACITY=77 '$R/u0/snap-idle/power_supply.txt' && grep -q battery '$R/u0/snap-idle/thermal.txt'"
  check "device tree tar and kernel config streamed intact" "tar -tf '$R/u0/kernel/device-tree.tar' | grep -q base/model && zcat '$R/u0/kernel/config.gz' | grep -q CONFIG_REGMAP=y"
  check "no blocklisted read (check-reads.py on the read log)" blocklist_ok
  [[ -s $tmp/violations.txt ]] && sed 's/^/       /' "$tmp/violations.txt"
  check "vibrator attributes and persist files never read" "! grep -qE 'vibrator/f0|sns.reg' '$HV_TEST_LOG.reads'"
  check "no write outside the trace instance" "! grep -oE '[0-9]?>>?[[:space:]]*[^[:space:];|&)]+' '$HV_TEST_LOG' | sed -E 's/^[0-9]?>>?[[:space:]]*//' | grep -vE '^/dev/null$|^/sys/kernel/tracing/instances/harvest/' | grep -q ."
  check "SHA256SUMS verify" "(cd '$R' && sha256sum -c --quiet SHA256SUMS)"
  check "identity files summed only in SHA256SUMS.private (git-ignored)" "! grep -qE 'u0/id/|cmdline' '$R/SHA256SUMS' && grep -q 'u0/id/getprop.txt' '$R/SHA256SUMS.private' && (cd '$R' && sha256sum -c --quiet SHA256SUMS.private)"

  # ---------------------------------------------------------------- h: refuse without rehearsal, then rehearse
  "$kit/h.sh" --only k01 >"$tmp/h0.out" 2>&1; rc=$?
  check "h.sh refuses the sitting before a rehearsal" "[[ $rc != 0 ]] && grep -q 'no completed rehearsal' '$tmp/h0.out'"
  "$kit/h.sh" --rehearse >"$tmp/h1.out" 2>&1; rc=$?
  check "h.sh --rehearse runs R0 end to end" "[[ $rc == 0 ]] && grep -qP '\tR0\tend\t' '$R/h/steps.tsv'"
  check "R0 has before/during/after snapshots and a trace" "[[ -d '$R/h/R0/before' && -d '$R/h/R0/during' && -d '$R/h/R0/after' ]] && grep -q 'regmap_reg_write: 0-02 reg=1042' '$R/h/R0/trace.txt'"
  check "trace instance removed after the run" "[[ ! -e '$HV_TEST_FAKE/sys/kernel/tracing/instances/harvest' ]]"
  check "trace filter for i2c written" "grep -q \"addr == 0x40 || addr == 0x5a\" '$HV_TEST_LOG'"
  check "events are switched on only after their filter was read back" "grep -q 'on:regmap/regmap_reg_read' '$R/h/R0.trace-events.txt' && grep -q 'case \"\$f\" in none' '$HV_TEST_LOG'"

  # ---------------------------------------------------------------- h: one step of each mode, prompts answered
  # prompts: k01 setup, hold; k02 setup, hold (the note), end; u02 setup, hold
  printf '\n\n\nled red\n\n\n\n\n\n' | HV_NONINTERACTIVE=0 "$kit/h.sh" --only k01,k02,u02 >"$tmp/h2.out" 2>&1; rc=$?
  check "h.sh runs an events, an online and an offline step" "[[ $rc == 0 ]] && grep -qP '\tk01\tend\t' '$R/h/steps.tsv' && grep -qP '\tk02\tend\t' '$R/h/steps.tsv' && grep -qP '\tu02\tend\t' '$R/h/steps.tsv'"
  check "power snapshots no longer read the charger (only charge steps do)" "[[ -s '$R/h/k02/before/regmap-pm8953-revid.txt' && ! -e '$R/h/k02/before/regmap-pmi632-charger.txt' ]]"
  check "typed note kept in the step log" "grep -qP '\tk02\tnote\tled red' '$R/h/steps.tsv'"
  check "events step recorded input events" "grep -q KEY_VOLUMEUP '$R/h/k01/getevent.txt'"
  check "offline step waited for the device and has no during snapshot" "grep -qP '\tu02\tdevice-back' '$R/h/steps.tsv' && [[ ! -d '$R/h/u02/during' && -d '$R/h/u02/after' ]]"
  check "offline step sampled power_supply into the trace" "grep -qP '\tu02\tsampler-on' '$R/h/steps.tsv' && grep -q 'tracing_mark_write: harvest-ps /sys/class/power_supply/usb POWER_SUPPLY_REAL_TYPE=USB' '$R/h/u02/trace.txt'"
  check "step logs: dmesg and logcat per step" "[[ -s '$R/h/k02/dmesg.txt' && -s '$R/h/k02/logcat.txt' ]]"
  check "still no blocklisted read after h.sh" blocklist_ok
  # --fast: only the during snapshot (and after for offline steps)
  printf '\n\nok\n\n\n\n' | HV_NONINTERACTIVE=0 "$kit/h.sh" --fast --only m01,u03 >"$tmp/h4.out" 2>&1; rc=$?
  check "--fast keeps during (online) and after (offline), skips the rest" "[[ $rc == 0 && -d '$R/h/m01/during' && ! -d '$R/h/m01/before' && ! -d '$R/h/m01/after' && -d '$R/h/u03/after' && ! -d '$R/h/u03/before' ]] && grep -qP '\tm01\tbefore-skipped-fast' '$R/h/steps.tsv'"
  printf 's\n' | HV_NONINTERACTIVE=0 "$kit/h.sh" --only k02 >"$tmp/h3.out" 2>&1
  check "s at the setup prompt skips the step" "grep -qP '\tk02\tskipped' '$R/h/steps.tsv'"

  # ---------------------------------------------------------------- u1
  "$kit/u1.sh" charge >"$tmp/u1c.out" 2>&1; rc=$?
  check "u1 has no charge log any more" "[[ $rc == 2 && ! -e '$R/u1/charge' ]]"
  "$kit/u1.sh" sleep --minutes 45 >"$tmp/u1l.out" 2>&1; rc=$?
  check "u1 sleep refuses more than 30 minutes" "[[ $rc == 2 ]]"
  "$kit/u1.sh" sleep --minutes 0 >"$tmp/u1s.out" 2>&1; rc=$?
  check "u1 sleep takes before and after stats" "[[ $rc == 0 && -s '$R/u1/sleep-before/rpm_stats.txt' && -s '$R/u1/sleep-after/rpm_stats.txt' ]]"
  "$kit/u1.sh" final >"$tmp/u1f.out" 2>&1; rc=$?
  check "u1 final pulls the media made in the sitting" "[[ $rc == 0 ]] && tar -tf '$R/u1/final/media.tar' | grep -q DCIM/Camera/IMG_0001.jpg"
  check "no blocklisted read in the whole session" blocklist_ok
  check "no write outside the trace instance in the whole session" "! grep -oE '[0-9]?>>?[[:space:]]*[^[:space:];|&)]+' '$HV_TEST_LOG' | sed -E 's/^[0-9]?>>?[[:space:]]*//' | grep -vE '^/dev/null$|^/sys/kernel/tracing/instances/harvest/' | grep -q ."
  check "the session did write to the trace instance (so the check above saw real writes)" "grep -q '> /sys/kernel/tracing/instances/harvest/tracing_on' '$HV_TEST_LOG'"
  check "SHA256SUMS verify after the session" "(cd '$R' && sha256sum -c --quiet SHA256SUMS)"
  # every distinct phone command must parse in the other shells too
  perr=0; pn=0
  while IFS= read -r c; do
    pn=$((pn + 1))
    for p in "busybox ash" mksh dash; do
      command -v "${p%% *}" >/dev/null || continue
      $p -n -c "$c" 2>/dev/null || { perr=$((perr + 1)); echo "       $p cannot parse: ${c:0:120}"; }
    done
  done < <(sort -u "$HV_TEST_LOG")
  check "all $pn distinct phone commands parse in dash$(command -v busybox >/dev/null && echo ', busybox ash')$(command -v mksh >/dev/null && echo ', mksh')" "[[ $perr == 0 ]]"
done

export HV_TEST_SH="${shells[0]}"
# -------------------------------------------------------------------- dry run
fresh dry
"$kit/u0.sh" --dry-run >"$tmp/dry.out" 2>&1; rc=$?
R="$(run_dir)"
check "u0 --dry-run exits 0 and calls neither adb nor the phone" "[[ $rc == 0 && ! -s '$HV_TEST_LOG.adb' && ! -s '$HV_TEST_LOG' ]]"
check "dry-run listing has every planned command" "[[ \$(grep -c '^DRY: ' '$tmp/dry.out') -gt 80 ]] && [[ \$(wc -l <'$R/dry-run-commands.txt') -gt 80 ]] && grep -q 'regmap/0-02/registers; set -- ' '$R/dry-run-commands.txt'"
check "dry-run listing has no blocklisted read" "python3 -I '$here/check-reads.py' --dry '$R/dry-run-commands.txt' >'$tmp/violations.txt' 2>/dev/null"
[[ -s $tmp/violations.txt ]] && sed 's/^/       /' "$tmp/violations.txt"
HV_RUN="$R" "$kit/h.sh" --dry-run --only a04 >"$tmp/dryh.out" 2>&1; rc=$?
check "h.sh --dry-run prints the trace commands and calls nothing" "[[ $rc == 0 && ! -s '$HV_TEST_LOG.adb' ]] && grep -q 'instances/harvest/events/regmap/regmap_reg_write/enable' '$tmp/dryh.out'"
check "dry run made no run folder that h.sh or u1.sh would pick up" "! ls -d '$HV_BACKUPS'/*-android-harvest >/dev/null 2>&1"

# -------------------------------------------------------------------- missing amplifier, wrong width
fresh noamp no-amp
"$kit/u0.sh" >"$tmp/noamp.out" 2>&1; rc=$?
R="$(run_dir)"
check "missing amplifier map: absent and a warning, still READY" "[[ $rc == 0 ]] && grep -P 'regmap-cs35l41.txt\tabsent' '$R/index.tsv' >/dev/null && grep -q 'WARN regmap cs35l41' '$R/u0/READINESS.txt'"
fresh width
sed 's/^regmap pm8953-revid pmic 0-00,spmi0-00 9 /regmap pm8953-revid pmic 0-00,spmi0-00 11 /; s/^regmap pm8953-pon pmic 0-00,spmi0-00 9 /regmap pm8953-pon pmic 0-00,spmi0-00 11 /; s/^regmap pm8953-gpio5-7 pmic 0-00,spmi0-00 9 /regmap pm8953-gpio5-7 pmic 0-00,spmi0-00 11 /' \
  "$kit/regmap-list.txt" >"$tmp/list-width.txt"
HV_LIST="$tmp/list-width.txt" "$kit/u0.sh" >"$tmp/width.out" 2>&1; rc=$?
R="$(run_dir)"
check "wrong line width: one probe read, map disabled, NOT READY" "[[ $rc != 0 ]] && [[ \$(grep -c 'regmap/0-00/registers' '$HV_TEST_LOG.reads') == 1 ]] && grep -q 'FAIL regmap pm8953' '$R/u0/READINESS.txt' && grep -q 'NOT READY' '$R/u0/READINESS.txt'"
check "no blocklisted read in the width test" blocklist_ok

# -------------------------------------------------------------------- list file rules
printf 'regmap big pmic 0-02 9 1 0x0100 power 0x1000-0x1200\n' >"$tmp/list-big.txt"
HV_LIST="$tmp/list-big.txt" "$kit/u0.sh" --dry-run >"$tmp/big.out" 2>&1; rc=$?
check "list loader refuses a PMIC entry over 256 registers" "[[ $rc != 0 ]] && grep -q 'max 256' '$tmp/big.out'"
printf 'regmap whole pmic 0-02 9 1 0x0100 power full\n' >"$tmp/list-full.txt"
HV_LIST="$tmp/list-full.txt" "$kit/u0.sh" --dry-run >"$tmp/full.out" 2>&1; rc=$?
check "list loader refuses a whole-map read of a PMIC" "[[ $rc != 0 ]] && grep -q \"'full' is allowed only for kind codec\" '$tmp/full.out'"

# -------------------------------------------------------------------- the checker itself catches violations
printf 'DD /sys/kernel/debug/regmap/0-02/registers 9 %d 2\nCAT /sys/kernel/debug/regmap/0-00/registers\nDD /sys/kernel/debug/regmap/0-02/registers 9 %d 1\nCAT /sys/class/leds/vibrator/f0\n' \
  $((0x4808)) $((0x1214)) >"$tmp/bad.reads"
python3 -I "$here/check-reads.py" --reads "$tmp/bad.reads" >"$tmp/bad.out" 2>/dev/null
check "check-reads.py flags 0x4809, a whole PMIC cat, a strobe register and a vibrator read" \
  "grep -q '0x4809' '$tmp/bad.out' && grep -q 'whole PMIC' '$tmp/bad.out' && grep -q 'strobe register 0x1214' '$tmp/bad.out' && grep -q 'vibrator' '$tmp/bad.out'"

check "the real adb was never called" "[[ ! -e '$tmp/real-calls' ]]"
echo
echo "android-harvest tests: $pass passed, $failn failed"
[[ $failn == 0 ]]
