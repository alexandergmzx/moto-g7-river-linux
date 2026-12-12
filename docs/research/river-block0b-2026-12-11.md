# River: test kernels for cameras and sensors (2026-12-11)

Local test work, not code or text for submission. Built and reviewed on the desktop; nothing
ran on the phone. Files and sums under `artifacts/river/river<N>/`, patches under `src/patches/`.

| Kernel | Verdict |
| --- | --- |
| B2: front camera S5K4H7 (river13) | safe-to-try-with-plan |
| D1: magnetometer MMC5603 over bit-banged I2C (river14) | safe-to-try-with-plan |
| D2: GPIO 20-23 pin-claim test (river15) | needs-fixes-first |

**river15 after its review:** the reviewer found that this kernel's TLMM driver drops the
hog's `function = gpio`, so the pins would never be claimed. The main session cherry-picked
`981aefd53b3c` "pinctrl: qcom: Register functions before enabling pinctrl" (Alexandre MINETTE,
from msm8953-mainline `barni2000/7.3/develop`) and rebuilt it as `7.1.3-river15-ga49892903fcf`;
that change went to a separate re-review (below, when done).

## B2: front camera S5K4H7 (river13)

### Report

TASK B2 done on the desktop only. I made branch river-test13 from river-camera-src in a new worktree and cherry-picked river-test12's 1195dad63f45 (it became 523f7a4dcc1a). Then I added one LOCAL TEST dts commit, 513bf05ad1e3, with only the front camera from Val Packett's 4f8f847cb5c6:
- the GPIO 50 VANA fixed regulator (2.8 V, vin pm8953_l22), without regulator-always-on;
- pin states for GPIO 50 and GPIO 132. The node names were changed to this dts's "-state" style; the labels are Val's;
- the camss port@2 endpoint: CSIPHY2, clock-lanes 7, data-lanes 0-3, as Val wrote;
- s5k4h7yx@10 on cci_i2c0: vdda from the GPIO 50 switch, vddd L23, vddio L6; MCLK1 at 24 MHz; reset GPIO 132 active low; pinctrl mclk1 plus GPIO 132; orientation 0, rotation 90; data-lanes 1-4; link-frequencies 600 MHz with Val's FIXME.

Nothing else was added: no S5K5E9, no main camera, no interrupts, and nothing touches pm8953_s4. The decompiled dtb shows the nodes as intended, with no always-on on the camera rail.

The kernel was built with build-test-kernel.sh and -m VIDEO_S5K4H7YX (Kconfig line 818 on the branch). The result was rc=0, release 7.1.3-river13-g513bf05ad1e3. olddefconfig kept VIDEO_S5K4H7YX=m (.config:3755), VIDEO_QCOM_CAMSS=m, I2C_QCOM_CCI=m and V4L2_CCI_I2C=m.

The image to use is the one I built by hand with river-ramboot-image.sh into out-river13/img-test. It has --blacklist "qcom_stats,s5k4h7yx" and the same --cmdline and --extra as the build script, so the sensor module loads only when named. The default image in out-river13/img blacklists only qcom_stats: do not use it.

I also made a modules tarball for the copy step. I wrote a desktop converter that unpacks the MIPI-packed RAW10 frame, does a half-size GRBG demosaic, grey-world white balance and gamma, and writes PNGs: \<SCRATCH>/b2/tools/raw10-to-png.py. I tested it on a synthetic 3264x2448 GRBG frame: the colours came out where they were drawn.

The main repo and its artifacts/ folder were not touched (git status is clean), and no other kernel branch was changed. No fastboot, adb, ssh, scp or ping was run.

Commits:

- 523f7a4dcc1a LOCAL TEST ONLY: river: enable CAMSS and CCI without sensors (cherry-pick of river-test12 1195dad63f45; wiring from Val Packett's 4f8f847cb5c6)
- 513bf05ad1e3 LOCAL TEST ONLY: river: front camera S5K4H7 on CCI0 and CSIPHY2 (wiring from Val Packett's commit 4f8f847cb5c6 on msm8953-mainline PR #239, regulator-always-on dropped; driver: Luca Weiss's WIP s5k4h7yx, PR #239 b02a266ffad9, already on the branch as 364549f27f17)

### What it does to the hardware

None performed: the phone was not contacted. Below is what river13 would do, from the source. "s5k" means drivers/media/i2c/s5k4h7yx.c on the branch.

AT BOOT, before the module is loaded. This is new compared with river12.
- The built-in fixed regulator (CONFIG_REGULATOR_FIXED_VOLTAGE=y) probes vreg_cam_front_wide_vana_2p8.
- It applies the GPIO 50 pin state: gpio function, 2 mA, no bias.
- Because regulator-boot-on is not set, it requests GPIO 50 as output low (drivers/regulator/fixed.c:295-298). VANA is off and L22 is not enabled.
- GPIO 132 and GPIO 27 are not touched until the sensor module probes.
- CAMSS and CCI behave as in river12: nothing is powered and nothing is sent on CCI at probe.

AT `modprobe s5k4h7yx` (probe, s5k:942-1022):
1. The driver core applies the sensor's default pinctrl. GPIO 27 goes to the cam_mclk function with no clock yet (msm8953.dtsi:1189-1194). GPIO 132 goes to gpio function, 2 mA, no bias.
2. The reset GPIO is requested as GPIOD_OUT_LOW (logical "deasserted"). With ACTIVE_LOW this drives GPIO 132 physically HIGH while VANA and VDIG are still off; VIO (L6) is always on (s5k:681-683).
3. MCLK1 is looked up. The rate must be exactly 24 MHz or probe fails with "inclk frequency mismatch" (s5k:691-701; S5K4H7YX_INCLK_RATE s5k:52). assigned-clock-rates sets it to 24 MHz.
4. Supplies vdda, vddio and vddd are looked up (s5k:97-101, 703-710).
5. The endpoint must be CSI-2 D-PHY with exactly 4 data lanes (s5k:722-733) and list 600 MHz (s5k:743-747). No hardware action.
6. Power on (s5k:781-811, called at s5k:970):
   a. Reset asserted, GPIO 132 low (:787). Wait 10-10.1 ms (:789).
   b. regulator_bulk_enable of vdda, vddio and vddd (:791). These are enabled concurrently through async_schedule, with no guaranteed order (drivers/regulator/core.c:5391-5403):
      - vdda: L22 2.8 V is enabled, then GPIO 50 goes high. No startup delay is set.
      - vddd: L23 1.2 V.
      - vddio: L6 1.8 V, which is already always on.
   c. Wait 10-10.1 ms (:798).
   d. Reset released, GPIO 132 high (:800). Wait 8-8.1 ms (:802).
   e. MCLK1 24 MHz on (:804). Note that the clock starts AFTER reset is released. Wait 15-15.1 ms (:810).
   Total about 43 ms.
7. Chip ID (s5k:977, detect at s5k:644-660):
   - One CCI read at address 0x10 on cci_i2c0: 16-bit register 0x0000 (S5K4H7YX_REG_CHIP_ID, CCI_REG16, s5k:23), 2 bytes. Expected 0x487b (s5k:24).
   - On a mismatch it logs "chip id mismatch: 487b!=<value>" (s5k:655), returns -ENXIO, logs "failed to find sensor: -6" (s5k:979) and powers off.
   - On a bus error it logs "failed to find sensor: <errno>".
   - On success the driver prints nothing.
8. No register writes at probe:
   - init_controls only builds V4L2 controls (s5k:850-934).
   - v4l2_async_register_subdev_sensor (s5k:1005) lets camss create the immutable sensor-to-CSIPHY2 link (camss.c:4786-4788) and the /dev/v4l-subdev nodes (camss.c:4795).
   - It does not stream at probe.
9. pm_runtime_set_active, enable and idle (s5k:1012-1014). Runtime suspend runs power_off at once; there is no autosuspend delay. Power off (s5k:828-840):
   - MCLK off (:833);
   - reset asserted, GPIO 132 low (:835);
   - regulator_bulk_disable runs in reverse order: vddd (L23) off, vddio (L6 stays on, always on), vdda (GPIO 50 low, L22 off) (:837; core.c:5447).
   After probe the sensor is unpowered, with reset held low.

ONLY WHEN STREAMING (VIDIOC_STREAMON on msm_vfe0_video0, s_stream at s5k:607-636):
- Power on as in step 6.
- Writes the mode_3264x2448 table, about 70 CCI_REG8 writes: standby, analog and PLL setup, frame and line length (s5k:151-241; written at :561).
- __v4l2_ctrl_handler_setup (:569) then writes, through the group hold at 0x0104 (s5k:283-302):
  - LPFR at 0x0340 = 2954 (vblank 506 + 2448);
  - exposure at 0x0202, default 0x0648;
  - analog gain at 0x0204, default 0.
- Wait 7.4-8 ms (:576), then 0x0100 = 0x01, stream on (:579).
- On STREAMOFF: 0x0100 = 0x00 (:596-597), then pm_runtime_put, which powers off as in step 9 (:623-624).
- CSIPHY2, CSID, ISPIF and VFE are powered by camss only while streaming.
- The VFE caps the pixel rate it uses to link_freq*2*lanes/bpp = 480 Mpix/s (camss-vfe.c:941-965). The driver's 619.2 MHz pclk is a FIXME (s5k:246-251).

### Test steps (as proposed; see the review)

```text
Each step needs Alexander's yes, or a river13 approval sheet if the standing yes is in force. The battery must be at or above 3.6 V. Run river12's platform check first if it has not been done.

1. Module folder (new folder only):
   - Copy <SCRATCH>/out-river13/modules-7.1.3-river13-g513bf05ad1e3.tar (after Alexander has filed it under artifacts/river/river13/ and recorded its sha256 bd82ce7a…) to the phone's /tmp.
   - On the phone: check `sha256sum`, then `sudo tar -C /usr/lib/modules --no-same-owner -xf /tmp/modules-7.1.3-river13-g513bf05ad1e3.tar`, then `rm` the tar.
   - Undo: `sudo rm -r /usr/lib/modules/7.1.3-river13-g513bf05ad1e3`.

2. Boot:
   - `sudo reboot bootloader`, then `fastboot boot` the lk2nd forcefastboot image (getvar lk2nd:version 23.1).
   - Then `fastboot boot` the img-test ramboot-7.1.3-river13-g513bf05ad1e3.img, sha256 dd13b396…

3. Reads, no hardware change:
   a. `uname -r` = 7.1.3-river13-g513bf05ad1e3. `cat /proc/cmdline` contains modprobe.blacklist=qcom_stats,s5k4h7yx.
   b. `lsmod | grep -E 'qcom_camss|i2c_qcom_cci|s5k4h7yx'` shows camss and cci, and NOT s5k4h7yx.
   c. `dmesg | grep -iE 'camss|cci|csid|csiphy|ispif|vfe|s5k'` shows no "CCI reset timeout" and no probe error.
   d. Two Qualcomm-CCI adapters: `for a in /sys/bus/i2c/devices/i2c-*; do echo "$a $(cat $a/name)"; done`. Also `ls /sys/bus/i2c/devices/ | grep 0010` shows the client N-0010 on the first CCI bus.
   e. `ls /dev/media0 /dev/video*`. The msm_vfe video nodes exist.
      - This DIFFERS from river12: the msm_csiphy, csid, ispif and vfe subdev nodes (/dev/v4l-subdev*) appear only once the sensor binds, because camss registers them in its async-complete callback (camss.c:4795 versus media_device_register at camss.c:5018).
      - So `cat /sys/class/video4linux/*/name` lists only the msm_vfe*_video* nodes before the modprobe.
   f. Rails off: `sudo grep -E 'cam_front|l22|l23' /sys/kernel/debug/regulator/regulator_summary`. vreg_cam_front_wide_vana_2p8, l22 and l23 show use 0 and disabled. This is a regulator debugfs read, not gpio or pinctrl.
   g. Display and touch still work.

4. `sudo modprobe s5k4h7yx`, then `dmesg | tail -30`.
   - The driver prints nothing on success. The chip-ID line appears only on failure: "chip id mismatch: 487b!=XXXX" or "failed to find sensor: <err>".
   - PASS when all of these hold:
     - none of those lines appear;
     - `ls /sys/bus/i2c/drivers/s5k4h7yx/` shows N-0010;
     - /dev/v4l-subdev* nodes now exist and `cat /sys/class/video4linux/*/name` includes "s5k4h7yx N-0010";
     - step 3f again shows VANA, L22 and L23 off (runtime suspend after probe).
   - STOP on a mismatch or a CCI timeout. Do not try other addresses or reload in a loop; report the value.

5. After decision 4 (v4l-utils and libcamera-tools installed):
   a. `media-ctl -d /dev/media0 -p`. It shows "s5k4h7yx N-0010" pad 0 with an ENABLED, IMMUTABLE link to msm_csiphy2:0, and the format SGRBG10_1X10/3264x2448.
   b. Set `S=$(media-ctl -d /dev/media0 -p | grep -o 's5k4h7yx [0-9]*-0010' | head -1)`, then:
      `media-ctl -d /dev/media0 -l '"msm_csiphy2":1->"msm_csid0":0[1],"msm_csid0":1->"msm_ispif0":0[1],"msm_ispif0":1->"msm_vfe0_rdi0":0[1]'`
   c. `media-ctl -d /dev/media0 -V "\"$S\":0[fmt:SGRBG10_1X10/3264x2448 field:none],\"msm_csiphy2\":0[fmt:SGRBG10_1X10/3264x2448],\"msm_csid0\":0[fmt:SGRBG10_1X10/3264x2448],\"msm_ispif0\":0[fmt:SGRBG10_1X10/3264x2448],\"msm_vfe0_rdi0\":0[fmt:SGRBG10_1X10/3264x2448]"`
   d. `V=$(media-ctl -d /dev/media0 -e msm_vfe0_video0)`, then `v4l2-ctl -d $V --set-fmt-video=width=3264,height=2448,pixelformat=pgAA` and `v4l2-ctl -d $V --get-fmt-video`. Note "Bytes per Line": 4080 is expected.
   e. Capture: `timeout 20 v4l2-ctl -d $V --stream-mmap --stream-skip=4 --stream-count=1 --stream-to=/tmp/front.raw`, then `ls -l /tmp/front.raw`. Expected size: bytesperline x 2448 = 9,987,840 bytes.
      If the frame is black, try one more capture after `v4l2-ctl -d /dev/v4l-subdevX --set-ctrl analogue_gain=128` (the sensor's subdev). The value is cached and written only at stream start; the gain register scale is not verified.
   f. Right after the capture: `dmesg | tail -50`, then the step 3f regulator read. VANA, L22 and L23 must be off again.
   g. Optionally `cam -l` and `cam -c1 -C1 -F/tmp/cam-#.raw`, only if step e passed.

6. Desktop:
   - Copy /tmp/front.raw from the phone into <SCRATCH>/b2/frames/.
   - Run `python3 -I <SCRATCH>/b2/tools/raw10-to-png.py <SCRATCH>/b2/frames/front.raw 3264 2448 <SCRATCH>/b2/frames/front --stride 4080` (use the bytesperline from step 5d).
   - This writes front-rgb.png (1632x1224, half-size GRBG demosaic, black level 64, grey world, gamma 2.2) and front-gray.png (the raw mosaic, full size). It also prints per-channel min, max and mean, and the share of clipped and black pixels, so the frame can be judged from the file.
   - If the colours look swapped, try --order RGGB, BGGR or GBRG. Try --rotate 90 or 270 to find the upright orientation (PIL rotates counter-clockwise).
   - Then the PNG is checked by eye.

PASS criteria:
- the sensor binds, with no chip-ID error;
- the media graph is complete;
- one frame of the full expected size, whose content is not constant (the per-channel spread is greater than noise);
- no CSID, CSIPHY, ISPIF or VFE error lines;
- after the test, VANA (GPIO 50 switch), L22 and L23 show use 0 and disabled.

STOP conditions, then stop and report:
- chip id mismatch, CCI timeouts, or a "failed to find sensor" error;
- repeating CSID, CSIPHY, ISPIF or VFE errors (an error storm: the same error more than about 10 times, or dmesg growing quickly), an IOMMU fault, or v4l2-ctl timing out with no frame;
- any reset or hang, or a display or touch regression;
- battery below 3.6 V;
- the rails still enabled after the stream stops. In that case run `sudo rmmod s5k4h7yx`, which powers off in remove (s5k:1023-1037), and reboot.

End of session: run `sudo rmmod s5k4h7yx` (optional), then reboot to Nura's own kernel. Nothing is written to /boot or to partitions.
```

### Open issues

- The driver logs nothing on a successful chip-ID read: pass is judged from the device binding and the new subdev nodes, not from a dmesg line.
- In river13, /dev/v4l-subdev* nodes appear only after the sensor binds (camss.c:4795 vs :5018), so river12's read 3 (csiphy/csid names in /sys/class/video4linux) does not apply before the modprobe.
- From the driver request until power_on, GPIO 132 (reset) is driven high while VANA and VDIG are off; VIO (L6) is already on, so the risk is low (s5k4h7yx.c:681-683 then :787). MCLK starts after reset is released (:800-804). Val reports the driver working with this order.
- regulator_bulk_enable switches vdda, vddio and vddd on concurrently (core.c:5391-5403), so there is no guaranteed VANA/VDIG order.
- Link frequency 600 MHz is Val's FIXME. The driver's pclk of 619.2 MHz and its blanking values are marked FIXME (s5k4h7yx.c:246-251); the VFE caps the pixel rate it uses to 480 Mpix/s (camss-vfe.c:941-965). Frame timing and frame rate are unverified.
- The default analog gain is 0 and the gain register scale is unknown, so the first frame may be dark.
- The Bayer order GRBG is assumed from the driver (no flip, 0x0101=0). The sign of rotation 90 against Android's mount angle 270 is to be checked on the frame.
- With this dts, GPIO 50 is now driven low at boot by the built-in fixed regulator; river12 left it untouched. The S5K5E9 will share this rail in B3.
- No DT binding exists for samsung,s5k4h7yx, and dtbs_check was not run.
- The pin state node names use the dts's -state suffix instead of Val's underscore names; the labels are unchanged.
- The image and module tar are only in the scratch folder. Alexander needs to file them under artifacts/river/river13/ and record their SHA-256 sums; I did not write to artifacts/.
- Only the img-test image blacklists s5k4h7yx. The script's default image in out-river13/img must not be used, or the sensor autoloads at boot.
- Pre-existing driver issue: s_ctrl treats a -EINVAL from pm_runtime_get_if_in_use as 'powered' (s5k4h7yx.c:368). It is not reached at probe.

### Review: safe-to-try-with-plan

| Finding | Severity |
| --- | --- |
| Step 3f, repeated in step 4, step 5f and the PASS criteria, says regulator_summary will show VANA, L22 and L23 as 'use 0 and disabled'. regulator_summary has no enabled/disabled column, so the 'disabled' half cannot be read as written. Only the use count can. | minor |
| From the moment the reset GPIO is requested until power_on runs, the driver drives GPIO 132 physically high (reset deasserted) while VANA and VDIG are still off. If probe fails after that request but before power_on (inclk mismatch, regulator_bulk_get error, endpoint or link-frequency mismatch), devm frees the GPIO and the line stays an output-high, with the sensor's analog and digital rails off, until something else drives it. VIO (L6, always-on, 1.8 V) is up, so the I/O pin domain is powered and the risk is low. Still, a 'HW configuration is not supported' line after the modprobe should also count as a stop condition. | minor |
| The driver starts MCLK only after it releases reset. Many Samsung sensors expect INCK running before XSHUTDOWN rises. If that applies here, the risk is a failed chip-ID read, not harm. The test steps already stop on a chip-ID mismatch or a failure to find the sensor, so no change is needed beyond knowing this is a possible cause. | minor |
| Step 5e's gain retry says to use /dev/v4l-subdevX without saying how to find X. | minor |
| Steps 3f/4/5f assume debugfs is mounted at /sys/kernel/debug on Nura. If it is not, the rail check returns nothing. A read-only fallback is the sysfs 'state' attribute, which works without debugfs. | minor |
| W=1 rebuild of drivers/media/i2c (my own O= dir, using a copy of their .config) gives rc=0. The only warning is a pre-existing kernel-doc warning in the WIP driver, the same one B0 recorded. The river dtb rebuilt with W=1 prints only the DTC line and is byte-identical to theirs. | minor |

No blockers. I checked these against their worktree and outputs (read-only there; my own files are under \<SCRATCH>/b2-front-camera-review/). No phone was contacted.

- **DTS against Val's commit.** Commit 513bf05ad1e3 matches src/patches/camera-upstream/pr239-4f8f847cb5c6.patch:18-31, 57-63, 77-100 and 146-158:
  - GPIO 50 fixed regulator: 2.8 V, vin pm8953_l22, enable-active-high, and no regulator-always-on (Val has it at patch:33). The decompiled dtb node at river13.dts:3826-3837 has no always-on and no boot-on.
  - port@2: clock-lanes 7, data-lanes 0-3.
  - s5k4h7yx@10 on cci_i2c0: vdda/vddd/vddio from the GPIO 50 switch, L23 and L6; MCLK1 (clock 0x6c = GCC_CAMSS_MCLK1_CLK, 108); 24 MHz; reset GPIO 132 active-low, i.e. downstream's 'standby', driven high to run; pinctrl mclk1 (gpio27, msm8953.dtsi:1189-1194) plus gpio132; orientation 0, rotation 90; data-lanes 1-4; link-frequencies 600 MHz with the FIXME.
  - No S5K5E9 node and no main camera. GPIO 50 and 132 are outside the reserved ranges <0 4>, <96 4> (dts:569). Nothing touches pm8953_s4.
- **Nothing else from PR #239.** `git log river-custom..HEAD` holds only the four driver/binding commits (s5k4h7yx, s5k5e9, ov12a10, lc898217xc), the two LOCAL TEST Makefile/ov12a10 fixes, the CAMSS+CCI cherry-pick (dts +15) and the front-camera dts commit (+80). There is no charger or other PR #239 code. river-test12 is still 1195dad63f45 and river-camera-src is still 5cbf85a68252. The nura repo's git status is clean.
- **Driver at probe**, checked against the source:
  - reset is requested OUT_LOW at :681;
  - the clock must be exactly 24 MHz (:697);
  - the endpoint must have 4 lanes and list 600 MHz;
  - power_on (:781-811): reset asserted, 10 ms, bulk enable, 10 ms, reset released, 8 ms, MCLK on, 15 ms;
  - one CCI read of 16-bit register 0x0000, expecting 0x487b (:23-24, :644-660);
  - no register writes and no streaming at probe;
  - runtime idle (:1012-1014) powers the sensor off again through power_off (:828-840).
  The report's description is accurate.
- **Blacklist and autoload.** Only the header cmdline of img-test (sha256 dd13b396…, verified) has `modprobe.blacklist=qcom_stats,s5k4h7yx`; img (97bdf217…) has only qcom_stats. The two images' initramfs addon file lists are identical. modstage modules.alias:4561-4562 holds `of:N*T*Csamsung,s5k4h7yx` → s5k4h7yx, so without the blacklist udev would autoload it. No other module (s5k2xx etc.) matches that compatible.
- **Capture steps.**
  - Entity names follow camss-csiphy.c:25, camss-ispif.c:26 and camss-vfe.c:29/2153. msm8953 uses csiphy_res_8x96, which has 3 PHYs, so msm_csiphy2 exists.
  - RDI bytesperline alignment is 8 on CAMSS_8x53 (camss-vfe.c:2092-2107), so 4080 and 9,987,840 bytes are right.
  - The subdev nodes appearing only after the sensor binds is correct: camss.c:4795, registered after media_device_register at :5018.
  - Their converter ran cleanly here on a synthetic 64x48 frame.

Recommended small edits to the plan, none blocking:
1. In 3f/4/5f, add a read-only state check. For example: `for r in /sys/class/regulator/regulator.*; do printf '%s %s\n' "$(cat $r/name)" "$(cat $r/state 2>/dev/null)"; done | grep -E 'vreg_cam_front|^l2[23] '`. Expect 'disabled' for all three, and keep use 0 from regulator_summary.
2. Add 'HW configuration is not supported' and 'failed to power-on the sensor' to the step 4 stop lines.
3. In 5e, find the subdev with `media-ctl -d /dev/media0 -e "$S"`.

## D1: magnetometer MMC5603 over bit-banged I2C (river14)

### Report

I built test kernel river14 (D1: MMC5603 magnetometer on a bit-banged SSC I2C bus) on the desktop and made the test image. Nothing touched a phone. No tracked file in the repo changed and nothing went into artifacts/. The only change in the kernel clone is the new branch river-test14 and its worktree.

The commit is 01adf4e9b33e "LOCAL TEST ONLY: river: MMC5603 magnetometer on bit-banged SSC I2C (D1)", on top of river-custom c3ef646d9d66. It changes one file, sdm632-motorola-river.dts (+31 lines):
- Root node `i2c-sensors`, compatible "i2c-gpio": sda-gpios <&tlmm 14 (GPIO_ACTIVE_HIGH | GPIO_OPEN_DRAIN)>, scl-gpios <&tlmm 15 (same flags)>, i2c-gpio,delay-us = <2> (about 100 kHz). This is the same pattern as msm8953-xiaomi-daisy.dts:65-69 and the other 7 siblings.
- pinctrl-0 = sensors_i2c_default (pins gpio14/15, function gpio, drive-strength 2, bias-disable). This equals the SoC's own i2c_4 sleep state (msm8953.dtsi:1069-1074) and what D0 found (bias-disable, external pull-ups).
- Only child: magnetometer@30, compatible "memsic,mmc5603". No interrupt.
- No supplies: D0 rated the sensor rails LOW confidence (block0 doc lines 347-354), and the mmc5633 driver has no regulator code anyway.
- &i2c_4 (QUP at 0x78b8000) is not touched. The built dtb still shows status = "disabled".
- Pin state vs strict TLMM mux: pinctrl-msm.c:286 sets .strict = true. A pinctrl state with function "gpio" plus a gpiolib request on the same pins is still allowed, because function_is_gpio is true for MSM_GPIO_PIN_FUNCTION(gpio) (pinmux.c:145-158, pinctrl-msm8953.c:1534). So the pin state does not cause -EBUSY. This is the one difference from the siblings, which have no pinctrl on their i2c-gpio node.

Config: `-m MMC5633 -m I2C_GPIO`.
- MMC5633 depends on I3C_OR_I2C, which resolves to y because I3C is off and I2C is on (drivers/i3c/Kconfig:26-29). It selects REGMAP_I2C, already y (drivers/iio/magnetometer/Kconfig:142-149).
- Deviation from the brief: I also made I2C_GPIO a module (Nura has it =y, config line 2800). Otherwise GPIO 14/15 would be taken at boot instead of at modprobe. This follows principle 2 and D0 review item 4.
- Full diffconfig against Nura's config: I2C_ALGOBIT y->m, I2C_GPIO y->m, MMC5633 n->m, plus the script's usual BATTERY_QCOM_QG/LEDS_QCOM_FLASH/LOCALVERSION and toolchain lines.
- Re-checked: none of the 61 auto-detecting I2C_CLASS_HWMON drivers in the tree is y or m in this config. So the HWMON class that i2c-gpio sets (i2c-gpio.c:427) causes no probe of any other address.

USE THIS IMAGE: \<SCRATCH>/out-river14/img-test/ramboot-7.1.3-river14-g01adf4e9b33e.img (cmdline modprobe.blacklist=qcom_stats,i2c_gpio,mmc5633). Do not use the build script's own image in out-river14/img/, which blacklists only qcom_stats and so would let udev autoload i2c_gpio at boot.

Commits:

- 01adf4e9b33e LOCAL TEST ONLY: river: MMC5603 magnetometer on bit-banged SSC I2C (D1) (one file: arch/arm64/boot/dts/qcom/sdm632-motorola-river.dts; sources credited in the message: Motorola sensor registry sensor_def_qcomdev.conf lineage-23.0 and the unit's sns.reg for pins/address, msm8953-mainline sibling boards (msm8953-xiaomi-daisy.dts i2c-sensors etc.) for the bus pattern, msm8953.dtsi i2c_4 sleep state for the pin settings)

### What it does to the hardware

Nothing has been done to any phone. These are the effects once the image is booted.

AT BOOT (image img-test): nothing touches GPIO 14/15.
- i2c_gpio, and with it i2c-algo-bit, is a module and is blacklisted.
- &i2c_4 stays disabled.
- No built-in driver uses these pins: the river dts only reserves 0-3 and 96-99.

AT `modprobe i2c_gpio` (i2c-gpio.c probe):
1. The driver core applies the "default" pin state first. GPIO 14/15 switch to the gpio function, 2 mA, no bias.
   - The ADSP's blsp_i2c4 function is removed from these pins.
   - The TLMM mux code is glitch-safe: if the output-enable bit was already set, it copies the current pin level to the output before switching (pinctrl-msm.c:213-224).
2. The pins are requested GPIOD_OUT_HIGH_OPEN_DRAIN (i2c-gpio.c:377-389; the DT open-drain flag is set and the i2c-gpio,*-open-drain properties are not).
   - The msm8953 TLMM has no hardware open-drain: no set_config in pinctrl-msm.c, and msm8953 groups have no od_bit. So gpiolib emulates it (gpiolib.c:3158-3165, 3707-3720). "High" means the pin becomes an input (released, pulled up by the external resistors). "Low" means it drives 0 V.
   - Linux never drives these lines high, so it cannot back-power an unpowered sensor through its I/O pins.
   - Idle state: both lines released (high, if the pull-up rail is on).
3. No bus activity at probe. bit_test=0 means no test_bus, the core does not force the line levels (i2c-algo-bit.c:641-651), and i2c-gpio has no bus_recovery_info, so there are no recovery clock pulses.
4. A new adapter "i2c-sensors" registers with a dynamic number. The core creates client 0x30. udev's attempt to load mmc5633 for it is blocked by the blacklist.
   - No HWMON-class detect driver is enabled (0 of 61), so no other address is probed. 0x1A and 0x49 are never addressed.
5. After `rmmod i2c_gpio` the pins stay in the gpio function as inputs; there is no sleep state. Only a reboot or the ADSP re-muxing them changes that.

AT `modprobe mmc5633` (I2C path, mmc5633.c:513-522, 455-487, 129-162). All frames go to 0x30 at about 100 kHz (2 µs half-period):
1. A read of register 0x39 (product ID). The value is NEVER compared (mmc5633.c:134-137). Only an I2C error (NACK means -ENXIO, SCL stuck means -ETIMEDOUT) fails the probe, with "Error reading product id" and then "mmc5633 chip init failed".
   - i2c-algo-bit retries the address byte up to 4 times on a NACK (adap->retries=3), still only to 0x30.
2. Write CTRL0 (0x1b) = 0x08 (SET pulse), wait 1 ms.
3. Write CTRL0 (0x1b) = 0x10 (RESET pulse).
4. CTRL1 (0x1c): regmap_update_bits(BW mask 0x03, value 0). CTRL1 is a cached, non-volatile register with default 0x00, and 0 equals the cached value, so _regmap_update_bits performs NO bus write (regmap.c:3267-3276). This corrects D0, which listed a CTRL1 write.
5. The IIO device registers. The driver prints no line on success; the only probe messages are errors.

ON EACH in_magn_*_raw READ (mmc5633.c:164-186, 255-268):
- Write CTRL0=0x01 (measure magnetic field).
- Poll STATUS1 (0x18) every 10 ms, up to 1 s, for bit 6.
- Burst-read 0x00-0x08.
- Temperature reads use CTRL0=0x02 and 0x09.

WORST CASES:
(a) The TLMM config registers of 14/15 are XPU-protected. The first access (the pinctrl apply at modprobe) faults and the phone resets. This is the canary question. Way back: any reboot to Nura's kernel; nothing is written to storage.
(b) The ADSP is also using the bus. The mux is per pin and Linux's write wins, so the ADSP's SSC I2C (MMC5603, TMD3702, 'Moto dsp' 0x1A) times out or NACKs on its side. Effects:
   - Possibly error handling or a fatal error in the ADSP firmware, which could take audio's SLIMbus and AFE path down via remoteproc recovery (not testable here; watch the remoteproc state).
   - If the ADSP later re-muxes the pins to blsp_i2c4, both masters share one open-drain bus. Neither can drive high, so there is no electrical fight. i2c-algo-bit has no multi-master arbitration, though, so colliding frames can be corrupted, and in theory a corrupted frame could reach another address on the bus, including 0x1A. Expected sign: intermittent NACKs, timeouts or garbage values. Rule: stop, rmmod, reboot.
(c) The sensor or pull-up rail is off. The lines read low: "sda/scl stuck low"-type timeouts (-ETIMEDOUT after 100 ms) or NACK (-ENXIO), and the probe fails. No harm: Linux only sinks current to ground.
(d) The MMC5603 sits at another address or is absent: NACK, the probe fails, and nothing else is addressed.

### Test steps (as proposed; see the review)

```text
river14 / D1 magnetometer. Needs Alexander's approval of a river14 sheet first. Battery at least 3.6 V; stop below.

0. Prep and boot.
   - Copy the module folder <SCRATCH>/out-river14/modstage/lib/modules/7.1.3-river14-g01adf4e9b33e to the phone's /lib/modules/ (new folder only).
   - Boot <SCRATCH>/out-river14/img-test/ramboot-7.1.3-river14-g01adf4e9b33e.img (sha256 da5abd23a6bfb6a4390973274d675965836dada1e1fef8b27bd10014cc12bb03) the hands-free way.
1. Baseline reads:
   - `uname -r` = 7.1.3-river14-g01adf4e9b33e.
   - /proc/cmdline contains modprobe.blacklist=qcom_stats,i2c_gpio,mmc5633.
   - `lsmod | grep -E 'i2c_gpio|mmc5633|i2c_algo_bit'` prints nothing.
   - `ls /sys/bus/i2c/devices/` (note the existing adapters).
   - `for r in /sys/class/remoteproc/remoteproc*; do echo $r $(cat $r/name $r/state); done` (ADSP should be "running").
   - `dmesg | grep -iE 'remoteproc|q6v5|slim|adsp'` saved.
   - dmesg has no Oops/WARN.
2. Canary: `sudo modprobe i2c_gpio`.
   - Expect dmesg "i2c-gpio i2c-sensors: using lines N (SDA) and N+1 (SCL)" and no pinctrl "already requested" or -EBUSY.
   - The phone must not reset (a reset = XPU-protected pins, test ends: stop).
   - `ls /sys/bus/i2c/devices/` shows a new i2c-K plus K-0030.
   - `cat /sys/bus/i2c/devices/i2c-K/name` = i2c-sensors.
   - `readlink /sys/bus/i2c/devices/K-0030/driver` is empty (blacklisted).
   - Repeat the remoteproc state read: ADSP still "running", no new crash/recovery lines in dmesg.
3. Optional, only if i2c-tools is already on the phone (installing it is a separate yes): one read of the product ID before the driver binds: `sudo i2cget -y K 0x30 0x39`. MMC5603NJ datasheet ID is 0x10 (from memory, not verified here). A read error means no answer at 0x30. Never any other address, never i2cdetect.
4. `sudo modprobe mmc5633` (by name).
   - Success prints nothing. Failure prints "Error reading product id" / "mmc5633 chip init failed" with the errno (-6 ENXIO = NACK, -110 ETIMEDOUT = lines stuck).
   - Confirm with `readlink /sys/bus/i2c/devices/K-0030/driver` (ends in mmc5633_i2c) and `grep -l mmc5603 /sys/bus/iio/devices/iio:device*/name`.
5. Reads, unattended: in that iio:deviceN, 5 times about 1 s apart, `cat in_magn_x_raw in_magn_y_raw in_magn_z_raw in_temp_raw`, and once in_magn_scale and in_temp_scale / in_temp_offset.
   - Raw is 20-bit offset-binary with null field = 524288 and no IIO offset (mmc5633.c:274-286). Scale 0.0000625 G/LSB = 0.00625 µT/LSB.
   - Field per axis: (raw - 524288) × 0.00625 µT.
6. Person needed, about 2 minutes: Alexander moves a small magnet (or a steel tool) towards and away from the phone over about 10 s while the three axes are read every 0.5 s for 20 s; then once more with the phone rotated 90° flat on the desk, magnet away.
7. Afterwards:
   - `sudo rmmod mmc5633 i2c_gpio`.
   - Remoteproc state read again, then the redacted dmesg into devices/river/logs/.
   - Reboot to Nura's kernel (the pins stay in GPIO mode until reboot).

PASS:
- No reset at step 2.
- The probe binds.
- Reads at rest are stable within a few hundred LSB.
- Total |B| = sqrt(sum((raw-524288)²)) × 0.00625 is in the 25-65 µT range (Android saw about 52 µT). This is judged on magnitude, not the Z sign (D0 review item 3).
- The values change clearly (≥ several µT) when the magnet or metal moves and return when it is removed; rotating the phone flat changes X/Y while |B| stays roughly constant.
- The temperature is plausible (raw × 0.8 - 75 °C).
- The ADSP remoteproc stays "running" throughout.

STOP CONDITIONS (stop, rmmod, reboot to Nura's kernel, report):
- An unexpected reset at any step.
- Pinctrl or gpio errors on 14/15.
- ADSP remoteproc crash/recovery lines or a state change.
- Probe errors (-6/-110), "data not ready", or reads that are constant 0, 0xFFFFF or exactly 524288 on all axes.
- Values that jump erratically with no stimulus (sign of a second master).
- Oops/WARN, or battery below 3.6 V.
- Never retry with other addresses or pins on the phone.
```

### Open issues

- mmc5633 never checks the product ID (mmc5633.c:134-137), so a bound driver does not prove an MMC5603 is there. The pass rests on plausible values and the reaction to a magnet. The optional i2cget of 0x39 needs i2c-tools on the phone (an install is a separate yes), and the expected value 0x10 is from memory of the datasheet, not verified here.
- I deviated from the brief and made CONFIG_I2C_GPIO=m (and I2C_ALGOBIT=m as a side effect) and blacklisted i2c_gpio as well as mmc5633. Otherwise the built-in i2c-gpio would take GPIO 14/15 at boot. The test steps therefore load i2c_gpio by name first.
- No supplies are in the dts, because D0 could not establish them (LOW confidence; L10/L6 are only the siblings' choice). If the pull-up or sensor rail is off under Linux, the probe fails with -ETIMEDOUT/-ENXIO. Adding vdd-supply would change L10 votes (L10 is also SAR cap_vdd at 3.0 V on river) and needs its own review.
- Whether the ADSP firmware uses SSC bus 4 while Linux runs is unknown. Taking the pins may break the ADSP's sensor I2C, and in the worst case an ADSP fatal error could disturb the audio SLIMbus path. This bench test can only watch the remoteproc state. The roadmap's SLIMbus re-check after D1/D3 still applies.
- i2c-algo-bit has no multi-master arbitration. If the ADSP re-muxes 14/15 back to blsp_i2c4 at runtime, colliding frames could be corrupted and could in theory reach 0x1A or 0x49. Watch for erratic values or NACKs.
- After rmmod i2c_gpio the pins stay in the gpio function (there is no sleep state), so the ADSP's bus stays cut until reboot. The test ends with a reboot for that reason.
- D0 listed a CTRL1 (0x1c) write at probe. In fact regmap skips it because the cached default already equals 0 (regmap.c:3267-3276), so the probe writes are only CTRL0=0x08, then CTRL0=0x10.
- The driver applies no mount matrix and no offset: raw values are offset-binary around 524288. Orientation for a compass is not needed for rotation (D4/D5 use the IMU).
- Not yet done: dtbs_check, the river14 approval sheet devices/river/approvals/river14.md, and a review of this branch. The out-river14/img image (qcom_stats-only blacklist) must not be used.

### Review: safe-to-try-with-plan

| Finding | Severity |
| --- | --- |
| The claim that Linux never drives these lines high is a little too strong. When the pins are first muxed to gpio, if the TLMM output-enable bit is already set, the glitch-protect path copies the sampled pin level to the output and leaves the pin push-pull at that level. That level can be high. It stays that way only for the microseconds until i2c-gpio requests the line as emulated open-drain high, which makes it an input. If the sensor rail were off, the sampled level would be low, so there is still no back-powering. The risk is a short contention at the weakest drive setting (2 mA), not damage. | minor |
| Temperature attributes: the driver's IIO offset and scale (offset -75, scale 0.8 in IIO milli-degree units) give (raw-75)*0.8 m°C. That does not match the datasheet formula raw*0.8-75 °C. The report's pass criterion rightly uses the raw formula, but whoever runs the test should not compute the temperature from in_temp_offset/in_temp_scale. | minor |
| Once mmc5633 binds, userspace such as iio-sensor-proxy may start polling the new IIO magnetometer. That traffic goes only to 0x30, so it is harmless. But it adds measurements, which could muddy the 'erratic values with no stimulus' stop condition. The approval sheet should include a read-only check of whether iio-sensor-proxy is running before step 4. | minor |
| If the phone suspends while mmc5633 is bound, mmc5633_resume re-syncs CTRL0..CTRL1 from the cache, which means one more write to 0x30. This is harmless, but the test should keep the phone awake (screen on or an inhibitor) so that resume traffic does not muddy the observations. | minor |
| dtbs_check (dt-schema) was not run by them. I could not run it either, because dt-validate is not installed on the desktop. The only schema-level question is the pinctrl-0 on the i2c-gpio node. Upstream has the same pattern on a strict qcom TLMM (sdm845-samsung-starqltechn.dts:161-167), so a schema problem is unlikely. | minor |
| Optional step 3 (i2cget of 0x39): CONFIG_I2C_CHARDEV=y, so /dev/i2c-K will exist without another module. The expected ID 0x10 is still unverified, as the report says. i2cget writes the 0x39 register pointer to 0x30 and reads one byte. That is fine and is not a scan. Installing i2c-tools needs a separate yes, as stated. | minor |

I checked these claims independently and they hold:
- The dts commit 01adf4e9b33e matches the sibling pattern exactly: tlmm 14/15 with GPIO_ACTIVE_HIGH|GPIO_OPEN_DRAIN and delay-us 2, the same as msm8953-xiaomi-daisy.dts:65-69 (also kuntao:75-78, vince, mido, tissot, markw, sdm450-rosy).
- The added pin state equals the SoC's i2c_4 sleep state (msm8953.dtsi:1069-1074) and D0 (block0 doc:316-322).
- The only child is magnetometer@30. There is no interrupt, no supply and no regulator-always-on.
- The commit message credits its sources and has no AI attribution.
- In the decompiled dtb (sha256 d0f5e9c8…, identical to my rebuild), i2c@78b8000 and spi@7af6000 are both status "disabled". gpio-reserved-ranges is still 0-3 and 96-99.
- That dtb sits byte-identical inside the img-test image at offset 10607899.
- The img-test cmdline is 'modprobe.blacklist=qcom_stats,i2c_gpio,mmc5633'. The img/ image has only qcom_stats, so the report is right to say img-test is the one to use (sha256 da5abd23… verified).
- Config: I2C_GPIO=m, I2C_ALGOBIT=m, MMC5633=m, I3C unset.
- modules.dep: i2c-gpio depends only on i2c-algo-bit, and mmc5633 has no deps.
- None of the 61 HWMON-class drivers with .detect is built (I checked the .o files in their build dir), so 0x30 is the only address that gets traffic.

No bus recovery or line test at probe:
- i2c-gpio has no bus_recovery_info.
- i2c_init_recovery returns 0 when bri is NULL (i2c-core-base.c:425-432).
- bit_test defaults to 0 (i2c-algo-bit.c:35), and __i2c_bit_add_bus no longer forces the line levels (i2c-algo-bit.c:641-656).
- So probe sends no SCL pulses. The only bus traffic comes from mmc5633.

mmc5633 probe, as the report says:
- It reads 0x39 and never compares the value (mmc5633.c:134-137).
- It then writes CTRL0=0x08 (SET), waits 1 ms, and writes CTRL0=0x10 (RESET) (mmc5633.c:144-155). These are normal degauss pulses and harmless.
- The CTRL1 update_bits(0) is a cache no-op, because CTRL1 is non-volatile with default 0x00 (mmc5633.c:422-436).
- Scale is 62500 nano-Gauss/LSB, i.e. 0.00625 µT/LSB, as the report says.

W=1 rebuild (my own build dir \<SCRATCH>/d1-magnetometer-review/build):
- Config identical to theirs after olddefconfig.
- `make ARCH=arm64 LLVM=1 W=1 qcom/sdm632-motorola-river.dtb drivers/iio/magnetometer/mmc5633.o drivers/i2c/busses/i2c-gpio.o drivers/i2c/algos/i2c-algo-bit.o` gave rc=0 and zero warning or error lines.
- Last lines of the log: "CC [M]  drivers/iio/magnetometer/mmc5633.o / CC [M]  drivers/i2c/busses/i2c-gpio.o / CC [M]  drivers/i2c/algos/i2c-algo-bit.o / make[1]: Leaving directory '.../d1-magnetometer-review/build'".
- The DTC step printed no warnings, and the W=1 dtb has the same sha256 as theirs (d0f5e9c8f388…).

Small corrections to the report and steps:
(1) Rephrase 'Linux never drives these lines high' as 'except for microseconds between pinmux and gpiod request, at the pin's sampled level' (pinctrl-msm.c:213-229).
(2) Judge temperature only as raw*0.8-75 °C, not from the IIO offset and scale.
(3) Add to the river14 approval sheet: keep the phone awake during the test, and note whether iio-sensor-proxy is running before step 4.

Nothing in the branch or image could harm the phone. The steps can be followed as written once Alexander approves the river14 sheet.

## D2: GPIO 20-23 pin-claim test (river15)

### Report

I built river15, the D2 pin-claim test kernel. It went through build-test-kernel.sh with exit code 0, and I compiled it but did not boot it. Nothing touched a phone. No tracked file in the repo changed and river-custom is still at c3ef646d9d66. Both git status checks are clean.

The test is one LOCAL TEST ONLY dts commit (d861b737443d) on the new branch river-test15. It adds a pinctrl hog to &tlmm in arch/arm64/boot/dts/qcom/sdm632-motorola-river.dts at lines 491-517 of the worktree: `pinctrl-0 = <&sensors_spi_claim>; pinctrl-names = "default";`.
- GPIO 20, 21 and 23 get function gpio, drive-strength 2, bias-pull-down and output-disable.
- GPIO 22 (CS) gets function gpio, drive-strength 2, bias-disable and output-disable.

**Why a pinctrl hog and not a gpio-hog.** A gpio-hog sets the mux and the output-enable bit but never drive strength or bias. The pinctrl hog sets all of them explicitly. There is precedent upstream: apq8016-schneider-hmibsc.dts puts a pinctrl-0 hog on &tlmm.

**Why bias pull-down and not bias-disable everywhere.** The bias values are the ones D0 recorded, copied from the SoC's own spi_6_sleep state (msm8953.dtsi:1152-1165 on river-custom: gpio, 2 mA, pull-down on 20/21/23, no bias on 22). Plain bias-disable on all four pins would leave CLK and MOSI floating. If CS also floated low, noise could look like SPI clock edges to the IMU. With pull-downs on CLK and MOSI, no edge can happen.

**Why output-disable and not input-enable.** D0's snippet used input-enable, which qcom,tlmm-common.yaml:78 forbids. output-disable is parsed as PIN_CONFIG_OUTPUT_ENABLE with argument 0 (pinconf-generic.c:196). The driver then clears the OE bit, GPIO_CFG bit 9 (pinctrl-msm.c:524-526 and 549-554; oe_bit=9 at pinctrl-msm8953.c:35).

**Why nothing is driven.** Nothing in the state sets an output level: no output-high, output-low or output-enable. The TLMM has no separate input buffer to switch on (pinctrl-msm.c:497-518).

**Why it happens at boot.** The pinctrl core applies the TLMM's own "default" state as a hog inside devm_pinctrl_register (pinctrl-msm.c:1596), before the gpiochip is added (1610). That is during the built-in TLMM probe at early boot. So a TrustZone/XPU fault on these registers would reset the phone during boot, the same way the river5 spi_7 test would have shown one.

**Other pins and bus.** No other enabled node uses pins 20-23. In the decompiled dtb, the spi_6/i2c_6 states at lines 1384-1425 are referenced only by disabled nodes. &spi_6 at 0x7af6000 stays status = "disabled", inherited from msm8953.dtsi and not touched by the river dts. The decompiled dtb confirms both the claim state and the disabled spi@7af6000.

No config change. The default image from build-test-kernel.sh (blacklist qcom_stats only) is the one to use, because nothing new is a module. Sources are credited in the commit message: D0 evidence notes, downstream msm8953-pinctrl.dtsi spi6 groups, the river sensor registry, mainline msm8953.dtsi.

Commits:

- d861b737443d LOCAL TEST ONLY: river: claim GPIO 20-23 as inputs (pin-claim test)

### What it does to the hardware

Nothing was done to any phone; this is desktop-only. The rest of this field says what the kernel will do when it boots.

**When.** While the built-in TLMM driver probes at boot, the pinctrl core applies the hog. All mux settings go first, then all config settings (core.c:1328-1360). Each pin is its own group, so all four TLMM pins get the same sequence of read-modify-write cycles on their GPIO_CFG register.

**Registers.** TLMM base is 0x01000000. Each pin has a GPIO_CFG register at 0x1000*n (pinctrl-msm8953.c:28-37):
- GPIO20: 0x01014000
- GPIO21: 0x01015000
- GPIO22: 0x01016000
- GPIO23: 0x01017000

**Write sequence per pin (only these fields change; other bits are kept):**
1. Mux: FUNC_SEL, bits 5:2, set to 0 (the gpio function).
2. Bias: GPIO_PULL, bits 1:0, set to 01 (pull-down) on 20/21/23 and to 00 (no pull) on 22.
3. Drive: DRV_STRENGTH, bits 8:6, set to 000 (2 mA).
4. OE: bit 9, set to 0 (output disabled).

The final low 10 bits are 0x001 on 20/21/23 and 0x000 on 22.

**OE bit.** OE is only ever cleared; no output is enabled and no output level is set.

**The one other possible write.** If the earlier owner (ADSP or boot firmware) had left OE=1, msm_pinmux_set_mux (pinctrl-msm.c:219-229) first copies the pin's current input level into GPIO_IN_OUT bit 1 at 0x010nn004. This is the driver's glitch-free handover. In that case the pin holds its existing level as an output for the few microseconds until step 4 clears OE. That is not a transition, and it cannot happen if OE was 0, which is the reset value.

**Untouched.** No interrupt registers (INTR_CFG/STATUS) on these pins. No QUP or BLSP2 registers: spi_6 stays disabled. No other GPIO, no regulators, no SPI or I2C traffic.

**Worst case.** The TLMM registers for 20-23 are XPU-protected and the write faults, so the phone resets at boot. Because the kernel is RAM-booted, any reboot returns to Nura's kernel.

**Lesser effect.** An ADSP sensor bus that was using these pins loses them, so ADSP sensors stop. That does no harm.

### Test steps (as proposed; see the review)

```text
Approval sheet first: devices/river/approvals/river15.md. Every command that boots or writes to the phone needs Alexander's explicit yes.

1. RAM-boot the image <SCRATCH>/out-river15/img/ramboot-7.1.3-river15-gd861b737443d.img (sha256 0fb1b7e8...f4d8) with `fastboot boot` from lk2nd, the same way as river5.
   - PASS: the phone reaches the Nura UI and SSH, and stays up for at least 10 minutes.
   - FAIL: a reset or reboot loop during early boot (TLMM probe), which points to TZ/XPU-owned pins. Way back: hold power, and the next normal boot is Nura's installed kernel.

2. SSH reads that are allowed (read-only, no debugfs):
   - `uname -r`: expect 7.1.3-river15-gd861b737443d.
   - `cat /sys/firmware/devicetree/base/soc@0/pinctrl@1000000/pinctrl-names`: expect "default".
   - `ls /sys/firmware/devicetree/base/soc@0/pinctrl@1000000/sensors-spi-claim-state/`: expect cs-pins and spi-pins.
   - `cat .../sensors-spi-claim-state/spi-pins/pins`: expect gpio20 gpio21 gpio23.
   - `cat .../sensors-spi-claim-state/cs-pins/pins`: expect gpio22.
   - `dmesg | grep -iE 'pinctrl|1000000|tlmm|msm8953-pinctrl'`: expect no "Unsupported config parameter", "is invalid", "could not request pin" or "pin .* already requested" lines, and no tlmm probe failure.

   There is no dmesg "hog" line to look for: pinctrl hogs are logged only with dev_dbg, so success is the absence of errors plus the devicetree reads.

   Forbidden: /sys/kernel/debug/gpio and /sys/kernel/debug/pinctrl/* (feature-roadmap.md:40-41 bans gpio and pinctrl debugfs dumps), and the gpio sysfs.

   The dtb confirms the hog was requested. Because TLMM probe has no error path for a failed hog (it would fail probe and leave no GPIOs, so the phone would not get far), a working boot plus clean dmesg shows it was applied.

3. Regression checks:
   - Wi-Fi: `nmcli -t -f DEVICE,STATE dev` shows wlan0 connected.
   - Modem: `mmcli -L` lists the modem, then `mmcli -m 0 | grep -E 'state|signal'`.
   - Touch: Alexander taps and swipes on the UI (touch uses GPIO 64/65, not affected).
   - Optionally, `dmesg | grep -iE 'remoteproc|adsp|q6v5'`, to see whether the ADSP still runs.

4. Reboot back to Nura's kernel, then record the result in device.md (timeline) and commit.
```

### Open issues

- Not booted: whether TZ/XPU protects the TLMM config registers of GPIO 20-23 is exactly what this kernel tests. It is unknown until the phone boots it.
- The pins' real state before the claim (function, pull, OE) is unknown, because the gpio debugfs dump that would show it is forbidden. 'No bias change' therefore means 'same as the SoC's own spi_6 sleep state (D0)', not a proven match with what the ADSP left. If OE was already 1, the driver's glitch-free handover holds the current level as an output for a few microseconds before OE is cleared (pinctrl-msm.c:219-229).
- CS (GPIO 22) has no bias, as in D0 and spi_6_sleep. It floats if the board has no external pull-up. That is harmless because CLK and MOSI are pulled down, so no SPI edges can reach the IMU.
- A pinctrl hog leaves no dmesg line (dev_dbg only), so the on-phone confirmation is the devicetree read plus the absence of pinctrl errors, not a positive hardware read.
- If the ADSP sensor manager is running, it loses these pins, and ADSP-side sensors (if any were active under Nura) may stop for this boot.
- dtbs_check (dt-schema) was not run. output-disable was used instead of input-enable so that the qcom,tlmm-common binding is followed.
- Approval sheet devices/river/approvals/river15.md is not written (tracked files were off-limits for this task).

### Review: needs-fixes-first

| Blocker | Fix |
| --- | --- |
| With the TLMM driver in this kernel, the pinctrl hog cannot set the mux. The "function = gpio" part is dropped and each pin logs an error. Only the pull, drive and OE writes take effect, so the test never claims the pins, which was its whole purpose. The report's hardware_actions and test_steps describe a mux write (FUNC_SEL=0) that never happens. | Choose one and rebuild river15. (a) Add a second LOCAL TEST ONLY commit that cherry-picks 981aefd53b3c. `git apply --check` of it on the river15 worktree passes cleanly. Credit Alexandre MINETTE's commit 981aefd53b3c. Then the hog applies mux, pull, drive and OE at TLMM probe as intended. Note that a failed hog would then fail the whole TLMM probe (pinctrl_enable error) instead of being partly ignored. (b) Stay dts-only: replace the pinctrl hog with four gpio-hog nodes (gpio-hog; gpios = <N 0>; input;) under &tlmm. When msm_gpio_init adds the gpiochip, each hog goes pinctrl_gpio_request -> msm_pinmux_request_gpio, which sets the mux to gpio (pinctrl-msm.c:264-276), and then msm_gpio_direction_input clears only OE (pinctrl-msm.c:556-574). That happens at boot, uses gpio-ranges <&tlmm 0 0 142> (msm8953.dtsi:962) and leaves pull and drive unchanged. It does not set the D0 pull-downs. With either fix, rewrite hardware_actions to match, and add "invalid function", "error claiming hogs", "failed to select default state" and "Couldn't register/enable pinctrl" to the dmesg error list in test step 2. |
| Test step 2 cannot be followed as written on this build. Its dmesg check would find four "1000000.pinctrl: invalid function gpio in map table" lines (they match the grep's 'pinctrl\|1000000' pattern), and the plan has no interpretation for them. Meanwhile the devicetree reads it treats as confirmation would all pass, even though the claim did not happen. The report also says "TLMM probe has no error path for a failed hog ... a working boot plus clean dmesg shows it was applied". That is wrong: a partly failed hog is silently accepted (core.c:1151 checks only the last ret). | After applying fix (a) or (b), state the PASS criterion explicitly: no "invalid function", "error claiming hogs" or "failed to select default state" line from 1000000.pinctrl, and the TLMM probe succeeded (other GPIO users such as touch, Wi-Fi and panel work). Also state that with fix (a), a hog failure stops the boot without a reset (TLMM probe fails). With panic=10 on the cmdline that could look like a reboot loop. If boot fails, Alexander should note whether the reset comes before the boot splash (XPU) or after a long hang (probe failure or root not found). |

| Finding | Severity |
| --- | --- |
| Even as built, the phone cannot be harmed. No output is enabled or driven. The config writes are pull-down on 20, 21 and 23 and none on 22, DRV=000 (2 mA), and an OE clear (pinctrl-msm.c:524-526, 549-554; output-disable maps to PIN_CONFIG_OUTPUT_ENABLE 0 at pinconf-generic.c:196). These writes still go to the GPIO_CFG registers at 0x01014000-0x01017000, so an XPU fault would still reset the phone at boot, and RAM boot makes that recoverable. The worst effect is that an ADSP-owned SPI bus has its pull and drive changed while still muxed to its QUP function, so ADSP sensors may misbehave for this boot. | major |
| Verified: pins 20-23 are not used by any other node, and spi_6 and i2c_6 stay disabled. | minor |
| Verified: the dtb builds cleanly with W=1, and the result is byte-identical to theirs. | minor |
| Verified: the test steps do not read gpio or pinctrl debugfs or the gpio sysfs, and they list those reads as forbidden, consistent with feature-roadmap.md:40. Recovery is valid: it is a RAM boot (fastboot boot), and a reset returns to the installed Nura kernel. The step should also repeat the river rule to hold only Volume Down for lk2nd (both volume keys = EDL). | minor |
| The 'glitch-free handover' path (pinctrl-msm.c:219-229) runs only when the mux actually switches to gpio. On the current build that never happens. After fix (a) or (b) it applies as the report describes: the pin holds its current level, and that only happens if OE was already 1. | minor |
| The worktree is clean (git status shows 0 entries). river-custom is still at c3ef646d9d66. There is one LOCAL TEST ONLY commit, d861b737443d, with sources credited. It changes no config. | minor |

hardware_actions is wrong for this build. The hog sets no FUNC_SEL (mux) bits; it writes only pull, drive and OE, because pinctrl-msm.c registers its functions (1602-1608) after devm_pinctrl_register has already claimed the hogs (1596). The summary says the hog is 'applied as hog inside devm_pinctrl_register'. That is correct about timing, but the mux part fails with \"invalid function gpio in map table\". The claim 'TLMM probe has no error path for a failed hog, so boot + clean dmesg proves it applied' is false: core.c:1129-1155 checks only the last map's result. The apq8016-schneider precedent is irrelevant after 6f6835beab99. Fix: cherry-pick the upstream fix 981aefd53b3c as a second LOCAL TEST commit (it applies cleanly; check-only verified), or switch to gpio-hog input nodes. Rebuild river15 and update the dmesg PASS criteria. Review files: \<SCRATCH>/d2-pin-claim-review/river15-w1.dts, \<SCRATCH>/d2-pin-claim-review/dtb-w1.log, \<SCRATCH>/d2-pin-claim-review/981aefd53b3c.patch.


## river15 re-review (after the pinctrl fix): safe to try, no blockers

- The cherry-pick matches `981aefd53b3c` line for line; the build is clean and current
  (`7.1.3-river15-ga49892903fcf`, no `-dirty`).
- The change only reorders TLMM probe (functions registered before hogs are claimed). river had
  no TLMM hog before, every other pin user gets its state later from the device core, and none
  of them (panel 61, touch 64/65, SD card detect 133, keys 85, eMMC, Wi-Fi, ADSP) touches GPIO
  20-23. No later fix-up commit exists for it.
- The dtb claims 20, 21, 23 with pull-down and 22 with no bias, all 2 mA and output-disable; no
  output level anywhere; `spi_6` and `i2c_6` stay disabled.
- A total TLMM failure is very unlikely (a failed hog apply only logs). A TrustZone violation
  would reset the phone at boot or panic (`panic=10` restarts it after 10 s); any restart
  returns to the installed kernel.
- Values written are close to the TLMM reset default, so a pass proves Linux may write these
  pins' configuration without a fault, not that they carry the IMU's SPI.
- Success is silent by default. The stored image therefore adds
  `dyndbg="file drivers/pinctrl/pinmux.c +p"` to the command line: a pass shows
  `request pin 20 (gpio20) for 1000000.pinctrl` and the same for 21-23
  (`artifacts/river/river15/ramboot-…img`, `b27005da…`).
- Watch the ADSP: it boots later and may expect these pins as its SPI; an ADSP error or crash
  would also affect sound.
- Pass/fail reads (allowed ones only, no gpio or pinctrl debugfs): the fail lines from
  `1000000.pinctrl` ("invalid function", "error claiming hogs", "failed to select default
  state", "could not request pin 2[0-3]") and any SError/external abort; pass = stable for
  5 minutes, panel, touch, Wi-Fi, eMMC, SD, keys and USB SSH all working.
