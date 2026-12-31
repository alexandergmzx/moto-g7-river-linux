# Charging River

River charges by itself under Linux, on the kernel riverX18, since 2026-12-24 from a PC and since 2026-12-31 from wall chargers. Plug it in; nothing has to be started.
This is about one Moto G7 with its own charger driver. Nura's own kernel has none: there only [Motorola's fastboot](river-fastboot-topup.md) charges.

## What to plug in

| In the socket | Into the battery | State |
| --- | --- | --- |
| USB-C wall charger that offers 3 A at 5 V | up to 2 A | tried with one, a Dell of 65 W. Another by Motorola gives the same signs |
| Another plain wall charger | 0.3 A | not tried |
| PC that is awake | 0.3 A | in use since 2026-12-24 |
| PC that sleeps or is off | nothing | |
| Quick Charge charger that raises the voltage, or one that River is not sure about | nothing; the phone runs from it | not tried |

A charger's watts say little here: River takes 5 V only, so a 65 W and a 15 W charger are the same to it if both offer 3 A at 5 V.

## What happens

1. For about a minute River only looks: at the charger, and at the battery's voltage at rest.
2. It begins at 0.3 A and goes up through 0.5, 1 and 1.5 to 2 A, about 20 s each, while the battery takes it. A cool or fuller battery stays lower.
3. Then the voltage is held and the current falls, slowly. From about half full to 90 % took 85 min on 2026-12-31.
4. At 0.12 A, about 92 %, it ends. It begins again when the battery is down to about 80 % (4.13 V at rest), or below 4.18 V after the cable was out.

Unplugging at any time is fine. The phone stays awake while it charges. It may be used meanwhile; at a wall charger it takes less from 41 °C in the battery and pauses above 43 °C.

## Looking and switching

    sudo river-charging status      # what it does and why, current, faults
    sudo river-charging off         # off now, and over restarts, until: on
    sudo river-charging on
    sudo river-charging limit 75    # a lower end, at 0.3 A everywhere; limit 92 goes back

The line `why:` in the status:

| It says | Meaning |
| --- | --- |
| `wall charger, 2000 mA step` | charging; the step is the most it asks for, the battery may take less |
| `... mV at rest is enough` | full enough. Not an error |
| `measuring the voltage at rest`, `the battery settles` | begins within about 2 min |
| `not a PC port, or the PC sleeps` | a sleeping PC, or a charger that River does not accept |
| `battery at ... C, starts between ...` | too warm or too cold to begin |
| `until the cable is plugged in again` | too many interruptions: unplug, wait a few seconds, plug in |
| `battery below 3.40 V` | too empty: [Motorola's fastboot](river-fastboot-topup.md) |
| `by "river-charge stop"` | switched off by hand: `sudo river-charging on` |

## When it does not charge

1. `sudo river-charging status`. Most answers are in the table above.
2. Unplug, wait ten seconds, plug in again.
3. **A fault** keeps charging off until somebody has looked; a restart does not clear it. Read it with `sudo river-charge faults`. If the reason is understood: `sudo river-charge faults clear`, then `sudo river-charging on`.
   After a crash or a forced restart during a charge a fault is normal: "did not end in an orderly way".
4. **`COULD NOT VERIFY CHARGING OFF: PULL THE CABLE`** means what it says.

## What watches over it

Two programs look every 5 s, and the second only ever switches off. Without a sign of life the driver stops after 20 s, and the chip by itself after about 136 s. The voltage is held by the chip, not by a program.
Limits, tests and the way back: [record](../../devices/river/approvals/riverX18-wall.md). The driver's source: [patches](../../patches/charger/README.md). Files and undo: [fixes](../../devices/river/fixes/README.md#automatic-charging-2026-12-31).

## Not yet

- The end by itself has been seen at a PC only. At the wall charger the cable was pulled at 90 %, shortly before it.
- River switched on, or restarted, while it is at a wall charger.
- Faster charging from a PC, an end at 90 %, more than 2 A, and charging while switched off: [worklist](../../devices/river/worklist.md).
