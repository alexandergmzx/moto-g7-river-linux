# River X12: riverX07 with one gauge fix

Built on 2026-12-20. Release `7.1.3-riverX12-g91c551eeacd7`: [riverX07](riverX07.md) plus one changed
condition in the fuel gauge driver. Runs from RAM only. The 10-hour endurance run was on riverX07.

## Why

When little current flows, the gauge chip rests and stops sampling. The driver judged a window longer than the
chip's memory (about 10 minutes) as fully sampled by its length alone, so after a 900 s sleep at rest it counted
old readings. Seen with riverX07 on 2026-12-20, with the gauge's debug file saved every 2 s:

| Sleep | Both sample counters at the wake | New resting voltage | Counted by riverX07 |
| --- | --- | --- | --- |
| 900 s | 0 and 0 | yes | as 900 s of readings |
| 540 s | 0 and 0 | yes | as empty, correct |
| 900 s | 0 and 0 | yes | as 900 s of readings |

No effect on the percentage was seen: the new resting voltage resets the count at the same moment. The sleep
statistics were wrong.

## Change

Branch `river-testX12`, one commit on riverX07's `f0fabe2762f9`, only `drivers/power/supply/qcom_qg.c`: a window
counts as fully sampled only if at least one of the two sample counters is not zero. If both happen to be
zero in a window that was sampled, that window is left out, not guessed.

Checked on the PC:

- `tests/river-gauge/test_follow.py` has a new case with these values. riverX07 fails it, riverX12 passes it,
  and the five older cases pass on both. `test_capacity.py` and `test_anchor_floor.py` pass.
- The configuration differs from riverX07's in the release name only; the device tree is identical.

| File under `build/riverX12/` | SHA-256 |
| --- | --- |
| `out/accept/ramboot-7.1.3-riverX12-g91c551eeacd7.img`, test image | `fb23256912ffb7131b051de5a615b6e54b937f10c8c06ca61a7155d1dcfdfb14` |
| `out/accept/modules.sha256`, its 182 modules | `f8a89baa0cf103495be269bc30ef46ee5e1f51ca4d16e7b4a92a150c1b356334` |

## Run

`build/riverX12/acceptance.sh`: riverX07's hands-free acceptance run, about 55 minutes, with the same checks and
limits. One difference: the FM sound check takes the median of the silence recording, so a single click cannot
fail it. Nothing is installed; any reboot returns to river29. Extra pass condition: the 900 s sleep on
USB is booked as empty, not as readings.

Covered by the [standing authorization](README.md): RAM boot, no flash, no charger driver.

## Outcome

**Acceptance run passed, 2026-12-20**, all 35 stages: 11 boots, 20 screen cycles, four timed sleeps, the
installed fixes, percentage, volume caps, FM driver and 60 s of a station. The extra condition holds: the 540 s and
900 s sleeps on USB were both booked as empty, with no error. The 120 s sleep had readings.

**First endurance run, 2026-12-20: 69 of 120 minutes.** 2 boots and 8 rounds of five screen cycles and a timed sleep,
every check passed, the 540 s and 900 s sleeps booked as empty. The third restart [hung](../worklist.md#shutdown-hang), the
older fault that river29 also has; the phone came back to river29 by itself.

**Second endurance run, 2026-12-20: passed, 57 minutes** with the shutdown recorder on: 2 boots, 6 rounds, both restarts
clean. Together 126 minutes, 4 boots and 14 timed sleeps, no failed check but the one hang.

**Chosen on 2026-12-20 as the candidate for the next daily kernel**, in place of riverX07. The install
needs its own yes.

**Touch and speaker by hand, 2026-12-20: passed.** Swipe and two-finger pinch after each of two sleeps; music moved
from the cable to the speaker and back, heard from the speaker ("quietly", as expected at today's cap).

Not shown: sleeps on battery (the short unplugged run), touch and speaker by hand, and what riverX07's record
lists as not covered.
