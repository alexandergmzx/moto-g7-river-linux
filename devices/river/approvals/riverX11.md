# River X11: louder speaker

Built on 2026-12-18. Release `7.1.3-riverX11-g25a044c89629`. Not booted yet: results are
pending. It is the daily river29 kernel plus one load-time option, off by default.

## Question

The kernel caps the loudspeaker's analog gain at 8.5 dB. Stock Android uses 17.5 dB. How much of
those 9 dB can this phone's speaker take cleanly, without Cirrus's protection firmware?

## What stock uses

| Value | Where it comes from |
| --- | --- |
| Gain 17 for the speaker | `SPK AMP PCM Gain` = 17 in the path `speaker`, line 711 of `/etc/mixer_paths.xml` (SHA-256 `12a16288…ddef0`) in the stock vendor partition backed up on 2026-12-11. Line 714 of `mixer_paths_madera_epout.xml` says the same |
| 17 = 17.5 dB | Register `0x6c04` bits 9:5, 0.5 dB plus 1 dB per step (`cs35l41.c`, `amp_gain_tlv`) |
| It was really used | `0x6c04` = `0x233` (17) in all 32 playback starts of the [Android traces](../../../docs/research/android-ground-truth-2026-12-11.md), `0x93` (4) at rest. The same at middle and at maximum volume |
| Digital gain -0.125 dB | `0x6000` = `0xbff8`, reached in 1 dB steps at the start of a ringtone |
| Protection firmware | On (`0x4c00` = `0x32`). It never limited anything in any recorded step |

So the limit here is **17 (17.5 dB)**. The number 18 in older notes comes from the LineageOS tree.
On this scale 18 would be 18.5 dB, above stock, and it is refused.

Two differences from stock: Linux has no protection firmware, and it filters the signal below
about 400 Hz before the amplifier, which stock does not. The filter spares the cone; nothing here
replaces the firmware's watch over the coil's temperature.

## Source

Branch `river-testX11`, worktree `build/riverX11/linux`, one commit on river29's source
`8437cb0261ec`: `25a044c89629`, only `sound/soc/qcom/river-madera.c`, +78, -8 lines.

| Parameter of `snd_soc_river_madera` | Values | Default |
| --- | --- | --- |
| `spk_ana_cap` | 8 to 17, 1 dB per step | 8 |
| `spk_unprotected` | 0, 1 | 0 |

- A cap above 8 without `spk_unprotected=1` in the same load: the module does not load.
- Below 8, above 17 or not a number: refused in any case.
- Both are fixed once loaded and nothing stores them. The next load or boot starts at 8.
- A raised cap leaves a warning in the kernel log and taints the kernel.
- A raised cap carries its own number in the card's component string. The installed sound
  profile looks for `river-spkcap:817:8`, so the desktop then offers no speaker at all.

### The other caps

Unchanged: speaker digital 817, AIF1 inputs 32, headphones 120, earpiece 104 and 32, microphones
18 and 128. The function that sets the headphone, microphone and earpiece caps is the same text:

```sh
cd build/riverX11/linux
git diff 8437cb0261ec river-testX11 -- sound/soc/qcom/river-madera.c
limits() { git show "$1:sound/soc/qcom/river-madera.c" | sed -n '/^static int river_card_late_probe/,/^}/p'; }
diff <(limits 8437cb0261ec) <(limits river-testX11) && echo identical
```

## Build

`build/riverX11/build.sh` holds the full command, at low priority on half of the cores: the
options that give river29's configuration, plus `-d CHARGER_QCOM_SMBCHG`. No compiler warning.

Compared with the recorded river29 build:

- Configuration, three differences: the release name; `CHARGER_QCOM_SMBCHG` off, because test
  kernels carry no charger driver (it is the PMI8950/8994 driver and River has no node for it);
  `QCOM_PMIC_SEC_WRITE` gone, a helper that only that driver selects.
- Device tree: byte-identical.
- Modules: the same 845 names. Code and data differ only in `snd-soc-river-madera.ko`.

| File under `build/riverX11/` | Bytes | SHA-256 |
| --- | --- | --- |
| `out/accept/ramboot-7.1.3-riverX11-g25a044c89629.img`, test image, modules in memory | 32942080 | `112400f3549fa0fa1271d16d85ace5749d4851e77d79d6c37a5e68144aac21be` |
| `out/accept/modules.sha256`, its 176 modules | | `d4cc6c5a141370b5d15bcf3be411e1befa7ae366d2c2981737e98b29121a4de4` |
| `out/img/ramboot-7.1.3-riverX11-g25a044c89629.img`, needs installed modules, not used here | 28477440 | `326e0da72a2692e93f22557b9b7796922fe226531c73b043aec93d8b7624765e` |
| `out/modules-7.1.3-riverX11-g25a044c89629.tar` | 61409280 | `2b119e640860cfe238230140dee640fb0917fc425bc3222620bed855f4b90047` |
| `snd-soc-river-madera.ko` | | `40aaa587f2bb20ad863b2b0325a580f3515562bf50ab8c008e41cef84ba2ec21` |
| `out/build/.config` | | `4394cb4bfec3a263e2e6e341fa0bb5ada6ed643d1675b9e3d86db7290a15d302` |
| `out/build/arch/arm64/boot/dts/qcom/sdm632-motorola-river.dtb` | | `631b0f8996d41932e9adf175f836f45ee778d3a1db196098aeca66407380992e` |
| `run-speaker.sh` | | `5a642165630a56ab4d4c2b3dcb33525cfdd21da3b664b599210450077b8cebca` |

| File under `tests/river-speaker/` | SHA-256 |
| --- | --- |
| `river_speaker_phone.py`, on the phone | `ebac6012a6a1ee17a171e17bcabeeb774918ae94ca763e276a0d3d0c69b9856b` |
| `sitting_speaker.py`, on the PC | `c6b091293281cafeb68ac7b6c788c02bd548ff8bdec6393e1b2dffcaa3a7d8a5` |
| `remote_speaker.py`, on the PC, the steps without a person | `f41d8610adc643108fc0fb34875bbc971062a73af8422bd6c23bf6930d0a2210` |
| `analyse_speaker.py`, sounds and analysis | `8f06242f34fd5d0e67c9a6179c5d55021cd613799866d019ee5cb7b32443cffe` |

`run-speaker.sh` refuses to start if the image or one of these files differs. The fourth
file was added on 2026-12-20.

## Hands-free part, 2 x 8 minutes

Phone on USB, lying still, screen up.

```sh
build/riverX11/run-speaker.sh --desktop   # checksums and tools only
build/riverX11/run-speaker.sh gates       # silent
build/riverX11/run-speaker.sh rehearse    # AUDIBLE, at today's level
```

1. `gates` plays nothing. It tries five forbidden loads, which must all be refused. Then it
   reloads the card with 8, 17 and 8 and checks the limits of all 24 volume controls each time.
   At 17 nothing is connected to the speaker.
2. `rehearse` plays the sitting's sounds three times at 8.5 dB and judges them. It shows that the
   route, the recording and the analysis work, and gives this phone's own distortion at 600 Hz,
   which has never been measured.

Both must pass before the sitting. The sitting depends on unloading and reloading the sound card,
which has **never been done on River**. If `gates` fails there, this plan needs another way to
change the cap. If `rehearse` stops at a limit at today's level, the limit is wrong for this
phone: correct it here before the sitting, not during it.

## Sitting, at most 15 minutes after 4 minutes of boot

```sh
build/riverX11/run-speaker.sh sit
```

**Stop now** at the first rattle, buzz, scratching or warmth, or if it is too loud: press Ctrl-C.
The sound ends and nothing louder plays.

- Before Ready: Sit at the PC's keyboard, next to the phone.
- Before Ready: Make the room quiet.
- Before Ready: Take loose things off the desk. They can rattle.
- Before Ready: Lay the phone on the desk, screen up.
- Before Ready: Leave the cable in.
- Before Ready: Touch the phone, front and back. Remember how warm it feels.

The screen shows this list after the boot and then gives one action at a time. Start by typing
`ready`.

| Step | 8 | 10 | 12 | 13 | 14 | 15 | 16 | 17 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Gain, dB | 8.5 | 10.5 | 12.5 | 13.5 | 14.5 | 15.5 | 16.5 | 17.5 |

Each step, for the person:

1. Type the step's number. Anything else ends the test.
2. Hands off the phone. Wait up to half a minute. Listen to 7 short beeps.
3. "Were the beeps clean?" Type `y` or `n`.
4. Hands off the phone. Listen to 4 s of noise.
5. "Was the noise clean?" Type `y` or `n`.
6. Touch the phone where the sound comes out.
7. Count to 3.
8. Take the hand away.
9. "Is it as cool as before the test?" Type `y` or `n`.

`y` means all is fine. Any other answer ends the test. Answer within a minute: a typed number is
good for 3 minutes. At the end, leave the cable in until the screen says "river29 is back".

Each step, behind the screen:

- The card is loaded with exactly that cap, so nothing can play louder than the step.
- The beeps are seven tones of 0.4 s, quiet ones first: 997 Hz at -15, -9, -6 and -3 dBFS, 600 Hz
  at -9, -6 and -3 dBFS. The top and back microphones record them and the PC judges.
- The noise plays only after a yes to the beeps: pink, 4 s, -15 dBFS RMS, peaks at -3 dBFS.

The speaker rests 6 s after the tones and 20 s after the noise. No step or repeat starts later
than 13 minutes after the first. A recording that cannot be judged allows one repeat of the same step, with
a new typed yes.

Result: the last step that was clean for the microphones and for the person, which is one step
below the one that failed. The person says at the end whether to take it further.

## Steps without a person (added 2026-12-20)

```sh
build/riverX11/run-speaker.sh remote    # AUDIBLE
```

Alexander agreed on 2026-12-20, before the run, to 10.5 and 12.5 dB with nobody at the phone: the
microphones judge the sound, the temperature sensors take the place of the hand. Only these two steps; higher
ones stay in the sitting. The phone lies screen down, which the limits were not written for.

- `gates` and `rehearse` must have passed before. One audible run, no second try.
- Steps 8, 10, 12 with the sitting's tones and noise, the same limits for the microphones. A recording
  that cannot be judged ends the test.
- The start waits for a steady temperature. After each sound: 60 s of pause with a reading every 10 s. Any
  board sensor or the battery more than 2 °C above the start ends the test; so does a missing sensor.
- What this cannot see: the sensors sit on the board, not on the speaker's coil. Short sounds, the
  pauses and the limit of 12.5 dB are the protection against heat there.
- A clean result says that short sounds are clean for the microphones. It does not raise the daily cap.

## Limits and stop rules

**Above 8.5 dB nothing plays without the person, except the two steps above.** The phone script itself refuses to load or play
a higher cap without a confirmation for that same cap. The confirmation lasts 180 s and covers one
tone file and one noise file. Files louder than -3 dBFS or longer than 7 s are refused.

Any of these ends the test at once, with the speaker path off and the card back at cap 8:

- The person answers anything but yes to a question, or presses Ctrl-C. The screen then says
  "STOP NOW. The test is over." and, once the phone confirms it, "The speaker is off."
- Harmonics 2 to 5 above -30 dB (3.2 %) at 997 Hz or -20 dB (10 %) at 600 Hz. For comparison, the
  [self-test of 2026-12-12](../logs/2026-12-12-river26-spk-selftest.txt) measured -36.7 dB for the
  loudest tone judged clean by ear.
- Harmonics above 1 % that rise by more than 6 dB in one step, or 10 dB against step 8.
- Everything else between 4 and 12 kHz, where rattle and buzz show, more than 10 dB above step 8.
- A tone more than 1 dB off the level its file asks for (compression), or noise that fades by more
  than 1 dB in 4 s.
- Any interrupt of the amplifier (short, over temperature, boost voltage), any kernel error of
  the sound path, a board temperature 5 °C above the start.
- V_est below 3.75 V or battery above 42 °C. The [battery rule](README.md) applies before the
  boot: 3.80 V and USB.

Only the top microphone judges. The back one is next to the speaker and overloads.

Not touched: GPIO and pin states, I2C, regmap dumps, charger, partitions. Nothing is installed or
flashed. PulseAudio is held off by a mount in memory and the phone is kept from sleeping; the reboot
ends both.

## Host tests, 2026-12-18 and 2026-12-19

- `tests/river-speaker/test_driver.py`, 7 of 7: the real cap code of both kernels against a
  stand-in mixer. With the defaults every limit, the component string and the log line equal
  river29's. Each step from 9 to 17 is refused without the switch. At 17 only the analog cap moves.
- `tests/river-speaker/test_speaker.py`, 40 of 40: the phone script, the sitting and the analyser
  against a simulated phone, speaker and room. Synthetic rattle, clipping, compression, fading, a
  loud room, a moved phone and a wrong gain are each recognised. Every stop leaves the speaker off.
- `build/riverX11/test/test_run_speaker.py`, 17 of 17: the real `run-speaker.sh` in every mode
  against a fake phone, without a network. The sitting ran on a terminal of its own, all eight
  steps. Covered: the way back from each state, an image that does not start or starts late, a
  lost phone, a closed terminal, Ctrl-C while river29 reboots, during a sound and again on the way
  back. Only the image's checksum and the waiting times differ from the real script.
- `run-speaker.sh --desktop` on the real files: passed. It does not contact the phone.

Not tested: everything that needs the phone, including the boot of this image. The distortion
limits were tried on synthetic recordings only.

## What the sitting does not show

It plays short sounds. Without protection firmware a coil can overheat during long loud music even
if every short sound was clean, and the board's temperature sensors do not see the coil. Before a
higher cap goes into a daily kernel it needs its own record with longer music, the person present.
Until then the daily cap stays at 8.5 dB.

## Way back

Every mode ends with a reboot to river29. Ctrl-C or a closed terminal does not interrupt it. If the
PC or the cable fails, a sound ends by itself within 6 s, the script on the phone turns the speaker
path off, and the phone reboots 25 minutes after the test began. A kernel crash reboots by itself after up to 2 minutes (corrected 2026-12-19: the installed system sets `kernel.panic` to 120 s).
A silent hang needs Power held 10-15 s.

The way back handles a restart that stops in Motorola's fastboot (2026-12-19): one
`fastboot reboot`, then it waits again. Tested against a simulated phone only. A reboot by the
25-minute timer can stop there too. If nothing on the PC is running then, use
`build/riverX11/run-speaker.sh back`.

## Approval

RAM boots, module reloads, the silent part and sounds at today's cap are covered by the
[standing authorization](README.md). Sounds above 8.5 dB run in the sitting, each step on the
typed yes of the person at the phone, or as the two agreed steps without a person. Keeping a higher cap needs a separate yes.

## Outcome

**2026-12-20, `gates`: passed.** All five forbidden loads were refused. The card reloaded cleanly with 8, 17 and 8,
every other cap as written, so unloading and reloading the sound card works on River.

**2026-12-20, `rehearse`: stopped at today's level, so nothing louder was played.** The phone lay screen down; the
record asks for screen up. One set of tones at 8.5 dB, then the stop: 997 Hz at -3 dBFS came out 1.5 dB weaker than
its file asks for (limit 1 dB). What the recording shows:

| | Seen | Reading |
| --- | --- | --- |
| 997 Hz, -15 to -3 dBFS | 1.5 dB short at the top microphone, 1.7 dB at the back one | not one microphone's fault |
| 600 Hz, -9 to -3 dBFS | 0.9 dB too strong at the top, 0.3 dB too weak at the back | not plain compression |
| Level within each 0.4 s tone | steady within 0.15 dB | no sign of heating |
| Distortion | -38 dB at 997 Hz, -24 dB at 600 Hz | inside the limits (-30 and -20 dB) |
| Amplifier interrupts | none | |

On 2026-12-12 the same 997 Hz tones at the same gain were linear (17.2 dB for 17 dB) at the top
microphone. The position on the desk is the likely difference; that is not proven. The limit stays as it is.
The steps without a person did not run. Next: `rehearse` again with the phone screen up, as written, before
any louder step.
