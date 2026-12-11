# Approval sheet: river18 (rotation sensor, first read)

Rule: [README.md](README.md) and the lab's safety rules. This sheet covers only what is listed here.

## 1. The kernel

| | |
| --- | --- |
| Release | `7.1.3-river18-g2c9d19987d8e` |
| Boot image | `artifacts/river/river18/ramboot-7.1.3-river18-g2c9d19987d8e.img`, SHA-256 `81213ff4ba897ff65e1f3bb543e5de2e5af55de067bf9b105d19573c7260f963` |
| Module archive | `artifacts/river/river18/modules-7.1.3-river18-g2c9d19987d8e.tar`, SHA-256 `061fda0ed11473aef27494a5cbb77b182122050298eea89bf07295e122d7705f` |
| Branch | `river-test18` = river15 + 2 commits ([patches](../../../src/patches/river-test18/)) |
| Command line | `modprobe.blacklist=qcom_stats,spi_gpio,st_lsm6dsx,st_lsm6dsx_spi,st_lsm6dsx_i2c` |

Never boot any other river18 image (an earlier build lacked `st_lsm6dsx_i2c` in its blacklist).

## 2. What is new, and the review

The accelerometer and gyroscope LSM6DSM on a bit-banged SPI bus (`spi-gpio`) on GPIO 20-23:
MOSI 20, MISO 21 (pull-up), CS 22, clock 23; 2 mA drive; 1 MHz; no interrupt. The pins are
touched only when `spi_gpio` is loaded. River15 (2026-12-11) showed Linux can claim these four
pins with no reset and the ADSP still running. One small fix in `spi-gpio` parks the clock at its
idle level before the first transfer. Review: "safe to try with plan".

**Known risk, accepted by approving:** whether the sensor's 1.8 V I/O supply is on under Linux is
not known (no sensor rail is proven yet). If it were off, the driven CS, clock and MOSI lines
would feed a little current into an unpowered chip. The 2 mA drive limits that; the first read
(WHO_AM_I) shows at once whether the chip answers, and on garbage the test stops.

## 3. Allowed actions (only these)

1. Copy the module archive to `/tmp`, check its SHA-256 against `artifacts/SHA256SUMS`, unpack it
   to `/usr/lib/modules/7.1.3-river18-g2c9d19987d8e/` (a new folder; refused if it exists),
   delete the archive.
2. Boot this kernel by the hands-free route (`reboot bootloader`, `fastboot boot` of the
   force-fastboot lk2nd, `fastboot boot` of the image above after checking its SHA-256).
3. `modprobe spi_gpio` alone; check that only `spi_gpio` and `spi_bitbang` loaded, the SPI device
   exists with no driver bound, no pin error, the ADSP still running.
4. `modprobe st_lsm6dsx_spi` by name, once.
5. With the phone lying still (as it rests on the desk): read `in_accel_{x,y,z}_raw`,
   `in_accel_scale` and the gyro raw values about 5 times.
6. `rmmod st_lsm6dsx_spi st_lsm6dsx spi_gpio`, then reboot to Nura's kernel right away (unloading
   does not release the pins; a reset does).
- Reads: `dmesg`, `lsmod`, `/proc/interrupts`, `/sys` (including `/sys/bus/spi`,
  `/sys/bus/iio`), the ADSP remoteproc state, `uptime`, battery voltage; copying logs back.
- Then `scripts/river-apply-fixes.sh --check`.

## 4. Pass criteria

- WHO_AM_I accepted: no "unsupported whoami" or "failed to read whoami"; the driver link ends in
  `st_lsm6dsx_spi`; IIO devices `lsm6dsm_accel` and `lsm6dsm_gyro` appear.
- One axis reads about 9.8 m/s² (raw × scale), the other two near 0, stable over the reads;
  gyro raw near 0.

## 5. Not covered (a fresh yes each time)

Any other pin order, SPI mode, speed or pull; the interrupt line (GPIO 42); any write to the
sensor beyond what the driver does on probe; `iio-sensor-proxy`; anything not listed above.

## 6. Stop conditions (stop, reboot to Nura's kernel at once, report)

- `st_lsm6dsx_spi` loaded by `modprobe spi_gpio` (it must not autoload).
- A WHO_AM_I other than 0x6a (0x00 and 0xff included), or a failed read.
- A pin error on GPIO 20-23 (-EBUSY, "could not request").
- An ADSP crash or state change.
- An unexpected reset or hang; any Oops, BUG, WARN, SError, external abort.
- Battery below 3.6 V at rest.

Garbage means re-examining the wiring on the desk, never trying pin orders on the phone.

## 7. Way back

Any reboot returns to Nura's kernel (RAM boot). Undo the module folder:
`sudo rm -r /usr/lib/modules/7.1.3-river18-g2c9d19987d8e`.

## 8. Approval

Approved by Alexander on 2026-12-11 in chat: "yes, I approve" (river9b, river17b and river18 were offered together).

Run after the river17b stop approved by Alexander on 2026-12-11 in chat: "yes, I approve river17c, run both".

Run 2 (the same steps, phone flat and screen up, for the axis signs) asked by Alexander on 2026-12-11
in chat: "the phone is flat now, screen up, read it again".

Run 3 (the same steps, phone upright in portrait, top edge up) asked by Alexander on 2026-12-11
in chat: "phone is upright now, top edge up, read it again".
