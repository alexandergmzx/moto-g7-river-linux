# River: the automatic charge on riverX15, with nobody at the phone

Approval: approved

Basis: Alexander's decision of 2026-12-24 that full automatic charges under Linux may run without him, within the limits below ([record](README.md)). Not covered: installing this kernel.
Rehearsal: passed 2026-12-24, 48 samples, charge enable 00 in all, display "Discharging" throughout, back on riverX12 with the same settings
Outcome of charge: **passed 2026-12-24**: started by itself at 4.005 V at rest, 128 mAh in 26 min, ended at its own stop (4.190 V while charging), stayed off for 30 min, 4.070 V at rest; at most 295 mA, battery 27.4 °C, board 30.5 °C; back on riverX12, charging off, settings as before
Battery display: **right on 2026-12-24**: "Charging" in all 309 judged samples, "Not charging" in all 365 while held, "Discharging" before and after the driver. The icon on the screen was not looked at

Prepared on the PC on 2026-12-24. The kit goes by
`Approval: approved` and by the sums at the end; the other three lines are for the reader. Words as in
[the record of the first automatic charge](riverX13-controller-charge.md), here "the riverX13 record".

What is asked for: one automatic charge from a PC port with nobody at the phone, 300 mA, up to the controller's own stop, on [riverX15](riverX15.md) from RAM,
plus the rehearsal before it and repeats of both within these limits. Not part of it: installs, a higher stop, wall chargers, anything on the internal storage.

## What it shows

riverX15 is meant to become the daily kernel later. It has passed its [hands-free acceptance](riverX15.md#outcome) with the charger never armed. This run shows:

1. **The charge.** The controller starts and stops by itself, and charging stays off for 30 min. Judged by the unchanged verdict of the riverX13 record.
2. **The settings.** All charger settings are the same before the driver is loaded and after it is unloaded, and on riverX12 before and after the run.
3. **The battery display**, for the first time with the armed driver. A finding of its own, see [below](#the-battery-display).

## Steps

`build/riverX15-charge/charge.sh COMMAND`. Each starts and ends on riverX12.

| Command | What happens | Charging | Passed when | Time |
| --- | --- | --- | --- | --- |
| `check COMMAND` | may it run? Reads files on the PC only | none | | seconds |
| `rehearse` | riverX15 from RAM, driver loaded unarmed, controller and watcher for 4 min; the switch-off module tried on both kernels while charging is off | none | charge enable 00 in all samples, settings equal before and after | about 8 min |
| `charge` | the controller measures, starts below 4.08 V, stops at a reading of 4.19 V, and is watched for 30 min more | about 31 min from 4.01 V, 91 min from 3.90 V (riverX13) | it started and stopped by itself, stayed off, settings equal | about 67 min from 4.01 V, 2 h 10 min from 3.90 V |
| `safe` | as `own.sh safe`: charging off, verified. `safe home` then also goes back to riverX12 | ends it | | 1 to 5 min |

`rehearse` needs this record approved, the acceptance of riverX15 passed, and `own.sh charge` passed with its present files. `charge` also needs
`rehearse` passed with the same files and no `state/stop`. Rest voltage at the start of `charge` 3.85 to 4.075 V, battery 17 to 32 °C, as on riverX13.

## What is the same as on riverX13

`charge.sh` loads the functions of `own.sh` and changes only what the next table lists. `own.sh` itself is not touched. Its lock and its "no more charging" file
(`build/river-charge-own/state/lock` and `state/stop`) hold for all charging kits, so two of them never run at the same time.

**The [limits](riverX13-controller-charge.md#limits) are the same, to the number:** 300 mA, the controller's stop, 15 to 38 °C, 6 °C above the start, 4.22 V, 450 mA, four
board thermistors at 43 °C, 3 h, 900 mAh, 120 s without a word from the PC. Never above 90 %: the controller stops at about 76 to 78 %, and 900 mAh is the
bound if it does not. The [way out](riverX13-controller-charge.md#the-way-out-in-this-order), its table of accidents for riverX13, and the
[list of writes](riverX13-controller-charge.md#writes-complete) are the same too, without the module of the restart test.

| Different | How |
| --- | --- |
| Kernel | riverX15's image. It brings the charger module, on the block list of the command line. The kit loads it by hand from a copy in `/tmp`; the PC checks the copy's sum against the riverX15 record, and the phone refuses unless its image holds the same file |
| Switch-off module | the same source, built for riverX15 |
| Phone script | a copy of the riverX13 one with three changes: the kernel's name, that check, and the display at the end of each sample. A copy, because it is also the way out: what runs on the phone should be one whole file. A test compares the two |
| Three functions of `own.sh` | they name riverX13 in their text. `charge.sh` replaces the six places when it starts and refuses if it finds other ones |
| Commands | no `reset-cable-in`, no `chip-timer`: see the next section |
| If nothing switches it off | after two readings that prove it, this script ends and `own.sh safe` takes over: one more whole way out, two new readings, then its own alarm. As in the [replug kit](riverX13-replug.md). **So the alarm comes later than on riverX13:** usually by minutes, by the time limits up to about a quarter of an hour, on a very slow link still later. It charges in silence until then |
| The phone's Wi-Fi address | also written to `build/river-charge-own/state/wifi`, as soon as it is known, for `own.sh safe` |

**Sound:** none, as with `own.sh`. The only exception is that alarm.

## Why the two safety steps are not repeated

**`chip-timer`** showed on riverX13, twice, that the chip's own timer ends the current when the driver goes silent. riverX15's module is another file from the
same source, so the files themselves were compared (`test_modules.py`):

- All 17844 bytes of code are equal, and so are the data and the tables. All 1019 references lead to the same things.
- Only the names of source files in kernel warnings, the build's own number and the kernel's name differ.
- The kernel's options are the same as riverX13's. The device tree has one line more, for the proximity sensor.
- The new part of the gauge driver only reads the charger's status. It writes nothing to the charger.

The timer sits in the chip, and the same code starts it. A repeat would need a third file, a test driver with its software stops held back for 158 s. It would
say nothing more about the file that charges here, and those are the minutes with the fewest stops. So the kit has no such step.
**What stays untested, as on riverX13: a frozen kernel.** A changed driver source or another compiler would need the step again; the test fails then.

**`reset-cable-in`** asks whether charging survives an emergency restart into riverX12. It ran with another image and its own module. Nothing in it depends on riverX15.

The gate still depends on both: `own.sh charge` counts as passed only after them, with the files listed below.

## The battery display

[The fix](../../../docs/research/river-charging-display.md) has only run without a charger supply so far. Each sample of the watcher, every 5 s, now ends with the
gauge's status and the charger's own. The PC reads both also before the driver is loaded and after it is unloaded.

| Situation | Expected of the gauge |
| --- | --- |
| Charging: charge enable 01, charger state 1 to 4 | Charging |
| Held, before the start and after the controller's stop: charge enable 00 | Not charging, also where the charger itself says Full |
| No armed driver: the rehearsal, before and after the charge | Discharging |

- The registers decide what is right, not the charger's own word.
- **A wrong display changes nothing about the charge.** The watcher only writes it down. The last line of the run has the result of the charge first, then
  `DISPLAY OK`, `DISPLAY WRONG` or `DISPLAY NOT SHOWN`. A run can pass with a wrong display. riverX15 should not become the daily kernel then.
- `DISPLAY OK` after `charge` needs at least 10 steady samples held **after** the last charging one. A run that ends early says `DISPLAY NOT SHOWN`.
- The first sample after a change is not judged, because its values are read one after the other.
- Single readings of Discharging, at most 2 in 100, count as right and are reported. The gauge only tries the charger's lock, so it can miss it if another program reads the
  battery at the same moment.
- The icon is not judged: UPower and Phosh follow the gauge. `build/handson/display/check.sh` may be run by hand during the charge and after it; it only reads.

## What happens if

As in the [riverX13 record](riverX13-controller-charge.md#what-happens-if), for riverX15 instead of riverX13. Also:

| Event | Then |
| --- | --- |
| The image holds another driver than the recorded one | setup refuses before it loads anything, the phone goes home |
| The PC script is killed | the watcher ends the charge after 120 s. `charge.sh safe home` reads the phone and brings it back, also over Wi-Fi alone. `own.sh safe` works too, but does not bring it back |
| Charging off is verified only at the very end of a failed run | the last line has no `DISPLAY` words. By hand: `python3 -I tests/river-charge-controller/x15-charge/display_verdict.py charge RUN_FOLDER` |
| The display cannot be read | `DISPLAY NOT SHOWN`; the charge goes on by its own rules |

## Files

`sha256sum -c build/riverX15-charge/SHA256SUMS`. The script refuses if a file differs or is not named here. From the seventh line on it is the whole list of
`build/river-charge-own`, with files this kit does not use, so that both kits stand on the same ones.

<!-- sums -->
```
755d4f5e899350c12243073d98ac916671e9b28f0aadf6e71ed7538feb2928e8  build/riverX15-charge/charge.sh
396d926ee827bb4bc3c643e671da2105c35613aed2e10b3e94285fdf1167264c  tests/river-charge-controller/x15-charge/own-phone.sh
fe1507ce72f24e7e35313f1d5bee8606fba06f2c946d7e44182afd6521f779e0  tests/river-charge-controller/x15-charge/display_verdict.py
ffc52ea9320cc5afb054c2d792018f3ec7f3e3df630720bce9f7b46251546fde  build/riverX15-charge/off-x15/river_pmi632_off.ko
373e5f9995ee33ceb578c9597b82d3be43db334ccc6c87eec6e953bb37918ca1  build/riverX15/out/modstage/lib/modules/7.1.3-riverX15-gdfd7223a42f1/kernel/drivers/power/supply/qcom_smbx.ko
892f17398f74609696267ca0b6567c37c1341eed981442ecae4cb0fa27782534  build/riverX15/out/accept/ramboot-7.1.3-riverX15-gdfd7223a42f1.img
f4761bbdd11ea7f6e0f7bc0cb9f50180ef8802a6dab482dac042beb1faf770ae  build/river-charge-own/own.sh
3cb607ec6ffa0835b521edd25e31dfab3dd8650b33148729426e9f0bd817e699  build/river-charge-own/reading.sh
497f4374a8121e8f8c62983373072ff64db7a21bc1db10447a6bf1bdd5f6d772  build/river-charge-own/alarm.sh
eefcc9126f6b58d4c648fdb8f0cc5b39fd308cd9fffca9a2c7253b787b03d71d  tests/river-charge-controller/own-charge/own-phone.sh
1d95807ccd62733c539f52477679ed9e0a27bd1e8ae15f1d47acbe5ce5ef502d  tests/river-charge-controller/own-charge/own_verdict.py
8f7c80c1645b750dc24e2e0cd9ca489d9cbc3bfea36603c465d309881a5ac627  devices/river/fixes/charge/river-charge.py
b5e3aea51d8a95a8eae4b2d6786e79a449eecdbdb64b36a7c4371d8fa588ed5a  devices/river/fixes/charge/river-charge-off.sh
df59bf1511931f916facc4edaa6968a927ed05bb7b08b5d86b07e931e7d0c086  devices/river/fixes/charge/river-charge.service
c2d1ef06a7ac40696795e7502e988b1a5a0ee3dd649964057d09a8e8229a84f3  build/riverX13-ceiling/ceiling-log.py
6456f4b9ac544d86c648b735dad9ce734c8a1e1bfe3636e1194d94492f3b6b06  build/river-charger/supervised-trial/check-preflight.py
da20b47dfca1856e4926ee7d9017193d3f065734dd9cd7fcd865a646a30030ec  build/river-charger/bite-sudo.py
f17fa34eee90b33f12c82685de7bcc38ed93929d959e5d48957c8cfb422f8eb1  scripts/river-battery-check.sh
e81803a6c036fcbb14f7542b815162f74f12176b7bad4954802b776dc3f02b73  tests/river-charger/charge-reset/river-charge-reset-phone.sh
c9cda3b4796145aedcd72d814c3f9ad72b027246de8c779bc3c87dc42228687b  tests/river-charger/watchdog-cutoff/river-wdog-cutoff-phone.sh
8aaac07888dae229e01489a18eafce0f57667dbc0584767f0450be7ff58a8951  build/river-charge-controller/module/qcom_smbx.ko
f59cec539bef89057977dad4ec5dcb4b1c3e58d42c99f7688eb7e64f2e6bd588  build/river-charge-own/hold/qcom_smbx.ko
8b5b129877135d99f28941eaa28bef9592b6eaa04285f49062ad2651dbc80dca  build/river-charge-own/off-x12/river_pmi632_off.ko
16bb934233abb463fcc826297f4bf491e7a7ecaf512516c9933580d809c7b2aa  build/river-charge-own/off-x13/river_pmi632_off.ko
e4d237baaed33cf3c75164830ff0521906273559a9e1f89519589dcccc933f6f  build/river-charger/watchdog-module-charge-reset-300ma/river_pmi632_charge_reset.ko
edcefb8e736d90a0213658b5c21c124288707bad603c91481dd31261a6ce4252  build/riverX13/out3/accept/ramboot-7.1.3-riverX13-g5d3b9cbe9efd.img
059680a6205ab73ace926abffa7b59ab928a9b4e3c8e374407a3b6bfcd3426df  build/river-charger/supervised-trial/ramboot-panic/ramboot-7.1.3-river29-charger-disabled-g8437cb0261ec-dirty.img
0053d955c906ac9c5b6211fd24882ce7568265c6a2924804611697b3ec5779fc  artifacts/river/lk2nd-forcefastboot/lk2nd-23.1-forcefastboot-msm8953.img
```
<!-- end -->

`off-x15/` comes from `build-modules.sh`, with riverX15's folders mounted read-only. After an edit: `build/riverX15-charge/sums.sh`, then the new list goes in here, and
`rehearse` runs again.

## Tests on the PC

In `tests/river-charge-controller/x15-charge/`, with the made-up phone of the riverX13 kit, in its closed namespace without network or sound devices:

| Test | Covers |
| --- | --- |
| `test_charge.py` | 80 cases: the cases of the riverX13 watcher on this phone script, and its mAh and time limits with lower numbers; the display's verdict on made-up samples; each command whole, with accidents and with wrong displays; and what fails when a protection or a change is taken out |
| `test_modules.py` | the driver file against riverX13's, and that a changed instruction, table or text is noticed; the switch-off module |

**They cannot show** how the real gauge and charger answer each other while the driver is loaded and unloaded. The fix has a
[known limit](../../../docs/research/river-charging-display.md#the-fix): an unload at the very moment of a reading can log a kernel warning. It would not end the run.
