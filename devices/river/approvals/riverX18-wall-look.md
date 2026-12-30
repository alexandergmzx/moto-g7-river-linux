# River: a look at a wall charger on riverX18, no charging

Approval: approved 2026-12-27 by Alexander, for one look without charging, from the laptop
Rehearsal: on the PC only, 2026-12-27: 62 cases under dash and BusyBox ash passed. Not on the phone
Outcome: **passed 2026-12-29**; but the charger reads `1308` = `02`, not the expected `08` ([below](#outcome-2026-12-29))

Step 1 of [the wall charger research](../../../docs/research/river-turbopower.md#steps-each-with-its-own-record-limits-and-yes).
Charger: Motorola MC-681N (5 V 3 A; also 9, 11, 15 and 20 V) with its original USB-C to USB-C cable.
The charger is borrowed, so every test with it runs from the **laptop** (said by Alexander, 2026-12-27). Nothing here needs a build.

## Question

What does River's chip detect at this charger, does the charger offer 3 A, and does everything stay quiet with River's daily driver loaded?

## Why the driver stays loaded

Read on 2026-12-27: without the driver `0x1362` is `0c`, Quick Charge **on**, and `0x1360` allows 5 to 9 V (`08`, read on riverX12). The driver turns Quick Charge off.
So River's own charging is **not** switched off for this test: `river-charging off` would unload the driver. No charge can start, for three reasons:

- the battery is above 4.10 V (checked by the program), a charge starts only below 4.08 V;
- the controller wants an awake PC on the port;
- it refuses a detected wall charger (`0x1308` & `68`).

The chip has no USB PD, the usual way to ask this charger for more than 5 V.

## Not measured: the voltage

Reading the USB voltage [restarts the input](river29-watchdog-cutoff.md#the-dropout-test-that-decided-them), so the program never does.
5 V is concluded from Quick Charge off, no PD, and no over-voltage flag. A USB-C meter between charger and phone would measure it. `voltage_now` of the Type-C port is a nominal value, not a measurement.

## Steps

1. PC cable in, riverX18, no fault standing. `look.sh` is copied to `/tmp`; `look.sh check` must say `FIT`.
2. Alexander starts it with the PIN; it runs on the phone by itself for 10 min, with sleep blocked:
   `sudo systemd-run --unit=river-wall-look --collect -p RuntimeMaxSec=700 systemd-inhibit --what=sleep:idle --mode=block --who=river --why="wall charger look" sh /tmp/look.sh run 600`
3. 20 s with the PC cable. Cable out, **10 s wait**.
4. Charger into the wall, its cable into River, 2 min. Hand on the phone now and then.
5. Out, 10 s wait. The cable's other side up, 1 min. Out, 10 s wait. PC cable in.
6. Read `/tmp/river-wall-look.log`, then `river-charging status`: no new fault, charge enable 00.

No sound, no vibration, no restart. The laptop can follow over Wi-Fi if both are in the same network.

## Pull the cable out when

- the log says `PULL-OUT` (charge enable not 00, over 50 mA into the battery, Quick Charge on, over-voltage, battery 35 °C, board 40 °C, a sensor missing);
- anything is hot, smells or makes a noise. The program only reads: **it cannot switch the charger off**, the hand on the cable does.

## Reading the result

| Seen | Meaning |
| --- | --- |
| `offer=3.0A`, `1506` low digit 2 | the charger offers 3 A at 5 V |
| `offer=1.5A` or `default` | less offered: the cable or the charger |
| `1308=08` | found as a wall charger (DCP) |
| `1308=10`, or `1307` bit 0 not set | not clearly found; later steps would have to go by the Type-C offer |
| `1107` | input limit in use, 50 mA per step: `0a` = 500 mA expected |

**Passed:** the same offer in both cable positions, no `PULL-OUT`, no new fault. Then the 300 mA wall charge can be designed; it needs its own yes.
Known: a quick swap of cables [can leave a false fault](../worklist.md), "the chip does not charge, state 7", during a charge. None runs here, and 10 s are waited anyway.

## Outcome (2026-12-29)

Battery 4.27 V, 22 °C. 104 readings with the plug one way round, 53 the other way, the same in both:

| Register | Read | Meaning |
| --- | --- | --- |
| offer, `1506` | 3.0 A, `02` | 5 V and up to 3 A offered over Type-C |
| `1307`, `1308` | `01`, `02` | identified, as "OCP", which Motorola's driver treats as a wall charger like `08` |
| `1362`, `1310` | `08`, `10` | Quick Charge off, no over-voltage |
| `1107` | `0a` | input limit 500 mA, as expected |
| `1042` | `00` | no charging |

No `PULL-OUT`, no new fault, the driver still loaded. So it passes by its own rule. The [300 mA charge](riverX18-wall300.md) accepts only `08`, so it cannot run yet.
The charger went in 5 times before the 10 s of waiting were over; `02` was read then too, so it is not a bad contact.

## Files

| File | SHA-256 |
| --- | --- |
| `build/riverX18-wall-look/look.sh` | `a3ea127a6709ae596f03abd7f980f1f145130a7a7a2029b1aa3884348d878895` |
| `tests/river-x18-wall-look/test_pc.py` | `01413e7d87de2dd94add2567b6504a40e04ea9aace3b6a568f672af4dff5e948` |

## Way back

Nothing to undo: cable out, `sudo systemctl stop river-wall-look`. `/tmp` is empty after a restart.
