#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Tests for scripts/flash.sh against tests/fake-fastboot (never touches a phone), then the
# publishing-guard suites (tests/publish-guard, tests/redact, tests/links.sh).
#
# Usage: tests/run.sh            (exit 0 when every test passes)
#        PHONELAB_TESTS_NO_PTY=1 tests/run.sh   same, typing the codename through
#                                PHONELAB_TEST_CONFIRM instead of a pseudo-terminal
#
# Each test gets a temporary PHONELAB_ROOT with its own devices/testdev/flash.conf, a small
# images/ folder with SHA256SUMS, and a fake-fastboot state folder. The products are made
# up ("testprod", "lk2nd-test"). A "fastboot" and an "adb" that fail loudly are put first
# in PATH, so a call that bypasses $FASTBOOT is caught.
set -uo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
repo="$(dirname "$here")"
flash="$repo/scripts/flash.sh"

export FASTBOOT="$here/fake-fastboot"
die() { echo "run.sh: $*" >&2; exit 1; }
[[ -x $FASTBOOT ]] || die "$FASTBOOT is not executable"
grep -q 'A fake fastboot for tests/run.sh' "$FASTBOOT" || die "$FASTBOOT is not the fake"
if real=$(command -v fastboot 2>/dev/null); then
  [[ $(realpath -e "$real") != "$(realpath -e "$FASTBOOT")" ]] || die "FASTBOOT resolves to the real fastboot"
fi

tmp=$(mktemp -d "${TMPDIR:-/tmp}/phonelab-tests.XXXXXX")
trap 'rm -rf "$tmp"' EXIT
mkdir "$tmp/bin"
for t in fastboot adb; do
  printf '#!/bin/sh\necho "REAL %s CALLED: $*" >>"%s/real-calls"\nexit 99\n' "$t" "$tmp" >"$tmp/bin/$t"
  chmod +x "$tmp/bin/$t"
done
export PATH="$tmp/bin:$PATH"
export PHONELAB_POLL_INTERVAL=0.05 PHONELAB_REBOOT_TIMEOUT=5
unset PHONELAB_TEST_CONFIRM

use_pty=0
if [[ -z ${PHONELAB_TESTS_NO_PTY:-} ]] && command -v script >/dev/null &&
   [[ $(printf 'x\n' | script -qec 'read -r a; [ -t 0 ] && echo "tty:$a"' /dev/null 2>/dev/null) == *tty:x* ]]; then
  use_pty=1
fi

pass=0 fail=0 name="" out="" rc=0
SERIAL=FAKE0001

# --- fixtures ------------------------------------------------------------------------------
TWO_STAGE='# two-stage test plan
product testprod
expect current-slot a
flash dtbo_a test/dtbo.img
flash boot_a test/boot.img   # comment after whitespace
pause Hold Volume Down only # this stays in the pause text
reboot
product lk2nd-test
expect lk2nd:device testdev
expect current-slot a
flash userdata test/rootfs.img
reboot
manual Finish by hand: see docs
backup modemst1 fsg_a persist
'

# new_case <name> <flash.conf text>: fresh root, images, fake state (one phone, stock mode)
new_case() {
  name=$1
  local d="$tmp/case$((pass + fail))"
  root="$d/root" st="$d/state"
  mkdir -p "$root/devices/testdev" "$root/images/test" "$st/modes"
  export PHONELAB_ROOT="$root" IMAGES_DIR="$root/images" FAKE_FASTBOOT_STATE="$st"
  printf '%s' "$2" >"$root/devices/testdev/flash.conf"
  head -c 1024 /dev/urandom >"$root/images/test/dtbo.img"
  head -c 4096 /dev/urandom >"$root/images/test/boot.img"
  head -c 8192 /dev/urandom >"$root/images/test/rootfs.img"
  (cd "$root/images" && sha256sum test/dtbo.img test/boot.img test/rootfs.img >SHA256SUMS)
  cat >"$st/modes/stock" <<'EOF'
@style stock
product testprod
current-slot a
has-slot:boot yes
has-slot:dtbo yes
partition-size:boot_a 0x2000000
partition-size:dtbo_a 0x800000
partition-size:boot_b 0x2000000
EOF
  cat >"$st/modes/lk2nd" <<'EOF'
@style lk2nd
product lk2nd-test
lk2nd:device testdev
current-slot a
has-slot:userdata no
partition-size:userdata 0x10000
partition-size:boot_a 0x1F80000
EOF
  echo "$SERIAL stock" >"$st/devices"
  echo "$SERIAL lk2nd" >"$st/after-reboot"
  : >"$st/calls.log"
}
setvar() { # <mode> <var> <value>: replace or add a fake variable
  local f="$st/modes/$1"
  sed -i "/^$2 /d" "$f"; [[ -z $3 ]] || echo "$2 $3" >>"$f"
}

# --- running -------------------------------------------------------------------------------
run() { out=$("$flash" "$@" 2>&1 </dev/null); rc=$?; }
run_confirmed() { # <codename> <stdin text>: --execute with the codename typed
  if [[ $use_pty == 1 ]]; then
    local cmd; cmd=$(printf '%q ' "$flash" "$1" --execute)
    out=$(printf '%s' "$2" | script -qec "$cmd" /dev/null 2>&1); rc=$?
  else
    out=$(printf '%s' "${2#*$'\n'}" | PHONELAB_TEST_CONFIRM=$1 "$flash" "$1" --execute 2>&1); rc=$?
  fi
}
run_env_confirmed() { out=$(printf '\n\n\n' | PHONELAB_TEST_CONFIRM=testdev "$flash" testdev --execute 2>&1); rc=$?; }
# Every call that could write, wherever the verb sits and with or without -s; a leading
# "-s <serial> " is dropped so the expectations stay short.
writes() {
  grep -E '(^| )(flash|erase|format|set_active|reboot|oem|flashing|boot|update|flashall|-w)( |$)' "$st/calls.log" |
    sed -E 's/^-s [^ ]+ //'
}

# --- assertions ----------------------------------------------------------------------------
problems=()
expect_rc() { [[ $rc == "$1" ]] || problems+=("exit code $rc, wanted $1"); }
expect_fail() { [[ $rc != 0 ]] || problems+=("exit code 0, wanted a failure"); }
expect_out() { grep -qF -- "$1" <<<"$out" || problems+=("output lacks: $1"); }
expect_not_out() { ! grep -qF -- "$1" <<<"$out" || problems+=("output contains: $1"); }
expect_no_writes() { local w; w=$(writes); [[ -z $w ]] || problems+=("phone writes happened: $w"); }
expect_writes() { local w; w=$(writes); [[ $w == "$1" ]] || problems+=("writes were:"$'\n'"$w"$'\n'"wanted:"$'\n'"$1"); }
done_case() {
  [[ ! -s $tmp/real-calls ]] || problems+=("REAL TOOL CALLED: $(cat "$tmp/real-calls")")
  # Every fastboot call is pinned to the serial, except "devices".
  local unpinned
  unpinned=$(grep -vxE "devices|-s $SERIAL( .*)?" "$st/calls.log")
  [[ -z $unpinned ]] || problems+=("fastboot calls without '-s $SERIAL': $unpinned")
  if [[ ${#problems[@]} -eq 0 ]]; then
    pass=$((pass + 1)); echo "ok   $name"
  else
    fail=$((fail + 1)); echo "FAIL $name"; printf '     %s\n' "${problems[@]}"
    echo "     --- output ---"; sed 's/^/     | /' <<<"$out"
  fi
  problems=()
}
refused() { # <message>: run --execute (confirmed) and check it refused with no writes
  run_env_confirmed; expect_fail; expect_out "$1"; expect_no_writes; done_case
}


# --- refusals ------------------------------------------------------------------------------
new_case "refuse: wrong product" "${TWO_STAGE//testprod/otherprod}"
setvar lk2nd product lk2nd-other; echo "$SERIAL stock" >"$st/devices"
refused "matches no stage"

new_case "refuse: failed expect (current-slot)" "${TWO_STAGE//current-slot a/current-slot b}"
refused "current-slot is 'a', stage 1 wants 'b'"

new_case "refuse: lk2nd stage without expect lk2nd:device" "${TWO_STAGE//expect lk2nd:device testdev/}"
refused "needs 'expect lk2nd:device <name>'"

new_case "refuse: bad checksum" "$TWO_STAGE"
printf 'x' >>"$root/images/test/boot.img"
refused "SHA-256 of 'test/boot.img' does not match"

new_case "refuse: image missing from SHA256SUMS" "${TWO_STAGE//test\/boot.img/test/extra.img}"
cp "$root/images/test/boot.img" "$root/images/test/extra.img"
refused "has 0 lines for 'test/extra.img'"

new_case "refuse: image listed twice in SHA256SUMS" "$TWO_STAGE"
line=$(grep 'test/boot.img' "$root/images/SHA256SUMS"); echo "$line" >>"$root/images/SHA256SUMS"
refused "has 2 lines for 'test/boot.img'"

new_case "refuse: protected partition (Persist_a, mixed case)" "${TWO_STAGE//flash dtbo_a/flash Persist_a}"
refused "'Persist_a' is a protected partition"

new_case "refuse: protected partition (MODEMST1)" "${TWO_STAGE//flash dtbo_a/flash MODEMST1}"
refused "'MODEMST1' is a protected partition"

new_case "refuse: allow line naming a protected partition" "allow fsg_a"$'\n'"$TWO_STAGE"
refused "'fsg_a' is a protected partition; no flash.conf can allow it"

new_case "refuse: backup copy of a boot-chain partition (allow + flash abootBackup)" "allow abootBackup"$'\n'"${TWO_STAGE//flash dtbo_a/flash abootBackup}"
refused "'abootBackup' is a protected partition; no flash.conf can allow it"

new_case "refuse: flash sbl1bak, vbmeta_a, uefisecapp" "${TWO_STAGE//flash dtbo_a test\/dtbo.img/flash sbl1bak test/dtbo.img
flash vbmeta_a test/dtbo.img
flash uefisecapp test/dtbo.img}"
run_env_confirmed; expect_fail; expect_no_writes
expect_out "'sbl1bak' is a protected partition"
expect_out "'vbmeta_a' is a protected partition"; expect_out "'uefisecapp' is a protected partition"
done_case

new_case "refuse: allow naming a partition off the fixed ALLOWABLE list" "allow foo_a"$'\n'"${TWO_STAGE//flash dtbo_a/flash foo_a}"
refused "'foo_a' cannot be allowed"

new_case "refuse: Unicode partition name" "${TWO_STAGE//flash dtbo_a/flash dtbo_ä}"
refused "usage: flash <partition>"

new_case "refuse: partition off the allowlist" "${TWO_STAGE//flash dtbo_a/flash cache}"
refused "'cache' is not on the allowlist"

new_case "refuse: boot_a in an lk2nd stage" "${TWO_STAGE//flash userdata/flash boot_a}"
refused "'boot_a' is not allowed in an lk2nd stage"

new_case "refuse: set_active without allow" "${TWO_STAGE//pause Hold/set_active b
pause Hold}"
refused "set_active needs an 'allow set_active' line"

new_case "refuse: unknown directive" "${TWO_STAGE//pause Hold/erase userdata
pause Hold}"
refused "unknown directive 'erase'"

new_case "refuse: path escaping images/ (..)" "${TWO_STAGE//test\/boot.img/test/..\/..\/devices\/testdev\/flash.conf}"
refused "escapes images/"

new_case "refuse: path escaping images/ (symlink)" "${TWO_STAGE//test\/boot.img/test/link.img}"
ln -s "$root/devices/testdev/flash.conf" "$root/images/test/link.img"
(cd "$root/images" && sha256sum test/link.img >>SHA256SUMS)
refused "resolves outside images/"

new_case "refuse: absolute image path" "${TWO_STAGE//test\/boot.img/\/etc\/hostname}"
refused "must be relative to images/"

new_case "refuse: two devices attached" "$TWO_STAGE"
printf '%s stock\nFAKE0002 stock\n' "$SERIAL" >"$st/devices"
refused "expected exactly one fastboot device, found 2"

new_case "refuse: image larger than the partition" "$TWO_STAGE"
setvar stock partition-size:boot_a 0x800
refused "is larger than 'boot_a'"

new_case "refuse: partition-size in decimal (not 0x-hex)" "$TWO_STAGE"
setvar stock partition-size:boot_a 33554432
refused "partition-size of 'boot_a' is not 0x-hex: '33554432'"

new_case "refuse: partition-size too long to be safe (overflow)" "$TWO_STAGE"
setvar stock partition-size:boot_a 0x1FFFFFFFFFFFFFFFF
refused "partition-size of 'boot_a' is not 0x-hex"

new_case "refuse: no partition-size answer (unknown variable)" "$TWO_STAGE"
setvar stock partition-size:dtbo_a ""
refused "no partition-size answer for 'dtbo_a'"

new_case "refuse: no partition-size answer (FAILED)" "$TWO_STAGE"
setvar stock partition-size:dtbo_a @FAILED
refused "no partition-size answer for 'dtbo_a'"

new_case "refuse: sparse image whose expanded size exceeds the partition" "${TWO_STAGE//test\/dtbo.img/test/sparse.img}"
# sparse header: magic, v1.0, hdr 28, chunk 12, blk_sz 4096, total_blks 4096 (16 MiB > 8 MiB)
printf '\x3a\xff\x26\xed\x01\x00\x00\x00\x1c\x00\x0c\x00\x00\x10\x00\x00\x00\x10\x00\x00' >"$root/images/test/sparse.img"
(cd "$root/images" && sha256sum test/sparse.img >>SHA256SUMS)
refused "(16777216 bytes) is larger than 'dtbo_a'"

new_case "refuse: stage that does not end with reboot" "${TWO_STAGE//pause Hold Volume Down only # this stays in the pause text
reboot/}"
refused "stage 1 must end with 'reboot'"

new_case "refuse: --execute without a terminal" "$TWO_STAGE"
run testdev --execute; expect_fail; expect_out "needs a terminal"; expect_no_writes; done_case

new_case "refuse: test confirmation ignored when FASTBOOT is outside tests/" "$TWO_STAGE"
cp "$FASTBOOT" "$tmp/other-fastboot"
out=$(FASTBOOT="$tmp/other-fastboot" PHONELAB_TEST_CONFIRM=testdev "$flash" testdev --execute 2>&1 </dev/null); rc=$?
expect_fail; expect_out "needs a terminal"; expect_no_writes; done_case

new_case "refuse: wrong codename typed" "$TWO_STAGE"
if [[ $use_pty == 1 ]]; then
  run_confirmed testdev $'river\n\n'
else
  out=$(PHONELAB_TEST_CONFIRM=river "$flash" testdev --execute 2>&1 </dev/null); rc=$?
fi
expect_fail; expect_out "you typed 'river', not 'testdev'"; expect_no_writes; done_case

new_case "refuse: serial changes mid-run" "$TWO_STAGE"
echo "FAKE0009 stock" >"$st/after-flash-devices"
run_env_confirmed; expect_fail; expect_out "the attached phone changed"
expect_writes "flash dtbo_a $root/images/test/dtbo.img"
grep -q 'REFUSED (the attached phone changed' "$root/devices/testdev/flash.log" || problems+=("flash.log lacks the refusal")
done_case

new_case "refuse: phone comes back in the wrong mode after reboot" "$TWO_STAGE"
echo "$SERIAL stock" >"$st/after-reboot"
run_env_confirmed; expect_fail; expect_out "stage 2: product is 'testprod'"
expect_writes "flash dtbo_a $root/images/test/dtbo.img
flash boot_a $root/images/test/boot.img
reboot"
done_case

new_case "stop: flash fails, nothing after it" "$TWO_STAGE"
touch "$st/fail-flash"
run_env_confirmed; expect_fail; expect_out "step 1 failed (exit 1); stopped"
expect_writes "flash dtbo_a $root/images/test/dtbo.img"
grep -q 'step=1 fastboot flash dtbo_a test/dtbo.img FAIL (exit 1)$' "$root/devices/testdev/flash.log" || problems+=("flash.log lacks the FAIL line")
done_case

new_case "stop: phone never comes back after reboot" "$TWO_STAGE"
echo 1000000 >"$st/gone-polls"
out=$(printf '\n\n\n' | PHONELAB_REBOOT_TIMEOUT=1 PHONELAB_TEST_CONFIRM=testdev "$flash" testdev --execute 2>&1); rc=$?
expect_fail; expect_out "did not come back within 1 s"
expect_writes "flash dtbo_a $root/images/test/dtbo.img
flash boot_a $root/images/test/boot.img
reboot"
grep -q 'wait for reboot FAIL (timeout)$' "$root/devices/testdev/flash.log" || problems+=("flash.log lacks the timeout line")
done_case

new_case "refuse: image changed after it was hashed" "$TWO_STAGE"
echo "$root/images/test/boot.img" >"$st/after-flash-append"
run_env_confirmed; expect_fail; expect_out "image 'test/boot.img' changed since it was hashed"
expect_writes "flash dtbo_a $root/images/test/dtbo.img"
grep -q 'REFUSED (image .test/boot.img. changed since it was hashed)' "$root/devices/testdev/flash.log" || problems+=("flash.log lacks the refusal")
done_case

# --- happy paths ---------------------------------------------------------------------------
new_case "check only: prints the plan, writes nothing" "$TWO_STAGE"
run testdev; expect_rc 0; expect_no_writes
expect_out "Attached phone matches stage 1"
expect_out " 1. fastboot -s <serial> flash dtbo_a $root/images/test/dtbo.img"
expect_out " 3. fastboot -s <serial> reboot"
expect_out " 4. fastboot -s <serial> flash userdata $root/images/test/rootfs.img"
expect_out "pause: Hold Volume Down only # this stays in the pause text"
expect_out "Finish by hand: see docs"
expect_not_out "$SERIAL"
done_case

new_case "--no-device: static checks, no fastboot call" "$TWO_STAGE"
run testdev --no-device; expect_rc 0; expect_out "No phone contacted"
[[ ! -s $st/calls.log ]] || problems+=("fastboot was called: $(cat "$st/calls.log")")
done_case

new_case "check only: no phone attached" "$TWO_STAGE"
: >"$st/devices"
run testdev; expect_rc 0; expect_out "No fastboot device attached"; expect_no_writes; done_case

new_case "execute: two stages, exact commands in order" "$TWO_STAGE"
run_confirmed testdev $'testdev\n\n'
expect_rc 0; expect_out "All 5 command(s) done"
expect_writes "flash dtbo_a $root/images/test/dtbo.img
flash boot_a $root/images/test/boot.img
reboot
flash userdata $root/images/test/rootfs.img
reboot"
lg="$root/devices/testdev/flash.log"
[[ $(grep -c ' OK$' "$lg") == 5 ]] || problems+=("flash.log does not have 5 OK lines")
grep -q "plan=$(sha256sum "$root/devices/testdev/flash.conf" | cut -d' ' -f1) step=4 fastboot flash userdata test/rootfs.img OK" "$lg" \
  || problems+=("flash.log line for step 4 is missing or malformed")
! grep -q "$SERIAL" "$lg" || problems+=("flash.log contains the serial")
expect_not_out "$SERIAL"
done_case

new_case "execute: stage auto-selection skips stage 1 in lk2nd mode" "$TWO_STAGE"
echo "$SERIAL lk2nd" >"$st/devices"
run testdev; expect_rc 0; expect_out "Stage 1: product testprod, current-slot=a: skipped (product is 'lk2nd-test'"
expect_out "Attached phone matches stage 2"; expect_no_writes
run_confirmed testdev $'testdev\n'
expect_rc 0
expect_writes "flash userdata $root/images/test/rootfs.img
reboot"
done_case

new_case "execute: slotless name resolved with has-slot and current-slot" "product testprod
flash boot test/boot.img
reboot bootloader
"
run_confirmed testdev $'testdev\n'
expect_rc 0; expect_writes "flash boot $root/images/test/boot.img
reboot bootloader"
grep -q 'getvar partition-size:boot_a' "$st/calls.log" || problems+=("partition-size:boot_a not queried")
done_case

new_case "execute: Motorola pads partition-size to 16 hex digits" "product testprod
flash boot test/boot.img
reboot bootloader
"
setvar stock partition-size:boot_a 0x0000000002000000
run_confirmed testdev $'testdev\n'
expect_rc 0; expect_writes "flash boot $root/images/test/boot.img
reboot bootloader"
done_case

new_case "allow: cache from the fixed list passes the static checks" "allow cache"$'\n'"${TWO_STAGE//flash dtbo_a/flash cache}"
run testdev --no-device; expect_rc 0; expect_out "flash cache $root/images/test/dtbo.img"; done_case

new_case "parse: CRLF line ends, no final newline, allow + set_active" "$(printf 'allow set_active\r\nproduct testprod\r\nset_active a\r\nflash boot_a test/boot.img # c\r\nreboot')"
run_confirmed testdev $'testdev\n'
expect_rc 0; expect_writes "set_active a
flash boot_a $root/images/test/boot.img
reboot"
done_case

echo
echo "$pass passed, $fail failed ($( [[ $use_pty == 1 ]] && echo "codename typed through a pseudo-terminal" || echo "codename from PHONELAB_TEST_CONFIRM"))"

# --- the publishing guards (scripts/publish-guard.py, redact.sh, hooks) --------------------
suites=0
for t in "$here/fm-radio/test_cli.py" "$here/publish-guard/test_guard.py" "$here/redact/test_redact.py" "$here/links.sh" \
         "$here/river-thermal/test_battery_guard.py" "$here/river-thermal/test_monitor.py" \
         "$here/river-thermal/test_unplugged_run.py" "$here/river-gauge/test_compare.py" \
         "$here/river-gauge/test_rest_voltage.py" \
         "$here/river-charger/watchdog/test_watchdog.py" "$here/river-charger/watchdog-restore/test_restore.py" \
         "$here/river-charger/watchdog-bite/test_bite.py" "$here/river-charger/watchdog-bite/test_analyse.py" \
         "$here/river-charger/watchdog-cutoff/test_cutoff.py" "$here/river-charger/watchdog-cutoff/test_analyse.py" \
         "$here/river-charger/watchdog-cutoff/test_pc.py" "$here/river-charger/watchdog-cutoff/test_sitting.py" \
         "$here/river-lowbatt/test_lowbatt.py" "$here/river-lowbatt/test_broken.py" "$here/river-lowbatt-notice/test_phone.py" \
         "$here/river-x18-gauge/test_driver.py" "$here/river-x18-gauge/test_old_suites.py" "$here/river-x18-gauge/test_replay.py" \
         "$here/river-x18-gauge/test_install.py" "$here/river-x18-sleeppc/test_portlog.py" "$here/river-x18-sleeppc/test_sleeppc.py" "$here/river-x18-sleeppc/test_setup.py" "$here/river-awake/test_usb_awake.py" \
         "$here/river-upgrade/test_upgrade_check.py" "$here/river-laptop-rescue/test_rescue.py" \
         "$here/river-radio/test_output_restore.py" "$here/river-proximity/test_prox.py" \
         "$here/river-proximity/test_driver.py" "$here/river-vibration/test_driver.py" \
         "$here/river-vibration/test_vibration.py" "$here/river-rootfs-backup/test_backup.py" \
         "$here/river-charger/charge-reset/test_reset.py" "$here/river-charger/charge-reset/test_analyse.py" \
         "$here/river-charger/charge-reset/test_pc.py" \
         "$here/river-speaker/test_speaker.py" "$here/river-speaker/test_driver.py" \
         "$here/river-charger/charge-stops/test_limits.py" "$here/river-charger/charge-stops/test_phone.py" \
         "$here/river-charger/charge-stops/test_pc.py" \
         "$here/river-charge-controller/test_controller.py" "$here/river-charge-controller/test_process.py" \
         "$here/river-charge-controller/test_driver_pause.py" "$here/river-charge-controller/first-run/test_first_run.py" \
         "$here/river-charger/ceiling/test_pc.py" "$here/river-charger/ceiling/test_phone.py" \
         "$here/river-x18-ceiling/test_verdict.py" "$here/river-x18-ceiling/test_phone.py" "$here/river-x18-ceiling/test_pc.py" \
         "$here/river-apps/test_packages.py" "$here/river-apps/test_ring.py" "$here/river-apps/test_call_screen.py" "$here/river-apps/test_always.py" "$here/river-apps/test_install.py" "$here/river-call-audio/test_call_audio.py" \
         "$here/river-apps/test_fm_tuner.py" "$here/river-apps/test_radio_window.py" \
         "$here/river-apps/test_wifi_analyzer.py" "$here/river-apps/test_network_scout.py" \
         "$here/river-apps/test_level.py" "$here/river-apps/test_sound_level.py" \
         "$here/river-apps/test_pedometer.py" "$here/river-apps/test_walk_window.py" "$here/companion/test_companion.py" "$here/esp-debug/test_choice.py" "$here/river-camera/test_retry.py" "$here/river-doze/test_doze.py" "$here/river-off-charge/test_decide.py" "$here/river-off-charge/test_log.py"; do
  [[ -x $t ]] || continue
  "$t" && rc=0 || rc=$?
  # 77: skipped, because something it needs is not in the repository
  [[ $rc -eq 0 || $rc -eq 77 ]] || { suites=$((suites + 1)); echo "NOT PASSED ($rc): ${t#"$here"/}"; }
done
# Needs the local charger kernel tree, which is not part of the repository
deadman=$here/../build/river-charge5/linux
if [[ -d $deadman ]]; then
  python3 -B "$here/river-charger/hw-deadman/test_hw_deadman.py" "$deadman" || suites=$((suites + 1))
fi
echo "run.sh: $suites test files not passed, $fail cases of flash.sh failed"
[[ $fail -eq 0 && $suites -eq 0 ]]
