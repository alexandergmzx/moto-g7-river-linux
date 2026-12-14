#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Build a river test kernel from a worktree of src/linux-msm8953 and make its RAM boot image.
# Desktop only: never talks to the phone. See docs/guides/custom-kernel.md, sections 4 and 5.
#
# Usage: scripts/river-build-test-kernel.sh <worktree> <localversion> <out-dir> \
#          [--blacklist mod1,mod2] [--extra "mod ..."] [--cmdline-extra "a=b ..."] \
#          [-- <scripts/config args, e.g. -m VIDEO_S5K5E9>]
# Produces in <out-dir>: build/ (O= dir), modstage/ (stripped modules), img/ (boot image),
# modules-<release>.tar (root-owned, for /usr/lib/modules on the phone), build.log.
# The boot image always has qcom_stats blacklisted; --blacklist adds to that, so a new driver
# loads only by name. Nothing is copied to artifacts/: do that after the review.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
die() { echo "ERROR: $*" >&2; exit 1; }

[[ $# -ge 3 ]] || die "usage: $0 <worktree> <localversion> <out-dir> [options] [-- config args]"
src=$(cd "$1" && pwd); lv=$2; out=$3; shift 3
blacklist=qcom_stats
extra="qcom_qg qcom-spmi-adc5 nvmem_qcom-spmi-sdam himax_hx83112b leds-qcom-flash qcom-pon reboot-mode rtc-pm8xxx"
cmdextra=; cfgargs=()
while [[ $# -gt 0 ]]; do
  case $1 in
    --blacklist) blacklist+=",$2"; shift 2 ;;
    --extra) extra+=" $2"; shift 2 ;;
    --cmdline-extra) cmdextra=" $2"; shift 2 ;;
    --) shift; cfgargs=("$@"); break ;;
    *) die "unknown option: $1" ;;
  esac
done
[[ $lv == -river* ]] || die "localversion should look like -riverNN"

base_config=$root/src/config-7.1.3-msm8953
initramfs=$root/artifacts/river/nura/initramfs-v26.12-7.1.3-msm8953
for f in "$base_config" "$initramfs"; do [[ -f $f ]] || die "missing $f"; done
want=$(grep " river/nura/initramfs-v26.12-7.1.3-msm8953$" "$root/artifacts/SHA256SUMS" | cut -d' ' -f1)
[[ $(sha256sum "$initramfs" | cut -d' ' -f1) == "$want" ]] || die "$initramfs does not match artifacts/SHA256SUMS"
git -C "$src" diff --quiet HEAD || die "$src has uncommitted changes (the release would get -dirty)"

# The phone's own command line (pmos_*_uuid select its root filesystem). The UUIDs identify
# this phone's partitions, so they live in the git-ignored devices/river/local.conf.
conf=$root/devices/river/local.conf
[[ -f $conf ]] || die "missing $conf (copy devices/river/local.conf.example and fill it in)"
# shellcheck source=/dev/null
. "$conf"
[[ ${PMOS_BOOT_UUID:-} =~ ^[0-9a-f-]{36}$ && ${PMOS_ROOT_UUID:-} =~ ^[0-9a-f-]{36}$ ]] || die "$conf: PMOS_BOOT_UUID/PMOS_ROOT_UUID missing"
cmdline="quiet splash plymouth.ignore-serial-consoles plymouth.prefer-fbcon loglevel=2 pmos_boot_uuid=$PMOS_BOOT_UUID pmos_root_uuid=$PMOS_ROOT_UUID pmos_rootfsopts=defaults$cmdextra"

# /usr/bin first: this desktop has ST's ld.lld earlier in PATH. Neutral builder name in the
# kernel version string.
export PATH=/usr/bin:$PATH KBUILD_BUILD_USER=builder KBUILD_BUILD_HOST=host
B=$out/build; M=$out/modstage
mkdir -p "$B" "$M"
cp "$base_config" "$B/.config"
"$src/scripts/config" --file "$B/.config" -m BATTERY_QCOM_QG -m LEDS_QCOM_FLASH "${cfgargs[@]}" \
  -e LOCALVERSION_AUTO --set-str LOCALVERSION "$lv"
make -C "$src" ARCH=arm64 LLVM=1 O="$B" olddefconfig > "$out/build.log" 2>&1
make -C "$src" ARCH=arm64 LLVM=1 O="$B" -j"$(nproc)" Image.gz dtbs modules >> "$out/build.log" 2>&1
make -C "$src" ARCH=arm64 LLVM=1 O="$B" INSTALL_MOD_PATH="$M" INSTALL_MOD_STRIP=1 modules_install >> "$out/build.log" 2>&1
echo "warnings:"; grep -E "warning:|error:" "$out/build.log" | sed 's|.*/linux[^/]*/||' | sort -u || true

shopt -s nullglob; rels=("$M"/lib/modules/*); shopt -u nullglob
[[ ${#rels[@]} -eq 1 ]] || die "expected one release under $M/lib/modules (use a fresh out-dir)"
rel=$(basename "${rels[0]}")
[[ $rel != *-dirty ]] || die "release $rel is dirty"
tar -C "$M/lib/modules" --exclude="$rel/build" --owner=0 --group=0 -cf "$out/modules-$rel.tar" "$rel"

"$root/scripts/river-ramboot-image.sh" --build "$B" --modules "$M" --initramfs "$initramfs" \
  --cmdline "$cmdline" --out "$out/img" --extra "$extra" --blacklist "$blacklist"
echo "release $rel"
sha256sum "$out/modules-$rel.tar"
