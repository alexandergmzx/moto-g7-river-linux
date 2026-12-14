# Approval sheet: river31 FM test outdoors, phone unplugged, controlled over Wi-Fi

Rule: [README.md](README.md) and the lab's safety rules. 2026-12-12. Kernel, reviews and FM procedure:
[river31.md](river31.md) (same boot image and module folder, already on the phone). New here:
the phone runs on battery away from the desk, the battery watchdog runs for the first time, and
everything after the boot goes over Wi-Fi SSH (by address or `qcom-msm8953.local`).

## 1. What is new and why it is safe

- **Battery.** Linux does not charge river. `scripts/river-batt-guard.sh` (`c9c30d68…`, reviewed
  twice) runs as the root unit `river-battguard`: stop the test below V_est 3.75 V, power off
  cleanly below 3.65 V without USB. Start at V_est >= 3.85 V. Expected use about 0.3-0.4 A for
  about 10 minutes (2-3 %). river31 runs the gauge with follow_current=1, so the percentage moves
  and UPower may act on it: a UPower critical action counts as a stop.
- **Suspend.** On battery Phosh suspends after 15 minutes idle; suspend would also freeze the
  watchdog and the return timer. The root unit `river-sleephold` holds a `sleep:idle` inhibitor;
  go/no-go: logind's `BlockInhibited` must contain `sleep` and `idle`.
- **No way back without Wi-Fi.** The timer `river-return` reboots the phone to river29 (the
  default entry) 60 minutes after the start; cancelled only after the planned return.
- **FM.** Same whitelisted receive commands, SET_ANTENNA 0 only (never 1). The antenna value
  persists in the FM core until reboot, so the post-boot state is measured first.
- **A stop mid-recording.** `fm-f3.sh` unroutes INTERNAL_FM_TX and gives the card back on any
  exit (a hard kill can skip that, so `river-fmout` also unroutes in `ExecStopPost`); the FM tool disables the receiver in its own `finally`; `river-fmout` also has
  an `ExecStopPost` that unroutes. After any stop the phone is rebooted to river29.
- **Results** are copied after each step to `/home/user/fmout/` (survives the return reboot).
- **Wi-Fi.** The phone is on a 2.4 GHz hotspot on the same network (name in `private.md`),
  joined by Alexander; SSH works by name. A Wi-Fi drop only ends the SSH session.

## 2. Files (copied to `/tmp`, sums checked on the phone)

| File | SHA-256 |
| --- | --- |
| `scripts/river-fm.py` | `12479adcfd84e2022f7cda1a964716be2043543d0ea047419317ef31026faef7` (only the header comment changed since river31) |
| `artifacts/river/river31/test-files/fm-f3.sh` | `198fbb6ff13658e87ba013b28f4b9e031c0e0e574e1e807b2c4f93a1aabb8257` (unroute and card back on any exit; a FAIL from the FM tool is a stop; the APPS_FM open/close lines are no longer flagged) |
| `artifacts/river/river31/test-files/fm-outdoor.sh` | `b28bbb46a19ec80d583a708dab7b9eaea66ce8da9d50d8dd87c8b50269378585` |

(The script is listed under its later name; a copy with the same commands and renamed labels.)
| `artifacts/river/river31/test-files/fm-unroute.sh` | `598191427202cf482efacbc9d1cd75f004e84d99b1366f072c4c65ef3286517e` (ExecStopPost: INTERNAL_FM_TX 0) |
| `scripts/river-batt-guard.sh` | `c9c30d68272df5d44d6c982575cbd9d2dd2627c793eeef6029c774e200a88093` (its header still says the percentage is frozen: true for river29, not river31) |

## 3. Steps

At the desk, phone on USB, earphones in the jack:

1. Read-only checks on river29: `river-battery-check.sh write`; SSH over Wi-Fi by name;
   `command -v runuser amixer timeout` (and whether `timeout` is busybox); `/etc/pam.d/runuser`
   (must not pull in pam_systemd, so the test stays in the unit the watchdog stops); persistent
   journal (`/var/log/journal`).
2. RAM boot river31 by the hands-free route; `modprobe rpmsg_ctrl rpmsg_char`; copy the four
   files; SSH over Wi-Fi again; dry check as root:
   `runuser -u user -- env XDG_RUNTIME_DIR=/run/user/10000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/10000/bus pactl info`,
   and `systemd-run --wait --pipe runuser -u user -- cat /proc/self/cgroup` (must show a
   `run-…service` cgroup, not a session scope).
3. Start, as root:
   - `systemd-run --unit=river-sleephold -p RuntimeMaxSec=80min systemd-inhibit --what=sleep:idle --who=river --why="FM outdoor test" --mode=block sleep 75m`
   - `systemd-run --unit=river-return --on-active=60min systemctl reboot`
   - `systemd-run --unit=river-battguard -p RuntimeMaxSec=70min sh /tmp/river-batt-guard.sh -u river-fmout`
   Go/no-go: `BlockInhibited` contains `sleep` and `idle`; the watchdog log shows the USB channel
   (about 5 V) and V_est >= 3.85 V.
4. Alexander unplugs USB, keeps the earphones in the jack (cable hanging straight, not coiled),
   puts the phone outdoors, screen up, and tells me "outdoors". I check over Wi-Fi that
   the watchdog now reads USB below 4.5 V and a negative current.
5. Over Wi-Fi: `systemd-run --unit=river-fmout -p RuntimeMaxSec=20min -p ExecStopPost="/bin/sh /tmp/fm-unroute.sh" sh /tmp/fm-outdoor.sh`:
   scan (post-boot), La Z 107.3, the two best other stations (SINR >= 5), scan with antenna 0,
   La Z and the best station with antenna 0. About 7 minutes. I read the logs between captures
   only, not during them.
6. Copy `/home/user/fmout/` to the PC over Wi-Fi; send Alexander the WAVs.
7. Alexander brings the phone back and plugs in USB. I stop `river-battguard` and
   `river-sleephold`, cancel the timer with `systemctl stop river-return.timer` (checked with
   `systemctl list-timers`), and reboot to river29 (or the timer already did).
   `/home/user/fmout/` stays until the WAVs are on the PC, then I remove it.

## 4. Stops (end the test, FM unrouted, reboot to river29)

The watchdog's STOP or POWEROFF; any FM or DSP stop of river31.md section 4; a failed scan or
recording; UPower acting on the percentage; Wi-Fi SSH lost for more than 15 minutes (probably a
suspend or a Wi-Fi problem: Alexander presses Power and brings the phone back to the cable;
otherwise the return timer reboots it at 60 minutes); battery above 42 C; Alexander says stop.

## 5. Approval

Approved by Alexander on 2026-12-12 in chat: "yes" (to: "Do you approve the outdoor test as
described: river31 boot, the sleep block, the return timer, the battery watchdog, and the FM
scans and recordings over Wi-Fi with the phone unplugged?").

## 6. Outcome (2026-12-12)

- Desk steps passed: runuser without pam_systemd (the test stays in its unit's cgroup), busybox
  timeout, persistent journal, PulseAudio reachable from a root unit, sums matched.
- Units up; logind BlockInhibited held sleep and idle; watchdog started at V_est 4.08 V on USB.
  After the unplug it read USB below 0.01 V and -140 to -560 mA.
- Moving the phone outdoors dropped it off the hotspot; Alexander switched it back to the
  Wi-Fi network and the test started over Wi-Fi.
- fm-outdoor: every step rc=0, no watchdog STOP. La Z 107.3 RSSI -96, SINR 18, RDS lock (both
  states); 95.9 SINR 25-29, stereo; 97.7 SINR 19, stereo + RDS. Recordings at -9 to -13 dBFS with
  program-like envelopes ([log](../logs/2026-12-12-river31-fm-outdoor.txt)); WAVs and an
  short clip of La Z sent to Alexander. Placement, not the kernel or the antenna setting,
  had been the limit at the desk.
- Back on USB: watchdog, sleep hold and return timer stopped (timer gone from list-timers);
  `/home/user/fmout` removed after the copy; the watchdog's notes are in the persistent journal.
  Rebooted to river29: no failed units, Wi-Fi up, V_est 4.03 V.
