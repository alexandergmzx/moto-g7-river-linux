# Backing up river's partitions

`persist`, `modemst1`, `modemst2` and `fsg_*` hold the IMEI, the modem's settings and
calibration; the boot chain (`sbl1`, `aboot`, `tz`, `rpm`, …) is what a brick would need.
None of it can be downloaded again. `scripts/backup-modem.sh` reads every small partition
from lk2nd's fastboot with `fastboot fetch`, which only reads. It was run once, on
2026-12-09 after the first Nura boot, and that copy is the reference.

## Prerequisites

- lk2nd on `boot_a`, phone in lk2nd fastboot (Volume Down only while lk2nd starts; see
  [flashing-river.md](flashing-river.md)). Motorola's fastboot has no `fetch`.
- Exactly one fastboot device attached.
- About 500 MB free under `backups/`.

## Steps

1. Check the phone:

       fastboot getvar product         # product: lk2nd-msm8953
       fastboot getvar lk2nd:device    # lk2nd:device: river
       fastboot getvar max-fetch-size  # 0x1FE00000 on river

2. Run the backup:

       scripts/backup-modem.sh river

   With no partition names it reads every partition the phone lists except `userdata`,
   `system*`, `vendor*` and `oem*`. To read only some: `scripts/backup-modem.sh river persist
   modemst1 modemst2 fsg_a fsg_b`.

   What the script does, and refuses:

   | Check | Effect |
   | --- | --- |
   | One fastboot device, with the serial recorded for river | Otherwise stops |
   | `product` and the `expect` lines of the matching stage in `devices/river/flash.conf` | Otherwise stops; an lk2nd product with no `expect lk2nd:device` line is refused |
   | `max-fetch-size` present | Otherwise stops: this fastboot cannot fetch |
   | Each partition read **twice** into new files and compared | Stops if the reads differ |
   | Size of the read equals `partition-size:<name>` | Stops if not |
   | Output folder `backups/river/<UTC time>-fetch/` | Created new; an existing folder is never reused |
   | Each `.img` made read-only, then `SHA256SUMS` written (also read-only) | |

   It lists partitions that read as all zeros at the end; that can be normal.

3. Copy the new folder to a second disk, and check the copy:

       cp -a backups/river/<folder> /media/<disk>/nura-backups/river/
       (cd /media/<disk>/nura-backups/river/<folder> && sha256sum -c SHA256SUMS)

   Whether the 2026-12-09 backup has been copied to a second disk is not recorded in the repo.

4. Record the folder in the Backups table of `devices/river/device.md` and commit.
   `backups/` is git-ignored; only the record is tracked.

## Verify

    (cd backups/river/2026-12-10-fetch && sha256sum -c --quiet SHA256SUMS) && echo all OK
    e2fsck -fn backups/river/2026-12-10-fetch/persist.img

`persist` passed `e2fsck -fn` on 2026-12-09.

## What is in `backups/river/2026-12-10-fetch`

58 partitions, 495 MB, each read twice and identical:

| Group | Partitions |
| --- | --- |
| Modem, IMEI, calibration | `modemst1`, `modemst2`, `fsg_a`, `fsg_b`, `persist`, `persist2` |
| Boot chain and firmware, both slots | `sbl1_*`, `aboot_*`, `tz_*`, `rpm_*`, `devcfg_*`, `keymaster_*`, `cmnlib_*`, `cmnlib64_*`, `prov_*`, `modem_*`, `dsp_*` |
| Boot images | `boot_a`, `boot_b`, `dtbo_a`, `dtbo_b`, `vbmeta_a`, `vbmeta_b`, `lk2nd` (lk2nd's virtual partition at the start of `boot_a`) |
| Motorola and misc | `utags`, `utagsBackup`, `hw`, `cid`, `frp`, `kpan`, `logo_a`, `logo_b`, `logs`, `misc`, `sp`, `apdp`, `DDR`, `carrier`, `devinfo`, `dpo`, `fsc`, `metadata`, `mota`, `msadp`, `padA`, `ssd`, `syscfg` |

Not read: `userdata`, `system_*`, `vendor_*`, `oem_*` (large; the Nura rootfs and stock
Android, both replaceable).

Truly empty on this phone: `boot_a` past lk2nd, `carrier`, `devinfo`, `dpo`, `fsc`,
`metadata`, `mota`, `msadp`, `padA`, `ssd`, `syscfg`, `vbmeta_a`, `vbmeta_b`.

Slot b holds firmware close to slot a's but not byte-identical; `boot_b` and `dtbo_b` are
still stock Android. Nura's `rmtfs` runs read-only (`-r`), so the first boot did not write
`modemst1`/`modemst2` before the backup.

## What can go wrong

| What you see | Cause | What to do |
| --- | --- | --- |
| `ERROR: no '\| Serial \| ... \|' row in device.md` | The serial moved to `private.md` on 2026-12-10; the script still reads it from `device.md` | Until the script reads `private.md`, it cannot run. Do not put the serial back into `device.md` |
| `ERROR: expected exactly one fastboot device, found 0` (or 2) | Phone not in a fastboot mode, or a second phone attached | Enter lk2nd fastboot; unplug other phones |
| `ERROR: this fastboot does not offer fetch (no max-fetch-size)` | Phone is in Motorola fastboot | Reboot, Volume Down only while lk2nd starts |
| `ERROR: <part>: the two reads differ` | USB error, or the partition changed between reads | Re-run into a new folder; if it repeats, stop and investigate |
| `ERROR: .../<folder> already exists` | Two runs in the same minute | Wait a minute; never reuse a folder |

## Never write a backup back with these tools

There is no restore script, on purpose. Writing `persist`, `modemst*`, `fsg*` or any
boot-chain partition is forbidden by the lab's safety rules; lk2nd would accept such a write without any
check, and a wrong one can lose the IMEI or brick the phone. If a
restore is ever needed, it is a separate, manual decision by Alexander, partition by
partition.
