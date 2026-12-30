# River next session (2026-12-30)

Short list for the next time Alexander is available. The plan behind it is the
[feature roadmap](../../docs/feature-roadmap.md), the full list the [worklist](worklist.md), the
results are in the [records](approvals/README.md). Replace this file's contents each time.

The installed default is **riverX18** ([record](approvals/riverX18-daily.md#outcome)), riverX15 the second entry. lk2nd shows no menu: the default starts.
It charges by itself from a PC port to about 92 % ([record](approvals/riverX18-92.md#outcome-2026-12-28)). Rules: [records](approvals/README.md).

## First: the wall charger

The [look](approvals/riverX18-wall-look.md#outcome-2026-12-29) is done. The borrowed charger is at hand only once more, so everything is built, read by somebody else, tested and approved before:

1. [300 mA charge](approvals/riverX18-wall300.md#first-rehearsal-2026-12-29): the scripts that accept the type this charger really has are approved. Left: a passed rehearsal, then the one charge.
2. More current with input limiting and heat steps, in short [steps from 0.5 to 3 A](approvals/riverX18-steps.md): driver and script are tested on the PC only and not approved for the phone ([research](../../docs/research/river-turbopower.md#measured-at-this-charger-2026-12-29)).
3. A reading test without charging at another USB-C charger, a Dell 65 W: prepared and approved ([record](approvals/riverX18-dell-look.md)).

## Without hands, in this order

| # | What | Record |
| --- | --- | --- |
| 1 | One charge with the 4.37 V setting, from the laptop: approved, after its rehearsal | [4.37 V](approvals/riverX18-100.md) |
| 2 | The percentage against the rest voltage, after two rests of 2 hours without a cable | [how it works](fixes/README.md#battery-percentage-that-follows-the-voltage-2026-12-30) |

## With hands

| # | What | Hands |
| --- | --- | --- |
| 1 | A day of ordinary use, then a word on how it feels | none |
| 2 | One real game of SuperTuxKart, with a turn of the screen | 5 min |
| 3 | One WhatsApp call with [the add-on](approvals/river-apps.md#whatsapp-on-a-phones-screen-2026-12-27), with a chat open and with the list open; a video in a chat | about 5 min |
| 4 | The headset: tap its microphone during a recording and in a call, press its button; first the 3-pole cable in River's jack ([record](approvals/river-apps.md#the-headsets-microphone-again-2026-12-30)) | 3 min |

Outside: GPS under open sky, no SIM needed. Left from the charging checks: off over a power-off by hand ([record](approvals/riverX15-charging.md#outcome)); with the cable in the phone starts again by itself.

## Needs its own approval

- More than one charge at a wall charger ([one charge at 300 mA](approvals/riverX18-wall300.md) is approved), and 4.37 V as a daily setting.
- The fix for a quick swap of the USB port, after its research and tests.
- Anything louder on the loudspeaker ([steps](../../docs/research/river-loudspeaker-protection.md#steps)).

## After it

- Whether the louder recording level outlasts a restart ([record](approvals/river-apps.md#speed-radio-recordings-and-one-whatsapp-call-2026-12-30)).

## Where the older notes went

- riverX12's trial period: [record](approvals/riverX12-daily.md). Watchdog runs of 2026-12-14 and 2026-12-15: [short-bark record](approvals/river29-watchdog-short.md#earlier-runs-2026-12-14-and-2026-12-15).
- Charging pulses and the cutoff preparation: [pulses record](approvals/river29-charging-pulses.md).
- Madera suspend fix, what is left before proposing it: [kernel notes](../../docs/upstream/kernel.md#1c-madera-suspend-fix-status).
- FM client retest: [worklist](worklist.md#closed-not-feasible-or-no-hardware). Results by date: [timeline](device.md#timeline).
