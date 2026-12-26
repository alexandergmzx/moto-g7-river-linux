# River next session (2026-12-26, before the outdoor run)

Short list for the next time Alexander is available. The plan behind it is the
[feature roadmap](../../docs/feature-roadmap.md), the full list the [worklist](worklist.md), the
results are in the [records](approvals/README.md). Replace this file's contents each time.

The installed default is **riverX18** ([record](approvals/riverX18-daily.md#outcome)), riverX15 the second entry. lk2nd shows no menu: the default starts. It charges by itself from a PC port ([record](approvals/riverX18-charging.md#outcome)). Rules: [records](approvals/README.md).

## The run outside

| # | What | Hands |
| --- | --- | --- |
| 1 | Outside, never at the desk: phone off, SIM in, phone on | 2 min |
| 2 | Outside, with the laptop: GPS, mobile data, SMS, calls with sound, FM with RDS. The run sets the quiet call volume by itself | the run |
| 3 | After: `build/saturday-outdoor/kit.sh fetch`, then the results into the record and the timeline | cable in |

Left from the charging checks: off over a power-off by hand ([record](approvals/riverX15-charging.md#outcome)).

## After it

- One whole charge on riverX18 up to its own stop.
- Recordings are too quiet: 15 to 20 dB more, in software ([what was measured](approvals/riverX18-sound.md#outcome)).
- Loudspeaker: show that the firmware protects, before anything louder ([steps](../../docs/research/river-loudspeaker-protection.md#steps)). Anything louder needs its own yes.

## The sitting before, done

| # | What | Hands |
| --- | --- | --- |
| 1 | Done, passed 2026-12-24: [unplug and replug during an automatic charge](approvals/riverX13-replug.md) | none |
| 2 | Done, passed 2026-12-24: [riverX14](approvals/riverX14.md) headphone plug, proximity, vibration, rotation. A hand flat on the glass [is seen too](approvals/riverX15-daily.md#outcome) | none |
| 3 | Done, passed 2026-12-24: [low-battery guard](../../docs/research/river-lowbatt-short-trial.md), power-off with a raised limit | none |
| 4 | Done 2026-12-24: first start of [Mobian](../../docs/research/river-mobian-port.md#first-start-2026-12-24) from the microSD card; it [charges by itself](approvals/mobian-charging.md#outcome) since the same day | none |

## Charging: after that

| # | What | Hands |
| --- | --- | --- |
| 1 | A daily kernel that charges: [riverX15](approvals/riverX15.md) passed its acceptance and [an automatic charge](approvals/riverX15-controller-charge.md) from RAM on 2026-12-24. Installed the same day, and [automatic charging](approvals/riverX15-charging.md#outcome) with it. Its test 4 passed on 2026-12-26, except off over a power-off, which comes with the run outside | about 4 min |
| 2 | The [controller with the PC asleep](approvals/riverX13-controller.md#procedure), no charging | about 3 min (estimate) |
| 3 | Optional: [supervised charge to the 4.20 V ceiling](approvals/riverX13-ceiling.md); without it the controller stops at about 75 % | nearby for about 50 min (estimate); approval line |

## Later, also with hands

| What | Time | Note |
| --- | --- | --- |
| riverX12 trial period ([record](approvals/riverX12-daily.md)): two normal long unplugged runs, 10 warm restarts with someone at the desk | runs of about 9 h; 15 min | the long-run script must be rehearsed for riverX12 first |

Touch and speaker after a wake on riverX12 passed on 2026-12-20 ([record](approvals/riverX12.md)).

## Where the older notes went

- Watchdog runs of 2026-12-14 and 2026-12-15: [short-bark record](approvals/river29-watchdog-short.md#earlier-runs-2026-12-14-and-2026-12-15).
- Charging pulses and the cutoff preparation: [pulses record](approvals/river29-charging-pulses.md).
- Madera suspend fix, what is left before proposing it: [kernel notes](../../docs/upstream/kernel.md#1c-madera-suspend-fix-status).
- FM client retest: [worklist](worklist.md#closed-not-feasible-or-no-hardware). Results by date: [timeline](device.md#timeline).
