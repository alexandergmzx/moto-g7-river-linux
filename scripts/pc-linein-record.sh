#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Record the phone's headphone output through this PC's line-in, after checking the setup.
# The cable runs from the phone's 3.5 mm jack to the PC's rear blue Line In jack (Realtek
# ALCS1200A); the input level must sit at its unity point (the source's Base Volume), or
# levels measured on recordings mean nothing. Desktop only: never talks to the phone.
#
# Usage: scripts/pc-linein-record.sh <seconds> <out.wav>
#        scripts/pc-linein-record.sh --check        (setup check only)
# Analyse recordings with scripts/wavcheck.py.
set -euo pipefail
SRC=${LINEIN_SOURCE:-alsa_input.pci-0000_09_00.4.analog-stereo}
die() { echo "ERROR: $*" >&2; exit 1; }

info=$(pactl list sources 2>/dev/null | awk -v s="$SRC" '
  /^Source #/ { f = 0 } $0 ~ "Name: " s "$" { f = 1 } f')
[[ -n $info ]] || die "source $SRC not found (is PipeWire running?)"
grep -q 'Active Port: analog-input-linein' <<<"$info" || die "active port is not Line In"
grep -q 'analog-input-linein: .*, available)' <<<"$info" || die "nothing plugged into Line In"
grep -q 'Mute: no' <<<"$info" || die "Line In is muted"
base=$(grep -oP 'Base Volume: \K[0-9]+' <<<"$info")
vols=$(grep -m1 -P '^\s*Volume:' <<<"$info" | grep -oP '\d+(?= /)' | sort -u)
[[ $vols == "$base" ]] || die "input volume ($vols) is not the unity point ($base): pactl set-source-volume $SRC $base"
echo "line-in ok: port Line In, plugged, unmuted, unity level ($base)"

[[ ${1:-} == --check ]] && exit 0
[[ $# -eq 2 ]] || die "usage: $0 <seconds> <out.wav> | --check"
secs=$1 out=$2
[[ $secs =~ ^[0-9]+$ && $secs -ge 1 && $secs -le 600 ]] || die "seconds must be 1..600"
timeout "$secs" parecord -d "$SRC" --rate=48000 --channels=2 --format=s16le \
  --file-format=wav "$out" || [[ $? -eq 124 ]]
[[ -s $out ]] || die "no recording written"
echo "recorded $out"
