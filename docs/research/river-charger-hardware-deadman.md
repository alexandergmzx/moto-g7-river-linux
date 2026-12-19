# River charger: the chip's watchdog as a hardware dead-man (2026-12-19)

Code with host tests only. Nothing was loaded on the phone, no image was packed, there is no approval record,
and no text here is meant for submission. This is the driver change that the
[design of steps 4 and 5](river-charger-steps-4-5-design.md#hardware-dead-man-during-step-5) lists. Register facts come from the
[register notes](river-charger-registers-2026-12-18.md).

**The bite has never been seen on river.** Until steps 1 and 2 have run, this code proves nothing about
protection. **(assumed)** marks what is not yet seen on the phone. "Bark" is the timer's first stage, "bite" its
second, a "pet" restarts it.

## What it is

| Item | Value |
| --- | --- |
| Source | branch `river-charge5`, commit `6708a349716d`, on top of `f2fc5248913d`; worktree `build/river-charge5/linux` |
| File | `drivers/power/supply/qcom_smbx.c`, SHA-256 `e2e3d9de…` (before: `844b999a…`) |
| Switch | load parameter `river_hw_deadman`, read-only after loading, **off by default**; it does nothing without `river_arm=1` |
| Compile test | `build/river-charge5/build-module.sh` gives `module/qcom_smbx.ko`, `cd23bf42…`, no warnings with `W=1`. Not the module for a sitting: its release string fits no image |
| Host test | `python3 -B tests/river-charger/hw-deadman/test_hw_deadman.py build/river-charge5/linux` |

Unchanged: float 4.20 V, 1 A, 500 mA input, the 20 s software dead-man, the 25 s backstop, every check and every
latch. Only a fresh confirmation sets charge enable. The module cannot read an approval record, so the script that loads it
must refuse until the record for that run says `Approval: approved`. No such script exists yet. No installed kernel gets this driver.

## What must still be proven

| Question | Answered by | If the answer is bad |
| --- | --- | --- |
| Does a pet before the bark restart the count? | step 1, load `mode=pet` | the bark comes about 129 s after arming and ends the session with a latched stop. Safe, but no full charge is possible; the pet would have to move to after the bark |
| Does a bite happen, and when? | step 2; with charging off it may leave no sign | the timer protects nothing: keep the parameter off |
| Does the bite cut the battery current? | step 2, `CUTOFF SEEN`, and the repeat | the same |
| Does it also work with `8f`, with this driver and pets that stop? | a pulse of its own, between steps 2 and 5 | "not watching" stays forbidden in step 5 |
| Does a bite block charging until the cable is pulled? | step 1 (charging off), step 2 | a later start may fail, also in Motorola's fastboot |
| What do a crash and a forced reboot leave in `0x1651` and `0x1042`? | `0x1042`: step 3. `0x1651`: **no planned step**, the timer stays off in [step 3](../../devices/river/approvals/river29-charge-reset.md) | see "After a crash" |

Step 2 uses `0x1653` = `83` and no pets. It shows that the chip can do it, not that this driver does.

## States

| State | `0x1042` | `0x1651` | Who may change it |
| --- | --- | --- | --- |
| Not loaded, or refused at load | `00` | as found | nobody: no write |
| Idle: loaded, or paused | `00` | `00` | a confirmation starts arming |
| Arming | `00` | `42` | the same confirmation enables charging, or stops for good |
| Charging | `01` | `42` | each accepted confirmation pets |
| Stopped for good | `00`, read back | `00` | only a new module load |
| Stopped, charge enable not confirmed off | `01` or unknown | **stays `42`**, no pets | the check work retries the disable every 5 s; the bite comes in the meantime **(assumed)** |
| Stopped, timer not confirmed off | `00`, read back | `42` or unknown | the check work retries every 5 s |

| From | Event | To |
| --- | --- | --- |
| Idle | confirmation, all checks pass, timer reads `00` and `8f` | Arming, then Charging |
| Idle | confirmation, but the timer is already running | refused, no write, not latched (as before) |
| Arming | the write or a readback fails | Stopped; charging was never on |
| Charging | `0` written, or cable gone | Idle; a new confirmation arms again |
| Charging | no confirmation, failed check, full, fault, bark, suspend, unload | Stopped |
| Charging | `0x1651` is not exactly `42`, or `0x1653` not `8f` | Stopped |
| Charging | the kernel hangs | the chip is alone: bark at about 129 s, bite about 8 s later **(assumed)** |

## Every register write, in order

Addresses as on the bus. "bits" means read, then write only if a bit changes. Lines marked **new** exist only with the
parameter on. The log of any run: add `--show normal` (or another scenario) to the host test.

**Load.** Before the first write: charge enable off, timer off, all registers saved; **new:** `0x1651` and `0x1653` must read exactly
`00` and `8f`, in the chip and in `river_baseline`.

| # | Register | Value | Note |
| --- | --- | --- | --- |
| 1 | `0x1042` | bit 0 = 0 | read back |
| 2 | `0x1362`, `0x1366`, `0x1342`, `0x1365` | source detection and input limit setup | bits |
| 3 | `0x1651` | bits 7, 6, 1 = 0 | no write, it is already `00` |
| 4 | `0x1380` | automatic input limit | bits |
| 5 | `0x1070`, `0x1061`, `0x1370` | `3c`, `14`, `0a` | read back |
| 6 | `0x1211`-`0x1216`, `0x1311`-`0x1316`, `0x1611`-`0x1616` | interrupt setup | by the kernel |
| 7 | `0x1341` (only if the source is not detected), `0x1370` = `0a` | first status work, also after a cable event | |

**First confirmation**, after all checks passed and the 25 s backstop is set:

| # | Register | Value | Note |
| --- | --- | --- | --- |
| 1 **new** | `0x1651` | `42`, whole byte | only if it has just read `00` and `0x1653` = `8f`; both read back |
| 2 | `0x1042` | bit 0 = 1 | read back |

**Each later confirmation**, if it is in time, passes every check and no stop ran meanwhile:

| # | Register | Value |
| --- | --- | --- |
| 1 **new** | `0x1643` | `01`, the pet. There is no other place that pets |

**Any stop or pause:**

| # | Register | Value | Note |
| --- | --- | --- | --- |
| 1 | `0x1042` | bit 0 = 0 | up to 3 tries, 50 ms apart, until it reads 0 |
| 2 **new** | `0x1651` | `00`, whole byte | **only after step 1 read 0**; read back, up to 3 tries |
| 3 | `0x1362`, `0x1366`, `0x1342`, `0x1365`, `0x1380` | saved values | a latched stop only, not a pause |
| 4 | `0x1651` | bits 7, 6, 1 as saved | already `00`. **New:** skipped while charge enable is not confirmed off, or step 2 failed |
| 5 | `0x1070`, `0x1061`, `0x1370` | saved values | skipped while charge enable is not confirmed off (as before) |
| 6 | interrupt setup, `0x1340` bit 0 | saved values | interrupts only at unload and shutdown |

The table groups steps 3 to 6 by purpose; the code follows the saved list, with `0x1651` before `0x1380`.

Never written: `0x1653` (only read), `0x1651` bit 7, `0x1090` to `0x10a3`. The lock-free stops (backstop, oops, panic, restart) write only
`0x1042`; the timer runs on until a later step confirms charge enable off.

## Failures

| Failure | What the driver does | Timer | What is left |
| --- | --- | --- | --- |
| Kernel hangs while charging | nothing | runs | bite about 137 s after the last pet, so at most about 137 s of unchecked charging **(assumed)** |
| Confirmations stop, kernel alive | latched stop at 20 s | off after the readback | none: the timer is not needed here |
| Check work stuck | the backstop clears charge enable at 25 s | runs on, harmless with charging off | stops when the check work runs, or bites |
| Disable fails (write, read or no effect) | `PULL THE CABLE`, retry every 5 s, confirmations refused | **left running, no pets** | the bite is the last software-free stop **(assumed)** |
| The same at unload or shutdown | reported; no more retries | left running | as above; the next load refuses |
| Bark | latched stop, never a pet | off after the readback | a bark means that the pets did not work |
| Bark while the disable fails | another 3 tries | left running | bite about 8 s later **(assumed)** |
| Arming fails | latched stop, charging never on | off, retried if needed | none |
| Pet write fails | latched stop | off | none |
| Timer found off or changed while charging | latched stop | set to `00` | limits are compared as before |
| Timer cannot be stopped, charging is off | latched stop, retry every 5 s | may run on | a bite with charging off may block charging until a cable pull **(assumed)** |
| Bite comes although the kernel runs | the next check latches on the charger state, or on `0x1042` if the bite clears it; if neither changes, only the battery current shows it | off | the phone loop must watch the current |
| Suspend while charging | latched stop before sleep; refused if the disable fails | off, or left running | none |
| Phone loop runs wild and keeps confirming | every confirmation runs all checks | petted | the timer does not protect against a wrong loop: lease and limits do |

**After a crash** `0x1651` can still be `42` at the next start, since panic and emergency restart write only `0x1042`. The bark then
has no listener, and a bite can fall into Motorola's fastboot. The driver refuses such a start (`watchdog enabled at handover`). The way
back is the recovery module of step 1, which works only while `0x1042` reads `00`.

**After a hard hang with a reset** (held Power key or a processor watchdog) no handler has run, so `0x1042` may still be `01` as well: the phone could
go on charging without Linux, and the timer may or may not still end it **(assumed)**. This driver (`charge enabled at handover`) and the recovery module
both refuse. First pull the cable. Then switch charge enable off with the `recover` load of the
[step 3 module](../../devices/river/approvals/river29-charge-reset.md#if-charge-enable-is-still-on-after-the-reset), and only after that stop the timer with the recovery module of step 1.
Step 3 looks at `0x1042` after a reset, but with the timer off.

A normal restart runs the shutdown path and leaves `00`.

## Host test

The test compiles the **whole driver file, unchanged**, against a small stand-in for the kernel and a simulated charger. It contacts no phone.

| Check | Result |
| --- | --- |
| Parameter off against `f2fc5248913d`: registers, messages, works and timers, line by line | 31 scenarios identical |
| The same with bus errors: at each access in turn, one error, eight in a row, or all from there on; a failing write is lost, or reaches the chip all the same | 25284 runs identical |
| Parameter on: the same scenarios | pass |
| Parameter on: 19 scenarios of its own (hang, useless pet, stuck charge enable, failed arming, pet and disarming, lost timer, trip during a confirmation, wrong handover values) | pass |
| Parameter on with the same bus errors, the 31 shared scenarios only | 27024 runs pass |
| Parameter on, 1 h of confirmations every 5 s | 1 arming, 720 pets, no bark |
| 11 deliberately broken drivers | all caught (run by hand, not part of the test) |

Rules checked at **every** write: `42` only during a confirmation, from `00`, with charging off; charge enable only with the timer read back as `42`;
a running timer gets `00` only after the last read of charge enable said 0; a pet only during an accepted confirmation, while charging and not stopped;
limits only at their fixed values; never `0x1653`, bit 7 or `0x1090` to `0x10a3`.

**What it cannot show.** The timer in the simulation follows the assumptions above, so "cut 136 s after the last pet" is a check of the
code, not of the chip. Real interrupts, locks between processors and the PMIC bus are not simulated. Bus errors were injected at
single and consecutive accesses, not in every combination.

`tests/river-charger/test_disable.py` still passes on `build/river-charger/linux`. It does not compile against this branch, because it copies
single functions; the new test replaces it here.

## Open questions

1. **Bark time.** `8f` is inherited and means up to about 137 s of charging after a hang. `83` would mean about 25 s, but it is one more write to set and
   to put back, and a confirmation every 5 s must then never slip by 16 s. Keep `8f`?
2. **Proof pulse.** In normal use the 20 s stop and the stop at the bark both come before the bite. A test needs a mode in which confirmations go on,
   pets stop and the bark is only logged, for about 2.5 min. It weakens two stops, so it is **not in this code** and needs its own design, limits and record.
3. **After a crash:** should panic and emergency restart also write `0x1651`? They cannot confirm charge enable off, so they leave the timer alone. Step 3 does not decide it, because its timer is off: it needs a reset with the timer armed.
4. **No pet at arming.** If the chip keeps an old count while the timer is off, the first bark could come early. It would only stop the session. Does arming restart the count?
5. **Interrupt off, timer on?** The code relies on the bark interrupt only for an early stop. Whether the bite needs bark interrupt bit 6 is unknown.
6. **Step 4** must be repeated in part with the module that step 5 uses, as the design says. Should this change and the step 4 and K1 changes become one module first?
7. **Cable pull while the timer runs:** the driver stops the timer within about 5 s with the cable out. That the write works without USB is **(assumed)**.
