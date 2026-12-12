#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Tests for scripts/redact.sh (publish-guard.py redact): every blocking case of the guard
tests, once redacted, must pass the guard; plus adjacency, long numbers and relative times."""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "tests", "publish-guard"))
from test_guard import CASES, PRIVATE, new_repo  # noqa: E402

passed = failed = 0


def ok(cond, what, detail=""):
    global passed, failed
    passed, failed = (passed + 1, failed) if cond else (passed, failed + 1)
    if not cond:
        print("FAIL", what, "\n     " + detail.replace("\n", "\n     "))


def run(cmd, cwd, inp):
    r = subprocess.run(cmd, cwd=cwd, input=inp, capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr


with tempfile.TemporaryDirectory(prefix="redact-tests.") as tmp:
    repo = new_repo(tmp, "r")
    redact = [os.path.join(repo, "scripts", "redact.sh")]
    import shutil
    shutil.copy(os.path.join(REPO, "scripts", "redact.sh"), redact[0])
    guard = [sys.executable, os.path.join(repo, "scripts", "publish-guard.py"), "text", "log", "x.txt"]
    for c in CASES:
        if c[0] == "tool":
            continue          # credit lines are refused, not rewritten
        rc, out, err = run(redact, repo, c[1] + "\n")
        grc, gout, gerr = run(guard, repo, out)
        ok(rc == 0 and grc == 0, f"redacted [{c[0]}] {c[1]!r} passes the guard", out + gerr)
    # adjacent matches, long numbers untouched, identifiers gone
    rc, out, _ = run(redact, repo, "02:11:22:33:44:56 02:11:22:33:44:57,10.0.0.1 10.0.0.2\n")
    ok(out.count("REDACTED-MAC") == 2 and out.count("REDACTED-IPV4") == 2, "adjacent matches", out)
    rc, out, _ = run(redact, repo, "sum 123456789012345678901234 and 5512345678901\n")
    ok("123456789012345678901234" in out and "5512345678901" in out, "long numbers untouched", out)
    rc, out, _ = run(redact, repo, "x CasaFake5G ZY22FAKE01 356938035643809\n")
    ok("CasaFake5G" not in out and "ZY22FAKE01" not in out and "3569380" not in out,
       "identifiers replaced", out)
    rc, out, _ = run(redact, repo, "start 01:02:00 UTC\nend 01:06:15\nnext day 2026-01-02T06:06:00Z\n")
    ok(out == "start t+0m00s\nend t+4m15s\nnext day 2026-01-02 t+5h04m\n", "times become offsets", out)
    rc, out, _ = run(redact, repo, "Captured 05:06:07\nwall=04:09:33 ts=1790000000.69\nts=1790000023.69\n")
    ok(out == "Captured t+0m00s\nwall=t-56m34s ts=t+0m00s\nts=t+0m23s\n", "signed offsets, epochs", out)
    rc, out, _ = run(redact, repo, "androidboot.serialno=ABC123 x\nLinux version 7.1 (me@box) #1\n")
    ok("ABC123" not in out and "(builder@host)" in out, "cmdline serial and builder masked", out)
    os.remove(os.path.join(repo, "devices", "fake", "private.md"))
    rc, out, err = run(redact, repo, "hello\n")
    ok(rc != 0 and out == "", "refuses without identifiers", err)

print(f"redact tests: {passed} passed, {failed} failed")
sys.exit(1 if failed else 0)
