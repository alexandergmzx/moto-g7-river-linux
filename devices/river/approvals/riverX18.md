# riverX18 from RAM: one kernel with sound in calls and the speaker firmware

riverX18 is [riverX15](riverX15-daily.md) plus the changes of [riverX16](riverX16.md) (sound in calls) and of [riverX17b](riverX17-sound.md) (the speaker amplifier's
protection firmware, behind the module option `amp_fw`, off unless a test asks for it). It replaces both test kernels.

**Why:** every image started from RAM so far lacked the driver `arizona-micsupp`, the microphones' supply. The codec then got a dummy supply ("supply MICVDD not found") and all
microphones recorded only their own noise. Found on 2026-12-26: riverX17b's first audible tone was recorded as silence. Shown on riverX15 the same day: with the driver
unloaded the same silence, with it loaded again the tones were back. riverX16's passes with a call path say nothing about its microphone. riverX15 as installed always had the driver.

## What it changes on the phone

**Nothing is installed, flashed or erased.** The image carries its own 184 modules in memory, now with the microphones' supply; the next restart starts riverX15 from the disk as before.
Test files are in `/tmp`, which is memory. The system writes its usual files to the disk: its journal, the clock, and the sound card's levels at shutdown.

| File under `build/riverX18/` | SHA-256 |
| --- | --- |
| `out/accept/ramboot-7.1.3-riverX18.img`, the test image | `f32307185f22f59bc6b01f7b6b6dd715ced151b0a39c5d884bf39b6bcffee3b2` |
| `SHA256SUMS`, the image, the kernel files, the scripts and the reused ones | `a91310bafaa0c33bd0868adfdadfb72b38fa119fea1c08e4b494b16e33e6af9c` |
| `riverX18.patch`, all changes against riverX15's source | `55bca568e4c1cb2b6103f2816523e4d1c5b4fdfe232519ef18bec4028f356182` |

After an edit of a script: `sums.sh`, then the new sum of the list goes in here. The image keeps its sum.

## Commands

| Command | What |
| --- | --- |
| `build/riverX18/run.sh check` | PC only: what is still missing |
| `build/riverX18/run.sh run` | Part A, hands-free, about 7 minutes |
| `build/riverX18/run.sh stay` | Part B: the same tests, then the quiet call profile; riverX18 stays until the next restart. Needs the SIM |
| `build/riverX18/run.sh home` | Only the way back, from any state. Needs no approval |

The conditions, tests, limits and the way back are those of [riverX16's record](riverX16.md), with these additions:

- **The microphones must hear.** Before anything else a 997 Hz tone of 1.5 s plays twice from the loudspeaker at the daily ceilings. The bottom, top and back microphone must each record it at
  -65 dBFS or louder and 30 dB above silence. On riverX15: -9, -42 and -28 dBFS; without the supply -94 dBFS or less. A microphone that does not hear ends the run.
- **`stay` asks the modem.** It must see the SIM on riverX18, otherwise the phone goes home before anybody leaves.
- The speaker firmware stays off here. The ceilings are riverX15's.

Automatic charging must be off first: `build/riverX15-charging/charging.sh off`. riverX18 from RAM does not charge.

## Second start, 2026-12-26: passed

Every check: microphone supply from the start, all three microphones hear (-9, -41 and -28 dBFS), 184 modules, ceilings, the voice path opened and closed 11 times without a call, music before and after it, no new kernel
warning, and the way back to riverX15. **A real call has not been made.**

## First start, 2026-12-26: not passed

The kernel did its part: microphone supply present, all three microphones hear, 184 modules, ceilings, call path. The run failed because the kit's own microphone check stopped PulseAudio,
which was then missing for the simulated call. The check now leaves PulseAudio running. That changed `phone/mic-supply.sh`, `run.sh` and `sums.sh`, so the sum of the list above is new.
Image, kernel and modules are unchanged.

Approval: approved by Alexander on 2026-12-26 ("start the x18 tests"): starts of riverX18 from RAM for its trial, the repeat with the corrected check included.

Approval part B: approved by Alexander on 2026-12-26 ("start the x18 tests", asked together with the outdoor run with calls): riverX18 stays on the phone for the outdoor run.
