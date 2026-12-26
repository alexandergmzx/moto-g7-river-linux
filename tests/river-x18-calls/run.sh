#!/bin/bash
# SPDX-License-Identifier: MIT
# Host tests of the riverX18 start kit (build/riverX18, not in Git): run.sh [check|quiet|shell|gates|runs|stays|homes|signals|installed]...
# Each suite runs in its own user, mount, process and network namespace: no network, no USB devices, no sound, and the
# real ssh, fastboot, sudo and sound tools cannot be opened. Work happens in a memory file system. Lowest priority, the suites side by side.
cd "$(dirname "$0")/../.." || exit 2
[[ -e build/riverX18/run.sh && -e build/riverX18/out/accept ]] || { echo "SKIPPED: no kit here"; exit 0; }
rc=0 pids=()
trap 'kill -KILL "${pids[@]}" 2> /dev/null; exit 1' INT TERM HUP     # the namespaces, with everything in them, end too (unshare ignores TERM)
[[ $# -gt 0 ]] || set -- check quiet supply shell gates runs stays homes signals installed
for s in "$@"; do
  nice -n 19 unshare --user --map-root-user --mount --net --ipc --pid --fork --kill-child --mount-proc bash -c '
    for t in ssh scp sftp rsync adb fastboot sudo su reboot systemd-run systemctl systemd-inhibit \
      paplay aplay arecord pw-play pw-cat pacat pactl ffplay mpv spd-say espeak espeak-ng speaker-test canberra-gtk-play; do
      for d in /usr/bin /usr/sbin; do
        p=$(realpath -e "$d/$t" 2> /dev/null) || continue
        [[ $p == */busybox ]] || mount --bind /dev/null "$p" || exit 3
      done
    done
    for d in /run /dev/bus/usb /dev/snd; do [[ ! -d $d ]] || mount -t tmpfs -o size=1m none "$d" || exit 3; done
    mount -t tmpfs -o size=1g,mode=755 work /mnt || exit 3
    unset DBUS_SESSION_BUS_ADDRESS XDG_RUNTIME_DIR SSH_AUTH_SOCK PULSE_SERVER DISPLAY WAYLAND_DISPLAY
    export TMPDIR=/mnt
    if [[ $1 == check ]]; then exec python3 -I -B tests/river-x18-calls/test_check.py /mnt; fi
    if [[ $1 == quiet ]]; then exec python3 -I -B tests/river-x18-calls/test_quiet.py /mnt; fi
    if [[ $1 == supply ]]; then exec python3 -I -B tests/river-x18-calls/test_supply.py /mnt; fi
    exec python3 -I -B tests/river-x18-calls/test_kit.py /mnt "$1"' _ "$s" &
  pids+=($!)
done
for p in "${pids[@]}"; do wait "$p" || rc=1; done
exit $rc
