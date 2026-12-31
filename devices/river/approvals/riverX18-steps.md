# River: charging from a wall charger in steps of more current

Approval: pending
Rehearsal: pending
Highest step allowed: 0 mA
Outcome: not run; replaced by [the fast charge at the Dell](riverX18-dell-fast.md), which passed on 2026-12-31

Steps 3 and 4 of [the wall charger research](../../../docs/research/river-turbopower.md), with [its driver](../../../docs/research/river-turbopower.md#the-driver-for-more-current-built-2026-12-30-never-run-on-river).
Before it: the [reading test](riverX18-dell-look.md) at the charger used, and the [300 mA charge](riverX18-wall300.md) or its rehearsal at a wall charger.

## Question

How much current does River's old battery take, and what stops it first: voltage, heat, or the charger?

## How it goes

1. As the 300 mA charge: begin with the PC cable in, change to the charger when the window says so, 30 s of the same charger.
2. It charges at 300 mA for 2 min, then 500, 1000, 1500, 2000, 3000 mA, 2 min each, never above the step given at the start.
3. Before each step the voltage of the next one is estimated from what has been measured. **It goes up only when that stays below 4.28 V** (4.24 V for 3 A), battery and board are not warm yet, the charger chip reports no heat, and the current asked for really comes. Above 1 A the chip has to switch at Motorola's 600 kHz (`0x1150` = `0f`), which is read here for the first time.
4. Otherwise it stays at the highest step reached, writes down why, and goes on to its planned end. Then 5 min of rest voltage.

The driver is loaded for this session only. River's own charging and its driver stay as they are and come back at the end.

## Limits

| | This charge |
| --- | --- |
| Start | 3.80 to 3.92 V at rest, battery 17 to 28 °C, board at most 34 °C |
| Planned end | 4.30 V, 30 min or 600 mAh, whichever comes first |
| Voltage | the chip holds 4.33 V as in the daily charge; off above 4.36 V |
| Current | off above the step plus 10 % and 100 mA |
| Battery | 15 to 38 °C, at most 8 °C above its start and 3 °C in 5 min |
| Board, four sensors | at most 40 °C and 5 °C in 5 min; the one beside the charger is among them |
| Sensors | none missing, stuck, jumping, or 8 °C apart from the others |
| Charger | looked at every 5 s: wall charger, 3 A offer, Quick Charge off, no over-voltage, no PC |

The heat limits are wider than at 300 mA, because 1 A in the battery's 0.4 ohm is already 0.4 W. Motorola allows the battery 45 °C.

## Expected

With the 0.42 ohm measured at small currents, 1 A lifts the voltage by about 0.4 V. Then the first session ends its climb at 500 or 1000 mA. If the battery does better at higher current, it goes on.
A low result is a result: it says that the battery, not the driver, sets the speed.

## Pull the cable out when

As in [the 300 mA charge](riverX18-wall300.md#pull-the-cable-out-when). **Somebody stays beside River the whole time**: only the hand on the cable cuts the charger off. If the whole phone hangs, the chip's own timer ends the charge after about 136 s.

After a restart of River during a session: cable out, then `build/riverX18-steps/start.sh back`. **Never `river-charging on` by hand then:** the chip may have kept the high limits, and only `back` looks for them and puts them back.

## Order

1. Rehearsal at the charger, no charging: `python3 build/laptop/window.py steps-dry`.
2. `window.py steps 1000`, then the result is read.
3. Higher only with a yes for the higher step, entered as "Highest step allowed" above.

## Open

- [ ] A reading by somebody who did not write it.
- [ ] Which charger: the Dell after its reading test, or the borrowed one. Each is named here before it is used.
- [ ] The Wi-Fi with the screen dark over a whole session.

## Files

| File | SHA-256 |
| --- | --- |
| `build/riverX18-steps/phone.sh` | `34468ab6b166992de746ccdd9a4628261586086964eb515371293ea4591df9cb` |
| `build/riverX18-steps/session.sh` | `824442d1f27d913153056776d7bc3b54ec3b2e31f352fa646e7ac488320fc0d3` |
| `build/riverX18-steps/qcom_smbx.ko` | `efd1206f3ce0dcc8fb1302e728d109f44a92384985ece4c6af20a51f2bdd81e9` |

Tests: `tests/river-x18-steps/` (105 of the charge, 90 of the session, on a made-up phone) and `tests/river-x18-fast/` (the driver).
