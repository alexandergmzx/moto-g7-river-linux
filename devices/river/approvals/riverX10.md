# River X10: stronger vibration

Built on 2026-12-18. Release `7.1.3-riverX10-g2c44233ff5d0`. **Measured on
2026-12-19: short taps start about 8 dB stronger** ([outcome](#outcome)); the feel check is open. It is the daily river29 kernel plus one new driver option, off by default.

## Question

Is Linux's vibration weaker than stock Android's, and does stock's drive level make it stronger?

Answer on paper: **a long vibration already has stock's level. Short ones start too weakly.**
Stock drives short effects about three times harder than long ones; Linux drives everything at
the long level. So this test adds stock's strong start. It does not make a long buzz louder,
because stock does not either.

## Comparison with stock

Sources: the register trace of stock on this phone
([ground truth](../../../docs/research/android-ground-truth-2026-12-11.md), steps v01 and
a01-a03); Motorola's driver (`android_kernel_motorola_sdm632`, branch `lineage-23.0`,
`drivers/misc/awinic/aw869x/`) and device tree; the waveform files on the stock vendor partition.

| Setting | Stock, short effect | Stock, ringtone | Stock, long | River29 |
| --- | --- | --- | --- | --- |
| Boost voltage (`0x34` bits 7:3) | 8.75 V | 8 V | 6.25 V (source only) | 6.25 V |
| Gain (`0x39`) | `0x20` | `0x20` | `0x0e` (source only) | `0x0e` |
| Waveform amplitude, of 127 | 77 key tap, 127 long press | up to 127 for 30 ms at most, about 40 in longer parts | 127 | 127 |
| Voltage x gain x amplitude, full scale = 1 V | 2.2 | 2.0 short, 0.6 longer | 0.7 | 0.7 |
| Length | 12.3 ms in phase, then 15 ms of braking | as the file | as asked | as asked, 5 s at most |
| Frequency | 203 Hz (59 samples at 12 kHz) | same | same | same |
| Boost peak current (`0x34` bits 2:0) | 3.5 A, never written | same | same | never written |
| Interrupt mask `0x03` | `0x3f` | FIFO interrupt on | `0x3f` | FIFO interrupts masked, rest not written |
| Under-voltage, over-current, over-temperature | the chip's own, never changed | same | same | same |

- The device tree sets only the reset, interrupt and context pins for this chip, no drive values.
  The voltage and 205 Hz values next to it belong to another chip (DRV2624), disabled on River.
- Stock lowers the long gain to `0x06` while its context pin (TLMM 9) is high. Linux does not
  read that pin.
- Motorola's ringtone files use an amplitude of about 40 at 8 V and gain `0x20` for longer
  parts. That equals the long level, so the product in the table seems to be what counts. This is
  an inference. Against it: in the [river27 test](../logs/2026-12-12-river27.txt), gain `0x14` and
  `0x20` at 6.25 V sounded no louder than `0x0e`. The hands-free part checks both.

## Register 0x00

Never write it: `0xaa` there resets the chip.

- **What the driver already did in river29:** at probe it pulses the reset pin and reads `0x00`
  once to check the chip ID (up to 5 tries if the answer is wrong). It never writes it, and its
  access table refuses a write.
- **What is new:** nothing. The new code neither reads nor writes `0x00` or `0x02`. A host test
  checks this on the real driver source.
- **The tests** never load or unload the module, so they cause no further ID read. They read the
  chip only through the new file `drive_status`, which leaves out both registers. They do not use
  the regmap register dump, because it would read `0x00`.

## Source

Branch `river-testX10`, worktree `build/riverX10/linux`, two commits on river29's source
`8437cb0261ec`, only `drivers/input/misc/aw8695.c`, +348, -45 lines: `85092cee5896` adds the
option, `2c44233ff5d0` reloads the normal waveform if loading the strong one failed half way.

Module parameter `aw8691_drive`, writable while running:

| Value | Start of a vibration | Then |
| --- | --- | --- |
| 0, default | as river29 | as river29 |
| 1 | 12.3 ms at 8 V, gain `0x20` (ringtone values) | river29's level |
| 2 | 12.3 ms at 8.75 V, gain `0x20` (short effect values) | river29's level |

- **Not above stock:** voltage, gain, amplitude and the length of the strong part are stock's. A
  motor model gives no larger swing than stock's own effects, for every motor quality tried.
- **The chip ends the strong part itself.** It plays strong part and weaker tail from its own
  memory and stops after 160 ms, even if the kernel hangs. After 100 ms the driver puts the
  normal long vibration in its place.
- After every stop the boost voltage is back at 6.25 V. If that write fails, the driver holds
  the chip in reset, as it already did for a failed stop.
- If the chip reports over-current or over-temperature after a strong start, the driver goes
  back to normal starts and logs it. Strong starts less than 60 ms apart become normal ones.
- Peak current, protection and mask bits are not written.
- The first strong start after a boot loads 810 bytes into the chip and comes a fraction of a
  second late. The test does that before it measures.

## Build

`build/riverX10/build.sh` holds the full command, the same options as [riverX08](riverX08.md), at
low priority on half of the cores. `build/riverX10/pack-acceptance.sh` packs the test image.

Compared with the recorded river29 build:

| Difference | Why |
| --- | --- |
| Release name | |
| `CHARGER_QCOM_SMBCHG` off | No charger driver in test kernels. It is the PMI8950/8994 driver; River has no node for it, so it never did anything |
| `QCOM_PMIC_SEC_WRITE` gone | Helper selected only by that driver |
| Modules | The same 845 names. Code and data differ only in `aw8695.ko` |
| Device tree | Byte-identical |
| Command line | `panic=10`: a crash early in the boot restarts the phone after 10 s |

No compiler warning. The test image leaves out cameras (size limit) and the two bit-banged sensor
buses, so the light sensor and the compass do not work in it. This test does not need them.

| File under `build/riverX10/` | Bytes | SHA-256 |
| --- | --- | --- |
| `out/accept/ramboot-7.1.3-riverX10-g2c44233ff5d0.img`, test image, modules in memory | 32942080 | `40bb31010ca62a0f2217b2e71d135163609974cc7be4401e19ad33aab823541a` |
| `out/accept/modules.sha256`, its 176 modules | | `c6348085a501f068f273d85df5836ae708e3b508731e3b638914ba73459b6463` |
| `out/img/ramboot-7.1.3-riverX10-g2c44233ff5d0.img`, needs installed modules, not used here | 28477440 | `9412d2cb483d2fd0269be7f85f290b9aae59803864dafe4e56a627277d2f37d8` |
| `out/modules-7.1.3-riverX10-g2c44233ff5d0.tar` | 61409280 | `6a7859807b179492aa87fd4139f568533e5aacaa9cfc49acc5ed645b46afd2f3` |
| `aw8695.ko` (stripped, in both) | | `292db46598d1bb0371a4c260b66d9baea3513797f1dd9b0d900ebe801ed4d6e6` |
| `out/build/.config` | | `346d74a2016c83bf7ae6f3dad20ddeef35bdd563db7b09653b8793a969d14886` |
| `out/build/arch/arm64/boot/dts/qcom/sdm632-motorola-river.dtb` | | `631b0f8996d41932e9adf175f836f45ee778d3a1db196098aeca66407380992e` |
| `run-vibration.sh` | | `a2eceb90e9ad593ecbe5fd30e912a92d5ec631adef7477e1c2fa83dd6c229b01` |

Phone script and analyser: `tests/river-vibration/river_vibration_phone.py`
(`6473873c239557e1afceb7b27f1eeaf917ec2271845277c5536d1036ce5b23b9`) and `analyse_vibration.py`
(`30bc6831b50410378762ddefb8110bae9619c2a6ab4fc6c6e8115c332ff926ea`).

## Host tests, 2026-12-18

- `tests/river-vibration/test_driver.py`, 16 of 16: the real driver source against a simulated
  chip. With the default it makes the same register accesses as river29's driver, in the same
  order, also at probe and after errors. Also checked: register `0x00`, stock's limits, the way
  back to 6.25 V, suspend and removal during a strong start, failed writes, and a failed
  waveform load.
- `tests/river-vibration/test_vibration.py`, 29 of 29: the phone script and the verdicts against a
  simulated motor and microphone, including early stops and the restore after them.
- The level measurement on two recordings of the real motor from 2026-12-18: it stands 43 dB
  (bottom microphone) and 27 dB (back) above the noise. The motor fades with about 50 ms.
- `run-vibration.sh` against stand-ins for `ssh` and `fastboot`: normal run, `--stay`, feel check,
  wrong slot, failed image boot, battery refusal, a stop on the phone, another run active. Each
  ended in the expected state.

Not tested: everything that needs the phone. That the chip joins the queued waveforms without a
gap, and stops by itself after them, is taken from Motorola's driver and not yet seen.

## Limits

- Drive: values 0, 1 and 2 only. `aw8691_max_gain` is not changed.
- Pulses of 40 ms and 250 ms with rests of at least 1.1 s; about 27 s of vibration in 8 minutes.
- No sound is played, no GPIO or pin state read, no I2C scan, no module reload, no charger driver.
- Nothing is installed or flashed. The sound profile changes to select the microphone and is put
  back. The recordings contain room sound: they stay in `build/`, which Git ignores.

## Hands-free part

About 12 minutes with the boots. Phone on USB, lying still on something soft, where vibration
cannot make it fall.

```sh
build/riverX10/run-vibration.sh --desktop          # checksums and tools only
build/riverX10/run-vibration.sh measure --stay     # leaves riverX10 running for the feel check
```

1. RAM boot through Motorola's fastboot and the lk2nd force-fastboot build.
2. Four recordings, two with the back and two with the bottom microphone. Each holds five
   blocks: today's level, half of it, the 8 V start, the 8.75 V start, today's level again. A
   block is 8 taps of 40 ms and 4 pulses of 250 ms; during the last one the registers are read.
3. `aw8691_drive` goes back to 0 and the sound settings are restored.

The analyser compares the level at 203 Hz with today's level in the same recording. The motor
model expects about +6 dB 16 ms after the start, +4 dB at the peak of a tap and no change later.

| Verdict | Meaning |
| --- | --- |
| STRONGER START | At least +3 dB at the start with the 8.75 V kick in all four recordings, and no rise later |
| NO GAIN | Less than 1.5 dB in all four: the boost voltage or the gain does not act as assumed |
| NOT AS DESIGNED | The level after the strong start is more than 2 dB above today's: do not use it |
| INCONCLUSIVE | The phone moved, too much noise, wrong registers, or a gain between the two limits |

## Hands-on part, 1 minute

Only after STRONGER START; the script refuses it otherwise:

```sh
build/riverX10/run-vibration.sh feel
```

Hold the phone in one hand. There are 4 pairs. Each pair is 3 taps, a pause, 3 taps. Type `1` or
`2` for the stronger group; the order is random. Then two questions: any rattle or unpleasant
feel, and whether to keep it for daily use. Pass: 4 of 4 right and no rattle. At the end the phone
returns to river29.

## Stop rules

- The [battery rule](README.md): 3.80 V estimated and USB before the boot, 3.70 V before the feel
  check. The phone script stops below 3.75 V estimated or above 42 °C.
- An over-current or over-temperature flag of the vibration chip, a kernel warning (except the
  known display clock one), an I2C error, a vibration time limit or a failed stop ends the run.
- The strong starts come in order: 8 V first, 8.75 V only if that block was clean.
- In the feel check: any rattle, warmth or unpleasant feel. Type `s`.
- A failed boot or a slot other than a ends the run.

## Way back

`echo 0` to `/sys/module/aw8695/parameters/aw8691_drive` gives river29's vibration at once. Any
reboot returns to river29; the script does it by itself, also after a stop, unless `--stay` was
given (then `run-vibration.sh back`). If the motor ever keeps running, hold Power 10-15 s. A
kernel crash reboots by itself after up to 2 minutes (corrected 2026-12-19: the installed system sets `kernel.panic` to 120 s).

The way back handles a restart that stops in Motorola's fastboot (2026-12-19): one
`fastboot reboot`, then it waits again. Tested against a simulated phone only.

## Approval

The RAM boot and the measurement are covered by the [standing authorization](README.md).
Alexander picked this test kernel in the plan of 2026-12-18. Using the stronger start in a daily
kernel needs his yes after the feel check and its own record.

## Outcome

2026-12-19, hands-free part, phone lying screen down.

**Second run: `STRONGER START`.** Level at 203 Hz against today's, median of four recordings, motor
50 dB above the noise:

| Setting | Start of a tap | Peak of a tap | Long pulse, later |
| --- | --- | --- | --- |
| 8 V start | +7.2 dB | +4.0 dB | +0.4 dB |
| 8.75 V start | +7.9 dB | +4.8 dB | +0.8 dB |
| Half gain, as a control | -5.4 dB | -5.2 dB | -4.3 dB |

Today's level repeated within 1.4 dB. The back and the bottom microphone agree. So the boost
voltage and the gain act as assumed, and long vibrations stay as they are.

**First run: unusable, a fault of the test.** The test image lacked `arizona_micsupp`, so the
microphones had no supply and recorded only noise. The image was repacked with that module (the
checksums above are the new ones), the script now refuses to measure without the supply and records
a reference first. The link to the PC also stalled for an unknown time after that run; it did not
come back in the second.

**Every strength is scaled by 75 to 78 %** by a force-feedback gain set outside the test. It was the
same in both runs. The sender is not confirmed; feedbackd, Phosh's vibration service, is the likely
one. If it also applies on river29, part of today's weakness comes from there and needs no kernel
change.
