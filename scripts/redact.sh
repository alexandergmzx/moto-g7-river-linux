#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Strip a log on stdin for publication, with the rule table of scripts/publish-guard.py:
# identifiers from devices/*/private.md become REDACTED, every other finding (addresses, MACs,
# e-mail, IDs, coordinates, network names...) REDACTED-<RULE>, the serial on the kernel command
# line and the kernel builder are masked, and clock times become offsets from the first one
# (t+4m10s). Refuses to run without identifiers.
# Usage: ssh phone dmesg | scripts/redact.sh > devices/river/logs/<date>-dmesg.txt
set -euo pipefail
exec "$(cd "$(dirname "$0")" && pwd)/publish-guard.py" redact
