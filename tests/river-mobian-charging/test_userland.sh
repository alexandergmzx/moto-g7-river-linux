#!/bin/bash
# SPDX-License-Identifier: MIT
# The phone's files in Mobian's own root (Docker image of build/mobian, arm64 by emulation, no network, nothing kept): dash, GNU tools,
# Python 3.13 and systemd 257 as on the card. No systemd runs and no phone is contacted. About 1 min.
set -euo pipefail
top=$(cd "$(dirname "$0")/../.." && pwd)
t=$(mktemp -d "${TMPDIR:-/tmp}/mobc-userland.XXXXXX")       # left behind, small
cp "$top"/build/riverX15-charging/phone/* "$top"/devices/river/fixes/charge/*.service "$t/"; cp "$top/build/mobian-charging/phone/trial.sh" "$t/"
cp "$top/devices/river/fixes/charge/river-charge.py" "$t/river-charge"; cp "$top/devices/river/fixes/charge/river-charge-off.sh" "$t/river-charge-off"
cp "$top/build/riverX15-charge/off-x15/river_pmi632_off.ko" "$t/"; cp "$top/build/river-charge-own/off-x12/river_pmi632_off.ko" "$t/river_pmi632_off-x12.ko"
(cd "$t" && sha256sum -- * > SUMS)
# Two checks as Mobian's shell gets them, cut out of the kit itself: the text of the SU call that contains these words
mkdir "$t/kit"
cut_out() { python3 - "$top/build/mobian-charging/mobian-charging.sh" "$2" > "$t/kit/$1" <<'E'
import re, subprocess, sys
found = [q for q in re.findall(r'SU mobian ("(?:[^"\\]|\\.)*")', open(sys.argv[1]).read(), re.S) if sys.argv[2] in q]
assert len(found) == 1, found
subprocess.run(["bash", "-c", "printf '%s\\n' " + found[0]], check=True)
E
}
cut_out prepare "LABEL /"; cut_out ready panic_on_oops
timeout 110 docker run --rm --network none --tmpfs /tmp --platform linux/arm64 -v "$top/build/overnight/debian/qemu-aarch64-static:/usr/libexec/qemu-binfmt/aarch64-binfmt-P:ro" \
	-v "$t:/staged:ro" -v "$top/artifacts/river/riverX15:/art:ro" -v "$top/build/mobian-charging/out:/out:ro" -v "$top/build/mobian/overlay:/overlay:ro" river-mobian-apps:local bash -euc '
rel=7.1.3-riverX15-gdfd7223a42f1; ok() { echo "ok   $*"; }; no() { echo "FAIL $*"; exit 1; }
[ "$(readlink -f /bin/sh)" = /usr/bin/dash ]; ok "sh is dash, $(sha256sum --version | head -n 1), $(python3 --version), $(systemctl --version | head -n 1)"
# the modules, as "prepare" puts them
mkdir -p /usr/lib/modules/new; cd /usr/lib/modules; tar -C new -xf /art/modules-$rel.tar --no-same-owner --exclude="*/build"
cd new/$rel; sha256sum -c --status /out/modules.sha256; chmod -R u=rwX,go=rX .; cd ../..; mv new/$rel $rel; rmdir new; depmod $rel; cd $rel
grep -v "[.]bin$" /out/modules.sha256 | sha256sum -c --status; [ -z "$(find . -type l -o -perm /022)" ]
[ "$(modinfo -k $rel -F vermagic qcom_smbx | cut -d" " -f1)" = $rel ]; ok "modules: every file as recorded, also after depmod"
mkdir -p /etc/x; echo "blacklist qcom_smbx" > /etc/x/b.conf; a="of:NchargerT(null)Cqcom,pmi632-charger"
[ -n "$(modprobe -n -v -b -S $rel "$a")" ] && [ -z "$(modprobe -C /etc/x -n -v -b -S $rel "$a")" ]; ok "the block list keeps the driver from loading by itself, and without it it would load"
# place.sh: a made-up /proc and /sys, the rest real
f=/f; export RIVER_ROOT=$f SYSTEMCTL=/f/systemctl; mkdir -p $f/proc/sys/kernel $f/sys/module $f/sys/kernel/debug/regmap/0-02
printf "#!/bin/sh\necho \"\$*\" >> /f/calls\ncase \$1 in is-active) exit 3 ;; esac\n" > $f/systemctl; chmod 755 $f/systemctl
echo $rel > $f/proc/sys/kernel/osrelease
python3 -c "import sys; sys.stdout.write(\"\".join(\"%04x: 00\n\" % n for n in range(0x1700)))" > $f/sys/kernel/debug/regmap/0-02/registers
sh /staged/place.sh try | grep -qx "PLACED, switched off"; /f/run/river-charging-try/sbin/river-charging remove > /f/log 2>&1 || :
l=$(find /f/run /f/var -type f ! -name lock); [ -z "$l" ] || no "left after remove: $l"; ok "place.sh try, then remove: nothing left but empty folders"
rmdir /f/run/river-charging-try/sbin /f/run/river-charging-try/lib /f/run/river-charging-try; ok "and those are the two that mobian-charging.sh removes"
sh /staged/place.sh install | grep -qx "PLACED, switched off"
grep -q "enable river-charge-driver.service river-charge.service river-charge-sleep.service river-charge-check.service" /f/calls
cp -a /f/etc/systemd/system/. /etc/systemd/system/; cp -a /f/usr/local/. /usr/local/
cp -a --no-preserve=ownership /overlay/etc/systemd/system/. /etc/systemd/system/; cp /overlay/usr/local/sbin/* /usr/local/sbin/; chmod 755 /usr/local/sbin/*
r=$(systemd-analyze verify /etc/systemd/system/river-*.service 2>&1 | grep -i "river" || :); [ -z "$r" ] || no "$r"; ok "systemd 257 finds nothing in our units, beside those of Mobian"
SYSTEMD_OFFLINE=1 systemctl -q mask sleep.target suspend.target
# the two checks of the kit with the real tools. Made up: the name of the root file system, and /proc, /sys and /var under /f; the command line is that of the image
! sh /staged/kit/prepare || no "the check of prepare takes any root"
printf "#!/bin/sh\nx=\$(/usr/bin/findmnt \"\$@\") || exit\ncase \"\$*\" in *LABEL*) x=RIVERMOBIAN ;; esac\necho \"\$x\"\n" > /usr/local/sbin/findmnt; chmod 755 /usr/local/sbin/findmnt
sh /staged/kit/prepare || no "the check of prepare refuses a good card"; rm /usr/local/sbin/findmnt; hash -r
{ dd if=/out/river-mobian-X15.img bs=64 skip=1 count=8; dd if=/out/river-mobian-X15.img bs=32 skip=19 count=32; } 2> /dev/null | tr -d "\000" > $f/proc/cmdline; echo 1 > $f/proc/sys/kernel/panic_on_oops
sed "s# /\(proc\|sys\|var\)/# /f/\1/#g" /staged/kit/ready > /ready; export SYSTEMD_OFFLINE=1
sh /ready || no "the check before a test refuses a good start"
mkdir -p $f/var/lib/river-charge; : > $f/var/lib/river-charge/session; ! sh /ready || no "an unfinished charge is not noticed"; rm $f/var/lib/river-charge/session
sed -i "s/,qcom_smbx//" $f/proc/cmdline; ! sh /ready || no "a missing block list is not noticed"; unset SYSTEMD_OFFLINE; ok "the checks of prepare and of every test, as the kit sends them"
for d in /etc /run; do o=; [ $d = /etc ] || { o=--runtime; mkdir -p /run/systemd/system; cp /staged/river-charge-sleep.service /run/systemd/system/; rm /etc/systemd/system/river-charge-sleep.service; }
	SYSTEMD_OFFLINE=1 systemctl -q $o enable river-charge-sleep.service; done
SYSTEMD_OFFLINE=1 systemctl -q enable river-charge-driver.service river-charge.service river-charge-check.service; ok "the units can be enabled, the sleep unit also under the masked sleep.target"
systemd-analyze condition "ConditionKernelVersion=!$rel" > /dev/null 2>&1; ! systemd-analyze condition "ConditionKernelVersion=$rel" > /dev/null 2>&1
systemd-analyze condition "ConditionKernelVersion=$(uname -r)" > /dev/null 2>&1; ok "kernel conditions: a full name fits itself, not another"
python3 -m py_compile /usr/local/sbin/river-charge /usr/local/sbin/river-charge-guard
/usr/local/sbin/river-charge-driver settings | grep -c ": 00$" | grep -qx 12; dash -n /staged/trial.sh; ok "programs run or compile"
for c in systemd-inhibit systemd-run timeout insmod rmmod dmesg cmp journalctl upower mmcli findmnt; do command -v $c > /dev/null || no "$c is missing"; done; ok "every tool is there"
'
