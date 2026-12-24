# riverX15 as the daily kernel, stage A: without charging

Installed on 2026-12-24 ([outcome](#outcome)). [riverX15](riverX15.md) becomes lk2nd's default boot entry, [riverX12](riverX12-daily.md) the second and
Nura's kernel the third. These are writes to `/boot`, `/usr/lib/modules` and one udev rule, so they need an explicit yes below.

**After this stage the phone still does not charge under Linux.** The charger driver is on the disk but stays out: nothing loads it.
Starting it with the system, and turning it off before a restart and before sleep, is stage B with its own record and its own yes.
The [low-battery guard](../../../docs/research/river-lowbatt-short-trial.md) is tested and not installed; it is a separate yes too.

## Why riverX15

It is riverX12 plus four things that each passed on the phone from RAM: proximity that sees a hand, headphone plug detection, the stronger start of a
vibration ([hand checks](riverX14.md#outcome)), and the charger driver with the battery display fix ([acceptance](riverX15.md#outcome),
[charge](riverX15-controller-charge.md)).

## What changes on the phone

| File | Goes to | SHA-256 |
| --- | --- | --- |
| `vmlinuz` | `/boot/riverX15/` | `d99755bd39d00c161c09717f0d745d98e01fd48ea34418cf488f8ce8f90ad038` |
| `initramfs` | `/boot/riverX15/` | `3a7d216b13c8a2c5ae4f6f9c47724e48e4b024924c801b76585560e7567f19d1` |
| `sdm632-motorola-river.dtb` | `/boot/riverX15/` | `8b54c4be91d22ecaea4b3c288ad871660fff79c800410137a767a159e30d7474` |
| module archive, 874 files | `/usr/lib/modules/7.1.3-riverX15-gdfd7223a42f1/` | `69ee06a518ca6901edf15a2ad495f0a135408b65154a73215e00ea3bdb661096` |
| `extlinux.conf` | `/boot/extlinux/` | `08b12a88d436dda90fa7aeb73cc032967818806e505d3404913a53369d98eb2f` |
| today's menu, kept | `/boot/extlinux/extlinux.conf.riverX12` (there since the everyday apps, same content) | `f97b9c8b905c565e48720f4cde9ce6a74193eab548b1bc92fa0604275f4afc2b` |
| `61-river-proximity.rules` | `/etc/udev/rules.d/`, in place of `617b5712…` | `ed13d5ef402b158c1778dfc978bb4c93b3de1ba0884cfd22a9bd78b40ffcddfd` |

- **riverX12 stays as it is:** its files are not written, and its menu entry is today's, byte for byte. So is Nura's.
- Kernel, device tree and initramfs are those of riverX15's normal RAM image (`45ab2808…`). Kernel and device tree are also those of the image that
  passed the acceptance and the charge. **The normal image has never been started**, hence step 3. Its initramfs has the same 606 names
  as riverX12's; only the 102 module files built with the kernel differ. The charger driver is not in it.
- **Boot options:** riverX12's plus `oops=panic` (a kernel oops restarts the phone, as in the tested image), `qcom_smbx` on the block list,
  and `aw8695.aw8691_drive=2`, the stronger vibration start that Alexander wants every day. The last one is not in the RAM image. It sits in the menu
  entry, so going back to riverX12 takes it away too.
- **Near level:** the new rule gives 500 on riverX15 and still 150 on riverX12 and older, by the name of the running kernel. The level and the kernel
  therefore always fit, also after an undo, and the rule can be in place before the menu changes.
- **The river29 entry goes.** Its files are kept in `artifacts/river/river29/` (sums checked first) and, with river26's, on the phone for now.
- Space needed: 28 MB on `/boot`, 62 MB on the root filesystem. The script asks for 66 and 370 MB free. `/boot` had 280 MB free after riverX12's install.

Nothing is flashed or erased, the slot does not change, and no partition is written directly.

## Tools

Local, in `build/riverX15-daily/` (not in Git). `SHA256SUMS` lists the scripts, `files/`, `daily-files.patch` and the reused files; `install.sh` refuses if one differs or
if this table names another list. After an edit: `sums.sh`, then the new sum goes in here.

| File | SHA-256 |
| --- | --- |
| `SHA256SUMS` | `5f4eb95669f6d3854f68d4b672ebd3cead134f183de6e7c0bf2af77dac6baff5` |

| Command | What |
| --- | --- |
| `install.sh check` | Desk only: says what is still missing |
| `install.sh run` | The steps below. Can be repeated after a stop before the menu changed |
| `install.sh after` | The checks again, on the installed kernel, as long as stage B is not in use |
| `install.sh undo` | riverX12's menu back, from any state |
| `install.sh remove` | After an undo: delete riverX15's files and modules, the old near level rule back |

`run` refuses, without contacting the phone, unless all of these exist:

- this record under `devices/river/approvals/riverX15-daily.md`, with a line that starts with "Approval: approved";
- a complete PASS in riverX15's newest acceptance run, with that kit unchanged;
- a passed automatic charge on riverX15 with its present files and this driver file, with the battery display right, and no "no more charging" mark;
- a root filesystem backup at most 3 days old that passes its check, and a copy of it and of the newest partition backup on a second disk, read back
  in full (the folder is in `second-copy.path`);
- every file above and the way-back images with their recorded sums.

It takes the lock of the charging kits, so it never runs beside a charge. On the phone it refuses while a charger module is loaded, while another run's unit
is active, or if stage B's units are already there. **It asks for no restart while a charger module is loaded**; this holds for `undo` too.

**If the USB link drops while the menu is written,** the command may go on by itself on the phone. The script then tells it to stop, waits up to 60 s until it
has ended, and only then reads the menu. If it cannot show that, it says so and asks for `install.sh undo` before any restart.

## Steps

About 7 minutes, phone on USB at 3.80 V estimated or more. Nobody has to press a key if it goes as expected; somebody should be near.

1. riverX12 runs; menu, files and near level rule have the recorded sums; enough space; charge enable reads 00. Read the functions listed under
   "Not covered" on riverX12, to compare with later.
2. Unpack the modules beside their final place, check all 874 sums, then rename the folder. Replace the near level rule.
3. **Start riverX15's normal image from RAM** with these modules and run all checks. Then back to riverX12, which must still have near level 150 and
   charging off. If anything fails, it ends here and `/boot` has not been touched.
4. Write the three kernel files, read them back. Then the menu, as the last write. Read back the sums of the menu and of riverX12's files.
5. Plain restart. riverX15 must start from the disk and pass the same checks. If it does not start, the script puts riverX12's menu back.

The stay-awake helper runs again afterwards if it ran before.

Pass: release `7.1.3-riverX15-gdfd7223a42f1`; no failed service; all module sums right; touch, sound card, Wi-Fi, three remote processors, sensors; speaker caps
817 and 8; plug detection present; proximity supply at 3.0 V, near level 500; vibration option 2 from the menu (0 in step 3); **charger driver on disk, blocked, not
loaded, charge enable 00, battery status "Discharging"**; no new kernel warning; everything in the next table that works on riverX12 works here.

## Not covered by the acceptance run

Its image had 183 of the 874 module files. The others come from the same build, but **have not run on riverX15** until step 3.

| Part | Checked by the script in steps 3 and 5 | By hand after the install |
| --- | --- | --- |
| Bluetooth | `hci0` is there and the Bluetooth service sees it | The paired keyboard reconnects and types; a headphone plays |
| Cameras | Each of the three streams 10 frames, which are dropped | One photo with the Camera app |
| Flash LED | The LED device is there. It is not lit | Torch button on and off |
| Video decoder | The decoder node answers and lists H.264 | One video in Video Player |
| Microphone supply | Loaded | A short recording |
| Proximity service | iio-sensor-proxy offers proximity | A hand over the sensor; **then flat on the glass, still open** ([why](riverX14.md#outcome)) |
| Vibration | The option reads 2, no fault. No pulse | A short tap feels like the strong one in the sitting |
| FM radio app | | It plays, also after Stop and a second start |

riverX12 is read first. A part that already fails there is named in a `NOTE` line and then **stays untested**, even if the result is "every check
passed". The camera list is asked for up to three times: at riverX12's install the comparison was lost because one list came back empty.

The headphone plug is only reported: the installed sound profile does not use it, so nothing switches by itself.

## Way back

- **riverX15 runs, but is not wanted:** `install.sh undo`. By hand on the phone: `sudo cp /boot/extlinux/extlinux.conf.riverX12
  /boot/extlinux/extlinux.conf && sync`, then restart. With stage B in use, its own command turns charging off first.
- **It does not start:** lk2nd never tries the second entry by itself. From a fastboot screen, `install.sh undo` starts riverX12 from RAM
  (`ca97724c…`) and restores the menu, from the saved copy or, if that is damaged, from the PC's. The [bad-boot drill](river-bad-boot-drill.md)
  showed this way with river29. The two images are checked on the PC first; if one is damaged, the script names it and does not touch the phone.
- **Nothing answers:** a crash restarts by itself, after 10 s early in the start, up to 2 minutes later on, and may repeat. Hold Power 10-15 s; from off, hold
  Power + Volume Down until a fastboot screen shows; then `install.sh undo`. Never both volume keys, `set_active` or `fastboot flash`.
- By hand from fastboot: only if `fastboot getvar product` says `river`, `fastboot boot artifacts/river/lk2nd-forcefastboot/lk2nd-23.1-forcefastboot-msm8953.img` and
  wait for `lk2nd-msm8953`; then `fastboot boot artifacts/river/riverX12/ramboot-7.1.3-riverX12-g91c551eeacd7.img`; then the `cp` above.

An undo leaves the new near level rule in place. That is right for riverX12.

## To change together with the install

Until these are done, the tools stop and say so. **The exception is the upgrade guide: run no package upgrade before 2. is done,** because its step 4
would write over the saved riverX12 menu.

**1. The files, kept like riverX12's.** From the repo root:

```sh
a=artifacts/river/riverX15 o=build/riverX15/out r=7.1.3-riverX15-gdfd7223a42f1
mkdir -p $a/boot
cp build/riverX15-daily/files/{vmlinuz,initramfs,sdm632-motorola-river.dtb,extlinux.conf} $a/boot/
cp $o/img/ramboot-$r.img $o/modules-$r.tar $a/ && cp $o/build/.config $a/config-$r
chmod 444 $a/boot/* $a/*-$r*
(cd artifacts && sha256sum river/riverX15/boot/* river/riverX15/*-$r* >> SHA256SUMS)
```

**2. Used every week.** Prepared as one patch, in the same sitting as the install and after 1.:

```sh
git apply build/riverX15-daily/daily-files.patch
mkdir -p devices/river/fixes/proximity && cp build/riverX15-daily/61-river-proximity.rules devices/river/fixes/proximity/
tests/river-upgrade/test_upgrade_check.py && tests/river-apps/test_packages.py
scripts/river-apply-fixes.sh --upgrade-check
```

After an `install.sh undo`: `git apply -R` with the same patch.

| File in the patch | Change | Until then |
| --- | --- | --- |
| `scripts/river-apply-fixes.sh` | `DAILY=riverX15`. Needs 1. first: it reads the menu's sum from `artifacts/SHA256SUMS` | `--upgrade-check` says STOP on the new menu |
| `scripts/river-phone-lib.sh` | `DAILY=riverX15` | `river-packages.sh` and `river-apps.sh` refuse: "not riverX12" |
| `scripts/river-showcase-capture` | riverX15 is accepted too | refuses |
| `tests/river-upgrade/test_upgrade_check.py`, `tests/river-apps/test_packages.py` | riverX12 to riverX15 | they fit the old `DAILY` |
| [upgrading-river.md](../../../docs/guides/upgrading-river.md) | riverX12 to riverX15; steps 4 and 6 use `extlinux.conf.riverX15`, and `extlinux.conf.riverX12` is never written | **Step 4 copies riverX15's menu over `extlinux.conf.riverX12`, the way back.** `install.sh undo` notices and uses the PC's copy; the undo by hand would not |

**3. Test tools that start from riverX12 and expect it after a restart.** They refuse at the start or, if already running, would report the phone as not back. Adapt
each before its next use:

- `build/river-charge-own/own.sh` and everything on top of it: `build/riverX15-charge/charge.sh`, `build/river-charge-replug/replug.sh`. **Their sums hold the
  test passes, so do not edit them.** They work again after an undo; charging on the installed kernel belongs to stage B's tools.
- `build/riverX14/lib.sh`, `build/riverX15/lib.sh` (acceptance and sitting; riverX15's sums are asked for by `install.sh` too).
- `build/river-charge4/charge-stops.sh`, `build/riverX13-ceiling/ceiling.sh`, `build/riverX13-stops/charge-stops.sh`, `build/riverX13/{charge,run12}.sh`,
  `build/river-charger/{watchdog-cutoff,watchdog-bite,charge-reset}.sh`, `build/river-charge-first/first-run.sh`.
- `build/roadmap/backup-and-topup.sh` **(the partition backup)**, `build/handson/ceiling/topup.sh`, `build/handson/steps34/topup.sh` (charging in fastboot).
- `build/handson/contact/cold-boots.sh`, `build/handson/lowbatt/lowbatt.sh` with `lowbatt-phone.sh`, `build/roadmap/drain/arm-drain.sh`,
  `build/handson/drain/drain.sh`, `build/short-unplugged/arm.sh`, `build/overnight/arm-long-run.sh`.
- `build/mobian/start.sh` and `provision.sh`. The Mobian card also uses riverX12's kernel by choice (`boot-image.sh`); that can stay.

**4. Text:** [fixes/README.md](../fixes/README.md) (daily kernel, near level row, a row for this install), the [timeline](../device.md) and its tables, `next-session.md`,
`worklist.md`, the [roadmap](../../../docs/feature-roadmap.md), the [records' rules](README.md) where they name the way back, and the guides for FM radio, apps, camera and fastboot top-up.

A package that runs mkinitfs still rewrites the boot menu with Nura's entry only.

## Tested on the PC, 2026-12-24

`tests/river-x15-daily/run.sh`: four suites, without network, USB devices or sound, on a made-up phone. All passed.

| Suite | Checks | What |
| --- | --- | --- |
| `files` | 29 | The real files: menu entries, options, what lk2nd would start, image against kernel files, initramfs against riverX12's, archive against build, acceptance and charge; dry runs of `modprobe` with the menu's block list on the whole module folder; the near level rule in the PC's udev under seven kernel names; `daily-files.patch` on a copy of the tracked files, with their two test files (15 of 15 each) |
| `check` | 86 | The unmodified phone checks on a made-up `/sys`, `/proc` and tools: a right phone passes, 31 single faults are found, among them a loaded driver, charge enable 01, a missing block list and the old near level |
| `phone` | 1832 | `phone.sh` under `dash` and BusyBox, stopped before, in the middle of and just after every writing command, the last with everything unflushed lost. What would start then was always riverX12 or a complete riverX15. 256 full-disk cases, 86 of them out of space; the PC's stop file before and during `menu` |
| `drivers` | 195 | `install.sh` with the real files: a whole install, undo from the running kernel, from both fastboots and after a dead phone, removal, missing or wrong gates, a held lock, a loaded charger module, a hang on the way into fastboot, 13 kinds of failure, TERM at five moments, too little space; a menu command that goes on after the link is lost (starts late, ends late, never ends); a damaged or missing image of the way back |

Not tested: anything on the phone, and the checks against real hardware answers of riverX15 with all its modules.

Known before the run:

- In 6 of 306 cases a restart into fastboot hung and the phone started normally ([study](../../../docs/research/river-shutdown-hang.md)). The script then asks once more.

## Approval

Approval: approved by Alexander on 2026-12-24 ("yes, install x15"): stage A as written here, without the charger driver loaded.

## Outcome

**Installed on 2026-12-24, passed at the first try, in 5 minutes.** riverX15 starts by default, riverX12 is the second entry with its files unchanged, Nura's kernel the third.

- From RAM and from the disk: every check passed, and everything in the table under "Not covered" that works on riverX12 works here too.
- riverX12 was started once in between with the new near level rule: its own near level and charging off, as before.
- Charger driver on the disk, blocked and not loaded; charge enable 00. Battery 4.061 V before, 4.056 V after, at most 27.9 °C.
- No restart hung. The files are kept in `artifacts/river/riverX15/`, `daily-files.patch` is applied, and `river-apply-fixes.sh --upgrade-check` says OK.
- **A hand flat on the glass, checked the same day: seen.** 3860 to 5864 counts touching, 235 to 243 free, 428 to 443 with a palm held about 3 cm
  above (20 readings each). The near level is 500, so touching counts as near; that palm at 3 cm did not, unlike the one on riverX14.
- Open: the other checks by hand in the table above.
