# Approval sheet: riverX01 (FM radio driver with RDS), outdoors

Rule: [README.md](README.md) and the lab's safety rules. 2026-12-12. First kernel of the riverX series
(river32 + RDS in `radio-wcnss-fm`). RDS needs the outdoor signal, so the unplugged setup of
[river31-outdoor.md](river31-outdoor.md) is used (sleep hold, return timer, battery watchdog).
About 5 minutes of FM.

## 1. The kernel

| | |
| --- | --- |
| Release | `7.1.3-riverX01-g4b5335d897cb` |
| Boot image | `artifacts/river/riverX01/ramboot-7.1.3-riverX01-g4b5335d897cb.img`, SHA-256 `9df6261744ab6d74996efe1d51239255a08e46bd555fcee35c5b63eb954beb92` |
| Module archive | `artifacts/river/riverX01/modules-7.1.3-riverX01-g4b5335d897cb.tar`, SHA-256 `713b136171af7489a80f88a748292343f759b91a8c2cd4b37c295473532a4fb6` |
| Branch | `river-testX01` = river32 + 3 commits ([patches](../../../src/patches/river-testX01/)): RDS in `radio-wcnss-fm` and two rounds of review fixes |
| Config / command line | identical to river32 (driver blacklisted: loaded by hand) |

## 2. What is new (reviewed from two angles, verified, fixes applied)

- At power-on (first open) after the usual start-up: `0x4C12` {mask 0x33 = groups 0A, 0B, 2A,
  2B; buf_size 1; change_filter 0} and `0x4C13` {0x03 = PS + RT decoding}; the AF-jump bit 0x10
  is refused in code. At power-off, best effort before the disable: `0x4C13` 0, `0x4C12` {0,1,0},
  then `0x4C02` as before. The mask 0x33 has never been sent on river (the capture script used
  0xFFFFFFFF).
- Decoded station name and radio text (events 0x09/0x0A) become the standard V4L2 RDS controls;
  raw RDS groups (event 0x08) become RDS blocks through `read()`/`poll()` on `/dev/radio0`.
  Which raw layout the firmware uses is not confirmed yet: frames of unknown length are dropped
  and counted (`VIDIOC_LOG_STATUS` shows the counters).
- Not confirmed on the phone: every RDS path; whether PS/RT arrive without polling; the PI byte
  order.

## 3. Files

| File | SHA-256 |
| --- | --- |
| `scripts/river-fm.py` | `0093930eccde8d98e26e05d0044c1277f6bc0aeb8e8349be1da8112465c3cb67` (rds capture mode, as in river32) |
| `scripts/river-batt-guard.sh` | `c9c30d68272df5d44d6c982575cbd9d2dd2627c793eeef6029c774e200a88093` |

## 4. Steps

1. At the desk on USB, earphones in: battery check; RAM boot riverX01; `modprobe rpmsg_ctrl
   rpmsg_char`; copy the files; root units `river-sleephold`, `river-return` (40 min),
   `river-battguard`.
2. Alexander takes the phone outdoors (Wi-Fi), says "outdoors".
3. Raw capture with the script first (driver not loaded): `river-fm.py rds 107300 30`, decoded on
   the PC with `scripts/fm-rds-decode.py` (settles the raw layout).
4. Driver: `modprobe radio_wcnss_fm`; tune 107.3 with `v4l2-ctl`; for 30 s read RDS with
   `rds-ctl -d /dev/radio0 --read-rds` and the controls (`--get-ctrl
   rds_rx_ps_name,rds_rx_radio_text,rds_rx_pty`); `v4l2-ctl --log-status` (RDS counters);
   `v4l2-compliance -d /dev/radio0`; then the same for 97.7 if La Z shows nothing; `rmmod`.
5. Back on USB: stop the units, reboot to river29.

## 5. Stops

The watchdog; in dmesg: Oops/BUG/WARN, "no reply to", "disable receiver failed", "frames
dropped", a pronto/WCNSS restart; the driver and the script never at the same time; Wi-Fi lost by
the test; Alexander says stop.

## 6. Approval

Approved by Alexander on 2026-12-12 in chat: "yes, I approve, tell me when to unplug".

## 7. Outcome (2026-12-12)

The driver with RDS passes v4l2-compliance 48/48 with the RDS capabilities; RDS on/off, the
reader, the controls and the counters work but stayed empty: the signal outdoors was too
noisy for RDS this time (SINR 0-3, against 16-29 in the earlier runs). RDS data is still to be
captured in one short outdoor run with the signal checked remotely first. Log:
[logs/2026-12-12-riverX01-rds.txt](../logs/2026-12-12-riverX01-rds.txt). Back on river29.
