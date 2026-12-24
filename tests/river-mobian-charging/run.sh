#!/bin/bash
# SPDX-License-Identifier: MIT
# All tests of build/mobian-charging, side by side, in two rounds of about a minute: run.sh 1 | run.sh 2. Prints one line for each.
cd "$(dirname "$0")" || exit 1
t=$(mktemp -d "${TMPDIR:-/tmp}/mobc-run.XXXXXX")       # logs, left behind
one() { local n=$1; shift; if "$@" > "$t/$n.log" 2>&1; then echo "ok   $n"; else echo "FAIL $n: $t/$n.log"; fi; }
case ${1:-} in
1)
	one image bash ../../build/mobian-charging/image.sh check &
	one userland bash test_userland.sh &
	one trial python3 -B test_trial.py &
	for k in $(sed -n 's/^    def \(test_[a-z_0-9]*\)(self.*/\1/p' test_kit.py); do one "kit.$k" python3 -B test_kit.py "Kit.$k" & done ;;
2) for k in 0 1 2 3 4 5 6 7 8 9 10 11; do MOBC_PART=$k/12 one "broken.$k" python3 -B test_broken.py & done ;;
*) sed -n 3p "$0"; exit 2 ;;
esac
wait
! grep -q . <(cd "$t" && grep -LE '^(OK|ok   every tool is there|image and modules: every part as recorded)' ./*.log)
