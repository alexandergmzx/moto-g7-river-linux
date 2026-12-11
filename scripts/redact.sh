#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Strip identifiers from a log on stdin: the values in devices/*/private.md, the serial on
# the kernel command line, the build user and host in a kernel version line, 15-digit IMEIs,
# ICCIDs, Mexican IMSIs (MCC 334), MAC addresses and Mexican phone numbers.
# Usage: ssh phone dmesg | scripts/redact.sh > devices/river/logs/<date>-dmesg.txt
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
args=(-E -e 's/androidboot\.serialno=[^ ]*/androidboot.serialno=REDACTED/g'
      -e 's/(Linux version [^ ]+ )\([^)@ ]+@[^) ]+\)/\1(builder@host)/'
      -e 's/(^|[^0-9])(35[0-9]{13})([^0-9]|$)/\1REDACTED-IMEI\3/g'
      -e 's/(^|[^0-9])(89[0-9]{17,18})([^0-9]|$)/\1REDACTED-ICCID\3/g'
      -e 's/(^|[^0-9])(334[0-9]{12})([^0-9]|$)/\1REDACTED-IMSI\3/g'
      -e 's/(^|[^0-9A-Fa-f:])(([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2})([^0-9A-Fa-f:]|$)/\1REDACTED-MAC\4/g'
      -e 's/(\+?52)?[0-9]{10}([^0-9]|$)/REDACTED-NUMBER\2/g')
for f in "$root"/devices/*/private.md; do
  [[ -f $f ]] || continue
  while IFS= read -r id; do
    esc=$(printf '%s' "$id" | sed -E 's/[][\.*^$/|+?(){}]/\\&/g')
    args+=(-e "s/$esc/REDACTED/g")
  done < <(awk '/^## /{s=($0=="## Identifiers")} s' "$f" | grep -oE '`[^`]+`' | tr -d '`')
done
sed "${args[@]}"
