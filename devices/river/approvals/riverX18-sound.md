# riverX18 from RAM: the speaker firmware compared by ear, and a louder microphone

The session of [riverX17-sound.md](riverX17-sound.md), unchanged in what it plays, asks, limits and stops, on [riverX18](riverX18.md). There the first session stopped at its first tone,
because the microphones had no supply. New: before the session every microphone must hear a short tone, as in riverX18's own record.

**Nothing is installed.** One start from RAM, one session at the usual volume limit (8.5 dB), then back to riverX15. It is not a step towards more volume.

| File under `build/riverX18-sound/` | SHA-256 |
| --- | --- |
| `out/accept/ramboot-7.1.3-riverX18.img`, the test image | `f32307185f22f59bc6b01f7b6b6dd715ced151b0a39c5d884bf39b6bcffee3b2` |
| `SHA256SUMS`, the image, the kernel files, the firmware, the scripts and the reused ones | `7abb78a5738d6454fdb666cb4ef48f1273a6a93b053d667d4a469b958674f4b4` |

Commands: `build/riverX18-sound/run.sh check`, `session`, `home`. Nothing contacts the phone before the click on Start.

Approval: approved by Alexander on 2026-12-26: one start of riverX18 from RAM for this session with sound, volume limit unchanged at 8.5 dB, microphone raised by 12 dB only during the test.

## Outcome

2026-12-26: **the whole session ran, with one listener.** Everything was put back and riverX15 came back.

| Step | Result |
| --- | --- |
| Tones past the firmware and through it | Clean both ways at 8.5 dB: distortion at most -33 dB at 997 Hz and -24 dB at 600 Hz. The firmware changes the level by -0.2 dB |
| Level against the file | 600 Hz at -3 dBFS comes out 1.0 dB too strong both ways; seen before, not explained |
| Clicks at start and stop | Not shown to be free of them: up to -19 dB against the quietest tone past the firmware, -8 dB through it. A noise in the room can look the same |
| Coil temperature | The firmware takes it from the coil's resistance and our calibration: 2 % less resistance raised it by 6.0 C, 5.4 C expected from copper |
| Listening, 4 pairs, order hidden | Firmware better in 2, no difference in 2. No rattle or buzz either way |
| Microphone at 44 instead of 32 | The room rose by 12 dB, a spoken sentence by 9.6 dB (-46 to -37 dBFS), nothing clipped. The louder recording is better to understand, but **both are too quiet** |

**Not shown:** that the firmware protects the speaker at a higher volume. The limit stays at 8.5 dB.

Open: recordings need roughly 15 to 20 dB more than the setting 44 gives. The voice stands 23 to 26 dB above the room's noise, so this gain can come from software; the noise rises with it.
