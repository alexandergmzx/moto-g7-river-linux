#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Host tests of the outdoor kit; no phone, network or sound. About 9 min in one go; name classes to run them side by side: run.sh Pure Guard Desk Start CallSound
set -euo pipefail
cd "$(dirname "$0")"
kit=../../build/saturday-outdoor
bash -n "$kit/kit.sh"
for sh in dash "busybox ash"; do for f in start guard.sh speaker-call.sh root.sh quiet-profile.sh; do $sh -n "$kit/phone/$f"; done; done
if command -v shellcheck >/dev/null; then shellcheck "$kit/kit.sh" "$kit/phone/start" "$kit/phone/guard.sh"; else echo "shellcheck: not installed"; fi
command -v cc >/dev/null || { echo "cc is needed: fake_kmsg.c gives the tests' /dev/kmsg the seek behaviour of the real one" >&2; exit 1; }
exec python3 test_outdoor.py "$@"
