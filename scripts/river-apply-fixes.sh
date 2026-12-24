#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Re-apply the four river fixes (devices/river/fixes/README.md) to a running Nura
# over SSH, for example after a re-flash. Only files on the root filesystem
# change; no partition is written and fastboot is never used.
#
# Usage: scripts/river-apply-fixes.sh [--check|--upgrade-check] [--host user@172.16.42.1]
#
#   --check  read-only: report each fix as present, missing or unknown; no sudo. Then
#            whether a package upgrade and a reboot are safe: the boot menu still starts
#            the daily kernel, the kernel package is held, which upgrades are pending.
#            Exit 0 whatever it found, as long as the phone answered.
#   --upgrade-check  the same report, but exit 3 when it says STOP. For the drill in
#            docs/guides/upgrading-river.md; it never upgrades anything.
#   (none)   for each missing fix: show the exact commands, ask y/N, run them,
#            then check that fix again. Ends with "reboot needed" if anything changed.
#
# Sudo on the phone asks for the user's PIN. It is read once from the terminal,
# kept only in this shell's memory, never shown, never put on a command line,
# and fed to `sudo -S` on stdin.
#
# Environment: SSH (default "ssh") lets a test substitute a fake.
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
SSH="${SSH:-ssh}"
die() { echo "ERROR: $*" >&2; exit 1; }
usage() { sed -n '3,23s/^# \{0,1\}//p' "$0"; }

check_only=0 stop_exit=0
host="user@172.16.42.1"
while [[ $# -gt 0 ]]; do
  case $1 in
    --check) check_only=1; shift ;;
    --upgrade-check) check_only=1 stop_exit=3; shift ;;
    --host) [[ $# -ge 2 && -n $2 ]] || die "--host needs user@address"; host=$2; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) die "unknown argument '$1' (see --help)" ;;
  esac
done

dev="$root/devices/river"
known_hosts="$dev/.known_hosts"
ssh_opts=(-o BatchMode=yes -o ConnectTimeout=10 -o "UserKnownHostsFile=$known_hosts" -o IdentitiesOnly=yes)
[[ -f $known_hosts ]] || echo "warning: $known_hosts does not exist; ssh will refuse the unknown host key" >&2

# --- what "present" means ------------------------------------------------------
KREL=7.1.3-msm8953
NV_SRC=/run/msm-firmware-loader/mnt/vendor_a/etc/wifi/WCNSS_qcom_wlan_nv.bin
NV_DST=/lib/firmware/qcom/msm8953/motorola/river/WCNSS_qcom_wlan_nv.bin
RMTFS_LOCAL="$dev/fixes/rmtfs-slot.conf"
RMTFS_DST=/etc/systemd/system/rmtfs.service.d/slot.conf
TQ_UNIT=tqftpserv-populate-readwrite.service
TQ_DIR=/var/lib/tqftpserv
DTB_DST=/boot/sdm632-motorola-river.dtb
# boot-deploy copies this one over $DTB_DST whenever mkinitfs runs (firmware, udev,
# deviceinfo or kernel upgrades), so it must hold the patched dtb too.
DTB_SRC=/boot/dtbs/qcom/sdm632-motorola-river.dtb
DTB_LOCAL="$root/artifacts/river/sdm632-motorola-river.himax-hx83112a.dtb"
KO_LOCAL="$root/artifacts/river/himax_hx83112b-$KREL.ko"
KO_DST="/lib/modules/$KREL/updates/himax_hx83112b.ko"

[[ -f $RMTFS_LOCAL ]] || die "missing $RMTFS_LOCAL"
rmtfs_want=$(sha256sum "$RMTFS_LOCAL" | cut -d' ' -f1)
sums="$root/artifacts/SHA256SUMS"
[[ -f $sums ]] || die "missing $sums"
sum_of() { awk -v f="$1" '$2==f || $2=="*"f {print $1}' "$sums"; }
dtb_want=$(sum_of river/sdm632-motorola-river.himax-hx83112a.dtb)
ko_want=$(sum_of "river/himax_hx83112b-$KREL.ko")
[[ -n $dtb_want && -n $ko_want ]] || die "artifacts/SHA256SUMS lacks the river dtb or module entry"

# --- remote helpers --------------------------------------------------------------
# Single-quote a string for the phone's POSIX shell.
sq() { printf "'%s'" "${1//\'/\'\\\'\'}"; }
rsh() { "$SSH" "${ssh_opts[@]}" "$host" "$@"; }

# Read-only probe, POSIX sh (the phone's /bin/sh may be busybox ash).
# Prints key=value; a hash, or "missing" / "unreadable" / "unknown".
probe_script() {
  cat <<EOF
h() { if [ -r "\$1" ] && [ -f "\$1" ]; then sha256sum "\$1" | cut -d' ' -f1;
      elif [ -e "\$1" ]; then echo unreadable;
      elif [ -x "\$(dirname "\$1")" ] || [ ! -e "\$(dirname "\$1")" ]; then echo missing;
      else echo unknown; fi; }
echo "uname=\$(uname -r)"
echo "nv_src=\$(h $NV_SRC)"
echo "nv_dst=\$(h $NV_DST)"
echo "rmtfs=\$(h $RMTFS_DST)"
if systemctl cat $TQ_UNIT >/dev/null 2>&1; then echo tq_unit=yes; else echo tq_unit=no; fi
echo "tq_enabled=\$(systemctl is-enabled $TQ_UNIT 2>/dev/null | head -n1)"
if [ -d $TQ_DIR/mot_rfs ]; then echo tq_mot_rfs=yes;
elif [ ! -e $TQ_DIR ] || [ -x $TQ_DIR ]; then echo tq_mot_rfs=no;
else echo tq_mot_rfs=unknown; fi
echo "dtb=\$(h $DTB_DST)"
echo "dtb_orig=\$(h $DTB_DST.orig)"
echo "dtbsrc=\$(h $DTB_SRC)"
echo "dtbsrc_orig=\$(h $DTB_SRC.orig)"
echo "ko=\$(h $KO_DST)"
echo "modules=\$(for d in /lib/modules/*; do [ -d "\$d" ] && printf '%s ' "\${d##*/}"; done)"
EOF
}

declare -A P
probe() {
  local out k v
  out=$(rsh 'sh -s' <<<"$(probe_script)") || die "ssh to $host failed (phone booted? USB network up? key in authorized_keys? host key in $known_hosts?)"
  P=()
  while IFS='=' read -r k v; do [[ -n $k ]] && P[$k]=$v; done <<<"$out"
  [[ -n ${P[uname]:-} ]] || die "unexpected probe output from $host"
}

# status <n> -> sets st (present|missing|unknown|refused) and why
status() {
  st=missing; why=""
  case $1 in
    1)
      case ${P[nv_src]} in
        missing|unreadable|unknown) st=unknown; why="source $NV_SRC is ${P[nv_src]} (msm-firmware-loader not mounted?)" ;;
        *) [[ ${P[nv_dst]} == "${P[nv_src]}" ]] && st=present || why="$NV_DST is ${P[nv_dst]:0:16}, source ${P[nv_src]:0:16}" ;;
      esac ;;
    2)
      [[ ${P[rmtfs]} == "$rmtfs_want" ]] && st=present || why="$RMTFS_DST is ${P[rmtfs]:0:16}, want ${rmtfs_want:0:16}" ;;
    3)
      if [[ ${P[tq_enabled]} == enabled || ${P[tq_mot_rfs]} == yes ]]; then st=present
      elif [[ ${P[tq_unit]} == no ]]; then st=refused; why="$TQ_UNIT does not exist on the phone"
      else why="$TQ_UNIT is '${P[tq_enabled]:-?}', $TQ_DIR/mot_rfs: ${P[tq_mot_rfs]}"; fi ;;
    4)
      # Folders of self-built test kernels (7.1.3-river1-g..., booted from RAM only, see
      # docs/guides/custom-kernel.md) are not a pending package upgrade: leave them out.
      local mods= m
      for m in ${P[modules]:-}; do [[ $m == *-river[0-9]* ]] || mods+="${mods:+ }$m"; done
      if [[ ${P[uname]} != "$KREL" ]]; then
        st=refused; why="phone runs ${P[uname]}, module was built for $KREL: rebuild it (docs/guides/building-the-touch-module.md)"
      elif [[ $mods != "$KREL" ]]; then
        # Another kernel is installed (an upgrade waiting for a reboot): its stock dtb may
        # already be in $DTB_DST, and the patched dtb and module are for $KREL only.
        st=refused; why="/lib/modules holds '${mods:-nothing}', not only $KREL: a kernel upgrade is pending; reboot, then rebuild the dtb and module for the new kernel"
      elif [[ ${P[dtb]} != "$dtb_want" && ! ${P[dtb]} =~ ^([0-9a-f]{64}|missing)$ ]]; then
        st=refused; why="$DTB_DST is ${P[dtb]}"
      elif [[ ${P[dtb]} != "$dtb_want" && ! ${P[dtb_orig]} =~ ^([0-9a-f]{64}|missing)$ ]]; then
        st=refused; why="$DTB_DST.orig is ${P[dtb_orig]}"
      elif [[ ${P[dtbsrc]} != "$dtb_want" && ! ${P[dtbsrc]} =~ ^([0-9a-f]{64}|missing)$ ]]; then
        st=refused; why="$DTB_SRC is ${P[dtbsrc]}"
      elif [[ ${P[dtb]} == "$dtb_want" && ${P[dtbsrc]} == "$dtb_want" && ${P[ko]} == "$ko_want" ]]; then st=present
      else
        [[ ${P[dtb]} == "$dtb_want" ]] || why+="dtb is ${P[dtb]:0:16}, want ${dtb_want:0:16}; "
        [[ ${P[dtbsrc]} == "$dtb_want" ]] || why+="$DTB_SRC is ${P[dtbsrc]:0:16} (an upgrade would revert touch); "
        [[ ${P[ko]} == "$ko_want" ]] || why+="module is ${P[ko]:0:16}, want ${ko_want:0:16}"
      fi ;;
  esac
}

names=([1]="Wi-Fi NV file" [2]="rmtfs slot drop-in" [3]="tqftpserv per-phone files" [4]="touch (Himax dtb + module)")
report() {
  status "$1"
  printf '%s. %-28s %-8s %s\n' "$1" "${names[$1]}" "$st" "$why"
}

probe
echo "river at $host, kernel ${P[uname]}"
for n in 1 2 3 4; do report "$n"; done
echo "Note (fix 3): $TQ_UNIT runs only once (it leaves a readwrite_ready marker)."
echo "              The old manual method was: cp -a /run/msm-firmware-loader/mnt/persist/rfs/msm/mpss/. $TQ_DIR/"

# --- before and after a package upgrade (read-only) ----------------------------------
# Packages that trigger mkinitfs make boot-deploy write extlinux.conf anew, with only
# Nura's entry (docs/guides/upgrading-river.md). lk2nd then starts Nura's kernel.
DAILY=riverX15                    # label of the daily kernel in the boot menu
KPKG=linux-postmarketos-qcom-msm8953
KPKG_VER=7.1.3-r2                 # the version that fix 4's dtb and module belong to
MENU=/boot/extlinux/extlinux.conf

# Prints key=value like probe_script; "pending" comes once per package.
upgrade_script() {
  cat <<EOF
m=$MENU
if [ -r \$m ]; then
  echo "menu=\$(sha256sum \$m | cut -d' ' -f1)"
  echo "default=\$(awk 'tolower(\$1) == "default" { printf "%s%s", s, \$2; s = " " }' \$m)"
  echo "label=\$(awk 'tolower(\$1) == "label" && \$2 == "$DAILY"' \$m | grep -c .)"
elif [ -e \$m ]; then echo menu=unreadable
else echo menu=missing; fi
echo "kinst=\$(apk info -e -v $KPKG 2>/dev/null | head -n1)"
if [ -r /etc/apk/world ]; then
  echo "kworld=\$(tr -s ' ' '\n' </etc/apk/world | grep '^$KPKG\([^a-z0-9-]\|\$\)' | tr '\n' ' ')"
else echo kworld=unreadable; fi
i=\$(ls -t /var/cache/apk/*INDEX* /etc/apk/cache/*INDEX* 2>/dev/null | head -n1)
[ -n "\$i" ] && echo "index=\$(( (\$(date +%s) - \$(stat -c %Z "\$i")) / 3600 ))"
if l=\$(apk version -l '<' 2>/dev/null); then
  echo "\$l" | awk '\$2 == "<" { print \$1, \$3 }' | while read -r p v; do
    n=\$(echo "\$p" | sed 's/-[0-9][^-]*-r[0-9]*\$//')
    b=-
    # the folders that trigger mkinitfs, and so boot-deploy; a new postmarketos-mkinitfs runs
    # its own trigger, though it owns no file in them
    [ "\$n" = postmarketos-mkinitfs ] && b=boot
    apk info -L "\$n" 2>/dev/null </dev/null | grep -qE '^/?((usr/)?lib/firmware|usr/lib/(udev|systemd/boot)|usr/libexec/pmos-tests-initramfs|usr/share/(deviceinfo|kernel|mkinitfs|mkinitfs-triggers|plymouth))/' && b=boot
    echo "pending=\$n \$p \$v \$b"
  done
  echo list=done
fi
EOF
}

# Prints the report; returns 1 when an upgrade or a reboot should not go ahead.
upgrade_report() {
  local out k v n p b want bad=0
  local -a pend=()
  local -A U=()
  line() { printf '%-31s %-8s %s\n' "$1" "$2" "$3"; [[ $2 == STOP ]] && bad=1; return 0; }
  echo
  echo "Upgrade check (read-only):"
  if ! out=$(rsh 'sh -s' <<<"$(upgrade_script)"); then
    line "upgrade check" STOP "the phone did not answer"; return 1
  fi
  while IFS='=' read -r k v; do
    if [[ $k == pending ]]; then pend+=("$v"); elif [[ -n $k ]]; then U[$k]=$v; fi
  done <<<"$out"

  want=$(sum_of "river/$DAILY/boot/extlinux.conf")
  case ${U[menu]:-unknown} in
    missing|unreadable|unknown) line "boot menu default" STOP "$MENU is ${U[menu]:-unknown}" ;;
    *)
      if [[ ${U[default]:-} != "$DAILY" ]]; then
        line "boot menu default" STOP "it is '${U[default]:-none}', want $DAILY: do not reboot, put the menu file back"
      elif [[ ${U[label]:-0} != 1 ]]; then
        line "boot menu default" STOP "default $DAILY, but ${U[label]:-0} entries have that label: do not reboot"
      else line "boot menu default" ok "$DAILY"; fi
      if [[ -z $want ]]; then line "boot menu content" STOP "artifacts/SHA256SUMS has no sum for $DAILY's menu file"
      elif [[ ${U[menu]} == "$want" ]]; then line "boot menu content" ok "${want:0:16}"
      else line "boot menu content" STOP "$MENU is ${U[menu]:0:16}, want ${want:0:16}: do not reboot, put the menu file back"; fi ;;
  esac

  v=${U[kworld]:-}; v=${v% }
  if [[ ${U[kinst]:-} != "$KPKG-$KPKG_VER" ]]; then
    line "kernel package held" STOP "installed: '${U[kinst]:-unknown}', want $KPKG-$KPKG_VER"
  elif [[ $v == "$KPKG=$KPKG_VER" ]]; then line "kernel package held" ok "$KPKG_VER"
  else line "kernel package held" STOP "/etc/apk/world has '${v:-no entry}'; hold it: sudo apk add '$KPKG=$KPKG_VER'"; fi

  if [[ ${U[list]:-} != done ]]; then line "pending upgrades" STOP "apk could not list them"
  elif [[ -z ${U[index]:-} ]]; then line "pending upgrades" STOP "no package index on the phone: sudo apk update"
  else
    k=
    for v in "${pend[@]}"; do [[ $v == linux-postmarketos-* ]] && k+="${k:+, }${v%% *}"; done
    if [[ -n $k ]]; then line "pending upgrades" STOP "${#pend[@]}, the kernel among them ($k): do not upgrade"
    else line "pending upgrades" ok "${#pend[@]}, no kernel"; fi
    for v in "${pend[@]}"; do
      read -r n p v b <<<"$v"
      echo "  $p -> $v$([[ $b == boot ]] && echo "   (rewrites the boot menu)")"
    done
    (( U[index] < 4 )) || echo "  Note: this list is ${U[index]} h old; 'sudo apk update' refreshes it."
  fi
  if [[ $bad == 1 ]]; then echo "Upgrade check: STOP"; return 1; fi
  echo "Upgrade check: OK"
}

if [[ $check_only == 1 ]]; then
  upgrade_report || exit "$stop_exit"
  exit 0
fi

# --- apply -----------------------------------------------------------------------
[[ -r /dev/tty ]] || die "applying fixes needs a terminal for the y/N questions and the PIN"
PIN=""; stage=""; changed=0
cleanup() {
  PIN=""
  if [[ -n $stage ]]; then rsh "rm -rf $(sq "$stage")" </dev/null || true; fi
}
trap cleanup EXIT

ask() { local a; read -r -p "$1 [y/N] " a </dev/tty; [[ $a == y || $a == Y ]]; }
need_pin() {
  [[ -n $PIN ]] && return 0
  IFS= read -rs -p "Phone sudo PIN for $host (not stored): " PIN </dev/tty; echo >&2
  [[ -n $PIN ]] || die "empty PIN"
  sudo_sh true || { PIN=""; die "sudo on the phone refused the PIN (or sudo there lacks -S)"; }
}
# Run one shell command as root on the phone. The PIN goes to sudo on stdin;
# -k ignores cached credentials so sudo always consumes it.
sudo_sh() {
  printf '%s\n' "$PIN" | rsh "sudo -S -k -p '' sh -c $(sq "$1")"
}
# Copy a local file into the phone's staging dir (as the login user) and verify it.
upload() {
  local file=$1 name=$2 want got
  want=$(sha256sum "$file" | cut -d' ' -f1)
  rsh "cat > $(sq "$stage/$name")" <"$file" || die "upload of $name failed"
  got=$(rsh "sha256sum $(sq "$stage/$name")" </dev/null | cut -d' ' -f1)
  [[ $got == "$want" ]] || die "$name changed in transit ($got != $want)"
}
make_stage() {
  [[ -n $stage ]] && return 0
  stage=$(rsh 'mktemp -d /tmp/river-fixes.XXXXXX' </dev/null) || die "cannot create a staging dir on the phone"
  [[ $stage == /tmp/river-fixes.* ]] || die "unexpected staging dir '$stage'"
}
verify_local() {
  local file=$1 want=$2 got
  [[ -f $file ]] || die "missing $file"
  got=$(sha256sum "$file" | cut -d' ' -f1)
  [[ $got == "$want" ]] || die "$file does not match artifacts/SHA256SUMS ($got)"
}

# Show the commands, ask, run, re-check.
apply() {
  local n=$1; shift
  local cmd
  echo
  echo "== Fix $n: ${names[$n]} =="
  echo "Commands, run as root on the phone with sudo:"
  for cmd in "$@"; do echo "  $cmd"; done
  ask "Apply fix $n?" || { echo "Skipped."; return 0; }
  need_pin
  for cmd in "$@"; do sudo_sh "$cmd" </dev/null || die "fix $n: command failed: $cmd"; done
  changed=1
  probe; report "$n"
  [[ $st == present ]] || die "fix $n still not present after applying it"
}

for n in 1 2 3 4; do
  status "$n"
  [[ $st == present ]] && continue
  case $n in
    1)
      [[ $st == unknown ]] && { echo; echo "Fix 1 not applied: $why"; continue; }
      apply 1 "install -Dm644 $NV_SRC $NV_DST" ;;
    2)
      make_stage; upload "$RMTFS_LOCAL" rmtfs-slot.conf
      echo; echo "Drop-in content (devices/river/fixes/rmtfs-slot.conf):"; sed 's/^/  | /' "$RMTFS_LOCAL"
      apply 2 "install -Dm644 $stage/rmtfs-slot.conf $RMTFS_DST" "systemctl daemon-reload" ;;
    3)
      if [[ $st == refused ]]; then
        echo; echo "Fix 3 not applied: $why. Manual method (see fixes/README.md):"
        echo "  mkdir -p $TQ_DIR && cp -a /run/msm-firmware-loader/mnt/persist/rfs/msm/mpss/. $TQ_DIR/"
        continue
      fi
      apply 3 "systemctl enable $TQ_UNIT" ;;
    4)
      [[ $st == refused ]] && { echo; echo "Fix 4 not applied: $why"; continue; }
      verify_local "$DTB_LOCAL" "$dtb_want"
      verify_local "$KO_LOCAL" "$ko_want"
      cmds=()
      if [[ ${P[dtb]} != "$dtb_want" ]]; then
        make_stage; upload "$DTB_LOCAL" river.dtb
        # Keep every stock dtb: the first one as .orig, any other one (for example from a
        # kernel package upgrade) as .orig.<first 12 hex of its SHA-256>.
        if [[ ${P[dtb]} != missing ]]; then
          if [[ ${P[dtb_orig]} == missing ]]; then
            cmds+=("cp -a $DTB_DST $DTB_DST.orig")
          elif [[ ${P[dtb]} != "${P[dtb_orig]}" ]]; then
            cmds+=("cp -a $DTB_DST $DTB_DST.orig.${P[dtb]:0:12}")
          fi
        fi
        cmds+=("install -m644 $stage/river.dtb $DTB_DST")
      fi
      if [[ ${P[dtbsrc]} != "$dtb_want" ]]; then
        make_stage; upload "$DTB_LOCAL" river.dtb
        if [[ ${P[dtbsrc]} != missing && ${P[dtbsrc_orig]} == missing ]]; then
          cmds+=("cp -a $DTB_SRC $DTB_SRC.orig")
        elif [[ ${P[dtbsrc]} != missing && ${P[dtbsrc]} != "${P[dtbsrc_orig]}" ]]; then
          cmds+=("cp -a $DTB_SRC $DTB_SRC.orig.${P[dtbsrc]:0:12}")
        fi
        cmds+=("install -m644 $stage/river.dtb $DTB_SRC")
      fi
      if [[ ${P[ko]} != "$ko_want" ]]; then
        make_stage; upload "$KO_LOCAL" himax_hx83112b.ko
        cmds+=("install -Dm644 $stage/himax_hx83112b.ko $KO_DST" "depmod -a")
      fi
      apply 4 "${cmds[@]}" ;;
  esac
done

echo
if [[ $changed == 1 ]]; then
  echo "reboot needed"
else
  echo "Nothing changed."
fi
