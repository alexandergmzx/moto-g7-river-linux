# River next session (2026-12-13)

Short list for the next time Alexander is at the desk or answering in chat; the plan behind it
is the [feature roadmap](../../docs/feature-roadmap.md), the full list the [worklist](worklist.md).
Replace this file's contents each time.

## FM follow-up

The [X04 sleep checks](logs/2026-12-13-riverX04-suspend.txt) passed with and without the FM module loaded. [Reply recovery passed](logs/2026-12-13-riverX03-desk.txt) with corrected fault control. Codec IRQ delivery still needs a known interrupt source. Wait for Alexander to confirm he is ready before playing any speaker sample. The [X04 disconnect test](logs/2026-12-13-riverX04-unbind.txt) released the reader, but re-enable timed out. [X05 passed](logs/2026-12-13-riverX05-unbind.txt) unbind and rebind with a bounded disable wait and a blocked read on 87.5 MHz. The firmware delivered RDS groups, but all their blocks were flagged as erroneous. 97.7 MHz confirmed by ear on the speaker. Prefer it for reception tests and skip 95.9 MHz.

The [WCNSS restart](logs/2026-12-13-riverX05-wcnss.txt) stopped in Wi-Fi teardown. River29 recovered. The [X06 retry](logs/2026-12-13-riverX06-wcnss.txt) passed with Wi-Fi down, including retune and compliance. Active Wi-Fi teardown recovery remains open. The [outdoor RDS capture](logs/2026-12-13-riverX05-outdoor-rds.txt) yielded 592 blocks, with 591 marked erroneous. The [long indoor traces](logs/2026-12-13-riverX05-long-rds.txt) confirm packed words against independent firmware text on two stations. The [X06 test](logs/2026-12-13-riverX06-rds.txt) validated the River decoder on both stations. Error and correction bits remain unverified.

## State of the phone

- Boots **river29** by default from `/boot` since 2026-12-12 (river26 second,
  Nura's own kernel third; way back in [approvals/river29-daily.md](approvals/river29-daily.md)).
- Audio profile installed: Headphones (default), Speaker, Bottom/Top/Back microphones; sound
  server PulseAudio. Fixes 1-3 present; fix 4 (touch module) is for Nura's kernel only.
- Overnight log analysed: river26 7 h stable on USB power, no errors, but it never suspended
  ([log](logs/2026-12-12-river26-sleep.txt)): suspend with the amp loaded is still untested.

## Done overnight (2026-12-12)

- Loudspeaker self-measured clean to full scale at the caps; Speaker added to the profile; volume
  and switching checked by the phone's own mics.
- river27: earpiece plays (clean to its -12 dB cap), compass reads (hard-iron offset from the
  magnets), vibration buzzes and stops on time (heard and felt by Alexander).
- Cameras: all three show real scenes (60 frames needed for auto-exposure).
- Light/proximity (river28) and the five board thermistors (river-therm) work.
- IMU axes confirmed against Motorola's registry and Android; Android ground-truth note written.

## Waiting for a yes (each one line)

1. **Earpiece in the audio profile** (it plays; profile entry and a listening check).
2. **Vibration strength:** the driver ignores the stronger gain settings; next step copies
   Android's boost setting (a kernel and a buzz test, measured by the mics).
3. **Flash strobe test** (worklist, torch section): never run; the cameras can see it.
4. **Louder speaker (A7c, optional):** raise the 8.5 dB cap toward stock's 18 dB, stepped.

## Needs you at the desk

- Suspend test off USB (unplugged, logger to /tmp, read back afterwards): does river29 sleep
  and wake cleanly with the amplifier loaded.
- Sound in real use: a voice note and music through Phosh, switching Speaker/Headphones.
- Screen rotation in Phosh (turn the phone).
- Compass with the magnet (response check) and calibration.
