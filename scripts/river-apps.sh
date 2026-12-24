#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Install the adapted apps on river over SSH. Guide: docs/guides/phone-apps.md
#
# Usage: scripts/river-apps.sh install|remove|status APP
#
#   radio   the FM radio (apps/thirdparty/robwatts-fm-radio) and the socket that loads its driver
#
# An app lives in the user's ~/.local/share; only the driver socket and its helper need root. Every
# installed file is listed with its sum on the phone, in ~/.local/share/river-apps/APP.sums and
# /usr/local/share/river-apps/APP.sums. remove deletes those files and nothing else, and leaves a file
# that was changed in the meantime. Exit: 0 done, 1 error or a file differs, 2 usage, 3 stopped before a change.
set -euo pipefail
export LC_ALL=C
umask 077
cd "$(dirname "$(realpath "$0")")/.."
die() { echo "ERROR: $*" >&2; exit 1; }
usage() { sed -n '3,14s/^# \{0,1\}//p' "$0" >&2; exit 2; }
[[ $# == 2 ]] || usage
case $1 in install|remove|status) ;; *) usage ;; esac
app=$2

t=$(mktemp -d); trap 'rm -r "$t"' EXIT
user=$t/user root=$t/root
put() { install -Dm"$1" "$2" "$3"; }     # MODE SOURCE TARGET
case $app in
radio)
  src=apps/thirdparty/robwatts-fm-radio id=local.river.FmRadio dir=.local/share/river-apps/radio
  put 755 $src/sirius-fm "$user/$dir/sirius-fm"
  for f in fm_tuner.py LICENSE ORIGIN.md; do put 644 $src/$f "$user/$dir/$f"; done
  for f in fm-radio river-radio-audio.sh river-radio-post.sh; do put 755 scripts/$f "$user/$dir/$f"; done
  put 644 $src/$id.svg "$user/.local/share/icons/hicolor/scalable/apps/$id.svg"
  put 644 $src/$id.desktop "$user/.local/share/applications/$id.desktop"
  put 755 apps/river-fm-driver/river-fm-driver "$root/usr/local/libexec/river-fm-driver"
  for f in river-fm-driver.socket river-fm-driver@.service; do
    put 644 apps/river-fm-driver/$f "$root/etc/systemd/system/$f"
  done
  after_install='systemctl daemon-reload && systemctl enable --now river-fm-driver.socket'
  before_remove='systemctl disable --now river-fm-driver.socket' ;;
*) usage ;;
esac

. scripts/river-phone-lib.sh      # may the phone be used? Stops here if not

home=$(phone 'echo "$HOME"')
[[ $home =~ ^/home/[a-z0-9_-]+$ ]] || die "odd home folder '$home'"
sed -i "s#@APPDIR@#$home/.local/share/river-apps/$app#" "$user"/.local/share/applications/*.desktop
usums=$home/.local/share/river-apps/$app.sums rsums=/usr/local/share/river-apps/$app.sums
sums() { (cd "$1" && find . -type f -printf '%P\0' | sort -z | xargs -0 sha256sum); }

# Sends a tree and the script that puts it in place: each file is written beside its target, then renamed
send() { # TREE BASE SUMS as_user|as_root
  local tree=$1 base=$2 list=$3 stage
  sums "$tree" >"$tree.sums"
  stage=$(phone 'mktemp -d /tmp/river-apps.XXXXXX')
  [[ $stage == /tmp/river-apps.?????? ]] || die "odd folder '$stage'"
  tar -C "$tree" --owner=0 --group=0 -cf - . | "$SSH" "${opts[@]}" "$host" "tar -C $stage -xf -" || die "copying failed"
  "$SSH" "${opts[@]}" "$host" "cat >$stage.sums" <"$tree.sums" || die "copying failed"
  # the list goes first: after a stop in the middle, remove still knows every file
  local script="set -e; umask 022; cd $stage; sha256sum -c $stage.sums >/dev/null; mkdir -p ${list%/*}; cp $stage.sums $list
    find . -type f | while read -r f; do f=\${f#./}; mkdir -p \"$base/\${f%/*}\"
      cp \"\$f\" \"$base/\$f.new\"; [ -x \"\$f\" ] && m=755 || m=644; chmod \$m \"$base/\$f.new\"; mv -f \"$base/\$f.new\" \"$base/\$f\"; done
    cd $base/; sha256sum -c $list >/dev/null; sync"
  if [[ $4 == as_root ]]; then as_root "$script"; else phone "$script"; fi || die "installing in $base failed; remove, or install again"
  phone "rm -r $stage $stage.sums"
}
check_script() { # BASE SUMS
  echo "if [ -r $2 ]; then cd $1/ && sha256sum -c $2 2>/dev/null; else echo 'not installed: $1'; exit 1; fi"
}
remove_script() { # BASE SUMS
  echo "[ -r $2 ] || { echo 'nothing in $1'; exit 0; }
    cd $1/; rc=0
    while read -r sum f; do [ -e \"\$f\" ] || continue
      if echo \"\$sum  \$f\" | sha256sum -c >/dev/null 2>&1; then rm \"\$f\"; else echo \"kept, it was changed: $1/\$f\"; rc=1; fi
    done < $2
    rm $2; rmdir $1/$3 ${2%/*} 2>/dev/null; exit \$rc"
}

case $1 in
status)
  rc=0
  phone "$(check_script "$home" "$usums")" || rc=1
  [[ ! -d $root ]] || phone "$(check_script "" "$rsums")" || rc=1
  exit $rc ;;
install)
  battery
  if [[ -d $root ]]; then send "$root" "" "$rsums" as_root; as_root "$after_install" || die "starting it failed: $0 remove $app"; fi
  send "$user" "$home" "$usums" as_user
  phone 'gtk-update-icon-cache -qtf "$HOME/.local/share/icons/hicolor" 2>/dev/null; true'
  echo "installed: $app" ;;
remove)
  battery
  rc=0
  phone "$(remove_script "$home" "$usums" "$dir")" || rc=1
  if [[ -d $root ]]; then
    as_root "$before_remove" 2>/dev/null || true
    as_root "$(remove_script "" "$rsums" usr/local/share/river-apps)" || rc=1
    as_root 'systemctl daemon-reload'
  fi
  (( rc == 0 )) || die "something was left, see above"
  echo "removed: $app" ;;
esac
