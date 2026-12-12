# Approval sheet: river26, loudspeaker self-test at night (nobody at the desk)

Rule: [README.md](README.md) and the lab's safety rules. Part of the overnight plan Alexander approved on
2026-12-12 (plan "River: overnight self-tests"): he allowed sound at any level during unattended runs
("Yes, any level"). Kernel river26 as it runs; no reboot. Caps unchanged (SPK Digital 817 =
0 dB, SPK Analog 8 = 8.5 dB, AIF1TX 32): raising them is not covered.

## Method

`artifacts/river/river26/test-files/spk-selftest.sh` (sum in `artifacts/SHA256SUMS`): releases
the card (PulseAudio's card profile off, the three PipeWire units stopped and read back, no PCM
holder), routes the speaker path as river26-spk and records the top (IN2L) and back (IN2R) mics
at PGA 0 while each file plays. Before every sound it checks the route, the capture, battery
>= 3.7 V; after it: aplay/arecord rc, amp IRQ (TLMM 63), new dmesg lines, battery, four
temperature zones. Every recording is analysed on the PC before the next step (tone level,
harmonics 2-5, clipping).

## Steps

1. Calibration with the levels Alexander judged clean by ear: 997 Hz 2 s at -20, -14, -10, -6,
   -3 dBFS. Reference: the mic level must rise with the signal (within 1 dB per step) and the
   harmonic distortion stay near the -20 dBFS value.
2. 997 Hz 2 s at 0 dBFS (full scale at the caps).
3. Pink noise 20 s at -12 dBFS RMS (peaks -1 dBFS), the first sustained sound.
4. Restore: speaker and capture unrouted, quiet values, PipeWire units started, PulseAudio
   profile back to HiFi (Headphones, Mic).

## Stop (the script exits 3; route None and restore at once; no further sound tonight)

Any amp IRQ, a cs35l41/madera/SLIMbus/ADSP/i2c line or Oops/BUG/WARN in dmesg, aplay or arecord
failure, battery under 3.7 V, any temperature zone up 5 °C against setup; on the PC: a level
step more than 1 dB off, or distortion more than 6 dB above the calibration's. A failed step is
not repeated louder.

## Approval

Approved by Alexander on 2026-12-12 with the overnight plan (the plan approved; sound question: "Yes, any
sound question: "Yes, any level").

## Outcome

All steps passed (log devices/river/logs/2026-12-12-river26-spk-selftest.txt): linear to 0 dBFS on the far mic, THD -32 dB at full scale, 20 s pink noise steady, no amp event, no temperature rise. Restored.
