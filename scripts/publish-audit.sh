#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Final privacy check on a fresh clone of what is (or will be) public: every blob, path,
# message, tag, identity and date in all of its history (publish-guard.py history, strict),
# then the test suite inside the clone. Run it after each push session, and on a rewritten
# history before it is pushed.
#
# Usage: scripts/publish-audit.sh [SOURCE] [--expect-tree REV]
#   SOURCE        a URL or path to clone (default: this repo's origin)
#   --expect-tree the clone's main tip must have the same tree as REV of this repo
# Identifiers are read from this repo's devices/*/private.md (copied into the clone, which
# ignores them). The clone is deleted afterwards.
set -euo pipefail
here="$(git rev-parse --show-toplevel)"
src="" expect=""
while [[ $# -gt 0 ]]; do
	case $1 in
		--expect-tree) expect=${2:?}; shift 2 ;;
		-*) echo "usage: $0 [SOURCE] [--expect-tree REV]" >&2; exit 2 ;;
		*) src=$1; shift ;;
	esac
done
[[ -n $src ]] || src=$(git -C "$here" remote get-url origin)
tmp=$(mktemp -d "${TMPDIR:-/tmp}/publish-audit.XXXXXX"); trap 'rm -rf "$tmp"' EXIT
git clone -q --no-local --mirror "$src" "$tmp/mirror.git"
git clone -q "$tmp/mirror.git" "$tmp/c"
cd "$tmp/c"
for f in "$here"/devices/*/private.md; do
	d=devices/$(basename "$(dirname "$f")"); mkdir -p "$d"; cp "$f" "$d/"
done
git check-ignore -q devices/*/private.md || { echo "publish-audit: private.md is not ignored in the clone" >&2; exit 1; }
fail=0
echo "publish-audit: $(git -C "$tmp/mirror.git" rev-list --all --count) commits," \
	"$(git -C "$tmp/mirror.git" for-each-ref | wc -l) refs in $src"
# every ref of the mirror, not only the branches a normal clone checks out
GIT_DIR="$tmp/mirror.git" GIT_WORK_TREE="$tmp/c" "$here/scripts/publish-guard.py" history || fail=1
if [[ -n $expect ]]; then
	want=$(git -C "$here" rev-parse "$expect^{tree}") got=$(git rev-parse 'HEAD^{tree}')
	[[ $want == "$got" ]] || { echo "publish-audit: tip tree $got differs from $expect ($want)" >&2; fail=1; }
fi
tests/run.sh >"$tmp/tests.log" 2>&1 || { tail -20 "$tmp/tests.log" >&2; echo "publish-audit: tests fail in the clone" >&2; fail=1; }
[[ $fail -eq 0 ]] || { echo "publish-audit: FAILED" >&2; exit 1; }
echo "publish-audit: clean"
