#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Kept for old habits: the checks now live in scripts/publish-guard.py.
#   --staged | --message FILE | --range A..B
set -euo pipefail
g="$(git rev-parse --show-toplevel)/scripts/publish-guard.py"
case "${1:-}" in
  --staged) exec "$g" staged ;;
  --message) exec "$g" message "${2:?usage: $0 --message FILE}" ;;
  --range) exec "$g" range "${2:?usage: $0 --range A..B}" ;;
  *) echo "usage: $0 --staged | --message FILE | --range A..B" >&2; exit 2 ;;
esac
