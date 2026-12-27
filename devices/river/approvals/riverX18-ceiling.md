# River: one supervised charge to 4.20 V on riverX18

Approval: used 2026-12-27 for two charges; another one needs a new yes
Rehearsal: passed 2026-12-27, with the files of the table below
Outcome: **the hold is proven** with the second charge, 2026-12-27 ([below](#outcome-of-the-repeat-2026-12-27)). The first one was cut short after 16 min by a restart of the PC ([below](#outcome-2026-12-27))

The plan was approved on 2026-12-27, with the rehearsal; **the charge itself needs its own yes**, given after the rehearsal and just before the sitting.
It follows [the plan for riverX13](riverX13-ceiling.md), which was rehearsed but never run. "Driver" is the installed charger module, "loop" the script on the phone.

## Question

Does River's charging chip hold 4.20 V and let the current fall? Every charge so far ended before that point, at 4.19 V or lower. A daily stop at about 95 % and
100 % on request depend on the answer: above the start of the hold the voltage no longer says how full the battery is, the falling current does.

Not a question of this test: the chip's own stop (expected at about 102 mA, later than the 45 min), a frozen kernel, anything above 4.20 V.

## What happens

1. River's own charging is switched off (`river-charging off`), the registers are read.
2. The installed driver is loaded by its recorded sum. Loading starts no charge.
3. The screen goes dark. The loop confirms every 5 s while every limit holds, at most 45 min, then 5 min of rest voltage.
4. The driver is unloaded, the settings are compared, and River's own charging is switched on again. After an alarm, a stop by a limit, or a
   voltage that went on rising, it stays off until somebody has looked.

Nothing is installed, and there is no restart. 300 mA, 500 mA from the port and the 4.20 V setting are those of every daily charge. Only the software's stop at 4.19 V is not there.

**Start:** 4.03 to 4.08 V at rest. From 4.077 V the chip's 4.20 V is reached after about 4 to 8 min, from 4.03 V after 20 to 24 min (estimate).
The hold needs 15 to 30 min to be judged, so 4.04 V or more leaves more room.

## Limits

| | Seen in the charges of 2026-12-24 | Every day | This charge: off at |
| --- | --- | --- | --- |
| Battery | at most 29.1 °C | 38 °C | **above 35 °C, below 15 °C** |
| Above its start | 0.1 °C after the first minute | 6 °C | **4 °C** |
| Rise within 5 min, battery and each board sensor | 0.1 °C; hottest board sensor 0.2 °C | none | **1.5 °C** |
| Four board sensors | at most 32.3 °C | 43 °C | **above 38 °C** |
| A sensor jumps | steps of 0.15 °C (hottest of the four) | none | **more than 2 °C between two looks** |
| Board sensors stand still | the hottest of the four: 174 s at most; a single one up to 18 min in older logs | none | **all four for 10 min, or one for 10 min while another moves by 0.7 °C** |
| Battery and board apart | about 3 °C | none | **more than 8 °C** |
| The board 2.5 °C warmer, the battery sensor not | | none | **off** |
| A sensor missing | | two looks | **off** |

- **No start** outside 17 to 30 °C, with the board above 34 °C, or with a sensor missing.
- **Also off at:** 4.23 V, below 3.40 V, 450 mA into the battery, 150 mA out of it in 3 looks in a row, cable out, 15 s without a look, a read that fails twice, a changed setting,
  charging switched on a second time, charger state 0, 5, 6 or 7, no charge current after 60 s, the same voltage and current in 12 looks, less than 80 mA for 10 min, the estimated
  charge in mAh, no answer from the person for 25 min.
- **A hand on the back** every 15 min. The window has a button "It is warm: stop"; it also counts before the charge begins. One sensor sits at the battery and cannot check itself.
- Behind the loop: the driver (4.25 V, 45 °C, 20 s without a confirmation) and the chip's timer (current gone about 137 s after the last confirmation).
- The PC raises an alarm after 20 s without a word from the phone.

**After a pause by the driver** a plain confirmation would switch charging on again. The loop reads `charging=1` before each confirmation after the first and ends otherwise.

## Pass and fail

The hold is judged by [verdict.py](../../../tests/river-x18-ceiling/verdict.py), over 15 to 30 min in a row, in three
equal parts. The next step may be built only on the first line.

| Verdict | When | Then |
| --- | --- | --- |
| **HOLD PROVEN** | all of the list below | the next step may be built |
| NO HOLD | above 4.23 V, or above 4.215 V at nearly the full current | nothing higher; River's own charging stays off |
| TOO SHORT | less than 15 min near 4.20 V | again from a higher start |
| UNCLEAR | anything else | the fast log first, before any repeat |
| INHIBIT | the chip refused | a lower start |
| ENDED EARLY | a limit | no repeat before the reason is known |
| FAILED | off not verified, or signs of charging afterwards | cable out, charging stays off |

Proven means all of these. Without any one of them the result is "unclear":

- the parts' voltages differ by at most 5 mV, are smooth, and lie between 15 mV below and 30 mV above 4.20 V (changed after the first charge, see [the repeat](#the-repeat-2026-12-27))
- the current falls from part to part, by at least 15 % and 40 mA in all
- **the chip itself reports "taper"** (its own voltage limit at work) in at least 90 % of it. A USB port that slowly gives less can otherwise look the same
- the current was whole (275 mA) until the voltage came near the hold
- the settings and the input registers read as in every charge so far, the screen was dark, the phone's own load was steady
- the voltage does not rise again afterwards

A rising charge gained about 2.2 mV a minute near 4.18 V, so 20 mV and more in 10 min. Reported beside the verdict: the gauge against the chip's 4.20 V, the resistance and the warming.

## Files

| File | SHA-256 |
| --- | --- |
| the installed driver, `qcom_smbx.ko` of riverX18 | `7d127968204d7c06cba7f8fe2a7a64e5c0ad7c9a843ccef329b69a5a61397b8d` |
| `build/riverX18-ceiling/ceiling-phone.sh` | `2941d2cea858a4eaf7f1a6562099c80e93a61d6e4b9b0c424545dea0a2164cf5` |
| `build/riverX18-ceiling/ceiling-log.py` | `c2d1ef06a7ac40696795e7502e988b1a5a0ee3dd649964057d09a8e8229a84f3` |
| `build/riverX18-ceiling/ceiling.sh` | `5dee60164612334baba3c982bcfcf39b17cd11be34d22e628ccc9caf86620183` |
| `build/riverX18-ceiling/window.py` | `2932535636a2c0dca479ee653aab91ca2d3ae93b0a01cf0e8ce5a3828ca64952` |
| `tests/river-x18-ceiling/verdict.py` | `81e6d8da31bb97d5af6ba92d15c4df6e9af41a4e334927dbac3c9988feb68d01` |

The PC script refuses the charge until the `Approval:` line starts with "approved", the `Rehearsal:` line with "passed", and every file matches this table.

## Rehearsal, 2026-12-27

On River, 3 min and 1 min of rest, driver loaded and never confirmed: charge enable `00` in all 48 looks, no charge. Looks 5 to 6 s apart (limit 15 s), all sensors read, screen dark, load 1 %,
the input registers as the verdict expects them. Settings equal before and after, no fault, River's own charging on again.

Two things to know for the charge:

- River's own charging starts fresh afterwards and then charges at once if the battery is below its usual stop, here from 4.061 V. After the charge to 4.20 V the battery is above that.
- The screen has no timeout of its own and stays lit after the kit: switch it off by hand.

## Way back

`build/riverX18-ceiling/ceiling.sh back`: loop ended, driver out, registers read and compared, River's own charging on again. If the driver does not unload or
charging reads on: cable out. After a crash the switch "off" on the phone's disk keeps the driver out at the next start.

## Outcome, 2026-12-27

The PC was restarted 16 min into the charge. The phone stopped by itself ("STOPPED signal", "charging off verified", `rc=1`), no fault. Settings equal before and after, River's own charging on again.
No verdict by the rules above: 15 min of hold are needed, and the log ends before the rest phase.

| | Seen |
| --- | --- |
| Start | 4.061 V at rest, 23.0 °C |
| Whole current | 292 to 294 mA until about 8 min |
| Chip state | constant current, then **"taper" from 361 s to the end at 967 s**, the first time on River |
| Voltage from 496 s on | 4.224 to 4.226 V, flat |
| Current from 496 s on | 292 falling to 245 mA (16 %, 47 mA) |
| Charged | 74 mAh |
| Warmest | battery 23.7 °C, +0.7 °C |
| Afterwards | 4.109 V at rest after 6 min |

**To be explained before a higher setting: the hold sits 25 mV above 4.20 V**, and the rule here allows 15 mV. So a full repeat would not count as proven either, as long as this stands.
At rest the gauge and the charger chip's own converter (`vbat_sns`) agree: five pairs at 4.103 V, each within about 1.5 mV, on average within 1 mV. That makes a wrong gauge unlikely, but both sit in the same chip and may share a reference.
Likely explanation: the charger's own control is less exact than the gauge. Qualcomm's driver for the older PMI8994 gives [1 % for this loop, and corrects the setting from the gauge's readings](https://gitlab.e.foundation/e/devices/android_kernel_sony_msm8994/-/commit/08a898acb4378bf85593361575362139f4648c77) (read as a search excerpt, the page itself refused; no figure found for River's PMI632).
25 mV is 0.6 %. For a higher setting this means: choose it by the gauge, about 25 mV below the wanted voltage, and measure the difference again there.
The software's stop at 4.23 V is only 4 mV above the hold.

## The repeat, 2026-12-27

Approved after the first charge, with two changes. Every limit of the phone's loop, the 4.23 V stop and the 45 min stay as they are.

- **No hand checks, no window, no sound.** The five temperature sensors, the limits, the driver and the chip's timer end the charge. The answer that somebody is there is given once at the start, by the PC,
  for the whole time (`QUIET=1 LEASE_S=2700 ASK_S=99999 MOST_S=2640 ceiling.sh go seated`; the word "seated" is only the script's switch). The log therefore shows no hand on the back.
- **The verdict accepts a hold up to 30 mV above 4.20 V**, instead of 15 mV; 15 mV below stays. This was changed after the first result was known, for the reason given there. It judges the log and stops nothing.
  Old sum of `verdict.py`: `b9a357eda25106ecc3af9889935e30994b9065c7b10c92c038480b44baccb84d`.

## Outcome of the repeat, 2026-12-27

**River's charging chip holds a constant voltage by itself and lets the current fall.** `verdict.py`: HOLD PROVEN. A second, separate calculation from the raw log confirms it and could not explain the fall in
another way (a weaker port, a changed setting, the phone's load, temperature).

| | Seen |
| --- | --- |
| Start | 4.064 V at rest, 25.5 °C |
| Hold | about 560 s to the end at 2641 s, **35 min**: median 4.2252 V, spread 0.4 mV, chip state "taper" throughout |
| Current in the hold | 293 falling to 142 mA |
| Highest voltage | 4.2277 V in the fast log, 2.3 mV below the software's stop |
| Charged | 161 mAh |
| Temperatures | battery never above its 25.5 °C at the start, hottest board sensor 27.0 °C |
| Afterwards | 4.156 V after 5 min of rest, still falling slowly; 0.42 ohm after 1 min |
| End | the time limit, off verified, settings equal, no fault, River's own charging on again |

`verdict.py` names 403 to 1299 s: it stops at the first 15 min that pass, and its start is too early, the voltage still rose until about 560 s.

**Both charges held at the same voltage**, 0.1 mV apart, so the 25 mV above the setting repeat. The gauge is the only voltmeter used; "4.225 V" is its reading. With the first rule of 15 mV the result would have been "unclear".

Not shown: the chip's own stop at about 102 mA (by extrapolation 17 to 30 min later), and any setting above 4.20 V.

For the next step: the end of a charge is to be judged by the falling current, and a stop only 5 mV above the hold is too close. The software's stops have to move with the setting.

