# Mobian on the microSD card: automatic charging with riverX15's kernel

Approval: approved by Alexander on 2026-12-24 ([decision](README.md)): automatic charging on the Mobian card with riverX15's kernel and the same limits, once every charging test on Nura has passed. They passed the same day ([record](riverX15-charging.md#outcome)).

Forced crash: approved by Alexander on 2026-12-24, for one emergency restart during a charge on Mobian, once the app screenshots there are finished. It can damage files on the card; the internal storage is write-protected meanwhile.

Prepared on the PC on 2026-12-24; what ran on the phone is under [Outcome](#outcome). `build/mobian-charging/mobian-charging.sh` goes by the line above (it must begin with "Approval: approved") and by the
sum [below](#files). The same driver, controller, guard, units and [strict set](riverX15-charging.md#the-strict-set) as on Nura, byte for byte: 300 mA, stop at about 75 %, never above 90 %.

## What changes, and where

| Step | Writes |
| --- | --- |
| `prepare` | on the card: `/usr/lib/modules/7.1.3-riverX15-gdfd7223a42f1`, beside riverX12's. In memory: two files in `/tmp` |
| `try` | `/run` and `/tmp` (both memory); `/var/lib/river-charge` and `river-charging` on the card, removed at the end |
| `enable` | on the card, the same files and places as on [Nura](riverX15-charging.md#writes) |
| `start` | nothing: lk2nd and the image are started from RAM |

The internal storage is write-protected while Mobian runs. Nothing on Nura changes. The files of the owner on the card are not touched.

**In place, not a new image.** A new image would replace the whole card and need a second copy back of the home folder; and what is new is one folder of modules and
the small charging files. The kernel configuration differs from riverX12's only in the charger module and the name; a few other drivers and the device tree are riverX15's, daily on Nura since 2026-12-24. An unfinished `prepare` harms nothing: riverX12's modules stay, and the initramfs goes back to
Nura when the folder for its kernel is missing. **A later full write of the card with `build/mobian/provision.sh` takes all of this away.** That build still refuses the charger module, on purpose.

**The image:** riverX15's kernel and device tree as installed, the initramfs that has already started the card twice, Mobian's command line plus Nura's words
`oops=panic aw8695.aw8691_drive=2` and `qcom_smbx` on the block list. Unpacked again and compared by `image.sh check`.

## Two systems, one charger

Every restart of Mobian ends in Nura. Each system keeps its own switch, faults and count.

| Case | What happens |
| --- | --- |
| Mobian ends uncleanly during a charge | Nura's first step reads charge enable: on means switched off, a fault, no driver. If it is off, **Nura goes on charging and does not know about Mobian's end**. Mobian finds its own mark at its next start: a fault, no driver |
| Nura ends uncleanly during a charge | the phone starts Nura again, which stores the fault. `start` refuses while a fault stands on Nura |
| The count of one charge (3 h, 900 mAh, 6 °C) | begins anew in the other system, so at worst twice as much. The voltage limits do not depend on it: controller 4.19 V, guard 4.205 V, chip 4.20 V |
| The same count over days | Mobian's count stays on the card and ends only with a stop by **Mobian's** controller. If Nura always finishes the charge, minutes, mAh and the first temperature add up over separate sessions. After about 3 h or 900 mAh in all, or on a day 6 °C warmer than the first, the guard stores a **false fault**: charging off, nothing dangerous, but it stays off. Way out: `status`; on Mobian `sudo river-charge faults`, and if it is only this, `sudo river-charge faults clear` and `sudo river-charging on`, which begins a new count. A cure would change the guard, which Nura shares: open |
| Mobian is started with riverX12's kernel | nothing charges; the check unit reads charge enable, as on Nura |
| Mobian hangs | the driver stops the charge after 20 s without the controller, the chip after about 137 s; the watchdog of the initramfs restarts the phone after 300 s |
| The card comes out or fails during a charge | read in the source, not tested: a count or a register that cannot be written or read is a fault after two looks. If the programs themselves cannot run any more, the driver's 20 s end the charge |

For the chip this is enough: whoever starts looks at the register first. It is **not** a common memory of faults: after a fault on Mobian nobody holds Nura back.

## Different on Mobian

- **It never sleeps** (every kind of sleep is masked), so `try` leaves out the sleep of Nura's trial. The sleep unit is installed but never called. Whoever allows sleep here must first run that test.
- **It restarts by itself** 30 min after its start; the kit sets 120 min for `try` and 60 min for the others, and 20 min after a test that did not pass.
- **Its own load.** 30 to 60 s after the start the battery gave 195 and 338 mA with the cable in (2026-12-24, riverX12). A 500 mA port may not feed screen and charge together. `try` waits up to
  about 7 min for the battery to rest and refuses otherwise. In use with the screen on, charges can be weak or pause.
- Only USB reaches it: Wi-Fi is not joined.

## Order

One window for `start`, which stays until Nura is back; the rest in another. Cable and card in, nobody needed at the phone. Command: `bash build/mobian-charging/mobian-charging.sh ...`

**Before step 2** the battery must be below 4.04 V at rest. After a finished charge it is not: drain it first (step 1 may run before that). While Nura is switched off it does not rise in between.

| | Command | Time | What it answers |
| --- | --- | --- | --- |
| 1 | `start 12`, then `prepare`, then `home` | 6 min | every module read back from the card. Battery at least 3.80 V |
| 2 | `start` | 3 min | Mobian with riverX15's kernel; its report. Battery 3.85 to 4.04 V at rest, also while Nura charges (estimated) |
| 3 | `try` | 15 to 25 min | on, a charge, controller killed, fault holds, a charge, guard killed, a charge, off, all files away, settings as before |
| 4 | `enable`, `restart` | 10 min | first half: a restart in the middle of a charge; **Nura** finds charge enable off |
| 5 | `start` | 3 min | second half, by itself: Mobian's log shows charge ended, read as off, driver out, settings as before; driver loaded again |
| 6 | only with its own yes: `crash`, then `start` | 12 min | the same with an emergency restart: Nura finds it off; Mobian then a fault and no driver, on again after clearing |
| 7 | on Nura, at the very end: `sudo river-charging on` | 1 min | Nura charges by itself again; until then it stays off, also over restarts |

**Off unless passed:** a failure switches Mobian's charging off. If the phone is already on Nura, the next `start` does that first, about 2 min before a charge could begin. After a real failure, `enable` again is the way to switch on.

**What `restart` and `crash` prove:** that a charge does not outlive Mobian's end, seen by another system, and that Mobian's own files bring it back in the right state. **Not:** a restart from Mobian
into Mobian, which does not exist, and nothing about the way through Motorola's fastboot if the phone stopped there in between (the log says so); that charges by itself, without these limits.

**The phone comes back to Nura by itself** when the time is over or nobody feeds the watchdog, also without the PC. Only a stop in Motorola's fastboot on that way needs `start` or `home` on the PC.

## Way back

`mobian-charging.sh off` or `remove` while Mobian runs; or simply start no Mobian. The modules stay; started with riverX12 (`start 12`): `sudo rm -r /usr/lib/modules/7.1.3-riverX15-gdfd7223a42f1`.

## Tests on the PC

`tests/river-mobian-charging/run.sh 1` and `2`, 2026-12-24, all passed: 16 whole-command tests against a made-up phone with two systems and two fastboots (it runs the kit's checks for real, on made-up files), 10 of the trial in dash, the phone's files in Mobian's own root
(dash, GNU tools, Python 3.13.5, systemd 257.13) with the checks of `prepare` and `ready` cut out of the kit, 23 broken copies and 4 broken images. Nura's 30 guard tests also pass in that root, and 13 of its 15 driver tests; the two others
depend on time and came out differently in the slow emulation.
**They cannot show:** riverX15's kernel under Mobian, systemd 257 running these units (tested with 255 on the PC and 262 on Nura), the battery display, and the real current with Mobian's load.

## Files

`sha256sum -c build/mobian-charging/SHA256SUMS`; the sum of that list must stand here. After an edit: `sums.sh`, the new sum here, and `try` again.

| File | SHA-256 |
| --- | --- |
| `build/mobian-charging/SHA256SUMS` | `c61cd39bb927bc47defb87f6e1df39563d33f94ee8209fc79ccafb6135301a9b` |

## Outcome

**`try`, `enable`, `restart` and `crash` passed on 2026-12-24: automatic charging is installed on the Mobian card and stays on.** Nobody was at the phone.

| Command | Result |
| --- | --- |
| `prepare` | riverX15's modules on the card, every file as recorded |
| `try`, first run | **not passed**: "charging still on 5 s after the controller was killed". A fault of the trial, explained below. The kit switched charging off and read it back |
| `try`, second run | passed, about 9 min. Three charges started by the controller at 292 to 293 mA, battery 26.8 to 27.5 °C. Controller killed: charge enable off within about 1 s, a fault, which also held against switching on. Guard killed: charge off, controller ended. At the end off, settings as before |
| `enable` | installed and running |
| `restart` | passed. Restarted during a charge of 292 mA: controller ended the charge, driver out, settings as before; `1042` 00 in Nura and again at Mobian's next start, driver loaded again 8 s after the start |
| `crash` | passed, run once. Emergency restart (`sysrq b`) during a charge of 242 mA: `1042` 00 in Nura and at Mobian's next start, there a fault and no driver; on again after the fault was cleared. The card: file system clean, no failed unit, no package left half installed; two journal files were replaced |

**Why the first `try` failed.** `systemctl kill` without `--kill-whom=main` kills every process of the unit, and on Mobian (systemd 257) also the
`river-charge-off` that systemd starts right after it. Tried with a harmless unit there: with the whole unit killed that last step ran 0 of 10 times, with only the main process killed
10 of 10 times. A crash of the controller ends only the main process. The trial now does the same, its test refuses the old way, and the sum in the table is the
corrected one.

**What that leaves:** if somebody kills the whole unit by hand, nothing of ours switches off at once. The driver's own 20 s stop is made for that case;
this run did not wait for it, because the trial ended first.

- An ordinary charge then ran to its end: from 4.059 V at rest, stopped by the controller at a reading of 4.190 V after about 11 min, 28.6 °C, about 4.10 V at rest afterwards.
- Still open on Mobian: a kernel that freezes, and charging with the screen on for long.
- After a failed `try` the kit refuses the next one until `remove` has run and `/run/river-charging-try` is gone; a restart clears the folder too.
