# Privacy policy for this repository

This repository is meant to be public. This page says what may appear in it, what never
may, and how the checks enforce that. The checks run on every commit and push, and an audit
runs on a fresh clone. When the checks and this page disagree, the page is right, and the
checks get a new rule and a test.

## What may be public

- The author's name, Alexander Gomez, and the GitHub no-reply address
  `59153209+alexandergmzx@users.noreply.github.com`. No other address may appear.
- Country and city: Mexico, Mexico City, the UTC-6 time zone, the carrier, and the FM
  stations received there.
- Dates. Commits, documents and logs carry dates only; every commit time is 12:00:00 UTC on
  the local (Mexico City) calendar date, so late work does not show as the next day.
- Everything about the phone model: kernel logs (redacted), measurements, register dumps,
  and the SHA-256 sums of public images.

## What is never public

**Location**
- Coordinates in any form: decimal pairs, single values near the city, degrees and minutes,
  `geo:` URIs, map links.
- GNSS/NMEA position sentences.
- Cell, area and base-station identifiers.

**Network**
- Wi-Fi and hotspot network names.
- Router and home-network addresses, and every IPv4 address except the USB network
  (`172.16.42.x`), loopback, public DNS resolvers and the documentation ranges.
- Public and link-local IPv6 addresses.
- MAC addresses in any spelling.

**Identifiers**
- Serials, IMEI/IMEISV, ICCID and IMSI.
- Phone numbers and e-mail addresses (other than public maintainer and list addresses in
  references).
- eMMC and SoC serials.
- Partition, filesystem and connection UUIDs.
- The phone's PIN.
- The desktop's user name, host name and home path.
- Checksums of partitions that hold the IMEI or calibration (modemst, fsg, persist).

**Secrets and private files**
- Keys and tokens.
- Media with metadata or room audio. Original captures and recordings stay out of Git.
  Reviewed Phosh screenshots and controlled camera samples may appear as PNGs in
  `docs/media/river/`. Remove metadata and inspect the pixels before approval. The
  guard requires an exact escaped path and anchored SHA-256 in `scripts/publish-allow.tsv`.
- Other binaries. Their sums are tracked instead, except for backups: those stay local.
- `private.md` and the local tool configuration.

**Times of day**
- Clock times anywhere: in text, in logs and in file names. Logs use offsets from their
  first line instead (`t+4m10s`).

**Personal details**
These get neutral wording (see the table below):
- home and household details;
- sleep and wake times;
- purchase and account history;
- signal notes that point at the home;
- the phone's security posture.

## Neutral wording

| Instead of | Write |
| --- | --- |
| patio, garden, window, rooms of the home | outdoors / indoors |
| pets, family, who is in the room | (leave out) |
| asleep, awake, overnight, morning plans | (leave out; the date is enough) |
| "at home", "in my room", "the dev room" | indoors / at the desk |
| bought, returned, account age, shop or listing details | (leave out) |
| no screen lock, unlocked bootloader on a daily phone | (leave out unless it is the subject) |

## The checks

All checks use one rule table: `scripts/publish-guard.py`.
- `scripts/check-private.sh` and `scripts/check-publish.sh` are thin wrappers around it.
- `scripts/redact.sh` rewrites logs with the same table.

Specific words (tool names and other telling words) are refused from the
git-ignored `## Private words` section of `private.md` (``- <rule>: `regex` ``), so the
published rule table stays generic.

Identifiers come from the `## Identifiers` section of each git-ignored
`devices/*/private.md`, one line per item: ``- <label>: `value` ``. The label decides the kind
(see `KINDS` in the engine). A value of `none` declares that the thing does not exist. Run
`publish-guard.py kinds` to see which kinds are present; it never prints the values.

The checks behave as follows:
- With no identifiers loaded, every check refuses.
- Pushing and the history audit are strict: they also refuse if any kind is missing.
- False positives are silenced only in `scripts/publish-allow.tsv`. Each entry names one rule,
  a narrow path and a reason. Identifiers can never be allowed.

The hooks are tracked in `.githooks/`; `scripts/install-hooks.sh` sets `core.hooksPath`.

| Hook | Checks |
| --- | --- |
| pre-commit | staged lines, file names, binaries |
| commit-msg | the message |
| post-commit | sets a neutral date if one slipped through (safety net) |
| pre-push | push target, author/committer identity, neutral dates, every outgoing commit and tag |

New commits get neutral dates from `scripts/commit.sh` (alias `git c`).
`scripts/neutral-dates.sh` fixes unpushed commits that have a time.

Hooks can be skipped on this machine (`--no-verify`), so they are not the last line.
After each push session, `scripts/publish-audit.sh` runs on a fresh clone of the remote. It
checks every blob ever committed, every path, message, tag, identity and date, and runs the
test suite.

What cannot be hidden: GitHub shows when pushes happen. Pushes go out in batches at night.

## Tests

`tests/run.sh` runs these suites:
- `tests/publish-guard/`: one blocking and one near-miss case per leak kind; file names,
  binaries, messages, tags, identity, dates, the zero-identifier and strict cases, the allow
  list; and a mutation check, in which removing any rule must make a test fail;
- `tests/redact/`: every blocking case, once redacted, passes the guard.

A new leak kind gets a rule, a blocking case and a near-miss case in the same commit.
