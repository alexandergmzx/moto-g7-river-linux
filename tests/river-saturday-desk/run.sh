#!/bin/bash
# SPDX-License-Identifier: MIT
# All tests of build/saturday-desk, side by side, in four rounds of about a minute: run.sh 1 | 2 | 3 | 4. One line for each, logs stay behind.
#   1, 2: the single parts and whole rounds; 3, 4: copies with one protection taken out
cd "$(dirname "$0")" || exit 1
t=$(mktemp -d "${TMPDIR:-/tmp}/desk-run.XXXXXX")
one() { local n=$1; shift; if "$@" > "$t/$n.log" 2>&1; then echo "ok   $n"; else echo "FAIL $n: $t/$n.log"; fi; }
case ${1:-} in
1 | 2)
	if [[ $1 == 1 ]]; then one syntax bash -n ../../build/saturday-desk/desk.sh; one parts python3 -B test_parts.py; fi &
	for k in $(sed -n 's/^    def \(test_[a-z_0-9]*\)(self.*/\1/p' test_kit.py | awk -v r="$1" 'NR % 2 == r % 2'); do one "kit.$k" python3 -B test_kit.py "Kit.$k" & done ;;
3 | 4) for ((k = $1 - 3; k < 80; k += 2)); do DESK_PART=$k/80 one "broken.$k" python3 -B test_broken.py & done ;;
*) sed -n 3,4p "$0"; exit 2 ;;
esac
wait
! grep -q . <(cd "$t" && grep -LE '^OK' $(ls | grep -v syntax))
