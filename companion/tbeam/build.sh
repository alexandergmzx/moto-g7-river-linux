#!/bin/bash
# SPDX-License-Identifier: MIT
# build.sh WHICH             builds into build/companion/fw-<which>
#   river: the phone's board. ground: listens to it. robot: balances, remote: its partner on the ground
# build.sh WHICH flash PORT  and writes it to the board. The first time, save the board's own
#                                   program before: esptool ... read_flash 0 ALL FILE
# Needs ESP-IDF 5.4.1 in the environment. robot and remote need 5.4.2 or later before anything moves:
# until then ESP-NOW has a hole that strangers can use (CVE-2025-52471). The other two do not use it.
set -euo pipefail
cd "$(dirname "$(realpath "$0")")"
case ${1:-} in
river) d=$PWD/sdkconfig.defaults ;;
ground) d="$PWD/sdkconfig.defaults;$PWD/ground.defaults" ;;
robot) d="$PWD/sdkconfig.defaults;$PWD/robot.defaults" ;;
remote) d="$PWD/sdkconfig.defaults;$PWD/ground.defaults;$PWD/remote.defaults" ;;
*) sed -n '3,7p' "$0"; exit 2 ;;
esac
b=$(realpath ../..)/build/companion/fw-$1; mkdir -p "$b"
# The defaults decide, not what an earlier build left behind
[[ ! -e $b/sdkconfig || ( $b/sdkconfig -nt sdkconfig.defaults && $b/sdkconfig -nt ground.defaults && $b/sdkconfig -nt robot.defaults && $b/sdkconfig -nt remote.defaults && $b/sdkconfig -nt main/Kconfig.projbuild ) ]] || mv "$b/sdkconfig" "$b/sdkconfig.old"
idf.py -B "$b" -DSDKCONFIG="$b/sdkconfig" -DSDKCONFIG_DEFAULTS="$d" build > "$b.log" 2>&1 || { grep -E 'error|Error' "$b.log" | cut -c1-300 | head; exit 1; }
grep -E 'binary size' "$b.log" | tail -1 || echo "nothing to rebuild"
[[ ${2:-} == flash ]] || exit 0
cd "$b"
# The end: a restart by the watchdog. After the plain one the board has been seen waiting for the next download
python -m esptool --chip esp32s3 -b 921600 -p "$3" --before usb_reset --after no_reset write_flash "@flash_args" | grep -E 'Wrote|verified|rror' || true
python -m esptool --chip esp32s3 -b 921600 -p "$3" --before no_reset --after watchdog_reset verify_flash "@flash_args" 2>&1 | grep -E 'digest|OK|FAILED|rror|ismatch'
