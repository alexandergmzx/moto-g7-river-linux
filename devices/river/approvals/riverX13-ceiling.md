# River: one supervised charge to the 4.20 V ceiling

Approval: pending. The approval of 2026-12-24 was for a longer session; the plan below was then cut to less than one hour at the phone
Rehearsal: passed 2026-12-24 without charging (REHEARSAL PASSED: driver not loaded, loop and fast log complete, settings equal before and after, back on riverX12 with charge enable 00, 3.857 V at rest)
Outcome: pending

Prepared on the PC on 2026-12-23. Only the rehearsal has run on the phone. It follows the
[first long charge](riverX13.md#outcome-of-run-3-2026-12-23), which ended at 3.98 V while charging. "Driver" is the charger module in
the kernel, "loop" is the script on the phone. Design: [steps 4 and 5](../../../docs/research/river-charger-steps-4-5-design.md).

## Changed on 2026-12-24: less than one hour at the phone

The owner stays at most one hour. So the script ends the charge after **45 min** at the latest and measures the rest voltage for **5 min**. Only these times,
the words of the cues and one verdict changed; the loop on the phone, the driver and all limits are the same.

- **What it can still show:** whether the chip holds 4.20 V and lets the current fall, and the cause of the low samples. The controller needs that for its own end near 80 %.
- **What it will probably not show:** the chip's own stop (state 5), and the half hour of rest voltage after it. Questions 2, 3 and part of 4 below stay open.
- **Best answer now:** `TIME UP, ceiling reached`. `PASSED` needs the half hour of rest and cannot come up with these times; a stop by the chip reads `FULL, but ...`, and that needs no repeat.
- **The question after 30 min needs one click.** Without it the phone ends the charge a few seconds before the 45 min, reported as `ENDED EARLY, nobody answered`.
- **Start at 4.05 to 4.06 V at rest.** From there 4.20 V is reached after about 24 to 40 min, from 4.03 V after about 37 to 52 min **(estimate)**.

## Purpose

1. Does the chip hold 4.20 V and let the current fall?
2. How does its own stop show in `0x1006`: state 3 (constant current), 4 (taper), 5 (terminated)? Expected at about 102 mA (`0x1067`/`68`).
3. What does the driver do then? From its source, below; not seen yet.
4. What is the rest voltage in the half hour after, and does it creep up again?
5. What are the single low current samples of the first long charge?

## Files

| File | SHA-256 |
| --- | --- |
| `build/riverX13/out3/accept/ramboot-7.1.3-riverX13-g5d3b9cbe9efd.img` | `edcefb8e736d90a0213658b5c21c124288707bad603c91481dd31261a6ce4252` |
| `build/riverX13/out3/modstage/lib/modules/7.1.3-riverX13-g5d3b9cbe9efd/kernel/drivers/power/supply/qcom_smbx.ko` | `01fa902b1fb8af20fc9d622665a02749c649c5790d9ca1bf65824871ae51dde8` |
| `build/riverX13-ceiling/ceiling-phone.sh`, the loop | `0211d154bf136b263cdc87613bb01d4eacddb104615ba0d1ccad2c16be5b7448` |
| `build/riverX13-ceiling/ceiling-log.py`, the fast log | `c2d1ef06a7ac40696795e7502e988b1a5a0ee3dd649964057d09a8e8229a84f3` |
| `build/riverX13-ceiling/ceiling.sh`, PC script | `2059bb79f44df99b07dcd1092bec356ca166a37cd14addf22fcd58dcdef921b4` |
| `tests/river-charger/ceiling/analyse_ceiling.py`, verdicts and estimate | `78ac02e593aa1a032e3e244467db380a8ac7f74f8c6edf363a65fb893e29c679` |

The PC script refuses the charge until the `Approval:` line starts with "approved", the `Rehearsal:` line with "passed", and the first four
files match this table.

**Module: riverX13's own, no new build.** It did the 58 min charge, with the chip's timer on. The module of the
[safety-stop test](river29-charge-stops.md) only adds lowered test limits, which are not wanted here. The module of the
[controller](../../../docs/research/river-charge-controller-design.md#build) never ran on the phone, and its change (inhibit is a pause, not a stop) is
not needed for one session.

## What the driver does at the top

From `qcom_smbx.c` at `5d3b9cbe9efd`. A latch means: charging off, registers put back, off until the module is loaded again.

| Event | Driver |
| --- | --- |
| State 5 (terminated) at a check or a confirmation | latch, `stopping session at charger state 5`. No waiting, one reading is enough |
| State 0 (inhibit), 6 (pause) or 7 (disabled) while charging | latch, with that state in the same message |
| Battery above 4.25 V (float + 50 mV), below 3.00 V, above 45 °C, below 10 °C | latch |
| Over-voltage bit or interrupt, hard temperature bits, a changed limit register, the chip's timer not as set | latch |
| No confirmation for 20 s | latch; a second timer acts at 25 s |
| No USB input, or `0` written | pause: off, a new confirmation charges again |
| Session length, falling current, charge counted | **no limit in the driver.** The loop has them |

- So the driver hides the chip's recharge, whose threshold (4.1999 V) equals the float voltage. After state 5 nothing charges until a new load.
- The driver looks every 5 s, the loop too. If the chip stops and starts again between two looks, both could miss state 5. The fast log looks 4 times a
  second and notes each change of state; the loop reads that note and ends the charge.
- **No switching off on the way.** The chip should refuse a start above about 4.10 V at rest (`0x1072`; assumed, never seen). A pause near the top could then not be
  resumed, so the three slices of the first charge are one session here. The 45 min limit stays, as an answer: the PC asks every 30 min,
  and 45 min after the last answer the phone ends the charge by itself, also without the PC.
- A short loss of the USB input near the top can end the charge the same way. That is a result (`INHIBIT` or `ENDED EARLY`), not a fault of the kit.

## Duration (estimate)

Measured on 2026-12-23: 3.814 to 3.889 V at rest took 58 min and 281 mAh at 292 mA. The battery's table gives 395 mAh for the same
step. Both are carried on below; the end voltage was not fully settled, so the short figure may be too short.

| Rest voltage at the start | To the chip's stop | Charge | The script's limits, before the 45 min cap |
| --- | --- | --- | --- |
| 3.889 V | 2.3 to 3.2 h | 600 to 840 mAh | 4.8 h, 1049 mAh |
| 3.950 V | 1.8 to 2.6 h | 480 to 670 mAh | 3.9 h, 835 mAh |
| 4.000 V | 1.4 to 2.0 h | 350 to 490 mAh | 3.0 h, 613 mAh |
| 4.050 V | 1.0 to 1.5 h | 240 to 340 mAh | 2.2 h, 423 mAh |

About 35 to 50 min of that is the falling current: it starts near 4.12 V at rest (292 mA x 0.285 ohm below 4.20 V) and reaches 102 mA near
4.17 V. The limits are 1.5 times the longer time and 1.25 times the larger charge; the time is then cut to 45 min. Add about 6 min before, 5 min of rest voltage and 5 min for the way back; only the charge and the rest voltage need somebody at the phone.
All of it is an estimate; the falling part was never measured.

## Writes, complete

| When | Register | Value |
| --- | --- | --- |
| load | the driver's init list: `0x1362`, `0x1366`, `0x1342`, `0x1365`, `0x1651`, `0x1380` (selected bits), source detection `0x1341` | as in the first long charge |
| load | `0x1070`, `0x1061`, `0x1370` | `3c`, `06`, `0a`: 4.20 V, 300 mA, 500 mA |
| load | interrupt settings `0x12xx`, `0x13xx`, `0x16xx`, by the kernel | on |
| first confirmation | `0x1651`, then `0x1042` | `42` (the chip's timer on), then `01` |
| each later confirmation, every 5 s | `0x1643` | `01`, restarts the timer's count |
| every stop | `0x1042`, then `0x1651` | `00`, read back, then `00` |
| latch and unload | the registers of the first three rows | as found at the load |
| each reading of the battery current | `0x4842` bit 0, by the gauge driver | on and off again, holds the value for the read; as with every reading so far |

- Never written: `0x1090` to `0x10a3`, `0x1651` bit 7, and nothing at all to `0x1653`, `0x1067` to `0x106a`, `0x1072`, `0x107d` to `0x107f`. The kit itself writes
  no register; the only control it uses is the driver's `river_confirm`. The gauge driver clears its own status register `0x4809` in its normal
  work, as on every boot; the kit does not touch it.
- If the cable is pulled, the kernel's Type-C port driver writes `0x1544`, `0x1546` and `0x1552`, as in the safety-stop test.
- Files: only `/tmp` on the phone (RAM). No partition is written.

## Limits

| Condition | Who, how fast | Then |
| --- | --- | --- |
| Start only with 3.80 to 4.06 V at rest, at most 50 mA either way, 15 to 35 °C, cable in, charge enable 00, two register readings as on 2026-12-15 | PC | not loaded |
| Battery above 4.23 V or below 3.40 V | loop, 5 s | off |
| More than 450 mA in | loop, one sample | off |
| More than 150 mA out | loop, three samples in a row, because single low samples are known | off |
| Outside 15 to 40 °C, or 8 °C above the start | loop, 5 s | off |
| Cable out (`0x1310` bit 4), a failed read, 15 s without a round, the same voltage and current 12 times | loop | off |
| Never more than 100 mA in the first 60 s | loop | off |
| Less than 80 mA for 10 min without state 5 | loop | off, "not terminated" |
| No answer for 45 min; the time or charge limit | loop | off |
| The driver's own limits above | driver | off |
| **After the end:** charge enable not 00, state 1 to 4, more than 50 mA in, above 4.25 V, three failed reads, a 1 min average 10 mV above the lowest one | loop | alarm, cable out |

- **4.23 V, not 4.20 V as before:** the gauge has to read about 4.20 V here for a long time, and a limit at the same value would end the charge at the first
  rounding. The driver's 4.25 V stays above it.
- 300 mA, float 4.20 V and 500 mA are set by the driver and checked at every look.
- **No USB voltage or current ADC reads after the boot.** The usual battery check, which reads the USB voltage, runs once on riverX12 before
  it, without a charger module.
- A hung kernel runs none of the software stops. Then the cable helps, or the chip's timer: bark after about 129 s, cutoff about 8.5 s later. The
  cutoff was shown with the test module, not with this driver.

### The fast log

`ceiling-log.py` writes 4 lines a second to `/tmp`: battery voltage and current, `0x1006`, `0x1007`, `0x100d`, `0x1042`, `0x1107`, `0x1108`, `0x110b`, `0x1110`, `0x1310`, and the
processor's busy time. The last one is there because a short load peak of the phone is the first suspect for the low samples; the chip's
input limiting, repeated every 12 s, is the second. The charge does not depend on this log, except that a state 5 seen only there also ends it.
Without it for at least 90 % of the charge there is no `PASSED`, and the rehearsal fails without it too.

Why it does no USB ADC read: it opens four files, all read-only, and the host test records every file it opens. Voltage and current come from the gauge's own
registers (`qg_read_vbat`, `qg_read_ibat`). A line of the register file is a plain register read, and none of the nine is an ADC. The gauge
driver has one ADC channel, the battery sensor (`temp`), which the fast log does not read and the loop reads every 5 s, as before. In the charger driver the only
conversion is in `smb_get_iio_chan()`, which returns "no data" on this chip before it gets there. The test checks these points in the source.

## Procedure

1. Rehearsal, no hands, about 15 min **(estimate)**: `build/riverX13-ceiling/ceiling.sh rehearse`. The whole path for 3 min plus 1 min of rest, with the answers given by the script,
   **without loading the driver**. The result goes into the `Rehearsal:` line.
2. `ceiling.sh prepare`, no hands, about 6 min **(estimate)**: from riverX12 only, backup and battery checked, charging ruled out by a reading, boot from RAM. It waits for
   90 s of uptime **before** it copies anything, because the Wi-Fi can stall before that.
3. `ceiling.sh sitting`: opens the window. Alexander sits at the phone with the cable in reach and clicks Start.
   - 1 chime: next step. Every 30 min "Are you still at the phone?" with a button on the PC, repeated every 5 min until answered.
   - The start cue says the longest time the script allows, not the estimate.
   - 1 chime when charging has ended; 5 min of measuring follow. The cable stays in, and in reach.
   - 2 chimes: finished. 3 chimes: stopped; the words say whether the cable has to come out.
4. At the end the script unloads the driver, compares the registers, restarts into riverX12 and reads them again. No restart while
   the driver is loaded, or before a reading has ruled charging out.

**Cable out also without a cue** if the PC stops or goes silent while the phone is charging.

## Verdicts

| Verdict | Meaning | Next |
| --- | --- | --- |
| `PASSED` | 4.20 V reached (reading 4.185 V or more), current below 60 % of its usual value, state 5, half an hour of rest without an alarm, fast log for the whole charge | decide what the controller may use |
| `UNEXPECTED` | state 5 without a held voltage or without a falling current | read the fast log; no repeat before that |
| `NOT TERMINATED` | below 80 mA for 10 min, no state 5 | software has to end a charge by itself; the chip's stop is not to be relied on |
| `INHIBIT` | the chip refused to charge, or to go on after a short interruption | note the voltage; it shows where the refusal begins |
| `FULL, but ...` | state 5, but the rest is not complete, or the fast log is missing for a part of the charge | repeat only for what is missing |
| `TIME UP` | the planned end after 45 min; it says whether the ceiling was reached | reached: read the voltage and current near 4.20 V. Not reached: start higher |
| `ENDED EARLY` | a limit, no answer or the cable; it says which, and whether the ceiling was reached | find the reason. Above 4.23 V: gauge and charger disagree, do not raise the limit |
| `FAILED` | charging off not verified, or an alarm after the stop | cable out, no charging, also not in Motorola's fastboot, until it is understood |
| `NO RESULT` | the phone's log is missing or not complete | read the registers with `back`, then find the cause |

A pass does not show: the over-voltage or temperature stops, a charge left on after the chip's stop (recharge), or the chip's timer under this driver.

## Way back

- `ceiling.sh back` after any stop: unit ended, driver out, registers compared, restart into riverX12, charge enable 00 there. Any restart boots riverX12.
- If charge enable does not read 00: **cable out and keep it out.** `back` does not restart then. The way on is the
  recovery in the [safety-stop record](river29-charge-stops.md#way-back).
- If registers differ after the unload: keep the cable out. The line `a stop will restore: river_baseline=...` in `kernel.txt` of the session has the values from before.

## Tested on the PC

- `tests/river-charger/ceiling/test_phone.py`: the loop in dash and BusyBox ash against a made-up battery, chip and driver, 26 sessions in each: a whole
  charge, limits on both the charge and the rest, a state 5 that lasts only a moment, no termination, inhibit, no answer, a stuck charge enable, creep; and the fast log's
  sources. 15 deliberately broken limits were all noticed (dash only, run by hand, not kept).
- `tests/river-charger/ceiling/test_pc.py`: the PC script with the real loop: refusals without contact, whole sittings, lost links, silence, alarms during the charge and in the
  rest phase, a PC script ended by Ctrl-C or a closed terminal (the stop, sound, voice and window still work), no restart with the driver loaded or charging on, 90 s of uptime before the first copy.

Not covered: the real chip near 4.20 V, the real driver (a stand-in is used), systemd, and the question window's look.

## Open decisions for the owner

Answered with the recommendation on 2026-12-24, then limited by the owner to one hour at the phone in all. Points 1, 2 and 4 have to fit that.

1. **One session with an answer at least every 45 min, instead of slices that switch off?** Recommended: yes. Slices would probably not reach the top.
2. **Which start voltage?** (Before the cut to one hour; now 4.05 to 4.06 V.) Recommended then: 4.00 to 4.05 V at rest, charged in Motorola's fastboot before. That gives 1.0 to 2.0 h plus the half hour. From 3.889 V it is up to 3.2 h.
3. **Loop limit 4.23 V instead of 4.20 V?** Recommended: yes, for the reason above. The float stays 4.20 V.
4. **Half an hour at the phone after the charge?** (Now 5 min.) Recommended then: yes, it is the only check for the creep that Motorola's driver works around.
