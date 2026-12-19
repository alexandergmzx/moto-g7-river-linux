#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Copy river's root filesystem and /boot, file by file, from the running system over SSH into
# backups/river/<date>-rootfs/. It reads the phone and creates no file there, not even in /tmp.
# Guide: docs/guides/backups.md, "Backing up the root filesystem".
#
# Usage: scripts/river-rootfs-backup.sh --run [--host user@172.16.42.1]
#        scripts/river-rootfs-backup.sh --preflight [--host ...]
#        scripts/river-rootfs-backup.sh --verify <folder>
#
#   --run        check, list the phone's files, copy, list again, compare, write the sums.
#   --preflight  contacts the phone, but only for the first checks (tools, free space).
#   --verify     no phone: check the sums, then read the whole archive again and compare
#                every entry (content sum, owner, mode, xattrs) with the listing.
#
# The result is PRIVATE: it holds the home folder, SSH keys and network passwords. The script
# refuses an output folder that Git does not ignore, and only this PC's user can read it.
# Work happens in <date>-rootfs.partial, renamed only after every check passed. A folder is
# never reused, and a failed one is kept for a look; delete it by hand.
#
# Environment: SSH (default "ssh") lets a test substitute a fake. SUDO_PIN_FILE (default
# ~/.config/nura-river/sudo-pin) holds the phone's sudo password; it goes to sudo on stdin,
# never on a command line.
set -euo pipefail
export LC_ALL=C
umask 077

root="$(cd "$(dirname "$0")/.." && pwd)"
listing_py="$root/scripts/river-rootfs-listing.py"
SSH="${SSH:-ssh}"
SUDO_PIN_FILE="${SUDO_PIN_FILE:-$HOME/.config/nura-river/sudo-pin}"
MARGIN_KB=$((2 * 1024 * 1024))     # tar headers, listings and some room to spare
ARCHIVE=rootfs-and-boot.tar.zst
# Contents left out (the empty folders stay): pseudo-filesystems and volatile folders. Most are
# separate mounts, which --one-file-system skips anyway; the names cover the case they are not.
EXCLUDED=(dev proc run sys tmp var/tmp)

die() { echo "ERROR: $*" >&2; exit 1; }
say() { echo "== $*"; }
usage() { sed -n '3,25s/^# \{0,1\}//p' "$0"; }

mode="" host="user@172.16.42.1" folder=""
while [[ $# -gt 0 ]]; do
  case $1 in
    --run|--preflight) [[ -z $mode ]] || die "one mode only (see --help)"; mode=${1#--}; shift ;;
    --verify) [[ -z $mode ]] || die "one mode only (see --help)"
              [[ $# -ge 2 && -n $2 ]] || die "--verify needs a folder"; mode=verify folder=$2; shift 2 ;;
    --host) [[ $# -ge 2 && -n $2 && $2 != -* ]] || die "--host needs user@address"; host=$2; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) die "unknown argument '$1' (see --help)" ;;
  esac
done
[[ -n $mode ]] || { usage >&2; exit 2; }
for t in zstd tar python3 sha256sum flock; do
  command -v "$t" >/dev/null || die "$t is not installed on this PC"
done

# --- verify (no phone) ---------------------------------------------------------------------
if [[ $mode == verify ]]; then
  [[ -d $folder ]] || die "no folder $folder"
  folder=$(cd "$folder" && pwd)
  [[ $folder != *.partial ]] || die "$folder is an unfinished backup"
  for f in SHA256SUMS listing.jsonl phone-before.lst phone-after.lst; do
    [[ -f $folder/$f ]] || die "$folder has no $f: not a folder made by this script"
  done
  (cd "$folder" && sha256sum -c --quiet --strict SHA256SUMS) || die "a file does not match SHA256SUMS"
  grep -q "  $ARCHIVE\$" "$folder/SHA256SUMS" || die "SHA256SUMS does not cover $ARCHIVE"
  python3 -I "$listing_py" check "$folder" || die "the archive does not match its listing"
  say "verified: $folder"
  exit 0
fi

# --- local checks, before the phone is contacted ---------------------------------------------
exec 9<"$0"; flock -n 9 || die "another copy of this script is running"
# One process talks to the phone at a time, and an unplugged test must not be disturbed.
if busy=$(pgrep -af '(await-unplugged|phone-sudo|watchdog-sudo|bite-sudo)\.py'); then
  die "another program is using the phone:"$'\n'"$busy"
fi
if busy=$(pgrep -af '^([^ ]*/)?ssh .*172\.16\.42\.1'); then
  die "an ssh session to the phone is open:"$'\n'"$busy"
fi
base="$root/backups/river"
mkdir -p "$base"
day=$(TZ=America/Mexico_City date +%F)
name="$day-rootfs" n=1
while [[ -e $base/$name || -e $base/$name.partial ]]; do n=$((n + 1)); name="$day-rootfs-$n"; done
for p in "$base/$name/$ARCHIVE" "$base/$name.partial/$ARCHIVE"; do
  git -C "$root" check-ignore -q "$p" || die "Git does not ignore $p: refusing to put private data there"
done
[[ -r $SUDO_PIN_FILE ]] || die "cannot read the sudo password file ($SUDO_PIN_FILE)"
[[ $(stat -Lc %a "$SUDO_PIN_FILE") == [0-7]00 ]] || die "$SUDO_PIN_FILE must be readable by you only (chmod 600)"

# --- the phone -------------------------------------------------------------------------------
# ServerAlive: a dead cable or a sleeping phone ends the copy after a minute instead of hanging.
ssh_opts=(-o BatchMode=yes -o ConnectTimeout=10 -o ServerAliveInterval=15 -o ServerAliveCountMax=4
          -o LogLevel=ERROR -o "UserKnownHostsFile=$root/devices/river/.known_hosts" -o IdentitiesOnly=yes)
sq() { printf "'%s'" "${1//\'/\'\\\'\'}"; }          # quote for the phone's shell
as_user() { "$SSH" "${ssh_opts[@]}" "$host" "sh -c $(sq "$1")" </dev/null; }
as_root() { "$SSH" "${ssh_opts[@]}" "$host" "sudo -S -p '' sh -c $(sq "$1")" <"$SUDO_PIN_FILE"; }

say "asking the phone (read only)"
# shellcheck disable=SC2016  # expanded on the phone
info=$(as_user '
export LC_ALL=C
echo "kernel $(uname -r)"
echo "tar $(tar --version 2>&1 | head -n 1)"
for t in find xargs stat; do command -v $t >/dev/null || echo "missing $t"; done
echo "rootdev $(stat -c %d /)"
echo "bootdev $(stat -c %d /boot)"
echo "rootdf $(df -Pk / | tail -n 1)"
echo "bootdf $(df -Pk /boot | tail -n 1)"
sed "s/^/mount /" /proc/mounts
echo "cmdline $(cat /proc/cmdline)"
echo end') || die "ssh to $host failed (phone booted? USB network up? host key known?)"
[[ ${info##*$'\n'} == end ]] || die "the phone's answer was cut short"
get() { sed -n "s/^$1 //p" <<<"$info" | head -n 1; }
[[ $(get tar) == *"GNU tar"* ]] || die "the phone's tar is not GNU tar ('$(get tar)'): xattrs would be lost"
[[ -z $(get missing) ]] || die "the phone has no $(get missing)"
read -r _ _ root_kb _ <<<"$(get rootdf)"        # device, size, used, free
read -r _ _ boot_kb _ <<<"$(get bootdf)"
[[ $root_kb =~ ^[0-9]+$ && $boot_kb =~ ^[0-9]+$ ]] || die "cannot read the used space on the phone"
members=. need_kb=$((root_kb + MARGIN_KB))
if [[ $(get bootdev) != "$(get rootdev)" ]]; then members=". boot"; need_kb=$((need_kb + boot_kb)); fi

# Real filesystems mounted elsewhere are not in this backup: say so. /run holds the read-only
# firmware partitions, which scripts/backup-modem.sh covers.
skipped=$(sed -n 's/^mount //p' <<<"$info" | awk '
  $3 ~ /^(autofs|binfmt_misc|bpf|cgroup2?|configfs|debugfs|devpts|devtmpfs|efivarfs|fusectl|hugetlbfs|mqueue|nsfs|proc|pstore|ramfs|securityfs|selinuxfs|sysfs|tmpfs|tracefs)$/ { next }
  $2 == "/" || $2 == "/boot" || $2 ~ /^\/(run|dev|proc|sys)\// { next }
  { print $2 " (" $3 ")" }')
[[ -z $skipped ]] || printf 'NOTE: mounted separately, NOT in this backup:\n%s\n' "$skipped"

free_kb=$(df -Pk "$base" | awk 'END { print $4 }')
[[ $free_kb =~ ^[0-9]+$ ]] || die "cannot read the free space of $base"
say "used on the phone: $((root_kb / 1024)) MB + /boot $((boot_kb / 1024)) MB; free here: $((free_kb / 1024)) MB"
# Counted uncompressed, so a run that passes cannot fill the disk.
[[ $free_kb -ge $need_kb ]] || die "not enough free space here: $((need_kb / 1024)) MB wanted"
if [[ $mode == preflight ]]; then say "preflight passed; nothing copied"; exit 0; fi

work="$base/$name.partial"
mkdir "$work"
on_exit() {
  local rc=$?
  [[ -z ${work:-} || ! -d $work ]] || echo "NOT a usable backup, kept for a look: $work" >&2
  return "$rc"
}
trap on_exit EXIT
trap 'echo "interrupted" >&2; exit 130' INT TERM HUP

started=$(date -u +%FT%TZ)
printf '%s\n' "$info" >"$work/phone-info.txt"
printf '%s\n' "${EXCLUDED[@]}" >"$work/excluded.txt"

# One record per entry, ended by "//" and a newline: no path has "//" in it, so names with
# newlines or any other byte stay readable. A file may vanish between find and stat.
list_phone() {
  as_root "export LC_ALL=C; cd / || exit 9
    for m in $members; do
      find \$m -xdev -print0 | xargs -0 stat -c '%f %u %g %s %Y %Z %i %n//'
    done
    echo end//" >"$work/$1.lst" 2>"$work/$1-stderr.txt" ||
    die "listing the phone's files failed: $(head -n 3 "$work/$1-stderr.txt")"
  [[ $(tail -n 1 "$work/$1.lst") == end// ]] || die "the list of the phone's files was cut short"
  # A vanished file is normal. Any other message means that part of the list may be missing.
  if odd=$(grep -aE '^(find|xargs|stat|sh): ' "$work/$1-stderr.txt" | grep -av ': No such file or directory$'); then
    die "the list of the phone's files is incomplete: $(head -n 3 <<<"$odd")"
  fi
}
say "listing the phone's files"
list_phone phone-before

excludes=""
for x in "${EXCLUDED[@]}"; do excludes+=" --exclude='./$x/*'"; done
say "copying (about 6 minutes for 7 GB); keep the cable in"
set +e
# --atime-preserve=system: reading leaves no new access times on the phone's files.
as_root "export LC_ALL=C; cd / || exit 9
  keep=
  inhibit='systemd-inhibit --what=sleep:idle --who=river-rootfs-backup --why=backup --mode=block'
  if \$inhibit true >/dev/null 2>&1; then keep=\$inhibit; fi
  \$keep tar --one-file-system --numeric-owner --xattrs --xattrs-include='*' --acls --format=posix \
    --atime-preserve=system --anchored$excludes -cf - $members
  rc=\$?; echo \"river-rootfs-backup: tar exit \$rc\" >&2; exit \$rc" \
  2>"$work/tar-stderr.txt" | zstd -T0 -q -o "$work/$ARCHIVE"
rc=("${PIPESTATUS[@]}")
set -e
[[ ${rc[1]} == 0 ]] || die "zstd failed (exit ${rc[1]}): disk full?"
# The line comes from the phone after tar ended. Without it the stream was cut, whatever the
# exit code says.
grep -qx "river-rootfs-backup: tar exit ${rc[0]}" "$work/tar-stderr.txt" ||
  die "the copy was cut short (ssh exit ${rc[0]}, tar never reported its end)"
# GNU tar: 1 = some files changed while being read, 2 = a real error.
[[ ${rc[0]} == 0 || ${rc[0]} == 1 ]] || die "tar failed on the phone (exit ${rc[0]}): $(head -n 3 "$work/tar-stderr.txt")"
if odd=$(grep -a '^tar: ' "$work/tar-stderr.txt" | grep -avE \
  ': (file changed as we read it|File removed before we read it|socket ignored|file is on a different filesystem; not dumped|File shrank by [0-9]+ bytes?; padding with zeros)$'); then
  die "tar reported something unexpected: $(head -n 3 <<<"$odd")"
fi

say "listing the phone's files again"
list_phone phone-after
ended=$(date -u +%FT%TZ)
say "done with the phone; reading the archive back"

summary=$(python3 -I "$listing_py" make "$work") || die "the archive failed its checks"
# A second reader, and the plain listing that the restore-image comparison uses.
zstd -dcq -- "$work/$ARCHIVE" | TZ=UTC tar -tv --numeric-owner -f - >"$work/listing.txt" ||
  die "tar cannot read the archive to its end"
[[ $(wc -l <"$work/listing.txt") == "$(wc -l <"$work/listing.jsonl")" ]] ||
  die "listing.txt and listing.jsonl have different numbers of entries"

cat >"$work/README.txt" <<EOT
PRIVATE: holds the home folder, SSH keys and network passwords. Never share or commit it.

Root filesystem and /boot of river, file by file, copied over SSH from the running system by
scripts/river-rootfs-backup.sh, $started to $ended, kernel $(get kernel).
It is for restoring files or building a restore image; it is not a partition image.

$ARCHIVE   "./..." is the root filesystem; "boot/..." is /boot when that is
    its own filesystem (this copy: $members)
listing.jsonl      one JSON object per entry: owner, mode, size, time, SHA-256, xattrs, capabilities
listing.txt        tar -tv --numeric-owner, times in UTC
phone-before.lst, phone-after.lst   find + stat on the phone, before and after the copy
differences.txt    what changed on the phone during the copy, and sockets (never archived)
excluded.txt       folders whose contents were left out
phone-info.txt, tar-stderr.txt, *-stderr.txt   what the phone said
Other filesystems not in this copy: ${skipped:-none}

$summary
Check again: scripts/river-rootfs-backup.sh --verify backups/river/$name
EOT
(cd "$work" && files=(*) && sha256sum -- "${files[@]}" >SHA256SUMS)
(cd "$work" && sha256sum -c --quiet --strict SHA256SUMS) || die "the sums do not match what was written"
chmod 400 "$work"/*
sync -f "$work/$ARCHIVE"
mv -nT "$work" "$base/$name"
[[ ! -e $work ]] || die "could not rename $work"
say "$summary"
say "backup ready (PRIVATE, $(du -sh "$base/$name" | cut -f1)): $base/$name"
