# <Phone name> (<codename>)

Serial, IMEI and unlock data go in `private.md` next to this file (git-ignored), under a
`## Identifiers` heading with each value in backticks, so `scripts/check-private.sh` can
block them from commits. Strip logs with `scripts/redact.sh`.

To add a phone: copy `devices/_template/` to `devices/<codename>/`, fill this file and
`flash.conf`, put images under `images/<codename>/` and their sums in `images/SHA256SUMS`.

## Before anything else: stock Android ground truth

Done before the unlock (and, for root, right after it, before any other flash); see
`docs/guides/new-phone-before-linux.md`:

- [ ] Every feature tested on stock Android, one recording per microphone included; results noted here
- [ ] Stock images and the full firmware package of the installed build saved, sums recorded
- [ ] `scripts/android-harvest/` run (U0, the hands-on steps), output under `backups/<codename>/`

## Identity

| Field | Value |
| --- | --- |
| Model | <marketing name>, <model number>, <RAM>/<storage>, <SoC> |
| Serial | see `private.md` |
| IMEI | see `private.md` |
| Target OS | Nura <release> (<UI>) / LineageOS <version> |
| Bootloader | Locked / unlocked on <date> via <method> |
| `getvar product` | `<value>` (confirmed on <date> / not yet confirmed) |
| Slots | A/B or single; active slot |

## Timeline

Update after every unlock, flash or OS change, then commit.

| Date | Event |
| --- | --- |
| <date> | Received |

## Backups

| Folder (under `backups/<codename>/`) | Method | Content |
| --- | --- | --- |
| | `scripts/backup-modem.sh <codename>` | `modemst1`, `modemst2`, `fsg`, `persist` at least |

## What works

| Feature | Stock | Target OS |
| --- | --- | --- |
| Display | | |
| Touch | | |
| Wi-Fi | | |
| Mobile data | | |
| SMS | | |
| Calls | | |
| Audio | | |
| GPS | | |
| Sensors (IMU) | | |

## Images

| File (under `images/<codename>/`) | Source |
| --- | --- |
| | |
