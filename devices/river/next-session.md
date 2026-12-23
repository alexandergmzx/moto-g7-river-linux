# River next session (2026-12-23)

Short list for the next time Alexander is available. The plan behind it is the
[feature roadmap](../../docs/feature-roadmap.md), the full list the [worklist](worklist.md), the
results are in the [records](approvals/README.md). Replace this file's contents each time.

The installed default is **riverX12** with current tracking; river29 is second in the menu.
The battery was found nearly empty on 2026-12-23 ([record](approvals/riverX12-daily.md#trial-period)) and is
topped up in Motorola's fastboot first, to 3.90-3.98 V at rest. On the PC cable the phone is kept
awake only while USB power is present ([fixes](fixes/README.md#temporary-stay-awake-on-the-pc-cable-2026-12-21)).
Nothing charges under Linux without Alexander at the phone. Battery rules: [records](approvals/README.md#battery-rule-since-2026-12-12).

## Needs hands: one sitting, two parts

Everything is booted, checked and rehearsed before the sitting; each seated moment is about
3 minutes, with 1/2/3 buzz or chime cues. Keep USB in until the unplug cue.

| # | What | Time | First, without hands |
| --- | --- | --- | --- |
| 1 | [Charging cutoff](approvals/river29-watchdog-cutoff.md), 300 mA: run A, run B only if A ends on an input restart, at most four pulses | 3 min each, about 15 min apart | done 2026-12-21: dropout test, new module and phone script, gate, rehearsal; the rehearsal again after the top-up |
| 2 | First long charge on riverX13, at the desk, cable in reach: 3 min, 10 min, then up to 45 min | up to about 1 h | done 2026-12-21: [riverX13](approvals/riverX13.md) built, control boot, unarmed load, rehearsal; the rehearsal again after the top-up |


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
