# River next session (written 2026-12-23, after the charging sitting)

Short list for the next time Alexander is available. The plan behind it is the
[feature roadmap](../../docs/feature-roadmap.md), the full list the [worklist](worklist.md), the
results are in the [records](approvals/README.md). Replace this file's contents each time.

The installed default is **riverX12** with current tracking; river29 is second in the menu.
The battery read 3.891 V at rest, about 57 %, after a top-up following the sitting. On the PC cable the phone is kept
awake only while USB power is present ([fixes](fixes/README.md#temporary-stay-awake-on-the-pc-cable-2026-12-21)).
Nothing charges under Linux without Alexander at the phone. Battery rules: [records](approvals/README.md#battery-rule-since-2026-12-12).

## Charging: what is next

Passed on 2026-12-23: the [hardware cutoff](approvals/river29-watchdog-cutoff.md#runs-of-2026-12-23), the
[first long charge](approvals/riverX13.md#outcome-of-run-3-2026-12-23), the [restart test](approvals/river29-charge-reset.md#outcome-of-2026-12-23) and
the [safety stops](approvals/river29-charge-stops.md#outcome-of-2026-12-23).

| # | What | Hands | First |
| --- | --- | --- | --- |
| 1 | Controller without charging: [cable out and back](approvals/riverX13-controller.md#procedure); optional: the PC asleep | about 2 min; 3 min more (estimates) | step 1 passed 2026-12-23; approval line |
| 2 | [Supervised charge to the 4.20 V ceiling](approvals/riverX13-ceiling.md), with a fast log of the current dips | nearby, cable in reach: 1.0 to 2.0 h plus half an hour from 4.00 to 4.05 V (estimate) | rehearsal without hands, the answers and approval line; top up to 4.00 V first |
| 3 | Controller charges by itself for the first time: stop near 80 %, resume below 75 %, by rest voltage | at the phone | 1 and 2 |
| 4 | Restart with the cable left in, and one repeat of the restart run | a few minutes (estimate) | before any charging without somebody nearby |

Also ready: the low-battery guard's [phone trial](../../docs/research/river-lowbatt-phone-trial.md), about 45 min with hands. Still to see on the phone: the stay-awake script
suspending it after 15 minutes without USB power.

## Later, also with hands

| What | Time | Note |
| --- | --- | --- |
| Rotation on riverX12: rotation lock off, turn the phone, swipe the lock screen away while turned ([worklist](worklist.md#track-3-imu-the-original-goal)) | 1 min | diagnosis done 2026-12-19 |
| Headphone plug cycles on riverX09 ([record](approvals/riverX09.md)) | 6 min | run script still expects river29 as home: adapt first |
| Proximity on riverX08 ([record](approvals/riverX08.md)) | 2-3 min | same |
| Vibration feel check on riverX10 ([record](approvals/riverX10.md)) | 1 min | same |
| Louder speaker on riverX11, screen up, quiet room ([record](approvals/riverX11.md)) | 15 min | `gates` passed 2026-12-20; `rehearse` stopped at its linearity limit with the screen down |
| riverX12 trial period ([record](approvals/riverX12-daily.md)): two normal long unplugged runs, 10 warm restarts with someone at the desk | runs of about 9 h; 15 min | the long-run script must be rehearsed for riverX12 first |

Touch and speaker after a wake on riverX12 passed on 2026-12-20 ([record](approvals/riverX12.md)).

## Where the older notes went

- Watchdog runs of 2026-12-14 and 2026-12-15: [short-bark record](approvals/river29-watchdog-short.md#earlier-runs-2026-12-14-and-2026-12-15).
- Charging pulses and the cutoff preparation: [pulses record](approvals/river29-charging-pulses.md).
- Madera suspend fix, what is left before proposing it: [kernel notes](../../docs/upstream/kernel.md#1c-madera-suspend-fix-status).
- FM client retest: [worklist](worklist.md#closed-not-feasible-or-no-hardware). Results by date: [timeline](device.md#timeline).
