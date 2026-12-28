# River: one charge aimed at 100 % on riverX18

Approval: approved 2026-12-28 by Alexander, for one charge from the laptop after the rehearsal, with River's stored PIN there for this charge only
Rehearsal: pending

Prepared on 2026-12-28. It follows [the charge at 4.33 V](riverX18-95.md), which ended at 92 % and not at 95 %. The step to 95 % is left out.

## Question

Alexander's theory: the charge has to aim at 100 % for the battery to end at about 95 %, because its voltage falls after the charge. Only the voltage changes against the charge before; the end at 120 mA stays.

## The setting: 4.37 V

| Setting | Holds | At rest, 30 min after the end at 120 mA | Charged, 25 °C table |
| --- | --- | --- | --- |
| 4.33 V | 4.356 V, measured | 4.273 V, measured on 2026-12-27 | 92 % |
| **4.37 V** | **4.396 V, expected** | **about 4.31 V, expected** | **about 95 %** |

The battery's maximum is 4.40 V. Motorola's system sets this chip to 4.40 V; here the setting stays below it, because the chip holds about 26 mV more than its setting by River's gauge.

## What is different from the 4.33 V charge

- **The driver** also takes 4370 for `river_float_mv`. For this value it stops above a reading of 4.400 V: 30 mV over the setting, where the other settings have 50 mV. Values in between stay refused.
- **The phone's own voltage limit** is 4.400 V too. The highest reading of the 4.33 V charge was 28.7 mV above the setting in the fast log, so about 4.399 V is expected here. **A stop by this limit is possible without a fault**; it is a result, not a reason to raise the limit.
- **The end by the current** counts from 4.365 V.
- **At rest** the alarm for a high voltage is at 4.380 V, for the first 15 s at 4.400 V.
- Everything else is unchanged: the end between 50 and 120 mA for 1 min, 300 mA, 4 h, 800 mAh, the PC's permission every 30 s, no window, no sound, nothing installed.

## Limits

| | This charge |
| --- | --- |
| Start | 4.05 to 4.20 V at rest, 17 to 30 °C, board at most 34 °C. **After a full charge River has to be used first** |
| Temperature | battery 15 to 35 °C, at most 4 °C above its start, 1.5 °C in 5 min for each sensor, board 38 °C, no sensor missing, stuck, jumping or 8 °C apart |
| Voltage | off above 4.400 V, in the phone's script and in the driver |
| Current | 300 mA from at most 500 mA of the port; off above 450 mA |
| Time and charge | at most 4 h and 800 mAh |
| Afterwards | 30 min of rest voltage |

## Pass and fail

[verdict.py](../../../tests/river-x18-100/verdict.py) judges the hold from 15 mV below to 30 mV above the setting.

| Verdict | Then |
| --- | --- |
| **4.37 V CHARGE PROVEN** and 94 to 96 % at rest | the theory holds; 4.37 V can be offered on request |
| 4.37 V CHARGE PROVEN, another percentage | the measured value counts, not the theory |
| NOT PROVEN | the log first, before any repeat |
| NO HOLD: above 4.400 V | no higher setting, and none at 4.37 V; River's own charging stays off until somebody has looked |
| ENDED EARLY, WARM AFTER THE CHARGE, FAILED | as in [the record before](riverX18-95.md#pass-and-fail) |

A real 100 % means 4.38 V at rest on this table. This charge is not expected to reach it.

## Files

| File | SHA-256 |
| --- | --- |
| `build/riverX18-100/charge.sh` | `543a5400308187e1df636a05dde4ad40b6687efc9fe5f69d1584af1ad2a6238f` |
| `build/riverX18-100/phone.sh` | `0baa0930907fdafd8c2a284f4dd566daa0009a9282d47889bcf750de5c715011` |
| `build/riverX18-100/fast-log.py` | `c2d1ef06a7ac40696795e7502e988b1a5a0ee3dd649964057d09a8e8229a84f3` |
| `build/riverX18-100/start.py` | `4f99368a8a7176296f04a716fdcafc5034b38058fe22065164f8cccdffdfff2c` |
| `build/riverX18-100/qcom_smbx.ko` | `19c9de58632d1bf612ab693c60e4ecfb499b17b7c894e275c269d7965ac481dc` |
| `build/riverX18-100/driver/qcom_smbx.c` | `0ff062c402ccfd330d98e6e9a4395add7f9e133dbe86e026761396375e6fb219` |
| `tests/river-x18-100/verdict.py` | `9a54fc03d2cae1a461ac8dc27502a11faf08bd4d992c608a8fd2ead614757308` |
| `tests/river-charger/watchdog-cutoff/river-wdog-cutoff-phone.sh` | `c9cda3b4796145aedcd72d814c3f9ad72b027246de8c779bc3c87dc42228687b` |
| `tests/river-x18-ceiling/verdict.py` | `81e6d8da31bb97d5af6ba92d15c4df6e9af41a4e334927dbac3c9988feb68d01` |
| `tests/river-charger/ceiling/analyse_ceiling.py` | `78ac02e593aa1a032e3e244467db380a8ac7f74f8c6edf363a65fb893e29c679` |
| `build/river-charger/supervised-trial/check-preflight.py` | `6456f4b9ac544d86c648b735dad9ce734c8a1e1bfe3636e1194d94492f3b6b06` |

`charge.sh` refuses the charge until the `Approval:` line starts with "approved", the `Rehearsal:` line with "passed", and every file matches this table.

## Tests on the PC, 2026-12-28

`test_float.py`: 23 voltage scenarios with the complete driver, 10 broken drivers noticed. `test_phone.py`: 71 on a made-up phone. `test_pc.py`: 8 groups. The rehearsal on River is still to come.

## Way back

`build/riverX18-100/charge.sh back`: script ended, driver out, registers read and compared, River's own charging on again, at its 92 %. It also works after a restart of River.
If it says `SETTINGS DIFFER` and register `1070` reads `4d`, left by a hard end: `sudo river-charging on` on River. The 92 % driver sets its own value and puts back `3c` when it stops.
A second reading by somebody who did not write the kit (2026-12-28) found no way above 4.400 V; `back` after a restart and the lowest start were changed after it.
