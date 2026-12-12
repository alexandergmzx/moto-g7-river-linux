# Approval sheet: river32 (first kernel FM radio driver) + RDS capture, outdoors

Rule: [README.md](README.md) and the lab's safety rules. 2026-12-12. Design:
[river-fm-driver-2026-12-12.md](../../../docs/research/river-fm-driver-2026-12-12.md). Unplugged
setup as in [river31-outdoor.md](river31-outdoor.md) (sleep hold, return timer, battery watchdog),
because RDS needs the outdoor signal. Short: about 5 minutes of FM.

## 1. The kernel

| | |
| --- | --- |
| Release | `7.1.3-river32-gdfae2346a6bb` |
| Boot image | `artifacts/river/river32/ramboot-7.1.3-river32-gdfae2346a6bb.img`, SHA-256 `d42b82de02af15951c9c9f21e98cf15b2e5d7caacb304a8e4eee8a1c8e29f71c` |
| Module archive | `artifacts/river/river32/modules-7.1.3-river32-gdfae2346a6bb.tar`, SHA-256 `161fe0d2436433713cdf579f82157b1bd6bdbdcbc82c7cb894dcea71c48046df` |
| Branch | `river-test32` = river31 + 2 commits ([patches](../../../src/patches/river-test32/)): `radio-wcnss-fm`, a V4L2 radio driver (about 990 lines) that binds by rpmsg name to `APPS_FM` |
| Config | river31 + `MEDIA_RADIO_SUPPORT`, `RADIO_ADAPTERS`, `RADIO_WCNSS_FM=m` (and generic tuner modules pulled in by `MEDIA_ATTACH`, never loaded: no such hardware) |
| Command line | river31's + `modprobe.blacklist=...,radio_wcnss_fm`: the driver loads only by hand |

## 2. Reviews (two lenses each, verified, fixes applied)

- Driver: sends nothing at probe; enables the receiver at the first open of `/dev/radioN`, same
  start-up as river-fm.py; hard opcode whitelist (no SET_ANTENNA, no never-send opcode);
  disables the receiver at the last close, on open failure and on unbind/unload (about 1 s);
  band 87.5-107.9 MHz on the 200 kHz grid; seek wraps, 20 s limit, cancel and re-tune on
  timeout. Values never sent on river before: mute {3,1} (hard mute), mono {1,1,1,1} (sent by
  v4l2-compliance's S_TUNER), CANCEL 0x4C11 alone after a timeout. Known limit: a late seek
  event can leave a stale cached frequency until the next G_TUNER.
- The channel can be used by only one client: never run river-radio.py/river-fm.py and the
  driver at the same time (the driver is unloaded before the script runs, loaded after).
- RDS mode (`river-fm.py rds`): after the usual start-up and tune, 0x4C12 {mask 0xFFFFFFFF,
  buf_size 1, change_filter 0} (all groups raw), 0x4C13 = 0x03 (firmware PS + RT decoding; the AF
  jump bit is refused in code), 0x4C0B/0x4C0C every 10 s; at the end 0x4C13 = 0, 0x4C12 {0,1,0},
  then 0x4C02. rds_std stays 0 (RBDS) where stock sends 1; if a strong station gives no RDS
  frames, one retry with rds_std 1 (same 0x4C04). Decoding happens on the PC
  (`scripts/fm-rds-decode.py`).

## 3. Files

| File | SHA-256 |
| --- | --- |
| `scripts/river-fm.py` | `0093930eccde8d98e26e05d0044c1277f6bc0aeb8e8349be1da8112465c3cb67` (rds mode; RDS-off before disable; replaces `47493edd…` in the river31 sheets) |
| `scripts/river-batt-guard.sh` | `c9c30d68272df5d44d6c982575cbd9d2dd2627c793eeef6029c774e200a88093` |

## 4. Steps

1. At the desk on USB, earphones in: battery check; RAM boot river32; `modprobe rpmsg_ctrl
   rpmsg_char`; copy the files; root units `river-sleephold`, `river-return` (40 min),
   `river-battguard`.
2. Alexander takes the phone outdoors (Wi-Fi), says "outdoors".
3. RDS: `sudo python3 /tmp/river-fm.py rds 107300 30` (La Z; then 97.7 if La Z gives no RDS);
   log to `/tmp`, copied and decoded on the PC, passed through `redact.sh`.
4. Driver: `sudo modprobe radio_wcnss_fm`; reads (`v4l2-ctl -D --all -d /dev/radio0`); tune
   `v4l2-ctl -d /dev/radio0 --set-freq=107.3` and read the tuner; seek up and down
   (`--freq-seek=dir=1,wrap=1` / `dir=0`); `v4l2-compliance -d /dev/radio0` (it retunes and
   seeks: an RF action); close; `sudo rmmod radio_wcnss_fm`. No audio in this run.
5. Back on USB: stop the units, reboot to river29.

## 5. Stops

Any of river31's stops; the watchdog; in dmesg: Oops/BUG/WARN, "no reply to", "disable receiver
failed", "frames dropped", a pronto/WCNSS restart; Wi-Fi lost by the test; Alexander says stop.

## 6. Approval

Approved by Alexander on 2026-12-12 in chat: "Yes, I approve".

## 7. Change before the run (2026-12-12)

Run at the desk on USB instead of the outdoors (Alexander: indoors is clear enough; he is not in the
room), plus one 30 s recording of La Z through the driver, sent to him as a WAV: `/dev/radio0`
held open (`sleep 45 < /dev/radio0`) so the receiver stays on, tuned with `v4l2-ctl`; the
river31 routing procedure (card profile off, `MultiMedia2 Mixer SLIMBUS_0_TX` 0, only
`INTERNAL_FM_TX` 1), `arecord -D hw:0,1` 30 s, then unrouted and the card given back before the fd
closes. The FM script is never run while the driver holds the channel. If RDS is empty indoors,
the capture is repeated outdoors another time.
Approved by Alexander in chat: "yes, run it at the desk and record La Z".

## 8. Outcome (2026-12-12, desk, USB)

Driver: `/dev/radio0` registered; tune, seek up/down work; **v4l2-compliance 48/48, 0 failures,
0 warnings**; La Z recorded through the driver (Alexander: "sounds clear"); rmmod clean; no driver
errors. RDS capture indoors: commands fine, no RDS data (signal too weak); repeat outdoors.
Safety units stopped, back on river29. Log: [logs/2026-12-12-river32-fm-driver.txt](../logs/2026-12-12-river32-fm-driver.txt).
