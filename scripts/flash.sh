#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Flash a phone from devices/<codename>/flash.conf, refusing anything unsafe.
#
# Usage:
#   scripts/flash.sh <codename>              check only: static checks, then (if one phone is
#                                            attached) read-only identity checks and the exact
#                                            commands. Writes nothing.
#   scripts/flash.sh <codename> --no-device  static checks only; never calls fastboot.
#   scripts/flash.sh <codename> --execute    the checks, then the commands, after you type the
#                                            codename. Needs a terminal.
#
# The flash.conf grammar is in devices/_template/flash.conf. The file is parsed, never sourced.
#
# Refuses (and writes nothing) when: a line is not understood; a step names a protected
# partition (built-in list below, which no flash.conf can override) or one off the allowlist;
# an 'allow' line names a partition outside the fixed ALLOWABLE list;
# an image is missing, outside images/, not listed exactly once in images/SHA256SUMS, or
# its SHA-256 differs; set_active is used without "allow set_active"; an lk2nd stage has no
# "expect lk2nd:device"; the attached phone does not answer the stage's product and expects;
# a partition is smaller than its image or its size is unknown; there is not exactly one
# phone; the phone's serial changes during the run.
#
# Before every flash, set_active and reboot the phone is checked again. After a reboot that
# leads to another stage, the script waits (at most 180 s) for the same serial to leave and
# come back, then checks the next stage. It stops at the first failure.
#
# Every executed or refused write is appended to devices/<codename>/flash.log (time, plan
# SHA-256, step, command, result). The serial is never logged or printed; commands show
# "-s <serial>", which the script fills with the one phone it verified.
#
# Environment (see scripts/lib.sh): PHONELAB_ROOT, IMAGES_DIR, FASTBOOT. Tests only:
# PHONELAB_TEST_CONFIRM, PHONELAB_POLL_INTERVAL, PHONELAB_REBOOT_TIMEOUT (tests/run.sh).
set -euo pipefail
# Byte semantics: in a UTF-8 locale [A-Za-z] in the name checks also matches letters such as 'ä'.
export LC_ALL=C
# shellcheck source=scripts/lib.sh
. "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

usage() { echo "usage: $0 <codename> [--execute | --no-device]" >&2; exit 2; }

# --- built-in rules ------------------------------------------------------------------------
# Matched against the lower-cased name with _a/_b removed. A flash.conf cannot change these.
PROTECTED=('persist*' modemst1 modemst2 fsg fsc 'abl*' 'xbl*' 'tz*' 'modem*' 'aboot*' 'sbl1*'
           'rpm*' 'hyp*' 'devcfg*' 'keymaster*' 'cmnlib*' prov dsp hw 'utags*' cid devinfo frp sp
           partition bootloader radio
           'aop*' 'qupfw*' 'uefi*' 'imagefv*' 'cpucp*' 'shrm*' storsec ddr 'vbmeta*' featenabler
           ocdt secdata 'mdtp*' 'lksecapp*' splash logo misc metadata
           '*bak*' '*backup*')
DEFAULT_ALLOWED=(boot dtbo vendor_boot recovery userdata system)
# `allow <partition>` accepts only these (plus the defaults, e.g. boot in an lk2nd stage).
# Anything else is refused even if it is not on the protected list.
ALLOWABLE=(cache super system_ext product vendor vendor_dlkm odm)
LK2ND_ALLOWED=(userdata system)     # in a stage whose product starts with "lk2nd"
MAX_REBOOT_WAIT=180

base_name() { local p=${1,,}; p=${p%_a}; p=${p%_b}; printf '%s' "$p"; }
is_protected() {
  local b pat; b=$(base_name "$1")
  for pat in "${PROTECTED[@]}"; do
    # shellcheck disable=SC2053  # glob match on purpose
    [[ $b == $pat ]] && return 0
  done
  return 1
}
in_list() { local x=$1 y; shift; for y in "$@"; do [[ $x == "$y" ]] && return 0; done; return 1; }

# --- arguments -----------------------------------------------------------------------------
[[ $# -ge 1 && $# -le 2 ]] || usage
codename=$1
mode=check
case ${2:-} in
  "") ;;
  --execute) mode=execute ;;
  --no-device) mode=static ;;
  *) usage ;;
esac
[[ $codename =~ ^[a-z0-9][a-z0-9_-]*$ ]] || die "bad codename '$codename'"
dev="$PHONELAB_ROOT/devices/$codename"
conf="$dev/flash.conf"
log="$dev/flash.log"
[[ -f $conf ]] || die "no $conf (copy devices/_template/flash.conf)"
plan_sha=$(sha256sum "$conf" | cut -d' ' -f1)

# --- parse ---------------------------------------------------------------------------------
S_PRODUCT=() S_EXPECT=() S_ENDED=()        # per stage; S_EXPECT holds "var value" lines
T_STAGE=() T_KIND=() T_A=() T_B=() T_LINE=() # per step: flash/set_active/reboot/pause
MANUAL=() ALLOW=()
allow_set_active=0
errors=()
err() { errors+=("flash.conf line $1: $2"); }

conf_read "$conf"
cur=-1
for i in "${!CONF_WORD[@]}"; do
  n=${CONF_NO[i]} word=${CONF_WORD[i]} rest=${CONF_REST[i]}
  args=()
  [[ $word == pause || $word == manual ]] || read -ra args <<<"$rest"
  open=0
  if (( cur >= 0 )) && [[ ${S_ENDED[cur]} == 0 ]]; then open=1; fi
  case $word in
    product|expect|flash|set_active|reboot|pause|manual|allow|backup) ;;
    *) err "$n" "unknown directive '$word'"; continue ;;
  esac
  if [[ $word =~ ^(expect|flash|set_active|reboot|pause)$ && $open == 0 ]]; then
    err "$n" "'$word' outside a stage: put a 'product' line first (a 'reboot' ends a stage)"
    continue
  fi
  case $word in
    product)
      if [[ ${#args[@]} -ne 1 || ! ${args[0]} =~ ^[A-Za-z0-9._-]+$ ]]; then
        err "$n" "usage: product <name>"; continue
      fi
      S_PRODUCT+=("${args[0]}"); S_EXPECT+=(""); S_ENDED+=(0); cur=$((${#S_PRODUCT[@]} - 1)) ;;
    expect)
      if [[ ${#args[@]} -ne 2 || ! ${args[0]} =~ ^[A-Za-z0-9][A-Za-z0-9:._-]*$ || ! ${args[1]} =~ ^[A-Za-z0-9:._,+-]+$ ]]; then
        err "$n" "usage: expect <variable> <value>"; continue
      fi
      S_EXPECT[cur]+="${args[0]} ${args[1]}"$'\n' ;;
    flash)
      if [[ ${#args[@]} -ne 2 || ! ${args[0]} =~ ^[A-Za-z0-9_]+$ ]]; then
        err "$n" "usage: flash <partition> <image under images/>"; continue
      fi
      T_STAGE+=("$cur"); T_KIND+=(flash); T_A+=("${args[0]}"); T_B+=("${args[1]}"); T_LINE+=("$n") ;;
    set_active)
      if [[ ${#args[@]} -ne 1 || ! ${args[0]} =~ ^[ab]$ ]]; then
        err "$n" "usage: set_active <a|b>"; continue
      fi
      T_STAGE+=("$cur"); T_KIND+=(set_active); T_A+=("${args[0]}"); T_B+=(""); T_LINE+=("$n") ;;
    reboot)
      if [[ ${#args[@]} -gt 1 || ( ${#args[@]} -eq 1 && ! ${args[0]} =~ ^(bootloader|recovery)$ ) ]]; then
        err "$n" "usage: reboot [bootloader|recovery]"; continue
      fi
      T_STAGE+=("$cur"); T_KIND+=(reboot); T_A+=("${args[0]:-}"); T_B+=(""); T_LINE+=("$n")
      S_ENDED[cur]=1 ;;
    pause)
      [[ -n $rest ]] || { err "$n" "usage: pause <text>"; continue; }
      T_STAGE+=("$cur"); T_KIND+=(pause); T_A+=("$rest"); T_B+=(""); T_LINE+=("$n") ;;
    manual)
      MANUAL+=("$rest") ;;
    allow)
      if [[ ${#args[@]} -ne 1 || ! ${args[0]} =~ ^[A-Za-z0-9_]+$ ]]; then
        err "$n" "usage: allow <partition> | allow set_active"; continue
      fi
      if [[ ${args[0]} == set_active ]]; then
        allow_set_active=1
      elif is_protected "${args[0]}"; then
        err "$n" "'${args[0]}' is a protected partition; no flash.conf can allow it"
      elif ! in_list "$(base_name "${args[0]}")" "${DEFAULT_ALLOWED[@]}" "${ALLOWABLE[@]}"; then
        err "$n" "'${args[0]}' cannot be allowed (allow accepts only: ${DEFAULT_ALLOWED[*]} ${ALLOWABLE[*]})"
      else
        ALLOW+=("$(base_name "${args[0]}")")
      fi ;;
    backup) ;;  # read by backup-modem.sh
  esac
done

nstages=${#S_PRODUCT[@]}
(( nstages > 0 )) || errors+=("flash.conf: no 'product' line, nothing to do")
for ((s = 0; s < nstages; s++)); do
  if [[ ${S_PRODUCT[s]} == lk2nd* && $'\n'${S_EXPECT[s]} != *$'\n'"lk2nd:device "* ]]; then
    errors+=("flash.conf: stage $((s + 1)) (product ${S_PRODUCT[s]}) needs 'expect lk2nd:device <name>'")
  fi
  if (( s < nstages - 1 )) && [[ ${S_ENDED[s]} == 0 ]]; then
    errors+=("flash.conf: stage $((s + 1)) must end with 'reboot' before the next 'product'")
  fi
done

# --- images ----------------------------------------------------------------------------
declare -A IMG_ABS=() IMG_SIZE=() IMG_STAT=()
images_real=$(realpath -e "$IMAGES_DIR" 2>/dev/null) || images_real=""
sums="$IMAGES_DIR/SHA256SUMS"

# Expanded size: an Android sparse image (magic 0xED26FF3A) is blk_sz * total_blks.
image_size() {
  local f=$1 magic blk total
  magic=$(od -An -tu4 -N4 --endian=little "$f" | tr -d ' ')
  if [[ $magic == 3978755898 ]]; then
    read -r blk total < <(od -An -tu4 -j12 -N8 --endian=little "$f")
    echo $((blk * total))
  else
    stat -c %s "$f"
  fi
}

check_image() { # <relative path> <line>; fills IMG_* or records an error
  local rel=$1 n=$2 abs comp want got
  [[ -n ${IMG_ABS[$rel]:-} ]] && return 0
  if [[ ! $rel =~ ^[A-Za-z0-9._+-]+(/[A-Za-z0-9._+-]+)*$ ]]; then
    err "$n" "image path '$rel' must be relative to images/ (letters, digits, . _ + - /)"; return
  fi
  for comp in ${rel//\// }; do
    if [[ $comp == . || $comp == .. ]]; then err "$n" "image path '$rel' escapes images/"; return; fi
  done
  [[ -n $images_real ]] || { err "$n" "no images folder at $IMAGES_DIR"; return; }
  abs=$(realpath -e "$IMAGES_DIR/$rel" 2>/dev/null) || { err "$n" "image images/$rel not found"; return; }
  [[ $abs == "$images_real"/* ]] || { err "$n" "image '$rel' resolves outside images/"; return; }
  [[ -f $abs ]] || { err "$n" "image '$rel' is not a regular file"; return; }
  [[ -f $sums ]] || { err "$n" "no images/SHA256SUMS"; return; }
  local -a hits
  mapfile -t hits < <(tr -d '\r' <"$sums" | awk -v p="$rel" \
    '{ f = $2; sub(/^\*/, "", f); sub(/^\.\//, "", f); if (NF == 2 && f == p) print tolower($1) }')
  if [[ ${#hits[@]} -ne 1 ]]; then
    err "$n" "images/SHA256SUMS has ${#hits[@]} lines for '$rel' (needs exactly one)"; return
  fi
  want=${hits[0]}
  echo "  sha256 $rel ($(stat -c %s "$abs") bytes)..." >&2
  got=$(sha256sum "$abs" | cut -d' ' -f1)
  [[ $got == "$want" ]] || { err "$n" "SHA-256 of '$rel' does not match images/SHA256SUMS"; return; }
  IMG_ABS[$rel]=$abs
  IMG_SIZE[$rel]=$(image_size "$abs")
  IMG_STAT[$rel]=$(stat -c '%s %Y' "$abs")
}

# --- step rules ------------------------------------------------------------------------
echo "Checking $conf" >&2
for j in "${!T_KIND[@]}"; do
  s=${T_STAGE[j]} n=${T_LINE[j]}
  case ${T_KIND[j]} in
    flash)
      p=${T_A[j]} b=$(base_name "${T_A[j]}")
      if is_protected "$p"; then
        err "$n" "'$p' is a protected partition (IMEI, calibration or boot chain); refused"
        continue
      fi
      if [[ ${S_PRODUCT[s]} == lk2nd* ]]; then
        if ! in_list "$b" "${LK2ND_ALLOWED[@]}" "${ALLOW[@]}"; then
          err "$n" "'$p' is not allowed in an lk2nd stage (default: ${LK2ND_ALLOWED[*]}; add 'allow $b' if you mean it)"
          continue
        fi
      elif ! in_list "$b" "${DEFAULT_ALLOWED[@]}" "${ALLOW[@]}"; then
        err "$n" "'$p' is not on the allowlist (default: ${DEFAULT_ALLOWED[*]}; add 'allow $b' if you mean it)"
        continue
      fi
      check_image "${T_B[j]}" "$n" ;;
    set_active)
      [[ $allow_set_active == 1 ]] || err "$n" "set_active needs an 'allow set_active' line" ;;
  esac
done

if [[ ${#errors[@]} -gt 0 ]]; then
  printf 'REFUSED: %s\n' "${errors[@]}" >&2
  exit 1
fi
echo "Static checks passed: $nstages stage(s), ${#T_KIND[@]} step(s), images match SHA256SUMS." >&2

# --- printing ------------------------------------------------------------------------------
CMD=()
build_cmd() { # <step>: fills CMD with the fastboot arguments after "-s <serial>"
  local j=$1
  case ${T_KIND[j]} in
    flash) CMD=(flash "${T_A[j]}" "${IMG_ABS[${T_B[j]}]}") ;;
    set_active) CMD=(set_active "${T_A[j]}") ;;
    reboot) CMD=(reboot); [[ -z ${T_A[j]} ]] || CMD+=("${T_A[j]}") ;;
  esac
}
show_cmd() { local a out="fastboot -s <serial>"; for a in "$@"; do out+=" $(printf '%q' "$a")"; done; printf '%s' "$out"; }
log_cmd() { # the command as logged: image relative to images/, no serial
  local j=$1
  case ${T_KIND[j]} in
    flash) printf 'fastboot flash %s %s' "${T_A[j]}" "${T_B[j]}" ;;
    *) printf 'fastboot %s' "${CMD[*]}" ;;
  esac
}
stage_title() {
  local s=$1 v val t="Stage $(( $1 + 1 )): product ${S_PRODUCT[$1]}"
  while read -r v val; do [[ -n $v ]] && t+=", $v=$val"; done <<<"${S_EXPECT[s]}"
  printf '%s' "$t"
}
print_plan() { # <first stage>
  local s j k=0
  for ((s = $1; s < nstages; s++)); do
    echo "$(stage_title "$s")"
    for j in "${!T_KIND[@]}"; do
      [[ ${T_STAGE[j]} == "$s" ]] || continue
      if [[ ${T_KIND[j]} == pause ]]; then
        echo "     pause: ${T_A[j]}"
      else
        k=$((k + 1)); build_cmd "$j"
        printf '  %2d. %s\n' "$k" "$(show_cmd "${CMD[@]}")"
      fi
    done
  done
  if [[ ${#MANUAL[@]} -gt 0 ]]; then
    echo "Then by hand:"
    printf '     %s\n' "${MANUAL[@]}"
  fi
}

if [[ $mode == static ]]; then
  print_plan 0
  echo "No phone contacted (--no-device). Nothing was written."
  exit 0
fi

# --- identity (read-only) --------------------------------------------------------------
mapfile -t serials < <(fb_serials)
if [[ ${#serials[@]} -eq 0 ]]; then
  [[ $mode == check ]] || die "no fastboot device attached"
  echo "No fastboot device attached; commands for every stage:"
  print_plan 0
  echo "Nothing was written."
  exit 0
fi
[[ ${#serials[@]} -eq 1 ]] || die "expected exactly one fastboot device, found ${#serials[@]}; unplug the others"
serial=${serials[0]}

MISMATCH=""
stage_matches() { # <stage>: the attached phone answers the stage's product and expects
  local s=$1 got v want
  got=$(getvar "$serial" product) || got=""
  if [[ $got != "${S_PRODUCT[s]}" ]]; then
    MISMATCH="product is '$got', stage $((s + 1)) wants '${S_PRODUCT[s]}'"; return 1
  fi
  while read -r v want; do
    [[ -n $v ]] || continue
    got=$(getvar "$serial" "$v") || got=""
    if [[ $got != "$want" ]]; then
      MISMATCH="$v is '$got', stage $((s + 1)) wants '$want'"; return 1
    fi
  done <<<"${S_EXPECT[s]}"
}

recheck() { # <stage>: same single phone, still in the stage's mode
  local s
  s=$(one_device 2>&1) || { MISMATCH=$s; return 1; }
  [[ $s == "$serial" ]] || { MISMATCH="the attached phone changed (different serial)"; return 1; }
  stage_matches "$1"
}

SIZE_MSG=""
check_size() { # <step>: the partition the flash writes is known and large enough
  local j=$1 p=${T_A[$1]} rel=${T_B[$1]} hs slot raw bytes
  if [[ ! $p =~ _[ab]$ ]]; then
    hs=$(getvar "$serial" "has-slot:$p") || hs=""
    if [[ $hs == yes ]]; then
      slot=$(getvar "$serial" current-slot) || { SIZE_MSG="$p has slots but current-slot gave no answer"; return 1; }
      slot=${slot#_}
      [[ $slot == a || $slot == b ]] || { SIZE_MSG="odd current-slot '$slot'"; return 1; }
      p="${p}_$slot"
    fi
  fi
  raw=$(getvar "$serial" "partition-size:$p") || { SIZE_MSG="no partition-size answer for '$p'; refused"; return 1; }
  bytes=$(to_bytes "$raw") || { SIZE_MSG="partition-size of '$p' is not 0x-hex: '$raw'; refused"; return 1; }
  local isz=${IMG_SIZE[$rel]}
  if (( isz > bytes )); then
    SIZE_MSG="image '$rel' ($isz bytes) is larger than '$p' ($bytes bytes); refused"; return 1
  fi
  [[ $(stat -c '%s %Y' "${IMG_ABS[$rel]}") == "${IMG_STAT[$rel]}" ]] || { SIZE_MSG="image '$rel' changed since it was hashed"; return 1; }
  SIZE_MSG="$p: $bytes bytes, image ${IMG_SIZE[$rel]} bytes"
}

start=-1
for ((s = 0; s < nstages; s++)); do
  if stage_matches "$s"; then start=$s; break; fi
  echo "$(stage_title "$s"): skipped ($MISMATCH)"
done
(( start >= 0 )) || die "the attached phone matches no stage of $conf"
echo "Attached phone matches stage $((start + 1)) (one fastboot device; its serial is pinned with -s)."

for j in "${!T_KIND[@]}"; do
  [[ ${T_STAGE[j]} == "$start" && ${T_KIND[j]} == flash ]] || continue
  check_size "$j" || die "flash.conf line ${T_LINE[j]}: $SIZE_MSG"
  echo "  size ok: $SIZE_MSG"
done

echo
print_plan "$start"
echo

if [[ $mode == check ]]; then
  echo "Check only; nothing was written. To run these commands: $0 $codename --execute"
  exit 0
fi

# --- execute -------------------------------------------------------------------------------
test_confirm_allowed() {
  [[ -n ${PHONELAB_TEST_CONFIRM:-} ]] || return 1
  local fb; fb=$(command -v -- "$FASTBOOT" 2>/dev/null) || return 1
  fb=$(realpath -e "$fb" 2>/dev/null) || return 1
  [[ $fb == "$LIB_REPO/tests/"* ]]
}
if [[ -t 0 ]]; then
  read -r -p "Type the codename ($codename) to run these commands on the phone: " typed || typed=""
elif test_confirm_allowed; then
  typed=$PHONELAB_TEST_CONFIRM
  echo "(test run: confirmation taken from PHONELAB_TEST_CONFIRM)"
else
  die "--execute needs a terminal: run it yourself, type the codename when asked"
fi
[[ $typed == "$codename" ]] || die "you typed '$typed', not '$codename'; nothing was written"

log_line() { # <step number> <command> <result>
  printf '%s t+%ss plan=%s step=%s %s %s\n' "$(date -u +%F)" "$SECONDS" "$plan_sha" "$1" "$2" "$3" >>"$log"
}
refuse() { # <step number> <command> <reason>
  log_line "$1" "$2" "REFUSED ($3)"
  die "step $1 ($2): $3"
}

poll=${PHONELAB_POLL_INTERVAL:-1}
wait_max=${PHONELAB_REBOOT_TIMEOUT:-$MAX_REBOOT_WAIT}
(( wait_max <= MAX_REBOOT_WAIT )) || wait_max=$MAX_REBOOT_WAIT
wait_reboot() { # the pinned serial leaves, then comes back
  local end=$((SECONDS + wait_max)) gone=0 now
  echo "Waiting up to ${wait_max} s for the phone to reboot and return to fastboot..."
  while (( SECONDS < end )); do
    now=$(fb_serials)
    if grep -qxF -- "$serial" <<<"$now"; then
      (( gone )) && return 0
    else
      gone=1
    fi
    sleep "$poll"
  done
  return 1
}

log_line 0 "start $codename at stage $((start + 1))" "-"
k=0
for ((s = start; s < nstages; s++)); do
  echo "$(stage_title "$s")"
  if (( s != start )); then
    recheck "$s" || { log_line "$((k + 1))" "stage $((s + 1)) check" "REFUSED ($MISMATCH)"; die "stage $((s + 1)): $MISMATCH"; }
  fi
  for j in "${!T_KIND[@]}"; do
    [[ ${T_STAGE[j]} == "$s" ]] || continue
    if [[ ${T_KIND[j]} == pause ]]; then
      echo "  PAUSE: ${T_A[j]}"
      read -r -p "  Press Enter to continue (Ctrl-C stops here) " _ || die "no answer at pause; stopped"
      continue
    fi
    k=$((k + 1)); build_cmd "$j"
    what=$(log_cmd "$j")
    recheck "$s" || refuse "$k" "$what" "$MISMATCH"
    if [[ ${T_KIND[j]} == flash ]]; then
      check_size "$j" || refuse "$k" "$what" "$SIZE_MSG"
    fi
    printf '  %2d. %s\n' "$k" "$(show_cmd "${CMD[@]}")"
    if "$FASTBOOT" -s "$serial" "${CMD[@]}"; then
      log_line "$k" "$what" OK
    else
      rc=$?
      log_line "$k" "$what" "FAIL (exit $rc)"
      die "step $k failed (exit $rc); stopped"
    fi
    if [[ ${T_KIND[j]} == reboot ]] && (( s < nstages - 1 )); then
      wait_reboot || { log_line "$k" "wait for reboot" "FAIL (timeout)"; die "the phone did not come back within ${wait_max} s; stopped"; }
    fi
  done
done

echo
echo "All $k command(s) done. Logged to $log."
if [[ ${#MANUAL[@]} -gt 0 ]]; then
  echo "Now by hand:"
  printf '  %s\n' "${MANUAL[@]}"
fi
echo "Update devices/$codename/device.md (timeline) and commit."
