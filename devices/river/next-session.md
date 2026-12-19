# River next session (2026-12-19)

Short list for the next time Alexander is available. The plan behind it is the
[feature roadmap](../../docs/feature-roadmap.md), the full list the [worklist](worklist.md), the
results are in the [records](approvals/README.md). Replace this file's contents each time.

The phone runs **river29** and is in its [long unplugged run](approvals/river29-long-unplugged-run.md).
First of all: plug the cable in, press Power once briefly, wait for two buzzes, and leave the
phone on the cable for an hour. If it is off or does not buzz, follow
[these steps](approvals/river29-long-unplugged-run.md#found-off-or-no-buzzes).

## Needs hands

The last column has to be done first. Battery rules: [records](approvals/README.md#battery-rule-since-2026-12-12).

| # | What | Time | First, without hands |
| --- | --- | --- | --- |
| 1 | **Charging timer test, step 1.** Charging off, seated, one cable pull. **Approval pending: needs its own yes** ([record](approvals/river29-watchdog-bite.md)) | 8-10 min | rehearsed 2026-12-18; `boot` and `preflight`, 3 min |
| 2 | Touch and speaker after a wake, on riverX07, the next daily kernel candidate ([record](approvals/riverX07.md)) | 5 min | the acceptance run, about 55 min, has to pass |
| 3 | Screen rotation on river29: swipe the lock screen away, rotation lock off, turn the phone left and right ([worklist](worklist.md#track-3-imu-the-original-goal)) | 1 min | the read-only diagnosis |
| 4 | Headphone plug cycles on riverX09: 2 after a sleep, then 20 ([record](approvals/riverX09.md)) | 6 min | 20 min; both rounds must end with "no action seen" |
| 5 | Proximity on riverX08: lay the phone face down (10 s); later cover it, then a hand at 3 cm ([record](approvals/riverX08.md)) | 2-3 min | 15 min face down; the cover rounds only if a variant responds |
| 6 | Vibration feel check on riverX10: 4 pairs of taps, which is stronger ([record](approvals/riverX10.md)) | 1 min | 12 min, it vibrates; only after STRONGER START |
| 7 | Louder speaker on riverX11: one typed yes per step, quiet room ([record](approvals/riverX11.md)) | 15 min, plus 4 of boot | `gates` (silent) and `rehearse` (audible), 8 min each |
| 8 | Review the sitting screen for charging step 2, the cutoff test: `build/handson/pc/sitting-cutoff.py --dry` does not contact the phone ([record](approvals/river29-watchdog-cutoff.md)) | 5 min | nothing; the test itself waits for step 1 and its own yes |

None of the kernels riverX07 to riverX11 has booted yet. At most one new charging step per day.

## Where the older notes went

- Watchdog runs of 2026-12-14 and 2026-12-15: [short-bark record](approvals/river29-watchdog-short.md#earlier-runs-2026-12-14-and-2026-12-15).
- Charging pulses and the cutoff preparation: [pulses record](approvals/river29-charging-pulses.md).
- Madera suspend fix, what is left before proposing it: [kernel notes](../../docs/upstream/kernel.md#1c-madera-suspend-fix-status).
- FM client retest: [worklist](worklist.md#closed-not-feasible-or-no-hardware). Results by date: [timeline](device.md#timeline).
