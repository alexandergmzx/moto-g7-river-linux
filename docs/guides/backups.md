# Backing up river

Two backups, made separately:

- **Partitions** (the first part of this page): modem, calibration, boot chain and boot images,
  read from lk2nd's fastboot.
- **[Root filesystem](#backing-up-the-root-filesystem)**: every file of the installed system and
  `/boot`, copied over SSH while the phone runs. The source for a restore image.

## Backing up the partitions

`persist`, `modemst1`, `modemst2` and `fsg_*` hold the IMEI, the modem's settings and
calibration; the boot chain (`sbl1`, `aboot`, `tz`, `rpm`, …) is what a brick would need.
None of it can be downloaded again. `scripts/backup-modem.sh` reads every small partition
from lk2nd's fastboot with `fastboot fetch`, which only reads. It first ran on
2026-12-09 after the first Nura boot; newer copies are listed in the [River timeline](../../devices/river/device.md#timeline).

### Prerequisites

- lk2nd on `boot_a`, phone in lk2nd fastboot (Volume Down only while lk2nd starts; see
  [flashing-river.md](flashing-river.md)). Motorola's fastboot has no `fetch`.
- Exactly one fastboot device attached.
- About 500 MB free under `backups/`.

### Steps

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

   Which folders have a second copy is noted below the Backups table of [device.md](../../devices/river/device.md).

4. Record the folder in the Backups table of `devices/river/device.md` and commit.
   `backups/` is git-ignored; only the record is tracked.

### Verify

    (cd backups/river/2026-12-10-fetch && sha256sum -c --quiet SHA256SUMS) && echo all OK
    e2fsck -fn backups/river/2026-12-10-fetch/persist.img

`persist` passed `e2fsck -fn` on 2026-12-09.

### What is in `backups/river/2026-12-10-fetch`

58 partitions, 495 MB, each read twice and identical:

| Group | Partitions |
| --- | --- |
| Modem, IMEI, calibration | `modemst1`, `modemst2`, `fsg_a`, `fsg_b`, `persist`, `persist2` |
| Boot chain and firmware, both slots | `sbl1_*`, `aboot_*`, `tz_*`, `rpm_*`, `devcfg_*`, `keymaster_*`, `cmnlib_*`, `cmnlib64_*`, `prov_*`, `modem_*`, `dsp_*` |
| Boot images | `boot_a`, `boot_b`, `dtbo_a`, `dtbo_b`, `vbmeta_a`, `vbmeta_b`, `lk2nd` (lk2nd's virtual partition at the start of `boot_a`) |
| Motorola and misc | `utags`, `utagsBackup`, `hw`, `cid`, `frp`, `kpan`, `logo_a`, `logo_b`, `logs`, `misc`, `sp`, `apdp`, `DDR`, `carrier`, `devinfo`, `dpo`, `fsc`, `metadata`, `mota`, `msadp`, `padA`, `ssd`, `syscfg` |

Not read: `userdata`, `system_*`, `vendor_*`, `oem_*` (large; the Nura rootfs, which has
[its own backup](#backing-up-the-root-filesystem), and stock Android, which is replaceable).

Truly empty on this phone: `boot_a` past lk2nd, `carrier`, `devinfo`, `dpo`, `fsc`,
`metadata`, `mota`, `msadp`, `padA`, `ssd`, `syscfg`, `vbmeta_a`, `vbmeta_b`.

Slot b holds firmware close to slot a's but not byte-identical; `boot_b` and `dtbo_b` are
still stock Android. Nura's `rmtfs` runs read-only (`-r`), so the first boot did not write
`modemst1`/`modemst2` before the backup.

### What can go wrong

| What you see | Cause | What to do |
| --- | --- | --- |
| `ERROR: no '\| Serial \| ... \|' row in device.md` | Old message, fixed on 2026-12-10 | The script reads `- Serial:` from `private.md` (`scripts/backup-modem.sh`, lines 25-28) |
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

## Backing up the root filesystem

`scripts/river-rootfs-backup.sh` copies `/` and `/boot` of the running system over SSH into
`backups/river/<date>-rootfs/`. It only reads: it creates no file on the phone, not even in
`/tmp`, and reading leaves no new access times on the files. The phone's own log gets the usual
lines about the SSH logins and `sudo`.

**The result is private.** It holds the home folder, SSH keys and network passwords.
`backups/` is git-ignored, the script refuses a folder that Git does not ignore, and only this
PC's user can read what it writes. Never share it, and encrypt a second disk that holds a copy.

### Prerequisites

- Phone booted into Nura and reachable over the USB network, cable in for the whole run.
- Battery checked by voltage first (`scripts/river-battery-check.sh`); the gauge's percentage
  is frozen.
- No test running and no SSH session to the phone open: one process talks to the phone at a
  time. The script refuses while it sees an `ssh` to the phone or one of `await-unplugged.py`,
  `phone-sudo.py`, `watchdog-sudo.py` and `bite-sudo.py` on the PC. It does not see other
  programs, such as `fastboot`.
- The phone's `sudo` password in `~/.config/nura-river/sudo-pin` (mode 600). The script passes
  it on stdin and never shows it.
- Free space on the PC for the whole copy uncompressed, plus 2 GB. The script checks.

### Steps

1. Check without copying:

       scripts/river-rootfs-backup.sh --preflight

2. Copy:

       scripts/river-rootfs-backup.sh --run

   The 2026-12-11 copy, made by hand with nearly the same `tar` command, took about 5 minutes
   for 7.2 GB (2.0 GB compressed). The script then reads the archive back on the PC. The
   phone is no longer needed after "done with the phone".

3. Read the `NOTE: mounted separately` lines, if any. Those filesystems (the SD card, for
   example) are not in the backup.

4. Copy the folder to a second disk and verify the copy; this does not need the phone:

       cp -a backups/river/<date>-rootfs /media/<disk>/nura-backups/river/
       scripts/river-rootfs-backup.sh --verify /media/<disk>/nura-backups/river/<date>-rootfs

5. Record the folder in the Backups table of `devices/river/device.md` and commit.

### What is copied

| | |
| --- | --- |
| Copied | Every file, folder, link, FIFO and device node of the root filesystem and `/boot`, with owners as numbers, modes, times, all xattrs (capabilities included) and ACLs |
| Empty folders only | `/proc`, `/sys`, `/dev`, `/run`, `/tmp`, `/var/tmp`, and the mount points of other filesystems. The firmware partitions mounted under `/run` are therefore never copied |
| Not copied | Sockets (programs make them again) |
| Kept on purpose | `/var/cache` (it can hold the packages of an older version) and the logs |

In the archive, `./...` is the root filesystem and `boot/...` is `/boot`.

### What the script checks

| Check | If it fails |
| --- | --- |
| GNU `tar` on the phone (BusyBox's would lose xattrs); enough free space on the PC | Stops before copying |
| The phone reports that `tar` ended, and how | Stops: the stream was cut |
| `tar` had no real error; the only messages are changed or removed files and sockets | Stops |
| The archive ends with tar's end marker and no file in it is short | Stops: truncated |
| Listing the phone's files gave no message except about files that vanished | Stops: the list may be incomplete |
| Files are listed on the phone before and after the copy. Each one that did not change in between is in the archive with the same type, mode, owner, time and size | Stops and names the files |
| A second program (GNU `tar`) reads the same number of entries | Stops |

Files that did change during the copy are normal on a running system (logs, databases). They are
named in `differences.txt`; a database in that list may be inconsistent.

The phone's lists do not include content sums, xattrs or ACLs: those are recorded as they
arrived in the archive. `--verify` checks the sums of all files, then reads the archive again
and compares each entry with `listing.jsonl`, content included.

The work happens in `<date>-rootfs.partial`. It gets its final name only after every check
passed. After a failure or an interrupted copy the folder stays for a look and is **not a
backup**. Delete it by hand and run the script again; there is no resume.

### Getting files back

    d=backups/river/<date>-rootfs
    less $d/listing.txt                      # find the exact name
    mkdir -m 700 /tmp/back
    zstd -dc $d/rootfs-and-boot.tar.zst | tar -x -C /tmp/back -f - ./etc/<file>

Delete the extracted files afterwards. Owners, modes and capabilities are in `listing.jsonl`:

    grep '"path":"./etc/<file>"' $d/listing.jsonl

## Rebuilding the restore image

The restore image is a complete `userdata` image made from a root filesystem backup. It is
built on the PC, without root and without the phone. The last one is
`backups/river/2026-12-11-restore-image`; its folder also holds the two programs used here,
which stay out of Git together with the image.

It needs `fakeroot`, `mke2fs`, `sfdisk`, `debugfs` and `zstd`, and free space for the
uncompressed archive, the extracted tree and both images (about 30 GB for a 7 GB system).

1. Verify the source:

       scripts/river-rootfs-backup.sh --verify backups/river/<date>-rootfs

2. Copy the `-sshd` image of `images/river/` to a work folder and compare its sum with
   `images/SHA256SUMS`. Only its partition table is used. Never open the original for writing.

3. Build. Every path must be **absolute**, and the work folder and the output must not exist:

       R=$PWD/backups/river
       mkdir -m 700 $R/<date>-restore-image
       $R/2026-12-11-restore-image/build-restore-image.sh \
         $R/<date>-rootfs/rootfs-and-boot.tar.zst <work>/sshd-copy.img <work>/build \
         $R/<date>-restore-image/<date>-nura-river-restore.img 9 \
         2>&1 | tee $R/<date>-restore-image/build.log

   `9` is the size of the root filesystem in GiB. It must exceed the space used on the phone
   (the script prints it) by 2 GiB or more; the first boot grows it to the whole partition. The
   filesystems keep the labels and UUIDs that the kernel command line and `fstab` name.

4. Check the result. `e2fsck` must be clean for both filesystems in `build.log`, and every entry
   must be in the image:

       python3 $R/2026-12-11-restore-image/compare-image-tar.py \
         $R/<date>-rootfs/listing.txt <work>/build/p2.img <work>/build/p1.img

   Expected leftovers: `lost+found`, and names that `tar` prints with escapes (non-ASCII
   letters, backslashes), which show up once as MISSING and once as EXTRA. The program stops
   with an error if a name contains a newline.

5. **List the capabilities.** The build does not carry xattrs or ACLs over, so a program that
   had a file capability loses it without any message:

       grep '"capabilities"' $R/<date>-rootfs/listing.jsonl

   Keep that list with the image. After the first boot, set each one again with `setcap`. The
   ACLs of the journal come back at boot.

6. Make the image read-only, write `SHA256SUMS`, record the folder in `devices/river/device.md`
   and delete the work folder: it holds the same private files.

The image is flashed only through `scripts/flash.sh river-return`
(`devices/river-return/flash.conf`). That plan names the image of 2026-12-11; a new image
needs its file name there and its sum in `images/SHA256SUMS`. Flashing replaces all of
`userdata`, so make a fresh backup first if the phone still boots.
