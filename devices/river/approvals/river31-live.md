# Approval sheet: river31 live FM listening outdoors (1 minute per station)

Rule: [README.md](README.md) and the lab's safety rules. 2026-12-12. Kernel and FM procedure:
[river31.md](river31.md); the unplugged setup is the one that worked in
[river31-outdoor.md](river31-outdoor.md) (sleep hold, return timer, battery watchdog). New here:
the FM audio is played live to the earphones (capture and playback at the same time).

## 1. What is new

- `fm-live.sh` (reviewed twice, findings fixed): for La Z 107.3, 97.7 and 91.3 in turn, the FM
  tool holds the station as the root unit `river-fmlisten`; `arecord` from the FM port feeds
  `paplay` to the Headphones sink through a FIFO, 60 s per station (about 3½ minutes in all).
- Routing as in the reviewed recording test: MultiMedia2's mic input cleared, only
  INTERNAL_FM_TX connected, PulseAudio's mic source suspended; restored on any exit (and by the
  unit's `ExecStopPost`).
- Volume: the sink is set to 60 % (HPOUT1 about -28 dB) before playback, the stream at 100 %;
  Alexander can use the phone's volume keys, the script caps the sink at 70 %; the kernel's
  headphone ceiling (120 = -4 dB) stays in force.
- A poll every 2 s stops the run if the FM unit ends early or reports a failure, the mic input
  gets re-routed, a DSP/FM kernel message appears, or V_est drops below 3.75 V.
- Capture and playback together are new on this card (separate front and back ends, FM is not
  on SLIMbus by inference): the first minute is watched in dmesg; any DSP message is a stop.
- Antenna never set (post-boot state; antenna 0 sounded the same).

## 2. Files (copied to `/tmp`, sums checked on the phone)

| File | SHA-256 |
| --- | --- |
| `scripts/river-fm.py` | `47493edd08accc662473d16bef87a7c96daf15db63a5627dbb7f3c21d61c9e36` (listen hold limit raised to 3600 s) |
| `artifacts/river/river31/test-files/fm-live.sh` | `c4351205bd9f2ae8766736feb6c5b153eebc01b0814a998b9a3bc1e94f6eb3a7` |
| `artifacts/river/river31/test-files/fm-live-post.sh` | `903f854cbfb267e94b3bbed68d3fde6591bdea39eda6477396bf1fb6cbf332e6` |
| `scripts/river-batt-guard.sh` | `c9c30d68272df5d44d6c982575cbd9d2dd2627c793eeef6029c774e200a88093` |

## 3. Steps

1. At the desk, on USB, earphones in: battery check; RAM boot river31 (hands-free route);
   `modprobe rpmsg_ctrl rpmsg_char`; copy the files; SSH over Wi-Fi by name works; desk check
   that `sudo` with the PIN works inside a root `runuser` unit (`systemd-run --wait --pipe runuser -u user -- sh -c 'echo PIN | sudo -S -p "" true && echo ok'`).
2. Root units as in river31-outdoor: `river-sleephold` (sleep:idle inhibitor, 40 min),
   `river-return` (reboot to river29 after 40 min), `river-battguard -u river-fmlive`.
   Go/no-go: BlockInhibited holds sleep and idle; watchdog V_est >= 3.85 V.
3. Alexander unplugs, carries the phone outdoors with the earphones in, phone on
   Wi-Fi, says "outdoors" and puts the earphones on when ready.
4. Over Wi-Fi: `systemd-run --collect --unit=river-fmlive -p RuntimeMaxSec=8min -p ExecStopPost="/bin/sh /tmp/fm-live-post.sh" runuser -u user -- env XDG_RUNTIME_DIR=/run/user/10000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/10000/bus sh /tmp/fm-live.sh 60 107300 97700 91300`
   (from a script file on the phone, so the quoting survives SSH).
5. Alexander says how each station sounded. Back at the desk on USB: stop the units, cancel
   `river-return.timer`, reboot to river29.

## 4. Stops

The watchdog's STOP/POWEROFF; the script's own stops (FM unit ended or failed, re-routing,
battery); any DSP/APR/ADSP/pronto message in dmesg; Alexander says stop (I stop `river-fmlive`).

## 5. Approval

Approved by Alexander on 2026-12-12 in chat: "yes, go ahead, ttell me when to unplug the phones".

## 6. Loudspeaker run (2026-12-12)

First run (headphones): all three stations played live, arecord 0 overruns, no
kernel flags, clean cleanup; Alexander heard 91.3 ("Sounds great"), had missed La Z and 97.7
(earphones not in his ears). He asked for the loudspeaker: `FM_OUT=speaker` switches the card to
its Speaker profile before any FM routing (amp at its kernel caps, measured clean to full scale;
software volume 60 %, capped 70 %), checks the caps and the Speaker routing, and restores the
Headphones profile on every exit (also in `fm-live-post.sh`). Earphones stay plugged in as the
antenna. Checked by a second reader: within the speaker's written limits.
New sums: `fm-live.sh` `94da9a7aba44d862c06f5b3eacb2358e6b6f99873d6adebbe0c1881df28c7fad`, `fm-live-post.sh` `6a52bc9a5b51d48b109a0226431e901c45b41f91df92742eaf56c430d5654d45`.
Approved by Alexander in chat: "now, do one more run on the loudspeaker" and "ok, run it on the
loudspeaker".

## 7. Outcome

Both runs passed (log: [logs/2026-12-12-river31-fm-live.txt](../logs/2026-12-12-river31-fm-live.txt)):
live FM to the earphones and then to the loudspeaker, La Z, 97.7 and 91.3 in stereo with RDS,
no dropouts, no kernel flags, clean cleanup every time; Alexander: "All 3 sound great". Back on
USB: watchdog, sleep hold and return timer stopped; rebooted to river29 (no failed
units, Wi-Fi up, V_est 3.96 V).
