#!/bin/bash
# SPDX-License-Identifier: MIT
# Host tests of the riverX17b sound session (build/riverX17-sound, not in Git): run.sh [driver|phone|measure|shell|gates|whole|flows|flows2|faults|faults2|runs|homes|signals]...
# Each suite runs in its own user, mount, process and network namespace: no network, no USB devices, no sound, and the
# real ssh, fastboot, sudo and sound tools cannot be opened. Work happens in a memory file system. Lowest priority, at most seven suites side by side:
# with more, the shortened waiting times of the made-up phone are missed.
cd "$(dirname "$0")/../.." || exit 2
[[ -e build/riverX17-sound/run.sh && -e build/riverX17-sound/out/accept ]] || { echo "SKIPPED: no kit here"; exit 0; }
rc=0 pids=()
trap 'kill -KILL "${pids[@]}" 2> /dev/null; exit 1' INT TERM HUP     # the namespaces, with everything in them, end too (unshare ignores TERM)
collect() { local p; for p in "${pids[@]}"; do wait "$p" || rc=1; done; pids=(); }
[[ $# -gt 0 ]] || set -- driver measure shell whole flows flows2 gates phone homes faults faults2 runs signals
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
    mount -t tmpfs -o size=2g,mode=755 work /mnt || exit 3
    unset DBUS_SESSION_BUS_ADDRESS XDG_RUNTIME_DIR SSH_AUTH_SOCK PULSE_SERVER DISPLAY WAYLAND_DISPLAY
    export TMPDIR=/mnt
    if [[ $1 == driver || $1 == phone || $1 == measure ]]; then exec python3 -I -B "tests/river-x17-sound/test_$1.py"; fi
    exec python3 -I -B tests/river-x17-sound/test_kit.py /mnt "$1"' _ "$s" &
  pids+=($!)
  (( ${#pids[@]} < 7 )) || collect
done
collect
exit $rc
