# Approval sheet: river30 (gauge follow-current + FM channel): RAM boot, FM gates F1 and F2

Rule: [README.md](README.md) and the lab's safety rules. 2026-12-12. Battery rule: README, "Battery rule".
The phone stays on USB for the whole run.

## 1. The kernel

| | |
| --- | --- |
| Release | `7.1.3-river30-gb20106e2c1ae` |
| Boot image | `artifacts/river/river30/ramboot-7.1.3-river30-gb20106e2c1ae.img`, SHA-256 `f28627c2e457cefd03df74ff4ee95a9f66c3ea8125bb4cde7b80f7610ae93f90` |
| Module archive | `artifacts/river/river30/modules-7.1.3-river30-gb20106e2c1ae.tar`, SHA-256 `f64a3a40ec0c0ecc0806adf6a07be7b1ae4c86fc0b8f1ec011d0bf79f640d081` |
| Branch | `river-test30` = river29 + 4 commits ([patches](../../../src/patches/river-test30/)): the three `river-gauge2` commits (follow current between OCV points, fix round, load-compensated empty rule) and the OCV table lookup in degC |
| Config | river29's plus `CONFIG_RPMSG_CTRL=m` only; dtb identical to river29 |
| Command line | river29's plus `qcom_qg.follow_current=1 qcom_smd.dyndbg=+p` (SMD channel scan in dmesg) |

## 2. Reviews (code + hardware safety, each verified by a second reader)

- Gauge: safe to RAM-boot on USB under this sheet. The PMIC writes are the same as v1
  (MASTER_HOLD and BURST_AVG_HOLD around every read, STATUS2 = 0 once at probe); no charger
  register. First hardware run of the fix round, the empty rule and the degC fix. **Not fit for
  a daily kernel yet**: a single low window could force 0 % near empty, short resume windows
  drive the rules, the counter clamp loses charge when the table changes, rmmod use-after-free
  (from v1). Fixes before any daily use.
- FM script `scripts/river-fm.py` (SHA-256 `1c9c3696…`, after the review fixes): F1 and F2 may run
  unattended. The first FM-core enable needs no person watching: receive only, nothing
  transmits, nothing audible, nothing persists; only whitelisted opcodes can be sent, the
  never-send list is refused in code. 0x4C01 at most once per boot, no retry; 0x4C02 is always
  sent at the end (also on failure or a kill).

## 3. Allowed actions

1. Module folder to a new `/usr/lib/modules/7.1.3-river30-gb20106e2c1ae/` (sum checked).
2. RAM boot by the hands-free route.
3. Reads: release and cmdline; failed units; card components; dmesg (SMD channel scan lines,
   qcom_qg, wcnss/pronto, remoteproc); remoteproc states; Wi-Fi state (`nmcli -t general`,
   `iw dev`), Bluetooth (`hciconfig` or `bluetoothctl show`); gauge: `/sys/class/power_supply/qcom-qg/*`
   and debugfs `qcom_qg/follow` (T0: capacity vs the USB-rest voltage, anchor), again after 10 min.
4. `modprobe rpmsg_ctrl` and `modprobe rpmsg_char`.
5. **F1**: copy `scripts/river-fm.py` to `/tmp`, `sudo python3 /tmp/river-fm.py open-test`
   (creates and opens the APPS_FM endpoint, listens 2 s, sends nothing).
6. **F2** (only if F1 passed): `sudo python3 /tmp/river-fm.py rx <list>`: enable receiver, mute
   {0,1}, stereo auto, event mask 0x07, get/set receiver config (75 us, 200 kHz, RBDS,
   87.5-108 MHz), tune each frequency of the list and read its station parameters, one upward
   seek (cancel if not done in 20 s), disable receiver. List: 88100, 96900, 100100, 104100,
   107900 kHz. Output to `/tmp`.
7. Reboot to the daily kernel river29 (the default entry).

## 4. Stop (disable receiver if possible, reboot to river29, report)

Oops/BUG/WARN; a wcnss/pronto fatal error or remoteproc crash or restart; "APPS_FM is busy" or
"did not enter" in dmesg; a command error twice; Wi-Fi or Bluetooth state changed by the test;
the gauge reporting 0-2 % or upower acting; an unexpected reset; V_est below 3.75 V or the
battery above 42 C.

## 5. Approval

Approved by Alexander on 2026-12-12 in chat: "yes, I approve river30, run it".

## 6. Outcome (2026-12-12)

- Booted by the hands-free route; up in 30 s, no failed units, Wi-Fi connected, the three
  remoteprocs running. The pronto edge offers `APPS_FM` (with the BT, ANT, Wi-Fi channels).
- T0: 77 % from the power-on OCV 4.106 V; USB-rest 4.085 V before the boot (21 mV, just over the
  flag). After 8 min on USB: 77 %, counter -0.7 mAh, 15 samples, 0 errors.
- F1 PASS: APPS_FM opened and closed cleanly, nothing sent.
- F2 PASS: all commands status 0 without Android's fm_qsoc_patches; the seek found 91.3 MHz at
  RSSI -82 (SINR 11), 17-22 dB above the five listed channels (-92 to -104). Receiver disabled;
  Wi-Fi/BT block unaffected. Open: RSSI with the cable unplugged (needs Alexander).
- Rebooted to river29 (no failed units, proximity, earpiece profile and Wi-Fi present).
- Log: [logs/2026-12-12-river30-fm.txt](../logs/2026-12-12-river30-fm.txt).
