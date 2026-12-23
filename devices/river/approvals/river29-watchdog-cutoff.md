# River charger watchdog, hardware cutoff with a charging pulse

Approval: approved 2026-12-21 by Alexander's approval of the plan of that day: runs A and B (see "Runs A and B"), at most four pulses in one sitting, within the limits below, with him at the phone
Rehearsal: passed 2026-12-21 for runs A and B's module and phone script (REHEARSAL OK: read only, not armed, nothing refused, panel 4/160 in all 11 readings, registers equal before and after, back on riverX12 with all settings as before the boot). Run B's writes cannot be rehearsed without arming

History (not the gate's lines):
- Third try (300 mA, phone script reading the USB input 4 times a second): never approved or run; replaced on 2026-12-21 by runs A and B after the dropout test
- Second try approval: approved 2026-12-20 by Alexander for the changed module and phone script (start allowance, start window 3.90 to 4.02 V, screen held off), for one sitting after the drain
- Second try rehearsal: passed 2026-12-20 with the changed module and phone script (REHEARSAL OK: read only, not armed; panel 4/140 in all 11 readings, sleep blocker held, registers equal before and after, back on the daily kernel with handover values)

Outcome: passed 2026-12-23, run A twice, CUTOFF SEEN both times: the battery current fell to zero 8.6 s and 8.4 s
after the bark, 9.6 s and 9.7 s before any software stop. Run B was not needed. Charging off verified and all settings
restored after both. See "Runs of 2026-12-23". The two tries of 2026-12-20 were aborted before the bark ("Outcome" below).

This is step 2 of charging under Linux. Prepared on the PC on 2026-12-18. "Bark" is the charger timer's first stage, "bite" its second, a "pet" restarts it.

## Purpose

Does the charger chip stop the battery current by itself when its timer is not petted?

**Pass only if the battery current falls before any software stop.** A bark, the charge enable
register or a status bit is not proof.

## The scripts refuse the pulse until

1. this record has one `Approval:` line and it starts with `Approval: approved`;
2. the [step 1 record](river29-watchdog-bite.md) has one `Outcome:` line and it starts with
   `Outcome: passed`. Write that only for a step 1 result whose table row says "go on";
3. this record names the checksums of the image, the module and the phone script in use.

`build/river-charger/watchdog-cutoff.sh gate` checks this without contacting the phone. No option
skips it. The phone script starts the pulse only with a pass that the PC writes after the check,
valid once, for one run and one boot.

## Build

RAM boot only; nothing is written to storage. Release
`7.1.3-river29-charger-disabled-g8437cb0261ec-dirty`, shared by several images: identify by checksum.

| File | SHA-256 |
| --- | --- |
| `build/river-charger/supervised-trial/ramboot-panic/ramboot-7.1.3-river29-charger-disabled-g8437cb0261ec-dirty.img` | `059680a6205ab73ace926abffa7b59ab928a9b4e3c8e374407a3b6bfcd3426df` |
| `build/river-charger/watchdog-module-cutoff/river_pmi632_wdog_cutoff.ko` (runs A and B, 300 mA) | `b4c75d33b98336c9ae1950800e72d191cb30a806f8837bb17b90a5cffc21f611` |
| `tests/river-charger/watchdog-cutoff/river-wdog-cutoff-phone.sh` (no USB ADC reads, `pulse-b`) | `c9cda3b4796145aedcd72d814c3f9ad72b027246de8c779bc3c87dc42228687b` |

The image is the one of the [2026-12-15 pulses](river29-charging-pulses.md), not the one of step 1. It
has `oops=panic`, so a kernel oops reaches the panic path, which stops charging. The charger driver is
not in the image and is not used. The module was built alone (`M=`) against the existing kernel output.

Module source for the third try, SHA-256 `35e495e8cf79549ab9f7881018e35b7898b572269a55c0d180f5457c2eddeb96`
(copied to `build/river-charger/watchdog-module-cutoff/`, built twice, the same module both times). Earlier modules,
kept and no longer accepted by the gate: `river_pmi632_wdog_cutoff.ko.first-try`
(`ec63c0df3e1717306096f51f2e0af593290383321a91aaac8cf06d8b914c2420`) and `river_pmi632_wdog_cutoff.ko.second-try`
(`6d9aabc036f1c573c1e780db9ec40665591a4ae8b0dd988cbadaa24e1d281a5a`). The image and the phone script are unchanged.

Sources: [module](../../../tests/river-charger/watchdog-cutoff/river_pmi632_wdog_cutoff.c),
[phone script](../../../tests/river-charger/watchdog-cutoff/river-wdog-cutoff-phone.sh),
[verdicts](../../../tests/river-charger/watchdog-cutoff/analyse_cutoff.py), which use the
[order check](../../../tests/river-charger/check_cutoff_trace.py).

## What is new against step 1 and the pulses

- The timer runs while charging is on, and nobody pets it.
- A small module switches charging on, not the trial driver. It writes no float or input limit: the chip
  must already hold 4.20 V, 1 A and 500 mA input. From the third try it lowers the charge current to
  300 mA for the pulse and puts 1 A back afterwards (see "Plan for the third try").
- The pulse lasts about 35 s instead of about 20 s.
- The independent stop timer, the one-use pass and the recovery mode.

## Writes, complete, with times from arming

| Time | Register | Value |
| --- | --- | --- |
| run B only, first | `0x1362`, then `0x1380` | `08`, then `54` (were `0c`, `c8`), each read back; then 1 s to settle and one sample: an input restart there arms nothing |
| before anything else (third try) | `0x1061` | `06`, 300 mA (was `14`, 1 A), read back once; if it does not take, nothing is armed |
| just before | bark interrupt: `0x1611` to `0x1614`, `0x1616`, `0x1615` bit 1, by the kernel as in step 1 | on |
| just before | `0x1653` | `83` (was `8f`; 16 s bark, 8 s bite, bite stops charging) |
| 0 s | `0x1651` | `42` (was `00`; bits 6 and 1; **bit 7 stays 0**) |
| at once, after the readback | `0x1042` | `01`, charging on |
| about 16.4 s | none | bark: recorded only |
| about 24.5 s | none | the bite is expected (inferred) |
| bark + 18 s, about 34.4 s | `0x1042` | `00`, read back, up to 20 tries. Written also if the chip has cut the current |
| right after | `0x1651`, `0x1653` | `00`, `8f`, each read back, up to 3 tries; bark interrupt off |
| then, only if charging off was verified (third try) | `0x1061` | `14`, read back, up to 3 tries. If charging off is not verified it stays at `06`, the lower value, and the log says `1061 not written back` |
| run B only, right after the watchdog's values | `0x1380`, `0x1362` | `c8`, `0c`, each read back, up to 3 tries, also when charging off is not verified (`recover=1` writes them too) |

Every value is a whole constant, never a changed copy of something read, so the way back is written
even while reads fail. Never written: `0x1070`, `0x1370`, `0x1090` to `0x10a3`, `0x1643`, `0x4809`.
`0x1061` was in this list until the second try; the third try writes it (only `06` and `14`, both at or below the
1 A ceiling) because at 1 A the input sat at the PC port's 500 mA limit (see "Plan for the third try").

## Software stops

| Stop | Acts |
| --- | --- |
| Watch loop | when the window ends, on a limit, a read error or a signal; the service manager sends one after 75 s |
| High-resolution timer, independent of the loop | 42 s after charging was switched on, also if the loop hangs. A failed write is sent again every 100 ms |
| Panic and restart notifiers | on an oops, a panic or a normal restart |
| **The person at the phone** | pulls the cable when the PC says so: a fully hung kernel runs none of the above |

Each software stop marks the trace before it writes. A current that falls after such a mark is not a
hardware cutoff.

## Limits

- Start only with: charging off, limits exactly `3c`, `14`, `0a` (so `0x1061` at its 1 A handover value; a `06`
  left from an earlier load is refused), input in use at most 500 mA, no
  fault bits, USB in, battery 3.90 to 4.02 V at rest (see "Change after the first try"), current within 50 mA
  of zero, 15 to 35 °C, the phone's screen off by command and its idle and sleep blocker held. Two
  register snapshots a minute apart must pass the check used for the 2026-12-15 pulses.
- At any time the pulse ends on: `0x1651` bit 7, a changed charge, float or input limit (during the pulse
  `0x1061` must read `06`, the others `3c` and `0a`), input above 500 mA, over-voltage bit, cable out, voltage
  outside 3.40 to 4.20 V, above 450 mA (was 700 mA up to the second try; with 300 mA asked, more means the
  lower setting did not take), outside 15 to 40 °C or 8 °C above the start, an unreadable register or gauge.
- Until the bark it also ends on: charge enable or the timer setting changed, a temperature fault bit, more than
  150 mA discharge (700 mA in the first 3 s, see "Change after the first try"), no charging state after 3 s (an input
  restart is still a stop; the log names it, see "Plan for the third try"), at most 100 mA after 8 s. Later these readings can be the bite's
  own effect, so they are recorded. No bark by 22 s ends it too.
- **Cable out at once** when the PC says so: the phone is silent for 4 s during the pulse, the pulse does not
  end in time, charging off is not verified, the phone resets, or charge enable reads set.
- **Cable out also without a cue** if the PC window closes, or the PC stops or goes silent, during the pulse.
- A `COULD NOT VERIFY` line, a reset or changed settings end the day. No repeat before the cause is
  understood.
- USB power from the PC port only, no wall charger: the chip's handover setting may ask a fast
  charger for a higher voltage.

## Procedure

1. Rehearsal, no hands: `build/river-charger/watchdog-cutoff.sh rehearse`. It boots the image, runs the preflight,
   loads the module **without** `arm`, checks that log and trace reach the PC, and returns to the installed default kernel
   (riverX12 since 2026-12-20; river29 is second in the menu).
   It may run before the approval.
2. Before the sitting: `watchdog-cutoff.sh boot`, then `preflight` (no hands).
3. Sitting, 20 to 25 min, seated, hand resting next to the plug: `watchdog-cutoff.sh go seated`, from the sitting
   window `build/handson/pc/sitting-cutoff.py`. Look at it first with `--dry`, which reads the
   records and does not contact the phone. One pulse, one cable pull on a cue, registers,
   restart into the installed default kernel, registers again. After a cable alarm the script gives no unplug
   or replug cue: the cable stays out, also when the verdict is good.
4. At the next top-up in Motorola's fastboot: confirm charging by a rise in resting voltage.

## Results and what they mean

| Verdict | Meaning | Next |
| --- | --- | --- |
| `CUTOFF SEEN` | current at zero 7 to 12 s after the bark and until the software stop, with no other explanation found | the chip can be the dead-man. Repeat once before relying on it |
| `NO CUTOFF` | charge current until the software stop | the fallback: a watchdog that resets a hung kernel, proven in step 3 |
| `INCONCLUSIVE` | wrong time, USB lost or suspended, battery near full, a temperature fault bit, or a gap in the trace | find the cause; not a pass |
| `ABORTED` | a stop rule fired | no repeat before the cause is found |

It does not show what a reset leaves in `0x1042` (step 3), temperature protection (step 4), the stop
at full (step 5), or that charging without a person is safe.

## Open design questions

**Step 1 must answer these before the approval.** Answers from [step 1](river29-watchdog-bite.md), 2026-12-20, with charging
off:

- 1: no reset. 2: every setting back afterwards; the limits were read before and after only, and here the module stops on a
  change. 3: bark at 16.02 s with no cable cycle; the 22 s stop keeps about 6 s of margin. 4: `0x160c` goes back from 00
  to 01 about 8.3 s after the bark, which places the bite inside the 7 to 12 s window. 5: the timer repeats; the second
  bark came at 40.19 s (the count restarts at the bite), after this window ends at about 34 s. 6: yes, and the bark
  interrupt went off. 7: yes, after the one cable pull: 10 min there raised the resting voltage from 4.066 to 4.094 V. 8: yes.

The questions:

1. Does a bite reset the phone? If so, this test is the wrong one and step 3 comes first.
2. Does a bite change or reset registers, above all the limits? The module stops the pulse at a
   changed limit, so a cutoff by such a reset would end as `ABORTED`. It would need a new design.
3. Does the bark come at about 16.4 s with no cable cycle before it? The 22 s stop relies on it.
4. Is there a visible sign of the bite, and when? Otherwise the 7 to 12 s window stays an inference, and a
   later bite needs a longer pulse: the window ends 18 s after the bark.
5. Does the timer repeat without a pet, and can a second bark (about 32.8 s) or bite fall into the window?
6. Do `0x1651` = `00` and `0x1653` = `8f` take after a bite, and does the bark interrupt go off?
7. Does charging in Motorola's fastboot work after a bite, and does it need the cable pull first?
8. Does a pet before the bark restart the count? Not needed here (no pet), but it decides how a
   driver can use the timer.

**Step 1 cannot answer these; this test or its rehearsal has to:**

- Does `0x1042` = `01` alone start the current? On 2026-12-15 the driver had also changed
  `0x1362` and `0x1380` (input options, automatic input limit). If not, the module stops at about 8 s.
- Does switching charging on restart the timer's count?
- Does the bite's stop show in `0x1042`, or only in the current? Does it hold until the software stop?
- Does the bite also cut the USB input? Then the phone runs from the battery and the result is
  `INCONCLUSIVE`, not a pass.
- How late does the gauge show a fall? On 2026-12-15 the first sample after a stop still read the old current.
- Do the trace probes work on this image? The rehearsal shows that they can be set, not that they
  record an attempt.

## Way back

Any restart boots the installed default kernel (riverX12 since 2026-12-20). The last step reads the registers
there. Expected: `1042 00`, `1615 00`,
`1651 00`, `1653 8f`, `1061 14`, and all settings as before the boot.

If not: **cable out, and no charging, also not in Motorola's fastboot.** Then, with someone present:

1. `watchdog-cutoff.sh boot` (the way leads through Motorola's fastboot and needs the cable: short).
2. `CONFIRM=yes build/river-charger/watchdog-cutoff.sh recover`. It writes `0x1042` = `00`,
   `0x1651` = `00`, `0x1653` = `8f` and `0x1616` = `02` without reading first, then reads them back. With the
   third-try module it also writes `0x1061` = `14`, but only once charging off is read back as `00`.
   It works also with charge enable found set, which step 1's recovery module refuses.
   It needs `CONFIRM=yes` but no approval of the pulse, because it only switches off.
3. Any other changed limit is not put back by this. Keep the cable out, read the registers over Wi-Fi and
   decide from there.

If the phone does not answer: cable out, hold Power until it restarts, then read the registers.

## Outcome

**2026-12-20: ABORTED at 0.53 s, nothing learnt about the cutoff.** Seated, cable in reach, PC port, battery 4.085 V, 27.4 °C.

| t after charge enable | Battery | Charger |
| --- | --- | --- |
| 0 and 271 ms | 4.085 V, 0 mA | `1006` 47 (disabled), `1610` 08 (AICL done) |
| 527 ms | 4.070 V, **-202 mA** (discharge) | `1006` 03 (full-on charging), `1610` 00, `1007` 08 to 28 |

The module stopped at that sample, as its rule says (more than 150 mA discharge before the bark), verified charging off and
restored `0x1651` and `0x1653`. The bark never came. The settings afterwards equal the preflight, also on riverX12 after the
restart.

Likely cause, inferred: switching charging on makes the chip run its input current detection again (`0x1610` bit 3, AICL done,
cleared), and while it runs the phone draws from the battery; the 15 mV drop fits about 200 mA. The 2026-12-15 pulses sampled
once a second through the trial driver and first read +359 mA, so a short dip at the start would not have been seen.

Before a repeat (record and module change, new sums, host tests, rehearsal, new approval): allow discharge for the first
seconds after charge enable or until `0x1610` shows AICL done again, keeping every other stop; sample faster around the
start to see how long the dip lasts. The record's rule "no repeat before the cause is found" holds for today.

## Change after the first try

The image is unchanged. The first module, SHA-256
`ec63c0df3e1717306096f51f2e0af593290383321a91aaac8cf06d8b914c2420`, is kept as
`river_pmi632_wdog_cutoff.ko.first-try`. The new one was built the same way (`M=` against the existing
kernel output, same release and vermagic); rebuilding the first source that way gave the first module
bit for bit.

- **Start allowance:** for the first 3 s (`START_GRACE_MS`, counted from arming, a few ms before charge
  enable) the "battery current" stop fires only below -700 mA (`START_DISCHARGE_MAX_UA`). From 3 s on the
  150 mA rule holds again, unchanged. Every other stop is unchanged, also inside the 3 s.
- The charging-state check is due at 3 s, the moment the allowance ends; the charge current check at 8 s.
- One new log line, `start allowance over at t=..., ua=...`, at the first sample from 3 s, so the trace
  shows whether the dip was over. Sampling stays every 250 ms.
- Host tests: a dip of -202 mA from 0.5 to 1.5 s goes on to the normal verdict; -700 mA inside the
  allowance goes on, -700.001 mA stops; -200 mA after it stops as before; a dip lasting past 3 s stops at
  the first sample after the allowance.

Added the same day, after the record above and before any new approval (the phone script changed: its
first SHA-256 was `917e3b1226299bfeae79608a2226a1ce215d7592f1071853ea661c7f1ac5e467`, the new one is in the
table under "Build"):

- **Start window 3.90 to 4.02 V at rest** (was 3.80 V to below 4.10 V). On USB, switching charging on raises
  the voltage about 0.1 V, and from 4.15 V on (`FULL_UV` in the analyser) a fall may be the normal end of
  charge, so the verdict would be `INCONCLUSIVE`. The first try started at 4.085 V. `watchdog-cutoff.sh
  preflight` passes `--start-window 3900000:4020000` to `check-preflight.py`, which refuses outside it with a
  plain message; the other steps that share that check keep its default range.
- **Screen off for the whole sitting.** The preflight starts an idle and sleep blocker on the phone
  (`systemd-inhibit --what=idle:sleep` in a unit of its own, `river-cutoff-sitting`, 2 h, nothing saved to
  disk), then switches the screen off by command (`PowerSaveMode` 3, the method of
  `scripts/river-unplugged.sh`), before its register snapshots. `ready` and every load, also the
  rehearsal's, read the panel state and refuse unless the screen is off and the blocker holds; the state
  before the load goes into the run's folder. `post` switches the screen back on (`PowerSaveMode` 0) and
  ends the blocker before the restart, which clears both anyway. Brightness is not changed. Whether Phosh
  obeys the blocker is checked hands-free before the sitting.
- **Sampler additions:** the phone script's once-a-second kernel log line also carries the panel state
  (`bl_power`/`brightness` of each backlight; never `actual_brightness`, whose read reaches the panel) and
  the USB input current sense (`in_voltage_usb_in_i_uv`, raw µV, scale unverified on PMI632), always: `none` when there is no
  backlight, `X` when a file is missing. The trace line is unchanged. A panel state change during the
  load makes a pulse `INCONCLUSIVE` and fails a rehearsal; a change counts when `bl_power` changes, or
  the brightness while the backlight is on (`bl_power` 0). A brightness rewrite while `bl_power` is 1 to 4
  costs nothing and is only reported. Logs without the panel field are judged as before.
- **The plug:** the hand rests on the desk next to the plug and does not hold it (holding it for 35 s
  risks a brief loss of contact). During the charging it pulls the plug only at the stop cue (3 chimes),
  or by the window's rule (window closed, PC stopped or silent). The later planned unplug and replug cues
  are unchanged.
- **At the desk:** the Bluetooth keyboard switched off at its own switch; the cable goes directly to the
  PC's port, no hub and no wall charger; nobody presses the phone's Power key during the pulse (it would
  switch the screen, a load step, and make the result `INCONCLUSIVE`).
- **The window again before the load.** On USB with charging off the battery current is 0 and the voltage
  may creep up after the preflight, so every load (also the rehearsal's) reads the voltage in its own
  register snapshot right before the load and refuses outside 3.90 to 4.02 V, with the same message.
- **Undone on a refusal.** The preflight checks the window first, from one snapshot, before any setup, so
  a battery still too high changes nothing on the phone. A refusal after the setup switches the screen
  back on and ends the blocker; a screen-off call that fails on the phone ends its blocker at once.
- **8 min idle after boot.** The preflight's two snapshots wait until the phone has been up 480 s
  (`IDLE_S`), with the screen off and the blocker held, then the settle times as before.

## Second try (2026-12-20)

- Start: drained to 3.965 V at rest (`build/roadmap/drain/`, judged in rest pauses: under about 0.5 to 0.8 A the old
  battery's voltage dips about 0.38 ohm worth, so a loaded estimate stopped the first drain after 52 s), then 3.996 V
  on the cable at the load, 27.4 C, screen held off (panel 4/140 in all readings), sleep blocker held.
- The first boot of the trial image stopped about 8 s in and the phone restarted into riverX12 (journal ends at
  8.3 s, pstore empty). The second boot came up; the pulse ran from that boot.
- Pulse: charging from 0.53 s (`1006` 47 -> 03, `1007` 08 -> 28), 380 to 453 mA into the battery, highest 4.128 V.
  The start allowance ended at 3.19 s with no stop.
- At 5.05 s, in one sample: `1006` 03 -> 46 (not charging), `1610` 08 -> 00 (AICL done cleared), `1107` 0a -> 00,
  `110b` 95 -> 13, `1007` 28 -> 08. The module stopped at once. The watchdog had not barked (bark expected near 16 s).
- Reading (to be checked): the charger itself dropped out of charging and restarted its input detection, which looks like
  an input event (the PC port near its 500 mA limit, or a contact change) rather than the watchdog. The raw USB input
  current sense rose to 200800 uV during the pulse.
- The cable was moved once before the load (not during it) and never unplugged; the hand rested next to the plug
  during the pulse. A loose contact is therefore possible but not shown.
- USB contact check afterwards on riverX12 (about 8 readings a second, 30 s each: still, plug pressed, cable moved):
  USB voltage 4.94 to 5.04 V in every phase, no reading below 4.5 V, no gap over 0.15 s. A loose contact is therefore
  unlikely; the input limit of the PC port is the leading reading.
- No same-day start test: the abort gives the start behaviour already; the next step is a desk analysis of `1107`,
  `110b` and `1610` and of the input limit, then a new plan for the pulse.

## Plan for the third try

Prepared on the PC on 2026-12-20, from the desk analysis of the second try's abort; nothing of it has run on the
phone. **Approval: pending, Rehearsal: pending** (the lines at the top).

**Reading of the second try (inferred, strong evidence):** at 5.05 s the chip dropped and restarted its own input.
`0x1006` went to state 6 (pause, not inhibit 0 or terminate 5), `0x1107` (effective input limit) 500 -> 0 mA,
`0x110b` lost bit 7 (input soft start done), `0x1610` lost bit 3 (AICL done), and the USB voltage jumped to its
unloaded 5.03 V in the same sample, before the module's stop mark. It came back by itself (`1107` `0a`, `110b` `95`
in the read afterwards). The raw USB input current sense stayed flat while the battery current moved, so the chip was
regulating at the PC port's 500 mA input limit for the whole pulse. With the handover setting `0x1380` = `c8`
(suspend on collapse on, AICL off) a dip there restarts the input instead of lowering the limit. The 2026-12-15
pulses had `0x1380` = `54` from the trial driver and ran 20 s. Watchdog, inhibit, termination, safety timer,
temperature and a missing battery are ruled out by the registers. The first try's event at 0.53 s (`1610` bit 3
falling at charge enable) is probably of the same kind.

**The change: a lower charge current, so the input is no longer at its limit.**

- `0x1061` (fast charge current, 50 mA a step) = `06`, 300 mA, written with readback before anything is armed. Budget
  (inferred): 500 mA x 4.86 V = 2.43 W available; 300 mA x 4.1 V into the battery plus the screen-off phone and
  losses is about 1.6 to 2.2 W, so about 0.33 to 0.46 A of input, below the limit.
- It goes back to `14` (1 A, the handover value) with readback, up to 3 tries, only after charging off is verified.
  If charging off is not verified it stays at `06`: the lower value is the safer one while charging may be on. The
  recovery mode does the same. Only the constants `06` and `14` are ever written there; 1 A stays the ceiling.
- During the pulse every sample must read `0x1061` = `06`; any other value is "a charge limit changed".
- The PC script's handover check (preflight, before each load, `post`, `recover`) also needs `1061: 14`, so a `06`
  left behind is reported as "registers not at handover values" and leads to `recover`.
- Charge current stop at 450 mA instead of 700 mA: with 300 mA asked, more means the setting did not take.
- Expected: about 300 mA into the battery, the voltage near 4.06 to 4.10 V instead of 4.128 V, further from the
  analyser's 4.15 V full point and from the 4.10 V inhibit point. The 100 mA "charging" check at 8 s still applies.
- Unchanged: `0x1070`, `0x1370`, `0x1380`, `0x1362` and everything listed under "Never written" (`0x1090` to `0x10a3`,
  `0x4809`); the PR #239 charger code is not used. The image and the phone script are unchanged; the start window,
  the screen held off, the start allowance and every other stop stay as for the second try.

**A brief non-charging state is still an abort (decided).** Before the bark the module keeps stopping on a
non-charging state from 3 s, also when it is an input restart: tolerating one would mean charging logic that has not
been tried, and a restart near the bark would blur the verdict. It now names the cause: `ABORT the charger state is
not a charging one: input restart (1107 00 or 110b bit 7 clear)` when `0x1107` reads 0 or `0x110b` bit 7 is clear, and
the plain text otherwise. If it still fires at 300 mA, the PC port cannot hold the pulse; the next step is then the
input settings (`0x1380` = `54` as on 2026-12-15, restored to `c8`), with its own record change, not more tolerance.

**After the bark** the analyser makes any sign of an input restart (`0x1107` = `00` or `0x110b` bit 7 clear in a
sample) `INCONCLUSIVE`, never `CUTOFF SEEN`, because a restart also drops the current to zero.

**More data per sample:** `0x110a` (AICL status), `0x1106` and `0x1108` (input limit maximum and the one detection
found) are read and logged with the other registers; read only. Sampling stays every 250 ms: a faster start was left
out to keep the change small.

**Host tests (PC only, no phone):** `tests/river-charger/watchdog-cutoff/test_cutoff.py` covers the order (`1061=06`
first, charge enable only with `06` in place, `1061=14` only after charging off is verified), 1061 at `06` refused at
the start, `14` or `28` during the pulse a stop, 450 mA a stop and 450 mA exactly not, a failed `06` write (nothing
armed, 1 A back), a failed `14` write (retried; after 3 failures `COULD NOT VERIFY RESTORATION` with `06` left), charging
off not verified (`06` left), recovery with and without reads, and the input restart named with either sign.
`test_analyse.py` covers the new `INCONCLUSIVE` after the bark and the named `ABORTED` before it.

**Before the third pulse:**

1. Review of the module change and this section by Alexander.
2. Rehearsal (`watchdog-cutoff.sh rehearse`, reads only, no hands). The new module loads without `arm`, so it writes
   nothing; the rehearsal shows the three new registers in the samples. Write the result in the `Rehearsal:` line.
3. Approval in the `Approval:` line, for one sitting, battery 3.90 to 4.02 V at rest as before.
4. The PC journal: save `journalctl -k` for the boot window into the run folder (the second try's first boot reset
   about 13 s in with an empty pstore, inferred not a panic); after any unexpected restart list `/sys/fs/pstore` and
   `/var/lib/systemd/pstore` on the first boot.

## Fact-check of the second try (2026-12-21)

A desk review of the raw files of both tries, step 1 and the contact check changes the
reading under "Plan for the third try":

- **The input limit was reached; a collapse is not shown.** The USB current sense read
  200.6-200.8 mV during the pulse, 0.50 A at Qualcomm's 0.4 V/A for PMI632 (inferred: scale not
  calibrated on river). The USB voltage stayed at 4.853-4.865 V until the sample before the
  event, and the live collapse and under-voltage bits (`0x1310` bits 0 and 2) read 0. A dip
  shorter than one sample (0.26 s) is not excluded; the latched `0x1318` was not read.
- **The same short input dropout happens with charging off.** Step 1's pet load
  (the pet run in `build/river-charger/watchdog-bite/`, charge enable 0) shows `0x1610` 08 -> 00 with the USB
  voltage at its unloaded 5.046 V; a read-only rehearsal cleared `0x1610` too. The contact
  check of 2026-12-21 judged USB voltage only: in 16 of its 710 samples the input current sense
  read 0-129 uV while the USB voltage stood at 5.03 V, which is the same mark, in four clusters,
  none while the cable was moved. So that check does not clear the input either.
- **Leading lead (not proven):** the phone script reads the USB input ADC four times a second;
  the 2026-12-15 pulse script never read it. Qualcomm's later driver has a PMI632-only workaround
  (`USBIN_ADC_WA`) around exactly the USB voltage read. A read-only test decides it, before any
  pulse.
- `0x1380` = `54` on 2026-12-15 is computed from the trial module's write table (also Motorola's
  Android value), never read back; on 2026-12-20 `c8` is read back in every sample.
- `0x110b` bit 7 "input soft start done" is the older chip's name; the PMI632 header does not name
  it. `95` -> `13` also changes the power-path field (bits 2:1).
- **The record is wrong about the rehearsal's window:** `watchdog-cutoff.sh rehearse` uses
  3.80-4.10 V (the last rehearsal ran at 4.0825 V), not 3.90-4.02 V.
- One boot of the trial image on 2026-12-21 fell back to riverX12 after about 8 s;
  unexplained.

Consequence: the third try as prepared (300 mA, unchanged phone script) would very likely meet
another dropout. The plan of 2026-12-21 replaces it with run A (the same module, no USB ADC reads
in the pulse window) and, only after an input restart, run B (`0x1380` = `54`, `0x1362` = `08`,
read back and restored), after a read-only dropout test.

## Runs A and B (2026-12-21)

### The dropout test that decided them

Read only, on the installed riverX12, nothing written, no charging: a reader sampled `0x1006`,
`0x1107`, `0x110b`, `0x1310` and `0x1610` about 187 times a second for 10 minutes per round
(`build/river-charger/dropout-watch/`, git-ignored; raw files in its `runs/`).

| Round | USB input ADC reads | Dropouts (`0x1107` 00 or `0x110b` not 95) |
| --- | --- | --- |
| 1 | none | **0** in 112,061 samples |
| 2 | USB voltage, 4 a second | **38** in 2400 reads (1.6 %); each began in the same millisecond as a read; 107-129 ms long |
| 3 | USB current sense, 4 a second | **0** in 2400 reads |
| 4 | both, 8 a second each | **134**, every one right after a voltage read (2.8 % of 4800) |
| 1b | none (repeat) | **0** in 112,071 samples |
| 4b | both (repeat) | **106**, every one right after a voltage read (2.2 %) |

Reader `watch.py` SHA-256 `fea13d3b4181dd64668797a1a6cfa5ee6cec7565761b1dfe549280690eeeea00`, rounds
`rounds.sh` `852c4e9bec339aa8913bac6aa67a398287975e44ab052024ce06586952f43e08`.

**Result: reading the USB input voltage ADC is what restarts the PMI632's input** (278 of 278 dropouts; the current sense never), at handover
settings, with or without charging. The cutoff tries of 2026-12-20 read it four times a second;
the 2026-12-15 pulses did not. This fits Qualcomm's PMI632-only `USBIN_ADC_WA` in later
drivers. Registers read for the first time (riverX12, handover): `110a` 00, `1110` 80, `1318` 00,
`1282` c5, `1360` 08, `1381` 04, `1384` 00, `1661` 02, `1607` 00, `1670` 03.

### What changed

- **Phone script:** the sampler never reads the USB input ADC; `usb=`, `usb_i=` and the trace's
  `usb_uv=` read `X`. The module's samples carry the input state (`0x1310` plug-in, `0x1107`,
  `0x110b`, and new `0x1110`). Load mode `pulse-b` for run B, under the same one-use pass.
- **Module** (source SHA-256 `c21c60a5125d4d297f58fbc6b2dff9867da805d1d9b23d50082219c56552dbee`,
  built twice in its folder, same module): samples also `0x1110` and `0x1362`; refuses to start
  unless `0x1380` = `c8` and `0x1362` = `0c`; a change of either during the pulse is a stop. With
  `motorola_input=1` (run B only) it first writes `0x1362` = `08`, then `0x1380` = `54`, each read
  back (nothing is armed if either fails), and puts back `c8` and `0c` at the end whatever
  happened; `recover=1` also writes `c8` and `0c`. Everything else as for the third try: 300 mA
  (`0x1061` = `06`, back to `14` only after charging off is verified), 16 s bark, no pet, 35 s
  window, 42 s independent stop, every stop rule above.
- **After an independent review (same day):** the module refuses to start while `0x1107` reads 00
  or `0x110b` bit 7 is clear; in run B it waits 1 s after the input writes and arms nothing if the
  input restarted then. The PC script allows at most four pulses a day and run B only after a run A
  of the same day ended on an input restart. The sitting window now also recognises run B's pulse
  (its alarms for a silent or ended PC script were blind to it).
- **Analyser:** a cable out (`0x1310` plug-in clear) during the pulse makes it `INCONCLUSIVE`;
  the trace check accepts samples without a USB voltage. **PC script:** start window
  3.80-4.02 V at rest (3.90 before; the battery rests at 3.88 V and a drain needs hands);
  `RUN=B` selects run B; the handover check also needs `1362: 0c` and `1380: c8`.
- Earlier modules, rebuilt from their git sources to the same sums and kept in
  `build/river-charger/watchdog-module-cutoff-kept/`: first `ec63c0df…`, second `6d9aabc0…`,
  third `efd5752e…`.

Host tests: `test_cutoff.py` (new: run B's order and way back, failed input writes, input
settings moved in both runs, leftovers refused, recovery of `54`/`08`, an input restart after run
B's writes, a start refused mid-restart), `test_analyse.py` (no
USB reads, cable out after the bark), `test_pc.py` (window 3.80 V, `pulse-b` pass rules),
`test_sitting.py`: all pass.

### The runs

| Run | When | Module load |
| --- | --- | --- |
| A | first | `arm=1` |
| B | only if A ends on an input restart | `arm=1 motorola_input=1` |

At most four pulses in the sitting (A, a repeat of A after `CUTOFF SEEN`, B, a repeat of B).
Run B's writes of `0x1380` and `0x1362` are new against the list under "Writes, complete"; they
are Motorola's own PMI632 values and are read back and restored.

### Runs of 2026-12-23

Rehearsed again the same day: the first rehearsal stopped at its battery check, which read 3.790 V and -208 mA while
the system was still starting. The PC script now waits until 90 s after boot before that check. The second did not
reach Motorola's fastboot because it was started from the trial kernel, where `reboot bootloader` was an ordinary
restart: always start from riverX12. The third passed.

| | First run | Repeat |
| --- | --- | --- |
| Bark after arming | 15.83 s | 16.27 s |
| Battery current at zero, after the bark | 8.6 s | 8.4 s |
| Time left to the first software stop | 9.6 s | 9.7 s |
| Bite mark (`0x160c` back to 01), after the bark | 8.4 s | 8.2 s |
| Highest battery reading | 3.912 V, 291 mA, 25.2 C | 3.908 V, 291 mA, 25.9 C |
| Input restarts | none | none |
| Registers before and after | equal | equal |

- The chip stops the battery current by itself when its timer is not petted. `0x1006` goes from 03 to 47 at that
  moment, but **charge enable `0x1042` stays 01**: that register does not show whether the chip is charging.
- The 300 mA limit works: about 290 mA reached the battery.
- Not shown: the cutoff with the charger driver's own timer setting (bark about 128 s), with a hung kernel, or
  after a reset ([step 3](river29-charge-reset.md)).
