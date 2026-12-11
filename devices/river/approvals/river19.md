# Approval sheet: river19 (rotation sensor with its mount matrix)

Rule: [README.md](README.md) and the lab's safety rules. This sheet covers only what is listed here.

## 1. The kernel

| | |
| --- | --- |
| Release | `7.1.3-river19-g60fe411ffedf` |
| Boot image | `artifacts/river/river19/ramboot-7.1.3-river19-g60fe411ffedf.img`, SHA-256 `e8ca03ec0abceea839e9a7c71e2c50b918c65f346f78d0d86d8a6e23551afc58` |
| Module archive | `artifacts/river/river19/modules-7.1.3-river19-g60fe411ffedf.tar`, SHA-256 `1c4b1f74c032f6b469b0d5d433f47b668a044eb355f86d27ed39a11765dd4622` |
| Branch | `river-test19` = river18 + 1 commit ([patches](../../../src/patches/river-test19/)) |
| Command line | `modprobe.blacklist=qcom_stats,spi_gpio,st_lsm6dsx,st_lsm6dsx_spi,st_lsm6dsx_i2c` |

## 2. What is new, and the review

River18 plus one device-tree property: the IMU's `mount-matrix` ("-1,0,0; 0,1,0; 0,0,-1"),
measured from two reads Alexander set up on 2026-12-11 (upright: +1 g on Y; flat, screen up:
-1 g on Z; [log](../logs/2026-12-11-river18-imu.txt)). Bus, pins, speed and driver are as in
river18, which passed three times. No interrupt line yet: iio-sensor-proxy polls the raw values
(`iio-poll-accel` in its udev rules), so none is needed for rotation.
Review: REVIEW.

## 3. Allowed actions (only these)

1. Copy the module archive to `/tmp`, check its SHA-256 against `artifacts/SHA256SUMS`, unpack it
   to `/usr/lib/modules/7.1.3-river19-g60fe411ffedf/` (a new folder; refused if it exists), delete the archive.
2. Boot this kernel by the hands-free route (`reboot bootloader`, `fastboot boot` of the
   force-fastboot lk2nd, `fastboot boot` of the image above after checking its SHA-256).
3. `modprobe spi_gpio`, then `modprobe st_lsm6dsx_spi`, by name, once each.
4. Reads: `in_accel_mount_matrix`, `in_anglvel_mount_matrix`, the raw values and scales; `dmesg`,
   `lsmod`, `/proc/interrupts`, `/sys`, the remoteproc states, battery voltage.
5. `systemctl start iio-sensor-proxy` (a system service already installed; it only reads) if udev
   has not started it, `systemctl status iio-sensor-proxy`, and `timeout 20 monitor-sensor`
   (read only), as the phone lies.
6. **Part B, only when Alexander says he is at the desk:** `monitor-sensor` while he turns the phone
   (portrait, both landscapes, upside down) and watches Phosh rotate; screenshots are not needed.
7. `systemctl stop iio-sensor-proxy`, `rmmod st_lsm6dsx_spi st_lsm6dsx spi_gpio`, reboot to Nura's
   own kernel; then `scripts/river-apply-fixes.sh --check`.

## 4. Pass criteria

- Part A: `in_accel_mount_matrix` reads `-1, 0, 0; 0, 1, 0; 0, 0, -1`; the raw values as in river18;
  iio-sensor-proxy reports "Has accelerometer" and an orientation that fits how the phone lies
  (lying flat it may report either "normal" or its last orientation; leaning on its long edge,
  a landscape one).
- Part B: monitor-sensor reports normal, left-up, right-up and bottom-up as Alexander turns the
  phone, and Phosh follows within about 2 s each time.

## 5. Not covered (a fresh yes each time)

The interrupt line (GPIO 42); any other pin order, speed or pull; installing or changing any
package or installed file (no udev rule, no hwdb entry); anything not listed above.

## 6. Stop conditions (stop, reboot to Nura's kernel at once, report)

- `st_lsm6dsx_spi` loaded by `modprobe spi_gpio`; a WHO_AM_I failure; a pin error on GPIO 20-23.
- An ADSP crash or state change; an unexpected reset or hang; any Oops, BUG, WARN, SError
  (the known `pclk0` boot warning excepted).
- A mount matrix other than the one above.
- Battery below 3.6 V at rest.

## 7. Way back

Any reboot returns to Nura's kernel (RAM boot). Undo the module folder:
`sudo rm -r /usr/lib/modules/7.1.3-river19-g60fe411ffedf`.

## 8. Approval

Not offered: superseded by [river19b](river19b.md) (the review found the matrix sign would turn
Phosh 180 deg; see there).
