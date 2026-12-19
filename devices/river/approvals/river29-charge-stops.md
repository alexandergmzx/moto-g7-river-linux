# River: temperature, voltage and cable stops while charging

Approval: pending
Rehearsal: pending
Outcome: pending

This is step 4 of charging under Linux. Prepared on the PC on 2026-12-19; nothing here has run on the
phone. Design: [steps 4 and 5](../../../docs/research/river-charger-steps-4-5-design.md). "Charge enable" is
register `0x1042` of the charger chip: 00 off, 01 on. "Driver" is the charger module in the kernel, "loop" is
the script on the phone that watches a pulse.

## Purpose

Do the software stops for voltage, temperature and cable loss end a real charge, with the right reason, in
time, and with all registers put back? The limits are lowered for this, so that no heat and no overcharge is needed.

## The scripts refuse the pulses until

1. this record has one `Approval:` line and it starts with `Approval: approved`;
2. the records of [step 1](river29-watchdog-bite.md) and [step 3](river29-charge-reset.md) each have one `Outcome:`
   line and it starts with `Outcome: passed`;
3. the record of [step 2](river29-watchdog-cutoff.md) has one `Outcome:` line and it starts with `Outcome: passed` or
   `Outcome: NO CUTOFF`. This step needs the answer of step 2, not a cutoff;
4. this record names the checksums of the image, the module and the phone script in use;
5. no stop from step 3 or from this step is open, and the runs before the chosen one passed with the same module.

`build/river-charge4/charge-stops.sh gate` checks this without contacting the phone. No option skips it. The phone
script arms the driver only with a pass that the PC writes after the check, valid once, for one run and one boot.
One approval covers the seven runs and their repeats with these files.

## Build

RAM boot only; no partition is written by the test. Release
`7.1.3-river29-charger-disabled-g8437cb0261ec-dirty`, shared by several images: identify by checksum.

| File | SHA-256 |
| --- | --- |
| `build/river-charger/supervised-trial/ramboot-panic/ramboot-7.1.3-river29-charger-disabled-g8437cb0261ec-dirty.img` | `059680a6205ab73ace926abffa7b59ab928a9b4e3c8e374407a3b6bfcd3426df` |
| `build/river-charge4/module/qcom_smbx.ko` | `1eb8686b10d856782fcf651a575e02aafd0a641b92cdf1227d1ac3a7ee79171b` |
| `tests/river-charger/charge-stops/river-charge-stops-phone.sh` | `09e2c860507c6a85a7c4293427db7975e4c88f979e279272560e904b60fa97f1` |

- The image is the one of the [2026-12-15 pulses](river29-charging-pulses.md) and of steps 2 and 3.
- The module is the charger driver of commit `f2fc5248913d` plus one local commit, `b04ae7a7b2d2`, on branch `river-charge4`. Built alone
  (`build/river-charge4/build-module.sh`) with the image's kernel output mounted read-only. The same way of building
  gives, for the unchanged source, the same machine code as the module `1d93c9d1…` of 2026-12-17.
- This driver source has never run on the phone: the 2026-12-15 pulses used an older module. Run 0 is there for that.
- Sources: [phone script](../../../tests/river-charger/charge-stops/river-charge-stops-phone.sh),
  [verdicts](../../../tests/river-charger/charge-stops/analyse_stops.py).

## What is new in the driver

Two load parameters, fixed after loading, 0 = off: `river_test_vbat_max_uv` and `river_test_temp_max_decic`.

- They count only while charging is already on. The check before a start uses the built-in limits.
- The lower of the two values holds. A typing error can stop a charge earlier, never allow more.
- The built-in limits stay: 4.25 V, 3.00 V, 45 °C, 10 °C. Nothing else in the driver changed.

## The seven runs

| Run | Lowered limit | Expected |
| --- | --- | --- |
| 0 Control | none | current flows; the loop switches off after about 8 s |
| 1 Loop, voltage | start + 50 mV | the loop switches off within 3.5 s |
| 2 Loop, temperature | start - 1.0 °C | the same |
| 3 Loop, rise | allowed rise -1.0 °C | the same, with the rise message |
| 4 Cable pull | none | the driver switches off within 6.5 s of the pull; 30 s with the cable back, and nothing charges |
| 5 Driver, voltage | start + 50 mV | the driver stops for good about 5 s after the start and names value and limit |
| 6 Driver, temperature | start - 1.0 °C | the same, for the temperature |

- Every run loads the module afresh and removes it afterwards; the design had runs 0 to 4 in one load. So each run has its own
  pass, its own register comparison, and no armed driver waits between the runs.
- "Start" is read again before each run, at least 1 min after the pulse before.
- Only run 4 confirms more than once, every 5 s. It reads the driver's state first and never confirms after a stop.
- In run 4 the loop ignores the discharge current while the cable is out.

## Writes, complete

| When | Register | Value |
| --- | --- | --- |
| load | the driver's init list: `0x1362`, `0x1366`, `0x1342`, `0x1365`, `0x1651`, `0x1380` (selected bits), source detection `0x1341` | as on 2026-12-15 |
| load | `0x1070`, `0x1061`, `0x1370` | `3c`, `14`, `0a`: 4.20 V, 1 A, 500 mA, the values they already hold |
| load | interrupt settings `0x12xx`, `0x13xx`, `0x16xx`, by the kernel | on |
| confirmation | `0x1042` | `01` |
| every stop | `0x1042` | `00`, read back |
| unload | the same registers | as found at the load |
| cable pull and return (run 4) | `0x1544`, `0x1546`, `0x1552`, by the kernel's Type-C port driver, not by the charger | looks for a partner again |

`0x1651` bit 7 stays 0 and the chip's timer stays off. The chip's own limits, `0x1090` to `0x10a3`, are never
written: the trace records every register write on that chip, single and bulk, and the verdict fails on one.

## Limits

- Start only with: battery 3.80 V to below 4.10 V, current within 50 mA of zero, 15 to 35 °C, USB in, charge enable 00, limits
  exactly as above, V_est (V + I × 0.25 ohm) at least 3.80 V. Two register snapshots a minute apart pass the 2026-12-15 check first.
- The loop stops at once on: above 4.23 V, below 3.40 V, outside 15 to 40 °C, 8 °C above the start, current outside -150 to
  +700 mA, input limit above 500 mA, or a failed read.
- The driver stops by itself 20 s after the last confirmation, at its own limits every 5 s, and at the unload.
- In run 4 the loop writes 0 itself if charge enable is still on 8 s after the pull. That is a `FAILED`.
- Run 4 charges for at most 40 s, the others for about 11 s; with a dead loop the driver's 20 s hold.
- USB power from the PC port only, no wall charger.
- **Cable out also without a cue** if the PC window closes, or the PC stops, during a pulse.
- A fully hung kernel runs no software stop. Then only the cable helps, or the chip's timer if a later driver uses it.

## Procedure

The PC does everything except the cable.

1. Rehearsal, no hands, may run before the approval: `build/river-charge4/charge-stops.sh rehearse`. It boots the image, runs the
   preflight, loads the module **without** `river_arm` (the driver then touches no register), checks samples, trace and log, and returns to river29.
2. `boot`, then `preflight`. No hands.
3. `go 0 1 2 3 4 5 6 seated`, about 15 min **(estimate)**. A person sits at the phone with a hand on the cable plug.
   - In run 4 the PC says "Unplug the cable now" and later "Plug it back in". Nothing else is needed.
   - Two sittings are possible: `go 0 1 2 3 4 seated`, and later, after a new `boot` and `preflight`, `go 5 6 seated`.
   - The first run that does not pass ends the sitting.
4. `home`: ordinary restart into river29, registers read there.
5. At the next top-up in Motorola's fastboot: confirm charging by a rise in resting voltage.

## Results and what they mean

| Verdict | Meaning | Next |
| --- | --- | --- |
| `PASSED, run N` | one switch-on and one switch-off in the trace, the right reason, in time, current gone, registers as before | the next run |
| `INCONCLUSIVE` | the limit was not crossed, no current was seen, or the cable pull was not seen | one repeat. Do not lower the limit further |
| `ABORTED` | refused before the start, another reason stopped it, or a read failed | find the cause first |
| `FAILED` | too late, no stop, charging again, a wrong write, or a register differs | the day ends. No charging until it is understood. The script keeps the pulses closed, also after good readings, until somebody has written the cause here and deleted `build/river-charge4/charge-stops/failed` |
| `NO RESULT` | samples, trace, log or registers are incomplete | read the registers with `read`, then find the cause |

`Outcome: passed` needs all seven runs passed with the module named above, good registers on river29, and a confirmed
charge start in Motorola's fastboot.

**A pass does not show:** that the thermistor follows real cell heat, that 45 °C or 4.25 V would be measured correctly, the
too-cold stop on the phone (host test only), any protection by the chip itself, or anything while the kernel hangs.

## Tested on the PC

| Test | What it covers |
| --- | --- |
| `tests/river-charger/charge-stops/test_limits.py` | the driver's own check, compiled from its source: both sides of every limit, negative and extreme values, every failed read, the test limits, whole sessions. 17 deliberately broken comparisons are all noticed |
| `tests/river-charger/test_disable.py` with the new source | the older stop, latch and restore test still passes |
| `tests/river-charger/charge-stops/test_phone.py` | the phone script in dash and BusyBox ash and the verdicts, against a made-up phone: 32 runs with and without faults, 21 changed evidence files |
| `tests/river-charger/charge-stops/test_pc.py` | the PC script with the real phone script: refusals without contact, whole sittings, cable cues, silence, restart, stuck charge enable, ended PC script |

Not tested: whether the module loads on the phone, whether the trace events work there, real timing, and the made-up phone's
driver is a stand-in (its messages are compared with the source).

## Open points for the owner

1. One sitting of about 15 min, or runs 0 to 4 and 5 to 6 in two?
2. Is the too-cold stop accepted from the host test, or shown here with one more load? It would need a third parameter.
3. The chip's own over-voltage and hard temperature bits cannot be shown by this step. May step 7 begin with them marked "never seen"?
4. If step 3 ends as `LEFT ON`, this step stays closed. Should a known `LEFT ON` be enough to go on, with "cable out first" after every crash?
5. If step 2 ends as `NO CUTOFF`, this step would accept it, but step 3 as built refuses to run without `passed` in step 2, so
   this step stays closed too. The decision on step 3 (open in its own record) has to come first.
6. Is run 4 with up to 40 s of charging acceptable, longer than the 20 s of the other pulses?

## Way back

Any restart boots river29, which has no charger driver. Expected there: `1042 00`, `1615 00`, `1651 00`, `1653 8f`, and all
settings as before the boot.

If charge enable stays on: **cable out, and no charging, also not in Motorola's fastboot.** Then, with someone present, the
recovery of step 3 on the trial image: `CONFIRM=yes build/river-charger/charge-reset.sh recover`. It only writes
`0x1042` = `00`. Then `charge-stops.sh home`; good values there clear the stop, but not a `FAILED` verdict.

A changed setting is not put back by this. The line `a stop will restore: river_baseline=…` in the run's `kernel.txt` holds the
values from before the load. Keep the cable out and decide from the readings.
