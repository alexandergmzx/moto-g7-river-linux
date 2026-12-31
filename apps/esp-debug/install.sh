#!/bin/sh
# SPDX-License-Identifier: MIT
# On the phone, as its user, no root. In this folder: esp-debug, esp-gdb and the files that the guide says to fetch
# (docs/guides/esp32-debugging.md):
#   sh install.sh          puts them into ~/.local
#   sh install.sh remove   takes esp-debug, OpenOCD and the ROM's names away again; GDB stays
set -eu
cd "$(dirname "$0")"
share=$HOME/.local/share bin=$HOME/.local/bin
if [ "${1:-}" = remove ]; then
	rm -f "$bin/esp-debug" "$share/esp-gdb/esp32s3_rev0_rom.elf"
	[ ! -d "$share/openocd-esp32" ] || rm -r "$share/openocd-esp32"
	echo removed; exit 0
fi
f=openocd-esp32-linux-arm64-0.12.0-esp32-20260304.tar.gz
echo "7fbe82e36f8e34a7a3118045fd7888754afbfe4c60cfaee0ac70663fd5965f63  $f" | sha256sum -c -
mkdir -p "$bin" "$share/esp-gdb"
[ ! -d "$share/openocd-esp32" ] || rm -r "$share/openocd-esp32"
tar -xzf "$f" -C "$share"
"$share/openocd-esp32/bin/openocd" --version 2>&1 | head -n1 | grep -q esp32 || { echo "Espressif's OpenOCD does not start here (is gcompat installed?)" >&2; rm -r "$share/openocd-esp32"; exit 1; }
[ ! -r esp32s3_rev0_rom.elf ] || cp esp32s3_rev0_rom.elf "$share/esp-gdb/"
cp esp-gdb esp-debug "$bin/"; chmod 755 "$bin/esp-gdb" "$bin/esp-debug"
echo installed
