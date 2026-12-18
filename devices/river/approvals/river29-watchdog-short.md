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
as in the [v4 retry](../next-session.md), which observed one bark 129.372 s after a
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
