#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Back up a phone's small partitions with `fastboot fetch` (reads only).
#
# Usage: scripts/backup-modem.sh <codename> [--all | partition...]
#
#   --all (default when no partition is named): every partition the phone lists
#         except userdata, system*, vendor*, oem* (the big, replaceable ones).
#
# The phone must be in a fastboot that implements `fetch` (lk2nd does).
# Identity comes from devices/<codename>/private.md (the "Serial:" line, git-ignored) and
# flash.conf (the `product` / `expect` lines of the stage the phone is in).
#
# Each partition is read twice into separate new files, compared, and its size
# checked against partition-size. Output: backups/<codename>/<UTC>-fetch/ with
# SHA256SUMS. A folder is never reused; files end up read-only.
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
FASTBOOT="${FASTBOOT:-fastboot}"
die() { echo "ERROR: $*" >&2; exit 1; }

codename="${1:?usage: backup-modem.sh <codename> [--all | partition...]}"; shift
dev="$root/devices/$codename"
[[ -f $dev/device.md ]] || die "no $dev/device.md"
[[ -f $dev/private.md ]] || die "no $dev/private.md (git-ignored; holds the serial)"

serial=$(sed -n 's/^- Serial: `\([A-Za-z0-9]*\)`.*/\1/p' "$dev/private.md" | head -1)
[[ -n $serial ]] || die "no '- Serial: \`...\`' line in $dev/private.md"

fb() { timeout 30 "$FASTBOOT" -s "$serial" "$@"; }
# Read one variable: stderr, '(bootloader) ' prefix, 'name: value' or 'name:value'.
getvar() {
  local out line v=""
  out=$(fb getvar "$1" 2>&1) || true
  while IFS= read -r line; do
    line=${line%$'\r'}; line=${line#"(bootloader) "}
    [[ $line == FAILED* ]] && return 1
    if [[ $line == "$1:"* ]]; then
      v=${line#"$1:"}; v="${v#"${v%%[![:space:]]*}"}"; v="${v%"${v##*[![:space:]]}"}"
    fi
  done <<<"$out"
  [[ -n $v ]] || return 1
  printf '%s\n' "$v"
}
hex2dec() { [[ $1 =~ ^(0x)?([0-9a-fA-F]+)$ ]] || return 1; echo $((16#${BASH_REMATCH[2]})); }

# --- identity ---------------------------------------------------------------
n=$("$FASTBOOT" devices 2>/dev/null | grep -c . || true)
[[ $n == 1 ]] || die "expected exactly one fastboot device, found $n"
"$FASTBOOT" devices | grep -q "^$serial[[:space:]]" || die "the attached phone is not $codename (serial differs)"

conf="$dev/flash.conf"
product=$(getvar product) || die "phone gave no product"
if [[ -f $conf ]]; then
  # expectations of the stage whose product matches
  stage=$(awk -v p="$product" '$1=="product"{s=($2==p)} s && $1=="expect"{print $2, $3}' "$conf")
  [[ -n $stage || $product != lk2nd* ]] || die "flash.conf has no lk2nd stage with 'expect lk2nd:device' for product $product"
  while read -r var want; do
    [[ -z $var ]] && continue
    got=$(getvar "$var") || got=""
    [[ $got == "$want" ]] || die "$var is '$got', expected '$want'"
  done <<<"$stage"
fi
max=$(getvar max-fetch-size) || die "this fastboot does not offer fetch (no max-fetch-size)"
max=$(hex2dec "$max")

# --- what to read -------------------------------------------------------------
if [[ $# -eq 0 || $1 == --all ]]; then
  mapfile -t parts < <(fb getvar all 2>&1 | tr -d '\r' | sed -n 's/^\((bootloader) \)\{0,1\}partition-size:\([^:]*\):.*/\2/p' \
    | grep -vE '^(userdata|system(_[ab])?|vendor(_[ab])?|oem(_[ab])?)$' | sort -u)
else
  parts=("$@")
fi
[[ ${#parts[@]} -gt 0 ]] || die "no partitions to read"

# date only (docs/privacy-policy.md); a second backup on the same day gets -2, -3...
out="$root/backups/$codename/$(date -u +%Y-%m-%d)-fetch" n=1
mkdir -p "$(dirname "$out")"
while [[ -e $out ]]; do n=$((n + 1)); out="${out%-fetch*}-fetch-$n"; done
mkdir "$out" || die "$out already exists"
tmp="$out/.tmp"; mkdir "$tmp"
trap 'rm -f "$tmp"/* 2>/dev/null; rmdir "$tmp" 2>/dev/null || true' EXIT

echo "Phone: $codename ($product), reading ${#parts[@]} partitions into ${out#$root/}"
zeros=()
for p in "${parts[@]}"; do
  [[ $p =~ ^[A-Za-z0-9_]+$ ]] || die "odd partition name '$p'"
  size=$(getvar "partition-size:$p") || die "$p: no partition-size"
  size=$(hex2dec "$size") || die "$p: partition-size is not hex"
  (( size <= 4*1024*1024*1024 )) || die "$p: $size bytes is too big for fetch"
  for i in 1 2; do
    timeout 600 "$FASTBOOT" -s "$serial" fetch "$p" "$tmp/$p.$i" >/dev/null 2>"$tmp/err" \
      || { cat "$tmp/err" >&2; die "$p: fetch $i failed"; }
  done
  cmp -s "$tmp/$p.1" "$tmp/$p.2" || die "$p: the two reads differ"
  got=$(stat -c %s "$tmp/$p.1")
  [[ $got == "$size" ]] || die "$p: read $got bytes, partition is $size"
  mv -n "$tmp/$p.1" "$out/$p.img"; rm -f "$tmp/$p.2"
  chmod a-w "$out/$p.img"
  if cmp -s -n "$size" "$out/$p.img" /dev/zero; then zeros+=("$p"); fi
  printf '  ok %-14s %12d bytes\n' "$p" "$size"
done

(cd "$out" && sha256sum -- *.img > SHA256SUMS && chmod a-w SHA256SUMS)
echo
echo "Backed up ${#parts[@]} partitions to $out"
[[ ${#zeros[@]} -eq 0 ]] || echo "  all zeros (may be normal for unused partitions): ${zeros[*]}"
echo "Copy this folder to a second disk."
