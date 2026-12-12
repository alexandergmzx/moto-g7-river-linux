# Approval sheet: river28 (light/proximity sensor TMD3702), can run with nobody at the desk

Rule: [README.md](README.md) and the lab's safety rules. Prepared during the night of 2026-12-12.

## 1. The kernel

| | |
| --- | --- |
| Release | `7.1.3-river28-g15ce4e2f4917` |
| Boot image | `artifacts/river/river28/ramboot-7.1.3-river28-g15ce4e2f4917.img`, SHA-256 `5f3c2d4d637e6bbb52cf720011edf3fc4926e126cfc55ff721fd6d97b21d239e` |
| Module archive | `artifacts/river/river28/modules-7.1.3-river28-g15ce4e2f4917.tar`, SHA-256 `521df6f07053b7f306a2cb85ed6e0e9614367c8a03cc2021e8494f21154435f2` |
| Branch | `river-light` (= river27 + 2 commits, [patches](../../../src/patches/river-test28/)): a new polled IIO driver for the ams TMD3702, written from its datasheet (probe writes nothing unless the ID is 0x10; CFG1 bit 5 set so the VCSEL is not driven at double current; the chip sleeps between reads), and its node at 0x49 on the compass's bit-banged I2C |
| Command line | `modprobe.blacklist=qcom_stats,aw8695,i2c_gpio,mmc5633,tmd3702` |
| Test file | `artifacts/river/river28/test-files/lt-test.sh` (sum in `artifacts/SHA256SUMS`) |

## 2. Review

Combined code and hardware-safety review "safe to try with plan", unattended OK: no IRQ, no
regulators, no charger/QG/partition access, only address 0x49; GPIO 14/15 do not overlap the IMU;
river27 already proved the bus with the ADSP unaffected. Its plan items are in the script:
iio-sensor-proxy stopped for the test, exact torch and backlight values, a trap that turns the
torch off and puts the backlight back on any exit.

## 3. Allowed actions

1. Module folder to a new `/usr/lib/modules/7.1.3-river28-g15ce4e2f4917/` (sum checked).
2. RAM boot by the hands-free route.
3. `lt-test.sh` as root: stop iio-sensor-proxy; `modprobe i2c_gpio`, `modprobe tmd3702`;
   proximity 20 reads at rest; ALS reads; backlight set to 1, 1/4, 1/2 and full of 4095 (1 s
   each, 3 reads), then back to its value; torch (white:flash) off / 255 (100 mA, proven in
   river1) for about 4 s / off, 3 ALS reads each and one proximity read with the torch on;
   unload both modules, start iio-sensor-proxy, restore torch and backlight.
4. Reboot to river26 (the default).

## 4. Stop

Probe error (-6, -110, wrong ID); values pinned at 0 or 65535; any i2c, Oops/BUG/WARN line;
ADSP state change; unexpected reset (no retry); battery under 3.7 V.

## 5. Approval

Not yet approved. (Held back on 2026-12-12: the overnight plan named the light sensor only as
part of river27, and a general "be proactive" message is not a sheet approval.)
