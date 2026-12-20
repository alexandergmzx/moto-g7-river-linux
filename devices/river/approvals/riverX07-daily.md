# riverX07 as the daily kernel

**Superseded on 2026-12-20 by [riverX12](riverX12-daily.md)**, same plan with one gauge fix. Not to be run.

Prepared on 2026-12-19, not run. [riverX07](riverX07.md) becomes lk2nd's default boot entry,
river29 the second and Nura's kernel the third. These are writes to `/boot` and
`/usr/lib/modules`, so they need an explicit yes below. The [bad-boot
drill](river-bad-boot-drill.md) comes first.

## Why riverX07

It is river29 plus a battery percentage that follows the current, touch that recovers with the
screen, a quiet wake from sleep and the FM receiver. It does not charge under Linux.

## What changes on the phone

| File | Goes to | SHA-256 |
| --- | --- | --- |
| `vmlinuz` | `/boot/riverX07/` | `929c2d17f870c16b9497dbef950bc831cac2f502dfefce20f1e927c27af9300d` |
| `initramfs` | `/boot/riverX07/` | `e7d9783d8bf43230b45b34bb10bdd1c3c833a769635b913d4366753f0dbb4cfb` |
| `sdm632-motorola-river.dtb` | `/boot/riverX07/` | `d21a3fbb7896bfa44a9ecdd2a467fd0115650d9dd971529e2e08bb543a3fc63c` |
| module archive, 873 files | `/usr/lib/modules/7.1.3-riverX07-gf0fabe2762f9/` | `8a6c581fc1b461dd1b6827cbf8b4e0d5065eae863bec0e6f68d7ffb97ca6ead7` |
| `extlinux.conf` | `/boot/extlinux/` | `09e2d399bd7ff84e7ff63436a60dfe65f0f55fea8cf436fe3ff286962cab9d83` |
| today's menu, kept | `/boot/extlinux/extlinux.conf.river29` | `d9960f2dc9a04ac4af22c1528fc18ac0aa2b266f33fa723fa567271bc9612d2f` |

- Kernel, device tree and initramfs are, byte for byte, those of riverX07's normal RAM image
  (`3d68160d…`). The kernel and device tree are also those of the acceptance image. The initramfs
  is not: there it carried its own modules. **The normal image has never been started**, hence
  step 3.
- Boot options: river29's plus `qcom_qg.follow_current=1` and `radio_wcnss_fm` on the blacklist,
  the options of the tested image. The FM driver stays off until it is loaded by name. Loading it
  by itself is a separate decision.
- The entries river29 and postmarketOS are byte-identical to today's.
- **The river26 entry goes.** Its files are kept in `artifacts/river/river26/`; the script checks
  their sums first. On the phone, `/boot/river26/` and its modules also stay for now: the undo
  puts back today's menu, which lists river26. Deleting them is a later step after the trial
  period.
- Space needed: 28 MB on `/boot` and 62 MB on the root filesystem. The script asks for 66 and 370
  MB free and refuses below that. `/boot` had about 300 MB free after river29 was installed.

Nothing is flashed or erased, the slot does not change, and no partition is written directly.

## Tools

Local, in `build/roadmap/install-x07/` (not in Git):

| Command | What |
| --- | --- |
| `install.sh check` | Desk only: says what is still missing |
| `install.sh run` | The steps below. Can be repeated after a stop before the menu changed |
| `install.sh after` | The checks again, on the installed kernel |
| `install.sh undo` | river29's menu back, from any state |
| `install.sh remove` | After an undo: delete riverX07's files and modules |

`run` refuses, without contacting the phone, unless all of these exist:

- an approval line below that starts with "Approval: approved";
- a complete PASS in the newest acceptance run;
- a root filesystem backup at most 3 days old that passes its check;
- a copy of it and of the newest partition backup on a second disk, read back in full. The folder
  is written into `second-copy.path` next to the scripts;
- every file above and the way-back images with their recorded sums.

It also refuses after a failed bad-boot drill. If no drill was run, it only prints a note.

## Steps

About 15 minutes, phone on USB at 3.80 V estimated or more.

1. River29 runs; menu and river29's files have the recorded sums; enough space. Read the functions
   listed under "Not covered" on river29, to compare with later.
2. Unpack the modules beside their final place, check all 873 sums, then rename the folder.
3. **Start riverX07's normal image from RAM** with these modules and run all checks. Then back to
   river29. If anything fails, it ends here and `/boot` has not been touched.
4. Write the three kernel files, read them back. Then save today's menu and replace it, as the
   last write. Read back the sums of the menu and of river29's files.
5. Plain restart. riverX07 must start from the disk and pass the same checks. If it does not
   start, the script puts river29's menu back.

Pass: release `7.1.3-riverX07-gf0fabe2762f9`; `follow_current` is `Y`; no failed service; touch,
sound card, Wi-Fi, modem and sensors present; speaker caps 817 and 8; no charger driver; all
module sums right; everything in the next table that works on river29 works here.

## Not covered by the acceptance run

Its image had no room for these modules. They come from the same build as the rest, but **nothing
has run on riverX07 itself** until step 3.

| Part | Modules | Checked by the script in steps 3 and 5 | By hand after the install |
| --- | --- | --- | --- |
| Bluetooth | `btqcomsmd`, `btqca`, `bluetooth`, `rfcomm`, `uhid`, `ecdh_generic`, `ecc`, `af_alg`, `algif_hash`, `algif_skcipher` | `hci0` is there and the Bluetooth service sees it | The paired keyboard reconnects and types; a headphone plays |
| Cameras | `qcom_camss`, `i2c_qcom_cci`, `ov12a10`, `s5k4h7yx`, `s5k5e9`, `v4l2_cci`, `v4l2_fwnode`, `v4l2_async` | Each of the three streams 10 frames, which are dropped | One photo with the camera app |
| Flash LED | `leds_qcom_flash`, `led_class_flash`, `ledtrig_pattern` | The LED device is there. It is not lit | Torch button on and off |
| Video decoder | `venus_core`, `venus_dec`, `venus_enc`, `v4l2_mem2mem`, `videobuf2_*` | The decoder node answers and lists H.264. **No video is decoded** | Nothing to compare with: a decode test is still open for river29 too |
| Microphone supply | `arizona_micsupp` | Loaded | A short recording with each microphone |
| Others | `fuse`, `cpufreq_conservative` | Modules loaded on river29 and not here are listed | |

River29 is read first. A part that already fails there is not counted against riverX07: a `NOTE`
line names it, and it then **stays untested**, even if the result is "every check passed".

## Way back

- **riverX07 runs, but is not wanted:** `install.sh undo`. By hand on the phone: `sudo cp
  /boot/extlinux/extlinux.conf.river29 /boot/extlinux/extlinux.conf && sync`, then restart.
- **It does not start:** lk2nd never tries the second entry by itself. From a fastboot screen,
  `install.sh undo` starts river29 from RAM (`9f080f04…`) and restores the menu over SSH, from the
  saved copy or, if that is damaged, from the PC's. By hand: the commands on the drill's page
  (`DRILL-SHEET.md`), with `extlinux.conf.river29` as the saved file.
- **Nothing answers:** a crash restarts after 10 s early in the boot, after up to 2 minutes later on, and may repeat. Hold Power 10-15 s; from off,
  hold Power + Volume Down until a fastboot screen shows; then `install.sh undo`. Never both
  volume keys, `set_active` or `fastboot flash`.

## To change together with the install

- `scripts/river-apply-fixes.sh`: `DAILY=riverX07`, or `--upgrade-check` says STOP on the new
  menu. It reads the menu's sum from `artifacts/SHA256SUMS`, so the files in `files/` go to
  `artifacts/river/riverX07/boot/`, and the images, modules and configuration next to them.
- The test tools expect river29 after a restart: `build/roadmap/unattended/lib.sh`, the run
  scripts of riverX07 to riverX11 and of the charging steps. **They would report the phone as
  lost.** Adapt each before its next use, or do its test before the install. `install.sh undo`
  works in spite of that mark; `step.sh recover` clears it afterwards.
- [upgrading-river.md](../../../docs/guides/upgrading-river.md),
  [fixes/README.md](../fixes/README.md), the [timeline](../device.md) and the record of each later
  test name river29 as the daily kernel.
- A package that runs mkinitfs still rewrites the boot menu with Nura's entry only.

## Tested on the PC, 2026-12-19

With a fake phone, without network, under `dash` and BusyBox for the phone side:

- **Interruption at every write:** modules, kernel files, menu, undo and removal, each stopped
  before, in the middle of and just after every writing command. "Just after" also loses
  everything not yet flushed. A model of lk2nd's menu reading then decided what would start, and
  file contents were compared. The answer was always river29 or a complete riverX07. Repeating the
  command always finished it, and the undo always gave back today's menu. With the flush taken out
  of the script, the test fails, as it should.
- **Full disk:** 160 cases per shell on a small memory filesystem, 43 of which ran out of space.
  The step ended with a message, the menu and river29 were unchanged, no part of a file was left.
- **The desk side** with the real files: a whole install, undo from the running kernel, from both
  fastboots and after a dead phone (river29 from RAM), removal, 11 kinds of failure, TERM at four
  moments, too little space, and 15 ways of missing or wrong gates.

Phone side 1992 checks, desk side 215 checks, none failed.

Not tested: anything on the phone, and the checks themselves against real hardware answers; the
camera, flash LED and Bluetooth part was tested with recorded or invented text.

## Approval

Approval: withdrawn, see riverX12-daily.md

## Outcome

Pending.
