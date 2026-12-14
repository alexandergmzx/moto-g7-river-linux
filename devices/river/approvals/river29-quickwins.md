# river29 quick wins (2026-12-12): earpiece, Phosh vibration, proximity, session, strobe, cleanup

Daily kernel river29 (`7.1.3-river29-g8437cb0261ec`), no new kernel. Files under
`artifacts/river/river29/test-files/` (sums in `artifacts/SHA256SUMS`) and the profile draft
`devices/river/fixes/ucm-drafts/mics-spk-ep/` (`HiFi.conf` `3b973fd5…`). All reviewed (two
reviews per file, findings verified and fixed). Battery rule: `approvals/README.md`; every write
runs after `scripts/river-battery-check.sh write`.

## Steps

1. Earpiece self-test (`ep2-selftest.sh`): 997 Hz at 'Speaker Digital Volume' 104, -20/-10/-6
   dBFS, top mic records; card released from PulseAudio for about a minute, restored. Pass:
   -20 dBFS within 1 dB of river27's -83.7 dBFS, steps track the input, harmonics below -40 dBc.
2. Install the earpiece profile (`HiFi.conf` `3b973fd5…`), `pulseaudio --kill`. Undo: mics-spk
   (`a5476205…`).
3. Install `/etc/udev/rules.d/73-river-vibra.rules`, reload, change-trigger the aw8691 event
   node, settle, `pkill -x feedbackd`. Stays installed (Phosh may buzz by itself: key ticks,
   notifications, calls). Undo: remove, reload, trigger, restart feedbackd.
4. Install `/etc/udev/rules.d/61-river-proximity.rules` (near level 150), reload, trigger the
   tmd3702 iio device, `systemctl restart iio-sensor-proxy`. Pass: HasProximity true.
5. The session (`session.sh`, five rounds, buzz cues).
6. Final near level from round 2; rewrite the rule if it differs from 150 (as step 4).
7. Flash strobe test (`strobe.sh`, as root): 100/250/625 mA x 100 ms, 625 x 300, 100 x 1280,
   5 s apart, main camera as witness; stops as in its header.
8. Remove the 25 old test-kernel module folders by full name; keep `7.1.3-msm8953`, river26,
   river29.

## Approval

Approved by Alexander on 2026-12-12 in chat: "yes, approve 1 to 8, keep the vibration rule".

## Outcome so far (2026-12-12)

1. Earpiece self-test (the second run; the first overwrote its recordings, same result). No
   codec interrupt, no kernel message, temperatures flat, battery 4.084 V on USB. Top mic:
   -20 dBFS in -> -84.2 dBFS (river27 -83.7), H2..H5 -52.6/-51.5/-55.5/-53.6 dBc;
   -10 dBFS -> -75.1 dBFS, H3 -35.8 dBc; -6 dBFS -> -71.3 dBFS, H3 -29.8 dBc. Level and
   tracking pass; distortion misses the -40 dBc line from -10 dBFS up (H3 grows fast with level:
   the earpiece driver, not the electronics). Asked; Alexander chose "Install as drafted".
2. Installed `HiFi.conf` `3b973fd5…`; PulseAudio lists port Earpiece and profiles
   "HiFi (Earpiece, Mic/Mic2/Mic3)"; active profile still Headphones; AIF1TX1 0, earpiece
   switch off, SPKOUT unrouted.
3. `73-river-vibra.rules` installed: event4 has FEEDBACKD_TYPE=vibra and the uaccess tag;
   feedbackd restarted (new pid).
4. `61-river-proximity.rules` installed: PROXIMITY_NEAR_LEVEL=150 on the tmd3702 iio device;
   after restarting iio-sensor-proxy HasProximity, HasAccelerometer, HasAmbientLight all true;
   raw 101 at rest. The proxy logs a ring-buffer warning for the accelerometer (falls back).
5-6. Session and final near level: waiting for Alexander at the desk.
7. Strobe (phone face up on the desk, the main camera sees the desk lit): all five
   steps, fault only `flash-timeout-exceeded` (the safety timer, expected), no kernel message,
   battery 4.085 V before and after (USB). Frames lit at 30 fps: 4 / 4 / 4 / 10 / 38, i.e.
   0.13 s for the 100 ms steps, 0.33 s for 300 ms, 1.27 s for 1280 ms. The LED's trigger was
   `pattern` at the start (set by feedbackd, inference); the test never wrote it. Log on the phone
   `/tmp/fl/log.txt` (copied to `logs/2026-12-12-river29-strobe.txt`).
8. Module cleanup: the 25 folders removed by full name after checking each exists; left
   `7.1.3-msm8953`, river26, river29; root filesystem 6.8 GB -> 5.4 GB used.
