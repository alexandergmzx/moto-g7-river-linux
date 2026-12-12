#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Kept for old habits: the identifier and leak checks now live in scripts/publish-guard.py.
#   --staged (default) | --tree | --history
set -euo pipefail
g="$(git rev-parse --show-toplevel)/scripts/publish-guard.py"
case "${1:---staged}" in
  --staged) exec "$g" staged ;;
  --tree) exec "$g" tree ;;
  --history) exec "$g" history ;;
  *) echo "usage: $0 [--staged|--tree|--history]" >&2; exit 2 ;;
esac
