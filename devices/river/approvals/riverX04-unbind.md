# River X04 silent FM disconnect test

Independent follow-up to the [X04 sleep check](riverX04.md). Reuse the verified
image and installed modules. No system file replacement, firmware restart,
speaker, audio routing, recording, suspend or flash.

| Item | Value |
| --- | --- |
| Release | `7.1.3-riverX04-g6a644246c355` |
| RAM boot SHA-256 | `d60164cf45b022065460c85859d4352ae33df79f51c9bbc906e1f191d04250a1` |
| Module archive SHA-256 | `c8a6530df0d0adc3de41d5e2269035c0aeef1056972083ac1ea666769045346a` |

## Approval

On 2026-12-13 Alexander replied “Keep working then” to the request for the
silent hardware disconnect test. This run is limited to the FM driver.

## Actions

1. Verify the backup, X04 files, installed receiver module, USB path and
   power. Require USB, estimated voltage at least 3.80 V and temperature
   at most 42 C. Check river29 and no failed services. Use the [same RAM
   boot commands](riverX04.md) starting with
   `sudo systemctl reboot --reboot-argument=bootloader`. Skip installation.
2. Confirm X04, check the kernel log and run `sudo modprobe radio_wcnss_fm`.
   Read driver stats and discover the V4L2 node belonging to APPS_FM.
3. Run `sudo python3 -I tests/river-fm-driver/disconnect.py --unbind`
   via SSH with the reviewed source passed in memory. Tune 97.7 MHz and
   block on an RDS read. Only after checking the reader and driver identity,
   write the APPS_FM device name once to the FM driver's sysfs `unbind`.
   Require the read to exit with ENODEV, the old descriptor to report
   disconnect and the old node to disappear. Close old handles.
4. Write the same device name once to that driver's `bind`. Rediscover
   the node, retune with a new handle and verify delayed receiver shutdown.
   Run `v4l2-compliance -d <rediscovered-node>` and expect 48/48 with no
   warnings. Check for kernel warnings, then `sudo modprobe -r radio_wcnss_fm`.
5. Stop on unexpected data instead of a blocked read, warning, timeout,
   reset, incorrect binding, failed check, USB loss, estimated voltage below
   3.75 V, two raw samples below 3.55 V or temperature above 42 C.
   On completion or failure return with `sudo systemctl reboot` on X04,
   `fastboot continue` in lk2nd or `fastboot reboot` in Motorola fastboot.
   Verify river29 and zero failed services. No automatic retry.

## Test source

The X04 run used the original revision of the [disconnect test](../../../tests/river-fm-driver/disconnect.py), SHA-256
`71daec7b700381cb147cd8bdb9bee47c72cb9cfc86f3465df9adcf906c04dbb0`.
The only sysfs writes are to `/sys/bus/rpmsg/drivers/radio-wcnss-fm/unbind`
and `/sys/bus/rpmsg/drivers/radio-wcnss-fm/bind`. Require a single matching
APPS_FM channel. Run under an outer timeout of 60 seconds. Do not assume
the old device number will be reused.

## Outcome

The blocked read and old-handle disconnect passed in 19 ms. The node
returned after rebind, but the next firmware enable timed out. The run
stopped before compliance and River returned to river29. This run is
closed. See the [disconnect log](../logs/2026-12-13-riverX04-unbind.txt).
