#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Run the radio-wcnss-fm KUnit suite of a kernel worktree under QEMU, x86_64 and arm64,
# with KASAN, lockdep and UBSAN (drivers/media/radio/wcnss-fm.kunitconfig). PC only.
# Usage: tests/river-fm-driver/run-kunit.sh <kernel worktree> [x86_64|arm64|both]
set -euo pipefail
wt=$(cd "${1:?usage: $0 <kernel worktree> [x86_64|arm64|both]}" && pwd)
arches=${2:-both}; [[ $arches == both ]] && arches="x86_64 arm64"
out=${TMPDIR:-/tmp}/wcnss-fm-kunit; mkdir -p "$out"
export PATH=/usr/bin:$PATH
rc=0
for a in $arches; do
	extra=(); [[ $a == arm64 ]] && extra=(--make_options LLVM=1)
	echo "== $a"
	python3 "$wt/tools/testing/kunit/kunit.py" run --arch="$a" "${extra[@]}" \
		--build_dir="$out/$a" --kunitconfig="$wt/drivers/media/radio/wcnss-fm.kunitconfig" \
		--jobs="$(nproc)" 2>&1 | grep -E 'error:|FAILED|Testing complete|BUG|WARNING:' || true
	grep -q 'not ok' "$out/$a/test.log" 2>/dev/null && rc=1
	# the one expected warning: the never-send test makes fm_cmd_timeout refuse an opcode
	if grep -E 'BUG:|WARNING:|possible circular' "$out/$a/test.log" 2>/dev/null | grep -vE ' at fm_(cmd_timeout|test_cmd_refuses)\+'; then
		echo "kernel warnings in $a"; rc=1
	fi
done
exit $rc
