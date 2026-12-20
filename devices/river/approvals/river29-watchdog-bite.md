# River charger watchdog, second stage ("bite"), charging off

Approval: approved 2026-12-20 by Alexander, in the session, at the desk
Rehearsal: passed 2026-12-18 (two report-only loads, nothing armed; the kernel log reached the PC over
Wi-Fi and USB; registers on river29 afterwards as before; first read of `0x160c`: 01)
Outcome: passed 2026-12-20 (verdict BITE SEEN: no reset, registers back; row "go on"), complete, no stop rule fired.
**A pet postpones the first warning, and the second stage leaves a mark in `0x160c`.**

| Load | Result |
| --- | --- |
| `pet` at 10.00 s | bark at 25.87 s, so the pet restarts the count |
| `bite`, no pet | barks at 16.02 s and 40.19 s; no reset, every setting back afterwards |

`0x160c`, sampled every 250 ms, reads 01 while the timer counts and 00 from the bark on. In the bite load it went back to 01
between 24.17 and 24.45 s, 8.2 to 8.4 s after the bark, and to 00 again at the second bark. That return, and the 24.2 s
between the barks, both fit a bite about 8 s after the bark that restarts the count. The analysis script printed `NO EFFECT
SEEN` because it counts a value after the bark only if it had not been seen before the bark; a review of the raw samples
found the return the same day. Whether `0x160c`'s return is the bite itself is an inference.

After one cable pull and the restart, river29 read `1042 00`, `1615 00`, `1651 00`, `1653 8f`, as before. Battery current
stayed 0 mA. Motorola's fastboot still charges afterwards: 10 minutes there, the same day after the cable pull, raised the resting
voltage from 4.066 to 4.094 V. Still open: whether the second stage stops a charge (step 2, own record and approval).

This is step 1 of charging under Linux. Charging stays off. "Bark" is the charger timer's first
stage, "bite" its second, a "pet" restarts it.

## Purpose

1. Does the phone reset, or does any charger register change, when the timer passes the bark
   and is left running past the expected bite?
2. Does a pet before the bark postpone the bark?

It cannot show that a bite cuts charge current. That needs a charging pulse (step 2, its own
record). What is known about the registers:
[notes of 2026-12-18](../../../docs/research/river-charger-registers-2026-12-18.md). The same
image and the same timer setting passed the [short-bark test](river29-watchdog-short.md).

## Verified build

RAM boot only; nothing is written to storage. Release
`7.1.3-river29-charger-disabled-g8437cb0261ec-dirty`.

| File | SHA-256 |
| --- | --- |
| `build/river-charger/ramboot-handoff-baseline/ramboot-7.1.3-river29-charger-disabled-g8437cb0261ec-dirty.img` | `2bddb1f99338cb884f34e828def732fd8a0b540c3ce60aef59c4059b4b567226` |
| `build/river-charger/watchdog-module-bite/river_pmi632_wdog_bite.ko` | `2204cc3671d38729e7765b76e183b1f4f140bc8859e0ce03d4983282e53bc22a` |
| `build/river-charger/watchdog-module-restore/river_pmi632_wdog_restore.ko` | `b5486ed57ec2776662755a0886b61bb745e4d13dfa3563bc3858462bbec312a0` |
| `tests/river-charger/watchdog-bite/river-wdog-bite-phone.sh` | `17c261ae1c63d9e063eafafd2bbac5b7e2b2a0e91e461234d3c3f8e66dad1d14` |

Sources: [module](../../../tests/river-charger/watchdog-bite/river_pmi632_wdog_bite.c),
[phone script](../../../tests/river-charger/watchdog-bite/river-wdog-bite-phone.sh),
[verdicts](../../../tests/river-charger/watchdog-bite/analyse_bite.py),
[recovery module](../../../tests/river-charger/watchdog-restore/river_pmi632_wdog_restore.c).
Host tests on a simulated charger pass.

## What is new against the short-bark test

- The timer stays armed for 30 s after the bark. The short test disarmed it at the bark.
- One new write: the pet, `0x1643` = 1, once.
- New reads: `0x1600` to `0x160f`. `0x160c` was the watchdog status on an older charger chip.
- No cable cycle before the bark. One cable pull of a few seconds at the end.
- The kernel log reaches the PC over Wi-Fi and USB while the test runs.

## Writes, complete, with times from arming

| Time | Load `mode=pet` | Load `mode=bite` |
| --- | --- | --- |
| just before | bark interrupt on: `0x1611` to `0x1614`, `0x1616`, `0x1615` bit 1, and the arbiter's access gate, by the kernel as in the short test | the same |
| just before | `0x1653` = `83` (was `8f`; only the bark time, bits 3:2, changes) | the same |
| 0 s | `0x1651` = `42` (was `00`; bits 6 and 1) | the same |
| 10.0 s | `0x1643` = 1 | none |
| bark | at about 26.4 s if the pet counts, 16.4 s if not: restore at once | at about 16.4 s: logged only |
| about 24.5 s | none (if the pet counts, the bite would be due at about 34 s) | the bite is expected (inferred); nothing is written |
| bark + 30 s | already restored | restore, about 46.5 s after arming |
| restore | `0x1651` = `00`, `0x1653` = `8f`, each read back and tried up to 3 times; bark interrupt off through `0x1616` | the same |

Never written: charge enable `0x1042`, charge limits (`0x1061`, `0x1070`, `0x1370`, `0x1090` to
`0x10a3`), and no `1` to any other bit of `0x1651`. Whole values are written, not single bits:
the module arms only if it has just read exactly `00` and `8f`, and restoring then works even
while reads fail. Without `arm=1` the module only reads.

## Limits and stop rules

- The module refuses to arm unless `0x1042` = `00`, `0x1651` = `00`, `0x1653` = `8f`, the charger
  state is not a charging one and USB is present.
- While armed it samples every 250 ms. It stops and restores at once if `0x1042` is not zero,
  the charger state (`0x1006` bits 2:0) is 1 to 4 (charging), `0x1651` bit 7 is set, a register
  cannot be read, or a signal arrives. Without a bark it stops at 22 s (bite) or 29 s (pet).
- The bite load runs only if the pet load ended clean, with the registers back.
- **If charge enable or a charging state ever reads set: pull the cable out and leave it out.** The
  PC says so, in every step that reads the registers, and also if the phone stays silent for
  3 minutes or lands in fastboot, where Motorola's software charges by itself.
- A charge, float, stop, recharge, temperature or input limit that differs afterwards counts as
  a stop: no charging, also not in Motorola's fastboot, until it is understood.
- A reset, or a `COULD NOT VERIFY` line, ends the test. No repeat before the result is understood.
- Battery: V_est at least 3.80 V with USB in before the boot, at least 3.70 V before each load.
  Start well charged: a bite may block charging until the cable has been out once.

## Procedure

1. Rehearsal, no hands: `build/river-charger/watchdog-bite.sh rehearse`. It boots the image,
   checks identity, stages, loads the module **without** `arm`, checks that the log reaches the
   PC, and returns to river29.
2. Before the sitting: `build/river-charger/watchdog-bite.sh boot`, then the same with
   `preflight` (no hands, about 3 min).
3. Sitting, about 8 min, seated, phone in reach: `python3 build/handson/pc/sitting-bite.py`.
   It runs the pet load, the bite load, one cable pull on a cue, reads the registers, restarts
   into river29 and reads them there. Nothing is to be done if the phone resets or the screen
   goes dark, unless the PC says to pull the cable.
4. At the next top-up in Motorola's fastboot: confirm charging by a rise in resting voltage. The
   screen text alone is not proof.

The scripts refuse to arm while this record does not say that it is approved.

## Outcomes and what they mean for step 2

| Verdict | Meaning | Step 2 |
| --- | --- | --- |
| `NO EFFECT SEEN in window` | no reset and no register change. A bite may have passed unseen: with charging off there is no documented sign | go on as planned: only battery current during a pulse can decide |
| `BITE SEEN: no reset, registers ...` | a bite leaves a visible mark | go on; use the mark as a second proof next to the current |
| `BITE SEEN: no reset, registers LEFT DIFFERENT` | the bite changed settings that did not come back | no step 2 until each changed value is understood; limits may be affected |
| `BITE SEEN: reset` | the bite restarts the phone | step 2 changes: cutoff by reset, so what a reset leaves in `0x1042` (step 3) comes first |
| `ABORTED` | a stop rule fired, or the log is incomplete | none before the cause is found |
| `PET POSTPONES THE BARK` | a pet restarts the count | a kernel that pets can use the timer as a dead-man |
| `PET DOES NOT POSTPONE THE BARK` | the pet is only good after a bark | a driver would have to pet from the bark interrupt, as Android does |

## Way back

Any restart boots river29. The last step reads the registers there. Expected: `1042 00`,
`1615 00`, `1651 00`, `1653 8f`.

If they are not at these values: **no unattended charging in Motorola's fastboot** until they are.
While the test image runs, or after booting it again with `boot`:

1. `build/river-charger/watchdog-bite.sh restore` shows what the recovery module finds.
2. `CONFIRM=yes build/river-charger/watchdog-bite.sh restore` loads it once with `apply=1`. The
   approval of this record covers that load. It writes only the watchdog bits listed above and
   refuses if charge enable is set. It does not clear `0x1651` bit 7.

The way to the test image leads through Motorola's fastboot with the changed values still set:
short, and with someone present. If charge enable is set, or a setting outside the watchdog
changed, the recovery module cannot help. Keep the cable out, restart into river29 on battery,
read the registers over Wi-Fi, and decide from there.

If the phone does not answer for 3 minutes: cable out, hold Power until it restarts, then read the registers.
