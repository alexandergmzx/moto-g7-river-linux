#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Clone an upstream project into the git-ignored src/ folder (blobless).
#
# Usage: scripts/upstream-clone.sh list
#        scripts/upstream-clone.sh <project> [--fork <url>]
#
# Remotes: "upstream" = the canonical repository (fetched, default branch checked
# out); "origin" = your fork, only when --fork is given (added, not fetched).
# Refuses to clone over an existing src/<project>.
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
src="$root/src"
die() { echo "ERROR: $*" >&2; exit 1; }
usage() { sed -n '3,9s/^# \{0,1\}//p' "$0"; }

# project  canonical URL (each checked with `git ls-remote --heads` on 2026-12-09)
declare -A url=(
  [linux-msm8953]=https://github.com/msm8953-mainline/linux.git
  [lk2nd]=https://github.com/msm8916-mainline/lk2nd.git
  [pmaports]=https://gitlab.nura.eco/nura/pmaports.git
  [msm-firmware-loader]=https://gitlab.nura.eco/nura/msm-firmware-loader.git
  [rmtfs]=https://github.com/linux-msm/rmtfs.git
  [tqftpserv]=https://github.com/linux-msm/tqftpserv.git
  [docs-nura]=https://gitlab.nura.eco/nura/docs.nura.eco.git
)
order=(linux-msm8953 lk2nd pmaports msm-firmware-loader rmtfs tqftpserv docs-nura)

[[ $# -ge 1 ]] || { usage >&2; exit 2; }
case $1 in
  -h|--help) usage; exit 0 ;;
  list)
    printf '%-20s %-8s %s\n' PROJECT STATE URL
    for p in "${order[@]}"; do
      state="-"; [[ -d $src/$p/.git ]] && state=cloned
      printf '%-20s %-8s %s\n' "$p" "$state" "${url[$p]}"
    done
    exit 0 ;;
esac

project=$1; shift
[[ -n ${url[$project]+x} ]] || die "unknown project '$project' (see: upstream-clone.sh list)"
fork=""
while [[ $# -gt 0 ]]; do
  case $1 in
    --fork) [[ $# -ge 2 && -n $2 ]] || die "--fork needs a URL"; fork=$2; shift 2 ;;
    *) die "unknown argument '$1'" ;;
  esac
done

dest="$src/$project"
[[ ! -e $dest ]] || die "$dest already exists; not cloning over it"
mkdir -p "$src"
git -C "$root" check-ignore -q "$dest" || die "$dest is not git-ignored; check .gitignore (/src/)"

echo "Cloning ${url[$project]} into src/$project (blobless) ..."
git clone --filter=blob:none --origin upstream "${url[$project]}" "$dest"
if [[ -n $fork ]]; then
  git -C "$dest" remote add origin "$fork"
  echo "Added remote origin = $fork (not fetched; run: git -C src/$project fetch origin)"
fi
git -C "$dest" remote -v
