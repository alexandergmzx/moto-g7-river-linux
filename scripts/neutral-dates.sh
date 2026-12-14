#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Set every unpushed commit's author and committer time to 12:00:00 +0000, keeping its local
# (Mexico City) date. Unpushed = BASE..HEAD, BASE defaulting to the upstream branch. Order and content stay.
# Usage: scripts/neutral-dates.sh [BASE]
set -euo pipefail
base=${1:-$(git rev-parse --abbrev-ref --symbolic-full-name '@{u}')}
[[ -z $(git status --porcelain --untracked-files=no) ]] || { echo "neutral-dates: commit or stash first" >&2; exit 1; }
n=$(git rev-list --count "$base..HEAD")
[[ $n -gt 0 ]] || { echo "neutral-dates: nothing after $base"; exit 0; }
GIT_SEQUENCE_EDITOR=: git -c core.hooksPath=/dev/null rebase -q -r "$base" --exec \
	'd=$(TZ=America/Mexico_City git log -1 --format=%ad --date=format-local:%Y-%m-%d)T12:00:00+0000; GIT_COMMITTER_DATE=$d git commit -q --amend --no-edit --no-verify --date="$d"'
echo "neutral-dates: $n commit(s) after $base now at 12:00 UTC on their dates"
