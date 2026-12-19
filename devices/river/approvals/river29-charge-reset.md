# River: what a reset leaves in charge enable

Approval: pending
Rehearsal: pending
Outcome: pending

This is step 3 of charging under Linux. Prepared on the PC on 2026-12-18; nothing here has run on the
phone. "Charge enable" is register `0x1042` of the charger chip: 00 off, 01 on.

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
- The watchdog reset of the fallback plan is not prepared. It is needed only if step 2 finds no cutoff.
- **The reading answers for the reset, Motorola's boot chain and the cable pull together.** They cannot be
  separated. `LEFT OFF` is therefore no proof for a reset with the cable left in. The boot chain does
  write to this chip: `0x1366` read 03 after a boot from fastboot and 02 after a plain restart.

## The scripts refuse the pulse until

1. this record has one `Approval:` line and it starts with `Approval: approved`;
2. the records of [step 1](river29-watchdog-bite.md) and [step 2](river29-watchdog-cutoff.md) each have one
   `Outcome:` line and it starts with `Outcome: passed`;
3. this record names the checksums of the image, the module and the phone script in use;
4. a control reading exists, no stop is open, and the kinds before this one gave `LEFT OFF`.

`build/river-charger/charge-reset.sh gate` checks 1 to 3 without contacting the phone. No option skips
them. The phone script starts a pulse only with a pass that the PC writes after the check, valid once,
for one run, one kind and one boot.

**Open decision:** if step 2 ends as `NO CUTOFF`, its outcome is not "passed" and this step stays
closed. The fallback plan then needs this test, so the rule and this record have to be changed and approved again.

## Build

RAM boot only; no partition is written by the test. Release
`7.1.3-river29-charger-disabled-g8437cb0261ec-dirty`, shared by several images: identify by checksum.

| File | SHA-256 |
| --- | --- |
| `build/river-charger/supervised-trial/ramboot-panic/ramboot-7.1.3-river29-charger-disabled-g8437cb0261ec-dirty.img` | `059680a6205ab73ace926abffa7b59ab928a9b4e3c8e374407a3b6bfcd3426df` |
| `build/river-charger/watchdog-module-charge-reset/river_pmi632_charge_reset.ko` | `5ca47e7b0041d2fa84ec6f48f29e48fc01074ac8cc14bf8bfb1f8b444446de8c` |
| `tests/river-charger/charge-reset/river-charge-reset-phone.sh` | `ec96c3f5f1a0e2362afacdab7e1304adb89948f3d08f69efe82375b41b6fdeed` |

The image is the one of the [2026-12-15 pulses](river29-charging-pulses.md) and of step 2. The module was
built alone (`M=`) against the existing kernel output. Sources:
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
| start of the pulse | `0x1042` | `01` |
| any software stop | `0x1042` | `00`, read back, up to 20 tries |

Nothing else on the chip is written. The chip must already hold 4.20 V, 1 A and 500 mA input. The chip's
timer stays off. For the run only, the kernel's panic delay is set from 10 s to "at once".

## Timing

| Time from charge enable | `crash`, `reboot` | `power` |
| --- | --- | --- |
| about 4 s | current above 100 mA in 4 readings in a row: "proven" | the same; the PC says "Hold Power now" |
| 1 s later | the reset | |
| up to 30 s later | | the reset by the key, at a time not yet known |
| 10 s | no current proven: off, no reset | the same |
| 34 s | | no reset seen: off |
| 45 s | backstop timer, also if the loop hangs | the same |

## Limits

- Start only with: charging off, limits exactly `3c`, `14`, `0a`, input in use at most 500 mA, no
  fault bits, USB in, battery 3.80 V to below 4.10 V, current within 50 mA of zero, 15 to 35 °C, V_est at
  least 3.80 V. Two register snapshots a minute apart must pass the check used for the 2026-12-15 pulses.
- The pulse ends at once on: a changed limit, timer setting or charge enable, a fault bit, cable out, voltage
  outside 3.40 to 4.20 V, current outside -150 to +700 mA, outside 15 to 40 °C or 8 °C above the start, an
  unreadable register or gauge, or the end of the current after it was proven.
- One kind per boot: the reset ends the boot, and the preflight is used up when a pulse starts.
- USB power from the PC port only, no wall charger. Only the Power key, never a volume key.
- **Cable out also without a cue** if the PC window closes, or the PC stops, during the pulse.
- A fully hung kernel runs no software stop. Then only the cable helps.

## Procedure

The PC does everything except the cable and the Power key. Steps 1 and 2 write no charger register and
may run before the approval.

1. Control, 3 min, one person: `build/river-charger/charge-reset.sh control seated`. River29 restarts with
   the cable out, charging never on, and the registers are read over Wi-Fi. This is the reference for the
   later readings, and it shows that the phone comes back over Wi-Fi without the cable.
2. Rehearsal, no hands: `charge-reset.sh rehearse`. It boots the image, runs the preflight, loads the module
   **without** `arm`, checks that the log reaches the PC, and returns to river29.
3. Per kind, about 6 min, of which 2 with hands: `boot`, `preflight`, then `go crash seated`,
   later `go reboot seated` and `go power seated`.
   - The person sits at the phone with a hand on the cable plug.
   - When the link goes away the PC says "Pull the cable out now". For `power`: press when the PC says so
     and keep holding, also if the screen goes black or a menu opens, until the PC says to let go. Then pull.
   - The phone starts river29 from its battery. The PC reads the registers over Wi-Fi and says the result.
   - Plug the cable back in only when the PC says so.
4. At the next top-up in Motorola's fastboot: confirm charging by a rise in resting voltage.

If the phone is silent for 100 s, the PC asks for a look at the screen: dark, press Power until it
lights up; a menu, press Power once. The cable stays out. Note it, because a key press that powers the
phone off is a result too.

## Results and what they mean

| Verdict | Meaning | Next |
| --- | --- | --- |
| `LEFT OFF after the reset` | charge enable was 00 at the first reading, with charge current proven about 1 s before (`reboot`) or at the last log line (`power`) | with the cable pulled, a reset ended in off. Repeat once before relying on it |
| `LEFT OFF after the crash, with the panic stop` | the crash path ends with charging off | go on with `reboot` |
| `LEFT ON` | charge enable, or a charging state, survived | the day ends. See below. A charging kernel must then switch off first thing at every start, and "cable out first" holds after every crash |
| `SETTINGS DIFFER` | charge enable is 00, but another setting differs from the control | no charging until it is understood |
| `INCONCLUSIVE`, `ABORTED` | cable in at the reading, current not proven, a software stop came first, or no reset | find the cause; one repeat |
| `NO ANSWER` | no reading over Wi-Fi | cable stays out; look at the screen, then `read` |

The raw power-on reason bytes of both power chips and this run's lines in the saved crash log are stored
as extra evidence. They do not decide the verdict.

A pass does not show: what a reset in another situation leaves (above 4.10 V, from a wall charger, with the
chip's timer armed), or that the cable in during the restart gives the same result. Between the
reset and the boot chain charging may go on for some seconds; with the cable out it cannot.

## If charge enable is still on after the reset

**What happens.** With the cable out, nothing: the phone runs normally from its battery. With the cable in,
river29 would charge without any software watching it, because it has no charger driver. Only
the chip's own limits would hold (4.20 V, 1 A, 500 mA), and its stop at full has never been seen on this
phone. So the PC says to keep the cable out, and it refuses every further pulse until `read` finds good values.

**How it is switched off**, with the person present:

1. Cable still out: `charge-reset.sh home again`. An ordinary restart of river29, then a new reading. This may
   already clear it, and the result is worth noting.
2. If it still reads on: cable in, and at once `charge-reset.sh boot`. The phone may charge from this moment, within
   the chip's limits; stay with it. Motorola's fastboot on the way charges by itself. `boot` refuses below
   3.80 V (V_est): then cable out again and decide from the readings.
3. `CONFIRM=yes charge-reset.sh recover`. The module writes `0x1042` = `00` without reading first and
   reads it back, up to 20 tries. It needs no approval of the pulse, because it only switches off.
4. `charge-reset.sh home`: ordinary restart into river29, registers read there. Expected: `1042 00`,
   `1615 00`, `1651 00`, `1653 8f`, and the settings as before. Only this clears the stop.
5. If step 3 fails: cable out. No charging, also not in Motorola's fastboot, until it is understood.

There is no way to write the register from river29 itself: the module fits only the trial image, and
no kernel output of river29 is kept. That is why step 2 needs the cable.

A changed limit is not put back by this. Keep the cable out and decide from the readings.

## Other risks

- Three resets without an unmount of the root file system. The phone script syncs first, but
  programs that are still writing can lose their last changes. Close everything before.
- A long Power press may power the phone off instead of restarting it. It is started by hand, cable out.
- The phone may get another Wi-Fi address. Read it on the screen and use `WIFI=ADDRESS charge-reset.sh read`.
