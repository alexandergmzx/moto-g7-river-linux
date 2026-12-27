# River: one charge to about 95 % on riverX18

Approval: used on 2026-12-27; it was for one charge, after the headset and calls session. Another charge needs a new one
Rehearsal: passed 2026-12-27, with the files of the table below
Outcome: 2026-12-27, the method is proven; the battery ended at 92 %, not at 95 % ([below](#outcome-2026-12-27))

The way to [95 % every day](README.md#changed-on-2026-12-27-95--every-day-100--on-request), after [the proven hold at 4.20 V](riverX18-ceiling.md).
The charge has its own yes, given after the rehearsal. Everything after it needs another one: installing the new driver, and higher limits in the daily controller and guard.

## Question

Does the chip hold the voltage at a higher setting too, how far above the setting, and does ending the charge by the falling current leave the battery at about 95 %?

## The setting: 4.33 V

At the 4.20 V setting the chip holds 4.225 V. With the same 25 mV above it, and 0.42 ohm for the battery (both measured on 2026-12-27), on the 25 °C table:

| Setting | Holds, expected | At rest after ending at 120 mA | Charged |
| --- | --- | --- | --- |
| 4.20 V | 4.225 V, measured | 4.175 V | 84 % |
| **4.33 V** | **4.355 V** | **4.305 V** | **94 to 95 %** |
| 4.35 V | 4.375 V | 4.325 V | 96 % |
| 4.40 V | 4.425 V, **above the battery's 4.40 V** | | not a setting to use, also not for 100 % |

For 100 % on request this means a setting of about 4.37 V, not 4.40 V. That is a later step, chosen from this charge's numbers.

## What is new

- **The driver** takes the voltage when it is loaded: `river_float_mv`, 0 (as before), 4200 or 4330, anything else is refused. An orderly stop puts 4.20 V back, also when an earlier hard end had left the
  higher value in the chip. After a crash, or if charge enable cannot be read back as off, the higher value can stay, so register `1070` is read after any hard end. Its own voltage limit moves along: 4.38 V.
  For this charge it is copied to `/tmp` on the phone. Nothing is installed, and a restart of the phone removes it.
- **The end by the current:** the chip reports "taper", the voltage is there (4.325 V or more) and the current is between 50 and 120 mA, in 12 looks in a row (1 min). Before the chip's own stop at about
  102 mA, because Qualcomm's driver [marks this chip as one that needs a workaround for it](https://android.googlesource.com/kernel/msm.git/+/e3d20b6a0b0ced654fd9e035cda7b1c74a7d1281/drivers/power/supply/qcom/qpnp-smb5.c)
  (`CHG_TERMINATION_WA`). If the chip is first, that ends the charge too.
- **Nobody has to be there.** No window, no question, no sound. The PC renews its permission every 30 s, only while the phone's readings arrive; without it the phone ends the charge after 120 s.

## Limits

The temperature limits are those of the 4.20 V charge: battery 15 to 35 °C, at most 4 °C above its start, 1.5 °C in 5 min for each sensor, board 38 °C, no sensor missing, stuck, jumping or 8 °C apart.

| | This charge |
| --- | --- |
| Start | 4.00 to 4.20 V at rest, 17 to 30 °C, board at most 34 °C |
| Voltage | off above 4.37 V, 15 mV over the expected hold and 30 mV under the battery's maximum; the driver at 4.38 V |
| Current | 300 mA from at most 500 mA of the port; off above 450 mA |
| Time and charge | at most 4 h and 800 mAh. Expected from 80 %: 2 to 3 h, about 400 mAh |
| Afterwards | 30 min of rest voltage |

Behind the script: the driver ends a charge 20 s after the last confirmation, and the chip's timer about 137 s after it.

## Pass and fail

[verdict.py](../../../tests/river-x18-95/verdict.py) judges the hold with the rules of the 4.20 V charge, around the new setting (15 mV below to 38 mV above it).

| Verdict | Then |
| --- | --- |
| **95 % CHARGE PROVEN**: the voltage stood, the current fell, the phone ended by it | the daily controller can be built with these numbers |
| NOT PROVEN | the log first, before any repeat |
| NO HOLD: above 4.37 V | nothing higher; River's own charging stays off |
| WARM AFTER THE CHARGE: a temperature limit in the 30 min of rest | nothing further before the reason is known; own charging stays off |
| ENDED EARLY: a limit | no repeat before the reason is known; own charging stays off |
| FAILED: off not verified | the way out of the installed driver runs; own charging stays off |

## Files

| File | SHA-256 |
| --- | --- |
| `build/riverX18-95/charge.sh` | `1e1dbb6ac1817931ad1243fbf1383ab7a872d308fe788c4dac4e4660befc0fc3` |
| `build/riverX18-95/phone.sh` | `ab0b9d1ed3d10c4ab3e532a37202390c52547c3997f298aeb5fc41ab13774f40` |
| `build/riverX18-95/fast-log.py` | `c2d1ef06a7ac40696795e7502e988b1a5a0ee3dd649964057d09a8e8229a84f3` |
| `build/riverX18-95/start.py` | `44007cebe8e904de89b8b53aa704bbac8d7a9a11fc04e779c5bdca72a8ddd17a` |
| `build/riverX18-95/qcom_smbx.ko` | `5889827184ac829fc98b69698e3f47b977e15a1dd118071830e5b1a94916e236` |
| `build/riverX18-95/driver/qcom_smbx.c` | `d60dde8c8039eb96a518a8a7b8cafc15c11c1c92e04f6f0098e0d0be8756f8e1` |
| `tests/river-x18-95/verdict.py` | `cdc134177cc61ad73fbed4e0ef0be7684b501aeab710158d62b476c029090d9d` |
| `tests/river-charger/watchdog-cutoff/river-wdog-cutoff-phone.sh` | `c9cda3b4796145aedcd72d814c3f9ad72b027246de8c779bc3c87dc42228687b` |
| `tests/river-x18-ceiling/verdict.py` | `81e6d8da31bb97d5af6ba92d15c4df6e9af41a4e334927dbac3c9988feb68d01` |
| `tests/river-charger/ceiling/analyse_ceiling.py` | `78ac02e593aa1a032e3e244467db380a8ac7f74f8c6edf363a65fb893e29c679` |
| `build/river-charger/supervised-trial/check-preflight.py` | `6456f4b9ac544d86c648b735dad9ce734c8a1e1bfe3636e1194d94492f3b6b06` |

`charge.sh` refuses the charge until the `Approval:` line starts with "approved", the `Rehearsal:` line with "passed", and every file matches this table.

## Rehearsal, 2026-12-27

On River, 3 min and 1 min of rest, the new driver loaded and never confirmed: charge enable `00` in all 49 looks, no charge. The driver reported 4.33 V, 300 mA and 500 mA, register `1070` read `49` with it and
`3c` (4.20 V) after it was unloaded. Looks at most 6 s apart (limit 15 s), all sensors read, battery 24.3 °C, board at most 25.6 °C. Settings equal before and after, no fault, River's own charging on again.

## Way back

`build/riverX18-95/charge.sh back`: script ended, driver out, registers read and compared, River's own charging on again.

## Outcome, 2026-12-27

**The method works; the estimate of the end was 3 points too high.** The chip held the voltage by itself, the current fell, and the phone ended the charge at the planned current.
Numbers recomputed from the raw log.

| | Expected | Measured |
| --- | --- | --- |
| Voltage held at the 4.33 V setting | 4.355 V | 4.356 V, highest reading 4.358 V |
| End | 120 mA | 12 looks in a row at or below 120 mA, the last ones 117 to 119 mA |
| At rest | 4.305 V | **4.273 V after 30 min**, still falling 4 mV in the last 10 min |
| Charged | 94 to 95 % | **92 %** on the 25 °C table |
| Battery temperature | at most 35 °C | at most 26.8 °C, falling during the charge |

- **Two parts.** The first gave 60 mAh from the desktop and was ended by hand because that PC was to be shut down; the second gave 296 mAh from the laptop in 78 min. Both used the same files and limits,
  and the charge limit of the second was lowered by what the first had given. Charging off was proven after each, settings as before, no fault.
- **Why 92 %:** 0.42 ohm describes the battery within seconds. Over half an hour the voltage falls further: from 4.357 V at 118 mA to 4.273 V, as if it were 0.7 ohm.
- River's own charging is on again with its old limits: it stops at about 75 % and starts again below 4.03 V.

**For the daily stop:** 4.33 V with this end is a proven charge to about 92 %. About 95 % needs a slightly higher setting, near 4.35 V, or an end at a lower current; neither is tested.
