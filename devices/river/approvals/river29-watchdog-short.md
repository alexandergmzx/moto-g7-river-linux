# River watchdog short-bark timing (charging disabled)

Alexander approved this test on 2026-12-17 with "Approve: tonight, now", answering a
question that described the short-bark test with charging disabled, the write of `0x1653`
bits 3:2 and its restore to `0x8f`, one unplug and re-plug on a cue, and about 35 seconds of
observation. The run moved to the next day at his choice. On the same day he approved the
plan that adds the recovery module and one retry within the same limits (below).

## Verified build

RAM boot only; nothing is written to storage. Release
`7.1.3-river29-charger-disabled-g8437cb0261ec-dirty`.

| File | SHA-256 |
| --- | --- |
| `build/river-charger/ramboot-handoff-baseline/ramboot-7.1.3-river29-charger-disabled-g8437cb0261ec-dirty.img` | `2bddb1f99338cb884f34e828def732fd8a0b540c3ce60aef59c4059b4b567226` |
| `build/river-charger/watchdog-module-short/river_pmi632_watchdog.ko` | `a9d586561f02994acc68cf1aee4978d2b4f0200b4404909db572bca4f7316e20` |
| `build/river-charger/watchdog-module-restore/river_pmi632_wdog_restore.ko` | `b5486ed57ec2776662755a0886b61bb745e4d13dfa3563bc3858462bbec312a0` |
| `build/overnight/watchdog-module-restore/river_pmi632_wdog_restore.ko` (touch-gauge image) | `3b603b975ecfbbb61f2f131dfe0d03d1ccae8f534adde7521147d0de62bda20d` |

Sources: [diagnostic](../../../tests/river-charger/watchdog/river_pmi632_watchdog.c) and
[recovery module](../../../tests/river-charger/watchdog-restore/river_pmi632_wdog_restore.c),
each with a host test that passes.

## What is new against the v4 run

The `short_bark` parameter adds one masked write, `0x1653` bits 3:2 to `00` (`0x8f` to
`0x83`), before arming, with readback, and its restore to `0x8f` with readback after
disarming. The window after the reconnect is 35 seconds instead of 150. Everything else is
as in the [v4 retry](#earlier-runs-2026-12-14-and-2026-12-15), which observed one bark 129.372 s after a
reconnect with the 128 s setting.

## Writes, complete

1. By the kernel's interrupt chip, as in v3 and v4: `0x1611` to `0x1613` (same values),
   `0x1614`, `0x1616`, `0x1615` bit 1, and the PMIC arbiter's access gate for that
   peripheral, which stays enabled until reboot.
2. `0x1653` bits 3:2 (new).
3. `0x1651` bits 6 and 1, as in v1 to v4.

The module restores and reads back `0x1651`, `0x1653` and `0x1615` bit 1 on bark, timeout,
read error and signal. Nothing is restored after a failed restore write, an oops, a hang or
a reset. Never written: charge enable `0x1042`, charge limits, the watchdog pet. The module
aborts if charge enable ever reads set.

## Procedure

1. Verify the backup checksums, both image and module checksums and the battery
   (`scripts/river-battery-check.sh write`). RAM-boot the image hands-free through lk2nd.
2. Identity: release string, charger node `disabled` in the device tree, the
   `qcom_smbx` blacklist on the command line and the module absent. The supervised-trial
   images carry the same release string with the charger node enabled.
3. Over Wi-Fi: stage both modules with a hash compare on the phone. Register snapshot with
   `scripts/river-charger-baseline.sh`. Required: `1042 00`, `1310` bit 4 set, `1611 ff`,
   `1612 ff`, `1613 dc`, `1615 00`, `1618 00`, `1651 00`, `1653 8f`, current about 0.
4. Read-only load of the diagnostic, expected line
   `river watchdog baseline: charge=00 usb=10 realtime=08 latched=00 control=00 config=8f`,
   then unload. No-write load of the recovery module, then unload.
5. With Alexander seated at the phone: `scripts/river-battery-check.sh round`, then
   `insmod river_pmi632_watchdog.ko observe=1 short_bark=1` over Wi-Fi. After a 25 s hold
   the PC cues one USB unplug and re-plug (3 s out).
6. Collect the kernel lines, unload, snapshot again, reboot to river29 and read
   `1042`, `1615`, `1651`, `1653` there.

## Pass, other outcomes and stop

- Pass: one bark interrupt 14 to 19 s after the PMIC saw USB return; lines
  `restored control=00`, `restored timeout config=8f` and `bark IRQ masked, count=1`;
  registers after equal before; river29 reads `1651 00`, `1653 8f`, `1615 00`, `1042 00`.
- Recorded as found: a bark at another time; a bark before the cable cycle (timer running
  from arming); no bark within 35 s (inconclusive; a bite could then follow about 24 s
  after plug-in, effect unknown, though v2 stayed armed 148 s without a reset).
- Stop: any `could not verify` line, charge enable set, a reset, or registers not
  restored. After a stop there is no unattended charge in Motorola's fastboot until the
  registers are understood.
- Battery: `write` before the reboot, `round` (V_est at least 3.70 V) before the observe
  load. USB is out for about 3 seconds.

A bark establishes timing only. It does not show a hardware charge cutoff.

## Way back

Any restart boots river29. If the registers are found changed after a reset, RAM-boot the
charger-disabled (or touch-gauge) image and load the recovery module with `apply=1`; it
clears `0x1651` bits 6 and 1, sets `0x1653` bits 3:2, clears `0x1615` bit 1 through `0x1616`,
verifies each and refuses if charge enable is set. The way to that image leads through
Motorola's fastboot with the changed registers still set, an accepted and stated risk.

## Outcome

2026-12-18, Alexander at the phone. Preflight passed (backup verified, identity, all
registers as required, the read-only load printed the expected baseline line, the recovery
module loaded once in no-write mode and found nothing to restore).

The observe load selected `config=83` and armed the timer with USB present. The bark
interrupt fired **16.40 s after arming** (`reconnected=0`, irq count 1), before the cable cue
was due, so no cable cycle took place. This records two facts: the timer runs from arming
when USB is already present, and timeout bits 3:2 = `00` give a bark after about 16 s (the
128 s code gave 129.4 s after a reconnect in the v4 retry; both are about 1 to 2 % slow).

Restore: `restored control=00`, `restored timeout config=8f`, `bark IRQ masked, count=1`;
postflight registers equal preflight; charge enable `00` throughout. After the reboot river29
read `1042 00`, `1615 00`, `1651 00`, `1653 8f`. The recovery module was not needed.
Hardware bite and charge cutoff remain unverified.

## Earlier runs, 2026-12-14 and 2026-12-15

Moved here from the session notes on 2026-12-19. These runs led to the short-bark test. Charge
enable stayed clear in all of them; Alexander approved each observing run, was at the phone and
moved the cable. Raw lines: [2026-12-14](../logs/2026-12-14-river29-watchdog.txt),
[2026-12-15](../logs/2026-12-15-river29-watchdog-and-pulses.txt).

### The charger-disabled image

Worktree `build/river-charger/linux`, branch `river29-charger-disabled`: river29 with the charger
driver merged, its device-tree node disabled, and the module left out of the image.

1. The first image (`3266567ff463dfe55018f3cd9cd941351ab7bf21573258c24cc099b273b227bf`, in
   `build/river-charger/ramboot`) reached SSH, but the installed root had no matching modules: no
   touch, sound or gauge, and nftables, zram swap and tqftpserv failed. Mounting the modules from
   `/tmp` after SSH brought back touch, gauge and services, but not the sound card: a SLIMbus QMI
   timeout, and the codec's SLIMbus address never came.
2. A follow-up image copied the extra modules to a tmpfs at the root handoff. The sound card and
   touch input appeared; the gauge read 4.010 V once the full module set was mounted.
3. The image used since then (`2bddb1f9…`, the one above) also carries the gauge's SDAM supplier and
   the modem memory services: sound, touch input, 3.995 V, zero failed units. Playback and touch
   by finger were not tested on it.

### Observers v1 to v4

River hands the chip over with control `0x1651` = `00` and timeout `0x1653` = `8f` (128 s bark).
Until the short-bark test only `0x1651` bits 6 and 1 were written, then restored and read back.

| Run | Module SHA-256 | What was new | Result |
| --- | --- | --- | --- |
| v1, 12-14 | `800cbf18dcfbb661f0e6a5cee34c2b4d4d95c6a5e2bcf5d5d253c6befa41ec05` | first arming, one cable cycle | control read `42`; no bark before the timeout |
| v2, 12-14 | `e54cb6b000ce06f1fb3ba84797d96325575595ee1df38a39c28e2da06433a5a8` | requires USB at the start, logs USB changes, reads live and latched status, 180 s window | USB gone at 67.263 s, back at 70.623 s, no bark by 219.128 s: a missed plug-in is ruled out |
| v3, 12-14 | `334e9125b8e4f32db2824aae22269814292c89a0eaf40679671b21f67e80f52c` | bark interrupt routed and counted | back at 111.757 s, window over at 220.420 s: 108.663 s, shorter than 128 s; interrupt count 0 |
| v4, 12-15 | `ab531f9e18a5d7ec77d1523bc12d03d5069026811622f94286da53eefe5b1d70` | up to 120 s for the cable cycle, then 150 s from the reconnect | first attempt: no cable cycle seen. Retry: **one bark, 129.372 s after the reconnect**, live and latched status both 0 at that sample |

- **Why polling probably saw nothing in v2:** the daily kernel leaves the block's interrupt enable byte
  `0x1615` at `00`, and the observer had not requested the interrupt (the byte was not sampled during
  the run). Both later barks were counted by the routed interrupt while polling read 0. For v1 the cable
  times are not in the log, so its window may also have been too short.
- Routing it adds writes by the kernel's interrupt chip (list above, item 1).
- After every run: `0x1651` = `00`, `0x1653` = `8f`, `0x1042` = `00`, 0 mA.
- The register meanings and the sources are in the
  [register notes](../../../docs/research/river-charger-registers-2026-12-18.md). Two sources that are
  only named here: a [Qualcomm revision](https://android.googlesource.com/kernel/msm/+/1a4b384857a9b5ec3dceebc060096f7cf88f82ec/drivers/power/supply/qcom/qpnp-smb5.c)
  that clears the bite's charge stop, and the [direct timer enable](https://android.googlesource.com/kernel/msm/+/1ddf2bd61a91685f279eae990ede23cfd74a03ff%5E2..1ddf2bd61a91685f279eae990ede23cfd74a03ff/)
  of the SMB1355, another charger chip, which says nothing certain about River.

Modules: `build/river-charger/watchdog-module/` and `-v2`, `-v3`, `-v4`; traces
`build/river-charger/watchdog-*.txt`. Read-only register reader:
[`river-charger-baseline.sh`](../../../scripts/river-charger-baseline.sh).
