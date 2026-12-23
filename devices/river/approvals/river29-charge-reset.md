# River: what a reset leaves in charge enable

Approval: approved 2026-12-23 by Alexander: one sitting with control, `crash` and `reboot`, 300 mA, about 5 s of charging each, with him at the phone; `power` is not part of it
Rehearsal: passed 2026-12-23 without charging (REHEARSAL OK: read only, not armed, screen held off, the log reached the PC, settings equal before and after, back on riverX12 with charge enable 00)
Outcome: passed 2026-12-23: charging proven before each reset (about 290 mA), charge enable 00 at the first reading after `crash` and after `reboot`, settings equal. The reset, the boot chain and the cable pull are covered together, not the cable left in

This is step 3 of charging under Linux. Prepared on the PC on 2026-12-18 and changed on 2026-12-23 after
[step 2](river29-watchdog-cutoff.md) passed ("Changes of 2026-12-23"). Run on the phone on 2026-12-23.
"Charge enable" is register `0x1042` of the charger chip: 00 off, 01 on. 01 alone does not prove that current flows.

## Outcome of 2026-12-23

One sitting, with somebody at the phone, on the image and module named below. `power` was not run.

| Kind | Last charging sample | First reading after the reset | Verdict |
| --- | --- | --- | --- |
| control | no charging | the reference | saved |
| `crash` | 4.86 s, 3.915 V, 290 mA, 27.4 °C | `1042` 00, `1006` 47, `1651` 00, 37 s after the kernel start | `LEFT OFF after the crash, with the panic stop` |
| `reboot` | 4.90 s, 3.909 V, 291 mA, 28.0 °C | `1042` 00, `1006` 47, `1651` 00, 35 s after the kernel start | `LEFT OFF after the reset`, no software stop seen |

- After both, all compared settings were as before. `0x1061` read `14` again without anybody writing it back: the reset
  or the boot chain restores the charge current limit of 1 A.
- **What it does not show:** the cable was out at both readings, so the reset, the boot chain and the cable pull are covered
  together. A restart with the cable left in is not covered. `reboot` passed once; the table of verdicts asks for one
  repeat before relying on it.

A top-up in Motorola's fastboot the same day raised the resting voltage from 3.829 V to 3.891 V.

## Purpose

If the phone resets while Linux charges it, is charge enable still on when the next kernel starts?

| Kind, in this order | What happens | Software stop before the reset |
| --- | --- | --- |
| `crash` | kernel panic, then an immediate restart | yes: the panic stop writes 00 |
| `reboot` | emergency restart, as with sysrq-b | **none** |
| `power` | the person holds Power until the phone resets | **none** |

- `crash` shows the whole real path, with the panic stop that every charging kernel here has. It does **not**
  show what the reset alone does; `reboot` does that, through the same restart call.
- An ordinary restart runs the stop of any sane driver and is part of step 6.
- The watchdog reset of the fallback plan is not prepared and not needed: step 2 saw the cutoff twice.
- **The reading answers for the reset, Motorola's boot chain and the cable pull together.** They cannot be
  separated. `LEFT OFF` is therefore no proof for a reset with the cable left in. The boot chain does
  write to this chip: `0x1366` read 03 after a boot from fastboot and 02 after a plain restart.

## The scripts refuse the pulse until

1. this record has one `Approval:` line that starts with `Approval: approved`, and one `Rehearsal:` line that
   starts with `Rehearsal: passed`;
2. the records of [step 1](river29-watchdog-bite.md) and [step 2](river29-watchdog-cutoff.md) each have one
   `Outcome:` line and it starts with `Outcome: passed`;
3. this record names the checksums of the image, the module and the phone script in use;
4. a control reading exists, no stop is open, and the kinds before this one gave `LEFT OFF`.

`build/river-charger/charge-reset.sh gate` checks 1 to 3 without contacting the phone. No option skips
them. The phone script starts a pulse only with a pass that the PC writes after the check, valid once,
for one run, one kind and one boot.

## Build

RAM boot only; no partition is written by the test. Release
`7.1.3-river29-charger-disabled-g8437cb0261ec-dirty`, shared by several images: identify by checksum.

| File | SHA-256 |
| --- | --- |
| `build/river-charger/supervised-trial/ramboot-panic/ramboot-7.1.3-river29-charger-disabled-g8437cb0261ec-dirty.img` | `059680a6205ab73ace926abffa7b59ab928a9b4e3c8e374407a3b6bfcd3426df` |
| `build/river-charger/watchdog-module-charge-reset-300ma/river_pmi632_charge_reset.ko` (300 mA) | `e4d237baaed33cf3c75164830ff0521906273559a9e1f89519589dcccc933f6f` |
| `tests/river-charger/charge-reset/river-charge-reset-phone.sh` | `e81803a6c036fcbb14f7542b815162f74f12176b7bad4954802b776dc3f02b73` |

The image is the one of the [2026-12-15 pulses](river29-charging-pulses.md) and of step 2. The module was
built alone (`M=`) against the existing kernel output, twice from nothing with the same result; source SHA-256
`3e8cde7e93424e083ccbfaee28a229b95607a7882fe3d48d308c402e671acb79`. The first module (1 A, 2026-12-18,
`5ca47e7b0041d2fa84ec6f48f29e48fc01074ac8cc14bf8bfb1f8b444446de8c`) stays in `watchdog-module-charge-reset/`; the gate
no longer accepts it. Sources:
[module](../../../tests/river-charger/charge-reset/river_pmi632_charge_reset.c),
[phone script](../../../tests/river-charger/charge-reset/river-charge-reset-phone.sh),
[verdicts](../../../tests/river-charger/charge-reset/analyse_reset.py).

**Why not an existing module:**

- The step 2 module arms the chip's timer. Its bite could cut charging around the reset, and then a 00 would
  prove nothing. It would also leave two more registers changed.
- The trial driver of 2026-12-15 writes more registers, and its source adds a stop to every restart
  path, so the `reboot` kind would never be tested.

## Writes, complete

| When | Register | Value |
| --- | --- | --- |
| before charging | `0x1061` | `06`, 300 mA (was `14`, 1 A), read back once; if it does not take, charging is not switched on |
| start of the pulse | `0x1042` | `01` |
| any software stop | `0x1042` | `00`, read back, up to 20 tries |
| then, only if charging off was verified | `0x1061` | `14`, read back, up to 3 tries |

Nothing else on the chip is written. The chip must already hold 4.20 V, 1 A and 500 mA input, with its input settings
at handover (`0x1380` = `c8`, `0x1362` = `0c`). The chip's timer stays off, so no cutoff by it can be mistaken for the
reset's work. For the run only, the kernel's panic delay is set from 10 s to "at once".

After a wanted reset nobody writes `0x1061` back. That is on purpose, see "Changes of 2026-12-23".

## Timing

| Time from charge enable | `crash`, `reboot` | `power` |
| --- | --- | --- |
| about 4 s | current above 100 mA in 4 readings in a row: "proven" | the same; the PC says "Hold Power now" |
| 1 s later, so after about 5 s of charging | the reset | |
| up to 30 s later | | the reset by the key, at a time not yet known |
| 10 s | no current proven: off, no reset | the same |
| 34 s | | no reset seen: off |
| 45 s | backstop timer, also if the loop hangs | the same |

## Limits

- Start only with: charging off, limits exactly `3c`, `14`, `0a`, input in use at most 500 mA and not restarting, no
  fault bits, USB in, battery 3.80 to 4.02 V at rest (the window of step 2), current within 50 mA of zero, 15 to 35 °C.
  Not before 90 s after boot: the start-up load pulls the reading down. Two register snapshots a minute apart must
  pass the check used for the 2026-12-15 pulses.
- The pulse ends at once on: a changed limit, input or timer setting or charge enable, a fault bit, cable out, voltage
  outside 3.40 to 4.20 V, current outside -150 to +450 mA, outside 15 to 40 °C or 8 °C above the start, a charger state
  (`0x1006`) that is not a charging one from 3 s on, an unreadable register or gauge, or the end of the current after
  it was proven.
- One kind per boot: the reset ends the boot, and the preflight is used up when a pulse starts.
- The USB voltage is never read, by any part of this kit: that read restarts the charger's input. `0x1310` bit 4
  shows the cable.
- **The phone's screen is held off by command**, with an idle and sleep blocker, as in step 2. Each load is refused
  unless both hold right before it.
- No ordinary restart while a charger module is loaded; the scripts refuse it for `qcom_smbx` and for every module
  named `river_pmi632*`, whichever kit loaded it.
- USB power from the PC port only, no wall charger. Only the Power key, never a volume key.
- **Cable out also without a cue** if the PC window closes, or the PC stops, during the pulse.
- A fully hung kernel runs no software stop. Then only the cable helps.

## Procedure

The PC does everything except the cable and the Power key. Chimes: 1 = next step, also the planned cable pull;
2 = check finished; 3 = stop. The preflight turns the phone's screen off, so a dark screen before and during the pulse
is normal. `home`, or any restart, turns it on again. Steps 1 and 2 write no charger register and may run before the
approval. Both start from riverX12, the installed kernel: from the trial image `reboot bootloader` was an ordinary restart.

1. Rehearsal, no hands, about 6 min: `build/river-charger/charge-reset.sh rehearse`. It boots the image, runs the
   preflight with the screen setup, loads the module **without** `arm`, checks that the log reaches the PC and that the
   screen stayed off through the load, turns the screen on and returns to riverX12. Then the `Rehearsal:` line.
2. Control, one person: `charge-reset.sh control seated`. riverX12 restarts with the cable out, charging never on, and
   the registers are read over Wi-Fi. This is the reference for the later readings, and it shows that the phone comes
   back over Wi-Fi without the cable.
3. Per kind: `boot` and `preflight` without hands, then `go crash seated`, later `go reboot seated` and
   `go power seated`.
   - The person sits at the phone, the hand next to the cable plug.
   - When the link goes away the PC says "Pull the cable out now". For `power`: press when the PC says so
     and keep holding, also if the screen goes black or a menu opens, until the PC says to let go and pull.
   - The phone starts riverX12 from its battery. The PC reads the registers over Wi-Fi and says the result.
   - Plug the cable back in only when the PC says so.
   - If the PC reports that `0x1061` is still 06, and nothing else changed: `boot`,
     `CONFIRM=yes charge-reset.sh recover`, `read`, then go on with `preflight` in the same boot. No hands.
4. At the next top-up in Motorola's fastboot: confirm charging by a rise in resting voltage.

**Shortest safe sitting: control, `crash`, `reboot`.** `reboot` is the kind that answers the question; `crash` comes
first because it has a software stop. `power` can wait for another day. Estimates, from the times of step 2's boots on
2026-12-23, not measured for this kit:

| Part | At the phone | Waiting before it, no hands |
| --- | --- | --- |
| control | 3 min, one unplug and one replug | none |
| `crash` | 2 min, one pull and one replug | 5 min |
| `reboot` | 2 min, one pull and one replug | 5 min, 6 if `0x1061` has to go back first |
| together | **about 7 min in a sitting of about 20 min** | |
| `power`, optional | 3 min | 6 min |

If the phone is silent for 100 s, the PC asks for a look at the screen: dark, press Power until it
lights up; a menu, press Power once. The cable stays out. Note it, because a key press that powers the
phone off is a result too.

## Results and what they mean

| Verdict | Meaning | Next |
| --- | --- | --- |
| `LEFT OFF after the reset` | charge enable was 00 at the first reading, with charge current proven about 1 s before (`reboot`) or at the last log line (`power`) | with the cable pulled, a reset ended in off. Repeat once before relying on it |
| `LEFT OFF after the crash, with the panic stop` | the crash path ends with charging off | go on with `reboot` |
| `LEFT ON` | charge enable, or a charging state, survived. The line says whether the chip was charging at the reading, or only the enable was set | the day ends. See below. A charging kernel must then switch off first thing at every start, and "cable out first" holds after every crash |
| `SETTINGS DIFFER` | charge enable is 00, but another setting differs from the control | no charging until it is understood |
| `INCONCLUSIVE`, `ABORTED` | cable in at the reading, current not proven, a software stop came first, or no reset | find the cause; one repeat |
| `NO ANSWER` | no reading over Wi-Fi | cable stays out; look at the screen, then `read` |

The report also says what became of `0x1061`. Still `06`: the charger kept its settings through the reset, so a 00 in
charge enable was written or cleared on its own. Back at `14`: the reset or the boot chain renewed it. Neither is a
fault, and `06` is the lower current, but the next pulse stays closed until `recover` has put `14` back. This holds only
if `06` is the one difference. If any other setting changed too, the PC reports the changed settings and keeps the
full stop, with no charging in Motorola's fastboot.

The raw power-on reason bytes of both power chips and this run's lines in the saved crash log are stored
as extra evidence. They do not decide the verdict.

A pass does not show: what a reset in another situation leaves (above 4.10 V, from a wall charger, with the
chip's timer armed or after its cutoff), or that the cable in during the restart gives the same result. Between the
reset and the boot chain charging may go on for some seconds; with the cable out it cannot.

## If charge enable is still on after the reset

**What happens.** With the cable out, nothing: the phone runs normally from its battery. With the cable in,
riverX12 would charge without any software watching it, because it has no charger driver loaded. Only
the chip's own limits would hold (4.20 V, 500 mA input, and 300 mA or 1 A, as `0x1061` reads), and its stop at full has never been seen on this
phone. So the PC says to keep the cable out, and it refuses every further pulse until `read` finds good values.

**How it is switched off**, with the person present:

1. Cable still out: `charge-reset.sh home again`. An ordinary restart of riverX12, then a new reading. This may
   already clear it, and the result is worth noting.
2. If it still reads on: cable in, and at once `CONFIRM=yes charge-reset.sh boot recover seated`. A plain `boot` refuses while the charger is on. The phone may charge from this moment, within
   the chip's limits; stay with it. Motorola's fastboot on the way charges by itself. `boot` refuses below
   3.80 V at rest: then cable out again and decide from the readings.
3. `CONFIRM=yes charge-reset.sh recover`. The module writes `0x1042` = `00` without reading first and
   reads it back, up to 20 tries, and then `0x1061` = `14`. It needs no approval of the pulse, because it only switches off.
4. `charge-reset.sh home`: ordinary restart into riverX12, registers read there. Expected: `1042 00`,
   `1061 14`, `1615 00`, `1651 00`, `1653 8f`, and the settings as before. Only this, or `read`, clears the stop, and only with the cable in:
   two readings 10 s apart, charging off and the battery at rest. After step 1 that means plugging the cable in and running `read` at once.
5. If step 3 fails: cable out. No charging, also not in Motorola's fastboot, until it is understood.

This kit cannot write the register from riverX12 itself: the module fits only the trial image. That is why step 2 needs the cable.

A changed limit is not put back by this. Keep the cable out and decide from the readings.

## Other risks

- Three resets without an unmount of the root file system. The phone script syncs first, but
  programs that are still writing can lose their last changes. Close everything before.
- A long Power press may power the phone off instead of restarting it. It is started by hand, cable out.
- The phone may get another Wi-Fi address. Read it on the screen and use `WIFI=ADDRESS charge-reset.sh read`.

## Changes of 2026-12-23

Made on the PC after step 2 and the [first long charge](riverX13.md#outcome-of-run-3-2026-12-23).

- **300 mA instead of 1 A.** The question is whether a register survives a reset; the size of the current does not
  change that, and a charging kernel will use 300 mA. The proof needs more than 100 mA in four readings in a row; step 2
  read about 290 mA from 0.8 s on, with no discharge at the start and no input restart. At 1 A the input sat at the PC
  port's 500 mA limit. If charging is left on, it goes on at the lower current as long as `0x1061` is kept.
- **`0x1061` as a second witness.** It is 06 before the reset and was 14 at handover, so the next reading shows whether
  the charger's settings survived. The 1 A kit could not tell that.
- **Charge enable 01 is not proof of charging.** After the chip's cutoff it stayed 01 with no current. "Charging before
  the reset" now needs current, charger state and enable together. After the reset 01 still counts as `LEFT ON`,
  because plugging the cable in may start the current; the words say what the chip was doing.
- **No USB voltage reads.** The cable is judged by `0x1310` bit 4, and the battery check uses the register snapshot
  instead of `scripts/river-battery-check.sh`, which reads that voltage.
- **Home is riverX12.** `boot` refuses to start from any other kernel, and waits for 90 s of uptime, as the preflight
  and the control do.
- **Rehearsal line.** The gate now needs `Rehearsal: passed` too. The first version did not check it.
- **Screen held off, as in step 2.** Step 2's 290 mA and its power budget were taken with the phone's screen off by
  command and its sleep blocker held. This kit now does the same with step 2's commands: set in the preflight before
  the register snapshots, checked there, at `ready` and right before each load, and undone if the preflight refuses. If
  a pulse ends without a reset, the panel state is read again, to help find the cause. Three limits remain:
  - Step 2 also waited until 480 s after boot; this kit waits 90 s. `REST_UP=480 charge-reset.sh preflight` waits as
    long as step 2 did, about 6.5 min more per kind and without hands.
  - In the `power` kind the key press can light the screen while the chip charges.
  - The panel state is not logged during the pulse.

  More load at the PC port's 500 mA limit can end a pulse early. The module then stops charging, and the cost is an
  `ABORTED` run. Whether the screen alone is enough for that is not measured.
- **`0x1061` = 06 does not hide another change.** `read` first called it harmless without comparing the other settings:
  with a raised float limit beside it, the stop was replaced by the harmless one. Now everything else must be as before.
- **Any charger test module blocks a restart.** The check knew three names and let step 1's modules through.
- **No restart while it may charge.** `boot` and `home` now read the charger first and refuse with the cable in unless
  charging is off and at most 50 mA flows into the battery. The way to `recover` has its own command, `boot recover seated`. `go` reads
  the charger again before it says that nothing needs doing. A stop clears only on two good readings with the cable in;
  the harmless "1061 is still 06" is the one exception.
- **Cues.** The planned cable pull has one chime; three chimes mean stop only.

Host tests, PC only: `test_reset.py`, `test_analyse.py` and `test_pc.py` in `tests/river-charger/charge-reset/`.
