#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Every relative Markdown link must point at a tracked file or folder: a link into a git-ignored
# place (src/, artifacts/, backups/, private.md) would be dead, or worse, in the public repo.
set -uo pipefail
cd "$(dirname "$0")/.."
python3 - <<'PY'
import os, re, subprocess, sys
tracked = set(subprocess.run(["git", "ls-files"], capture_output=True, text=True).stdout.split("\n"))
dirs = {os.path.dirname(p) for p in tracked}
while True:
    more = {os.path.dirname(d) for d in dirs} - dirs
    if not more:
        break
    dirs |= more
bad = 0
for f in sorted(p for p in tracked if p.endswith(".md")):
    text = open(f, encoding="utf-8").read()
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    for m in re.finditer(r"\]\(([^)\s]+)\)", text):
        t = m.group(1).split("#")[0]
        if not t or re.match(r"<?[a-z]+:", t):
            continue
        p = os.path.normpath(os.path.join(os.path.dirname(f), t)).rstrip("/")
        if p not in tracked and p not in dirs:
            print(f"links: {f}: {m.group(1)} is not tracked", file=sys.stderr)
            bad += 1
print(f"links: {'ok' if not bad else str(bad) + ' broken'}")
sys.exit(1 if bad else 0)
PY
