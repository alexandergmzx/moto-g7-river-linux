#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Publishing guard: refuse what must not leave this machine (docs/privacy-policy.md).

One rule table for every check. check-private.sh and check-publish.sh are thin wrappers,
scripts/redact.sh fixes logs with the same patterns, and the git hooks in .githooks/ call this.

Usage:
  publish-guard.py staged                 added lines, names and binaries of the staged changes
  publish-guard.py message FILE           a commit message
  publish-guard.py range A..B|REV         messages, identity, dates and changes of those commits
  publish-guard.py push REMOTE URL        pre-push hook (ref lines on stdin); always strict
  publish-guard.py tree                   every tracked file in the working tree
  publish-guard.py history                every blob, path, message, tag, identity and date
  publish-guard.py text LABEL [PATH]      text on stdin (tests, redact.sh self-check)
  publish-guard.py kinds                  which identifier kinds private.md has (no values)
  publish-guard.py redact                 stdin to stdout with every finding replaced
                                          (scripts/redact.sh); clock times become t+<offset>

Options (before the mode):
  --strict          every required identifier kind must be in private.md (push, history: always)
  --private FILE    read identifiers from FILE instead of devices/*/private.md (repeatable)
  --no-dates        skip the neutral-date check (range/history on the old, unrewritten history)
  --quiet           print only findings

Exit 0: clean. Exit 1: findings (printed without the private values). Exit 2: usage or setup.
"""
import hashlib
import os
import re
import subprocess
import sys

NOREPLY = "59153209+alexandergmzx@users.noreply.github.com"
AUTHOR = "Alexander Gomez"
PUSH_URL = re.compile(r"^(git@github\.com:|https://github\.com/|ssh://git@github\.com/)"
                      r"alexandergmzx/moto-g7-river-linux(\.git)?/?$")
NEUTRAL_TIME = "12:00:00 +0000"

# --- identifier kinds in private.md --------------------------------------------------------
# A line "- <label>: `value`" belongs to the first kind whose pattern matches the label.
# "`none`" declares that the thing does not exist (e.g. no SIM). Every kind is required in
# strict mode; values are matched case-insensitively, short ones as whole words.
KINDS = [
    ("serial", r"^serial"),
    ("imei", r"\bimei\b"),
    ("email", r"e-?mail"),
    ("phone-number", r"phone number|sim number|msisdn"),
    ("iccid", r"\biccid\b"),
    ("imsi", r"\bimsi\b"),
    ("wifi-mac", r"wi-?fi mac|wlan mac"),
    ("bt-mac", r"bluetooth mac|\bbt mac"),
    ("desktop-mac", r"desktop mac|pc mac"),
    ("router-address", r"router|gateway"),
    ("network-name", r"network|ssid|hotspot"),
    ("lan-address", r"lan ip|ip address"),
    ("desktop-user", r"desktop user|user name"),
    ("hostname", r"hostname"),
    ("pin", r"\bpin\b|password"),
    ("emmc-serial", r"emmc|\bcid\b"),
    ("soc-serial", r"soc serial|chip serial"),
    ("partition-id", r"partition (uuid|id|guid)|partuuid|rootfs uuid|boot uuid"),
    ("connection-id", r"connection (uuid|id)"),
]
OPTIONAL_KINDS = {"lan-address", "other"}


WORD_RULES = {"tool", "personal-wording", "purchase-history"}


def load_words(files):
    """## Private words: '- <rule>: `regex`' lines. Specific words (tool names and other
    words too telling for the rule table) live here, git-ignored, so the published rule table stays generic."""
    out = []
    for f in files:
        try:
            lines = open(f, encoding="utf-8").read().splitlines()
        except OSError:
            continue
        sect = False
        for line in lines:
            if line.startswith("## "):
                sect = line.strip() == "## Private words"
                continue
            m = re.match(r"\s*-\s*([a-z-]+):\s*`([^`]+)`", line) if sect else None
            if m and m.group(1) in WORD_RULES:
                out.append((m.group(1), re.compile(m.group(2), re.I)))
    return out


def load_identifiers(files):
    ids, kinds = [], {}
    for f in files:
        try:
            lines = open(f, encoding="utf-8").read().splitlines()
        except OSError:
            continue
        sect = False
        for line in lines:
            if line.startswith("## "):
                sect = line.strip() == "## Identifiers"
                continue
            if not sect or not line.lstrip().startswith("-"):
                continue
            values = re.findall(r"`([^`]+)`", line)
            if not values:
                continue
            label = line.split("`", 1)[0].lower().lstrip(" -*")
            kind = next((k for k, p in KINDS if re.search(p, label)), "other")
            kinds.setdefault(kind, 0)
            for v in values:
                if v.strip().lower() == "none":
                    continue
                kinds[kind] += 1
                ids.append((kind, v))
    return ids, kinds


def id_patterns(ids):
    out = []
    for kind, v in ids:
        variants = {v}
        if re.fullmatch(r"([0-9a-fA-F]{2}[:-]){5}[0-9a-fA-F]{2}", v):  # every MAC spelling
            h = re.sub(r"[:-]", "", v)
            variants |= {":".join(h[i:i + 2] for i in range(0, 12, 2)),
                         "-".join(h[i:i + 2] for i in range(0, 12, 2)),
                         ".".join(h[i:i + 4] for i in range(0, 12, 4)), h}
        for s in variants:
            e = re.escape(s)
            if len(s) < 8 or s.isdigit():
                e = r"(?<![0-9A-Za-z])" + e + r"(?![0-9A-Za-z])"
            out.append((kind, re.compile(e, re.I)))
    return out


# --- generic rules -------------------------------------------------------------------------
def luhn(d):
    s = 0
    for i, c in enumerate(reversed(d)):
        n = int(c) * (2 if i % 2 else 1)
        s += n - 9 if n > 9 else n
    return s % 10 == 0


PUBLIC_RESOLVERS = {"1.1.1.1", "1.0.0.1", "8.8.8.8", "8.8.4.4", "9.9.9.9"}


def ipv4_ok(m):
    ip = m.group("ip")
    if any((int(p) > 255 or (len(p) > 1 and p[0] == "0")) for p in ip.split(".")):
        return False                      # not an address (a version number)
    if ip in PUBLIC_RESOLVERS:
        return False                      # public DNS used for ping tests
    if re.search(r"(?:version|api|ver|fw|firmware|release|build|v)[ :=]*$", m.string[:m.start()], re.I):
        return False                      # "firmware API 1.5.1.2": a version
    parts = [int(p) for p in ip.split(".")]
    a, b, c, _ = parts
    if a in (0, 127, 255) or (a, b, c) == (172, 16, 42):
        return False                      # unspecified, loopback, masks, the USB network
    if (a, b, c) in ((192, 0, 2), (198, 51, 100), (203, 0, 113)):
        return False                      # documentation examples (RFC 5737)
    return True


def mac_ok(m):
    h = re.sub(r"[^0-9a-f]", "", m.group(0).lower())
    return h not in ("000000000000", "ffffffffffff")


def coord_pair_ok(m):
    a, b = float(m.group(1)), float(m.group(2))
    return abs(a) <= 90 and abs(b) <= 180


def email_ok(m):
    dom, local = m.group("dom").lower(), m.group("local")
    if dom[0].isdigit() or not re.search(r"\.[a-z]{2,}$", dom):
        return False                      # user@172.16.42.1, foo@2.0.so: not e-mail
    if re.search(r"\.(service|socket|target|mount|timer|so|path|slice)$", dom):
        return False                      # systemd templates, HAL names
    if re.match(r"\d{8}|[0-9a-f]{8}-[0-9a-f]{4}-|\d+-\d+-", local) or re.search(
            r"-v\d+-\d+-[0-9a-f]{12}$", local):
        return False                      # a mailing-list Message-ID, not an address
    if m.group(0).lower() == NOREPLY.lower():
        return False
    return not re.search(r"(^|\.)(example\.(com|org|net)|invalid|localhost)$", dom)


H = r"[0-9a-fA-F]"
# Reporting-body prefixes of IMEI type allocation codes in use
IMEI_TAC = {"01", "30", "33", "35", "44", "45", "49", "50", "51", "52", "53", "54", "86", "91", "98", "99"}
RULES = [
    # name, pattern, flags, message, validator
    ("tool", r"co-authored-by:|(?<![A-Za-z])generated with |assisted-by:", re.I,
     "names the tool or carries a credit line", None),
    ("scratch-path", r"/tmp/[a-z]+-\d+/", re.I, "local scratch path", None),
    ("home-path", r"/home/(?!user\b|<)[a-z_][a-z0-9_.-]*|/Users/[A-Za-z]", 0,
     "home folder path (names the desktop user)", None),
    ("mac", r"(?<![0-9A-Fa-f:.-])(?:" + H + r"{2}([:-])(?:" + H + r"{2}\1){4}" + H + r"{2}|"
     + H + r"{4}\." + H + r"{4}\." + H + r"{4})(?![0-9A-Fa-f:.-])", 0, "MAC address", mac_ok),
    ("ipv4", r"(?<![\w.])(?P<ip>\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})(?!\w|\.\d)", 0,
     "IPv4 address (only 172.16.42.x and loopback may appear)", ipv4_ok),
    ("ipv6", r"(?<![0-9A-Za-z:])(?:fe80::?" + H + r"{0,4}|f[cd]" + H + r"{2}:" + H + r"{0,4}:|"
     r"[23]" + H + r"{3}:" + H + r"{1,4}:" + H + r"{0,4}:?|(?:" + H + r"{1,4}:){7}" + H
     + r"{1,4})", re.I, "IPv6 address",
     lambda m: not re.fullmatch(r"(?:" + H + r"{2}:){7}" + H + r"{2}", m.group(0))),
    ("email", r"(?<![\w.+-])(?P<local>[\w.+-]+)@(?P<dom>[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)", 0,
     "e-mail address", email_ok),
    ("phone-number", r"\+52[ -]?\d{2,3}[ -]?\d{3,4}[ -]?\d{4}(?!\d)|(?<![\w.])5[56]\d{8}(?![\w.])",
     0, "phone number", None),
    ("imei", r"(?<![\w.])\d{15}(?![\w.])", 0, "IMEI-shaped number (passes the Luhn check)",
     lambda m: m.group(0)[:2] in IMEI_TAC and luhn(m.group(0))),
    ("imeisv", r"(?<![\w.])35\d{14}(?![\w.])", 0, "IMEISV-shaped number", None),
    ("iccid", r"(?<![\w.])89\d{17,18}F?(?![\w.])", 0, "ICCID-shaped number", None),
    ("imsi", r"(?<![\w.])334\d{12}(?![\w.])", 0, "IMSI (Mexican MCC 334)", None),
    ("coordinates", r"(?<![\d.])(-?\d{1,2}\.\d{4,})\s*[,;/ ]\s*(-?\d{1,3}\.\d{4,})(?![\d.])", 0,
     "latitude/longitude pair", coord_pair_ok),
    ("coordinates-local", r"(?<![\d.])(?:19\.[2-7]\d{3,}|-99\.[0-4]\d{3,})(?![\d.])", 0,
     "a coordinate of the Mexico City area", None),
    ("coordinates-dms", r"\d{1,3}\s*°\s*\d{1,2}\s*['′]\s*(?:\d{1,2}(?:\.\d+)?\s*[\"″]\s*)?[NSEWO]\b",
     0, "degrees-minutes coordinate", None),
    ("coordinates-key", r"\b(?:lat(?:itude)?|lon(?:gitude)?|lng)\b[\"']?\s*[:=]\s*-?\d+\.\d{2,}",
     re.I, "latitude/longitude value", None),
    ("map-link", r"\bgeo:-?\d|maps\.google\.|google\.[a-z.]+/maps|goo\.gl/maps|maps\.app\.goo\.gl|"
     r"openstreetmap\.org/[^\s]*(?:#map=|mlat=)|maps\.apple\.com|@-?\d{1,2}\.\d{3,},-?\d{1,3}\.\d{3,}",
     re.I, "map link or geo: URI", None),
    ("nmea", r"\$(?:G[PNLAB]|BD)(?:GGA|RMC|GLL|GNS|GSA|GSV|VTG|ZDA)\b", 0,
     "NMEA position sentence", None),
    ("cell-id", r"\b(?:cell[ _-]?id|cid|lac|tac|eci|ecgi|enodeb|enb|gnb|nci|location area)\b"
     r"[\"']?\s*[:=]\s*['\"]?(?:0x)?[0-9a-f]{3,}", re.I, "cell or area identifier", None),
    ("network-name", r"\b(?:b?ssid|essid|network name|802-11-wireless\.ssid)\b[\"']?\s*[:=]\s*"
     r"(?!\s*(?:<|REDACTED|\$|--|\*|none\b|\"\"|''|$))\S", re.I, "Wi-Fi network name", None),
    ("epoch-time", r"(?<![\w.])1[78]\d{8}\.\d{3,}(?![\w])|\b(?:ts|time|epoch|timestamp|mtime)\s*[=:]\s*"
     r"1[78]\d{8}(?![\w])|(?<![\w])@1[78]\d{8}(?![\w])", re.I, "Unix timestamp (gives the time of day)", None),
    ("personal-wording", r"\b(?:patio|garden|backyard|balcony|bedroom|living room|"
     r"dev room|my room|at[- ]home|home (?:wi-?fi|network|lan|router)|bought|purchased|"
     r"(?:Alexander|he|she|I)(?:'s| is| was| am)? (?:asleep|sleeping|awake)|while (?:he|she|I) (?:sleeps?|slept)|"
     r"morning|afternoon)\b", re.I,
     "personal or home detail (neutral wording table in docs/privacy-policy.md)", None),
    ("purchase-history", r"\b\d[\d,.]*\s?(?:MXN|USD|pesos|dollars)\b|\bseller\b|listing (?:photos?|price)|"
     r"\(listing \d|\bfree return\b|return window|\brefund(?:ed)?\b|\bpaid\b|account created|"
     r"\b(?:19|20)\d\d account\b|already owned\b", re.I,
     "purchase, account or work detail (docs/privacy-policy.md)", None),
    ("partition-sum", r"(?i)\b(?:persist|fsg|fsc|modemst)\w*\b[^|\n]{0,80}?\b[0-9a-f]{6,64}(?:…|\.\.\.)?",
     0, "checksum of a partition that holds the IMEI or calibration", None),
    ("private-key", r"-----BEGIN [A-Z ]*PRIVATE KEY-----", 0, "private key", None),
    ("token", r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{16}|"
     r"xox[abprs]-[A-Za-z0-9-]{10,}|sk-[A-Za-z0-9_-]{20,}|AIza[0-9A-Za-z_-]{30,}|"
     r"glpat-[A-Za-z0-9_-]{20,})", 0, "access token", None),
    ("ssh-key", r"\b(?:ssh-(?:rsa|ed25519|dss)|ecdsa-sha2-nistp\d+) AAAA[0-9A-Za-z+/]{20,}", 0,
     "SSH public key", None),
    ("uuid", r"(?<![0-9a-fA-F-])" + H + r"{8}-" + H + r"{4}-" + H + r"{4}-" + H + r"{4}-" + H
     + r"{12}(?![0-9a-fA-F-]|@)", 0, "UUID (partition, connection or device ID)", None),
    ("clock-time", r"(?<![\w:./\[])(?:[01]?\d|2[0-3]):[0-5]\d(?::[0-5]\d(?:[.,]\d+)?)?(?!(?!Z\b)\w|:\w|\.\d)"
     r"|(?<![\w:.])(?:[01]?\d|2[0-3]):(?:[0-5]x|xx)\b"
     r"|(?<=\d)T(?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d)?|(?<=\d{8})[Tt](?:[01]\d|2[0-3])[0-5]\d(?:[0-5]\d)?[Zz]?(?!\d)",
     0, "wall-clock time (dates only, see policy)",
     lambda m: not re.fullmatch(r"T?(?:0?0:00(:00(\.0+)?)?|12:00:00)", m.group(0))),
]
COMPILED = [(n, re.compile(p, f), msg, v) for n, p, f, msg, v in RULES]
RULE_NAMES = {r[0] for r in RULES} | {"identifier", "binary", "identity", "date", "push-url"}

# Rules that apply to file names as well as content.
PATH_RULES = {"tool", "mac", "ipv4", "email", "phone-number", "imei", "iccid", "imsi",
              "coordinates", "coordinates-local", "uuid", "clock-time", "home-path"}
CLOCK_IN_PATH = re.compile(r"(?<!\d)(?:[01]\d|2[0-3])[0-5]\d(?:[0-5]\d)?(?=[-_.](?!\d))")


# --- allow list ----------------------------------------------------------------------------
def load_allow(root):
    out, path = [], os.path.join(root, "scripts", "publish-allow.tsv")
    try:
        lines = open(path, encoding="utf-8").read().splitlines()
    except OSError:
        return out
    for n, line in enumerate(lines, 1):
        if not line.strip() or line.startswith("#"):
            continue
        f = line.split("\t")
        if len(f) < 4 or not f[3].strip():
            die(f"publish-allow.tsv:{n}: want rule<TAB>path-regex<TAB>match-regex<TAB>reason")
        rule, prx, mrx = f[0], f[1], f[2]
        if rule not in RULE_NAMES | {"*"} or rule == "identifier":
            die(f"publish-allow.tsv:{n}: unknown or unallowable rule '{rule}'")
        if not prx:
            die(f"publish-allow.tsv:{n}: the path regex may not be empty (use <message> for messages)")
        out.append((rule, re.compile(prx), re.compile(mrx) if mrx else None))
    return out


def die(msg, code=2):
    print(f"publish-guard: {msg}", file=sys.stderr)
    sys.exit(code)


def git(*args, inp=None, ok=(0,)):
    r = subprocess.run(["git", *args], input=inp, capture_output=True)
    if r.returncode not in ok:
        die(f"git {' '.join(args[:3])} failed: {r.stderr.decode(errors='replace').strip()}")
    return r.stdout


def mask(s):
    s = s.replace("\n", " ")
    return (s[:2] + "…" + f"({len(s)} chars)") if len(s) > 2 else "…"


class Guard:
    def __init__(self, root, private_files, strict, dates, quiet):
        self.root, self.strict, self.dates, self.quiet = root, strict, dates, quiet
        self.ids, self.kinds = load_identifiers(private_files)
        self.idpats = id_patterns(self.ids)
        self.words = load_words(private_files)
        self.allow = load_allow(root)
        self.findings = 0
        self.hits = []                    # (line number, rule) of every finding, for tools

    def setup_check(self):
        if not self.ids:
            die("no identifiers loaded (devices/*/private.md missing or empty): refusing, "
                "a guard without identifiers would pass anything", 1)
        if self.strict:
            missing = [k for k, _ in KINDS if k not in self.kinds and k not in OPTIONAL_KINDS]
            if not any(r == "tool" for r, _ in self.words):
                missing.append("private words (a '## Private words' section with a tool line)")
            if missing:
                die("private.md lacks identifier kinds (strict mode): " + ", ".join(missing)
                    + " (add them, or `none` when the thing does not exist)", 1)

    def allowed(self, rule, path, hit):
        p = path if path else "<message>"
        for r, prx, mrx in self.allow:
            if r in (rule, "*") and rule != "identifier" and prx.fullmatch(p) and (mrx is None or mrx.search(hit)):
                return True
        return False

    def report(self, label, line, rule, msg, hit, show=False):
        self.findings += 1
        self.hits.append((line, rule))
        if getattr(self, "silent", False):
            return
        where = f"{label}:{line}" if line else label
        shown = hit if show else mask(hit)
        print(f"publish-guard: {where}: {rule}: {msg} [{shown}]", file=sys.stderr)

    def scan_text(self, label, path, text, line_nos=None):
        """line_nos: optional list of real line numbers for each line of text (diffs)."""
        for i, line in enumerate(text.splitlines()):
            ln = line_nos[i] if line_nos else i + 1
            for kind, rx in self.idpats:
                m = rx.search(line)
                if m:
                    self.report(label, ln, "identifier", f"identifier from private.md ({kind})",
                                m.group(0))
            for name, rx, msg, ok in COMPILED:
                for m in rx.finditer(line):
                    if ok and not ok(m):
                        continue
                    if self.allowed(name, path, m.group(0)):
                        continue
                    self.report(label, ln, name, msg, m.group(0), show=name in SHOWABLE)
            for name, rx in self.words:      # like identifiers: never allow-listed
                for m in rx.finditer(line):
                    self.report(label, ln, name, "private word from private.md", m.group(0))

    def scan_path(self, path):
        for kind, rx in self.idpats:
            if rx.search(path):
                self.report(f"file name {mask(path)}", 0, "identifier",
                            f"identifier from private.md ({kind}) in a file name", path)
        for name, rx, msg, ok in COMPILED:
            if name not in PATH_RULES:
                continue
            for m in rx.finditer(path):
                if (ok and not ok(m)) or self.allowed(name, path, m.group(0)):
                    continue
                self.report(f"file name {path}", 0, name, msg + " in a file name", m.group(0),
                            show=name in SHOWABLE)
        m = CLOCK_IN_PATH.search(os.path.basename(path))
        if m and re.search(r"\d{4}-\d{2}-\d{2}", path) and not self.allowed("clock-time", path, m.group(0)):
            self.report(f"file name {path}", 0, "clock-time", "time of day in a file name",
                        m.group(0), show=True)
        for name, rx in self.words:
            if rx.search(path):
                self.report(f"file name {mask(path)}", 0, name, "private word in a file name", path)
        if path.startswith("backups/"):
            self.report(f"file name {path}", 0, "identifier", "backup folders stay local (their sums "
                        "can fingerprint IMEI-bearing partitions)", path, show=True)
        if path.endswith("private.md") or os.path.basename(path) == ".env":
            self.report(f"file name {path}", 0, "identifier", "this file is never published", path,
                        show=True)

    def showcase(self, path, data):
        digest = hashlib.sha256(data).hexdigest()
        if (not re.fullmatch(r"docs/media/river/[a-z-]+\.png", path)
                or not data.startswith(b"\x89PNG\r\n\x1a\n")
                or not any(rule == "binary" and pattern.pattern == re.escape(path)
                           and match and match.pattern == f"^{digest}$"
                           for rule, pattern, match in self.allow)):
            self.report(path, 0, "binary", "showcase media requires a reviewed path and SHA-256",
                        path, show=True)

    def showcase_changes(self, args, revision):
        names = git(*args, "--name-only", "-z", "--no-renames", "--diff-filter=AMT",
                    "--", "docs/media/river/")
        for raw in filter(None, names.split(b"\0")):
            path = os.fsdecode(raw)
            self.showcase(path, git("show", f"{revision}:{path}"))

    def binary(self, path):
        if not path.startswith("docs/media/river/") and not self.allowed("binary", path, path):
            self.report(path, 0, "binary", "binary file (binaries stay out of git; track sums)",
                        path, show=True)

    def identity(self, c, an, ae, cn, ce, ad, cd):
        label = f"commit {c[:12]}"
        for who, n, e in (("author", an, ae), ("committer", cn, ce)):
            if e.lower() != NOREPLY.lower():
                self.report(label, 0, "identity", f"{who} e-mail is not the no-reply address", e)
            if n != AUTHOR:
                self.report(label, 0, "identity", f"{who} name is not '{AUTHOR}'", n)
        if self.dates:
            for who, d in (("author", ad), ("committer", cd)):
                if not d.endswith(NEUTRAL_TIME):
                    self.report(label, 0, "date", f"{who} date is not {NEUTRAL_TIME} "
                                "(use scripts/commit.sh or scripts/neutral-dates.sh)", d, show=True)

    # --- sources ---------------------------------------------------------------------------
    def scan_diff(self, diff, label_prefix=""):
        """Unified diff (-U0, no --text): added lines per file, new file names, binaries."""
        path, buf, nos, newline = None, [], [], 0

        def flush():
            if path and buf:
                self.scan_text(label_prefix + path, path, "\n".join(buf), nos)

        for raw in diff.splitlines():
            line = raw.decode("utf-8", errors="replace")
            if line.startswith("diff --git "):
                flush()
                path, buf, nos = None, [], []
                continue
            if line.startswith("+++ "):
                path = line[6:] if line.startswith("+++ b/") else None
                if path:
                    self.scan_path(path)
                continue
            if line.startswith("rename to ") or line.startswith("copy to "):
                self.scan_path(line.split(" to ", 1)[1])
                continue
            if line.startswith("Binary files ") and line.endswith(" differ"):
                m = re.search(r" and b/(.*) differ$", line)
                if m:
                    self.scan_path(m.group(1))
                    self.binary(m.group(1))
                continue
            if line.startswith("@@"):
                m = re.search(r"\+(\d+)", line)
                newline = int(m.group(1)) if m else 0
                continue
            if path and line.startswith("+"):
                buf.append(line[1:])
                nos.append(newline)
                newline += 1
        flush()

    def scan_commits(self, revs):
        fmt = "%H%x00%an%x00%ae%x00%cn%x00%ce%x00%ad%x00%cd%x00%B%x00"
        out = git("log", "--reverse", f"--format={fmt}",
                  "--date=format:%Y-%m-%d %H:%M:%S %z", *revs)
        parts = out.decode("utf-8", errors="replace").split("\x00")
        n = 0
        for i in range(0, len(parts) - 8, 8):
            c, an, ae, cn, ce, ad, cd, msg = [p.strip("\n") if j == 0 else p
                                              for j, p in enumerate(parts[i:i + 8])]
            c = c.strip()
            self.identity(c, an, ae, cn, ce, ad, cd)
            self.scan_text(f"message of {c[:12]}", "", msg)
            self.scan_diff(git("show", "--format=", "-U0", "--no-color", "--no-ext-diff",
                               "--first-parent", "-m", c), f"{c[:12]}:")
            self.showcase_changes(("diff-tree", "-r", "--no-commit-id", "--root",
                                   "--first-parent", "-m", c), c)
            n += 1
        return n

    def scan_blobs(self):
        objs = git("rev-list", "--objects", "--all").decode("utf-8", errors="replace").splitlines()
        seen, blobs = set(), []
        for line in objs:
            sha, _, path = line.partition(" ")
            if path:
                self.scan_path(path) if path not in seen else None
                seen.add(path)
                blobs.append((sha, path))
        types = git("cat-file", "--batch-check=%(objectname) %(objecttype)",
                    inp="\n".join(s for s, _ in blobs).encode() + b"\n").decode().split("\n")
        kind = dict(t.split(" ", 1) for t in types if " " in t)
        done = set()
        for sha, path in blobs:
            if kind.get(sha) != "blob" or (sha, path) in done:
                continue
            done.add((sha, path))
            data = git("cat-file", "blob", sha)
            if path.startswith("docs/media/river/"):
                self.showcase(path, data)
                continue
            if b"\0" in data[:8000]:
                self.binary(path)
                continue
            self.scan_text(f"{path}@{sha[:10]}", path, data.decode("utf-8", errors="replace"))
        return len(done)

    def scan_tags(self):
        out = git("for-each-ref", "refs/tags", "--format=%(refname:short)%00%(objecttype)%00"
                  "%(taggeremail)%00%(contents)%00").decode("utf-8", errors="replace").split("\x00")
        for i in range(0, len(out) - 4, 4):
            name, typ, email, body = out[i].strip(), out[i + 1], out[i + 2], out[i + 3]
            self.scan_text(f"tag {name}", "", name + "\n" + body)
            if typ == "tag" and email.strip("<>").lower() != NOREPLY.lower():
                self.report(f"tag {name}", 0, "identity", "tagger e-mail is not the no-reply address", email)


TIMES = re.compile(r"(?<=\d{4}-\d{2}-\d{2})[T ](?P<t1>(?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d)?)"
                      r"(?:[.,]\d+)?(?:Z|[+-]\d{2}:?\d{2}|\s?(?:UTC|GMT|CST|CDT))?"
                   r"|(?<![\w:./\[])(?P<t2>(?:[01]?\d|2[0-3]):[0-5]\d(?::[0-5]\d)?)(?:[.,]\d+)?"
                   r"(?!(?!Z\b)\w|:\w|\.\d)Z?(?:\s?(?:UTC|GMT|CST|CDT))?")


EPOCH = re.compile(r"(?P<k>(?:\b(?:ts|time|epoch|timestamp|date|mtime|at)\s*[=:]\s*|@)?)"
                   r"(?<![\w.])(?P<e>1[78]\d{8}(?:\.\d+)?)(?![\w])")


def offset(d, wrap):
    """Signed offset text: t+4m10s, t-1h05m (clock times wrap at midnight)."""
    if wrap and d > wrap // 2:
        d -= wrap
    elif wrap and d < -wrap // 2:
        d += wrap
    sign, d = ("-" if d < 0 else "+"), abs(d)
    return f"t{sign}{d // 3600}h{d % 3600 // 60:02d}m" if d >= 3600 else f"t{sign}{d // 60}m{d % 60:02d}s"


def redact(g, text):
    """Replace identifiers and findings; clock times become offsets from the first one."""
    t0 = []

    def rel(m):
        t = m.group("t1") or m.group("t2")
        if re.fullmatch(r"0?0:00(:00)?", t):
            return m.group(0)
        h, mi, *sec = (int(x) for x in t.split(":"))
        v = h * 3600 + mi * 60 + (sec[0] if sec else 0)
        if not t0:
            t0.append(v)
        return (" " if m.group(0)[0] in "T " else "") + offset(v - t0[0], 86400)

    e0 = []

    def rel_epoch(m):
        v = float(m.group("e"))
        if not e0:
            e0.append(v)
        return m.group("k") + offset(int(v - e0[0]), None)

    text = re.sub(r"androidboot\.serialno=\S*", "androidboot.serialno=REDACTED", text)
    text = re.sub(r"(Linux version \S+ )\([^)@ ]+@[^) ]+\)", r"\1(builder@host)", text)
    for _, rx in sorted(g.idpats, key=lambda p: -len(p[1].pattern)):
        text = rx.sub("REDACTED", text)
    text = re.sub(r"(?<=\d{8})[Tt](?:[01]\d|2[0-3])[0-5]\d(?:[0-5]\d)?[Zz]?(?!\d)", "", text)
    text = re.sub(r"(?<![\w:.])(?:[01]?\d|2[0-3]):(?:[0-5]x|xx)\b", "t+?", text)
    text = TIMES.sub(rel, text)
    text = EPOCH.sub(rel_epoch, text)
    for name, rx in g.words:
        if name != "tool":
            text = rx.sub(f"REDACTED-{name.upper()}", text)
    for name, rx, _, ok in COMPILED:
        if name in ("tool", "clock-time"):
            continue
        text = rx.sub(lambda m: m.group(0) if ok and not ok(m) else f"REDACTED-{name.upper()}", text)
    return text


SHOWABLE = {"tool", "personal-wording", "scratch-path", "clock-time", "binary", "nmea", "map-link"}


def main(argv):
    root = git("rev-parse", "--show-toplevel").decode().strip()
    os.chdir(root)
    strict, dates = False, True
    quiet, private = False, []
    while argv and argv[0].startswith("--"):
        o = argv.pop(0)
        if o == "--strict":
            strict = True
        elif o == "--no-dates":
            dates = False
        elif o == "--quiet":
            quiet = True
        elif o == "--private" and argv:
            private.append(argv.pop(0))
        else:
            die(f"unknown option {o}")
    if not argv:
        die(__doc__.strip().split("\n\n")[1], 2)
    mode, args = argv[0], argv[1:]
    if mode in ("push", "history"):
        strict = True
    if not private:
        d = os.path.join(root, "devices")
        private = sorted(os.path.join(d, x, "private.md") for x in
                         (os.listdir(d) if os.path.isdir(d) else []))
    g = Guard(root, private, strict, dates, quiet)

    if mode == "kinds":
        for k, _ in KINDS:
            n = g.kinds.get(k)
            print(f"{k:16} {'missing' if n is None else ('none' if n == 0 else n)}")
        if "other" in g.kinds:
            print(f"{'other':16} {g.kinds['other']} (label matched no kind)")
        return 0
    g.setup_check()
    what = mode
    if mode == "redact":
        sys.stdout.write(redact(g, sys.stdin.read()))
        return 0
    if mode == "staged":
        g.showcase_changes(("diff", "--cached"), "")
        g.scan_diff(git("diff", "--cached", "-U0", "--no-color", "--no-ext-diff", "-M"))
    elif mode == "message":
        if len(args) != 1:
            die("usage: message FILE")
        text = "\n".join(l for l in open(args[0], encoding="utf-8", errors="replace").read()
                         .splitlines() if not l.startswith("#"))
        g.scan_text("commit message", "", text)
    elif mode == "range":
        if len(args) != 1:
            die("usage: range A..B")
        what = f"range, {g.scan_commits([args[0]])} commits"
    elif mode == "push":
        if len(args) != 2:
            die("usage: push REMOTE URL (ref lines on stdin)")
        if not PUSH_URL.match(args[1]):
            g.report("push", 0, "push-url", "push target is not the expected repository", args[1],
                     show=True)
        z = "0" * 40
        n = 0
        for line in sys.stdin.read().splitlines():
            f = line.split()
            if len(f) != 4 or f[1] == z:
                continue
            lref, lsha, rref, rsha = f
            if lref.startswith("refs/tags/"):
                t = git("cat-file", "-t", lsha).decode().strip()
                g.scan_text(f"tag {lref[10:]}", "", lref[10:])
                if t == "tag":
                    body = git("cat-file", "tag", lsha).decode("utf-8", errors="replace")
                    g.scan_text(f"tag {lref[10:]}", "", body.split("\n\n", 1)[-1])
                    m = re.search(r"^tagger .*<([^>]*)>", body, re.M)
                    if not m or m.group(1).lower() != NOREPLY.lower():
                        g.report(f"tag {lref[10:]}", 0, "identity", "tagger is not the no-reply address",
                                 m.group(1) if m else "?")
                    lsha = git("rev-parse", lsha + "^{}").decode().strip()
            revs = [f"{rsha}..{lsha}"] if rsha != z else [lsha, "--not", f"--remotes={args[0]}"]
            n += g.scan_commits(revs)
        what = f"push, {n} commits"
    elif mode == "tree":
        files = git("ls-files", "-z").decode("utf-8", errors="replace").split("\0")
        for p in filter(None, files):
            g.scan_path(p)
            try:
                data = open(p, "rb").read()
            except OSError:
                continue
            if p.startswith("docs/media/river/"):
                g.showcase(p, data)
            elif b"\0" in data[:8000]:
                g.binary(p)
            else:
                g.scan_text(p, p, data.decode("utf-8", errors="replace"))
        what = f"tree, {len(files) - 1} files"
    elif mode == "history":
        n = g.scan_commits(["--all"])
        b = g.scan_blobs()
        g.scan_tags()
        what = f"history, {n} commits, {b} blobs"
    elif mode == "text":
        if not 1 <= len(args) <= 2:
            die("usage: text LABEL [PATH]")
        g.scan_text(args[0], args[1] if len(args) > 1 else args[0], sys.stdin.read())
    else:
        die(f"unknown mode {mode}")
    if g.findings:
        print(f"publish-guard: blocked, {g.findings} finding(s) (docs/privacy-policy.md; "
              "false positives go in scripts/publish-allow.tsv)", file=sys.stderr)
        return 1
    if not quiet:
        print(f"publish-guard: ok ({what}; {len(g.ids)} identifiers"
              f"{', strict' if strict else ''})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
