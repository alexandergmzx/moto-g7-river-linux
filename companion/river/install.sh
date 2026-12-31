#!/bin/sh
# SPDX-License-Identifier: MIT
# On the phone, as root, in a folder with nerve.py, nerve.service, nerve-at-start.service and 70-river-nerve.rules:
#   sh install.sh USER         installs them for USER, who must be in the group dialout
#   sh install.sh USER remove  takes them away again; the logs stay
set -eu
u=$1; h=$(getent passwd "$u" | cut -d: -f6); [ -d "$h" ]
as() { systemctl --user -M "$u@" "$@" || true; }
if [ "${2:-}" = remove ]; then
	as stop nerve.service; as disable nerve-at-start.service
	rm -f "$h/.local/bin/nerve" "$h/.config/systemd/user/nerve.service" "$h/.config/systemd/user/nerve-at-start.service" /etc/udev/rules.d/70-river-nerve.rules
	udevadm control --reload; as daemon-reload
	echo removed; exit 0
fi
id -nG "$u" | grep -qw dialout || { echo "$u is not in the group dialout" >&2; exit 1; }
for d in .local .local/bin .config .config/systemd .config/systemd/user; do [ -d "$h/$d" ] || install -d -o "$u" -g "$u" "$h/$d"; done
install -o "$u" -g "$u" -m 755 nerve.py "$h/.local/bin/nerve"
install -o "$u" -g "$u" -m 644 nerve.service "$h/.config/systemd/user/nerve.service"
install -o "$u" -g "$u" -m 644 nerve-at-start.service "$h/.config/systemd/user/nerve-at-start.service"
install -m 644 70-river-nerve.rules /etc/udev/rules.d/70-river-nerve.rules
udevadm control --reload; as daemon-reload; as enable nerve-at-start.service
udevadm trigger --subsystem-match=tty --subsystem-match=usb --action=add
echo installed
