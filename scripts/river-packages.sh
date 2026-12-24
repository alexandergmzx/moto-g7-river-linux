#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Install the Alpine packages of river's everyday apps over SSH, and nothing else.
# Guide: docs/guides/phone-apps.md
#
# Usage: scripts/river-packages.sh check|prepare|simulate|install|remove
#
#   check     reads only: is the phone free, on the daily kernel, and is a fresh backup there?
#   prepare   apk update, hold the kernel package at its version, keep a copy of the boot menu
#   simulate  what would apk do? Exit 3 if it is anything but new packages from the expected list
#   install   check, simulate, install, then compare /etc/apk/world and run the upgrade check
#   remove    simulate, then remove the packages of the list; stops if anything else would go
#
# The lists are devices/river/apps/packages.list (names) and packages.expected (with dependencies).
# It never upgrades: no "apk upgrade", no "apk add -u". Any other verb than Installing is a stop.
# Exit: 0 done, 1 error, 2 usage, 3 stopped before (or, if it says so, after) a change.
#
# Environment: SSH (default "ssh") lets a test substitute a fake. SUDO_PIN_FILE (default
# ~/.config/nura-river/sudo-pin) holds the phone's sudo password; it goes to sudo on stdin.
set -euo pipefail
export LC_ALL=C
umask 077
cd "$(dirname "$(realpath "$0")")/.."
HOLD=linux-postmarketos-qcom-msm8953=7.1.3-r2     # the same version as in river-apply-fixes.sh
MENU=/boot/extlinux/extlinux.conf
lists=devices/river/apps
out=build/river-apps/packages

die() { echo "ERROR: $*" >&2; exit 1; }
[[ $# == 1 ]] || { sed -n '3,20s/^# \{0,1\}//p' "$0" >&2; exit 2; }
case $1 in check|prepare|simulate|install|remove) ;; *) sed -n '3,20s/^# \{0,1\}//p' "$0" >&2; exit 2 ;; esac

names() { grep -v '^#' "$1" | sort; }
mapfile -t want < <(names "$lists/packages.list")
(( ${#want[@]} )) || die "$lists/packages.list is empty"
for n in "${want[@]}"; do [[ $n =~ ^[a-z0-9][a-z0-9+_.-]*$ ]] || die "odd package name '$n'"; done

mkdir -p "$out"
. scripts/river-phone-lib.sh      # may the phone be used? Stops here if not

# --- reading apk ----------------------------------------------------------------------------------
# "(3/36) Installing foo (1.2-r0)" -> "Installing foo". apk 3 first counts its downloads in the same way,
# "(3/36) Downloading foo-1.2-r0", also in a simulation: those lines change nothing
plain() { grep -vE '^\( *[0-9]+/[0-9]+\) Downloading [^ ]+$' "$1" || true; }
actions() { plain "$1" | sed -nE 's/^\( *[0-9]+\/[0-9]+\) ([A-Za-z]+) ([^ ]+).*/\1 \2/p'; }
only() { # FILE VERB ALLOWED-LIST: every action has that verb and a name on the list
  local bad
  ! grep -qE '^(ERROR|WARNING)' "$1" || halt "apk complains: $(grep -m1 -E '^(ERROR|WARNING)' "$1")"
  bad=$(actions "$1" | grep -v "^$2 " | head -n5 | xargs) || true
  [[ -z $bad ]] || halt "apk would do more than '$2': $bad"
  bad=$(comm -23 <(actions "$1" | cut -d' ' -f2 | sort) <(names "$3") | xargs)
  [[ -z $bad ]] || halt "not on the expected list: $bad"
  # A line with a count that the pattern above cannot read must not pass unseen
  [[ $(plain "$1" | grep -cE '^\( *[0-9]+/' || true) == "$(actions "$1" | grep -c . || true)" ]] || halt "apk printed a line this script cannot read ($1)"
  grep -qE '^OK: ' "$1" || halt "apk did not end with OK ($1)"
}
apk_run() { # LOG ARGUMENTS
  local log=$1; shift
  as_root "apk $*" >"$log" 2>&1 || { tail -n5 "$log" >&2; halt "apk failed: apk $*"; }
}
held() { phone "grep -qx '$HOLD' /etc/apk/world"; }
simulate() {
  held || halt "the kernel package is not held: $0 prepare"
  apk_run "$out/simulate.txt" add --simulate "${want[@]}"
  only "$out/simulate.txt" Installing "$lists/packages.expected"
  echo "simulation: $(actions "$out/simulate.txt" | grep -c . || true) new packages, nothing upgraded or removed"
}

case $1 in
check)
  backup; battery
  held && echo "kernel package: held" || echo "kernel package: NOT held ($0 prepare)" ;;
prepare)
  backup; battery
  apk_run "$out/update.txt" update
  if ! held; then
    apk_run "$out/hold-simulate.txt" add --simulate "'$HOLD'"
    [[ -z $(actions "$out/hold-simulate.txt") ]] || halt "holding the kernel would change packages: $(actions "$out/hold-simulate.txt" | head -n3 | xargs)"
    apk_run "$out/hold.txt" add "'$HOLD'"
    held || die "the hold is not in /etc/apk/world"
  fi
  upgrade_check || halt "the upgrade check says STOP"
  # The checked menu is $DAILY's. An existing copy stays, but it must be the same file
  as_root "set -e; [ -e $MENU.$DAILY ] || { cp -p $MENU $MENU.$DAILY; sync; }; cmp $MENU $MENU.$DAILY" ||
    halt "$MENU.$DAILY differs from the menu in use"
  echo "prepared: kernel held, menu kept as $MENU.$DAILY" ;;
simulate) simulate ;;
install)
  backup; battery
  upgrade_check >"$out/upgrade-before.txt" || { cat "$out/upgrade-before.txt"; halt "the upgrade check says STOP; nothing was installed"; }
  simulate
  phone 'cat /etc/apk/world' | sort >"$out/world.before"
  apk_run "$out/install.txt" add "${want[@]}"
  phone 'cat /etc/apk/world' | sort >"$out/world.after"
  only "$out/install.txt" Installing "$lists/packages.expected"
  sort -u "$out/world.before" <(printf '%s\n' "${want[@]}") | cmp -s - "$out/world.after" ||
    halt "AFTER the install: /etc/apk/world has other changes; compare $out/world.before and world.after"
  upgrade_check || halt "AFTER the install: the upgrade check says STOP. Do not reboot the phone; see docs/guides/upgrading-river.md, step 6"
  echo "installed: $(actions "$out/install.txt" | grep -c . || true) packages" ;;
remove)
  battery
  apk_run "$out/remove-simulate.txt" del --simulate "${want[@]}"
  only "$out/remove-simulate.txt" Purging "$lists/packages.expected"
  apk_run "$out/remove.txt" del "${want[@]}"
  only "$out/remove.txt" Purging "$lists/packages.expected"
  upgrade_check || halt "AFTER the removal: the upgrade check says STOP. Do not reboot the phone"
  echo "removed: $(actions "$out/remove.txt" | grep -c . || true) packages" ;;
esac
