# River X09: headphone plug detection

Built on 2026-12-18. Release `7.1.3-riverX09-g0916466ead9f`. **Booted on
2026-12-19: it sees the plug**; the plug moves by hand are open ([outcome](#outcome)). It is the daily river29 kernel plus one new thing: it notices a plug going into or
out of the 3.5 mm jack. No microphone, button or impedance detection.

## Source

Branch `river-testX09`, worktree `build/riverX09/linux`, from river29's source `8437cb0261ec`.

| Commit | Content |
| --- | --- |
| `23ecce847892` | Madera interrupt fix for suspend, unchanged from `6a644246c355` (ran in riverX04 and riverX06). River29 lacks it: after the first sleep its codec interrupt stays disabled, so plug detection would stop working |
| `30350a227e4f` | Plug detection in `sound/soc/qcom/river-madera.c` |
| `0916466ead9f` | Same file, from the review: if the first read of the pin fails, detection does not start, instead of showing "unplugged". Both together: +170, -4 lines |

The kernel reports the plug as the read-only control `Headphone Jack` and as the input switch
`SW_HEADPHONE_INSERT`. It changes no routing and no volume. If detection fails to start, the
sound card still comes up and the kernel log says `no headphone plug detection`.

### Where the values come from

Motorola's sources are `android_kernel_motorola_sdm632`, LineageOS branch `lineage-23.0`:
the device tree overlay `sdm632-river-audio-overlay.dtsi` (DT) and
`drivers/extcon/extcon-madera.c` (EX). The stock device tree taken from this phone has the same
`cirrus,accdet` values. "Stock registers" are the codec dumps in the Android harvest.

| Setting | Value | Source | Seen on this phone under stock |
| --- | --- | --- | --- |
| Pin | JD1, `0x2d3` bit 0 | No `cirrus,jd-use-jd2` in DT:236-261; EX:3210-3225 | `0x2d3` = `0001` |
| Polarity | Not inverted: `JD1_RISE_STS1` (`0x1886` bit 0) set = plug in | No `cirrus,jd-invert` in DT; EX:2024-2027 | `0x1886` = `0029` plug in, `001a` plug out |
| Clamp | Mode 4, active while JD1 is low; override bit left at 1 | DT:258; EX:41, 2815-2840; override only cleared while measuring the microphone, EX:1720 and 1783 | `0x2c6` = `0014` |
| Debounce | `JD1_DB`, `0x1a06` bit 0, always on | EX:3216, 3222 | `0011` plug out, `0000` plug in |
| Interrupts | JD1 rise and JD1 fall | EX:3218-3219 | `JACKDET rise` and `JACKDET fall` count plug events |

Two differences from Motorola. Its driver turns the debounce off while a plug is in and on again
after removal (EX:2275, 2294); here it stays on. Its driver also debounces the clamp interrupt
(EX:2842); here that interrupt is not used. How long the hardware debounce takes is not in
these sources: the test measures the reaction time.

Cirrus's newer driver (`CirrusLogic/linux-drivers`, branch `v6.6-madera-peart`,
`sound/soc/codecs/madera-jack.c`) uses the same pin, polarity and clamp logic.

### Volume caps

Unchanged from river29. Every line of `river-madera.c` that names a cap or sets one is
identical, and so are the functions `river_cap_sx_volume()` and `river_amp_late_probe()`:

```sh
cd build/riverX09/linux
caps() { git show "$1:sound/soc/qcom/river-madera.c" | grep -E 'VOL_MAX|_PGA_MAX|_DIG_MAX|limit_volume|cap_sx|COMPONENTS|river-.*cap'; }
diff <(caps 8437cb0261ec) <(caps 0916466ead9f) && echo identical
```

Speaker 817 and 8, AIF1 inputs 32, earpiece 104, headphones 120, microphones 18 and 128.

## Build

`build/riverX09/build.sh` holds the full command: the options that give river29's configuration, plus
`-d CHARGER_QCOM_SMBCHG`, at low priority on half of the cores. The second commit was built on
top of the first build's object files.

| File under `build/riverX09/` | Bytes | SHA-256 |
| --- | --- | --- |
| `out/accept/ramboot-7.1.3-riverX09-g0916466ead9f.img`, test image, modules in memory | 32940032 | `dccfbb2fa884f34923463b2839a6c6910ec9eb4e634e553d43d0c4ddc3d3b337` |
| `out/accept/modules.sha256`, its 175 modules | | `4fc6a44e8989fe550db8c0f24537f1ca1feaf11e0203580d0604795b4c96b063` |
| `out/img/ramboot-7.1.3-riverX09-g0916466ead9f.img`, normal RAM image, needs installed modules | 28477440 | `338d4cb3cf10f2270aba0553bce29baea2cae899b5df7c7e65ab8a37f6b30f13` |
| `out/modules-7.1.3-riverX09-g0916466ead9f.tar` | 61409280 | `a987015fa9ad8f33cda193078dfbee3c213df7256e2ecbe670953d940cbb27d9` |
| `snd-soc-river-madera.ko` | | `83badb7f073606fa76aae144549e4c839db959666441e2decc50ab292a663078` |
| `irq-madera.ko` | | `f2e5ee4cf8aea6c0dc208a1c2cdb01d879876eb9120f4fdffc78b92efeefcf6e` |
| `out/build/.config` | | `371748f2f15ea9976a1c10fe02ca42263aee8454cbf03c71abe5bf9974637618` |
| `out/build/arch/arm64/boot/dts/qcom/sdm632-motorola-river.dtb` | | `631b0f8996d41932e9adf175f836f45ee778d3a1db196098aeca66407380992e` |

Compared with the recorded river29 build on 2026-12-18:

- Configuration: the release name, and `CHARGER_QCOM_SMBCHG` off, which also removes its helper
  `QCOM_PMIC_SEC_WRITE`. River29 has that PMI8950/8994 driver built in without a device node, so
  it does nothing there; test kernels carry no charger driver. `CHARGER_QCOM_SMB2` stays off.
- Device tree: byte-identical to river29's.
- Modules: the same 845 names. Code and data differ only in `snd-soc-river-madera.ko` and
  `irq-madera.ko`, so cameras, sensors and the rest are river29's.
- Command line: `panic=10` added, so a crash early in the boot restarts the phone after 10 s.
- Compiler warnings: none in the changed files.
- `build/riverX09/superseded-g30350a227e4f/` holds the first build's images. Do not boot them:
  they still contain the unused charger driver.

The test image is packed by `build/riverX09/pack-acceptance.sh` like riverX07's. It leaves out
the camera modules because of its size limit, and the two bit-banged sensor buses (`i2c-gpio`,
`spi-gpio`), so the sensors do not work in it. This test does not need them.

## Host tests, 2026-12-18

- `build/roadmap/plug-detect/test_plug.py`: 24 tests pass. They run the kernel's jack functions
  against a faked codec (start, plug changes, stop, a failure at each step, failed reads), the
  phone script under dash and BusyBox with faked phone commands, the watcher with faked devices,
  the analyser with made-up rounds, and the rule that offers the 20 cycles.
- `tests/madera-irq/test_pm.py`: passes. The suspend fix is identical to its patch.

Not tested: anything on the phone. `acceptance.sh` ran only against a simulated phone, with stand-ins for the phone checks, and the sitting
has not been rehearsed.

## Hands-free part

About 20 minutes. Phone on USB, 3.5 mm cable from the phone's jack to the PC's line-in. Start
from river29 or from Motorola's fastboot:

```sh
build/riverX09/acceptance.sh --check   # desktop only: checksums and tools
build/riverX09/acceptance.sh --stay    # leaves riverX09 running for the hands-on part
```

1. Three RAM boots through lk2nd, as for riverX07. `scripts/river-battery-check.sh write` runs
   before each boot and each sleep.
2. Jack at rest: one input device, the control reads 1, both interrupts registered, and the
   three codec registers read as under stock with a plug in.
3. Caps: the kernel refuses one step above each output cap, with nothing playing.
4. One 60 s suspend, then the jack check again.
5. Both hands-on rounds with nobody at the phone. Each must end with
   `VERDICT: no action seen (rehearsal, dry=1)` and no problems.

Step 2 already shows whether the polarity is right. If the control reads 0 with the cable in,
the hands-on part is not offered.

## Hands-on part

About 6 minutes, offered only after step 5 passed:

```sh
build/handson/pc/sitting-plug.py
```

The 20 cycles are offered only if the round after the sleep ended in `PASS` or `INCOMPLETE`.

| Round | What happens | Person |
| --- | --- | --- |
| After a sleep | The phone sleeps 40 s and wakes, then 2 plug cycles | 4 moves |
| 20 cycles | One buzz every 5 s: out, in, out, in | 40 moves, 3 min 20 s |

A quiet tone (997 Hz, -20 dBFS, sink at 80 %) plays into the cable during both rounds. The PC
records it: the tone is there only while the plug is in. This gives the plug's true position
without asking the phone. Nobody listens to the jack and the room stays silent.

## Pass and stop

Pass: in all 44 moves the switch and the control agree with the tone, each within 1 s; at most
10 jack interrupts per move on average; no new kernel warning; sound settings restored. Short
contact bounce inside a move is recorded, not failed. Moves a person missed give `INCOMPLETE`,
not a failure, if the phone was right.

Stop: a failed boot, the [battery rule](README.md), more than 100 jack interrupts in 5 s, a
control above its cap, or a kernel oops. The round then buzzes 3 times and puts the sound
settings back.

Limits of the test: it reads no GPIO and no pin controller file, runs no I2C scan, and writes no
codec register by hand. The only codec read is its own register list through `debugfs`.

## Expected, not faults

- A plug going in or out during sleep may wake the phone. The codec's interrupt line is already
  a wake source in river29, and Motorola's driver asks for it too (EX:3235, 3249). Not tested.
- The installed sound profile does not use the new control, so the sound output does not switch
  by itself. A draft that does is in `build/roadmap/plug-detect/`. It is not installed in this
  test and needs its own check.

## Way back

Nothing is flashed or installed, so any reboot returns to river29. The hands-free script does
this after a stop if it can reach the phone. A kernel crash reboots by itself after up to 2 minutes (corrected 2026-12-19: the installed system sets `kernel.panic` to 120 s). A silent hang
needs Power held 10-15 s.

The way back handles a restart that stops in Motorola's fastboot (2026-12-19): one
`fastboot reboot`, then it waits again. Tested against a simulated phone only.

## Approval

The RAM boots, the rehearsal and the sitting are covered by the
[standing authorization](README.md). Installing this kernel, or moving the change into a daily
kernel, needs Alexander's explicit yes and its own record.

## Outcome

2026-12-19, hands-free part, cable in the jack. `acceptance.sh` ended in `RESULT: FAIL`, for one
check that cannot be used as written. Three RAM boots, the caps, the 60 s suspend, both rehearsals
(`no action seen`, no problems) and the way back passed.

| Plug detection with the cable in | Result |
| --- | --- |
| Kernel log at boot | `headphone jack: plug in (0x29)`, stock's value for a plug in: **pin and polarity are right** |
| Control and input switch | 1, also after the sleep |
| Interrupts | both registered, fired once; none without a plug move in 5 min, with a tone playing |
| Clamp `0x2c6`, enable `0x2d3` | as stock |
| `0x1886` through `debugfs`, later | printed `0000`: **failed, twice** |

The last line does not prove a fault: the check printed `0000` also when the register was missing from the file
or not readable. Which of the two it was is not recorded. The check now tells them apart and has
not been run again.

Open: the plug moves by hand. With the tone playing the codec is awake; add one move with nothing
playing, which is the normal case of a phone in a pocket.
