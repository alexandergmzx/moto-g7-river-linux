# River charging under Linux: design of steps 4 and 5 (2026-12-18)

Paper design. Nothing was built, run or approved, the phone was not contacted, and no text here is
meant for submission. Step 4 shows the temperature and voltage stops. Step 5 is one full charge to
4.20 V with the readings continuing after the stop. Each step needs its own record and its own yes.

**How to read it.** A statement with a source tag is a fact from that source. **(assumed)** marks
anything inferred or not yet seen on river. **(proposal)** marks a design choice that is open to change.

| Tag | Source |
| --- | --- |
| [D:n] | Trial driver, `build/river-charger/linux/drivers/power/supply/qcom_smbx.c` line n, commit `f2fc5248913d`, file SHA-256 `844b999a…` |
| [G:n] | Gauge driver `qcom_qg.c` in the same tree, line n |
| [T:n] | River's device tree in the same tree, `sdm632-motorola-river.dts`, line n |
| [P:n] | `build/river-charger/supervised-trial/pulse.sh`, line n |
| [R] | [Register notes](river-charger-registers-2026-12-18.md) |
| [L:n] | Motorola's `smb5-lib.c`, line n, the commit named in [R] |
| [E] | [Pulse record of 2026-12-15](../../devices/river/approvals/river29-charging-pulses.md) and its raw samples |
| [C], [B] | [Step 2](../../devices/river/approvals/river29-watchdog-cutoff.md) and [step 1](../../devices/river/approvals/river29-watchdog-bite.md) records |

## What decides the plan

1. **The present driver cannot run with the chip's timer armed.** Every check refuses a running timer
   ([D:1223], called at [D:1571]), and a bark latches a stop ([D:1973]). So a pass in step 2 does not by
   itself protect step 5. That needs a driver change and its own proof with a short pulse.
   See [Hardware dead-man](#hardware-dead-man-during-step-5).
2. **A charge cannot be paused near the top and then resumed.** The inhibit setting should make the chip refuse a
   charge that starts above about 4.10 V ([R], **assumed**: never seen on river), and the driver latches a stop on that state ([D:1544]). A slice of at most
   45 min must therefore end in a fresh confirmation without switching off. See
   [the confirmation rule](#confirmation-every-30-minutes).
3. **The current driver source has not run on the phone.** The pulses used module `ab2dbb13…` [E]. The
   source read here matches the later `termination-candidate/qcom_smbx.ko`, `1d93c9d1…`, which holds
   the charge-enable readback and the stop at states 0 and 5. Step 4 starts with a control pulse for this reason.
4. **Reading after the stop needs no driver change.** After a latched stop the gauge and the registers stay
   readable. A driver change is needed only to watch the chip with charge enable left on.
5. **After the stop, software has no further lever.** Charge enable is already 0. If the voltage still
   rises, the cable has to come out, or the USB input has to be suspended, which is a new register write.

## Software thresholds today

| Stop | Driver: latched, every 5 s | Phone loop: every sample | Can it be shown without heat or overcharge? |
| --- | --- | --- | --- |
| Battery too warm | above 45.0 °C [D:423], [D:1651] | above 40.0 °C [P:30] | yes, lowered threshold |
| Battery too cold | below 10.0 °C [D:422], [D:1650] | below 15.0 °C [P:30] | yes, raised threshold; same comparison (optional) |
| Temperature rise | none | more than 8.0 °C above the start [P:31] | yes, lowered threshold |
| Voltage too high | above float + 50 mV = 4.25 V [D:421], [D:1640-1643] | above 4.23 V [P:28] | yes, lowered threshold |
| Voltage too low | below 3.00 V [D:425], [D:1642] | below 3.40 V [P:28] | not in step 4 |
| Current | none | outside -150 to +700 mA [P:29] | not in step 4 |
| Input limit | above 500 mA, `0x1370` or `0x1107` [D:1596], [D:1605] | above 500 mA, `0x1107` [P:32] | not in step 4 |
| Chip's over-voltage bit, `0x1007` bit 1 | [D:1614]; also by interrupt [D:1915-1925] | none | **no** |
| Chip's hard temperature bits, `0x100d` bits 3:0 | [D:1623] | none | **no**: needs real heat or a write to the limit registers |
| A failed read of a register or the gauge | any failure latches [D:1565-1638] | any failure ends the loop [P:21-26] | host test only |

- Voltage and temperature come from the gauge ([D:1499-1529]). The voltage is one last ADC sample ([G:162-173]),
  without averaging. The temperature is the battery thermistor through the PMIC ADC ([G:225-230]).
- The driver does not notice a frozen gauge. Only the loop can.
- The charge current limit is compared as a register (`0x1061`, [D:1587]), not as measured current.
- The [host test](../../tests/river-charger/test_disable.py) replaces `smb_local_check()` with a stub (its line 56).
  **No host test covers the voltage or temperature comparison today.** Add one before step 4.

## Timing: the 5 s check and the 20 s dead-man

| Event | Behaviour | Source |
| --- | --- | --- |
| Confirmation (`1` to `river_confirm`) | runs the full check first. Only a pass renews the 20 s and the backstop. If charging is off, it then sets `0x1042` and reads it back | [D:1808-1833] |
| Periodic check | first 5 s after enabling, then every 5 s, or earlier if less time is left | [D:1844], [D:1750-1752] |
| Threshold crossed | off at the next check or confirmation, whichever comes first: at most about 5 s, plus work-queue delay | [D:1747], [D:1808] |
| Disable | write and read back, up to 3 tries 50 ms apart. On failure it is retried every 5 s and confirmations are refused | [D:1345-1372], [D:1726-1731], [D:1789] |
| No confirmation for 20 s | latched stop, registers put back | [D:1742-1744] |
| A late confirmation | does not extend: latched stop, `-ETIMEDOUT` | [D:1796-1800] |
| Backstop, 25 s after the last confirmation | clears charge enable without the lock, no readback, latches. Registers stay changed until the check work or an unload | [D:1761-1768] |
| `0` to `river_confirm`, or the cable gone | **pause, not latched**: a later `1` charges again | [D:1804], [D:1692] |
| Suspend while charging | latched stop | [D:2983-2985] |
| After any latch | `-EPERM` until the module is loaded again. **The driver does no more checks** | [D:1789], [D:1737] |

- Confirming does not move the periodic check, so a loop that confirms every 5 s gives two checks in each 5 s.
- The plug interrupt does not stop charging. It only schedules the status work ([D:1941-1957]).
  After a pull, `0x1042` can stay 1 for up to 5 s. A quick replug within that time goes unnoticed.
- **A cable pull can be followed by charging again without a refused confirmation.** The periodic check pauses, the cable
  returns before the next `1`, and that `1` passes the check and enables again ([D:1692], [D:1803-1833]). So the loop must read
  the state line before every `1` after the first, and end if it says `charging=0`. It also ends at the first refused
  confirmation and never retries. A window of milliseconds between the read and the write remains; only a driver change would close it.
- A hung kernel runs none of this. Then only the chip's timer, if step 2 proves it, or the cable helps.
- Measured [E]: the timeout stopped at the 20 s deadline. In the manual pulse the first gauge sample after
  the stop still read the old current. Judge the stop by the write trace, and the current by the following samples.

## What steps 1 to 3 must have shown

| Result needed | Step | Step 4 | Step 5 |
| --- | --- | --- | --- |
| The outcome row says "go on"; registers read back as before; fastboot charges afterwards | 1 | required | required |
| Whether a pet before the bark restarts the count | 1 | no | required for a timer inside the driver |
| `CUTOFF SEEN`, and the repeat that [C] asks for | 2 | verdict known | required for the not-watching mode, or else the fallback |
| Whether a bite blocks charging until a cable pull | 2 | known | known, or a later stop is misread |
| What a forced reboot, a crash and a long Power press leave in `0x1042` | 3 | required: it decides "cable out first" after a crash | required |
| The fallback reset leaves `0x1042` = 0, with a pulse on | 3 | no | required if step 2 says `NO CUTOFF` |
| Recovery load tried, registers back | 1 to 3 | required if it was needed | required |

With `INCONCLUSIVE`, `ABORTED` or an unrestored register, neither step starts. Step 5 also needs every step 4 row
passed with **the same module file**. If the step 5 module differs, repeat the control pulse and one lowered stop.

## Step 4: temperature and voltage stops

### Method: thresholds that can only tighten (proposal)

The limits are compile-time constants, so a small variant is needed. Two read-only load parameters,
off by default, apply **only while charging is already on**:

- The check before enabling still uses the normal limits and passes. `local_charging` is set only after
  the enable readback ([D:1833]).
- The first periodic check, 5 s later, uses the lowered limit and stops. No control is written during the pulse.
- `min()` against the built-in value means that a typing error can never raise a limit.

| Lines | Change |
| --- | --- |
| after [D:471] | add `river_test_vbat_max_uv` and `river_test_temp_max_decic`: `uint`, mode `0444`, 0 = off |
| [D:1561] | add locals `vbat_max_uv` and `temp_max_decic` |
| after [D:1641] | `vbat_max_uv = float_uv + PMI632_LOCAL_VBAT_MARGIN_UV`, `temp_max_decic = PMI632_LOCAL_TEMP_MAX_DECIC`; while `chip->local_charging`, take `min()` with each parameter that is not 0 |
| [D:1643], [D:1646] | use `vbat_max_uv` in the comparison and in the message |
| [D:1651], [D:1654] | use `temp_max_decic` in the comparison and in the message |
| armed probe | log both values, so that the kernel log shows which limits were in force |
| `test_disable.py` | test the real `smb_local_check()` at 4 250 000 / 4 250 001 µV, 450 / 451, 100 / 99, with each parameter, and with a parameter above the built-in limit, which must have no effect |

The constants at [D:421-425] stay. The loop gets the same two values plus a lowered rise, as arguments, applied from
the first sample after enabling. `pulse.sh` stays as it is, as the evidence for 2026-12-15; the loop is a new file.

### Runs

Start conditions as in [E], rest voltage 3.80 V to below 4.10 V, 500 mA from the PC port, cable in reach.
Each pulse is bounded by the 20 s dead-man. The driver stops latch, so each needs a fresh module load.

| Run | Load | Lowered threshold | Expected |
| --- | --- | --- | --- |
| 0 Control | 1 | none | current flows, states 3 or 4, stop by hand, `latched=0` |
| 1 Loop, voltage | 1 | loop: rest + 50 mV | loop writes 0 within about 2 s, `latched=0` |
| 2 Loop, temperature | 1 | loop: start - 1.0 °C | the same |
| 3 Loop, rise | 1 | loop: allowed rise set to -1.0 °C | the same, with the rise message |
| 4 Cable pull | 1 | none | `charging disabled: no USB input` within about 5 s of the loss; loop ends; **no charging after the replug** |
| 5 Driver, voltage | 2 | driver: rest + 50 mV | `battery at … uV, allowed …`, latched, about 5 s after enabling |
| 6 Driver, temperature | 3 | driver: start - 1.0 °C | `battery temperature …`, latched, about 5 s after enabling |

- Why rest + 50 mV: on 2026-12-15 the rest readings were 4.010 to 4.014 V and, with current flowing, 4.099 to 4.129 V [E].
  The limit falls between the two. If the voltage does not cross it, the run is inconclusive. Do not lower it further.
- "Rest" is read again before each run, at least 1 min after the last pulse: the first sample after a pulse was still
  4.037 V against 4.014 V before it [E], and a limit taken from that reading would leave little margin.
- Runs 5 and 6 confirm once and leave the loop's own limits normal, or the loop could act first.
- Run 4 confirms every 5 s, or the 20 s deadline could be mistaken for the cable stop. Replug after the
  stop is logged and watch 30 s. While the cable is out, the phone's own load can exceed the loop's 150 mA
  discharge limit: log it for this run only, do not act on it, or the loop hides the driver's stop.
- Duration: seven short pulses and three loads are more than the plan's 10 min. Allow 15 to 20 min **(assumed)**.

### Evidence for a pass

1. Trace: one enable write to `0x1042`, then one disable write at the expected time, no lost events. Replace the register filter of
   `trace-manual.sh` by one that records every `regmap_reg_write` on map `0-02`, so that the trace also shows no such write to
   `0x1090`-`0x10a3`. This event does not cover bulk writes or the interrupt controller's own writes; item 5 checks the result. `check-manual-trace.py` accepts only an unlatched manual stop, so a new checker is needed.
2. The kernel log names the right reason, value and limit. Another reason, such as `no confirmation`, is not a pass.
3. Two consecutive current samples within 50 mA of zero, within 5 s of the disable write. Run 4 is different, because the battery
   then supplies the phone: no sample above +50 mA after the disable write, and within 50 mA of zero once the cable is back.
4. The state line shows `charging=0 disable_failed=0` and the expected `latched`.
5. After each unload the saved registers and `0x1090`-`0x10a3` equal preflight.
6. The charger chip's own limits were never written. The [plan's register rule](#not-touched) holds.

**What a pass does not show:** that the thermistor follows real cell heat, that 45 °C or 4.25 V would be read
correctly, any protection by the chip, or anything while the kernel hangs.

## Step 5: full charge to 4.20 V

### What to expect

- Limits as now: 4.20 V, 1 A, 500 mA input. The battery got 0.30 to 0.36 A [E].
- From the 25 °C table in the device tree ([T:77], `ocv-capacity-table-3`) and 3000 mAh ([T:25]):

| Rest voltage at start | Charge to 4.20 V | Time at a constant 350 mA | Planned time |
| --- | --- | --- | --- |
| 4.05 V | about 420 mAh | 1.2 h | 2.5 to 3 h (plan) |
| 4.00 V | about 570 mAh | 1.6 h | 2.5 to 3 h |
| 3.80 V | about 1430 mAh | 4.1 h | up to 5.5 h |

  The planned times add the falling current near full **(assumed)**. 4.20 V is about 86 % of this cell's table, which ends at 4.38 V.
- Order **(assumed)**: state 3, then 4 near 4.20 V with falling current, then 5 at about 0.10 A [R].

### The stop at full

- The chip should stop at -101.7 mA by its own ADC [R]. Never seen on river.
- The driver sees state 5 at its next check, logs `stopping session at charger state 5`, latches and puts the
  registers back ([D:1535-1552], [D:1694]). There is no debounce: one reading is enough.
- State 0 (inhibit) also latches, as a different result. Only "state 5" with a falling current before it counts as full.
- If the chip clears `0x1042` by itself when it stops, the driver reports `charge command readback failed`
  instead ([D:1681-1683]). Record it as its own result.
- If the chip never stops: end the run when the current stays below 60 mA for 5 min in state 3 or 4 (proposal), or at the time limit.

### Recharge

- The chip's recharge voltage reads 4.1999 V, the same as float, with three samples [R]. With charge enable left on it would
  probably restart as soon as the battery relaxes, again and again **(assumed)**.
- The present driver hides this: it switches off at full, and only a new load charges again.
- Do not change `0x107e`/`0x107f` in step 5. For daily use (step 6) the simple route is software: charge enable off at full, on
  again at a lower rest voltage. It must be below about 4.10 V, or the chip's inhibit refuses the start (proposal).

### Motorola's PMI632 workaround

- Only the PMI632 gets it (`CHG_TERMINATION_WA`, `qpnp-smb5.c:286-287`). The comment gives the reason: after the stop, with the
  battery helping to supply the system, the battery switch may open late, "leading to unintended charging of battery" [L:3010-3016].
- Entry: state 5 **and** 100 % on the gauge, then a 5 min wait [L:3017-3021]. It then takes the gauge's charge count as reference [L:4604-4611].
- Above reference + 0.75 % it suspends the **USB input** and looks again after 1 min. Below + 0.50 % it
  resumes the input and looks every 5 min [L:4636-4647].
- Motorola's own loop on top stops charging at 146 mA (`qcom,iterm-ma`): 100 % on the gauge, voltage near float and
  three 1 min checks in a row [L:5140-5180], [L:5633-5643]. It starts again at 99 % or less [L:5644-5648].
- River cannot copy this yet: the Linux percentage is set at boot and does not follow the battery. The condition also needs
  charge enable left on after the chip's stop. Switching it off at full avoids that state **(assumed)**; the 30 min watch tests exactly this.

### Keep-reading variant

**K1, charge enable off after the stop (recommended for the first full charge).** Driver: **no line changes**.
Only the phone loop is new. Against `pulse.sh`:

| Line | Today | K1 |
| --- | --- | --- |
| [P:12-20] | on exit, verify off or say to unplug | the same, and also before the watch phase starts |
| [P:21-33] | sample, stop on a limit | also read `0x1006`, `0x1007`, `0x100d`, `0x1042`, `0x110b`, uptime and a running charge total (mAh) |
| [P:40] | a hang-up ends the script | runs as its own service on the phone, not inside the SSH session, or a Wi-Fi loss ends the charge |
| [P:43] | one confirmation | one every 5 s, only with a valid lease (below) and `charging=1` in the state line |
| [P:46], [P:65-66] | 26 rounds of 1 s | 5 s rounds until full, a stop or the time limit; stop at a 15 s gap |
| [P:49-57] | manual stop in round 7 | removed |
| [P:58-63] | charge enable 0 ends the script | the same for a refused confirmation, because a confirmation also runs the check and can be the one that finds state 5: check `latched=1` and the kernel log. With "state 5", go to the watch phase. Any other reason: result `ABORTED`, but still read for 5 min |
| new | none | watch phase: 30 min, one sample every 5 s, **no confirmation written** |

One sleep inhibitor must cover the charge, the watch and the unload (`trace-manual.sh` has one, `pulse.sh` alone does not).
A suspend would end the charge with a latch, or leave a gap in the watch.

In the watch phase the 4.25 V driver trip no longer runs, because the driver stops checking after a latch. The loop raises the alarm itself.

**K2, charge enable left on after the chip's stop (optional, later).** It shows recharge and the case Motorola works around.
It keeps every other check, the 20 s dead-man and the 4.25 V trip alive, and the confirmations must go on.

| Lines | Change |
| --- | --- |
| after [D:471] | `river_hold_s`: `uint`, `0444`, default 0 = today's behaviour, at most 1800 |
| after [D:609] | `bool local_full; ktime_t local_full_since;` and their comments after [D:566] |
| [D:1537] | add a local for the age of `local_full_since` |
| [D:1543] | take `SMB5_TERMINATE_CHARGE` out of the shared stop. New case: with `river_hold_s` = 0 stop as today; on the first sight set the two fields and log once; after `river_hold_s` return `-ETIME` (latched stop); otherwise return 0 |
| [D:1544-1548] | unchanged: states 0, 6 and 7 still stop |
| [D:1549-1550] | if `local_full` is set and the state is 1 to 4 again, log `charging resumed after full` and return `-EIO` (latched stop) |
| before [D:1820] | clear `local_full`: a pause does not latch, so a later start would otherwise stop at once as "resumed after full" |
| [D:1857-1863] | add `full=` and `full_age_ms=` to the state line |
| `test_disable.py` | state 5 with hold off, with hold on, after the hold time; resume after full; states 0, 6 and 7 during the hold |

Nothing else changes: not the limits, the latch, the 5 s, the 20 s, the backstop or the restore. K2 ends at the **first** recharge, which is
the result wanted, and the loop then continues as K1. If daily use switches off in software at full, K2 may never be needed.

### Stop table for step 5

| Condition | Who | Result | Afterwards |
| --- | --- | --- | --- |
| Voltage above 4.23 V | loop, at most about 5 s | charging off | `ABORTED`: gauge and charger disagree. Do not raise the limit in the same run |
| Voltage above 4.25 V | driver | latched | the same |
| Over-voltage bit or interrupt | driver | latched | no repeat before the cause is known |
| Battery above 40 °C, or 8 °C above the start | loop | off | let it cool; not resumed the same day |
| Battery above 45 °C or below 10 °C | driver | latched | the same |
| Current above 700 mA, or discharge above 150 mA, while charging | loop | off | check the input and the load |
| Effective input above 500 mA, or a limit register changed | driver | latched | compare all registers |
| State 5 | driver | latched | **full**: 30 min watch |
| State 0, 6 or 7 | driver | latched | not full; find the reason |
| Current below 60 mA for 5 min without state 5 (proposal) | loop | off | "chip did not stop"; 30 min watch |
| Charge total 25 % above the table's value for the start voltage (proposal) | loop | off | gauge, table or stop is wrong |
| 15 s without a loop round | loop | off at the next round; the driver acts at 20 s | find the stall |
| Voltage and current both identical for 12 samples (proposal) | loop | off | gauge frozen. Voltage alone is not enough near 4.20 V, where it is nearly constant |
| A read fails, or a confirmation is refused | loop | off, never retried | read the kernel log: "state 5" there means full (row above) |
| Cable gone | driver within 5 s, or loop | pause; the loop ends | see "cannot be resumed" below |
| No answer from the owner | loop | off | stays off |
| Time limit of the record: 3.5 h from 4.00 V or more, 6 h from less (proposal) | loop | off | not full; plan again |
| Charge enable cannot be verified off; log silent 15 s; oops | person | **cable out first** | recovery path of [C] |

### The 30 min watch after the stop

| Sign | Reading |
| --- | --- |
| Voltage falls at first, then levels; current 0 or slightly negative | good: no creep |
| 1 min average of the voltage 10 mV above its lowest 1 min average since the stop (proposal; a single low sample under load must not set the reference) | creep suspected: alarm |
| Current above +50 mA for three samples with `0x1042` = 0 (proposal) | battery charges while disabled: alarm |
| Voltage above 4.25 V | alarm, **cable out** |
| `0x1042` not 0, or state 1 to 4 | alarm, cable out |

A person has to be able to reach the cable during these 30 min. The alternative, a USB input suspend (`0x1340` bit 0)
as Motorola does, is a new write and is not part of this design.

### Confirmation every 30 minutes

- The PC asks at 30, 60, 90 … min after the start. Without an answer within **10 min** charging ends.
- The rule must not depend on the PC. The phone holds a **lease**, an end time on its boot clock (proposal):
  - start: lease until 40 min;
  - an answer to question *n* sets it to 30 × (*n* + 1) + 10 min. An early answer does not buy extra time;
  - the loop reads the lease before each confirmation. Missing, unreadable, or further ahead than 40 min means "expired";
  - at expiry the loop writes `0`, verifies off and does not start again, whatever arrives later.
- Longest time without a person's answer: 40 min, plus one 5 s round. If the loop itself dies, the driver stops 20 s after its last confirmation.
- If the PC or Wi-Fi fails, the phone stops by itself when the lease ends. Whether a silent PC should stop it sooner is an open question.
- Messages contain no private detail. An unanswered run stays off until the owner decides.

| Mode | When allowed | Limit |
| --- | --- | --- |
| In sight | always, also with no proven cutoff | slices of at most 45 min, held on the phone as a second end time: charging ends at the **earlier** of the lease and the slice end |
| Not watching | only with a proven cutoff **that is active during this run**, or the proven fallback | the lease |

**A slice must not switch charging off near the top.** From 4.00 V at rest the battery reaches 4.10 V at rest after about 300 mAh, 50 min
at 350 mA; from 4.05 V after about 25 min. Beyond that point a pause cannot be resumed: the chip reports
inhibit and the driver latches. The last 270 mAh take longer than 45 min at the falling current **(assumed)**. So a run that must stop
after each slice cannot reach full. Proposal: shortly before 45 min the person in sight answers again, which moves the slice end by 45 min, and charging
continues; with no answer it ends for that day. The lease alone would not do this: an answer to the 30 min question runs until 70 min. Lowering the inhibit setting instead would be a new register write.

### Hardware dead-man during step 5

If step 2 passes, the timer has to run during the charge, and the driver must allow and pet it. Design only, not part of K1 or K2:

| Lines | Needed change |
| --- | --- |
| [D:1215-1228] | at probe still refuse an armed timer; during a session accept only the exact value the driver set (`42`) and stop if it is gone |
| before [D:1820] | write `0x1651` = `42`, read it back, then enable charging |
| after [D:1808] | pet (`0x1643` = 1) after each accepted confirmation, only if step 1 shows that a pet before the bark restarts the count |
| [D:1973-1976] | a bark stays a latched stop: with a working pet it must never come |
| [D:1336-1364] | after a verified disable, write `0x1651` = `00` and read it back |
| [D:1414-1424] | **while charge enable is not confirmed off, do not restore `0x1651`.** Today a failed disable skips only the three limit registers; `0x1651` is in the saved list ([D:2336]), so the restore would switch the chip's timer off in exactly the case it is needed for |
| `test_disable.py` | arm before enable, pet only after an accepted confirmation, disarm after a verified disable, timer left armed after a failed one |

- `0x1653` is inherited as `8f`: bit 7 set, bark about 129 s, bite about 8 s later [R]. The driver only saves it ([D:2335]). A hang would
  then charge for at most about 137 s **(assumed)**. `83` would give about 25 s but is one more write.
- This must be proven by a pulse in which the pets stop on purpose. In normal use two software stops come before the bite: the
  20 s dead-man and the stop at the bark ([D:1973]). The proof therefore needs a test mode: confirmations go on, pets
  stop, and the bark is only logged. With `8f` that pulse lasts about 2.5 min, not 20 s, so it needs its own limits. It is a new experiment between steps 2 and 5, and it must not share its first run with step 4.

### Pass criteria

1. Current falls from about 0.35 A towards 0.10 A with the voltage held near 4.20 V, then state 5.
2. Charge enable reads 0, and the current is within 50 mA of zero in two samples.
3. 30 min without any alarm of the watch table, with no gap above 15 s in the log.
4. All saved registers equal preflight after the unload; a later top-up in Motorola's fastboot raises the rest voltage.

Any other end is recorded as what it was. Reaching 4.20 V without state 5 is not a pass.

## Not touched

No write to `0x1090`-`0x10a3`, `0x1051`, `0x1067`-`0x106b`, `0x1072`, `0x107d`-`0x107f` or `0x1340`. Float stays
at 4.20 V. Draft PR #239's charger code is not a source for anything here and is never used. No installed
kernel gets the charger before step 7.

## Open questions for the owner

1. **Not-watching mode:** build and prove the hardware dead-man in the driver first (one more sitting), or do step 5 in sight?
2. **Slices:** is "45 min, answer again, charging continues" acceptable? A real pause prevents reaching full.
3. **First full charge with K1**, as recommended, and K2 only if the chip's own recharge is wanted? K2 costs another full run.
4. **The 30 min watch:** does somebody stay near the cable? Otherwise, is a USB input suspend allowed as a second lever?
5. **Step 4 length:** 15 to 20 min in one sitting, or runs 0 to 4 and 5 to 6 in two?
6. **Silent PC:** stop after some minutes without contact, or let the lease decide (at most 40 min)?
7. **Proposed numbers:** time limits 3.5 h and 6 h, charge total + 25 %, 60 mA for 5 min, 10 mV creep. Accept or change?
8. **Too-cold stop:** also show it in step 4 (one more load), or accept the host test?
9. **Over-voltage and hard temperature bits** cannot be shown by these steps. Is it acceptable to enter step 7 with them marked "never seen"?
10. **Daily full level:** stay at 4.20 V, about 86 % of the cell's table? Anything higher waits for a proven stop at full.

## Open technical points

- Does the gauge agree with the charger's 4.20 V to within 30 mV? If it reads high, the 4.23 V stop ends every charge early.
- Does state 5 appear for at least 5 s, so that a 5 s poll sees it?
- Is the battery current the chip uses for its stop the same as the gauge's?
- Does `0x1042` stay 1 after the chip's own stop?
- Does the module with the new parameters load on the 2026-12-15 image? Same release string, not checked.

## Before either record can be written

- **Step 4:** the two parameters, the host test of the real check, the new loop and trace checker, a rehearsal without arming, checksums, independent review.
- **Step 5:** the K1 loop with the lease, the PC side that asks and alarms, a dry run of at least 45 min with charging off that lets one lease expire on purpose, and the
  answer to question 1. The record states the decision that replaces the "never unattended, phone in sight" rule of the
  [first-test guide](../guides/charger-first-test.md), and the guide changes in the same commit.
