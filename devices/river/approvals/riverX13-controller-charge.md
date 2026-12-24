# River: the first automatic charge, with nobody at the phone

Approval: approved 2026-12-24 by Alexander: charging under Linux with nobody at the phone, up to one full charge by the controller; the four steps and the limits below, from a PC port, 300 mA. Not part of it: installs, charging above the controller's stop, wall chargers, anything on the internal storage
Rehearsal: passed 2026-12-24, twice: 49 samples in 4 min each, charge enable 00 in all, back on riverX12 with the same settings. The second one is for the final files (way home and lock corrected). The very first run failed, see [below](#the-first-rehearsal). Third, with the corrected controller: passed 2026-12-24, 48 samples, the same result
No stop after the restart: accepted 2026-12-24 as part of the plan Alexander approved that day, which names this restart with the cable left in and nobody there to pull it. The details [below](#the-one-step-without-a-stop-on-the-phone) were found later and reported to him; he has not answered on them separately. Start at about 57 %, so even at 1 A the limit of 90 % is more than half an hour away
Outcome of reset-cable-in: **passed 2026-12-24**. 291 mA before the emergency restart with the cable in; on riverX12, 22 s after the start, 1042 00, 1006 47, no current, and the same in 15 more readings. 1061 was back at 14 (1 A), as on 2026-12-23. Settings as before
Outcome of chip-timer: **passed 2026-12-24**. With the real driver and its software stops held back, the bark came 125.0 s after the last confirmation and the current was gone 8.9 s later, with charge enable still 01 for 5.0 s more. The phone kept measuring, 11 mAh went in. A frozen kernel stays untested
Outcome of charge: **passed 2026-12-24, second try**, after both safety steps had passed again with the corrected controller. It started by itself, stopped by itself and stayed off for 30 min. The first try ended with an unwanted second charge, see [below](#the-first-automatic-charge)

Prepared on the PC on 2026-12-24. Only the first rehearsal has run on the phone, without charging. "Charge enable" is register `0x1042` of the charger chip: 00 off, 01 on.
"Driver" is the charger module `qcom_smbx`, "controller" the program of the [design](../../../docs/research/river-charge-controller-design.md), since the first try with a lower restart voltage,
"watcher" the phone script of this kit. **Charging off** always means: `0x1042` reads 00, no charging state in `0x1006`, at most 50 mA into the battery.

## Steps

`build/river-charge-own/own.sh COMMAND`. Each starts and ends on riverX12 and refuses unless the one before it passed with the same files.

| Command | What happens | Charging | Passed when |
| --- | --- | --- | --- |
| `rehearse` | riverX13 from RAM, driver loaded unarmed, controller and watchers for 4 min; the switch-off module tried on both kernels while charging is off | none | charge enable 00 in all samples, settings equal before and after |
| `reset-cable-in` | the image and module of the [restart test](river29-charge-reset.md), then an emergency restart with the cable left in | about 5 s | first reading afterwards, and 10 or more after it: charging off |
| `chip-timer` | real driver with a test change: three confirmations, then none; the driver's software stops are held back | about 2.5 min | the current ends 7 to 12 s after the timer's warning, with charge enable still 01 |
| `charge` | the controller measures, starts below 4.08 V, stops at a reading of 4.19 V, and is watched for 30 min more | 45 to 70 min from 4.00 V **(estimate)** | it started and stopped by itself, and stayed off |

`check COMMAND` reads files on the PC only. `safe` first ends the controller and the watcher, then reads the charger, and goes through the way out if charging is
not ruled out; it does not restart the phone into riverX12. Its last line says "charging is off" only after such a reading, never for a phone in Motorola's fastboot. After `rehearse` has passed, the `Rehearsal:` line above is set to `passed` by hand; this file is not in the checksum list.

Rest voltage at the start: 3.80 to 4.02 V for `reset-cable-in`, 3.80 to 4.05 V for `chip-timer`, 3.85 to 4.075 V for `charge`.
Battery at 17 to 32 °C, so that there is room for the limit of 6 °C.

## The first rehearsal

On 2026-12-24 the first `rehearse` ended as FAILED: "the watcher died (KILLED)". Charge enable read 00 all the time, the way out and the way home worked,
and riverX12 had the same settings as before. **Cause of that `state/stop`:** the watcher ran inside `systemd-inhibit`, which drops `NOTIFY_SOCKET`. Its signs of
life did not reach systemd, and the 40 s watchdog ended it. It was no fault of the charger, the driver or the controller. Now the watcher is the unit's own process and
the sleep block runs beside it; the watcher ends the session if the block ends. The made-up phone of the tests had hidden this and now behaves like the real one.
`state/stop` is removed by hand after a rehearsal has passed.

## The first automatic charge

2026-12-24, riverX13 from RAM, 300 mA from a PC port, nobody at the phone. The controller measured, started and ended the charge by itself.

| | Value |
| --- | --- |
| Rest voltage before | 3.897 V |
| Charging | 91 min, 439 mAh, 292 to 296 mA in the ten-minute samples (one at 263 mA) |
| End | by the controller at a reading of 4.190 V |
| Highest temperatures | battery 28.7 °C, board 31.3 °C |
| Rest voltage after 2, 5 and 10 min | 4.092, 4.084 and 4.080 V |
| Back on riverX12 | charging off, settings as before, 4.077 V |

**Not passed:** 657 s after the end the controller began a new charge. The watcher ended it at its first sample, and charging off was verified.
**Cause:** the controller started again below 4.080 V, and the settling battery fell below that by itself. It would have gone on with small
top-ups. **Change:** after a finished charge it starts again only below 4.030 V (`AGAIN_UV`). A new plug-in, a start of the program, or a pause
within a charge still goes by 4.080 V. No limit and no stop was changed.

The first two steps need a rest voltage below 4.02 and 4.05 V. The battery is brought there with the cable in, by processor load above what the
port supplies (`build/handson/drain/`).

## The second automatic charge, passed

The same day, with the corrected controller. All four steps were run again from the start.

| | Value |
| --- | --- |
| Restart with the cable left in | charging off at 25 s after the start and in 15 more readings |
| The chip's own timer | bark 128.7 s after the last confirmation, current gone 8.3 s later, charge enable still 01 for 5.3 s more |
| Rest voltage before the charge | 4.007 V |
| Charging | 31 min, 148 mAh, at most 296 mA |
| End | by the controller at a reading of 4.190 V |
| Highest temperatures | battery 29.1 °C, board 31.7 °C |
| Rest voltage after 5, 15 and 30 min | 4.083, 4.077 and 4.072 V; charging stayed off, also below the old restart voltage of 4.080 V |
| Back on riverX12 | charging off, settings as before, 4.070 V |

**Not shown:** a new charge below 4.030 V, an unplug and replug while charging, a frozen kernel, charging while the phone is in use.

## Why the rehearsal cannot charge

- The probe of the driver leaves with "not armed" before its first register access, unless `river_arm=1` is given. The parameter is off by default
  and cannot change after loading. The module does nothing else when it loads. `test_modules.py` checks this in the source.
- The controller's only switch is a file that the armed driver creates.
- The switch-off module writes one value, 00, to one register, `0x1042`.

## The one step without a stop on the phone

`reset-cable-in` asks whether charging survives an emergency restart. **If it does, nothing on the phone ends it.** riverX12 has no charger driver and no
watcher, and the test module leaves the chip's own timer off. None of the limits below apply then, also not the temperature limits. The current would
be up to 1 A, because the restart puts that setting back (seen on 2026-12-23). Only the chip's 4.20 V float and its own stop at full remain, and that stop was never seen on River.

- Normally the PC reads the phone over USB or Wi-Fi as soon as it is back and switches charging off. Files are copied only after 90 s of uptime, so about 2 min of such charging are expected at least.
- If `own.sh` is killed or gives up, a second process on the PC runs `safe` again and again for up to 3 h, until charging is off or the phone is in Motorola's fastboot.
  It also goes on after an alarm. The sound itself is asked for only once per restart test.
- **If the PC fails but its port keeps power, or both links stay dead, charging goes on until the cable is out.** The last line of the run says so.

A stop that starts by itself on riverX12 would need an install, which this approval does not include.

## Limits

| Limit | Value | Who |
| --- | --- | --- |
| Battery temperature | 15 to 38 °C, at most 6 °C above the start | watcher |
| Battery voltage, current | 3.40 to 4.22 V, 450 mA | watcher |
| Four board thermistors | 43 °C, twice in a row. Motorola's own first limit for the one next to the charger. The fifth is not read: it sits on the charger chip's own converter | watcher |
| Time, charge | 3 h, 900 mAh | watcher |
| Cable, input limit, float | cable in, 500 mA, 4.20 V | watcher |
| No word from the PC | 120 s | watcher |
| Failed readings, no round for 20 s | twice, once | watcher |
| No confirmation | 20 s; in `chip-timer` 158 s, and 5 s later a backstop | driver |
| The controller's and the driver's own limits | see the design | both |

## The way out, in this order

Until a reading proves charging off: the controller off and `0` to the driver, after which charge enable must read 00 within 3 s; the driver's own stop; unload
the driver; the switch-off module; and only then, if no charger module is loaded, a restart into Motorola's fastboot, which charges by itself, without the
limits of this kit. On the image of the restart test its module's own switch-off comes first; the separate switch-off module does not exist for that kernel.
systemd runs the way out after the watcher has ended, however it ended. The kit never restarts the phone in an orderly way with a charger module loaded.

**Sound: one case only.** All sound is in `alarm.sh`. `own.sh` calls it when the phone itself has reported that its whole way out ran and failed, and two readings
of the same boot, 10 to 60 s apart, the last less than 30 s old, show charge enable on, the cable in and more than 50 mA into the battery.
`alarm.sh` checks this again, asks the phone before every sound, and ends when that is no longer so, when the phone does not answer, with
`touch build/river-charge-own/state/alarm-ack`, or after 10 min. Everything else is silent, also a way out that could not be run. If no sound service listens on the PC, the alarm cannot be heard;
the log then says so at the start. A muted or unplugged loudspeaker is not noticed.

## What happens if

| Event | Then |
| --- | --- |
| After the restart of `reset-cable-in`: PC or both links dead | **no stop on the phone**, see [above](#the-one-step-without-a-stop-on-the-phone) |
| On riverX13: the PC script is killed, the PC sleeps or loses power | the watcher ends the charge after 120 s. The script blocks the PC's idle sleep. `state/COMMAND.result` still says `RUNNING`; `own.sh safe` reads the phone |
| The image does not start | the phone is in lk2nd's fastboot, or in Motorola's. The PC restarts it up to three times and reads the charger on riverX12. Without a reading the last line says `CHARGING NOT READ`, and `state/stop` is written |
| `safe` while another command works | it does nothing and says `NOT RUN`, exit 5. After a killed command it runs within about 5 s |
| USB network dies | Wi-Fi is used, and the other way round |
| On riverX13: both die | the watcher ends the charge after 120 s. The PC says `CHARGING OFF NOT VERIFIED`, no sound |
| The controller dies | systemd runs the off script; the driver stops after 20 s; the watcher ends the session |
| The watcher dies or hangs | systemd ends it after 40 s at the latest, ends the controller and runs the way out. The PC sees the end, reads the phone and allows no more charging |
| The phone crashes | it restarts into riverX12, which has no charger driver. Charge enable was 00 after a crash on 2026-12-23, with the cable out; `reset-cable-in` asks this with the cable in |
| The kernel hangs completely | only the chip's timer, about 137 s after the last confirmation. `chip-timer` shows it under the real driver, but with a running kernel. **A frozen kernel stays untested** |

**These end charging until the cause is written here:** charging on after the restart, no cutoff by the chip, any stop that could not be verified or needed more
than `0` to the driver (the kernel log is checked for the driver's 20 s stop too), a dead watcher, charge enable on with no controller running, lost contact without a reading afterwards, an unplanned restart, changed settings, an end in Motorola's fastboot. The kit then
keeps a file `state/stop` and refuses every step with charging.

## Writes, complete

- By the driver: as in the [ceiling record](riverX13-ceiling.md#writes-complete). By the module of the restart test: as in its record.
- By the switch-off module: `0x1042` = 00.
- Never: `0x1090` to `0x10a3`, `0x1651` bit 7. The kit does not write `0x4809`; the gauge driver clears that status register in its normal work.
- The USB input converter is read once, by the usual battery check on riverX12, where no charger driver exists.
- Files: `/tmp` and `/run` on the phone (RAM). No partition, no install.

## Files

`sha256sum -c build/river-charge-own/SHA256SUMS`. The script refuses if a file differs or is not named here.

| File | SHA-256 |
| --- | --- |
| `build/river-charge-own/own.sh` | `f4761bbdd11ea7f6e0f7bc0cb9f50180ef8802a6dab482dac042beb1faf770ae` |
| `build/river-charge-own/reading.sh` | `3cb607ec6ffa0835b521edd25e31dfab3dd8650b33148729426e9f0bd817e699` |
| `build/river-charge-own/alarm.sh` | `497f4374a8121e8f8c62983373072ff64db7a21bc1db10447a6bf1bdd5f6d772` |
| `tests/river-charge-controller/own-charge/own-phone.sh` | `eefcc9126f6b58d4c648fdb8f0cc5b39fd308cd9fffca9a2c7253b787b03d71d` |
| `tests/river-charge-controller/own-charge/own_verdict.py` | `1d95807ccd62733c539f52477679ed9e0a27bd1e8ae15f1d47acbe5ce5ef502d` |
| `devices/river/fixes/charge/river-charge.py` | `8f7c80c1645b750dc24e2e0cd9ca489d9cbc3bfea36603c465d309881a5ac627` |
| `devices/river/fixes/charge/river-charge-off.sh` | `b5e3aea51d8a95a8eae4b2d6786e79a449eecdbdb64b36a7c4371d8fa588ed5a` |
| `devices/river/fixes/charge/river-charge.service` | `df59bf1511931f916facc4edaa6968a927ed05bb7b08b5d86b07e931e7d0c086` |
| `build/riverX13-ceiling/ceiling-log.py` | `c2d1ef06a7ac40696795e7502e988b1a5a0ee3dd649964057d09a8e8229a84f3` |
| `build/river-charger/supervised-trial/check-preflight.py` | `6456f4b9ac544d86c648b735dad9ce734c8a1e1bfe3636e1194d94492f3b6b06` |
| `build/river-charger/bite-sudo.py` | `da20b47dfca1856e4926ee7d9017193d3f065734dd9cd7fcd865a646a30030ec` |
| `scripts/river-battery-check.sh` | `f17fa34eee90b33f12c82685de7bcc38ed93929d959e5d48957c8cfb422f8eb1` |
| `tests/river-charger/charge-reset/river-charge-reset-phone.sh` | `e81803a6c036fcbb14f7542b815162f74f12176b7bad4954802b776dc3f02b73` |
| `tests/river-charger/watchdog-cutoff/river-wdog-cutoff-phone.sh` | `c9cda3b4796145aedcd72d814c3f9ad72b027246de8c779bc3c87dc42228687b` |
| `build/river-charge-controller/module/qcom_smbx.ko` | `8aaac07888dae229e01489a18eafce0f57667dbc0584767f0450be7ff58a8951` |
| `build/river-charge-own/hold/qcom_smbx.ko` | `f59cec539bef89057977dad4ec5dcb4b1c3e58d42c99f7688eb7e64f2e6bd588` |
| `build/river-charge-own/off-x12/river_pmi632_off.ko` | `8b5b129877135d99f28941eaa28bef9592b6eaa04285f49062ad2651dbc80dca` |
| `build/river-charge-own/off-x13/river_pmi632_off.ko` | `16bb934233abb463fcc826297f4bf491e7a7ecaf512516c9933580d809c7b2aa` |
| `build/river-charger/watchdog-module-charge-reset-300ma/river_pmi632_charge_reset.ko` | `e4d237baaed33cf3c75164830ff0521906273559a9e1f89519589dcccc933f6f` |
| `build/riverX13/out3/accept/ramboot-7.1.3-riverX13-g5d3b9cbe9efd.img` | `edcefb8e736d90a0213658b5c21c124288707bad603c91481dd31261a6ce4252` |
| `build/river-charger/supervised-trial/ramboot-panic/ramboot-7.1.3-river29-charger-disabled-g8437cb0261ec-dirty.img` | `059680a6205ab73ace926abffa7b59ab928a9b4e3c8e374407a3b6bfcd3426df` |
| `artifacts/river/lk2nd-forcefastboot/lk2nd-23.1-forcefastboot-msm8953.img` | `0053d955c906ac9c5b6211fd24882ce7568265c6a2924804611697b3ec5779fc` |

The modules come from `build-modules.sh`: `hold/` is the controller's driver `641b5d01ca5a` plus `own-charge/hold.patch`; the two `off` modules are
one source built for each kernel. Their version strings match riverX13 and riverX12.

## Tests on the PC

In `tests/river-charge-controller/own-charge/`, with a made-up phone, in a closed namespace without network or sound devices:

| Test | Covers |
| --- | --- |
| `test_quiet.py` | no sound outside `alarm.sh`; when `own.sh` may call it; when the PC's sound counts as off; nothing survives a killed test run |
| `test_phone.py` | 28 cases of the watcher and the way out, dash and BusyBox, with the unit's 40 s watchdog |
| `test_pc.py` | 41 cases: each command whole, what each accident leads to, and `safe` in each situation |
| `test_modules.py` | the unarmed driver, 19 scenarios of the test driver, the older driver suite on it, the switch-off module |

**They cannot show** how the real chip, systemd or the two links behave. `alarm.sh` was never run or loaded, only read.
