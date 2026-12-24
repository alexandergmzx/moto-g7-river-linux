# River: first run of the charge controller, without charging

Approval: approved 2026-12-24 by Alexander: `cable seated`, no charging, at the desk; `asleep` is not part of it
Rehearsal: passed 2026-12-23 on riverX12, without charging (CHECK PASSED: awake PC accepted, stop, start, sleep and wake orders, kill, hang, fault and its clearing as expected; charge enable 00 throughout; files removed from the phone)
Outcome: passed 2026-12-24: steps 1 and 2, without charging; step 3 (sleeping PC) not run

Prepared on the PC on 2026-12-23. Steps 1 and 2 of the procedure ran on the phone on 2026-12-23 and 2026-12-24; step 3 has not. The program is the one of the
[controller design](../../../docs/research/river-charge-controller-design.md), unchanged. "Charge enable" is register `0x1042` of
the charger chip: 00 off, 01 on. "Driver" is the charger module `qcom_smbx`.

## Step 1, 2026-12-23

Port reading with the PC awake: `state` configured, `suspended` 0, `0x1307` 11, `0x1308` 01, accepted. The off script verified charging
off about 1 s after a kill, and 12 s after the start of a hang, within the driver's 20 s. A restart kept the fault until `faults clear`.

## Step 2, 2026-12-24

| Cable | `state` | `suspended` | `0x1307` | `0x1308` | The program |
| --- | --- | --- | --- | --- | --- |
| in, 8 s | configured | 0 | 11 | 01 | would charge |
| out, 24 s | not-attached | 0 | 00 | 00 | off |
| back, first second | configured | 0 | 00 | 01 | would charge |
| back, 21 s | configured | 0 | 01 | 01 | would charge |

In the first second after the replug the detection finished between two reads of the same line, so the line shows `0x1307` 00 next to an
accepted port. It does no harm: after a plug-in the program measures for about a minute before a charge. After a replug `0x1307`
reads 01, not 11; the program uses only bit 0. Charge enable 00 throughout.

## Purpose

1. Does the program recognise the PC port: awake PC, cable out, cable back, and a sleeping PC (optional)?
2. Does it do on the phone what it does on the PC: wait while there is no driver, `status`, `stop`, `start`, `faults`, and does
   systemd run the off script after a kill and end a program that hangs, before the driver's 20 s would run out?

## It all runs on the daily riverX12, without a restart

The program's reads (battery gauge, charger registers, USB state) work without the driver, and without a driver it can only wait. So
riverX13 is not needed, although the file name follows the controller's planned kernel.

| | riverX12, no driver (this run) | riverX13, module loaded without `river_arm` | riverX13, armed |
| --- | --- | --- | --- |
| Port recognition, commands, off script, systemd | yes | the same | the same |
| `river_confirm` and `river_last_pause` | absent | absent: the module leaves before it creates them | present |
| Can charge | no | no | yes |

An unarmed load therefore looks to the program exactly like no driver. It would only show that the module file loads and leaves the charger alone.
That costs two restarts, and the module `8aaac078...` is to be joined with other driver changes first. So it belongs to
the rehearsal of the first armed run, with the final module, and is not part of this kit.

## Why this run cannot charge

- **No driver exists on riverX12.** Its configuration has `# CONFIG_CHARGER_QCOM_SMB2 is not set`
  (`artifacts/river/riverX12/config-7.1.3-riverX12-g91c551eeacd7`, line 3156), its module package holds no `qcom_smbx`, and its device tree source `pmi632.dtsi` has no
  charger node. The kit loads no module.
- **The program's only switch is the driver's file** `river_confirm` (`river-charge.py`, line 89). `confirm()` opens it without creating it
  (lines 181 and 182). Without the file `idle()` ends in "the charger driver is not loaded" (lines 625 and 626), before a charge can be started.
- **It cannot write a register.** It opens the register file read-only (line 110), and the kernel offers that file read-only: writing is compiled out
  (`drivers/base/regmap/regmap-debugfs.c` of riverX12, lines 294 and 614 to 617). The off script writes only `0`, only to the driver's file, if there is one.
- **The phone script checks it** (`nothing_can_charge`) before the setup, before and after the controller part and before the recording. It reads `0x1042` first and refuses unless
  it is 00, then on another kernel, with a charger module or driver present, or with `qcom_smbx` among the installed modules.
- **`0x1042` is read again** after every controller step and once a second while the cable is moved, with every refusal and failure on the phone, and by the
  PC before the last cue of a sitting and at every stop after the first contact. If any of these is not 00, or there is no answer, the PC says "Pull the cable out",
  also during `check`. "Leave the cable in" and "nothing to do" come only after a reading of 00.

## Files

No module and no image. The PC script checks these sums before every run; `cable` and `asleep` also need them named here.

| File | SHA-256 |
| --- | --- |
| `build/river-charge-first/first-run.sh` | `1cd513f5bed6f4cd73f47b6512f8905cd2d7e7121e38854c5efa32583a5d3dfc` |
| `tests/river-charge-controller/first-run/river-charge-first-phone.sh` | `33b1c1d3c204c5546ea069b0625bac6490734d07b092b2504a19d00a45fa1f76` |
| `tests/river-charge-controller/first-run/verdict.py` | `3487a744856b8c7d956a49eabeb16b5511d737f116838494a7bd558c1b4b142d` |
| `devices/river/fixes/charge/river-charge.py` | `5a9b86e439f14b0a4441d004480a6b798d7df98111ef573f974a2f4221f0afdc` |
| `devices/river/fixes/charge/river-charge-off.sh` | `b5e3aea51d8a95a8eae4b2d6786e79a449eecdbdb64b36a7c4371d8fa588ed5a` |
| `devices/river/fixes/charge/river-charge.service` | `df59bf1511931f916facc4edaa6968a927ed05bb7b08b5d86b07e931e7d0c086` |

## Writes, complete

No partition, no register, no setting, no module, no restart. On the phone:

| Where | What |
| --- | --- |
| `/tmp/river-charge-first/` | the program, the off script, the unit's source, the phone script |
| `/run/river-charge-first/` | log, recording, and the program's `/run/river-charge` and `/var/lib/river-charge`. The program is given a root folder here (`RIVER_ROOT`) whose `sys` points to the real one |
| `/run/systemd/system/river-charge-first.service` | the tracked unit with these paths, no core file and its own log; not enabled |
| while it runs | the units `river-charge-first` and `river-charge-first-rec`; the second holds a sleep blocker, at most 10 min 30 s |
| system log | systemd's and sudo's usual lines, which are on disk if the log is |

`cleanup` removes the files and units at every end, also after an error. A restart removes them too. On the PC: `build/river-charge-first/runs/`.

## Limits

- USB from this PC's port. The phone up for at least 90 s before any file is copied. Battery at least 3.70 V (voltage + current x 0.25 ohm).
- No read of the USB input voltage or current. The usual battery check does that, so this kit does not use it.
- The normal sleep unit, a real sleep of the phone, the sleep blocker while measuring, and everything that needs an armed driver are not covered.
- **No wall charger.** riverX12 leaves the chip's own setting, which may ask a fast charger for a higher voltage. The driver sets
  that differently, so the wall charger belongs to a later run with the driver, or needs a plain 5 V charger and its own decision.

## Procedure

`S=build/river-charge-first/first-run.sh`, from the repo root. The phone runs riverX12 and is on this PC's USB port.

1. **Rehearsal, no hands, about 3 min (estimate):** `$S check`. The port with the PC awake, then the program under systemd. Its result goes into the
   `Rehearsal:` line. It may run before the approval, as routine work.
2. **Hands, about 2 min (estimate):** `$S cable seated`. The PC says "Unplug the cable now", and about 15 s after that "Plug the cable back
   into the same port". The phone records by itself, so Wi-Fi is not needed. The first cue
   comes only once five readings are recorded and show an accepted port.
3. **Optional, about 3 min (estimate):** `$S asleep seated`. The PC says when to put it to sleep; wake it after about a minute, cable left in.
   The recording runs on the phone, so nothing depends on the sleeping PC; if it never wakes, the recorder ends by itself. Save open work on the PC first.

Cues: 1 next step, 2 finished, 3 stop. The lines `pccue N words` fit the cue window. `$S clean` removes what an interrupted run left.

## Results and what they mean

| Verdict | Meaning | Next |
| --- | --- | --- |
| `CHECK PASSED` | awake PC accepted; every controller step as expected; the off script ran after the kill, and within 19 s of the start of the hang; charge enable 00 throughout | step 2 |
| `PASSED: cable out and back are seen` | the program would stop, and accept the PC again | step 3 or done |
| `PASSED: a sleeping PC is refused` | for at least 15 s the program would not have charged | done |
| `FAILED: a sleeping PC looks like an awake one` | the kernel did not report the sleep | Alexander decides whether charging from a sleeping PC is allowed |
| other `FAILED` or `STOPPED` | the text names the step | find the cause before any armed run |
| "Pull the cable out", or `PULL THE CABLE` in the text | charge enable not 00 or not readable, or more than 50 mA into the battery: for 10 s in a sitting, in all five readings of a port check | cable out, and it stays out until it is understood |
| `INCONCLUSIVE` | cable not seen out for 5 s, PC slept less than 20 s, a failed reading or a gap | one repeat |

`Outcome: passed` needs steps 1 and 2. **A pass does not show** anything about charging, the driver, or the program together with an armed driver.

## Tested on the PC

`tests/river-charge-controller/first-run/test_first_run.py`, about 80 s. A made-up phone, but the real PC and phone scripts, the unchanged program and unit, and
in `check` this PC's own systemd: whole runs in dash and BusyBox ash, three deliberately broken versions, both sittings, a cable that is
never pulled, a sleeping PC that is not recognised, every refusal, and 19 verdicts.
Also charge enable turning on before, during and after the start of a part, or for a moment only, or becoming unreadable; current into the battery; a recorder that does not start. The phone's systemd, Python and USB states are not covered by it.

## Way back

Nothing to undo: `$S clean`, or any restart.
