#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Install the publishing guards as git hooks:
#   pre-commit  check-private.sh --staged and check-publish.sh --staged
#   commit-msg  check-publish.sh --message (no credit lines or tool names in messages)
#   pre-push    check-private.sh --history and check-publish.sh on the commits being pushed
set -euo pipefail
root="$(git rev-parse --show-toplevel)"
hooks="$root/.git/hooks"
cat > "$hooks/pre-commit" <<'EOF'
#!/bin/sh
r="$(git rev-parse --show-toplevel)"
"$r/scripts/check-private.sh" --staged && "$r/scripts/check-publish.sh" --staged
EOF
cat > "$hooks/commit-msg" <<'EOF'
#!/bin/sh
exec "$(git rev-parse --show-toplevel)/scripts/check-publish.sh" --message "$1"
EOF
cat > "$hooks/pre-push" <<'EOF'
#!/bin/sh
# stdin: <local ref> <local sha> <remote ref> <remote sha>
r="$(git rev-parse --show-toplevel)"
"$r/scripts/check-private.sh" --history || exit 1
z=0000000000000000000000000000000000000000
while read -r lref lsha rref rsha; do
	[ "$lsha" = "$z" ] && continue
	if [ "$rsha" = "$z" ]; then range="$lsha"; else range="$rsha..$lsha"; fi
	"$r/scripts/check-publish.sh" --range "$range" || exit 1
done
EOF
chmod +x "$hooks/pre-commit" "$hooks/commit-msg" "$hooks/pre-push"
echo "installed pre-commit, commit-msg and pre-push in $hooks"
