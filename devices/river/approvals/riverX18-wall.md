# River: automatic charging from wall chargers, up to 2 A, on riverX18

Approval: approved 2026-12-31 by Alexander: installed and tested on River, up to 2000 mA at wall chargers, with nobody at the phone and the limits below
Rehearsal: none beside the kit's own steps below

Alexander chose on 2026-12-31 to have this built before another try at 3000 mA. It adds wall chargers to the [automatic charge from a PC](riverX18-92.md), whose units, limits and commands stay. Its driver ran at [the Dell](riverX18-dell-fast.md#outcome-2026-12-31) that day, up to 2.01 A.

## What River then does

| In the socket | Charge |
| --- | --- |
| A PC that is awake | 300 mA, as before |
| A wall charger with the USB-C offer of 3 A | 300, 500, 1000, 1500, 2000 mA, about 25 s a step, as far as the battery takes it |
| Another plain wall charger (type DCP) | 300 mA |
| A charger that River is not sure about, Quick Charge, more than 5 V | none; it only feeds the phone |

The end stays the same: the voltage that the chip holds at the 4.33 V setting, then 120 mA, about 92 %. It starts again below 4.13 V at rest. The limit of 75 % uses the older driver without steps: 300 mA everywhere.

A charge that breaks off at a step above 500 mA, or a charger that goes away within 2 min of such a step, goes on one step lower until the cable is plugged in again. Three refused steps have the same effect.

## Outcome, 2026-12-31

- **Installed.** The steps at the PC passed: charges, both programs killed, a sleep, the limit changed, a restart and an emergency restart in the middle of a charge.
- **At the Dell it started by itself**, about a minute and a half after the cable went in, from 3.885 V at rest and 26.7 °C. It climbed through every step to 2000 mA in about 2 min: 1.77 A into the battery there, in the voltage that the chip holds.
- 749 mAh in 85 min, without an interruption: 1.3 A after 6 min, 0.8 A after 20, 0.4 A after 45, 0.18 A at the end. The battery stayed between 25 and 29 °C. Part of the time the phone was in use over Wi-Fi.
- **Alexander ended it by hand at 90 %**, a little before its own end, and declared the function done. Charging went off at once, no fault; five seconds later the PC was accepted.
- Not seen at a wall charger: the end by itself, at 120 mA. It is the same rule, unchanged, that ended the charge at the PC on [2026-12-28](riverX18-92.md#outcome-2026-12-28), and the current fell towards it in the same way.

## Limits at a wall charger

| | Limit | Who |
| --- | --- | --- |
| Battery | start 17 to 40 °C; one step down from 41 °C; off for a while above 43 °C; a fault above 45 °C | controller |
| | off for a while above 43.5 °C or below 15 °C | guard (controller: below 16 °C, before the driver's own stop for good at 15 °C) |
| Board, four sensors | one step down from 50 °C | controller |
| | off for a while above 55 °C | guard |
| Current | the step plus 10 % and 100 mA (150 mA) | controller, driver (guard) |
| Voltage | a fault above 4.37 V twice; off for good above 4.38 V | both; driver |
| One charge | 2900 mAh or 15 h; 3000 mAh or 24 h | controller; guard |
| The program dies | off after 20 s; the chip's own timer after about 136 s | driver; chip |

Not used at a wall charger: the limits on how far and how fast a sensor rises, on jumps and on the difference between battery and board. 1 to 2 A warm the board first. At a PC they all stay.

Nobody has to be at the phone. The chip's own timer is the only stop if the whole phone hangs.

## Known gaps

- A phone that starts at a wall charger has Quick Charge on until the driver is loaded, about 20 s. The Dell does not speak it; what another charger does is not known.
- Input voltage and current are never read.
- Tried with one charger. The borrowed Motorola charger reads the same signs.

## Tests on the PC

- `tests/river-x18-wall/test_wall.py`: 23 cases of the controller, 12 of the guard, and 23 rules taken out one by one, each noticed.
- The tests of the installed set, unchanged, against this one (`X15C_PHONE`, `X15C_CHARGE`, `RIVER_CHARGE` name the folder). One case fails on purpose: it expects the driver's old load line, and this one adds `river_current_max_ma=2000`.

A reading by somebody who did not write it found six faults, two of which could have blocked charging without need (a cool battery at a high step; mAh counted too high in use). All are mended, five with a test that needs the mend, the lock between guard and controller with one of its own.

## Steps on River

1. `build/riverX18-92/charging.sh remove`, then `build/riverX18-wall/charging.sh try` at the PC, about 30 min, nobody needed: a charge, both programs killed, a sleep, the limit changed, off. Rest voltage 3.85 to 4.04 V before it.
2. `enable`, `restart`, `crash`, at the PC.
3. One charge at the Dell from below 4.0 V at rest: it starts by itself, climbs, ends by itself. Then the cable back into the PC. Two cable moves.
4. In passing: the phone in use at the Dell, a restart at the Dell.

Passed when every step says so, the charge at the Dell reaches at least the 1000 mA step and no fault stands. On 2026-12-31 all of this was so; step 3 was ended by hand.

## Way back

`build/riverX18-wall/charging.sh remove`, then `build/riverX18-92/charging.sh enable`. At once and without a PC: `sudo river-charging off`.

## Files

Made by `tests/river-x18-wall/prepare.py` from the installed set. The programs and units as installed are in `devices/river/fixes/charging/`. All sums are in `build/riverX18-wall/SHA256SUMS`, whose own sum is

    466f08ae7f7fbbeee30ffd878216d4ff9b146367ef19884ec1c7ef9e3c25b103
