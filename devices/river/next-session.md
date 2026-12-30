# River next session (2026-12-30)

Short list for the next time Alexander is available. The plan behind it is the
[feature roadmap](../../docs/feature-roadmap.md), the full list the [worklist](worklist.md), the
results are in the [records](approvals/README.md). Replace this file's contents each time.

The installed default is **riverX18** ([record](approvals/riverX18-daily.md#outcome)), riverX15 the second entry. lk2nd shows no menu: the default starts.
It charges by itself from a PC port to about 92 % ([record](approvals/riverX18-92.md#outcome-2026-12-28)). Rules: [records](approvals/README.md).

## First: the wall charger

The [look](approvals/riverX18-wall-look.md#outcome-2026-12-29) is done. The borrowed charger is at hand only once more, so everything is built, read by somebody else, tested and approved before:

1. [300 mA charge](approvals/riverX18-wall300.md#first-rehearsal-2026-12-29): the script accepts the type this charger really has.
2. A driver for more current with input limiting and heat steps, and short steps from 0.5 to 3 A ([research](../../docs/research/river-turbopower.md#measured-at-this-charger-2026-12-29)).
3. As much as possible tried beforehand at another USB-C charger with 5 V 3 A.

## Without hands, in this order

| # | What | Record |
| --- | --- | --- |
| 1 | One charge with the 4.37 V setting, from the laptop: approved, after its rehearsal | [4.37 V](approvals/riverX18-100.md) |
| 2 | The rest of the lag measurements | [corrections, part 1](../../docs/research/river-corrections-2026-12-28.md) |

## With hands

| # | What | Hands |
| --- | --- | --- |
| 1 | A day of ordinary use, then a word on how it feels | none |
| 2 | One real game of SuperTuxKart, with a turn of the screen | 5 min |
| 3 | One WhatsApp call with [the add-on](approvals/river-apps.md#whatsapp-on-a-phones-screen-2026-12-27), with a chat open and with the list open; a video in a chat | about 5 min |
| 4 | The headset: tap its microphone during a recording and in a call, press its button ([record](approvals/river-apps.md#whatsapp-calls-and-a-4-pole-headset-2026-12-27)) | 3 min |

Outside: GPS under open sky, no SIM needed. Left from the charging checks: off over a power-off by hand ([record](approvals/riverX15-charging.md#outcome)); with the cable in the phone starts again by itself.

## Needs its own approval

- The kernel's waiting time for the graphics chip at 3000 ms from the start ([measured](../../docs/research/river-graphics-2026-12-28.md#results-on-river-2026-12-28)). riverX19 is not needed for it.
- More than one charge at a wall charger ([one charge at 300 mA](approvals/riverX18-wall300.md) is approved), and 4.37 V as a daily setting.
- The fix for a quick swap of the USB port, after its research and tests.
- Anything louder on the loudspeaker ([steps](../../docs/research/river-loudspeaker-protection.md#steps)).

## After it

- A correct percentage, from the measured capacity ([order of work](../../docs/research/river-corrections-2026-12-28.md#8-the-percentage)).
- Recordings are too quiet: 15 to 20 dB more, in software ([what was measured](approvals/riverX18-sound.md#outcome)).

## Where the older notes went

- riverX12's trial period: [record](approvals/riverX12-daily.md). Watchdog runs of 2026-12-14 and 2026-12-15: [short-bark record](approvals/river29-watchdog-short.md#earlier-runs-2026-12-14-and-2026-12-15).
- Charging pulses and the cutoff preparation: [pulses record](approvals/river29-charging-pulses.md).
- Madera suspend fix, what is left before proposing it: [kernel notes](../../docs/upstream/kernel.md#1c-madera-suspend-fix-status).
- FM client retest: [worklist](worklist.md#closed-not-feasible-or-no-hardware). Results by date: [timeline](device.md#timeline).
