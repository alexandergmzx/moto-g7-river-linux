# River: temperature, voltage and cable stops while charging

Approval: approved 2026-12-23 by Alexander: runs 0, 4, 5 and 6 in one sitting, only if step 3 passes, 300 mA, with him at the phone; runs 1 to 3 are left out
Rehearsal: passed 2026-12-23 without charging (REHEARSAL OK: loaded without arm, log and trace arrive, the charger not touched, settings equal before and after, back on riverX12 with charge enable 00)
Outcome: passed 2026-12-23: runs 0, 4, 5 and 6, registers as before, and Motorola's fastboot charged afterwards

This is step 4 of charging under Linux. Prepared on the PC on 2026-12-19, changed on 2026-12-23 to the kernel and driver
that did the [first long charge](riverX13.md#outcome-of-run-3-2026-12-23). Run on the phone on 2026-12-23.
Design: [steps 4 and 5](../../../docs/research/river-charger-steps-4-5-design.md). "Charge enable" is
register `0x1042` of the charger chip: 00 off, 01 on. "Driver" is the charger module in the kernel, "loop" is
the script on the phone that watches a pulse.

## Outcome of 2026-12-23

One sitting, `go 0 4 5 6 seated`, with the module and image named below. Every run reached 291 mA and ended with all registers as before.

| Run | Limit in force | What stopped it | When |
| --- | --- | --- | --- |
| 0 Control | none lowered | the loop, by hand | 7.3 s after the start |
| 4 Cable pull | none lowered | the driver: no USB input | 2.8 s after the pull; nothing charged after the cable came back |
| 5 Driver, voltage | 3.879 V | the driver: battery at 3.906 V | 5.0 s after the start, stays off until the module is reloaded |
| 6 Driver, temperature | 27.4 °C | the driver: battery at 28.4 °C | 5.2 s after the start, stays off until the module is reloaded |

- Runs 1 to 3 (this kit's loop) were left out, as approved.
- The first preparation stopped before any charging: the Wi-Fi link stalled during the copy of the module, less than
  30 s after the boot. The preflight was repeated on the same boot and passed. Better for the next kit: wait for the 90 s of
  uptime before the copy, not after it.
- Back on riverX12: `1042` 00, `1006` 47, `1615` 00, `1651` 00, `1653` 8f, settings as before.
- Motorola's fastboot still charges: 45 min took the battery from 3.829 V to 3.891 V at rest.

## Purpose

Do the software stops for voltage, temperature and cable loss end a real charge, with the right reason, in
time, and with all registers put back? The limits are lowered for this, so that no heat and no overcharge is needed.

## The scripts refuse the pulses until

1. this record has one `Approval:` line that starts with `Approval: approved` and one `Rehearsal:` line that starts
   with `Rehearsal: passed`;
2. the records of [step 1](river29-watchdog-bite.md), [step 2](river29-watchdog-cutoff.md) and
   [step 3](river29-charge-reset.md) each have one `Outcome:` line and it starts with `Outcome: passed`. On 2026-12-23 step 3
   was still pending;
3. this record names the checksums of the image, the module and the phone script in use;
4. no stop from step 3 or from this step is open, and the runs that the chosen one builds on passed with the same module:
   run 0 for all; the loop's runs 1, 2, 3 and the driver's runs 4, 5, 6 each in order.

`build/riverX13-stops/charge-stops.sh gate` checks this without contacting the phone. No option skips it. The phone
script arms the driver only with a pass that the PC writes after the check, valid once, for one run and one boot.
One approval covers the seven runs and their repeats with these files.

## Build

RAM boot only; no partition is written by the test. Release `7.1.3-riverX13-g5d3b9cbe9efd`.

| File | SHA-256 |
| --- | --- |
| `build/riverX13/out3/accept/ramboot-7.1.3-riverX13-g5d3b9cbe9efd.img` | `edcefb8e736d90a0213658b5c21c124288707bad603c91481dd31261a6ce4252` |
| `build/riverX13-stops/module/qcom_smbx.ko` | `f6332a794e211851e2b1cbeb0b9a169d2f6280c7e6583c474b90a95f1abed7c5` |
| `tests/river-charger/charge-stops/river-charge-stops-phone.sh` | `629f02fa2f3e1098255225ed39a5af5d0d59bbb392c2600353f163250786039b` |

- **Why riverX13:** it is the driver that will be used, and the image ran the 58 min charge of 2026-12-23. The older
  driver of the first version of this kit had never run on the phone, asked for 1 A and did not know the chip's timer.
- The image is unchanged. riverX13's own module has no test limits, so only the module is new: riverX13's commit
  `5d3b9cbe9efd` plus one local commit, `218f022d72d0`, on branch `river-stopsX13` (worktree `build/riverX13-stops/linux`). It makes
  the same change as `b04ae7a7b2d2` of the first version.
- Built alone with `build/riverX13-stops/build-module.sh`, riverX13's kernel output mounted read-only. The same way of
  building gives, for riverX13's unchanged source, the same machine code as the module `01fa902b…` that charged. The new module
  first charged in the runs of 2026-12-23. It is not signed, as every module built alone; the kernel does not require it.
- The driver runs with `river_hw_deadman=1`, as in the first long charge: the chip's own timer runs while charging.
- PC script: `build/riverX13-stops/charge-stops.sh` (git-ignored). The older `build/river-charge4/charge-stops.sh` stops itself, because the phone
  script changed. Sources: [phone script](../../../tests/river-charger/charge-stops/river-charge-stops-phone.sh),
  [verdicts](../../../tests/river-charger/charge-stops/analyse_stops.py).

## What is new in the driver

Two load parameters, fixed after loading, 0 = off: `river_test_vbat_max_uv` and `river_test_temp_max_decic`.

- They count only while charging is already on. The check before a start uses the built-in limits.
- The lower of the two values holds. A typing error can stop a charge earlier, never allow more.
- The built-in limits stay: 4.25 V, 3.00 V, 45 °C, 10 °C. Nothing else in the driver changed but one log line that names both values.

## The runs

Runs 0, 4, 5 and 6 test the driver and are the short sitting. Runs 1 to 3 test the loop of this kit only.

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
- "Start" is read again before each run, about 1 min after the pulse before. Charging at 300 mA raised the
  voltage by 72 to 86 mV within 5 s on 2026-12-23, the lower values shortly after an earlier charge. So a limit 50 mV above the start is
  crossed with about 20 to 35 mV to spare.
- **Run 5 and short current dips:** the long charge had rare dips of a single sample. The largest took 147 mA off the current and 39 mV off the
  voltage. If one falls on the driver's first check, 5 s after the start, the voltage is below the test limit at that moment, and only the
  second check at 10 s stops the charge. So the loop waits about 12 s in run 5, and a stop at the second check counts as `INCONCLUSIVE`, not
  as `FAILED`. If the repeat ends the same way, treat it as a fault.
- Run 6 needs no such rule: the driver does not check the current, and the temperature comes from the battery's own sensor. In the long charge it
  moved by at most 0.4 °C between two samples; hiding the limit would take a drop of 1.0 °C.
- Only run 4 confirms more than once, every 5 s. Right before, it reads the cable and the driver's state, and it does not confirm with the cable
  out or after a stop. The reason: a confirmation makes the driver check too, and could end the charge although the driver's own 5 s check is
  dead. If the pull falls exactly into a confirmation, the run is `INCONCLUSIVE`.
- In run 4 the loop ignores the discharge current while the cable is out.

## Writes, complete

| When | Register | Value |
| --- | --- | --- |
| load | the driver's init list: `0x1362`, `0x1366`, `0x1342`, `0x1365`, `0x1651`, `0x1380` (selected bits), source detection `0x1341` | as on 2026-12-15 |
| load | `0x1070`, `0x1061`, `0x1370` | `3c`, `06`, `0a`: 4.20 V, 300 mA, 500 mA. Only `0x1061` changes, from `14` (1 A) |
| load | interrupt settings `0x12xx`, `0x13xx`, `0x16xx`, by the kernel | on |
| first confirmation | `0x1651`, then `0x1042` | `42` (the chip's timer on), then `01` |
| later confirmations (run 4) | `0x1643` | `01`, restarts the timer's count |
| every stop | `0x1042`, then `0x1651` | `00`, read back, then `00` |
| unload | the same registers | as found at the load |
| cable pull and return (run 4) | `0x1544`, `0x1546`, `0x1552`, by the kernel's Type-C port driver, not by the charger | looks for a partner again |

`0x1651` bit 7 stays 0 and `0x1653` is never written. The chip's own limits, `0x1090` to `0x10a3`, are never
written: the trace records every register write on that chip, single and bulk, and the verdict fails on one.

## Limits

- Start only with: battery 3.80 to 4.02 V (as in step 2), current within 50 mA of zero, 15 to 35 °C, USB in, charge enable 00,
  and the phone up for at least 90 s, because the start-up load distorts the battery reading before that. Two register snapshots a minute apart pass the
  2026-12-15 check first.
- The loop stops at once on: above 4.20 V, below 3.40 V, outside 15 to 40 °C, 8 °C above the start, current outside -150 to
  +450 mA, input limit above 500 mA, or a failed read.
- **No USB ADC reads after the boot.** The cable is read from `0x1310` bit 4. The usual battery check, which reads the USB voltage, runs
  once on riverX12 before the boot, with charging off.
- The driver stops by itself 20 s after the last confirmation, at its own limits every 5 s, and at the unload.
- In run 4 the loop writes 0 itself if charge enable is still on 8 s after the pull. That is a `FAILED`.
- Run 4 charges for at most 40 s, run 5 for at most about 13 s, the others for about 11 s; with a dead loop the driver's 20 s hold.
- Before each run a register reading must rule charging out: charge enable 00, no charging state, at most 50 mA into the battery. If it does not, or
  if it fails, the PC says to pull the cable, and the pulses stay closed. "Nothing to do" is said only after a reading that showed charging off.
- USB power from the PC port only, no wall charger.
- **Cable out also without a cue** if the PC window closes, or the PC stops, during a pulse.
- A fully hung kernel runs no software stop. Then the cable helps, or the chip's timer:
  bark about 129 s after the last confirmation, current cut about 8.5 s later (step 2). That was shown with the test module, not with this driver.

## Procedure

The PC does everything except the cable.

1. Rehearsal, no hands, may run before the approval: `build/riverX13-stops/charge-stops.sh rehearse`. From riverX12 it boots the image, runs the
   preflight, loads the module **without** `river_arm` (the driver then touches no register), checks samples, trace and log, and returns to riverX12.
   Then the result goes into the `Rehearsal:` line.
2. `boot`, only from riverX12, then `preflight`. No hands, about 5 min **(estimate)**.
3. **Shortest safe sitting:** `go 0 4 5 6 seated`, about 6 to 8 min **(estimate)**, of which about 1 min is hands-on: one cable pull and one
   plug. The rest is sitting next to the phone with the cable in reach.
   - In run 4 the PC says "Unplug the cable now" and about 10 s later "Plug it back in".
   - Chimes on the PC: 1 = next step, 2 = check finished, 3 = stop.
   - With the loop's runs too: `go 0 1 2 3 4 5 6 seated`, about 10 to 12 min **(estimate)**.
   - The first run that does not pass ends the sitting.
4. `home`: ordinary restart into riverX12, registers read there. It refuses while the module is loaded, or while charging reads on with the cable in.
5. At the next top-up in Motorola's fastboot: confirm charging by a rise in resting voltage.

## Results and what they mean

| Verdict | Meaning | Next |
| --- | --- | --- |
| `PASSED, run N` | one switch-on and one switch-off in the trace, the right reason, in time, current gone, registers as before | the next run |
| `INCONCLUSIVE` | the limit was not crossed, no current was seen, the cable pull was not seen, or the stop did not come from the check under test (runs 4 and 5) | one repeat. Do not lower the limit further |
| `ABORTED` | refused before the start, another reason stopped it, or a read failed | find the cause first |
| `FAILED` | too late, no stop, charging again, a wrong write, or a register differs | the day ends. No charging until it is understood. The script keeps the pulses closed, also after good readings, until somebody has written the cause here and deleted `build/riverX13-stops/charge-stops/failed` |
| `NO RESULT` | samples, trace, log or registers are incomplete | read the registers with `read`, then find the cause |

`Outcome: passed` needs the runs chosen in open point 1 passed with the module named above, good registers on riverX12, and a confirmed
charge start in Motorola's fastboot.

**A pass does not show:** that the thermistor follows real cell heat, that 45 °C or 4.25 V would be measured correctly, the
too-cold stop on the phone (host test only), any protection by the chip itself, or anything while the kernel hangs.

## Tested on the PC

| Test | What it covers |
| --- | --- |
| `tests/river-charger/charge-stops/test_limits.py` | the driver's own check, compiled from its source: both sides of every limit, negative and extreme values, every failed read, the test limits, whole sessions with the chip's timer off and on. 17 deliberately broken comparisons are all noticed |
| `tests/river-charger/hw-deadman/test_hw_deadman.py` with the new source | with the added log line taken out, the driver behaves as before with the timer off, and keeps its rules with the timer on. Unedited, the test stops at that log line |
| `tests/river-charger/charge-stops/test_phone.py` | the phone script in dash and BusyBox ash and the verdicts, against a made-up phone: 54 runs with and without faults, 35 changed evidence files |
| `tests/river-charger/charge-stops/test_pc.py` | the PC script with the real phone script: refusals without contact, whole sittings, cable cues, silence, restart, stuck charge enable, charging already on or not readable before a run, no restart with the module loaded, ended PC script |

`tests/river-charger/test_disable.py` does not compile against riverX13's driver, with or without the new commit: it does not know
the chip's timer. The hardware dead-man test above covers these paths.

The made-up phone's driver is a stand-in (its messages are compared with the source). Loading, trace events and real timing were
not covered on the PC; the runs of 2026-12-23 showed them on the phone.

## Open points for the owner

Recommendations of 2026-12-23. The decision is the owner's.

1. **How many runs, and one sitting or two?** Recommended: one sitting, `go 0 4 5 6 seated`. These show the driver's own stops, which any later
   charging control rests on. Runs 1 to 3 only show the loop of this kit; the automatic control will have its own loop, which needs its own
   test. Run 0 shows that the loop's switch-off works.
2. **Too-cold stop from the host test?** Recommended: accept it. It is the same check in the driver, on the same reading, as the
   too-warm stop of run 6, and the host test covers both sides of 10 °C. Showing it on the phone needs a third parameter, a new module and one more pulse.
3. **May step 7 begin with the chip's over-voltage and hard temperature bits "never seen"?** Recommended: yes, if that stays written in the record.
   Showing them needs real heat, overcharge, or writes to the chip's limits, which are ruled out. The driver's gauge limits come first at 4.25 V and 45 °C;
   the chip's bits are a second layer.
4. **If step 3 ends as `LEFT ON`?** Recommended: allow this step then, with "cable out first" after every crash or unplanned restart. No run here restarts the
   phone with the module loaded, and riverX13 already charged for 58 min without that answer. `LEFT ON` should still block charging without
   somebody nearby. The scripts refuse today; a yes needs a small change in `gate` and in this record.
5. **If step 2 ends as `NO CUTOFF`?** Settled: step 2 passed on 2026-12-23. The scripts now accept only `passed`, because the driver runs with the chip's timer.
6. **Up to 40 s of charging in run 4?** Recommended: yes. The first long charge ran 58 min at the same current with somebody at the phone. The
   40 s only leave time for the cable pull; normally the run charges for about 15 s.

## Way back

Any restart boots riverX12, which has no charger driver. Expected there: `1042 00`, `1615 00`, `1651 00`, `1653 8f`, and all
settings as before the boot.

If charge enable stays on: **cable out, and no charging, also not in Motorola's fastboot.** `charge-stops.sh home` then restarts into riverX12 (with the
cable out and the module unloaded it is allowed) and reads the registers there. If they still say on, the recovery of step 3 is next. It
works only on step 3's own image, not on riverX13, and that boot needs the cable, so somebody must be present:
`CONFIRM=yes build/river-charger/charge-reset.sh boot recover seated` (it needs an open stop in that kit too: a plain `boot` with the cable in refuses and opens one), then `CONFIRM=yes build/river-charger/charge-reset.sh recover`. It writes `0x1042` = `00`, then
`0x1061` = `14`. Then `charge-reset.sh home`, and `charge-stops.sh read`: good values there clear the stop, but not a `FAILED` verdict.

`read` clears a stop only with the cable in: two readings 10 s apart, charging off and at most 50 mA either way. With the cable out no
current can flow, so that reading proves nothing. `boot` and `home` do not restart the phone with the cable in unless charging is ruled out.

A changed setting is not put back by this. The line `a stop will restore: river_baseline=…` in the run's `kernel.txt` holds the
values from before the load. Keep the cable out and decide from the readings.
