# riverX20 from RAM: the add-ons of riverX18 in the kernel itself

riverX20 is [riverX18](riverX18.md) plus four changes. Two of them already run on the phone as add-ons beside riverX18.

| Change | Until now |
| --- | --- |
| The battery percentage follows the voltage ([how](../fixes/README.md#battery-percentage-that-follows-the-voltage-2026-12-30)), on by default | A driver file beside the kernel, for riverX18 only |
| 3 seconds before a graphics job counts as hung, in place of 0.5 ([why](../../../docs/research/river-graphics-2026-12-28.md)) | Set by a service at every start |
| Drivers for USB serial adapters with a CH340 or PL2303 chip, as modules | Built beside riverX18, never installed |
| Graphics jobs run in the order of their priority. Before, the most urgent ones got the middle place and the least urgent ones the first ([patch 762800](https://patchwork.freedesktop.org/patch/762800/)) | Not on the phone |

The two test switches of riverX19, which was built and never started, are not in. The charger driver, sound, cameras and everything else are riverX18's, with the same kernel options apart from the two adapter drivers. The test image does not carry those two.
The compiler is the same version line (clang 18), the linker is newer.

## What it changes on the phone

**Nothing is installed, flashed or erased.** The image carries its own modules in memory; the next restart starts riverX18 from the disk as before.

**riverX20 does not charge.** The charging services know riverX18 and riverX15 by name and leave any other kernel alone; one of them only makes sure that charging is off.
Installing riverX20 for good would first need the charging setup extended to it.

| File under `build/riverX20/` | SHA-256 |
| --- | --- |
| `out/accept/ramboot-7.1.3-riverX20.img`, the test image | `daf47a02534c335cac30f93639c09f46728a79c0b9c23c0eb3e879b87377254b` |
| `SHA256SUMS`, the image, the kernel files, the scripts and the reused ones | `bea2a42673bafd83ac603fd462cdeca1aa96daa146b931671bd8a5a13363c1b7` |
| `riverX20.patch`, all changes against riverX15's source | `251dda56d0c425664b24108cc8f4fb4d6927e1f41c1bcc9bd51fcfe16caf22d5` |

After an edit of a script: `sums.sh`, then the new sum of the list goes in here.

## Commands

| Command | What |
| --- | --- |
| `build/riverX20/run.sh check` | PC only: what is still missing |
| `build/riverX20/run.sh run` | The trial, hands-free, about 6 minutes; ends on riverX18 |
| `build/riverX20/run.sh home` | Only the way back, from any state. Needs no approval |
| `tests/river-x20/run.sh` | The trial against a made-up phone, on the PC |

Built a second time on 2026-12-31, before any start, after a review: the adapter drivers came in, the trial asks the lock screen itself whether it is open, and it no longer takes River's own two-minute gauge timer for another run.

On the phone, `sudo river-charging off` before it and `sudo river-charging on` after it.

## What it checks

1. On riverX18: scrolling in Settings and Files, three rounds each, for comparison.
2. riverX20 from RAM: release, modules, no charger driver, charging off, services, sound card, speaker limits, kernel log.
3. The battery percentage: the kernel's own driver follows the voltage, and what the system shows is at most 7 points from it.
4. Scrolling again. No graphics hang, no new kernel warning.
5. The way back: riverX18 runs, charging off, no failed service.

The 3 seconds cannot be proven on the phone, because the service that sets them runs there too. They are read from the compiled file (`msm_gpu.o`).

Not checked by it: the two adapter drivers, calls, cameras, sleep, a whole day.

Approval: approved by Alexander on 2026-12-31 ("x20 would be a great improvement with all those changes"): the build and one start from RAM, after the battery reading. Installing it is not part of this.

## Outcome of the start on 2026-12-31

Partly passed. riverX20 started from RAM at the first try and ran for about a minute and a half.

| Check | Result |
| --- | --- |
| Release, modules, no charger driver, charge enable 00, services, sound card, speaker limits 817 and 8 | passed |
| Kernel log | no serious line, no graphics hang |
| Battery percentage | the kernel's own driver follows the voltage; shown 82 % half a minute after the start, by the voltage 78 (up to 7 allowed) |
| Scrolling | **not measured**: the lock screen did not open for the test. So nothing is known about speed |
| The way back | riverX18 did not come by itself, see below |

**The way back led to Nura's own kernel, and riverX20 was not the reason.** The boot menu on the phone had been written anew the evening before, with Nura's entry only, when `openocd` was installed: a package with files in
`/usr/lib/udev` triggers mkinitfs, and that rewrites `extlinux.conf`. The phone had not been restarted since. Nura's kernel has no battery gauge, so the low-battery switch-off would not have worked on it.
The menu was put back from the copy on the phone, with `qcom_qg` in the block list as before; riverX18's three files had the approved sums. After one restart riverX18 ran with its battery driver, the switch-off, charging and WhatsApp, no failed service.

## A second start, with a finger on the screen

The first start could not measure the scrolling, and the comparison before it had used whichever page of Settings was open last. Now the measurement uses the Apps list, which is long and always the same: 24 to 26 pictures a second on riverX18, three rounds.
`run.sh touch` does everything `run` does, and before the way home the phone stays on riverX20 for a person to scroll, at most 10 minutes. The image is the same; the scripts changed, so the list of sums has a new sum:

| File | SHA-256 |
| --- | --- |
| `SHA256SUMS` for the second start | `9247e3b909f5da7bd3733bfe0746d5658b1bab28372032d645d78b101ae5eaf9` |

Approved by Alexander on 2026-12-31 ("I may do touch stuff in x20 if you find it useful, just make the windows thing"): this second start from RAM. Installing it is not part of this either.

The second start passed on 2026-12-31: about 25 pictures a second in the Apps list (24.7, 25.5, 25.3), the same as on riverX18, no graphics hang.

A third start was stopped by hand before riverX20 came up; River stayed on riverX18.

**Result: riverX20 starts and runs, and it does not scroll faster than riverX18.** A comparison by finger was begun and dropped: the measurement answers the question, and the changes in it cannot be felt while a single app draws. The 3 second wait is on riverX18 too,
and the order of graphics jobs matters only when several programs draw at once, which was not measured. What riverX20 is good for: the battery driver and the wait are in the kernel itself, and it has the drivers for CH340 and PL2303 adapters, not tried yet. riverX18 stays installed.
