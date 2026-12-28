# River: a first charge from a wall charger on riverX18, 300 mA

Approval: pending. **Draft**, waiting for the result of [the look](riverX18-wall-look.md)
Rehearsal: pending
Outcome: pending

Step 2 of [the wall charger research](../../../docs/research/river-turbopower.md). The borrowed charger (Motorola MC-681N, original cable), from the laptop. No build:
the installed driver, 300 mA into the battery and at most 500 mA from the charger, as in every daily charge.

## Question

Does River charge from a wall charger as it does from a PC, and does it stop by itself with no PC there to give permission?

## What is new

- **No PC.** The PC's permission is gone. In its place the script looks at the charger every 5 s: the expected type, identified, Quick Charge off, no over-voltage.
  The driver's own dead-man stays: it ends a charge 20 s after the last confirmation, and the chip's timer comes after that.
- **The order of the cables.** Unloading the driver, or a stop for good by the driver, puts the handover setting back, which has Quick Charge **on**.
  So the driver is loaded with the PC cable in, stays loaded while the charger is connected, and is unloaded only when the cable has been out for 5 s.

## Limits

| | This charge |
| --- | --- |
| Start | 3.85 to 4.00 V at rest, battery 17 to 30 °C, board at most 34 °C |
| Planned end | 4.15 V, 30 min or 150 mAh, whichever comes first (the script accepts at most 60 min and 300 mAh) |
| Voltage | off above 4.20 V; the chip's own setting is 4.20 V |
| Current | off above 450 mA |
| Temperature | as today's charge: battery 15 to 35 °C, at most 4 °C above its start, 1.5 °C in 5 min for each sensor, board 38 °C, no sensor missing, stuck or jumping |
| Afterwards | 5 min of rest voltage |

## Steps

Best begun at 3.85 to 3.95 V: from 4.00 V the 4.15 V may be reached after 10 to 15 min (estimate).

Alexander stays with River the whole time, about 45 min: **only the hand on the cable can cut the charger off.** No sound, no vibration, no restart.

1. PC cable in, riverX18, no fault, own charging on. Both scripts to `/tmp/wall300/` on River.
2. Alexander starts it with the PIN:
   `build/riverX18-wall300/start.sh dry`, later `start.sh run`. At its end systemd runs `river-charge-off`, which only switches off. **Not** `river-charge-driver out`: that may unload the driver at the charger.
3. The log says `READY`: PC cable out, 10 s, charger in. It begins after 30 s of the same charger; within 10 min or not at all.
4. The log says `PULL`: cable out, at River. After 5 s the driver goes out and River's own charging comes on again. PC cable in.

The laptop follows `/tmp/river-wall300.log` and `/tmp/x18-ceiling.log` over Wi-Fi. A rehearsal comes first: the same with `dry 180 150 60`, no charging.

## Pull the cable out when

- River restarts by itself: at once. Its driver is not loaded then;
- the log says `STOPPED`, `REFUSED`, `ALARM` or `COULD NOT VERIFY`, or the Wi-Fi log stands still for 1 min;
- anything is hot, smells or makes a noise.

After an end that was not planned River's own charging stays off until somebody has looked: cable out, `session.sh back`.

## Pass

Charging from the charger at about 290 mA, ended as planned, off verified, no alarm in the rest, settings and own charging back. Then the daily controller could accept
this kind of charger; that is a change of the controller with its own yes. More than 300 mA needs a new driver from the desktop.

## Open before it may run

- [ ] The look: does this charger read `1308` = `08`? The script takes only that (`WALL` in `phone.sh`).
- [ ] Does a PC-less session keep Wi-Fi up with the screen dark? Seen today with the PC cable in, not without.
- [ ] `/tmp` is lost if River restarts: the logs are read out before anything else.
- [x] A second reading of both scripts, by somebody who did not write them (2026-12-28). Mended after it: the driver could be unloaded at the charger on two ways, the battery was checked only after River's own charging was off, and after a stop for good the call to pull the cable came after 5 min of rest.

## Files

| File | SHA-256 |
| --- | --- |
| `build/riverX18-wall300/phone.sh` | `b6961ad9a05503f4c10a11a03e95c96eb37873bab528cd6dca2bb08ed94f38a7` |
| `build/riverX18-wall300/session.sh` | `ebf95c2bf8948a7a63c7b06d68d1a33d1fa2652f12a303a68c84e94c78ce3d6b` |

Tests: `tests/river-x18-wall300/test_phone.py` and `test_session.py`, on the made-up phone.
