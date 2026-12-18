# Flashing Nura on the Moto G7 (river)

How Nura v26.12 got onto river on 2026-12-09: DTBO and lk2nd from Motorola's fastboot, then
the rootfs to `userdata` from lk2nd's own fastboot. Motorola's fastboot refuses `userdata`
and `system_a` is too small, so the rootfs has to come from lk2nd. `scripts/flash.sh` will
automate these steps from `devices/river/flash.conf` (being written); until then, run the
commands by hand. Every command below writes to the phone: show it to Alexander and get a
yes first (lab safety rules).

## Prerequisites

- Bootloader unlocked (`securestate: flashing_unlocked`; done 2026-12-09).
- `fastboot` on the PC.
- Images in `images/river/`, listed in `images/SHA256SUMS` (sources in
  [device.md](../../devices/river/device.md#images)):

  | Image | Goes to | From which fastboot |
  | --- | --- | --- |
  | `dtbo-motorola-river.img` | `dtbo_a` | Motorola |
  | `20261207-1652-nura-v26.12-phosh-qcom-msm8953-lk2nd.img` | `boot_a` | Motorola |
  | `20261207-1652-nura-v26.12-phosh-qcom-msm8953.img` (official) or `…-sshd.img` (SSH on, see [shell-without-touch.md](shell-without-touch.md)) | `userdata` | lk2nd |

- A partition backup, if Nura has booted before ([backups.md](backups.md)). On a first
  install the backup comes right after lk2nd is on `boot_a`, before anything else is written.
  River has one (`2026-12-10-fetch`); `backup-modem.sh` cannot make a new one until it
  reads `private.md` (step 6).
- **A charged battery, judged by voltage.** Linux never charges river (USB only holds the
  battery) and its percentage is frozen after boot, so neither tells you how full it is.
  Before a flash: charge in Motorola's fastboot for at least 30 minutes; the screen says
  "Battery OK (Charging)" while it charges and "Battery OK" when done
  (it stops near 4.09 V), and if Linux is running, check
  `scripts/river-battery-check.sh write` (estimated rest voltage at least 3.80 V; 3.85 V for
  long writes such as `userdata`). lk2nd's fastboot cannot report the battery and does not
  charge. A write over USB costs little (a 7-minute `userdata` write is at most about 1.5 %
  even if the battery carried it all); the danger is starting low without knowing, or the
  cable dropping out. A dropped cable during a write is a stop: reconnect and check before
  anything else. Motorola's bootloader powers the phone down by itself below its own
  threshold. Rule table: [approvals/README.md](../../devices/river/approvals/README.md#battery-rule-since-2026-12-12).

## The two fastboots

| | Motorola fastboot | lk2nd fastboot |
| --- | --- | --- |
| Enter | Phone off, hold Power + Volume Down | Hold **Volume Down only** while lk2nd starts (after the screen turns on) |
| `lsusb` | `22b8:2e80` | `18d1:d00d` (usb.ids calls it "Xiaomi Mi/Redmi 2 (fastboot)"; ignore the name) |
| `fastboot getvar product` | `river` | `lk2nd-msm8953` |
| Identity check | `getvar sku` → `XT1962-4` | `getvar lk2nd:device` → `river` |
| Writes | refuses `userdata` | accepts every partition, protected ones included |

Both volume keys together while lk2nd starts reboot the phone into EDL (Qualcomm emergency
download). Leave EDL by holding Power for 10 to 15 s.

## Steps

If more than one fastboot device is attached, add `-s <serial>` to every command (the serial
is in `devices/river/private.md`).

1. Check the images on the PC:

       cd images && sha256sum -c SHA256SUMS; cd ..

   Every line must say `OK`. Stop on any `FAILED`.

2. Enter Motorola fastboot (Power + Volume Down from off) and check the phone:

       fastboot devices
       fastboot getvar product        # product: river
       fastboot getvar current-slot   # a

3. Flash the DTBO and lk2nd to slot a:

       fastboot flash dtbo_a images/river/dtbo-motorola-river.img
       fastboot flash boot_a images/river/20261207-1652-nura-v26.12-phosh-qcom-msm8953-lk2nd.img

4. Reboot into lk2nd fastboot:

       fastboot reboot

   When the screen turns on, press and hold **Volume Down only** until lk2nd's fastboot
   screen appears.

5. Check that lk2nd answers and that this is river:

       fastboot getvar product        # product: lk2nd-msm8953
       fastboot getvar lk2nd:device   # lk2nd:device: river
       fastboot getvar current-slot   # current-slot: a

6. If this is a first install and there is no backup yet, run
   `scripts/backup-modem.sh river` now ([backups.md](backups.md)). The script currently
   stops with `no '| Serial | ... |' row in device.md`: it cannot run until it reads
   `private.md` (backups.md, What can go wrong). River already has a backup,
   `backups/river/2026-12-10-fetch`.

7. Flash the rootfs and log it:

       IMG=images/river/20261207-1652-nura-v26.12-phosh-qcom-msm8953-sshd.img
       echo "$(date -Iseconds) flash userdata ${IMG##*/} (lk2nd)" >> devices/river/flash.log
       fastboot flash userdata "$IMG"; echo "$(date -Iseconds) flash userdata exit=$?" >> devices/river/flash.log

   On 2026-12-09 this sent the 3.25 GB image as 5 sparse chunks in 130 s.

8. Boot Nura:

       fastboot reboot

9. Add a line to the timeline in `devices/river/device.md` and commit.

## Verify

- The Nura splash appears, then Phosh.
- The PC gets a USB network interface in `172.16.42.0/24`; `ping 172.16.42.1` answers.
- With the `-sshd` image: `ssh -o UserKnownHostsFile=devices/river/.known_hosts user@172.16.42.1`
  logs in by key.

## What can go wrong

| What you see | Cause | What to do |
| --- | --- | --- |
| `Image not signed or corrupt` on the phone after flashing `boot_a` | Normal warning of an unlocked Motorola bootloader | Nothing |
| `flash permission denied` when flashing `userdata` | Motorola fastboot refuses `userdata`, even unlocked | Flash `userdata` from lk2nd (step 4 onwards) |
| Rootfs does not fit `system_a` | `system_a` is 0xb0000000 = 2,952,790,016 bytes; the rootfs image is 3,252,682,752 bytes | Use `userdata` from lk2nd. The Moto G6 wiki workaround (flash to `system`) does not apply to this image |
| Screen stays black after pressing keys at lk2nd start | Both volume keys were held: the phone is in EDL | Hold Power 10 to 15 s, start again, Volume Down only |
| `getvar product` says `river` when you expected lk2nd | Volume Down was pressed too early or too late | `fastboot reboot`, try the timing again |
| More than one device in `fastboot devices` | Another phone attached | Unplug it, or use `-s <serial>` |

## Do not

- Run `fastboot set_active`. Slot b holds firmware close to slot a's but not identical, and
  `boot_b`/`dtbo_b` are still stock Android; what slot b would boot is unknown. The rmtfs fix
  also hard-codes slot a.
- Flash anything from lk2nd other than `userdata` (and `boot_a`/`dtbo_a` from Motorola
  fastboot). lk2nd does not protect `persist`, `modemst1`, `modemst2`, `fsg_*`, `modem_*`,
  `sbl1_*`, `aboot_*`, `tz_*`, `rpm_*` or the GPT.
- Run `fastboot -w` or `format`. `erase` only as `erase userdata` in Motorola's fastboot for the
  Android trip (`devices/river-android/flash.conf`), with its own yes.
