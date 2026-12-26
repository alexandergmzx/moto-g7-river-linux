# riverX17b from RAM: sound through the protection firmware, compared by ear, and a louder microphone

[riverX17](riverX17.md) showed in silence that the loudspeaker's protection firmware loads and answers. This record asks for **one start from RAM and one session
with sound at today's volume limit** (8.5 dB), then back to riverX15. It is not a step towards more volume: that needs a record and a kernel of its own.

## What it changes on the phone

**Nothing is installed, flashed or erased.** The image carries its own 183 modules in memory; the next restart starts riverX15 from the disk as before.
The session's files and recordings are in `/tmp`, which is memory. The system writes its usual files to the disk: its journal, the clock, and the sound card's levels at shutdown.
The session puts levels and routes back before that. Exception: if the phone stops answering, muted levels may be saved. Choosing the speaker in the sound settings sets them again.

The two firmware files are riverX17's, from this phone's own backup. They go to the phone's memory only: not in the image, not in Git, not to be passed on.
**The recordings hold voices.** They stay in the session's folder under `build/`, which Git ignores.

| File under `build/riverX17-sound/` | SHA-256 |
| --- | --- |
| `out/accept/ramboot-7.1.3-riverX17b.img`, the test image | `d2bc0a94be3a236f83885f5b652e56f33af03138ceff926d8831927d577ae2c4` |
| `SHA256SUMS`, the image, the kernel files, the firmware, the scripts and the reused ones | `1da6d090fd61daab5c51f18ff5eafe1430da23912560aa9f9f7261a3a9af8e36` |
| `riverX17b.patch`, all changes against riverX15's source | `8ad84f3d72f7b8da8ff8bc112d9fef9e7b3d6aa3421228c6b8fea5155d55c942` |
| `firmware/cs35l41-dsp1-spk-prot.wmfw` | `901b340fbfdc141d45a3ffc05689961299c4baf539ba6cfa4c1233e10aeeefe8` |
| `firmware/cs35l41-dsp1-spk-prot.bin` | `c2042a4bea4bfdfa2937c01713502a9414025d4289886848989bf86b6e8631e5` |

After an edit of a script: `sums.sh`, then the new sum of the list goes in here. The image keeps its sum. riverX17 and its record are unchanged.

## What is different in the kernel

Against riverX17, only `cs35l41.c`: the two corrections its review asked for before any audible test. Configuration (but for the name), device tree, module names and
command line are the same.

- **The amplifier's driver removed during playback:** first muted, then switched off, and only then the firmware stops. The mute is never lifted while the amplifier is, or may be, on.
- **A mute that fails** when the source changes, at a stop or at the end: the amplifier is switched off instead, and the log says what really happened.
- **Known and left as it is:** if the mute and the write that switches the amplifier off both fail, the driver does not try the second write again. The log then says "NOT shown to be off", and the session ends.
  A retry belongs in the next kernel.
- **The ceilings are riverX15's: analog 8 (8.5 dB), digital 817, all others the same, the microphones' too.** No option raises them.

## Commands

| Command | What |
| --- | --- |
| `build/riverX17-sound/run.sh check` | PC only: what is still missing |
| `build/riverX17-sound/run.sh session` | A window with a Start button, then about 20 minutes (an estimate) |
| `build/riverX17-sound/run.sh home` | Only the way back, from any state. Needs no approval |

`session` refuses without contacting the phone unless this record stands in `devices/river/approvals/riverX17-sound.md`, is approved and names both sums, every sum is right, a
root filesystem backup at most 3 days old passes its check, and a window can open. **Nothing contacts the phone before the click on Start.** After it, the session refuses with nothing changed
unless riverX15 runs, no other test uses the phone, the battery check for writes passes, no charger module is loaded, and charge enable (`0x1042`) reads 00.

**Automatic charging must be off first,** if it is installed: `build/riverX15-charging/charging.sh off`. The session does not switch charging. It stays off afterwards until
`sudo river-charging on` on the phone.

**Before Start:** the phone on the desk, **screen up**, nothing on it, cable in, no headphones, a quiet room. With the screen down the 997 Hz tone came out 1.5 dB short in riverX11's rehearsal.

## What is tested

First the start's checks as for riverX17: release, modules, no charger driver, charge enable 00, services, sound card, ceilings, option off, kernel log.

**Part A, about 5 minutes, nobody touches the phone, and the room stays quiet.** The firmware and this speaker's calibration go in as in the silent test. "Today's way" is this same kernel with the sound led past the firmware, as on riverX15.

| | What | What a PASS proves |
| --- | --- | --- |
| A1, A2 | riverX11's seven tones, by today's way and through the firmware, recorded by the top microphone | clean tones at 8.5 dB for this microphone; A2 also that the sound comes through the running firmware |
| A3 | the difference in level | how much louder or quieter the firmware makes the same file. More than 6 dB louder ends the session |
| A4 | the loudest 5 ms around start and stop | no click. A noise in the room can look the same; a room too loud to see a click counts as not shown |
| A5 | the temperature the firmware reports before and during 4 s of noise | that it follows the sound: at least 0.5 °C of change. A step from 23.0 °C is the start value being replaced, not heating. The cone movement is only written down |
| A6 | the same noise with `CAL_R` 2 % lower, then with the true value again | that the reported temperature comes from the coil's resistance and our calibration |

**A6 in numbers.** Copper's resistance rises by 0.393 % per °C (at 20 °C). The firmware compares the measured resistance with `CAL_R`, so with 9730 (`0x2602`) in place of 9929 (`0x26c9`), and the checksum to match,
the same coil should seem **about 5.4 °C hotter** (at 30 °C). Compared are the last 2 s of the noise in all three runs: the firmware needs a signal to measure, and in silence its value may stand still. The shift in the silence is written down beside it. Half to one and a half times that counts as shown. Hotter is the safe side: the firmware would limit earlier, not later.
That it calculates this way is assumed. No reaction means "not shown", not a fault of the phone.

**Part B, about 5 minutes, with the person.** One chime and one buzz call them. After setting a comfortable volume (6 dB quieter per click, never louder than the start), four pairs: a voice and music, twice each, by both ways
in an order drawn at random and shown nowhere before the end. After each pair: which is better, or no difference (B1); any rattle, buzz or crackle (B2)? The louder way is made quieter by A's
measured difference, because the louder one tends to win. **If the difference could not be measured, or the firmware is more than 12 dB quieter, part B is left out as "not shown".** B1 needs at least three answered pairs.
B2 says NO only if the firmware rattled in more pairs than today's way; dropouts of the player are counted for both ways and written beside it. The voice is five short announcements from the PC's alsa-utils (GPL-2), the music is generated.

**Part C, about 2 minutes, with the person.** The bottom microphone with `IN1L Volume` 12 and `SLIMTX1/2 Input 1 Volume` 32 (as today), then 44 (+12 dB): a quiet room, the same sentence at arm's length, then a loud one
close by at 44. The control is set once the recording is open, read again during it, and goes back to 32 after each recording.
C1: does 44 give 12 dB more, judged by the quiet room? C2: are samples cut off at 44 (not compared with 32)? C3: which recording is better to understand, played back by the phone, past the firmware? The untouched WAV files are kept.

Every step waits for a click and has "Skip this" and "Something is wrong". **If nobody comes for part B within 10 minutes** (5 at a later question), A's results are kept and the phone goes home.

PulseAudio is held off in memory until the restart: other programs have no sound during the session.
The last page shows three plain lines: sound, listening, microphone. If the session went through but a check beside it failed, the page says "Finished" and names that check; the terminal still gets result 1.
`summary.txt` in the session's folder has one line per result: PASS, NO, NOT SHOWN or SKIPPED, and what it proves. `session.json` has all numbers.

## Limits and stop rules

- **Levels:** analog 8 and digital 817, set and read back by the phone's script, behind the 400 Hz filter of today's sound profile. Tones and noise are riverX11's files: peaks at -3 dBFS, noise at -15 dBFS on average;
  voice and music are at -20. The phone refuses a louder file, one longer than 20 s, and more than **240 s of sound in the whole session**.
- **It stops,** speaker off, then home:
  - **the firmware makes a tone, or the noise, more than 6 dB louder than today's way** (seen after each recording); or no tone at all in the recording;
  - any sound, I2C or amplifier error in the kernel log; a start or stop that is not as the silent test found it; a wrong firmware state; a heartbeat that stands still; a level that changed;
  - a board sensor 5 °C above the start, a coil above 80 °C by the firmware, or a coil temperature that cannot be read three times in a row;
  - the battery below 3.75 V estimated or above 42 °C (looked at before each sound);
  - "Something is wrong", a closed window, Ctrl+C, a lost link.
- The phone looks at the kernel log, the levels and the sensors about every 0.35 s plus the time to read them, and every 2 s while the person compares, the same for both ways.
- **Distortion above riverX11's limits** (3.2 % at 997 Hz, 10 % at 600 Hz, or 10 dB more than today's way, rattle included): the same recording once more, at the same volume, because a door or a cup can look the same.
  It stops if the same tone is over the limit again, or if the second recording cannot clear it.
- **It does not stop** if a tone's level does not follow the file by more than 1 dB, or if the noise fades: both are written down. riverX11 stopped there because it was about to go louder; this session is not.
- A recording that cannot be judged is repeated once, then counts as not shown.
- Never a restart while an armed charger module is loaded. No other phone run beside it: it takes the lock of the charging kits.
- The session ends after 40 minutes at the latest.

## Way back

- **Always, also after a failure, a lost link, a closed window or Ctrl+C,** the script switches the speaker's path off, takes the firmware out, puts levels and routes back, goes home and proves it. A phone that stops in
  fastboot gets one `fastboot reboot`, and a second one only if it stops there again.
- **A kernel crash** restarts the phone by itself into riverX15; the script notices and saves the kernel's last lines.
- **If the PC or the cable goes away once the phone's own timer is set,** a sound ends by itself within 20 s, and the phone restarts by itself 65 minutes after the timer was set. It may then wait in fastboot for `run.sh home`.
- **Before that timer is set, nothing restarts the phone by itself.** The script sets it about 20 s after riverX17b first answers. If the PC dies earlier, or riverX17b starts without a working USB network, it needs `run.sh home`, or
  hands on the Power key.
- **Result 4** means the way home is not proven: pull the cable if in doubt, then `run.sh home`. If nothing answers: hold Power 10-15 s until the screen goes dark, then press it. Never both volume keys.

## What this does not show

- **That the speaker is protected at a higher volume.** Even if everything passes: at 8.5 dB the firmware has no reason to limit anything, so its limits stay untested. **The ceilings must not go up on this record.**
- Whether the reported temperature is right in degrees. A6 shows only that it follows the calibration.
- That today's way on riverX15 sounds the same as here: it is the same path and level, but another kernel.
- Whether a crash of the firmware is caught on the phone, and the two corrections in the kernel: tried on the PC only.
- What other ears, other music or longer playing would show: four pairs are few, and all four the same way happens by chance in 1 of 8 sessions.
- The microphone at 44 in calls, in other programs, or with the phone's own speaker playing. Nothing about it is changed for daily use.
- Sleep, notifications and hours of playback with the firmware.

## Host tests, 2026-12-26

`tests/river-x17-sound/run.sh`, in a namespace without network, USB devices or sound, in about three minutes, in two waves. **None of this has run on the phone.**

| Suite | Checks | What |
| --- | --- | --- |
| `driver` | 26 tests | riverX17's 16 again on the new code, and the two corrections; riverX17's own code fails the new ones, as it must |
| `phone` | 16 tests | the phone's script on a made-up sound card with a coil of copper: both ways, calibration, microphone; single faults, each ends silent, also while a sound plays; a stop that overtakes the sound |
| `measure` | 16 tests | made-up recordings with known level, distortion, click, temperature and clipping; a firmware that is 15 dB louder; a knock in the room |
| `shell`, `gates` | 65 | the commands as the phone's shell gets them; missing or wrong record, sums, backup; phone busy or low; nothing sent before Start |
| `whole`, `flows`, `flows2` | 98 | a whole session and 16 others: nobody comes, parts skipped or repeated, "Something is wrong", also during a copy, window closed. The hidden order shows nowhere |
| `faults`, `faults2` | 144 | 36 disturbances: distortion once and twice, a knock, a louder firmware, silence, a loud room, no usable recording, amplifier fault, low battery, crash, a short break of the link, no reaction to the calibration |
| `runs`, `homes`, `signals` | 268 | the way there and back as for riverX17, Ctrl+C, TERM and a closed terminal at seven moments; the script killed, then `home` |

riverX11's real recording at 8.5 dB, judged again by the new measurement: clean, with the known note that 997 Hz is 1.5 dB short.

## Approval

Approval: approved by Alexander on 2026-12-26: one start of the corrected riverX17 (riverX17b) from memory for this session with sound, volume limit unchanged at 8.5 dB, microphone raised by 12 dB only during the test.

## Outcome

2026-12-26: **stopped at its first tone, as it should.** The microphone recorded silence, so nothing could be judged. The image lacked the microphones' supply driver (`arizona-micsupp`), as every image started from RAM until then.
Speaker path, firmware, levels and routes were put back, and riverX15 came back. The session was repeated on [riverX18](riverX18-sound.md#outcome). No further start of riverX17b is needed.
