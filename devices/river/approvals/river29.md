# Approval sheet: river29 (everything that passed, in one kernel): RAM boot, nobody at the desk

Rule: [README.md](README.md) and the lab's safety rules. Night of 2026-12-12.

## 1. The kernel

| | |
| --- | --- |
| Release | `7.1.3-river29-g8437cb0261ec` |
| Boot image | `artifacts/river/river29/ramboot-7.1.3-river29-g8437cb0261ec.img`, SHA-256 `9f080f0466d8d49574bb12577a312cec8e5fcce6451f9f10c81b5b7fcba00085` |
| Module archive | `artifacts/river/river29/modules-7.1.3-river29-g8437cb0261ec.tar`, SHA-256 `7cdbb17a3ae468b4ed88e0c5ea070d6d3b63381e2fac1c48c052bd6f00ed3255` |
| Branch | `river-test29` = river26 + 12 commits ([patches](../../../src/patches/river-test29/)): earpiece cap, AW8691 vibration, MMC5603 compass, TMD3702 light/proximity, board thermistors |
| Command line | only `qcom_stats` blacklisted: the new drivers load by themselves at boot |

## 2. Reviews

Code and hardware safety: both "safe to try with plan", unattended OK. The motor cannot run by
itself: feedbackd marks vibrators by exact input name (`aw8695-haptics`), this one is `aw8691`, and
the driver never plays without an FF play. No buzz is run unattended (a crash mid-buzz could leave
the motor running). Open for daily use, not for tonight: iio-sensor-proxy will likely read
proximity as "near" (no near-level property): fix before installing.

## 3. Allowed actions

1. Module folder to a new `/usr/lib/modules/7.1.3-river29-g8437cb0261ec/` (sum checked).
2. RAM boot by the hands-free route.
3. Reads: release and cmdline; the eight modules loaded; dmesg lines of each driver; iio devices
   (tmd3702, mmc5603); thermal zones; MPP2/MPP4 mode (single PMIC register reads, must be analog
   input); the aw8691 event node's udev properties (no FEEDBACKD_TYPE) and that no process holds it;
   iio-sensor-proxy state; remoteprocs; card components and the earpiece cap; cameras listed; touch.
   Again after 10 minutes idle.
4. If anything misbehaves: `rmmod aw8695` (holds the motor in reset). Then reboot to river26.

## 4. Stop (reboot to river26, report)

Oops/BUG/WARN; "Play time limit" or anyone holding the haptics node; FEEDBACKD_TYPE=vibra; an MPP
not in input mode; a board zone above 60 °C or climbing at idle; a remoteproc crash; an unexpected
reset; battery under 3.7 V.

## 5. Approval

Approved by Alexander on 2026-12-12 in chat: "hmm, can you please boot it if it doesn't give
errors?" and "Yes, you can buzz and boot". (Buzzing is allowed by him but not done unattended, per
the hardware review.)

## 6. Outcome

Booted; every driver loaded by itself and every check passed, except the stop
"anyone holding the haptics node": hkdm (the hotkey daemon) had it open for reading keys. Harmless,
but stopped as written: rmmod aw8695, back to river26 ([log](../logs/2026-12-12-river29.txt)).
