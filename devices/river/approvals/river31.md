# Approval sheet: river31 (FM audio: INT_FM_TX AFE port): RAM boot, FM gate F3

Rule: [README.md](README.md) and the lab's safety rules. 2026-12-12. Battery rule: README. The phone stays
on USB; the 3.5 mm line cable from the jack to the PC line-in is the FM antenna and the
measuring path.

## 1. The kernel

| | |
| --- | --- |
| Release | `7.1.3-river31-g591f6732f6be` |
| Boot image | `artifacts/river/river31/ramboot-7.1.3-river31-g591f6732f6be.img`, SHA-256 `18a198262e6746749e4cd2b7fe5419dedaacc7dbc0920ff69d8f7e47f0786c9c` |
| Module archive | `artifacts/river/river31/modules-7.1.3-river31-g591f6732f6be.tar`, SHA-256 `73bca8b20114f0ef0911ff57438922e3ca1b1446fc43173d4c6bd1a7424d30bd` |
| Branch | `river-test31` = river30 + 4 commits ([patches](../../../src/patches/river-test31/)): q6afe internal FM ports and the BT/FM config parameter (0x10211, 48 kHz stereo 16 bit), the INT_FM_TX capture DAI, INTERNAL_FM_TX in the q6routing capture mixers, an INT_FM_TX back-end link in river's card (dummy codec; SLIMbus links, amp link, caps and components unchanged) |
| Config / command line | identical to river30 |

## 2. Reviews (code + hardware safety, each verified by a second reader)

Safe to RAM-boot under this sheet; no defect reaches the SLIMbus links, the speaker amp, the caps
or any partition; INT_FM_RX has no DAI, route or mixer, so nothing can transmit; a rejected
parameter fails cleanly before any ADM/ASM stream opens. Not proven until the test: whether
DAPM attaches the dummy back end, whether the ADSP accepts the parameter, whether the FM core
sends audio without a digital-path switch. Conditions, all built into the test script:

- The installed profile leaves `MultiMedia2 Mixer SLIMBUS_0_TX` connected; q6routing hides a
  second input. So the card is released from PulseAudio, `SLIMBUS_0_TX` is written to 0
  explicitly, every `MultiMedia2 Mixer *` input is read back 0, the DAPM state is dumped, and
  only then `INTERNAL_FM_TX` is set to 1. It goes back to 0 before anything else touches the card.
- The FM receiver is held by `river-fm.py listen` under `timeout -s TERM` (never kill -9), detached with `setsid` and its output in a file, so a dropped SSH session cannot cut the disable.

## 3. Allowed actions

1. Module folder to a new `/usr/lib/modules/7.1.3-river31-g591f6732f6be/` (sum checked).
2. RAM boot by the hands-free route.
3. Reads: release, failed units, card components, remoteprocs, Wi-Fi state, dmesg, the asoc
   DAPM debugfs entries of MultiMedia2 and INT_FM_TX, `amixer` controls.
4. `modprobe rpmsg_ctrl rpmsg_char`; copy `scripts/river-fm.py` (SHA-256 `3527be0b…`, with the listen mode, reviewed and fixed) and
   `artifacts/river/river31/test-files/fm-f3.sh` (`b424ac86…`) to `/tmp`.
5. **F3** `setsid sh /tmp/fm-f3.sh 91300` as the phone's user, detached, output to `/tmp`: card profile off; `MultiMedia2 Mixer
   SLIMBUS_0_TX` 0; `MultiMedia2 Mixer INTERNAL_FM_TX` 1; `sudo setsid timeout -s TERM -k 30 90 python3
   /tmp/river-fm.py listen 91300 45` (whitelisted receive commands only, receiver disabled at the
   end); `arecord -D hw:0,1` 30 s to `/tmp/f3/fm.wav`; `INTERNAL_FM_TX` 0; card profile back to
   Headphones. If the 91.3 MHz station turns out silent, at most two more runs on the strongest
   stations found by one `river-fm.py rx` scan.
6. The recording is copied to the PC and analysed there (level, spectrum: speech/music, not
   silence, not a fixed pattern). If it holds audio: play it once through the Headphones output
   (`paplay`, PulseAudio volume 60 %, kernel cap 120) and record the PC line-in at the same time.
7. Reboot to the daily kernel river29.

## 4. Stop (FM off, `INTERNAL_FM_TX` 0, card profile back, reboot to river29, report)

"AFE enable for port 0x3005 failed" (any value; no retry); any new q6afe/q6adm/q6asm/APR/ADSP
error; an ADSP, modem or pronto restart; Oops/BUG/WARN; a `MultiMedia2 Mixer` input other than
INTERNAL_FM_TX connected; AIF1TX routed; the FM tool failing a command, a traceback or EPIPE from it; an unexpected reset;
V_est below 3.75 V or the battery above 42 C.

## 5. Approval

Approved by Alexander on 2026-12-12 in chat: "yes, I approve river31, run it".

## 6. Outcome (2026-12-12)

- The ADSP accepted the INT_FM_TX port; FM audio records from `hw:0,1`. Three runs (91.3 weak,
  107.9 no station, 95.9 a broadcast at SINR 22-25: -15 dBFS RMS, stereo content). No DSP,
  modem or pronto error; FM unrouted and the card restored after every run.
- Step 6 failed: the playback of the 95.9 recording through the Headphones output did not reach
  the PC line-in (only hum), although paplay succeeded and the routing read correct. Stopped;
  back on river29. Log: [logs/2026-12-12-river31-fm-audio.txt](../logs/2026-12-12-river31-fm-audio.txt).
- First launch method (setsid over SSH) was killed at the SSH logout; systemd user units work.

## 7. Re-run (2026-12-12)

The 3.5 mm cable had come out of the phone's jack (found by Alexander), which explains the silent
replay and the weak reception. Approved by Alexander in chat: "Omg, the cable was disconnected.
Try this whole thing again" — the same actions as section 3 once more, with the scan first.
Antenna (2026-12-12): reception stayed at the noise floor with cable and earphones (91.3 -100,
107.3 -99), so SET_ANTENNA 0x4C07 (value 0 or 1, runtime only) was added to the FM script's
whitelist (`FM_ANTENNA=0|1`). Approved by Alexander in chat: "yes, add the antenna command and
run both scans".

## 8. Outcome of the re-run (2026-12-12)

- Headphone path checked on river29 first with the cable back in: a -20 dBFS tone reaches the PC
  line-in (peaks -27.5 dBFS).
- river31 RAM boot, clean. Two scans with the cable/earphones as antenna: median -101/-100, best
  steady station 95.9 MHz (-85, SINR 15); 91.3 at -100, La Z 107.3 at -99.
- 95.9 MHz recorded (SINR 9-10, mono, -17 dBFS RMS) and replayed to Alexander's earphones
  (Headphones sink 60 %, HPOUT1 72).
- Antenna scans: SET_ANTENNA 0 -> median -114 (95.9 at -89); SET_ANTENNA 1 -> every channel
  exactly -117 (no input). **The setting persists after the receiver is disabled** (a later run
  without the command still read -117); the claim "runtime only, lost when the receiver is off"
  in section 7 was wrong. Neither value restores the post-boot state (median about -100).
- La Z 107.3 recorded twice (after antenna 1: -117; antenna 0: -114): hiss. WAVs sent to Alexander.
- Rebooted to river29 (resets the FM core): no failed units, Wi-Fi connected.
- Conclusion: the FM audio path works end to end (FM core -> INT_FM_TX -> capture -> replay);
  reception is the limit: even the strongest local stations sit near the noise floor with any
  antenna setting. The board's FM antenna path probably needs something Android enables.
- Alexander listened to the WAVs and heard La Z in the antenna-0 recording ("I can hear it on
  antena 0!"): FM program audio received, recorded and played back under Linux. The analysis
  had called it hiss (RSSI -114, SINR 0), but its envelope varied 1.5 dB against 0.4 dB for noise.
