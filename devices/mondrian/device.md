# POCO F5 Pro (mondrian)

Plan and background: `docs/devices/poco-f5-pro.md`. Serial, IMEI and Xiaomi account data go
in `private.md` next to this file (git-ignored, `## Identifiers` section).

## Identity

| Field | Value |
| --- | --- |
| Model | POCO F5 Pro, 23013PC75G, 12 GB / 256 GB |
| Serial | see `private.md` (not recorded yet) |
| IMEI | see `private.md` (not recorded yet) |
| Target OS | Official LineageOS (install guide is for 24.0), then Magisk and an Ubuntu 22.04 chroot with ROS 2 Humble. Does not boot Nura. |
| Bootloader | Locked |
| `getvar product` | Not confirmed. `flash.conf` says `mondrian`; it may be `taro` or another name |
| Slots | A/B expected (not checked) |

## Next steps

1. Unlock with an eligible Xiaomi account (older than 30 days); Mi Unlock on Windows; the
   unlock wipes the phone.
2. Before that, on stock: firmware on Android 15 with the latest security update, SMS,
   calls and VoLTE checked, Google accounts removed. Checklist in `docs/devices/poco-f5-pro.md`.
3. In fastboot: `fastboot getvar product`, then fix `flash.conf`; record serial in `private.md`.
4. Download the LineageOS images, add their sums, `scripts/flash.sh mondrian`, then
   `--execute`.

## Timeline

| Date | Event |
| --- | --- |
| 2026-12-09 | Decision: the POCO F5 leaves the lab; the F5 Pro gets unlocked next |

## Backups

None yet. After LineageOS and root: back up `modemst1`, `modemst2`, `fsg`, `persist`
before anything else (method not settled: no lk2nd on this phone, so no `fastboot fetch`).

## What works

| Feature | Stock (HyperOS) | LineageOS |
| --- | --- | --- |
| SMS | | |
| Calls / VoLTE | | |
| Wi-Fi | | |
| Cameras via ROS 2 bridge | | |
| IMU via ROS 2 bridge | | |
| Wireless charging | | Listed as supported |

## Images

| File (under `images/mondrian/`) | Source |
| --- | --- |
| | LineageOS download page for mondrian |
