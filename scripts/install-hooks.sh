#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Install scripts/check-private.sh as this clone's pre-commit hook.
set -euo pipefail
root="$(git rev-parse --show-toplevel)"
hook="$root/.git/hooks/pre-commit"
printf '#!/bin/sh\nexec "$(git rev-parse --show-toplevel)/scripts/check-private.sh" --staged\n' > "$hook"
chmod +x "$hook"
echo "installed $hook"
