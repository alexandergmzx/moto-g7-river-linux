# River: one fast charge at a Dell wall charger, as high as the battery takes it

Approval: approved 2026-12-31 by Alexander, for one charge at the Dell LA65NM190 with nobody beside the phone, after a rehearsal at the PC
Rehearsal: passed 2026-12-31, at the PC: 292 mA through the new driver, the 500 mA step refused there as it should, all put back
Outcome: passed 2026-12-31: up to 2.01 A into the battery, 28 minutes above 1 A, 878 mAh in 40 minutes, ended as planned

It follows [the look at this charger](riverX18-dell-look.md), which found 3 A on offer both ways round, and replaces [the charge in steps](riverX18-steps.md), whose own rules would have ended it early on this battery.
Before it, River had never taken charge current from a wall charger under Linux.

## Question

How much current does River's battery take from a 5 V, 3 A wall charger, which step stops it, and does more than 1 A hold for 30 minutes?

## How it goes

1. PC charging is paused and the low-battery guard held. The battery is lowered and warmed by processor load at the PC: the lower its rest voltage and the warmer it is, the more current it takes.
2. PC cable out, Dell in. After 30 s of the same charger it charges at 300 mA, then 500, 1000, 1500, 2000, 3000 mA, 60 s a step.
3. It goes up while the reading is below 4.335 V and at least 80 % of the step really comes. Otherwise it stays, in the voltage that the chip holds (4.356 V at the 4.33 V setting), and goes up again when there is room for a minute.
4. End after 40 min or 1200 mAh, then 5 min of rest voltage. Then the Dell out and the PC cable in. PC charging stays paused until it is switched on by hand.

Nothing is installed: the driver of [the wall charger research](../../../docs/research/river-turbopower.md) is loaded from `/run` for this session.

## Expected

Current = (4.356 V - rest voltage) / resistance, with 0.38 to 0.46 ohm after a minute at 24 °C and 0.24 to 0.27 ohm at 39 °C, all measured on discharge or at 0.3 A.

| Rest voltage at the start | Minutes above 1 A, of about 37 |
| --- | --- |
| 3.80 V | 20 to 31 |
| 3.77 V | 28 to 37 |

The 1500 mA step is expected to be the top, 2000 mA with a warm battery. 3000 mA needs about 0.15 ohm and is not expected.

## Outcome, 2026-12-31

**River charged from a wall charger under Linux for the first time.** 878 mAh in 40 min; at the 300 mA from a PC the same takes about 3 hours.

| Step | Flowed into the battery | Reading at its end | Input limit in effect |
| --- | --- | --- | --- |
| 300 mA | 0.29 A | 3.86 V | 500 mA |
| 500 mA | 0.49 A | 3.93 V | 700 mA |
| 1000 mA | 1.00 A | 4.07 V | 1200 mA |
| 1500 mA | 1.51 A | 4.20 V | 1700 mA |
| 2000 mA | 2.0 A for about 4 min, then falling | held at 4.356 V | 2200 mA |

| Minute | Current | Battery | Warmest board sensor | Charged |
| --- | --- | --- | --- | --- |
| 5 | 2.01 A | 31.0 °C | 34.0 °C | 80 mAh |
| 10 | 1.91 A | 31.3 °C | 34.3 °C | 244 mAh |
| 20 | 1.43 A | 29.3 °C | 31.8 °C | 523 mAh |
| 30 | 1.04 A | 27.3 °C | 29.2 °C | 729 mAh |
| 40 | 0.75 A | 25.9 °C | 27.4 °C | 876 mAh |

- **More than 1 A: 28 min** (1682 s), without a break. Over the 30 min after the 1500 mA step the mean was 1.5 A.
- **The battery sets the current, not the charger.** It started at 3.78 V at rest and 34.7 °C. The top was 2000 mA: 3000 mA would have needed about 4.59 V, and the driver allows it only below 4.25 V.
- The input limit followed every step: the Dell gives what the 2000 mA step asks for. Input voltage and current were not measured.
- The held voltage at up to 2 A reads the same as at 0.3 A: 4.351 to 4.357 V, at least 23 mV below the driver's stop.
- **Heat was no question.** During the charge the battery cooled from 34.7 to 25.9 °C; from the 2000 mA step on, the board was never above 34.4 °C. A battery kept warm would have taken more for longer.
- No pause, no odd look, no step down by the driver. Charging off was verified.
- The charger switches at `0x1150` = `08`, not Motorola's `0f`; the chip showed no heat (`die=00`).
- At rest: 3.777 V before; 4.091 V at 6 min after the end, still falling, so an upper bound. A reading at 30 min was given up for other work on River.
- Afterwards the driver was out, the limits low (`1061` = `14`, `1370` = `0a`) and no fault stood; PC charging and the low-battery guard were switched on again.

## Limits

| | This charge | Where |
| --- | --- | --- |
| Start | 3.55 to 3.96 V at rest, battery 15 to 40 °C, board at most 48 °C | script |
| Battery | one step down from 42.5 °C (not below 1000 mA), end at 44 °C; 45 °C | script; driver |
| Board, four sensors | one step down from 52 °C, end at 55 °C | script |
| Voltage | off above a reading of 4.380 V; 4.40 V | driver; script |
| Current | off above the step plus 10 % and 100 mA; 3000 mA only below 4.25 V | both; driver |
| Charger | off when it is not a 3 A wall charger twice in a row; at once for over-voltage or Quick Charge | script |
| Time | off 20 s after the script's last sign; the chip's own timer after about 136 s | driver; chip |

These rules stay in the script too: a sensor or register that does not read three times, no round for 15 s, three discharge readings in a row, the same gauge values 12 times, a changed current or voltage setting, no current after 60 s, under 80 mA for 10 min, the charger's own end.

## Waived by Alexander for this charge

- The rehearsals at the charger itself; somebody beside the phone.
- The rule that a step needs a prediction below 4.28 V, and the end at 4.30 V.
- The limits on how fast and how far a sensor may rise, on jumps, and on the difference between battery and board.
- The battery rule's 3.80 V before a hands-on round.
- One odd look no longer ends the charge. A pause by the driver is confirmed again, at most three times; a step down by the driver is written down and climbed again.

## Rehearsal, at the PC, no hands

`start.sh rehearse`: the driver in, armed, 20 s of waiting; the whole script without charging; then 100 s at 300 mA from the PC, where the driver has to refuse the 500 mA step; charging off, rest, driver out.

Passed when both parts say `ended TIME-LIMIT` and `rest complete`, the refused step is in the log, and afterwards charge enable is off, the limits are low and PC charging is still paused. Register 1362 then reads 08 instead of 0c: with the cable in, this driver leaves Quick Charge off.

## When something goes wrong

| Seen | Then |
| --- | --- |
| `REFUSED` or `ended STOPPED` | charging is off. Dell out, PC cable in; the log says which rule |
| `COULD NOT VERIFY CHARGING OFF`, `PULL THE CHARGER'S CABLE OUT NOW` | Dell out at the phone at once |
| River does not answer over Wi-Fi | nothing to do: River ends the charge by itself |
| River restarted | Dell out, PC cable in, then `build/river-dell-fast/start.sh back`. Not `river-charging on` before it: the chip may have kept high limits |

## Files

Made by `tests/river-dell-fast/prepare.py` from the recorded kit of the charge in steps.

| File | SHA-256 |
| --- | --- |
| `build/river-dell-fast/phone.sh` | `fd1a481b657174c678b85dcd44a17a50dd5d57f7610ef91e8b514c26b220e52e` |
| `build/river-dell-fast/session.sh` | `77692541b83ccfcee66a392e1757a35d3aea8d22e8905645c2c7d7e9d459248a` |
| `build/river-dell-fast/qcom_smbx.ko` | `efd1206f3ce0dcc8fb1302e728d109f44a92384985ece4c6af20a51f2bdd81e9` |

Tests: `tests/river-dell-fast/test_phone.py` (the charge) and `tests/river-dell-fast/test_session.py` (the session), on a made-up phone.
