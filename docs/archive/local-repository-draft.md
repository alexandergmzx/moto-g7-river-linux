# Local repository (draft)

> Imported from the earlier planning document "Linux mobile - IMU & Community Roadmap", tab "Local repository", on 2026-12-10. This file is now the source; the doc is no longer updated.

One git repository at `<repo>` holds every phone: a folder per device with its notes, flash plan and log, shared scripts that refuse to flash the wrong phone, and git-ignored folders for images and modem backups. Adding a device, Nura or LineageOS, means copying the template folder and filling in two files.

## Layout

```text
<repo>/
├── (rules file)            local lab rules, read before any work
├── README.md               device list and status
├── .gitignore
├── devices/
│   ├── _template/          device.md + flash.conf to copy
│   ├── river/              Moto G7 (Nura)
│   ├── marble/             POCO F5 (Nura, if kept)
│   └── mondrian/           POCO F5 Pro (LineageOS)
│       ├── device.md       identity, state, what works
│       ├── flash.conf      expected fastboot product + partition plan
│       ├── flash.log       appended by scripts/flash.sh
│       └── logs/           dmesg, android-sensors.txt, test notes
├── images/                 ignored, except SHA256SUMS
│   ├── SHA256SUMS
│   └── <codename>/...
├── backups/                ignored: modemst1, modemst2, fsg, persist per device
└── scripts/
    ├── flash.sh            checks product + checksums, asks, flashes, logs
    └── backup-modem.sh     copies the IMEI and calibration partitions off a phone
```

## Devices

| Codename | Phone | OS target | fastboot `product` | State |
| --- | --- | --- | --- | --- |
| `river` | Moto G7 (XT1962-4) | Nura v26.12, Phosh | `river` (confirm on first connect) | Bootloader unlocked December 9, 2026; Nura not flashed yet |
| `marble` | POCO F5 | Nura (iLtanaka's fork) | `marble` (confirm) | Locked; decision pending |
| `mondrian` | POCO F5 Pro | LineageOS | `mondrian` (confirm) | Locked; unlock pending |

## Setup steps

1. `cd <repo> && git init`, then create the folders above.
2. Paste the rules file, `.gitignore` and the two scripts below; `chmod +x scripts/*.sh`.
3. Move the files already downloaded into `images/river/` and record their checksums (next section).
4. Copy `devices/_template` to `devices/river`, fill in `device.md` and `flash.conf`.
5. Make the first commit.
6. If the repository ever gets a GitHub remote, keep it private: `device.md` holds serial numbers.

## Checksums

Nura publishes SHA-256 sums for the compressed `.xz` files; check those first, then record the decompressed images, which is what `flash.sh` verifies.

```bash
cd <repo>/images
sha256sum river/*.xz            # compare with images.nura.eco
unxz river/*.xz
sha256sum river/*.img >> SHA256SUMS
```

## Rules file

```markdown
# Phone lab

Phones I flash with Nura (postmarketOS) or LineageOS. One folder per device in `devices/<codename>/`.
Roadmap and decisions live in the planning document "Linux mobile - IMU & Community Roadmap".

## Rules

- Never run `fastboot flash`, `fastboot erase`, `fastboot oem unlock`, `fastboot -w` or `dd` to a phone without showing me the exact command and getting a yes in chat.
- Flash only through `scripts/flash.sh <codename>`; it checks the connected phone's `fastboot getvar product` and the image checksums first.
- Never write or erase `persist`, `modemst1`, `modemst2`, `fsg`, or any bootloader/firmware partition (`abl`, `xbl`, `tz`, `modem`). They hold the IMEI and calibration.
- Before the first Nura boot of a device is used for anything else, back up those partitions with `scripts/backup-modem.sh`.
- After every flash, unlock or OS change, update `devices/<codename>/device.md` (state section) and commit.
- Images and backups never go into git; only `images/SHA256SUMS` does.
- Keep logs (`dmesg`, `android-sensors.txt`, test results) in `devices/<codename>/logs/` with the date in the file name.

## Devices

| Codename | Phone | Target |
| --- | --- | --- |
| river | Moto G7 XT1962-4 | Nura, generic qcom-msm8953 |
| marble | POCO F5 | Nura, iLtanaka's fork |
| mondrian | POCO F5 Pro | LineageOS |
```

## .gitignore

```gitignore
images/*
!images/SHA256SUMS
backups/
*.img
*.xz
*.zip
```

## Device template

`devices/_template/device.md`:

```markdown
# <Phone name> (<codename>)

| Field | Value |
| --- | --- |
| Model | |
| Serial | |
| fastboot product | |
| Carrier / channel | |
| Received | date |

## State

| Date | Event |
| --- | --- |
| | Bootloader unlocked |
| | Modem partitions backed up |
| | OS flashed (image name) |

## What works

| Feature | Stock Android | Current OS |
| --- | --- | --- |
| Wi-Fi | | |
| Mobile data (Telcel) | | |
| Calls / SMS | | |
| GPS | | |
| Touch | | |
| Audio / 3.5 mm jack | | |
| Cameras | | |
| IMU | | |
```

`devices/_template/flash.conf` — one step per line; `@reboot-bootloader` reboots between steps:

```text
PRODUCT=<value of fastboot getvar product>
# partition   image path under images/
```

## Flash plans

`devices/river/flash.conf` (Nura, prebuilt v26.12 Phosh):

```text
PRODUCT=river
dtbo      river/dtbo-motorola-river.img
boot      river/20261207-1652-nura-v26.12-phosh-qcom-msm8953-lk2nd.img
userdata  river/20261207-1652-nura-v26.12-phosh-qcom-msm8953.img
```

`devices/mondrian/flash.conf` (LineageOS; the recovery then sideloads the ROM zip by hand):

```text
PRODUCT=mondrian
boot         mondrian/boot.img
dtbo         mondrian/dtbo.img
vendor_boot  mondrian/vendor_boot.img
@reboot-bootloader
recovery     mondrian/recovery.img
```

## scripts/flash.sh

```bash
#!/usr/bin/env bash
# Usage: scripts/flash.sh <codename>     e.g. scripts/flash.sh river
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
dev="$root/devices/${1:?codename}"
conf="$dev/flash.conf"
[ -f "$conf" ] || { echo "Missing $conf"; exit 1; }

expected=$(sed -n 's/^PRODUCT=//p' "$conf")
actual=$(fastboot getvar product 2>&1 | awk '/^product:/{print $2}')
[ "$actual" = "$expected" ] || { echo "Connected: '$actual', expected: '$expected'. Stopping."; exit 1; }

plan=$(grep -v -e '^PRODUCT=' -e '^#' -e '^[[:space:]]*$' "$conf")
cd "$root/images"
while read -r part img; do
  [ "$part" = "@reboot-bootloader" ] && continue
  case "$part" in
    persist|modemst1|modemst2|fsg|modem*|abl*|xbl*|tz*) echo "Refusing protected partition: $part"; exit 1 ;;
  esac
  line=$(grep -F "  $img" SHA256SUMS) || { echo "No checksum for $img"; exit 1; }
  echo "$line" | sha256sum --check --quiet || exit 1
done <<< "$plan"

echo "Plan for $actual:"; echo "$plan"
read -rp "Flash it? [y/N] " ok; [ "$ok" = "y" ] || exit 1

while read -r part img; do
  if [ "$part" = "@reboot-bootloader" ]; then fastboot reboot bootloader; sleep 8; continue; fi
  fastboot flash "$part" "$img"
done <<< "$plan"

echo "$(date -Iseconds) $(echo "$plan" | tr '\n' ';')" >> "$dev/flash.log"
echo "Done. Logged to $dev/flash.log"
```

## scripts/backup-modem.sh

Run it once the phone boots Nura and answers over USB SSH; the copies land in `backups/<codename>/`, which git ignores.

```bash
#!/usr/bin/env bash
# Usage: scripts/backup-modem.sh <codename> [ssh-host]   e.g. scripts/backup-modem.sh river user@172.16.42.1
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
out="$root/backups/${1:?codename}"; host="${2:-user@172.16.42.1}"
mkdir -p "$out"
for p in modemst1 modemst2 fsg persist; do
  ssh -t "$host" "sudo dd if=/dev/disk/by-partlabel/$p of=/tmp/$p.img && sudo chmod a+r /tmp/$p.img"
  scp "$host:/tmp/$p.img" "$out/"
  ssh "$host" "rm /tmp/$p.img"
done
sha256sum "$out"/*.img > "$out/SHA256SUMS"
echo "Backed up to $out"
```

## Adding a device

1. Read the device's Nura wiki page or LineageOS install guide; note the fastboot partitions it flashes.
2. Connect it in fastboot and run `fastboot getvar product`; that value is its `PRODUCT`.
3. `cp -r devices/_template devices/<codename>`, fill in `device.md` and `flash.conf`.
4. Put the images in `images/<codename>/` and append their checksums to `SHA256SUMS`.
5. Add a row to the Devices table here and in the rules file, then commit.
