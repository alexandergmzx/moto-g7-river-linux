#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Shared helpers for the phone-lab scripts. Source it; do not run it.
#
#   PHONELAB_ROOT  repository root (default: the folder above scripts/). Tests point it at a
#                  temporary copy; devices/ and images/ are looked up under it.
#   IMAGES_DIR     images folder (default: $PHONELAB_ROOT/images).
#   FASTBOOT       fastboot binary (default: fastboot). Tests point it at tests/fake-fastboot.
#
# Every fastboot read goes through fb_read (timeout, serial pinned). Writes are not here:
# flash.sh runs them itself, one by one, after its checks.

LIB_REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PHONELAB_ROOT="${PHONELAB_ROOT:-$LIB_REPO}"
IMAGES_DIR="${IMAGES_DIR:-$PHONELAB_ROOT/images}"
FASTBOOT="${FASTBOOT:-fastboot}"
READ_TIMEOUT=30

die()  { echo "ERROR: $*" >&2; exit 1; }
warn() { echo "WARNING: $*" >&2; }

# Serials of the attached fastboot devices, one per line (first field of `fastboot devices`).
# A line such as "????????  no permissions" still counts as a device.
fb_serials() {
  local out line
  out=$(timeout 10 "$FASTBOOT" devices 2>/dev/null) || true
  while IFS= read -r line; do
    line=${line%$'\r'}
    [[ -n ${line//[[:space:]]/} ]] || continue
    read -r line _ <<<"$line"
    printf '%s\n' "$line"
  done <<<"$out"
}

# Prints the serial of the only attached device; fails (with a message) on 0 or 2+ devices.
one_device() {
  local -a s
  mapfile -t s < <(fb_serials)
  if [[ ${#s[@]} -ne 1 ]]; then
    echo "expected exactly one fastboot device, found ${#s[@]}" >&2
    return 1
  fi
  printf '%s\n' "${s[0]}"
}

# fb_read <serial> <args...>: a read-only fastboot call with a timeout.
fb_read() {
  local serial=$1; shift
  timeout "$READ_TIMEOUT" "$FASTBOOT" -s "$serial" "$@"
}

# getvar <serial> <var>: prints the value, or returns 1 when the phone gives no answer.
# Rule: capture stderr+stdout, strip CR and "(bootloader) ", take lines starting with
# "<var>:", trim. A FAILED line or an empty value means no answer.
getvar() {
  local serial=$1 var=$2 out line v=""
  out=$(fb_read "$serial" getvar "$var" 2>&1) || true
  while IFS= read -r line; do
    line=${line//$'\r'/}
    line=${line#"(bootloader) "}
    [[ $line == FAILED* || $line == *" FAILED "* ]] && return 1
    if [[ $line == "$var:"* ]]; then
      v=${line#"$var:"}
      v="${v#"${v%%[![:space:]]*}"}"
      v="${v%"${v##*[![:space:]]}"}"
    fi
  done <<<"$out"
  [[ -n $v ]] || return 1
  printf '%s\n' "$v"
}

# to_bytes <value>: "0x1F80000" -> decimal. Only 0x-prefixed hex with at most 15 digits is
# accepted: bare digits are ambiguous (the fastboot client reads them as decimal), and 15 hex
# digits cannot overflow bash's signed 64-bit arithmetic.
to_bytes() {
  # Motorola's fastboot pads to 16 hex digits (0x0000000000800000): leading zeros are
  # allowed; at most 15 significant digits keep the value inside bash's 64-bit range.
  [[ $1 =~ ^0[xX]0*([0-9a-fA-F]{1,15})$ ]] || return 1
  echo $((16#${BASH_REMATCH[1]}))
}

# strip_comment <text>: cut at the first '#' that starts the text or follows whitespace,
# then trim trailing whitespace.
strip_comment() {
  local s=$1 i
  for ((i = 0; i < ${#s}; i++)); do
    if [[ ${s:i:1} == "#" ]] && { ((i == 0)) || [[ ${s:i-1:1} == [[:space:]] ]]; }; then
      s=${s:0:i}; break
    fi
  done
  printf '%s' "${s%"${s##*[![:space:]]}"}"
}

# conf_read <file>: parse a flash.conf into three arrays, one entry per non-empty line:
#   CONF_NO[i]    line number
#   CONF_WORD[i]  the directive
#   CONF_REST[i]  the rest of the line: raw for pause/manual, comment-stripped otherwise
# The file is never sourced. '#' starts a comment at line start or after whitespace.
# CRLF and a missing final newline are fine.
conf_read() {
  local file=$1 line word rest n=0
  CONF_NO=(); CONF_WORD=(); CONF_REST=()
  while IFS= read -r line || [[ -n $line ]]; do
    n=$((n + 1))
    line=${line%$'\r'}
    # leading whitespace off
    line="${line#"${line%%[![:space:]]*}"}"
    [[ -z $line || $line == \#* ]] && continue
    word=${line%%[[:space:]]*}
    rest=${line:${#word}}
    rest="${rest#"${rest%%[![:space:]]*}"}"
    if [[ $word != pause && $word != manual ]]; then
      rest=$(strip_comment "$rest")
    fi
    CONF_NO+=("$n"); CONF_WORD+=("$word"); CONF_REST+=("$rest")
  done <"$file"
}
