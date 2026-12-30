#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Install the adapted apps on river over SSH. Guide: docs/guides/phone-apps.md
#
# Usage: scripts/river-apps.sh install|remove|status APP
#        scripts/river-apps.sh tree APP FOLDER HOME
#
#   radio      the FM radio (apps/thirdparty/robwatts-fm-radio) and the socket that loads its driver
#   wifi       WiFi Analyzer (apps/thirdparty/wifi-analyzer)
#   scout      the devices on this Wi-Fi, ping, traceroute and more (apps/thirdparty/network-scout)
#   level      the spirit level (apps/thirdparty/sensor-suite-level) and a faster accelerometer rate
#   sound      the sound level meter (apps/thirdparty/decibelpocket)
#   pedometer  walk mode (apps/pace-beads-bridge) and Pace Beads, built with its build-pace-beads
#   calls      no app: the outputs, the speaker button and the mute button of phone calls (apps/river-call-audio)
#   whatsapp   WhatsApp Web with calls, in a Firefox profile of its own (apps/river-whatsapp)
#   video      no app: lets Clapper find its picture modules, turns the freezing hardware decoder off and
#              lets both players draw with the graphics chip (devices/river/fixes/video)
#
# An app lives in the user's ~/.local/share; only the FM driver's helper and the sensor rate need root. Every
# installed file is listed with its sum on the phone, in ~/.local/share/river-apps/APP.sums and
# /usr/local/share/river-apps/APP.sums. remove deletes those files and nothing else, and leaves a file
# that was changed in the meantime. An open app is not removed. What an app saved stays (see the guide).
#
# tree uses no phone: it puts the same files in FOLDER/user and FOLDER/root, for a system image in which the user's
# home folder is HOME. PACE_BEADS names another folder with a built Pace Beads.
# Exit: 0 done, 1 error or a file differs, 2 usage, 3 stopped before a change.
set -euo pipefail
export LC_ALL=C
umask 077
from=$PWD
cd "$(dirname "$(realpath "$0")")/.."
die() { echo "ERROR: $*" >&2; exit 1; }
usage() { sed -n '3,/^set /s/^# \{0,1\}//p' "$0" >&2; exit 2; }
case ${1:-}:$# in install:2|remove:2|status:2) ;;
tree:4) folder=$(cd "$from" && realpath "$3"); [[ -d $folder && $4 =~ ^/home/[a-z0-9_-]+$ ]] || usage ;;
*) usage ;; esac
app=$2

t=$(mktemp -d); trap 'rm -r "$t"' EXIT
user=$t/user root=$t/root
put() { install -Dm"$1" "$2" "$3"; }     # MODE SOURCE TARGET
launcher() { # the icon and the desktop file of $id from FOLDER
  put 644 "$1/$id.svg" "$user/.local/share/icons/hicolor/scalable/apps/$id.svg"
  put 644 "$1/$id.desktop" "$user/.local/share/applications/$id.desktop"
}
after_install="" before_remove="" after_remove=""   # as root
stop_first="" disable_first="" reload_user="" more_folders="" inner_folders=""        # as the user
end_after="" ends_itself=""                         # a program to end after installing; one that this script may end
link="" link_to="" root_folders=""                  # a link that root makes; folders to remove if empty
accel='for d in /sys/bus/iio/devices/iio:device*; do [ "$(cat "$d/name")" != lsm6dsm_accel ] || echo 12.5 >"$d/sampling_frequency"; done'
udev='udevadm control --reload && udevadm trigger --action=change --subsystem-match=iio'
case $app in
radio)
  src=apps/thirdparty/robwatts-fm-radio id=local.river.FmRadio dir=.local/share/river-apps/radio
  put 755 $src/sirius-fm "$user/$dir/sirius-fm"
  for f in fm_tuner.py LICENSE ORIGIN.md; do put 644 $src/$f "$user/$dir/$f"; done
  for f in fm-radio river-radio-audio.sh river-radio-post.sh; do put 755 scripts/$f "$user/$dir/$f"; done
  launcher $src
  put 755 apps/river-fm-driver/river-fm-driver "$root/usr/local/libexec/river-fm-driver"
  for f in river-fm-driver.socket river-fm-driver@.service; do
    put 644 apps/river-fm-driver/$f "$root/etc/systemd/system/$f"
  done
  after_install='systemctl daemon-reload && systemctl enable --now river-fm-driver.socket'
  before_remove='systemctl disable --now river-fm-driver.socket'
  after_remove='systemctl daemon-reload' ;;
wifi)
  src=apps/thirdparty/wifi-analyzer id=local.river.WifiAnalyzer dir=.local/share/river-apps/wifi
  put 755 $src/app.py "$user/$dir/app.py"
  for f in accessibility.py export_helper.py copyright LICENSE ORIGIN.md; do put 644 $src/$f "$user/$dir/$f"; done
  put 644 LICENSES/GPL-3.0-or-later.txt "$user/$dir/GPL-3.0.txt"
  launcher $src ;;
scout)
  src=apps/thirdparty/network-scout id=local.river.NetworkScout dir=.local/share/river-apps/scout
  put 755 $src/network-scout "$user/$dir/network-scout"
  for f in LICENSE ORIGIN.md; do put 644 $src/$f "$user/$dir/$f"; done
  launcher $src ;;
level)
  src=apps/thirdparty/sensor-suite-level id=local.river.SpiritLevel dir=.local/share/river-apps/level
  put 755 $src/spirit_level.py "$user/$dir/spirit_level.py"
  for f in iio_accel.py widgets.py i18n.py app_config.py LICENSE ORIGIN.md; do put 644 $src/$f "$user/$dir/$f"; done
  launcher $src
  put 644 $src/62-river-accel-rate.rules "$root/etc/udev/rules.d/62-river-accel-rate.rules"
  after_install=$udev after_remove="$accel; $udev" ;;    # the pedometer's rule, if installed, sets its rate again
sound)
  src=apps/thirdparty/decibelpocket id=local.river.SoundMeter dir=.local/share/river-apps/sound
  put 755 $src/sound-meter "$user/$dir/sound-meter"
  for f in microphone.py meter.py dsp.py LICENSE ORIGIN.md; do put 644 $src/$f "$user/$dir/$f"; done
  launcher $src ;;
pedometer)
  src=apps/pace-beads-bridge pace=${PACE_BEADS:-build/river-apps/pace-beads/out} dir=.local/share/river-apps/pedometer
  share=$user/.local/share pid=io.github.x_vlad_x.PaceBeads
  [[ -x $pace/pace-beads ]] || die "build Pace Beads first: $src/build-pace-beads build/river-apps/pace-beads"
  for f in river-walk-bridge walk-mode; do put 755 $src/$f "$user/$dir/$f"; done
  for f in step_detector.py LICENSE ORIGIN.md; do put 644 $src/$f "$user/$dir/$f"; done
  for f in pace-beads pace-beads-recorder; do put 755 $pace/$f "$user/$dir/$f"; done
  put 644 $pace/LICENSE.pace-beads "$user/$dir/LICENSE.pace-beads"
  put 644 $src/river-walk-bridge.service "$share/systemd/user/river-walk-bridge.service"
  put 644 $pace/pace-beads-recorder.service "$share/systemd/user/pace-beads-recorder.service"
  put 644 $src/pace-beads-recorder-river.conf "$share/systemd/user/pace-beads-recorder.service.d/river.conf"
  put 644 $src/com.nokia.SensorService.service "$share/dbus-1/services/com.nokia.SensorService.service"
  put 644 $pace/$pid.Recorder.service "$share/dbus-1/services/$pid.Recorder.service"
  put 644 $pace/$pid-symbolic.svg "$share/icons/hicolor/symbolic/apps/$pid-symbolic.svg"
  id=$pid; launcher $pace
  id=local.river.WalkMode; launcher $src
  put 644 $src/63-river-accel-walk.rules "$root/etc/udev/rules.d/63-river-accel-walk.rules"
  after_install=$udev after_remove="$accel; $udev"
  stop_first='pace-beads-recorder.service river-walk-bridge.service' reload_user=1
  more_folders=.local/share/systemd/user/pace-beads-recorder.service.d ;;
calls)      # its D-Bus file comes before callaudiod's in /usr/share; both start on demand
  src=apps/river-call-audio dir=.local/share/river-apps/calls
  put 755 $src/river-call-audio "$user/$dir/river-call-audio"
  put 644 $src/org.mobian_project.CallAudio.service "$user/.local/share/dbus-1/services/org.mobian_project.CallAudio.service"
  reload_user=1 end_after='callaudiod' ends_itself=1 ;;
whatsapp)
  src=apps/river-whatsapp id=local.river.WhatsApp dir=.local/share/river-apps/whatsapp
  inner_folders=$dir/phone-view
  put 755 $src/whatsapp "$user/$dir/whatsapp"
  put 755 $src/ring "$user/$dir/ring"
  put 755 $src/always "$user/$dir/always"        # off until it is switched on by its icon
  put 644 $src/river-whatsapp.service "$user/.local/share/systemd/user/river-whatsapp.service"
  reload_user=1 disable_first=river-whatsapp.service
  for f in user.js permissions; do put 644 $src/$f "$user/$dir/$f"; done
  put 644 $src/userChrome.css "$user/$dir/userChrome.css"
  put 755 $src/call-screen "$user/$dir/call-screen"      # the call as a phone call; Firefox starts it by the file below
  put 644 $src/local.river.whatsapp_call.json "$user/.mozilla/native-messaging-hosts/local.river.whatsapp_call.json"
  more_folders=".mozilla/native-messaging-hosts .mozilla"
  for f in manifest.json view.css view.js zoom.js call.js link.js; do    # the add-on "phone view": one pane at a time
    put 644 $src/phone-view/$f "$user/$dir/phone-view/$f"
  done
  put 644 $src/local.river.WhatsAppAlways.desktop "$user/.local/share/applications/local.river.WhatsAppAlways.desktop"
  launcher $src ;;
video)
  # musl does not search GStreamer's folder, where Clapper's modules expect to find this library
  link=/usr/local/lib/libgstclapper.so link_to=/usr/lib/gstreamer-1.0/libgstclapper.so
  put 644 devices/river/fixes/video/50-river-video.conf "$root/usr/local/lib/environment.d/50-river-video.conf"
  for f in com.github.rafostar.Clapper org.gnome.Showtime; do    # before the packages' own in /usr/share
    put 644 devices/river/fixes/video/$f.service "$root/usr/local/share/dbus-1/services/$f.service"
  done
  reload_user=1
  after_install="[ ! -e $link ] || [ -L $link ] || exit 1; ln -sfn $link_to $link"
  before_remove="[ \"\$(readlink $link)\" != $link_to ] || rm $link"
  root_folders="usr/local/lib/environment.d usr/local/share/dbus-1/services usr/local/share/dbus-1" ;;
*) usage ;;
esac

fill_home() { [[ ! -d $user ]] || { grep -rlZ '@APPDIR@' "$user" || true; } | xargs -0r sed -i "s#@APPDIR@#$1/$dir#g"; }
if [[ $1 == tree ]]; then
  fill_home "$4"
  for f in user root; do [[ ! -d $t/$f ]] || { mkdir -p "$folder/$f"; cp -r "$t/$f/." "$folder/$f/"; }; done
  exit
fi

. scripts/river-phone-lib.sh      # may the phone be used? Stops here if not

home=$(phone 'echo "$HOME"')
[[ $home =~ ^/home/[a-z0-9_-]+$ ]] || die "odd home folder '$home'"
fill_home "$home"
usums=$home/.local/share/river-apps/$app.sums rsums=/usr/local/share/river-apps/$app.sums
sums() { (cd "$1" && find . -type f -printf '%P\0' | sort -z | xargs -0 sha256sum); }

# Sends a tree and the script that puts it in place: each file is written beside its target, checked there and
# then renamed. The stage belongs to the user, so root trusts only the sum of the list, which comes with the script.
send() { # TREE BASE SUMS as_user|as_root
  local tree=$1 base=$2 list=$3 stage want script
  sums "$tree" >"$tree.sums"
  stage=$(phone 'mktemp -d /tmp/river-apps.XXXXXX')
  [[ $stage == /tmp/river-apps.?????? ]] || die "odd folder '$stage'"
  tar -C "$tree" --owner=0 --group=0 -cf - . | "$SSH" "${opts[@]}" "$host" "tar -C $stage -xf -" || die "copying failed"
  "$SSH" "${opts[@]}" "$host" "cat >$stage.sums" <"$tree.sums" || die "copying failed"
  # the list goes first: after a stop in the middle, remove still knows every file
  want=$(sha256sum <"$tree.sums")
  script="set -e; umask 022; cd $stage; mkdir -p ${list%/*}; cp $stage.sums $list.new
    [ \"\$(sha256sum <$list.new)\" = \"$want\" ] || { rm $list.new; echo 'the list of files changed on the way' >&2; exit 1; }
    mv -f $list.new $list
    while read -r sum f; do mkdir -p \"$base/\${f%/*}\"; cp \"\$f\" \"$base/\$f.new\"
      echo \"\$sum  $base/\$f.new\" | sha256sum -c >/dev/null || { rm \"$base/\$f.new\"; exit 1; }
      [ -x \"\$f\" ] && m=755 || m=644; chmod \$m \"$base/\$f.new\"; mv -f \"$base/\$f.new\" \"$base/\$f\"; done <$list
    sync"
  if [[ $4 == as_root ]]; then as_root "$script"; else phone "$script"; fi || die "installing in $base failed; remove, or install again"
  phone "rm -r $stage $stage.sums"
}
check_script() { # BASE SUMS
  echo "if [ -r $2 ]; then cd $1/ && sha256sum -c $2 2>/dev/null; else echo 'not installed: $1'; exit 1; fi"
}
remove_script() { # BASE SUMS FOLDERS (removed if empty)
  echo "[ -r $2 ] || { echo 'nothing in $1'; exit 0; }
    cd $1/; rc=0
    while read -r sum f; do [ -e \"\$f\" ] || continue
      if echo \"\$sum  \$f\" | sha256sum -c >/dev/null 2>&1; then rm \"\$f\"; else echo \"kept, it was changed: $1/\$f\"; rc=1; fi
    done < $2
    rm $2; for d in $3; do rmdir \"$1/\$d\" 2>/dev/null; done; rmdir ${2%/*} 2>/dev/null; exit \$rc"
}
# [.]: so that the command does not find itself
end_own="pkill -f '[.]local/share/river-apps/$app/'; sleep 1; true"
user_bus='export XDG_RUNTIME_DIR=/run/user/$(id -u); export DBUS_SESSION_BUS_ADDRESS=unix:path=$XDG_RUNTIME_DIR/bus'
tell_user_services() { # new or removed units and D-Bus files
  [[ -z $reload_user ]] || phone "$user_bus; systemctl --user daemon-reload
    gdbus call --session --dest org.freedesktop.DBus --object-path /org/freedesktop/DBus --method org.freedesktop.DBus.ReloadConfig >/dev/null"
}

case $1 in
status)
  rc=0
  [[ ! -d $user ]] || phone "$(check_script "$home" "$usums")" || rc=1
  [[ ! -d $root ]] || phone "$(check_script "" "$rsums")" || rc=1
  [[ -z $link ]] || phone "[ \"\$(readlink $link)\" = $link_to ] && echo '$link: OK' || { echo '$link: FAILED'; exit 1; }" || rc=1
  exit $rc ;;
install)
  battery
  if [[ -d $root ]]; then send "$root" "" "$rsums" as_root; as_root "$after_install" || die "starting it failed: $0 remove $app"; fi
  [[ ! -d $user ]] || send "$user" "$home" "$usums" as_user
  tell_user_services || die "the user's services were not told: $0 remove $app"
  [[ -z $end_after ]] || phone "pkill -x $end_after; true"
  [[ -z $ends_itself ]] || phone "$end_own"        # an older copy; the new one starts on demand
  phone 'gtk-update-icon-cache -qtf "$HOME/.local/share/icons/hicolor" 2>/dev/null; true'
  echo "installed: $app" ;;
remove)
  battery
  [[ -z $disable_first ]] || phone "$user_bus; systemctl --user disable --now $disable_first 2>/dev/null; true"
  [[ -z $stop_first ]] || phone "$user_bus; systemctl --user stop $stop_first 2>/dev/null; true"
  [[ -z $ends_itself ]] || phone "$end_own"
  # [.]: so that the command does not find itself
  running=$(phone "$user_bus; pgrep -f '[.]local/share/river-(apps/$app/|$app )' >/dev/null && echo open
    [ $app != radio ] || ! systemctl --user is-active -q river-fm-audio.service || echo playing; echo asked") || halt "the phone did not answer"
  [[ $running == asked ]] || halt "close the app on the phone first"
  rc=0
  [[ ! -d $user ]] || phone "$(remove_script "$home" "$usums" "$inner_folders $dir $more_folders")" || rc=1
  if [[ -d $root ]]; then
    [[ -z $before_remove ]] || as_root "$before_remove" 2>/dev/null || true
    as_root "$(remove_script "" "$rsums" "usr/local/share/river-apps $root_folders")" || rc=1
    [[ -z $after_remove ]] || as_root "$after_remove" || rc=1
  fi
  tell_user_services || rc=1
  (( rc == 0 )) || die "something was left, see above"
  echo "removed: $app" ;;
esac
