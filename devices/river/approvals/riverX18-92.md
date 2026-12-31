# riverX18: charging by itself to about 92 %

Approval: approved by Alexander on 2026-12-27: take the 75 % files off, run the trial, and if it passes install it, do the two restarts and the first whole charge to about 92 %.

The [automatic charging of riverX18](riverX18-charging.md) with a higher end: about 92 % instead of about 75 %, at the 4.33 V setting that [one charge has shown](riverX18-95.md#outcome-2026-12-27).
Parts, failure table and way back are those of [riverX15](riverX15-charging.md); this page has what differs.

**Since 2026-12-31 a newer set is installed**, which also takes [wall chargers](riverX18-wall.md); what this page says about the PC and the end at about 92 % still holds.

## What differs

- **The driver** is the one with a selectable voltage, tested in that charge. It is a file of its own; the kernel's own driver stays where it is and as it is.
- **`river-charging limit 75`** goes back to today's stop, `limit 92` forward again. It changes nothing that was switched off, stopped or in fault. riverX15 always stops at about 75 %.
- **The end:** the chip holds 4.356 V, the current falls, and the controller ends the charge at 120 mA. It starts again below 4.13 V at rest (about 80 %), after a new plug-in below 4.18 V.

| Limit | Up to a reading of 4.20 V | Above it |
| --- | --- | --- |
| Battery | 38 °C, as today | **35 °C** |
| Four board sensors | 43 °C, as today | **38 °C** |
| Start | 37 °C | 33 °C from 4.05 V at rest |
| Fast warming, a jump, sensors 8 °C apart | not judged | **a pause** |
| A sensor that stands still for 20 min | not judged | **a pause**. The battery's only if the board moved by 1.5 °C meanwhile: in a steady room it does stand still. A board sensor at the same value again: a fault |
| Voltage | | off at 4.370 V, twice in a row; the driver's own stop at 4.38 V |
| One charge at the 4.33 V setting | 24 h, 3000 mAh in all | 8 h, 900 mAh of these |

At the 4.20 V setting one charge keeps its limits of 3 h and 900 mAh.

- **Warmth is a pause, never a fault below 43 °C.** Then 10 min off, after repeated pauses 20, 40 and 60 min. "6 °C warmer than at the start" now compares with a start that is not hours old.
- **The guard's count of one charge** begins anew after the controller's own stop, when the battery is found full enough, after a change of the limit, and when the battery was used down
  by 60 mV at rest (90 mV if the phone went to sleep right after the charge). What the battery gives in between is taken off. Without that, a cable pulled at 80 % every day added up to a fault on the third day.
- **After 15 h without an end** (a weak port) the controller waits for the cable to be plugged in again; no fault. The guard's 24 h are a pause too, its mAh limits are faults.

Not part of this: 95 or 100 %, wall chargers, a start from below 3.40 V.

## Phone tests

`build/riverX18-92/charging.sh COMMAND`, phone on this PC's USB port, nobody needed. First `build/riverX18-charging/charging.sh remove`: today's files go, charging is off until `enable`.

| | Command | What it answers |
| --- | --- | --- |
| 1 | `try` | from `/run`, nothing enabled, about 30 min, from 3.85 to 4.04 V at rest: as on riverX18, and the limit changed to 75 % and back during a charge |
| 2 | `enable`, then `restart` | installed and running; an orderly restart in the middle of a charge |
| 3 | `crash` | an emergency restart during a charge: off, a fault, no driver; on again once the fault is cleared |
| 4 | the first whole charge | watched from the PC: ends by itself at about 92 %, no fault, and the count above 4.20 V, which was only estimated so far |

Off unless passed. Way back: `river-charging limit 75`, or `charging.sh remove` and the files of riverX18-charging.

## Outcome (2026-12-28)

| Step | Result |
| --- | --- |
| `try` | **Passed**, the third start. The first stopped because the screen was on and took most of the current; the second refused to start because of a folder the first had left. About 292 mA, controller and guard killed once each, a sleep, limit 75 and 92 changed during a charge |
| `enable` | Installed and running, limit 92 |
| `restart` | **Passed**: an orderly restart in the middle of a charge; charging was off when the phone came back, driver loaded again 14 s after the start |
| `crash` | **Passed**: an emergency restart during a charge; charging off, a fault, no driver. On again after the fault was cleared |
| The first whole charge | **Passed**: from 4.034 V at rest, ended by itself at 117 mA and 4.355 V after 2 h 15 min, about 582 mAh, at most 26.7 °C, no fault. 4.275 V after half an hour of rest, about 92 % by the voltage |

## Tests on the PC

In `tests/river-x18-92/`, 2026-12-27, all passed: the driver step, the guard's rules, the units under a real systemd on made-up files, and the controller with the guard on a made-up battery that behaves as
measured. [`charge-to-92.csv`](../../../tests/river-x18-92/charge-to-92.csv) has the 903 readings of the real charge; played back, it ends where it ended on the phone, and a sensor frozen in it is noticed.
In copies with one protection taken out each, a test fails every time.

Two independent reviews. Mended after them: a change of the limit could switch on what was stopped, or leave 75 on file with the higher voltage loaded; faults from cables pulled early every day,
from a very long charge and from a battery sensor in a steady room; endless short charges in warm weather.

**Only estimated:** the charge above 4.20 V (about 550 mAh of the 900 allowed). A `limit 75` from about 20 % would still meet the 3 h and 900 mAh of today's setting: a fault, charging off.

## Files

| File | SHA-256 |
| --- | --- |
| `build/riverX18-92/SHA256SUMS` | `edd07d8b84ce3a6709f2055bfe228fc345ce4b68481dca43abece2ea597341f0` |
