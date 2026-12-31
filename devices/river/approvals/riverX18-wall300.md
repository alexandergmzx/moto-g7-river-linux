# River: a first charge from a wall charger on riverX18, 300 mA

Approval: approved 2026-12-28 by Alexander, for one charge from the laptop, once the look has passed and the rehearsal has passed; the scripts that accept `1308` = `02` approved 2026-12-30
Rehearsal: not passed 2026-12-29, nothing charged ([below](#first-rehearsal-2026-12-29))
Outcome: pending

**Not run.** The [fast charge at the Dell](riverX18-dell-fast.md) and the [installed wall charging](riverX18-wall.md) of 2026-12-31 took its place.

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
| Start | 3.85 to 3.98 V at rest, battery 17 to 30 °C, board at most 34 °C |
| Planned end | 4.15 V, 30 min or 150 mAh, whichever comes first (the script accepts at most 60 min and 300 mAh) |
| Voltage | off above 4.20 V; the chip's own setting is 4.20 V |
| Current | off above 450 mA |
| Temperature | as today's charge: battery 15 to 35 °C, at most 4 °C above its start, 1.5 °C in 5 min for each sensor, board 38 °C, no sensor missing, stuck or jumping |
| Afterwards | 5 min of rest voltage |

## Steps

Best begun at 3.85 to 3.95 V: from the upper end the 4.15 V may be reached after 10 to 15 min (estimate).

Alexander stays with River the whole time, about 45 min: **only the hand on the cable can cut the charger off**, at River, not the wall socket's switch. No sound, no vibration, no restart.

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

After an end that was not planned River's own charging stays off until somebody has looked: cable out, `start.sh back`. After a restart of River `back` cannot work: cable out, then `sudo river-charging on`.

## Pass

Charging from the charger at about 290 mA, ended as planned, off verified, no alarm in the rest, settings and own charging back. Then the daily controller could accept
this kind of charger; that is a change of the controller with its own yes. More than 300 mA needs a new driver from the desktop.

## Open before it may run

- [x] The look: this charger reads `1308` = `02`, not `08` (2026-12-29).
- [x] `phone.sh` accepts `02`, with the extra signs named under the first rehearsal (2026-12-30). A fifth reading by somebody else found nothing that must be mended; four small points are mended with tests: the PC's data lines are looked at for every type and before the offer, and the PC cable is checked again just before River's own driver goes out.
- [x] The new versions' checksums, entered with Alexander's yes (2026-12-30).
- [ ] Does a PC-less session keep Wi-Fi up with the screen dark? It did for the minutes of the first rehearsal; a whole charge is still to be seen.
- [ ] `/tmp` is lost if River restarts: the logs are read out before anything else.
- [x] A second reading of both scripts, by somebody who did not write them (2026-12-28). Mended after it: the driver could be unloaded at the charger on two ways, the battery was checked only after River's own charging was off, and after a stop for good the call to pull the cable came after 5 min of rest.
- [x] A third reading (2026-12-28), three more mended: the call to pull came late when the charger itself was at fault, a rehearsal stopped early counted as passed, and the voltage was judged without the charge current.
- [x] A fourth reading (2026-12-28), two more mended: trouble at the charger during the rest was ignored, and a bad charger during the wait was reported only after 10 min. Both mends read again, nothing left that must be mended. The checksums below are of these versions, entered with Alexander's yes.
- During a session nobody types `river-charging on` or `off`: with a charger connected both could take the driver out.
- "Not attached" on the data lines does not prove that there is no PC, only that none talks. The current stays at most 500 mA at 5 V either way.
- After any call to pull the cable the charger does not go back into River: the driver is unloaded 5 s later. Only the PC cable; a new try starts anew.

## First rehearsal (2026-12-29)

The first start was refused at 3.984 V at rest, just above the limit of 3.98 V. In the second the charger read `1308` = `02`, and the script accepts only `08`: it said so after about 20 s and called for the cable.
With the cable out it unloaded the driver; charging stayed off throughout. The way back works, and Wi-Fi held without a PC cable.

**Before the next try:** accept `02` as well, only together with the 3 A offer, "identified", Quick Charge off, no over-voltage and no PC on the data lines, because a PC port once read `02` too (2026-12-15).
That changes the script: new tests, another reading, new checksums with Alexander's yes.

## Files

| File | SHA-256 |
| --- | --- |
| `build/riverX18-wall300/phone.sh` | `80fd651bef8f99b09440428f89e906f5c5f9a8f4cbe4dd6211ef2110cb3b4c26` |
| `build/riverX18-wall300/session.sh` | `6a0373bb39b8bf81259c18acc582794a839620a3e917706df56778003cb8c65e` |
| `build/riverX18-wall300/start.sh` | `9d0ed780c3eb3b5407b2c63dbec786d7516c043bb40c267cf8c10c9682cd34ae` |

Tests: `tests/river-x18-wall300/test_phone.py` and `test_session.py`, on the made-up phone.
