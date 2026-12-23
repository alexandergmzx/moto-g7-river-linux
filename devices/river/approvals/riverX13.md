# River X13: riverX12 with the PMI632 charger driver

Approval: approved by the plan of 2026-12-21 for runs 1 and 2 (no hands), and for run 3 with the owner at the phone (done 2026-12-23)

Draft, built on 2026-12-21. Release `7.1.3-riverX13-g5d3b9cbe9efd`: the daily kernel [riverX12](riverX12.md) plus the
PMI632 charger series of `river-charge5`, for a supervised charging trial. Runs from RAM only; the kernel is
not installed, and any restart boots riverX12 again.

## Build

Branch `river-testX13` in `src/linux-msm8953`, worktree `build/riverX13/linux`:

| Commit | What |
| --- | --- |
| `91c551eeacd7` | riverX12, the base |
| `2ff4c3e7d694` | merge of `river-charge5` (`6708a349716d`), its commits after `8437cb0261ec` |
| `d87a41269a27` | charger node on, 300 mA charge current |
| `5d3b9cbe9efd` | no USB input ADC reads on PMI632 |

Built with `build/riverX13/build.sh` (output `build/riverX13/out3/`): riverX12's recorded build options
(`build/riverX12/build.sh`) plus `-m CHARGER_QCOM_SMB2`, `--blacklist radio_wcnss_fm,qcom_smbx` and
`--cmdline-extra "qcom_qg.follow_current=1 oops=panic"`. The image's command line ends in
`oops=panic panic=10 modprobe.blacklist=qcom_stats,radio_wcnss_fm,qcom_smbx` (`panic=10` added by
`scripts/river-ramboot-image.sh`), so `panic_on_oops` is 1 without a configuration change. `qcom_smbx` is
not in the image's initramfs and is blacklisted: it loads only by name.

| File under `build/riverX13/` | SHA-256 |
| --- | --- |
| `out3/img/ramboot-7.1.3-riverX13-g5d3b9cbe9efd.img`, RAM boot image | `f9201d42ac116aa292035ddfa2bc697e3c4535d4c6e21412f9722c9f66d6c2d2` |
| `out3/modules-7.1.3-riverX13-g5d3b9cbe9efd.tar`, all modules | `3d048ba2e045e4ad85676a15b1109b37e115514ac2e7ac683987ad8ce0f6ebb2` |
| `out3/modstage/lib/modules/7.1.3-riverX13-g5d3b9cbe9efd/kernel/drivers/power/supply/qcom_smbx.ko` | `01fa902b1fb8af20fc9d622665a02749c649c5790d9ca1bf65824871ae51dde8` |
| `out3/build/arch/arm64/boot/dts/qcom/sdm632-motorola-river.dtb` | `7691d07d98bbbf3975d559c61e113c5502c940a2f50b0a365c3dc7ca628ea360` |

All sums are also in `build/riverX13/SHA256SUMS`. Patches: `src/patches/river-testX13/`, the 17 commits of
the series as `git format-patch 91c551eeacd7..river-testX13` writes them. Patch 0010 does not apply on
riverX12 by itself (the device tree file changed on both sides); `merge-2ff4c3e7d694-against-riverX12.diff`
followed by 0016 and 0017 rebuilds the branch's tree exactly from `91c551eeacd7` (checked).

## New against riverX12

- `drivers/power/supply/qcom_smbx.c` and the core's registration callback, as in `6708a349716d`:
  the PMI632 entry, armed only by `river_arm=1` (without it the probe returns before any register access),
  the 20 s confirmation dead-man (`river_confirm_s`), the safety stops, save and restore of the charger
  registers, and the PMIC watchdog dead-man (`river_hw_deadman`, off by default; the chip's cutoff itself is
  [proven](river29-watchdog-cutoff.md#runs-of-2026-12-23), this driver's use of it is not).
- One change to that driver, for the PMI632 entry only: the charger supply offers no `current_now` and no
  `voltage_now`, and the USB input ADC channels are never converted (the read helper returns "no data"
  first). Why: a read-only test on 2026-12-21 found that a conversion of the USB input voltage channel can
  drop the charger input for 107 to 129 ms (38 of 2389 reads at 4 Hz; no dropout in 10 minutes without
  reads); the current channel is treated as suspect too. Without the properties, the uevent that every
  `power_supply_changed()` sends (plug, input-limit change, overvoltage, watchdog bark, status work) no
  longer converts them. The hw-deadman host test (`tests/river-charger/hw-deadman/`) passes unchanged
  against `f2fc5248913d` and `6708a349716d`; its stub does not exercise uevents, so it does not cover this
  change.
- `pmi632.dtsi`: the charger node at `0x1000`, with the USB input current and voltage ADC channels.
- `sdm632-motorola-river.dts`: charger node `okay`, battery float 4.20 V (`constant-charge-voltage-max-microvolt`),
  charge current 300 mA. Battery design capacity and OCV tables equal riverX12's (checked with `fdtget`);
  otherwise the decompiled device tree differs from riverX12's only by the charger node and renumbered phandles.
- Unchanged from riverX12: `qcom_qg.c`, `himax_hx83112b.c` (byte-identical), the touch-follows-panel node.
- Configuration: differs from riverX12's (`artifacts/river/riverX12/config-7.1.3-riverX12-g91c551eeacd7`)
  in `CONFIG_LOCALVERSION` and `CONFIG_CHARGER_QCOM_SMB2=m` only. Build warnings: the same three as riverX12.

The merge had no conflict; its device tree equals the resolution reviewed earlier for `riverX12-charge`.

## Runs

1. **Control boot from RAM, `qcom_smbx` not loaded.** Gauge, touch, sound and the list of failed units,
   compared with riverX12. Pass: no difference but the release name.
2. **`insmod qcom_smbx.ko` without `river_arm`.** It must write nothing: the charger registers read before
   and after are equal, and the log shows "not armed (river_arm=1 not given); charger not touched". Unload
   after.
3. **Later, with the owner at the desk:** a supervised long charge at 300 mA, in slices of at most 45 minutes,
   each held by the driver's 20 s confirmation dead-man. The procedure and phone script get their own
   section here before the run.

## Limits and stops

- Float 4.20 V, charge current 300 mA, input limit 500 mA (as the driver sets it).
- Stop at a battery voltage below 3.40 V or at 4.20 V, a battery temperature outside 15 to 40 C, or any failed
  read. The driver's own trips are wider (3.00 V to float + 50 mV, 10 to 45 C); the tighter stops belong to
  the phone script.
- The battery rule of the [README](README.md#battery-rule-since-2026-12-12) applies to runs 1 and 2.

## Way back

Any restart boots riverX12 from storage. The kernel runs from RAM; `qcom_smbx.ko` for run 2 is loaded from
`/tmp`.

Modules for runs 1 and 2: the image packed by `build/riverX13/pack-acceptance.sh` (as for riverX12), whose
early initramfs copies 182 modules into a tmpfs over `/usr/lib/modules`, so nothing is written to the phone:
`out3/accept/ramboot-7.1.3-riverX13-g5d3b9cbe9efd.img`, SHA-256
`edcefb8e736d90a0213658b5c21c124288707bad603c91481dd31261a6ce4252` (module list sums `56ecbe25…` in
`out3/accept/SHA256SUMS`). `qcom_smbx.ko` is not in it; run 2 copies it to `/tmp`.

## Outcome

**2026-12-21, runs 1 and 2: passed** (`build/riverX13/run12.sh run`; files in `build/riverX13/runs/`, git-ignored).

- Run 1: riverX13 came up from RAM; system `running`, no failed unit, touch bound, sound card present, Wi-Fi up,
  gauge reading (3.880 V, 0 mA, 26.7-27.0 C) and `follow_current` Y, as on riverX12 just before. Differences: the
  release, the charger node (`okay`), and 105 modules loaded against 142 (the RAM pack leaves the cameras out,
  as riverX12's acceptance image did).
- Run 2: `insmod qcom_smbx.ko` without `river_arm` returned 0 and logged "not armed (river_arm=1 not given); charger
  not touched"; every charger setting read the same before the load and after the unload, `1042` 00, `1362` 0c,
  `1380` c8.
- Back on riverX12 by a restart; the same checks passed there.

## Run 3: the first long charge (prepared 2026-12-21)

Tools (git-ignored): `build/riverX13/charge.sh` (PC, SHA-256 `b9f2db0569aead6a45a173cd255dc72c81ba7e97775f8a6259870de2eac0ed75`) and
`build/riverX13/charge-phone.sh` (phone, `161a2f983bd1009a09b768e143e6873fdc9267a914116db18a824930be6a658d`).

1. `charge.sh prepare` (no hands): refuses unless the phone is on riverX12 with no charger module loaded and the
   battery passes the write rule; RAM-boots riverX13, stages the driver, the loop and the register reader with
   hash compare, waits 4 minutes idle, reads the registers (charge enable must be 00) and runs a 20 s dry slice.
2. Alexander at the desk, cable in reach, not holding it: `charge.sh go`. It arms the driver
   (`river_arm=1`; `river_hw_deadman=1` only with `HW_DEADMAN=1`, after a `CUTOFF SEEN` in the cutoff record),
   then three slices of 180, 600 and up to 2700 s. Each slice is a unit of its own with a sleep blocker; the loop
   confirms to the driver every 5 s only while every limit holds:
   battery 3.40-4.20 V, at most 450 mA in, at most 150 mA out after 10 s, 15-40 C and at most +8 C over the
   start, cable in (`0x1310` bit 4), charge enable 01 while confirmed, more than 100 mA in after 30 s, every
   reading a number. It never reads the USB input ADC. A slice ends with 0 to the driver and charge enable
   read back as 00.
3. Alarm (3 chimes, "pull the cable out"): no sample for 20 s, a slice that does not end in time, `COULD NOT VERIFY`,
   or charge enable not 00 after a slice. Then nothing restarts the phone and the cable stays out.
4. `charge.sh back` (also the end of `go`): unload, settings against the preflight, restart into riverX12, charge
   enable 00 there. No restart while the driver is loaded.

Covered by the driver underneath: the 20 s confirmation dead-man with a 5 s backstop, its own trips, and stops on
suspend, restart, panic and oops. Not covered without someone at the desk: a hung kernel (the chip's timer
with this driver's setting is untested), hence the cable in reach.

Rehearsals without charging (`charge.sh rehearse`: prepare, one 60 s dry slice through the same unit, log streams
and alarms, then back): the first one passed every step but the last register read on riverX12 (the reader was
gone after the restart); after that fix and the review's below, the second **passed** on 2026-12-21.
An independent review of both scripts found no path where charging goes on without the loop's checks, and eight
defects, all fixed before the second rehearsal: the register read after a slice refused while the driver was
loaded; a `COULD NOT VERIFY` in the same poll as the slice end counted as a normal stop; non-numeric readings
passed the limits; a second stop signal could skip the final charging-off check; refusals and failed loads were
reported wrongly; a dead link could make the PC wait; and the restart into riverX13 did not check for a loaded
charger module. Not exercised before the sitting: the armed load, the confirmations, the 01 and the
charge-current checks, and the unload with the driver loaded.

## Outcome of run 3 (2026-12-23)

**Passed: the first long charge under Linux, 58 minutes in three slices, no stop and no alarm.** Rehearsed again the
same day, then run after the [cutoff](river29-watchdog-cutoff.md#runs-of-2026-12-23) had passed, so with
`HW_DEADMAN=1`. Alexander was at the phone.

| Slice | Battery while charging | Charge in | Highest temperature | Charge enable after |
| --- | --- | --- | --- | --- |
| 180 s | 3.895 to 3.924 V | 14.5 mAh | 27.0 C | 00 |
| 600 s | 3.921 to 3.938 V | 48.3 mAh | 27.2 C | 00 |
| 2700 s | 3.935 to 3.983 V | 218.7 mAh | 27.6 C | 00 |

- Battery at rest: 3.814 V before, 3.889 V about two minutes after the restart into riverX12 (not fully settled).
- About 281 mAh went in, summed from the 5 s samples; the current was about 292 mA throughout.
- The gauge counted 41 % to 50 %, which fits 281 mAh. After the restart it read 57 % from the voltage. The same
  mismatch between counted charge and voltage as in the earlier [discharge](riverX12-daily.md#trial-period); open.
- Five single samples in the long slice read less current (145, 225, 278, 271 and 276 mA) with a small voltage dip,
  and the next sample was normal. The status registers did not change. Cause open.
- After the unload every setting read as in the preflight; on riverX12 charge enable was 00, no failed unit.

Not shown by this run: termination at 4.20 V, the 80 % stop, the driver's safety stops on a real fault, the
chip's timer acting under this driver, and unplugging during a charge.
