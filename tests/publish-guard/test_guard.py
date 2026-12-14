#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Tests for scripts/publish-guard.py, the hooks and the date helpers, in throwaway repos.

Every value below is made up. Each leak kind has a blocking case (the rule must fire) and a
near-miss case that must pass. The mutation check removes each rule in turn from a copy of the
engine and requires that some blocking case then passes: a rule no test depends on fails.

Usage: tests/publish-guard/test_guard.py [-v]
"""
import base64
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
ENGINE = os.path.join(REPO, "scripts", "publish-guard.py")
NOREPLY = "59153209+alexandergmzx@users.noreply.github.com"
VERBOSE = "-v" in sys.argv

PRIVATE = """# fake private.md
## Identifiers

- Serial: `ZY22FAKE01`
- IMEI: `356938035643809`
- E-mail: `someone.private@mail.test`
- Phone number: `5512345678`
- ICCID: `none`
- IMSI: `none`
- Wi-Fi MAC: `02:00:5e:10:00:01`
- Bluetooth MAC: `02:00:5e:10:00:02`
- Desktop MAC: `02:00:00:aa:bb:cc`
- Router address: `10.20.30.1`
- Home Wi-Fi network: `CasaFake5G`
- Desktop user name: `deskuser`
- Desktop hostname: `deskhost-fake`
- Phone sudo PIN: `4711`
- eMMC CID: `150100524a3341424200aabbccdd1122`
- SoC serial: `0x1a2b3c4d`
- Partition UUID: `11111111-2222-3333-4444-555555555555`
- Connection UUID: `none`

## Private words
- tool: `acmebot`
- personal-wording: `\\bparrots?\\b`

## Notes
- not an identifier: `NotSecret`
"""

# (rule, blocking text, near-miss text that must pass); path "x.md" unless given as 4th field
CASES = [
    ("identifier", "serial ZY22FAKE01 seen", "serial ZY22FAKE0 is shorter"),
    ("identifier", "imei 356938035643809.", "imei 356938035643808 differs"),
    ("identifier", "mail SOMEONE.PRIVATE@mail.test", "mail someone.private alone"),
    ("identifier", "wlan 02-00-5e-10-00-01", "wlan 02-00-5e-10-00-09 is another (still a MAC)", "skip-near"),
    ("identifier", "mac 0200.5e10.0001 cisco form", "mac 0200.5e10 partial"),
    ("identifier", "joined CasaFake5G ok", "joined CasaFake ok"),
    ("identifier", "pin is 4711 here", "address 0x47110 and 14711 and 4711a are not the PIN"),
    ("identifier", "deskhost-fake login", "deskhost login"),
    ("identifier", "uuid 11111111-2222-3333-4444-555555555555", "nothing"),
    ("tool", "Written with AcmeBot", "an acme of bots"),
    ("tool", "Co-Authored-By: someone <x@example.com>", "co-authored by two people"),
    ("tool", "Generated with some tool", "regenerated with the checks"),
    ("scratch-path", "see /tmp/build-1000/x", "see /tmp/build/x"),
    ("home-path", "file /home/someone/work", "phone home /home/user/x and /home/<you>"),
    ("mac", "link 02:11:22:33:44:56 up", "ratio 12-34-56 and 00:00:00:00:00:00"),
    ("mac", "link 02-11-22-33-44-57 up", "range 02-11-22-33 short"),
    ("mac", "link 0211.2233.4458 up", "version 1.2.3"),
    ("ipv4", "ssh to 192.168.1.20 now", "usb 172.16.42.1 and 127.0.0.1"),
    ("ipv4", "gateway 10.0.0.138 here", "ping 1.1.1.1, firmware API 1.5.1.2, v4.19.0.1"),
    ("ipv4", "public 100.64.1.2", "docs 192.0.2.10 and version 43.192.01.165"),
    ("ipv6", "inet6 2001:db8:1234:5678::1/64", "std::vector and a[::2]"),
    ("ipv6", "link fe80::1c2d:3e4f", "fe80 alone"),
    ("ipv6", "ula fd12:3456:789a::1", "fd is a word"),
    ("email", "write to friend@mailbox.org", "user@172.16.42.1 and modprobe@fuse.service"),
    ("email", "x@sub.domain.mx", "20261112170841.2189322-1-val@packett.cool and a@b.example.com"),
    ("phone-number", "call +52 55 1234 5679", "+52 is the code"),
    ("phone-number", "call 5598765432 now", "sum ab5598765432cd and 55987654321"),
    ("imei", "imei 490154203237518", "count 490154203237519"),
    ("imeisv", "imeisv 3569380356438091", "count 3469380356438091"),
    ("iccid", "iccid 8952020012345678901", "count 8852020012345678901"),
    ("imsi", "imsi 334020123456789", "count 335020123456789"),
    ("coordinates", "at 19.4326, -99.1332 today", "volts 3.80, 3.85 and 0.25, 0.50"),
    ("coordinates", "at 40.7128 -74.0060", "ratio 1.2345 and nothing"),
    ("coordinates-local", "lat 19.43260 alone", "level 19.4 dB and 19.43"),
    ("coordinates-local", "lon -99.13320 alone", "offset -99.1"),
    ("coordinates-dms", "19°25'57\"N 99°07'59\"W", "angle 90° flat"),
    ("coordinates-key", "latitude: 52.5200", "latitude unknown"),
    ("coordinates-key", '"lng": 13.4050', '"lng": null'),
    ("map-link", "https://maps.google.com/?q=place", "maps of the PMIC"),
    ("map-link", "geo:19.43,-99.13", "geometry: none"),
    ("map-link", "https://www.openstreetmap.org/#map=18/1/2", "https://www.openstreetmap.org/about"),
    ("nmea", "$GPGGA,123519,4807.038,N", "GPGGA alone"),
    ("nmea", "$GNRMC,1,2", "$GNRMX,1"),
    ("cell-id", "cell id: 2A3B4C", "cell id: <none>"),
    ("cell-id", "lac=0x1F2E tac: 12345", "tac tic"),
    ("network-name", "SSID: MyNet", "SSID: <network>"),
    ("network-name", "802-11-wireless.ssid: Other", "ssid: REDACTED"),
    ("epoch-time", "(ts=1790000000.123456789, wall", "size 1790000000 bytes"),
    ("epoch-time", "date +%s -> @1790000000", "sum 1790000000"),
    ("personal-wording", "carried it to the patio", "the PATIO_X register? no: a pa tio"),
    ("personal-wording", "Alexander asleep; approved", "30.6 mA asleep, pets a watchdog, dog.c"),
    ("personal-wording", "phone on the home Wi-Fi", "phone on Wi-Fi"),
    ("personal-wording", "link #measured-at-home-spot", "a hometown? no: the home row"),
    ("personal-wording", "this afternoon's runs", "after noon? no: the after-run note"),
    ("personal-wording", "the morning value", "mornings? no: a mourning dove"),
    ("purchase-history", "it cost 799 MXN", "a 799 mA load"),
    ("purchase-history", "goes back to the seller", "the sell-by date"),
    ("purchase-history", "use the 2019 account", "an account older than 30 days"),
    ("purchase-history", "it cost 12 USD", "a 12 us delay"),
    ("purchase-history", "inside the 10-day return window", "the function return value"),
    ("personal-wording", "the parrot unplugged it", "the par rot"),
    ("tool", "made with AcmeBot", "acme bottles"),
    ("partition-sum", "fsg_a and fsg_b differ (`a1b2c3…` vs", "fsg_a and fsg_b differ"),
    ("clock-time", "run 20:1x-20:22 local", "ratio 1:3 x"),
    ("private-key", "-----BEGIN OPENSSH PRIVATE KEY-----", "-----BEGIN CERTIFICATE-----"),
    ("token", "ghp_" + "a" * 36, "ghp_short"),
    ("token", "AKIA" + "ABCDEFGHIJKLMNOP", "AKIA lower"),
    ("ssh-key", "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIFake0123456789", "ssh-ed25519 key type"),
    ("uuid", "root=PARTUUID 12345678-9abc-4def-8123-456789abcdef", "msgid a15bb180-401d-49ad-a212-0c81d613fbc8@app.fastmail.com"),
    ("clock-time", "booted 04:05:06 UTC", "head[8:12] and 4:3 ratio... 0:00 and 12:00:00"),
    ("clock-time", "run 01:02-01:06", "48:00 and [    0.000000]"),
    ("clock-time", "2026-01-01T03:04:05-06:00 plan", "2026-12-11 only"),
    ("clock-time", "1388 s from 03:04:05: counter", "a 3:4 ratio: none"),
    ("clock-time", "changed after 2026-01-01 03:04Z (delta", "the 3D model"),
    ("clock-time", "backups/river/20260101T0304Z-fetch", "backups/river/2026-01-01-fetch and 20260101"),
]

# (rule, path that must be refused, path that must pass) for file names
PATH_CASES = [
    ("clock-time", "devices/x/logs/2026-12-12-1930-run.txt", "devices/x/logs/2026-12-12-river31.txt"),
    ("identifier", "docs/ZY22FAKE01-notes.md", "docs/notes.md"),
    ("ipv4", "logs/192.168.1.20.txt", "logs/v1.2.txt"),
    ("identifier", "devices/x/private.md", "devices/x/public.md"),
    ("identifier", "backups/river/2026-12-10-fetch/SHA256SUMS", "docs/guides/backups.md"),
    ("tool", "notes/ACMEBOT.md", "notes/README.md"),
]

passed = failed = 0
results = []


def ok(cond, what, detail=""):
    global passed, failed
    if cond:
        passed += 1
        if VERBOSE:
            print("ok  ", what)
    else:
        failed += 1
        print("FAIL", what, ("\n     " + detail.replace("\n", "\n     ")) if detail else "")


def run(args, cwd, inp=None, env=None, engine=ENGINE):
    e = dict(os.environ, **(env or {}))
    r = subprocess.run([sys.executable, engine, *args], cwd=cwd, input=inp, capture_output=True,
                       text=True, env=e)
    return r.returncode, r.stdout + r.stderr


def sh(cmd, cwd, env=None, check=True):
    e = dict(os.environ, **(env or {}))
    r = subprocess.run(cmd, cwd=cwd, shell=True, capture_output=True, text=True, env=e)
    if check and r.returncode:
        raise RuntimeError(f"{cmd}: {r.stderr}")
    return r


def new_repo(tmp, name):
    d = os.path.join(tmp, name)
    os.makedirs(os.path.join(d, "scripts"))
    os.makedirs(os.path.join(d, "devices", "fake"))
    for f in ("publish-guard.py", "commit.sh", "neutral-dates.sh", "install-hooks.sh"):
        shutil.copy(os.path.join(REPO, "scripts", f), os.path.join(d, "scripts", f))
    shutil.copytree(os.path.join(REPO, ".githooks"), os.path.join(d, ".githooks"))
    open(os.path.join(d, "devices", "fake", "private.md"), "w").write(PRIVATE)
    open(os.path.join(d, ".gitignore"), "w").write("devices/*/private.md\n")
    sh("git init -q -b main && git config user.name 'Alexander Gomez' && "
       f"git config user.email {NOREPLY} && git config commit.gpgsign false", d)
    return d


def text_cases(repo, engine=ENGINE, only_rule=None):
    """Returns {rule: [rc of blocking cases]}; checks expectations unless only_rule is set."""
    by_rule = {}
    for c in CASES:
        rule, bad, good = c[0], c[1], c[2]
        if only_rule and rule != only_rule:
            continue
        rc, out = run(["text", "case", "x.md"], repo, inp=bad + "\n", engine=engine)
        by_rule.setdefault(rule, []).append(rc)
        if only_rule:
            continue
        ok(rc == 1 and f": {rule}:" in out, f"blocks [{rule}] {bad!r}", out)
        if len(c) < 4:
            rc, out = run(["text", "case", "x.md"], repo, inp=good + "\n", engine=engine)
            ok(rc == 0, f"passes [{rule}] near miss {good!r}", out)
    return by_rule


def main():
    tmp = tempfile.mkdtemp(prefix="publish-guard-tests.")
    try:
        repo = new_repo(tmp, "r")
        text_cases(repo)

        # findings never print the private value
        rc, out = run(["text", "case", "x.md"], repo, inp="CasaFake5G\n")
        ok(rc == 1 and "CasaFake5G" not in out, "identifier findings are masked", out)

        # identifiers in the Notes section are not identifiers
        rc, out = run(["text", "case", "x.md"], repo, inp="NotSecret\n")
        ok(rc == 0, "values outside ## Identifiers are ignored", out)

        # allow list: path-scoped, cannot allow identifiers
        os.makedirs(os.path.join(repo, "docs", "upstream"))
        open(os.path.join(repo, "scripts", "publish-allow.tsv"), "w").write(
            "tool\tdocs/upstream/.*\t\tpolicy notes\n")
        rc, out = run(["text", "case", "docs/upstream/a.md"], repo, inp="no Generated with trailers\n")
        ok(rc == 0, "allow list lets a scoped match through", out)
        rc, out = run(["text", "case", "docs/other.md"], repo, inp="no Generated with trailers\n")
        ok(rc == 1, "allow list stays scoped to its path", out)
        rc, out = run(["text", "case", "docs/upstream/a.md"], repo, inp="no AcmeBot patches\n")
        ok(rc == 1, "private words cannot be allow-listed", out)
        open(os.path.join(repo, "scripts", "publish-allow.tsv"), "w").write(
            "identifier\t.*\t\ttry\n")
        rc, out = run(["text", "case", "x.md"], repo, inp="hi\n")
        ok(rc == 2 and "unallowable" in out, "allow list refuses identifier entries", out)
        open(os.path.join(repo, "scripts", "publish-allow.tsv"), "w").write("tool\t.*\t\n")
        rc, out = run(["text", "case", "x.md"], repo, inp="hi\n")
        ok(rc == 2, "allow list entries need a reason", out)
        os.remove(os.path.join(repo, "scripts", "publish-allow.tsv"))

        # zero identifiers and missing kinds
        empty = new_repo(tmp, "empty")
        os.remove(os.path.join(empty, "devices", "fake", "private.md"))
        rc, out = run(["text", "case", "x.md"], empty, inp="clean\n")
        ok(rc == 1 and "no identifiers loaded" in out, "refuses with no private.md", out)
        partial = new_repo(tmp, "partial")
        open(os.path.join(partial, "devices", "fake", "private.md"), "w").write(
            "## Identifiers\n- Serial: `ZY22FAKE01`\n")
        rc, out = run(["text", "case", "x.md"], partial, inp="clean\n")
        ok(rc == 0, "non-strict passes with some identifiers", out)
        rc, out = run(["--strict", "text", "case", "x.md"], partial, inp="clean\n")
        ok(rc == 1 and "lacks identifier kinds" in out and "imei" in out,
           "strict mode names the missing kinds", out)
        rc, out = run(["--strict", "text", "case", "x.md"], repo, inp="clean\n")
        ok(rc == 0, "strict passes when every kind is present (or none)", out)

        # file names, binaries, staged changes (through the real hook)
        sh("scripts/install-hooks.sh", repo)
        for rule, bad, good in PATH_CASES:
            p = os.path.join(repo, bad)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            open(p, "w").write("clean\n")
            r = sh(f"git add -f '{bad}' && git commit -qm 'add file'", repo, check=False)
            ok(r.returncode != 0 and (f": {rule}:" in r.stderr), f"commit refused: file name {bad}",
               r.stderr)
            sh(f"git reset -q; rm -f '{bad}'", repo, check=False)
            os.makedirs(os.path.dirname(os.path.join(repo, good)), exist_ok=True)
            open(os.path.join(repo, good), "w").write("clean\n")
            r = sh(f"git add '{good}' && scripts/commit.sh -qm 'add {os.path.basename(good)}'",
                   repo, check=False)
            ok(r.returncode == 0, f"commit allowed: file name {good}", r.stderr)
        open(os.path.join(repo, "blob.dat"), "wb").write(b"\x00\x01binary")
        r = sh("git add blob.dat && git commit -qm bin", repo, check=False)
        ok(r.returncode != 0 and ": binary:" in r.stderr, "commit refused: binary file", r.stderr)
        sh("git reset -q; rm -f blob.dat", repo)
        image = base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jR1sAAAAASUVORK5CYII=")
        path = "docs/media/river/sound.png"
        local_image = os.path.join(repo, path)
        os.makedirs(os.path.dirname(local_image))
        with open(local_image, "wb") as f:
            f.write(image)
        sh(f"git add {path}", repo)
        rc, out = run(["staged"], repo)
        ok(rc == 1 and ": binary:" in out, "unreviewed showcase image refused", out)
        allow = os.path.join(repo, "scripts", "publish-allow.tsv")
        with open(allow, "a") as f:
            f.write(f"binary\t{re.escape(path)}\t^{hashlib.sha256(image).hexdigest()}$\treviewed fixture\n")
        sh(f"git add {path} scripts/publish-allow.tsv", repo)
        rc, out = run(["staged"], repo)
        ok(rc == 0, "reviewed showcase image accepted", out)
        sh("scripts/commit.sh -qm 'add reviewed image'", repo)
        rc, out = run(["range", "HEAD^..HEAD"], repo)
        ok(rc == 0, "reviewed showcase image passes commit scan", out)
        with open(local_image, "ab") as f:
            f.write(b"changed")
        rc, out = run(["tree"], repo)
        ok(rc == 1 and ": binary:" in out, "changed showcase image refused", out)
        sh(f"git checkout -- {path}", repo)

        open(os.path.join(repo, "a.txt"), "w").write("ok\nlink 02:11:22:33:44:56\n")
        r = sh("git add a.txt && git commit -qm leak", repo, check=False)
        ok(r.returncode != 0 and "a.txt:2: mac" in r.stderr, "commit refused with file and line", r.stderr)
        sh("git reset -q; rm -f a.txt", repo)

        # commit messages through the hook
        open(os.path.join(repo, "b.txt"), "w").write("fine\n")
        r = sh("git add b.txt && git commit -qm 'fix' -m 'Co-Authored-By: x <x@example.com>'",
               repo, check=False)
        ok(r.returncode != 0 and ": tool:" in r.stderr, "commit-msg hook refuses a credit line", r.stderr)
        r = sh("git commit -qm 'outdoor run at 03:04'", repo, check=False)
        ok(r.returncode != 0 and ": clock-time:" in r.stderr, "commit-msg hook refuses a time", r.stderr)

        # neutral dates: commit.sh, the post-commit net, neutral-dates.sh
        r = sh("scripts/commit.sh -qm 'b: add'", repo, check=False)
        t = sh("TZ=UTC git log -1 --format='%ad|%cd' --date=format-local:%H:%M:%S", repo).stdout.strip()
        ok(r.returncode == 0 and t == "12:00:00|12:00:00", "commit.sh sets 12:00:00 UTC", r.stderr + t)
        open(os.path.join(repo, "c.txt"), "w").write("c\n")
        r = sh("git add c.txt && GIT_AUTHOR_DATE=2026-12-10T15:16:17+0000 GIT_COMMITTER_DATE=2026-12-10T15:16:17+0000 "
               "git commit -qm 'c: add'", repo, check=False)
        t = sh("TZ=UTC git log -1 --format='%ad|%cd' --date=format-local:'%Y-%m-%d %H:%M:%S'", repo).stdout.strip()
        ok(t == "2026-12-10 12:00:00|2026-12-10 12:00:00", "post-commit amends a timed commit", r.stderr + t)
        # range check flags a timed commit made without hooks
        open(os.path.join(repo, "d.txt"), "w").write("d\n")
        sh("git add d.txt && GIT_AUTHOR_DATE=2026-12-11T09:15:00+0000 GIT_COMMITTER_DATE=2026-12-11T09:15:00+0000 "
           "git -c core.hooksPath=/dev/null commit -qm 'd: add'", repo)
        rc, out = run(["range", "HEAD~1..HEAD"], repo)
        ok(rc == 1 and ": date:" in out, "range refuses a commit with a time of day", out)
        rc, out = run(["--no-dates", "range", "HEAD~1..HEAD"], repo)
        ok(rc == 0, "--no-dates skips only the date check", out)
        r = sh("scripts/neutral-dates.sh HEAD~2", repo, check=False)
        rc, out = run(["range", "HEAD~2..HEAD"], repo)
        ok(r.returncode == 0 and rc == 0, "neutral-dates.sh fixes unpushed commits",
           r.stdout + r.stderr + out)
        d = sh("TZ=UTC git log -1 --format=%ad --date=format-local:%Y-%m-%d", repo).stdout.strip()
        ok(d == "2026-12-11", "neutral-dates.sh keeps the date", d)

        # identity
        open(os.path.join(repo, "e.txt"), "w").write("e\n")
        sh("git add e.txt && git -c user.email=real@mail.test -c core.hooksPath=/dev/null "
           "commit -qm 'e: add' --date=2026-12-11T12:00:00+0000", repo,
           env={"GIT_COMMITTER_DATE": "2026-12-11T12:00:00+0000"})
        rc, out = run(["range", "HEAD~1..HEAD"], repo)
        ok(rc == 1 and ": identity:" in out and "real@mail.test" not in out,
           "range refuses another e-mail (masked)", out)
        sh("git reset -q --hard HEAD~1", repo)

        # push hook: wrong URL, leak in an outgoing commit, tags
        bare = os.path.join(tmp, "moto-g7-river-linux.git")
        sh(f"git init -q --bare {bare}", tmp)
        sh(f"git remote add origin {bare}", repo)
        r = sh("git push -q origin main", repo, check=False)
        ok(r.returncode != 0 and ": push-url:" in r.stderr, "pre-push refuses an unexpected URL", r.stderr)
        stdin = f"refs/heads/main {sh('git rev-parse HEAD', repo).stdout.strip()} refs/heads/main {'0'*40}\n"
        rc, out = run(["push", "origin", "git@github.com:alexandergmzx/moto-g7-river-linux.git"],
                      repo, inp=stdin)
        ok(rc == 0, "push check passes a clean branch to the expected URL", out)
        open(os.path.join(repo, "f.txt"), "w").write("SSID: MyNet\n")
        sh("git add f.txt && git -c core.hooksPath=/dev/null commit -qm 'f: add' "
           "--date=2026-12-11T12:00:00+0000", repo, env={"GIT_COMMITTER_DATE": "2026-12-11T12:00:00+0000"})
        stdin = f"refs/heads/main {sh('git rev-parse HEAD', repo).stdout.strip()} refs/heads/main {sh('git rev-parse HEAD~1', repo).stdout.strip()}\n"
        rc, out = run(["push", "origin", "https://github.com/alexandergmzx/moto-g7-river-linux"],
                      repo, inp=stdin)
        ok(rc == 1 and ": network-name:" in out, "push check refuses a leak in an outgoing commit", out)
        sh("git reset -q --hard HEAD~1", repo)
        sh("git -c core.hooksPath=/dev/null tag -a v1 -m 'release at 19:30'", repo,
           env={"GIT_COMMITTER_DATE": "2026-12-11T12:00:00+0000"})
        stdin = f"refs/tags/v1 {sh('git rev-parse v1', repo).stdout.strip()} refs/tags/v1 {'0'*40}\n"
        rc, out = run(["push", "origin", "git@github.com:alexandergmzx/moto-g7-river-linux.git"],
                      repo, inp=stdin)
        ok(rc == 1 and ": clock-time:" in out, "push check reads annotated tag messages", out)
        rc, out = run(["push", "origin", "git@github.com:alexandergmzx/moto-g7-river-linux.git"],
                      partial, inp="")
        ok(rc == 1 and "lacks identifier kinds" in out, "push is always strict", out)

        # history: every blob ever, also removed ones
        open(os.path.join(repo, "g.txt"), "w").write("deskhost-fake\n")
        sh("git add g.txt && git -c core.hooksPath=/dev/null commit -qm g && git rm -q g.txt && "
           "git -c core.hooksPath=/dev/null commit -qm 'g: rm'", repo)
        rc, out = run(["--no-dates", "history"], repo)
        ok(rc == 1 and "g.txt@" in out and ": identifier:" in out,
           "history finds an identifier in a deleted file", out)
        rc, out = run(["--no-dates", "tree"], repo)
        ok(rc == 0, "tree check is clean once the file is gone", out)

        # mutation check: removing any rule must make some blocking case pass
        src = open(ENGINE).read()
        rule_names = sorted({c[0] for c in CASES} - {"identifier"})
        for rule in rule_names:
            mutated = os.path.join(tmp, f"guard-without-{rule}.py")
            m = src.replace("COMPILED = [", f"RULES = [r for r in RULES if r[0] != {rule!r}]\nCOMPILED = [", 1)
            open(mutated, "w").write(m)
            rcs = text_cases(repo, engine=mutated, only_rule=rule)[rule]
            ok(0 in rcs, f"mutation: without [{rule}] some test fails", f"rcs {rcs}")
        import importlib.util
        spec = importlib.util.spec_from_file_location("guard", ENGINE)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        engine_rules = {r[0] for r in mod.RULES}
        untested = engine_rules - set(rule_names)
        ok(not untested, "every rule has test cases", ", ".join(sorted(untested)))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"publish-guard tests: {passed} passed, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
