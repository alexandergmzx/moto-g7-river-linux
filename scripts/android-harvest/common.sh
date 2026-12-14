# SPDX-License-Identifier: MIT
# Shared code of the Android harvest kit, sourced by u0.sh, h.sh and u1.sh (bash, desktop).
#
# Everything on the phone runs as `adb exec-out "su -c '<command>'"` (Magisk root) under a
# desktop timeout, and every byte comes back over USB into a run folder on the PC:
#   backups/river/<UTC>-android-harvest/   (git-ignored but for SHA256SUMS; raw, private: never commit it)
# The only writes the kit makes on the phone are to its own tracefs instance
# (<tracefs>/instances/harvest: create, configure, clear, remove). Every command is checked
# by hv_guard before it is sent, also in --dry-run.
#
# Environment knobs (mostly for tests): ADB (adb binary), ANDROID_SERIAL, HV_LIST (list file),
# HV_BACKUPS (parent of run folders), HV_RUN (use this run folder), HV_DRY=1 (print only),
# HV_T (default timeout, s), HV_NONINTERACTIVE=1 (prompts do not wait).

HV_KIT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HV_REPO="$(cd "$HV_KIT/../.." && pwd)"
ADB="${ADB:-adb}"
HV_LIST="${HV_LIST:-$HV_KIT/regmap-list.txt}"
HV_BACKUPS="${HV_BACKUPS:-$HV_REPO/backups/river}"
HV_DRY="${HV_DRY:-0}"
HV_T="${HV_T:-60}"
HV_MARK="__HARVEST_ABSENT__"
HV_INSTANCE_NAME="harvest"
HV_TRACE_KB="${HV_TRACE_KB:-4096}"
HV_RUN="${HV_RUN:-}"
HV_OUT=""
HV_DBG="" HV_TRACE="" HV_TINYMIX=""

exec 9>&2   # dry-run listing and prompts go to the original stderr, whatever a capture redirects
hv_utc() { date -u +%Y-%m-%dT%H:%M:%SZ; }
hv_stamp() { date -u +%Y%m%dT%H%MZ; }

hv_log() {
  local line; line="$(hv_utc) $*"
  printf '%s\n' "$line" >&2
  [[ -n $HV_RUN && -d $HV_RUN ]] && printf '%s\n' "$line" >>"$HV_RUN/harvest.log"
  return 0
}
hv_die() { hv_log "FATAL: $*"; exit 1; }

# ---------------------------------------------------------------- run folder and index
# hv_init_run <sub> [new]: choose the run folder (HV_RUN, else a new one for "new", else the
# newest existing *-android-harvest) and the output subfolder <sub>.
hv_init_run() {
  local sub="$1" mode="${2:-}"
  if [[ -z $HV_RUN ]]; then
    if [[ $mode != new ]]; then
      HV_RUN="$(ls -1d "$HV_BACKUPS"/*-android-harvest 2>/dev/null | sort | tail -n 1 || true)"
    fi
    [[ -n $HV_RUN ]] || HV_RUN="$HV_BACKUPS/$(hv_stamp)-android-harvest$([[ $HV_DRY == 1 ]] && echo -dryrun)"
  fi
  mkdir -p "$HV_RUN/layout" || hv_die "cannot create $HV_RUN"
  HV_OUT="$HV_RUN/$sub"
  mkdir -p "$HV_OUT"
  [[ -f $HV_RUN/index.tsv ]] || printf 'utc\tfile\tstatus\tbytes\tnote\n' >"$HV_RUN/index.tsv"
  hv_log "run folder $HV_RUN, output $sub$([[ $HV_DRY == 1 ]] && echo ' (dry run)')"
}

hv_index() { # <file-rel-to-run> <status> <bytes> <note>
  printf '%s\t%s\t%s\t%s\t%s\n' "$(hv_utc)" "$1" "$2" "$3" "${4:-}" >>"$HV_RUN/index.tsv"
}

# The top-level SHA256SUMS of a backups/ run is tracked in git (.gitignore), so files that
# hold serials in small, guessable files (identity, cmdline, soc0) are summed in
# SHA256SUMS.private instead (git-ignored): a short file's hash could be brute-forced.
HV_PRIVATE_RE='^\./u0/id/|/cmdline\.txt$|/bootprops\.txt$'
hv_sums() {
  [[ -n $HV_RUN && -d $HV_RUN ]] || return 0
  ( cd "$HV_RUN" && find . -type f ! -name SHA256SUMS ! -name SHA256SUMS.private ! -name .sums-list | sort >.sums-list &&
      grep -vE "$HV_PRIVATE_RE" .sums-list | tr '\n' '\0' | xargs -0 -r sha256sum >SHA256SUMS &&
      grep -E "$HV_PRIVATE_RE" .sums-list | tr '\n' '\0' | xargs -0 -r sha256sum >SHA256SUMS.private
    rm -f .sums-list )
  # logged on stderr only: harvest.log must not change after its sum was taken
  printf '%s SHA256SUMS written (%s files)\n' "$(hv_utc)" "$(wc -l <"$HV_RUN/SHA256SUMS")" >&2
}

# ---------------------------------------------------------------- the guard
# hv_guard <phone-command>: refuse anything outside the read-only contract. Prints the
# reason and returns 1 when refused.
HV_FULL_OK=()   # regmap directories that may be read whole (kind codec), filled by the resolver
hv_guard() {
  # A pattern filter against mistakes in the kit's own commands, not a sandbox: it cannot see
  # what a glob, a variable or a cd expands to on the phone. Paths are compared after "//" and
  # "/./" are collapsed; "..", a cd anywhere but <debugfs>/regmap and debugfs globs other than
  # the trace's per-CPU stats are refused, so what it sees is what the phone opens.
  local c="$1" t ok e="([[:space:];&|)]|$)"
  # quotes and backslashes are dropped before matching: /d/"gpio" or regi\sters is the same
  # file to the phone's shell (no kit command needs them for the checks below)
  c="$(sed -E ":a; s#[\"'\\]##g; s#/\\./#/#g; s#//+#/#g; ta" <<<"$c")"
  local -a bad=(
    '/gpio([^a-z_]|$)'            'debugfs gpio dump (TLMM, TrustZone pins)'
    'pinctrl|pinconf|pinmux'      'pinctrl debugfs dump'
    '(^|/)\.\.(/|[[:space:];&|)]|$)' 'parent directory in a path'
    'clk_measure|/measure([^a-z_]|$)' 'clock measure file (programs the debug clock mux when read)'
    'i2cdetect|i2cdump|i2cget|i2cset|i2ctransfer' 'i2c-tools (no scans, no raw I2C)'
    'devmem|/dev/mem'             'physical memory access'
    "(^|[^a-z_])(setprop|reboot|svc|setenforce|mount|umount|chmod|chown|chcon|insmod|rmmod|modprobe|restorecon|killall|pkill|kill|stop|start|input|sendevent|am|monkey|wm|resetprop|magisk|appops|content|locksettings|sysctl|bootctl|update_engine_client|uncrypt|vdc|ndc|dpm)$e" 'state-changing command'
    "(^|[^a-z_])settings[[:space:]]+(put|delete|reset)" 'settings change'
    "(^|[^a-z_.])service[[:space:]]+[a-km-zA-Z-]" 'service other than "service list"'
    "(^|[^a-z_])logcat[^;&|]*[[:space:]](-[a-zA-Z]*[cGP]|--clear|--prune|--buffer-size)" 'logcat clear or buffer change'
    "(^|[^a-z_])dmesg[^;&|]*[[:space:]]-[a-zA-Z]*[cCnDE]" 'dmesg clear or console level change'
    "(^|[^a-z_])(rm|mv|cp|ln|touch|truncate|mkfs|dd[[:space:]]+of|tee|sed[[:space:]]+-i)$e" 'file-changing command'
    '[[:space:]]of='              'dd output file'
    'tinyplay|tinycap|cplay|agmplay' 'audio playback/capture tool'
    'hardware_revisions\.sh'      'Motorola script that rewrites files'
    '/sys/class/leds/vibrator/[a-z]' 'vibrator attribute read (some trigger the motor)'
    '/persist/[^ ]*/[^ ]'         'reading persist files (listing only)'
    'utags|(dd|cat|od|xxd|strings|head|tail)[^;|&]* /dev/block/' 'raw block or utags access'
    'iphonesubinfo|imei'          'identifier query'
    '/regmap/[^/[:space:]]+/(data|address|count)([^a-z_]|$)' 'downstream regmap access files (arbitrary register reads)'
    '(/sys/kernel/debug|(^|[^a-zA-Z0-9_.-])/d)/spmi([^a-z_]|$)' 'SPMI debugfs (raw PMIC bus access)'
    "(^|[^a-z_])(tar|find|du|grep[^;&|]*[[:space:]]-[a-zA-Z]*[rR]|ls[^;&|]*[[:space:]]-[a-zA-Z]*R)[^;&|]*[[:space:]](/|/sys|/sys/kernel|/sys/kernel/debug|/d)/?$e" 'recursive read of debugfs or a parent of it'
    "-C[[:space:]]*/sys/kernel/?[[:space:]]+debug" 'recursive read of debugfs'
    '>\|'                         'clobbering redirection'
  )
  local i
  for ((i = 0; i < ${#bad[@]}; i += 2)); do
    if [[ $c =~ ${bad[i]} ]]; then
      # mkdir/rmdir of the trace instance contain no match; pm and sm are allowed only to list
      echo "refused (${bad[i+1]}): $c"; return 1
    fi
  done
  # a glob under /sys/class/leds that could expand to the vibrator's attributes
  while read -r t; do
    [[ -z $t ]] && continue
    # shellcheck disable=SC2053
    [[ vibrator == $t ]] && { echo "refused (glob that reaches the vibrator: /sys/class/leds/$t/): $c"; return 1; }
  done < <(grep -oE '/sys/class/leds/[^/[:space:];&|]*[*?[][^/[:space:];&|]*/' <<<"$c" | sed -E 's#^/sys/class/leds/##; s#/$##' || true)
  if [[ $c =~ (^|[^a-z_])(pm|sm|cmd)[[:space:]] ]]; then
    if ! [[ $c =~ (^|[^a-z_])pm\ list\ packages || $c =~ (^|[^a-z_])sm\ list- ]]; then
      echo "refused (pm/sm/cmd other than a listing): $c"; return 1
    fi
  fi
  # dumpsys with one argument at most ("dumpsys battery set ...", "batterystats --reset" change state)
  t="$(sed -E 's/[0-9]?[<>]>?&?[^[:space:];&|)]*//g' <<<"$c")"
  # only where dumpsys starts a command (line start, after ; & | ( or then/do/else), not a
  # word in a list such as the readiness probe's tool names
  local re_dumpsys='(^|[;&|(]|(^|[[:space:]])(then|do|else))[[:space:]]*dumpsys([[:space:]]+[^[:space:];&|]+){2,}'
  if [[ $t =~ $re_dumpsys ]]; then
    echo "refused (dumpsys with more than one argument): $c"; return 1
  fi
  # cd only into <debugfs>/regmap, and never in a command that touches a registers file
  while read -r t; do
    [[ -z $t ]] && continue
    [[ $t == */regmap && $c != *registers* ]] || { echo "refused (cd to $t): $c"; return 1; }
  done < <(grep -oE '(^|[^a-z_])cd[[:space:]]+[^[:space:];&|]+' <<<"$c" | sed -E 's/^.?cd[[:space:]]+//' || true)
  # no globs in debugfs paths (they could reach gpio, pinctrl or a registers file), except the
  # trace instance's per-CPU stats
  while read -r t; do
    [[ -z $t || $t != *[\*\?\[]* || $t == */per_cpu/cpu\*/stats ]] && continue
    echo "refused (glob in a debugfs path: $t): $c"; return 1
  done < <(grep -oE '(/sys/kernel/debug|(^|[^a-zA-Z0-9_.-])/d)(/[^[:space:];&|)"'"'"']*)?' <<<"$c" || true)
  while read -r t; do
    [[ -z $t ]] && continue
    t="${t##* }"
    [[ -n $HV_TRACE && $t == "$HV_TRACE/instances/$HV_INSTANCE_NAME" ]] ||
      { echo "refused (mkdir/rmdir outside the trace instance): $c"; return 1; }
  done < <(grep -oE '(^|[^a-z_])(mkdir|rmdir)( +-[a-z]+)* +[^ ;|&]+' <<<"$c" || true)
  # tinymix in command position: read-only forms only ("tinymix [-D N] [-t|-a]")
  while read -r t; do
    [[ -z $t ]] && continue
    t="${t#*tinymix}"
    t="$(sed -E 's/(-D|--device) +[0-9]+//g; s/(^|[[:space:]])-(t|a)([[:space:]]|$)/ /g; s/[0-9]?>[^[:space:]]*//g; s/[[:space:]]+//g' <<<"$t")"
    [[ -z $t ]] || { echo "refused (tinymix with a control or value): $c"; return 1; }
  done < <(grep -oE '(^|[;&|(]|[[:space:]]then|[[:space:]]do|[[:space:]]else)[[:space:]]*([^[:space:];&|]*/)?tinymix([[:space:]]+[^;&|]*)?' <<<"$c" || true)
  # every redirection must go to /dev/null, a descriptor, or the trace instance
  while read -r t; do
    [[ -z $t ]] && continue
    t="${t#*>}"; t="${t#>}"; t="${t#"${t%%[![:space:]]*}"}"
    case "$t" in
      /dev/null|'&1'|'&2') ok=1 ;;
      *) ok=0; [[ -n $HV_TRACE && $t == "$HV_TRACE/instances/$HV_INSTANCE_NAME/"* ]] && ok=1 ;;
    esac
    [[ $ok == 1 ]] || { echo "refused (write outside the trace instance: $t): $c"; return 1; }
  done < <(grep -oE '[0-9]?>>?[[:space:]]*[^[:space:];|&)]+' <<<"$c" || true)
  # regmap registers files: three exact shapes only. The width probe (one line), the run reader
  # of hv_rm_exec (at most 256 lines per run; the runs come from hv_rm_runs, which applies the
  # deny lines), and a whole-file cat of a map the list marks as codec.
  if [[ $c == *registers* ]]; then
    local probe='^dd if=[^ ;&|]*/regmap/([^/ ;&|]+)/registers bs=[0-9]{1,2} count=1 2>/dev/null$'
    local runs='^F=[^ ;&|]*/regmap/([^/ ;&|]+)/registers; set -- ([0-9 ]+); while \[ \$# -gt 1 \]; do dd if=\$F bs=[0-9]{1,2} skip=\$1 count=\$2 2>/dev/null; shift 2; done$'
    local whole='^cat [^ ;&|]*/regmap/([^/ ;&|]+)/registers$'
    if [[ $c =~ $probe ]]; then :
    elif [[ $c =~ $runs ]]; then
      local -a n; read -r -a n <<<"${BASH_REMATCH[2]}"
      for ((i = 1; i < ${#n[@]}; i += 2)); do
        ((n[i] <= 256)) || { echo "refused (run of ${n[i]} registers): $c"; return 1; }
      done
    elif [[ $c =~ $whole ]]; then
      local d="${BASH_REMATCH[1]}"
      ok=0; for t in "${HV_FULL_OK[@]}"; do [[ $t == "$d" ]] && ok=1; done
      [[ $ok == 1 ]] || { echo "refused (whole regmap read of $d, not a codec map): $c"; return 1; }
    else
      echo "refused (registers file read in an unexpected form): $c"; return 1
    fi
  fi
  return 0
}

# ---------------------------------------------------------------- adb wrappers
# hv_adb <timeout> <adb args...>: run adb with a hard timeout (prints in dry run).
hv_adb() {
  local t="$1"; shift
  local -a s=()
  [[ -n ${ANDROID_SERIAL:-} ]] && s=(-s "$ANDROID_SERIAL")
  if [[ $HV_DRY == 1 ]]; then
    # readable, for review: arguments with blanks are shown in double quotes, unescaped
    local line="timeout $t $ADB" x
    for x in "${s[@]}" "$@"; do [[ $x == *[[:space:]]* ]] && line+=" \"$x\"" || line+=" $x"; done
    printf 'DRY: %s\n' "$line" >&9
    [[ -n $HV_RUN ]] && printf '%s\n' "$line" >>"$HV_RUN/dry-run-commands.txt"
    return 0
  fi
  # stdin from /dev/null: adb would otherwise eat the operator's Enter presses
  timeout -k 5 "$t" "$ADB" "${s[@]}" "$@" </dev/null
}

hv_sq() { local s="$1"; printf "'%s'" "${s//\'/\'\\\'\'}"; }

# hv_su <timeout> <phone-command>: run as root on the phone, stdout to stdout.
# Returns 0 ok, 3 refused by the guard, 124 timeout, other: adb failure.
hv_su() {
  local t="$1" c="$2" why
  if ! why="$(hv_guard "$c")"; then hv_log "GUARD $why"; return 3; fi
  hv_adb "$t" exec-out "su -c $(hv_sq "$c")"
}

hv_state() { # prints device|offline|none
  [[ $HV_DRY == 1 ]] && { echo device; return; }
  local s; s="$(hv_adb 10 get-state 2>/dev/null | tr -d '\r')" || s=""
  echo "${s:-none}"
}

# hv_wait_device <timeout-s>: wait for adb to see the phone again (after a cable swap).
hv_wait_device() {
  local t="$1"
  [[ $HV_DRY == 1 ]] && { hv_adb "$t" wait-for-device; return 0; }
  if hv_adb "$t" wait-for-device; then hv_log "device back"; return 0; fi
  hv_log "device not back within $t s"; return 1
}

# ---------------------------------------------------------------- captures
# hv_cap <rel-name> <timeout> <phone-command>: capture into $HV_OUT/<rel-name>; logs
# ok / absent / empty / timeout / refused / error / dry in the run index.
hv_cap() {
  local name="$1" t="$2" c="$3" f rc st note=""
  f="$HV_OUT/$name"; mkdir -p "$(dirname "$f")"
  hv_su "$t" "$c" >"$f" 2>"$f.err"; rc=$?
  if [[ $HV_DRY == 1 ]]; then st=dry
  elif [[ $rc == 3 ]]; then st=refused
  elif [[ $rc == 124 || $rc == 137 ]]; then st=timeout
  elif [[ $rc != 0 ]]; then st=error; note="rc $rc $(head -c 200 "$f.err" | tr '\n\t' '  ')"
  elif [[ $(head -c ${#HV_MARK} "$f" | tr -d '\0') == "$HV_MARK" ]]; then st=absent
  elif [[ ! -s $f ]]; then st=empty
  else st=ok; fi
  [[ -s $f.err ]] || rm -f "$f.err"
  [[ $st == absent || $st == dry || $st == refused ]] && rm -f "$f"
  hv_index "${f#"$HV_RUN"/}" "$st" "$( [[ -f $f ]] && stat -c %s "$f" || echo 0)" "$note"
  [[ $st == ok || $st == dry ]] || hv_log "capture $name: $st $note"
  [[ $st == ok || $st == dry || $st == absent || $st == empty ]]
}

# hv_cap_file <rel-name> <phone-path> [timeout]
hv_cap_file() {
  hv_cap "$1" "${3:-$HV_T}" "if [ -e $2 ]; then cat $2 2>/dev/null; else printf $HV_MARK; fi"
}
# hv_cap_cmd <rel-name> <timeout> <tool> [args...]: only if the tool exists on the phone
hv_cap_cmd() {
  local name="$1" t="$2" tool="$3"; shift 3
  hv_cap "$name" "$t" "if command -v $tool >/dev/null 2>&1; then $tool $* 2>&1; else printf $HV_MARK; fi"
}
# hv_cap_each <rel-name> <timeout> <glob...>: "== path" then content for every matching
# regular file (only for classes known to be plain state: see docs/guides/android-harvest.md)
hv_cap_each() {
  local name="$1" t="$2"; shift 2
  hv_cap "$name" "$t" "n=0; for f in $*; do [ -f \"\$f\" ] || continue; n=1; echo \"== \$f\"; cat \"\$f\" 2>&1; done; [ \$n = 1 ] || printf $HV_MARK"
}

# ---------------------------------------------------------------- phone paths
# hv_detect: find debugfs and tracefs once per run (cached in layout/paths).
hv_detect() {
  local f="$HV_RUN/layout/paths" out
  if [[ -s $f ]]; then . "$f"; return 0; fi
  if [[ $HV_DRY == 1 ]]; then
    HV_DBG=/sys/kernel/debug HV_TRACE=/sys/kernel/tracing HV_TINYMIX=/vendor/bin/tinymix
  fi
  out="$(hv_su 30 'for d in /sys/kernel/debug /d; do [ -d $d/regmap ] && { echo DBG=$d; break; }; done; for t in /sys/kernel/tracing /sys/kernel/debug/tracing /d/tracing; do [ -d $t/instances ] && { echo TRACE=$t; break; }; done; for m in /vendor/bin/tinymix /system/bin/tinymix; do [ -x $m ] && { echo TINYMIX=$m; break; }; done' | tr -d '\r')" || true
  [[ $HV_DRY == 1 ]] && return 0
  HV_DBG="$(sed -n 's/^DBG=//p' <<<"$out")"
  HV_TRACE="$(sed -n 's/^TRACE=//p' <<<"$out")"
  HV_TINYMIX="$(sed -n 's/^TINYMIX=//p' <<<"$out")"
  printf 'HV_DBG=%q\nHV_TRACE=%q\nHV_TINYMIX=%q\n' "$HV_DBG" "$HV_TRACE" "$HV_TINYMIX" >"$f"
  hv_log "debugfs '${HV_DBG:-none}', tracefs '${HV_TRACE:-none}', tinymix '${HV_TINYMIX:-none}'"
}

# ---------------------------------------------------------------- the list file
# Parsed into parallel arrays. RM_*: regmap entries; DENY_*: per-map deny ranges;
# DENYLOW_*: low-byte denies per kind; TR_*: trace events.
RM_LABEL=() RM_KIND=() RM_GLOBS=() RM_WIDTH=() RM_STRIDE=() RM_PROBE=() RM_GROUPS=() RM_RANGES=()
DENY_GLOBS=() DENY_LO=() DENY_HI=() DENYLOW_KIND=() DENYLOW_SET=() TR_EVENT=() TR_FILTER=()

hv_load_list() {
  local line w kind n r lo hi
  [[ -r $HV_LIST ]] || hv_die "list file $HV_LIST not readable"
  while IFS= read -r line || [[ -n $line ]]; do
    line="${line%%#*}"; read -r -a w <<<"$line"; [[ ${#w[@]} -eq 0 ]] && continue
    case "${w[0]}" in
      regmap)
        [[ ${#w[@]} -ge 9 ]] || hv_die "bad regmap line: $line"
        kind="${w[2]}"; n=0
        if [[ ${w[8]} == full ]]; then
          [[ $kind == codec ]] || hv_die "list: 'full' is allowed only for kind codec ($line)"
        else
          for r in "${w[@]:8}"; do
            lo=$((${r%-*})); hi=$((${r#*-})); ((hi >= lo)) || hv_die "bad range $r"
            n=$((n + (hi - lo) / ${w[5]} + 1))
          done
          [[ $kind != pmic ]] || ((n <= 256)) || hv_die "list: pmic entry ${w[1]} has $n registers (max 256)"
        fi
        RM_LABEL+=("${w[1]}") RM_KIND+=("$kind") RM_GLOBS+=("${w[3]}") RM_WIDTH+=("${w[4]}")
        RM_STRIDE+=("${w[5]}") RM_PROBE+=("${w[6]}") RM_GROUPS+=("${w[7]}") RM_RANGES+=("${w[*]:8}") ;;
      deny)
        r="${w[2]}"; DENY_GLOBS+=("${w[1]}") DENY_LO+=($((${r%-*}))) DENY_HI+=($((${r#*-}))) ;;
      deny-low) DENYLOW_KIND+=("${w[1]}") DENYLOW_SET+=("${w[2]}") ;;
      trace) TR_EVENT+=("${w[1]}"); TR_FILTER+=("$(sed -E 's/^[[:space:]]*trace[[:space:]]+[^[:space:]]+[[:space:]]+//' <<<"$line")") ;;
      *) hv_die "unknown list line: $line" ;;
    esac
  done <"$HV_LIST"
  for r in "${TR_FILTER[@]}"; do [[ $r != *'>'* ]] || hv_die "trace filters may not contain '>'"; done
}

hv_glob_match() { # <name> <comma-globs-with-optional-@>  (no name check)
  local n="$1" g; local IFS=,
  for g in $2; do g="${g%@*}"; [[ $n == $g ]] && return 0; done
  return 1
}

# hv_denied <dir> <kind> <reg>: 0 if the register must never be read
hv_denied() {
  local d="$1" k="$2" r="$3" i v
  for i in "${!DENY_GLOBS[@]}"; do
    hv_glob_match "$d" "${DENY_GLOBS[i]}" && ((r >= DENY_LO[i] && r <= DENY_HI[i])) && return 0
  done
  for i in "${!DENYLOW_KIND[@]}"; do
    [[ ${DENYLOW_KIND[i]} == "$k" ]] || continue
    local IFS=,; for v in ${DENYLOW_SET[i]}; do (((r & 0xff) == v)) && return 0; done
  done
  return 1
}

# ---------------------------------------------------------------- regmap resolution
# Directory list (name<TAB>map name) is read once per run: layout/regmap-dirs.tsv
hv_rm_dirs() {
  local f="$HV_RUN/layout/regmap-dirs.tsv"
  [[ -s $f || $HV_DRY == 1 ]] && return 0
  [[ -n $HV_DBG ]] || { : >"$f"; return 1; }
  hv_su 60 "cd $HV_DBG/regmap 2>/dev/null || exit 0; for d in *; do [ -d \"\$d\" ] || continue; n=\$(cat \"\$d/name\" 2>/dev/null); printf '%s\t%s\n' \"\$d\" \"\$n\"; done" \
    | tr -d '\r' >"$f" || true
  hv_log "regmap directories: $(wc -l <"$f")"
}

# hv_rm_resolve <index>: print the regmap directory for an entry, or nothing
hv_rm_resolve() {
  local i="$1" g dg ng d n
  local -a hits
  if [[ $HV_DRY == 1 ]]; then # the first pattern, globs shown as DRY_ (resolved on the phone run)
    g="${RM_GLOBS[i]%%,*}"; g="${g%@*}"; g="${g//\*/DRY_}"; echo "${g//\?/DRY_}"; return
  fi
  local IFS=,
  for g in ${RM_GLOBS[i]}; do
    dg="${g%@*}"; ng="*"; [[ $g == *@* ]] && ng="${g#*@}"
    hits=()
    while IFS=$'\t' read -r d n; do
      [[ -n $d && $d == $dg && $n == $ng ]] && hits+=("$d")
    done <"$HV_RUN/layout/regmap-dirs.tsv"
    [[ ${#hits[@]} -eq 1 ]] && { echo "${hits[0]}"; return; }
    [[ ${#hits[@]} -gt 1 ]] && hv_log "regmap ${RM_LABEL[i]}: '$g' matches ${#hits[@]} maps, trying the next pattern"
  done
}

# Layout of a map: layout/<dir>.range (blocks), .width (bytes per line), .bad (unusable)
hv_rm_layout() { # <index> <dir>; returns 1 if the map is unusable
  local i="$1" d="$2" L="$HV_RUN/layout/$2" w line p
  [[ -e $L.bad ]] && return 1
  [[ -s $L.width && -s $L.range ]] && return 0
  if [[ $HV_DRY == 1 ]]; then
    # print the reads; assume one block 0-ffff (true for the PMIC maps) to show the dd offsets
    hv_su 30 "cat $HV_DBG/regmap/$d/range" >/dev/null
    printf '0-ffff\n' >"$L.range"
    if [[ ${RM_WIDTH[i]} == auto ]]; then
      hv_su 30 "dd if=$HV_DBG/regmap/$d/registers bs=48 count=1 2>/dev/null" >/dev/null
      echo 0 >"$L.width"
    else
      echo "${RM_WIDTH[i]}" >"$L.width"
      hv_rm_runs "$d" "${RM_KIND[i]}" "${RM_STRIDE[i]}" "${RM_PROBE[i]}" | hv_rm_exec "$d" "${RM_WIDTH[i]}" >/dev/null
    fi
    return 0
  fi
  hv_su 30 "cat $HV_DBG/regmap/$d/range" | tr -d '\r' >"$L.range" || true
  grep -qE '^[0-9a-f]+-[0-9a-f]+$' "$L.range" || { hv_log "regmap $d: no range file"; echo norange >"$L.bad"; return 1; }
  w="${RM_WIDTH[i]}"; p="${RM_PROBE[i]}"
  if [[ $w == auto ]]; then
    # offset 0 is always the first readable register of the first block
    line="$(hv_su 30 "dd if=$HV_DBG/regmap/$d/registers bs=48 count=1 2>/dev/null" | head -n 1 | tr -d '\r')"
    local base; base="$(head -n 1 "$L.range")"; base="${base%-*}"
    if [[ $line =~ ^([0-9a-f]+):\ [0-9a-fX]+$ ]] && ((16#${BASH_REMATCH[1]} == 16#$base)); then
      echo $(( ${#line} + 1 )) >"$L.width"; echo "$line" >"$L.probe"
    else
      hv_log "regmap $d: width check failed (first line '$line')"; echo "width:$line" >"$L.bad"; return 1
    fi
  else
    echo "$w" >"$L.width"
    hv_rm_runs "$d" "${RM_KIND[i]}" "${RM_STRIDE[i]}" "$p" >"$L.probe-runs" || { rm -f "$L.width"; echo probe-denied >"$L.bad"; return 1; }
    line="$(hv_rm_exec "$d" "$w" <"$L.probe-runs" | head -n 1 | tr -d '\r')"
    if [[ $line =~ ^([0-9a-f]+):\ [0-9a-fX]+$ ]] && ((16#${BASH_REMATCH[1]} == p)); then
      echo "$line" >"$L.probe"
    else
      hv_log "regmap $d: width check failed (probe $p read '$line')"; rm -f "$L.width"; echo "width:$line" >"$L.bad"; return 1
    fi
  fi
  return 0
}

# hv_rm_runs <dir> <kind> <stride> <ranges...>: print "skip count" runs (line units) for the
# wanted registers that exist in the map and are not denied. Uses layout/<dir>.range.
hv_rm_runs() {
  local d="$1" k="$2" st="$3"; shift 3
  local L="$HV_RUN/layout/$d" r lo hi x b bl bh cum idx prev=-2 start=-1 cnt=0 nreg=0
  local -a BL=() BH=() BC=()
  cum=0
  while IFS=- read -r bl bh; do
    [[ -n $bl ]] || continue
    BL+=($((16#$bl))) BH+=($((16#$bh))) BC+=($cum)
    cum=$((cum + (16#$bh - 16#$bl) / st + 1))
  done <"$L.range"
  for r in "$@"; do
    lo=$((${r%-*})); hi=$((${r#*-}))
    for ((x = lo; x <= hi; x += st)); do
      if hv_denied "$d" "$k" "$x"; then continue; fi
      idx=-1
      for b in "${!BL[@]}"; do
        if ((x >= BL[b] && x <= BH[b] && (x - BL[b]) % st == 0)); then idx=$((BC[b] + (x - BL[b]) / st)); break; fi
      done
      ((idx >= 0)) || continue
      nreg=$((nreg + 1))
      if ((idx == prev + 1 && start >= 0)); then cnt=$((cnt + 1)); else
        ((start >= 0)) && echo "$start $cnt"
        start=$idx; cnt=1
      fi
      prev=$idx
    done
  done
  ((start >= 0)) && echo "$start $cnt"
  [[ $k != pmic ]] || ((nreg <= 256)) || { hv_log "regmap $d: $nreg registers in one pmic read, refused"; return 1; }
  return 0
}

# hv_rm_exec <dir> <width> < runs: one phone call reading every run with dd
hv_rm_exec() {
  local d="$1" w="$2" runs
  runs="$(tr '\n' ' ' | sed 's/ *$//')"
  [[ -n $runs ]] || return 0
  hv_su 60 "F=$HV_DBG/regmap/$d/registers; set -- $runs; while [ \$# -gt 1 ]; do dd if=\$F bs=$w skip=\$1 count=\$2 2>/dev/null; shift 2; done"
}

# hv_rm_read <index> <outfile>: read one list entry; checks every returned address
hv_rm_read() {
  local i="$1" out="$2" d w runs rc=0
  hv_rm_dirs
  d="$(hv_rm_resolve "$i")"
  if [[ -z $d ]]; then
    hv_index "${out#"$HV_RUN"/}" absent 0 "regmap ${RM_LABEL[i]} (${RM_GLOBS[i]}) not found"
    return 0
  fi
  [[ ${RM_KIND[i]} == codec ]] && HV_FULL_OK+=("$d")
  if ! hv_rm_layout "$i" "$d"; then
    hv_index "${out#"$HV_RUN"/}" error 0 "regmap $d unusable: $(cat "$HV_RUN/layout/$d.bad" 2>/dev/null)"
    return 0
  fi
  mkdir -p "$(dirname "$out")"
  if [[ ${RM_RANGES[i]} == full ]]; then
    hv_su 120 "cat $HV_DBG/regmap/$d/registers" >"$out" 2>"$out.err" || rc=$?
  else
    w="$(cat "$HV_RUN/layout/$d.width")"
    if [[ $HV_DRY == 1 && $w == 0 ]]; then
      hv_index "${out#"$HV_RUN"/}" dry 0 "regmap $d: offsets depend on its range file and line width"
      return 0
    fi
    # shellcheck disable=SC2086
    runs="$(hv_rm_runs "$d" "${RM_KIND[i]}" "${RM_STRIDE[i]}" ${RM_RANGES[i]})" || { hv_index "${out#"$HV_RUN"/}" refused 0 "too many registers"; return 0; }
    printf '%s\n' "$runs" | hv_rm_exec "$d" "$w" | tr -d '\r' >"$out" 2>"$out.err" || rc=$?
    if [[ $HV_DRY != 1 ]]; then
      # every line must carry a wanted address: anything else means misalignment
      local want; want="$(hv_rm_wanted "$i" "$d")"
      if ! awk -v want="$want" 'BEGIN{n=split(want,a," "); for(i=1;i<=n;i++) ok[a[i]]=1}
             { split($0,f,":"); if (!(f[1] in ok)) { print "unexpected line: " $0 > "/dev/stderr"; bad=1 } }
             END{exit bad}' "$out" 2>>"$out.err"; then
        echo misaligned >"$HV_RUN/layout/$d.bad"
        hv_log "regmap $d: unexpected address in output, map disabled for this run"
        rc=9
      fi
    fi
  fi
  [[ -s $out.err ]] || rm -f "$out.err"
  local st=ok; [[ $HV_DRY == 1 ]] && st=dry; [[ $rc != 0 ]] && st=error
  hv_index "${out#"$HV_RUN"/}" "$st" "$(stat -c %s "$out" 2>/dev/null || echo 0)" "regmap $d"
}

# addresses (as printed by the kernel, zero-padded hex) an entry may return
hv_rm_wanted() {
  local i="$1" d="$2" w r lo hi x pad
  w="$(cat "$HV_RUN/layout/$d.width")"; pad=$((w - 1 - 2 - 2))   # pmic: 9-1-2-2 = 4
  [[ -s $HV_RUN/layout/$d.probe ]] && pad="$(cut -d: -f1 <"$HV_RUN/layout/$d.probe" | tr -d '\n' | wc -c)"
  for r in ${RM_RANGES[i]}; do
    lo=$((${r%-*})); hi=$((${r#*-}))
    for ((x = lo; x <= hi; x += RM_STRIDE[i])); do printf "%0${pad}x " "$x"; done
  done
}

# hv_regmaps <outdir> <group>: read every entry of a group
hv_regmaps() {
  local dir="$1" grp="$2" i
  for i in "${!RM_LABEL[@]}"; do
    [[ ,${RM_GROUPS[i]}, == *,"$grp",* ]] || continue
    hv_rm_read "$i" "$dir/regmap-${RM_LABEL[i]}.txt"
  done
}

# ---------------------------------------------------------------- write trace
hv_trace_inst() { echo "$HV_TRACE/instances/$HV_INSTANCE_NAME"; }

hv_trace_start() { # configure (first call), clear and switch on
  [[ -n $HV_TRACE ]] || { hv_log "no tracefs: write trace skipped"; return 1; }
  local T c i e; T="$(hv_trace_inst)"
  # every event off first (an instance left by an earlier run may have others on); an event is
  # switched on only if its filter was accepted (the kernel shows "none" or an error in the
  # filter file when it was not), so a bad filter never leaves an event tracing unfiltered
  c="[ -d $T ] || mkdir $T || exit 3; echo 0 > $T/tracing_on; echo 0 > $T/events/enable; echo $HV_TRACE_KB > $T/buffer_size_kb; echo > $T/trace"
  for i in "${!TR_EVENT[@]}"; do
    e="${TR_EVENT[i]/://}"
    c+="; if [ -d $T/events/$e ]; then"
    if [[ ${TR_FILTER[i]} != - ]]; then
      c+=" echo $(hv_sq "${TR_FILTER[i]}") > $T/events/$e/filter 2>/dev/null; f=\$(cat $T/events/$e/filter 2>/dev/null);"
      c+=" case \"\$f\" in none|*rror*|'') echo badfilter:$e ;; *) echo 1 > $T/events/$e/enable; echo on:$e ;; esac;"
    else c+=" echo 0 > $T/events/$e/filter; echo 1 > $T/events/$e/enable; echo on:$e;"; fi
    c+=" else echo absent:$e; fi"
  done
  c+="; echo 1 > $T/tracing_on"
  hv_su 30 "$c"
}

hv_trace_stop() { # <outfile>: switch off, save buffer and overrun stats, clear
  [[ -n $HV_TRACE ]] || return 0
  local T; T="$(hv_trace_inst)"
  mkdir -p "$(dirname "$1")"
  hv_su 120 "[ -d $T ] || { printf $HV_MARK; exit 0; }; echo 0 > $T/tracing_on; cat $T/trace; for s in $T/per_cpu/cpu*/stats; do [ -f \$s ] && echo \"## \$s\" && grep -E 'overrun|dropped' \$s; done; echo > $T/trace" >"$1" || true
  if [[ $(head -c ${#HV_MARK} "$1" 2>/dev/null) == "$HV_MARK" ]]; then
    hv_index "${1#"$HV_RUN"/}" absent 0 "trace instance missing"; rm -f "$1"
  else
    hv_index "${1#"$HV_RUN"/}" "$([[ $HV_DRY == 1 ]] && echo dry || echo ok)" "$(stat -c %s "$1" 2>/dev/null || echo 0)" "write trace"
  fi
}

# hv_trace_sampler <samples> <interval-s>: while the PC cable is out, nothing can be read over
# adb; so a bounded loop on the phone copies /sys/class/power_supply/*/uevent into the
# instance's trace_marker (RAM, inside the trace instance, like the trace itself) every
# <interval> s. It stops after <samples> rounds or as soon as the instance's tracing_on is 0
# (hv_trace_stop), and writes nothing else. The first round runs before the call returns.
hv_trace_sampler() {
  [[ -n $HV_TRACE ]] || return 1
  local n="$1" s="$2" T M one
  T="$(hv_trace_inst)"; M="$T/trace_marker"
  one="for f in /sys/class/power_supply/*/uevent; do [ -f \$f ] || continue; while read -r l; do echo \"harvest-ps \${f%/uevent} \$l\" >> $M; done < \$f; done"
  hv_su 30 "[ -d $T ] || exit 3; $one; S=; command -v setsid >/dev/null 2>&1 && S=setsid; \$S sh -c 'i=1; while [ \$i -lt $n ]; do sleep $s; [ \"\$(cat $T/tracing_on 2>/dev/null)\" = 1 ] || break; $one; i=\$((i + 1)); done' </dev/null >/dev/null 2>&1 & echo sampler-on"
}

hv_trace_cleanup() { # events off, instance removed (always safe to call)
  [[ -n $HV_TRACE ]] || return 0
  local T; T="$(hv_trace_inst)"
  hv_su 30 "[ -d $T ] || exit 0; echo 0 > $T/tracing_on; echo 0 > $T/events/enable; echo > $T/trace; rmdir $T" >/dev/null 2>&1 || true
  hv_log "trace instance cleaned up"
}

# ---------------------------------------------------------------- snapshots
# hv_snap <outdir-rel> <kinds,comma>: one snapshot. "base" is always included.
hv_snap() {
  local rel="$1" kinds=",base,$2," save="$HV_OUT" D
  HV_OUT="$HV_OUT/$rel"; D="$HV_OUT"; mkdir -p "$D"
  hv_cap time.txt 15 'date -u +%Y-%m-%dT%H:%M:%S.%NZ; cat /proc/uptime'
  hv_cap_file interrupts.txt /proc/interrupts
  hv_cap_file regulator_summary.txt "$HV_DBG/regulator/regulator_summary"
  hv_cap_file clk_summary.txt "$HV_DBG/clk/clk_summary"
  hv_cap_each power_supply.txt 30 '/sys/class/power_supply/*/uevent'
  hv_cap thermal.txt 30 'n=0; for z in /sys/class/thermal/thermal_zone*; do [ -f $z/temp ] || continue; n=1; printf "%s %s %s\n" "${z##*/}" "$(cat $z/type 2>/dev/null)" "$(cat $z/temp 2>/dev/null)"; done; [ $n = 1 ] || printf '"$HV_MARK"
  if [[ $kinds == *,audio,* ]]; then
    hv_cap_file asound-cards.txt /proc/asound/cards
    hv_cap_each asound-pcm-status.txt 30 '/proc/asound/card*/pcm*/sub*/status' '/proc/asound/card*/pcm*/sub*/hw_params'
    if [[ -n $HV_TINYMIX ]]; then hv_cap tinymix.txt 60 "$HV_TINYMIX -D 0 2>&1"
    else hv_index "${D#"$HV_RUN"/}/tinymix.txt" absent 0 "no tinymix"; fi
    hv_cap dapm.txt 90 "if [ -d $HV_DBG/asoc ]; then find $HV_DBG/asoc -path '*dapm*' -type f | while read -r f; do echo \"== \$f\"; cat \"\$f\" 2>&1; done; else printf $HV_MARK; fi"
    hv_cap_each extcon.txt 20 '/sys/class/extcon/*/name' '/sys/class/extcon/*/state'
    hv_cap_cmd dumpsys-audio_flinger.txt 60 dumpsys media.audio_flinger
    hv_regmaps "$D" audio
  fi
  if [[ $kinds == *,power,* ]]; then
    hv_cap_cmd dumpsys-battery.txt 30 dumpsys battery
    hv_cap_file rpm_stats.txt "$HV_DBG/rpm_stats"
    hv_cap_file rpm_master_stats.txt "$HV_DBG/rpm_master_stats"
    hv_cap_file wakeup_sources.txt "$HV_DBG/wakeup_sources"
    hv_cap_file suspend_stats.txt "$HV_DBG/suspend_stats"
    hv_regmaps "$D" power
  fi
  if [[ $kinds == *,usb,* ]]; then
    hv_cap usb-typec.txt 30 'n=0; for f in /sys/class/typec/*/* /sys/class/typec/*/*/* /sys/class/dual_role_usb/*/*; do [ -f "$f" ] || continue; case "$f" in */uevent|*/power/*) continue;; esac; n=1; echo "== $f"; cat "$f" 2>&1; done; [ $n = 1 ] || printf '"$HV_MARK"
    hv_cap usb-devices.txt 30 'n=0; for d in /sys/bus/usb/devices/*; do [ -f $d/idVendor ] || continue; n=1; printf "%s %s:%s %s %s\n" "${d##*/}" "$(cat $d/idVendor)" "$(cat $d/idProduct)" "$(cat $d/speed 2>/dev/null)" "$(cat $d/product 2>/dev/null)"; done; [ $n = 1 ] || printf '"$HV_MARK"
    hv_cap_each usb-extcon.txt 20 '/sys/class/extcon/*/name' '/sys/class/extcon/*/state'
    hv_cap_file mounts.txt /proc/mounts
    hv_cap_cmd sm-disks.txt 30 sm list-disks
    hv_cap_cmd sm-volumes.txt 30 sm list-volumes all
    hv_cap_cmd dumpsys-usb.txt 30 dumpsys usb
    hv_regmaps "$D" usb
  fi
  if [[ $kinds == *,charge,* ]]; then hv_regmaps "$D" charge; fi
  if [[ $kinds == *,sensors,* ]]; then hv_cap_cmd dumpsys-sensorservice.txt 60 dumpsys sensorservice; fi
  if [[ $kinds == *,camera,* ]]; then
    hv_cap_cmd dumpsys-camera.txt 60 dumpsys media.camera
    hv_cap_each leds-flash.txt 20 '/sys/class/leds/*flash*/brightness' '/sys/class/leds/*torch*/brightness' '/sys/class/leds/*flash*/max_brightness' '/sys/class/leds/*torch*/max_brightness'
  fi
  if [[ $kinds == *,haptics,* ]]; then
    hv_cap vibrator-ls.txt 20 'if [ -d /sys/class/leds/vibrator ]; then ls -l /sys/class/leds/vibrator/; else printf '"$HV_MARK"'; fi'
    hv_regmaps "$D" haptics
  fi
  if [[ $kinds == *,display,* ]]; then
    hv_cap_each backlight.txt 20 '/sys/class/backlight/*/brightness' '/sys/class/backlight/*/actual_brightness' '/sys/class/backlight/*/max_brightness'
  fi
  HV_OUT="$save"
}

# ---------------------------------------------------------------- prompts
hv_prompt() { # <text>: print and wait for Enter; returns the typed word (s, r, q or empty)
  local a=""
  printf '\n>>> %s\n    [Enter] = done   s = skip step   q = quit\n' "$1" >&9
  if [[ $HV_DRY == 1 || ${HV_NONINTERACTIVE:-0} == 1 ]]; then echo ""; return 0; fi
  IFS= read -r a || a=q
  echo "$a"
}
