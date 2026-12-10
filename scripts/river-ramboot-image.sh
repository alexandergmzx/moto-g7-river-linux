#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Build an Android boot image that lk2nd can start from RAM (`fastboot boot`), for trying a
# self-built kernel on river without writing it to the phone. Desktop only: this script never
# talks to the phone. How to use the result: docs/guides/custom-kernel.md.
#
# The image is: Image.gz with the dtb appended, plus the phone's own initramfs with a second
# cpio archive appended that carries the new kernel's copies of the modules the initramfs
# loads (display, panel, USB gadget, ...). Without them the new kernel has no screen and no
# USB network, because the initramfs only holds modules for Nura's kernel.
#
# Usage: scripts/river-ramboot-image.sh --build <kernel O= dir> --modules <INSTALL_MOD_PATH dir>
#          --initramfs <copy of the phone's /boot/initramfs> --cmdline "<phone's /proc/cmdline>"
#          --out <dir> [--extra "mod1 mod2"] [--blacklist "mod1,mod2"] [--debug-shell]
#   --modules     result of `make modules_install INSTALL_MOD_STRIP=1 INSTALL_MOD_PATH=<dir>`
#   --extra       more modules to put in the initramfs (with their dependencies)
#   --blacklist   modules udev must not load by itself (modprobe.blacklist= on the cmdline)
#   --debug-shell stop in the initramfs shell before the root filesystem is touched
#                 (telnet 172.16.42.1); continue with pmos_continue_boot
set -euo pipefail
die() { echo "ERROR: $*" >&2; exit 1; }

build=; mods=; initramfs=; cmdline=; out=; extra=; blacklist=; debug=0
while [[ $# -gt 0 ]]; do
  case $1 in
    --build) build=$2; shift 2;;
    --modules) mods=$2; shift 2;;
    --initramfs) initramfs=$2; shift 2;;
    --cmdline) cmdline=$2; shift 2;;
    --out) out=$2; shift 2;;
    --extra) extra=$2; shift 2;;
    --blacklist) blacklist=$2; shift 2;;
    --debug-shell) debug=1; shift;;
    -h|--help) sed -n '3,20p' "$0" | sed 's/^# \{0,1\}//'; exit 0;;
    *) die "unknown option: $1";;
  esac
done
[[ -n $build && -n $mods && -n $initramfs && -n $cmdline && -n $out ]] || die "--build, --modules, --initramfs, --cmdline and --out are all required (see --help)"
for t in zstd cpio depmod python3 mkbootimg unpack_bootimg sha256sum; do
  command -v "$t" >/dev/null || die "missing tool: $t"
done

image="$build/arch/arm64/boot/Image.gz"
dtb="$build/arch/arm64/boot/dts/qcom/sdm632-motorola-river.dtb"
[[ -f $image ]] || die "no $image"
[[ -f $dtb ]] || die "no $dtb"
[[ -f $initramfs ]] || die "no $initramfs"
# The version comes from the installed modules and is checked against the string inside the
# kernel image. The build folder's kernel.release is not used: any later `make` (a dtb
# rebuild with an uncommitted change) rewrites it without rebuilding the image.
shopt -s nullglob; rels=("$mods"/lib/modules/*/modules.dep); shopt -u nullglob
[[ ${#rels[@]} -eq 1 ]] || die "expected exactly one kernel version under $mods/lib/modules, found ${#rels[@]} (run modules_install into an empty folder)"
moddir=$(dirname "${rels[0]}"); release=$(basename "$moddir")
# grep -c reads to the end; -q would close the pipe early and fail under pipefail.
zcat "$image" | grep -a -c -F "Linux version $release " >/dev/null || die "$image is not kernel $release (modules and image are from different builds)"
[[ $cmdline == *pmos_root_uuid=* ]] || die "the cmdline has no pmos_root_uuid=: pass the phone's /proc/cmdline"

mkdir -p "$out"
work=$(mktemp -d "$out/.work.XXXXXX"); trap 'rm -rf "$work"' EXIT

# What the phone's initramfs contains. Only its first archive is listed, which is the one
# Nura built. Its layout decides where the new modules must go: on a merged-/usr initramfs
# `lib` is a symlink, and an archive carrying a real `lib/` directory would replace that
# symlink while unpacking (init/initramfs.c clean_path) and leave init without its libraries.
zstd -dc "$initramfs" | cpio -t --quiet 2>/dev/null > "$work/list" || true
[[ -s $work/list ]] || die "could not list $initramfs (expected a zstd-compressed cpio)"
if grep -q '^usr/lib/modules/' "$work/list"; then prefix=usr/lib/modules
elif grep -q '^lib/modules/' "$work/list"; then prefix=lib/modules
else die "no modules directory found in $initramfs"; fi
grep -E '\.ko(\.[a-z]+)?$' "$work/list" | sed -E 's|.*/||; s|\.ko.*$||' | sort -u > "$work/want"
# shellcheck disable=SC2086
printf '%s\n' $extra >> "$work/want"
[[ $(wc -l < "$work/want") -gt 0 ]] || die "the phone's initramfs holds no modules?"

# Copy the wanted modules and everything they depend on, as modules.dep lists it.
addon="$work/addon"; dest="$addon/$prefix/$release"; mkdir -p "$dest"
python3 -I - "$moddir" "$work/want" "$dest" <<'EOF'
import os, shutil, sys
moddir, wantfile, dest = sys.argv[1:]
dep = {}
for line in open(os.path.join(moddir, "modules.dep")):
    key, _, rest = line.partition(":")
    dep[key] = rest.split()
norm = lambda n: n.replace("-", "_")
byname = {norm(os.path.basename(k).split(".ko")[0]): k for k in dep}
want = [norm(w.strip()) for w in open(wantfile) if w.strip()]
missing = sorted({w for w in want if w not in byname})
selected = set()
for w in want:
    if w in byname:
        selected.add(byname[w]); selected.update(dep[byname[w]])
for path in sorted(selected):
    os.makedirs(os.path.join(dest, os.path.dirname(path)), exist_ok=True)
    shutil.copy2(os.path.join(moddir, path), os.path.join(dest, path))
print(f"modules: {len(selected)} copied for {len(set(want))} names")
if missing:
    # Modules of Nura's kernel that this build has built in or does not have.
    print("not in this build (built in, renamed or disabled): " + " ".join(missing))
EOF
cp "$moddir"/modules.order "$moddir"/modules.builtin "$moddir"/modules.builtin.modinfo "$dest/"
depmod -b "$addon/${prefix%lib/modules}" "$release"

# The debug shell starts `telnetd`; Nura's initramfs ships it only inside busybox-extras.
if [[ $debug -eq 1 ]] && grep -q '^usr/bin/busybox-extras$' "$work/list" && ! grep -q '^usr/bin/telnetd$' "$work/list"; then
  mkdir -p "$addon/usr/bin"; ln -s busybox-extras "$addon/usr/bin/telnetd"
fi

find "$addon" -type d -exec chmod 755 {} +
find "$addon" -type f -exec chmod 644 {} +
(cd "$addon" && find . -mindepth 1 | LC_ALL=C sort | cpio -o -H newc -R 0:0 --quiet) | zstd -19 -q -o "$out/initramfs-addon.cpio.zst" -f
# A second zstd archive needs no padding; an uncompressed one would need 4-byte alignment.
cat "$initramfs" "$out/initramfs-addon.cpio.zst" > "$out/initramfs-ramboot"

# lk2nd finds the device tree only when it follows the gzip stream directly; it ignores the
# header's load addresses, reads only the first 511 bytes of the cmdline and wants header v0.
cat "$image" "$dtb" > "$work/Image.gz-dtb"
full="$cmdline panic=10"
[[ $debug -eq 1 ]] && full="$full pmos.debug-shell"
[[ -n $blacklist ]] && full="$full modprobe.blacklist=$blacklist"
[[ ${#full} -lt 512 ]] || die "cmdline is ${#full} bytes; lk2nd reads at most 511"

# Ubuntu's mkbootimg imports a `gki` module its package does not ship. It is only used for
# signing GKI images, so an empty stand-in is enough for header version 0.
pp=
if ! python3 -c 'import gki.generate_gki_certificate' 2>/dev/null; then
  mkdir -p "$work/stub/gki"; : > "$work/stub/gki/__init__.py"
  printf 'def generate_gki_certificate(*a, **k):\n    raise SystemExit("gki signing is not available")\n' > "$work/stub/gki/generate_gki_certificate.py"
  pp="$work/stub"
fi
img="$out/ramboot-$release.img"
PYTHONPATH="$pp${PYTHONPATH:+:$PYTHONPATH}" python3 "$(command -v mkbootimg)" --header_version 0 \
  --kernel "$work/Image.gz-dtb" --ramdisk "$out/initramfs-ramboot" --pagesize 2048 \
  --base 0x80000000 --kernel_offset 0x00008000 --ramdisk_offset 0x01000000 \
  --second_offset 0x00f00000 --tags_offset 0x00000100 --cmdline "$full" -o "$img"

# Check what was written, not what was meant.
unpack_bootimg --boot_img "$img" --out "$work/unpacked" > "$work/unpack.txt"
cmp -s "$work/unpacked/kernel" "$work/Image.gz-dtb" || die "kernel in the image differs from the input"
cmp -s "$work/unpacked/ramdisk" "$out/initramfs-ramboot" || die "ramdisk in the image differs from the input"
grep -q 'boot image header version: 0' "$work/unpack.txt" || die "header version is not 0"
python3 -I - "$img" <<'EOF' || die "header check failed"
import struct, sys
h = open(sys.argv[1], "rb").read(48)
page, dt_size = struct.unpack("<I", h[36:40])[0], struct.unpack("<I", h[40:44])[0]
sys.exit(0 if h[:8] == b"ANDROID!" and page == 2048 and dt_size == 0 else 1)
EOF

echo "kernel  $release"
echo "cmdline $full"
echo "image   $img"
sha256sum "$img" "$out/initramfs-addon.cpio.zst" | sed 's/^/sha256  /'
