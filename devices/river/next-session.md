# River: next session with Alexander (written 2026-12-12, after the overnight run)

Short list for the next time Alexander is at the desk or answering in chat; the plan behind it
is the [feature roadmap](../../docs/feature-roadmap.md), the full list the [worklist](worklist.md).
Replace this file's contents each time.

## State of the phone

- Boots **river26** by default from `/boot` (Nura's own kernel stays as the second entry;
  way back in [approvals/river26-daily.md](approvals/river26-daily.md)).
- Audio profile installed: Headphones (default), Speaker, Bottom/Top/Back microphones; sound
  server PulseAudio. Fixes 1-3 present; fix 4 (touch module) is for Nura's kernel only.
- Overnight sleep log in `/tmp/soak/log.tsv` (one line a minute; `/tmp` is cleared at reboot).

## Done overnight (2026-12-12)

- Loudspeaker self-measured clean to full scale at the caps; Speaker added to the profile; volume
  and switching checked by the phone's own mics.
- river27: earpiece plays (clean to its -12 dB cap), compass reads (hard-iron offset from the
  magnets), vibration buzzes and stops on time (heard and felt by Alexander).
- Cameras: all three show real scenes (60 frames needed for auto-exposure).
- Light/proximity (river28) and the five board thermistors (river-therm) work.
- IMU axes confirmed against Motorola's registry and Android; Android ground-truth note written.

## Waiting for a yes (each one line)

1. **Install river29 as the daily kernel** (built, reviewed, RAM-booted 2026-12-12: everything came
   up by itself; [log](logs/2026-12-12-river29.txt)): like river26 (/boot, Nura kept as fallback).
   Before: allow hkdm as a reader of the vibration node; check proximity in iio-sensor-proxy.
2. **Earpiece in the audio profile** (it plays; profile entry and a listening check).
3. **Vibration strength:** the driver ignores the stronger gain settings; next step copies
   Android's boost setting (a kernel and a buzz test, measured by the mics).
4. **Flash strobe test** (worklist, torch section): never run; the cameras can see it.
5. **Louder speaker (A7c, optional):** raise the 8.5 dB cap toward stock's 18 dB, stepped.

## Needs you at the desk

- Sound in real use: a voice note and music through Phosh, switching Speaker/Headphones.
- Screen rotation in Phosh (turn the phone).
- Compass with the magnet (response check) and calibration.
