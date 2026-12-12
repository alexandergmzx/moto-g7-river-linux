#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# git commit with neutral dates: today's local (Mexico City) date at 12:00:00 +0000 for author and committer
# (docs/privacy-policy.md: dates only). Arguments go to git commit. Alias: git c.
set -euo pipefail
d="$(TZ=America/Mexico_City date +%Y-%m-%d)T12:00:00+0000"
GIT_AUTHOR_DATE=$d GIT_COMMITTER_DATE=$d PUBLISH_GUARD_AMENDING=1 exec git commit "$@"
