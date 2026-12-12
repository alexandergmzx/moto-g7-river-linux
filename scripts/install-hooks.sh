#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Point git at the tracked hooks in .githooks/ (all of them call scripts/publish-guard.py):
#   pre-commit   staged changes        commit-msg   the message
#   post-commit  neutral date net      pre-push     full check of what is pushed
# Hooks can be skipped locally (--no-verify), so scripts/publish-audit.sh on a fresh clone is
# the final check after each push session (docs/privacy-policy.md).
set -euo pipefail
root="$(git rev-parse --show-toplevel)"; cd "$root"
git config core.hooksPath .githooks
for h in pre-commit commit-msg pre-push; do            # hooks the old installer wrote
	f=.git/hooks/$h
	if [[ -f $f ]] && grep -q 'check-p\(rivate\|ublish\)\.sh' "$f"; then rm -f "$f"; fi
done
git config alias.c '!scripts/commit.sh'
echo "hooks: core.hooksPath=.githooks ($(ls .githooks | tr '\n' ' ')); alias: git c = scripts/commit.sh"
