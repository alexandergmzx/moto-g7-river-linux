#!/bin/bash
# SPDX-License-Identifier: MIT
# Host tests of the riverX18 install kit (build/riverX18-daily, not in Git): run.sh [files|check|phone|drivers]...
# Each suite runs in its own user, mount, process and network namespace: no network, no USB devices, no sound, and the
# real ssh, fastboot, sudo and sound tools cannot be opened. Work happens in a memory file system. Lowest priority, one process.
cd "$(dirname "$0")/../.." || exit 2
[[ -e build/riverX18-daily/files && -e build/riverX18/out ]] || { echo "SKIPPED: no kit here"; exit 0; }
rc=0 child=''
trap '[[ -z $child ]] || kill -KILL "$child" 2> /dev/null; exit 1' INT TERM HUP     # the namespace, with everything in it, ends too (unshare ignores TERM)
[[ $# -gt 0 ]] || set -- files check phone drivers
for s in "$@"; do
  began=$SECONDS
  nice -n 19 unshare --user --map-root-user --mount --net --ipc --pid --fork --kill-child --mount-proc bash -c '
    for t in ssh scp sftp rsync adb fastboot sudo su reboot systemd-run systemctl systemd-inhibit \
      paplay aplay arecord pw-play pw-cat pacat pactl ffplay mpv spd-say espeak espeak-ng speaker-test canberra-gtk-play; do
      for d in /usr/bin /usr/sbin; do
        p=$(realpath -e "$d/$t" 2> /dev/null) || continue
        [[ $p == */busybox ]] || mount --bind /dev/null "$p" || exit 3
      done
    done
    for d in /run /dev/bus/usb /dev/snd; do [[ ! -d $d ]] || mount -t tmpfs -o size=1m none "$d" || exit 3; done
    mount -t tmpfs -o size=3g,mode=755 work /mnt || exit 3
    unset DBUS_SESSION_BUS_ADDRESS XDG_RUNTIME_DIR SSH_AUTH_SOCK PULSE_SERVER DISPLAY WAYLAND_DISPLAY
    export TMPDIR=/mnt
    case $1 in gates|install|left_behind|damaged|signals) exec python3 -I -B tests/river-x18-daily/test_drivers.py /mnt "$1" ;; esac
    exec python3 -I -B "tests/river-x18-daily/test_$1.py" /mnt' _ "$s" &
  child=$!
  wait "$child" || rc=1
  child=
  echo "$s: $((SECONDS - began)) s"
done
exit $rc
