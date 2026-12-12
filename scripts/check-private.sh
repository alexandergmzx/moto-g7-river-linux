#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Refuse identifiers (serials, IMEIs, network names...) in what git would publish.
#
# Usage:
#   scripts/check-private.sh            check staged changes (used as the pre-commit hook)
#   scripts/check-private.sh --tree     check every tracked file in the working tree
#   scripts/check-private.sh --history check every commit (run before publishing)
#
# Patterns come from the backtick-quoted values in the "## Identifiers" section of every
# devices/*/private.md (git-ignored), matched case-insensitively, plus generic shapes: 15-digit
# IMEIs and ICCIDs.
set -euo pipefail
root="$(git rev-parse --show-toplevel)"; cd "$root"
mode="${1:---staged}"

mapfile -t ids < <(for f in devices/*/private.md; do
  [[ -f $f ]] || continue
  awk '/^## /{s=($0=="## Identifiers")} s' "$f" | grep -oE '`[^`]+`' | tr -d '`'
done | sort -u)
generic='(^|[^0-9])(35[0-9]{13}|89[0-9]{17,18})([^0-9]|$)'

found=0
report() { echo "check-private: $1" >&2; found=1; }

scan() { # reads text on stdin, labels hits with $1
  local text; text=$(cat)
  local id
  for id in "${ids[@]}"; do
    if grep -qiF -- "$id" <<<"$text"; then report "$1 contains an identifier from private.md"; fi
  done
  if grep -qE -- "$generic" <<<"$text"; then report "$1 contains an IMEI/ICCID-shaped number"; fi
  return 0
}

case "$mode" in
  --staged)
    while IFS= read -r -d '' f; do
      if [[ $f == */private.md ]]; then report "refusing to commit $f"; fi
    done < <(git diff --cached --name-only --diff-filter=AM -z)
    scan "staged changes" < <(git diff --cached -U0 --no-color | { grep -E '^\+' || true; }) ;;
  --tree)
    while IFS= read -r -d '' f; do
      if [[ -f $f ]] && grep -Iq . "$f" 2>/dev/null; then scan "$f" < "$f"; fi
    done < <(git ls-files -z) ;;
  --history)
    scan "git history" < <(git log --all -p --no-color) ;;
  *) echo "usage: $0 [--staged|--tree|--history]" >&2; exit 2 ;;
esac
[[ $found -eq 0 ]] || { echo "check-private: blocked (see above)" >&2; exit 1; }
echo "check-private: ok (${#ids[@]} identifiers, mode ${mode#--})"
