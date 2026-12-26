# SPDX-License-Identifier: MIT
# Shared by river-packages.sh and river-apps.sh, sourced from the root of the repository. Sourcing it takes the
# phone lock and stops (exit 3) unless the phone answers, runs the daily kernel and nobody else uses it.
# Then: phone COMMAND, as_root COMMAND, sq STRING, backup, battery, upgrade_check, halt.
# Environment: SSH and SUDO_PIN_FILE, see river-packages.sh.
SSH="${SSH:-ssh}"
SUDO_PIN_FILE="${SUDO_PIN_FILE:-$HOME/.config/nura-river/sudo-pin}"
host=user@172.16.42.1
DAILY=riverX18
BACKUP_DAYS=3
lock=build/river-charge-own/state/lock            # shared with the charging kit: one phone, one user
halt() { echo "STOP: $*" >&2; exit 3; }
opts=(-o BatchMode=yes -o ConnectTimeout=5 -o ServerAliveInterval=5 -o ServerAliveCountMax=3
      -o StrictHostKeyChecking=yes -o UpdateHostKeys=no -o UserKnownHostsFile=devices/river/.known_hosts)
sq() { printf "'%s'" "${1//\'/\'\\\'\'}"; }
phone() { "$SSH" "${opts[@]}" "$host" "$1" </dev/null; }
as_root() { "$SSH" "${opts[@]}" "$host" "sudo -S -p '' sh -c $(sq "$1")" <"$SUDO_PIN_FILE"; }
[[ -r $SUDO_PIN_FILE ]] || die "cannot read the sudo password file ($SUDO_PIN_FILE)"

mkdir -p "${lock%/*}"
# A caller that holds the lock for several commands passes it on as file descriptor 9
[[ /proc/$$/fd/9 -ef $lock ]] || exec 9>"$lock"
flock -n 9 || halt "another command holds the phone ($lock)"

# --- may the phone be used? ---------------------------------------------------------------------
busy=""
while read -r pid cmd; do
  # Only runs of this repository: a script's tests may run a copy of it from another folder
  script=$(grep -oE '[^ ]*(build/(river[^ /]*|handson|roadmap)/[^ ]*\.(sh|py)|scripts/river-rootfs-backup\.sh)' <<<"$cmd" | head -n1)
  [[ ! $script =~ /(build|build-modules?|pack-acceptance)\.sh$ ]] || continue
  [[ $script == /* ]] || script=$(readlink "/proc/$pid/cwd" || echo "$PWD")/$script
  [[ $(realpath -m "$script") != "$PWD"/* ]] || busy=$cmd
done < <(pgrep -af '^([^ ]*/)?((ba|da)?sh|python3)( -[^ ]+)* ([^ ]*/)?(build/(river[^ /]*|handson|roadmap)/[^ ]*\.(sh|py)|scripts/river-rootfs-backup\.sh)' || true)
[[ -z $busy ]] || halt "another phone run is active: ${busy:0:100}"
if ! state=$(phone 'uname -r
  for m in qcom_smbx river_pmi632_wdog_cutoff river_pmi632_charge_reset; do [ -d /sys/module/$m ] && echo "module $m"; done
  for u in /run/systemd/transient/river-*.service /run/systemd/transient/x1[34]-*.service; do
    u=${u##*/}; case $u in *"*"*|river-usb-awake.service|river-apps-*) continue ;; esac
    systemctl is-active --quiet "$u" && echo "unit $u"
  done
  echo answered'); then halt "the phone did not answer"; fi
[[ $state == *answered ]] || halt "the phone did not answer"
[[ $(head -n1 <<<"$state")- == *-"$DAILY"-* ]] || halt "the phone runs $(head -n1 <<<"$state"), not $DAILY"
extra=$(sed '1d;$d' <<<"$state" | xargs)
[[ -z $extra ]] || halt "busy on the phone: $extra"

backup() { # a finished backup of the root filesystem, at most BACKUP_DAYS old
  local newest age
  newest=$(find backups/river -maxdepth 1 -type d -name '20??-??-??-rootfs' -printf '%f\n' 2>/dev/null | sort | tail -n1)
  [[ -n $newest ]] || halt "no root filesystem backup"
  age=$(( ($(date -d "$(date +%F)" +%s) - $(date -d "${newest%-rootfs}" +%s)) / 86400 ))
  (( age <= BACKUP_DAYS )) || halt "the newest backup ($newest) is $age days old: scripts/river-rootfs-backup.sh --run"
  echo "backup: $newest"
}
battery() { scripts/river-battery-check.sh write </dev/null || halt "battery check refused"; }
upgrade_check() { scripts/river-apply-fixes.sh --upgrade-check </dev/null; }
