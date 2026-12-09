# Moto G7 (river)

The serial and IMEI live in this file only. Logs elsewhere are stripped of them.

## Identity

| Field | Value |
| --- | --- |
| Model | Moto G7, XT1962-4 (`sku`), 4 GB / 64 GB eMMC, SDM632 |
| Serial | <SERIAL> |
| IMEI | <IMEI> (from Motorola fastboot, 2026-12-09) |
| Bootloader | MBM-2.1-river_retail-f238a87f119-210125, `securestate: flashing_unlocked` |
| Baseband | M632_43.192.01.165R RIVER_LATAM_CUST, carrier `openmx` |
| Last stock build | motorola/river/river:10/QPUS30.52-16-2-13 |
| Slots | A/B; active `a`. Slot b content unknown: never `set_active` on this phone |

## The two fastboots

| | Motorola fastboot | lk2nd fastboot |
| --- | --- | --- |
| How to enter | Power + Volume Down from off | Hold Volume Down **only** while lk2nd starts (both volume keys = EDL; leave EDL by holding Power 10 to 15 s) |
| USB ID | 22b8:2e80 "Fastboot river S" | 18d1:d00d |
| `getvar product` | `river` | `lk2nd-msm8953` |
| Identity | `sku XT1962-4` | `lk2nd:device river`, `lk2nd:compatible motorola,river` |
| `boot_a` | whole partition, 0x2000000 | 0x1F80000, after a virtual `lk2nd` of 0x80000 |
| Writes | refused `userdata` ("flash permission denied") | accepts every partition, protected ones included |
| Reads | none | `fastboot fetch`, `max-fetch-size` 0x1FE00000 |
| lk2nd version | | 23.1-r0-postmarketos, panel `qcom,mdss_dsi_mot_boe_624_1080p_vid_v0` |

Sizes: `system_a` 2,952,790,016 bytes (the 3.25 GB rootfs image does not fit), `userdata`
53,729,016,832 bytes, `dtbo_a` 8 MiB.

## Getting a shell

Official Nura images boot with SSH off, and touch does not work, so:

1. Restart (hold Power about 10 s). Touch no volume key while the first screens pass.
2. When the Nura boot splash appears, hold Volume Down about 10 s.
3. From the PC: `telnet 172.16.42.1 23` gives a root shell in the boot ramdisk
   (`pmos_continue_boot` resumes the boot).

## Timeline

| Date | Event |
| --- | --- |
| 2026-12-09 | Stock Android checks; `android-sensors.txt` saved |
| 2026-12-09 | Bootloader unlocked with Motorola's code |
| 2026-12-09 | Motorola fastboot: `dtbo_a` ← `dtbo-motorola-river.img`, `boot_a` ← `…-lk2nd.img`; `userdata` refused |
| 2026-12-09 | lk2nd fastboot: `userdata` ← official `20261207-1652-nura-v26.12-phosh-qcom-msm8953.img` (by Alexander); Nura v26.12 boots; touch dead |
| 2026-12-09 | Local copy of the rootfs image edited (sshd symlink); kept as `-edited-20261209`, never flashed |
| 2026-12-09 | Backup of every small partition with `fastboot fetch` from lk2nd (`2026-12-10-fetch`) |

## Backups

| Folder (under `backups/river/`) | Method | Content |
| --- | --- | --- |
| `2026-12-10-fetch` | `scripts/backup-modem.sh river` from lk2nd fastboot, after the first Nura boot | 58 partitions, 495 MB: everything except `userdata`, `system_*`, `vendor_*`, `oem_*`. Each read twice and identical; `persist` passes `e2fsck -fn`. |

Truly empty on this phone: `boot_a` past lk2nd, `carrier`, `devinfo`, `dpo`, `fsc`, `metadata`,
`mota`, `msadp`, `padA`, `ssd`, `syscfg`, `vbmeta_a`, `vbmeta_b`. Slot b holds firmware
(`sbl1`, `aboot`, `tz`, `modem`, …) close to slot a's but not byte-identical; `boot_b` and
`dtbo_b` are still the stock Android ones. Nura's `rmtfs` runs read-only (`-r`), so the first
boot did not write `modemst1`/`modemst2`.

## What works

| Feature | Stock Android | Nura v26.12 |
| --- | --- | --- |
| Touch | Works | Broken (no response) |
| Display | Works | Works |
| USB networking | | Works |
| Wi-Fi | Works | |
| Mobile data (Telcel) | Works | |
| SMS | | |
| Calls | | |
| GPS | | |
| Audio | | Broken (known) |
| IMU | Works | Broken (known; sensor hub) |

## Images

| File | Source |
| --- | --- |
| `dtbo-motorola-river.img` | github.com/barni2000/dtbo-lk2nd release v2025.12.21 (SHA-256 matches GitHub's asset digest) |
| `…-lk2nd.img`, rootfs `.img` | images.nura.eco/bpo/v26.12/qcom-msm8953/phosh/20261207-1652/ (published `.xz` SHA-256 checked) |
