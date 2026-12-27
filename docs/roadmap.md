# Moto G7 on Nura — IMU, CV & Community Roadmap


> Feature roadmap for river from 2026-12-10 on (priorities, tracks, sessions): [feature-roadmap.md](feature-roadmap.md).

> Imported from the earlier planning document "Linux mobile - IMU & Community Roadmap", tab "Moto G7 on Nura", on 2026-12-10. This file is now the source; the doc is no longer updated.
>
> Updated 2026-12-10 with the results of the first install; see [devices/river/device.md](../devices/river/device.md) for the log.

**Current status and next steps:** [devices/river/worklist.md](../devices/river/worklist.md) (done/left checklist, kept current).


Dec 9, 2026 · @Alexander Gomez

## FM update

The [shared radio tools](guides/fm-radio.md) and [kernel patches](../patches/fm/README.md) are ready for local review. The [X03 desk run](../devices/river/approvals/riverX03.md) proved tuning, seeking and injected RDS. Reply recovery passed. The [Madera interrupt patch](../patches/madera/README.md) addresses a likely cause of the idle suspend warning. The [X04 hardware test](../devices/river/logs/2026-12-13-riverX04-suspend.txt) completed both idle wakes without the warning.

## Goal and starting point

The goal is a Moto G7 (codename `motorola-river`, XT1962-4, 4/64 GB) on Nura with a working IMU, upstreamed so the device can move from testing to the community category. The G7 already runs the generic MSM8953 mainline port, so the contribution is what is missing: the accelerometer and other sensors, which stock Android runs through Qualcomm's ADSP sensor core, not a Motorola sensor hub (see Phase 2). The POCO F5 Pro (`mondrian`) runs LineageOS with ROS 2 for heavier computer vision, and the POCO F5 leaves the lab: the G7 passed its own tests on December 9.

The POCO F5 Pro plan is in [POCO F5 Pro](devices/poco-f5-pro.md), and the archived POCO F5 plan in [POCO F5 (legacy)](archive/poco-f5.md).

## Decision: the POCO F5 leaves the lab

Decided on December 9, 2026: the Moto G7 runs Nura with Wi-Fi, LTE data, SMS, calls (with sound since 2026-12-26) and touch, after four fixes kept in the local repository. The POCO F5 leaves the lab. The decision, its evidence and the F5 plan are in [POCO F5 (legacy)](archive/poco-f5.md).

The G7 boots the generic MSM8953 mainline port (kernel 7.1.3) with Wi-Fi, mobile data, SMS and GPS working; audio and every sensor are broken ([Nura wiki: Moto G7](<https://wiki.nura.eco/wiki/Motorola_Moto_G7_(motorola-river)>)).

The table started as this unit's state on Nura's own kernel 7.1.3-msm8953 (Nura v26.12, 2026-12-09, some rows 2026-12-10), after four local fixes kept in [devices/river/fixes](../devices/river/fixes/README.md): 1 Wi-Fi NV file, 2 rmtfs slot, 3 modem per-phone files, 4 touch driver. Since 2026-12-12 the phone boots the self-built river29 kernel (`7.1.3-river29-g8437cb0261ec`) by default, river26 second and Nura's own kernel third; the Touch, Camera, Audio and Sensors rows below show river29. The current per-feature state is in [device.md, What works](../devices/river/device.md#what-works).

| Feature | State | Note |
| --- | --- | --- |
| Flashing, USB networking, storage, microSD | Works | Flashed from lk2nd's fastboot; stock fastboot refuses `userdata`. microSD works (UHS SDR104, 74 MB/s) |
| Screen, touch | Works | Panel support merged into lk2nd on March 4, 2026 ([PR #654](https://github.com/msm8916-mainline/lk2nd/pull/654)). This unit's replaced screen is the BOE panel with a Himax HX83112A touch chip: works after fix 4 (patched driver and device tree, out of tree). Since 2026-12-10 the installed touch fix is Luca Weiss's pending upstream HX83112A series, which passed the full checklist here. On the daily kernel river29 touch comes from the kernel's own `himax_hx83112b` driver (the same HX83112A series); fix 4 (the out-of-tree module) applies only to Nura's own kernel, the third boot entry |
| 3D acceleration | Works | Adreno 506. The GPU firmware loads from the v26.12 rootfs once it is mounted; none was installed by hand |
| Wi-Fi, Bluetooth | Works | Wi-Fi after fix 1; Bluetooth controller up (hci0); on river29 a headphone paired and played audio (2026-12-18) |
| Mobile data, SMS | Works | After fixes 2 and 3; LTE, 3G and 2G register on Telcel; data needs a SIM with a data plan |
| GPS | Untested | The wiki lists it as working. Ready on this unit except the SIM (2026-12-10); outdoor test planned |
| Calls | Works | In and out, sound both ways on riverX18 ([record](../devices/river/approvals/riverX18-outdoor.md)) |
| Battery | Partial: no charging under Linux | RiverX12, the daily kernel since 2026-12-20, reads voltage, current and temperature, and its percentage follows the current; on river29 the percentage stayed at its boot value. Nura v26.12's kernel has no gauge or charger driver; the voltage can be read from the PMI632 ADC (4.08 V on USB, 2026-12-10). The fuel gauge on [draft PR #239](https://github.com/msm8953-mainline/linux/pull/239) overreacts to voltage swings; the route is Val Packett's QGauge series with OCV tables already converted for river ([custom-kernel.md](guides/custom-kernel.md)). **Never boot PR #239's charger code on river (about 4.82 V float)** **2026-12-10, on a self-built test kernel booted from RAM:** Val Packett's QGauge series reads voltage, current and temperature on river and Phosh shows a percentage, but that percentage never moves after boot (no resting sample in 55 min of s2idle). The battery **does not charge while Linux runs** (charger disabled from the hand-over on; Motorola's fastboot charges). The PMI632 flash series works: torch at 100 mA. See [worklist](../devices/river/worklist.md), Track 1. |
| Camera | Works (river29 daily) | All three stream through libcamera: main OV12A10 720p 30 fps, front S5K4H7 8 MP, depth S5K5E9 5 MP. Not yet: a photo from a camera app, autofocus (VCM), 12 MP mode on the main camera, flash with a capture, daylight image check. See the [feature roadmap](feature-roadmap.md), Track B |
| Audio, haptics | Partial (river29 daily) | CS47L35 codec over SLIMbus with CS35L41 amp: headphones (default), Speaker and Bottom/Top/Back mics in the installed UCM profile (mics-spk), sound server PulseAudio. Earpiece plays at its cap and is in the profile since 2026-12-12; clear at the ear on 2026-12-18. Vibration: AW8691 via the local aw8695 driver, buzzes. Not yet: call audio, jack detection, stronger short vibrations. Plan in [audio-plan.md](guides/audio-plan.md) |
| Accelerometer, gyroscope, magnetometer, light, proximity | Works in river29 daily (local dts nodes) | No sensor hub on river, the chips sit on SSC buses. LSM6DSM over spi-gpio (mount matrix confirmed vs Android), MMC5603 over i2c-gpio, TMD3702 via a local polled driver. Proximity in iio-sensor-proxy since 2026-12-12 (near level 150, provisional), but on 2026-12-18 it did not respond to a cover or a hand. The accelerometer follows turns, but Phosh did not rotate the screen (2026-12-18). Not yet: working proximity, compass calibration, rotation in Phosh, upstream. Feature roadmap, Track D |

**Done means**

1. The accelerometer (then the gyroscope and magnetometer) reports correct axes on Nura, checked against Android's readings.
2. The river sensor device-tree nodes (existing drivers; a new driver only for TMD3702) are merged into the msm8953-mainline kernel, and sent upstream once the river board dts is in mainline.
3. The wiki page shows the new state, and `motorola-river` moves from testing to community with a named maintainer.

**Other devices in the plan**

| Device | Role | Status |
| --- | --- | --- |
| POCO F5 | Left the lab; its plan is in [POCO F5 (legacy)](archive/poco-f5.md) | Not in the lab |
| POCO F5 Pro | LineageOS + Magisk; ROS 2 Humble in an Ubuntu chroot for vision prototyping on the Snapdragon 8+ Gen 1 | On HyperOS 3.0.5 (Android 15); bootloader unlock pending |
| Pixel 6a | Stock Android for now; later GrapheneOS, LineageOS or Nura experiments | Not in the lab yet |
| iPad 9 | Tester for Project Cascadia's A13 track (iPad 9 is on its next-devices list) | Needs an RP2350 board and the iPad's own IM4M; A13 track quiet since November 3, while work moved to A5, A10 (iPad 7, GPU) and A12 (iPad 8, GPU) |

**Roadmap at a glance** (the doc's diagram, as text): make the IMU work first, then upstream it; community takes months of upkeep.

1. **Phase 0 — Arrival checks.** Check model, touch and Telcel 4G; request Motorola's unlock code before anything else.
   *Gate: bootloader unlocked.* Done 2026-12-09.
2. **Phase 1 — Install Nura.** DTBO, lk2nd and the generic MSM8953 rootfs on microSD; Telcel APN; then the two mainline cameras.
   *Gate: Wi-Fi, data, SMS and GPS work on Nura.* Done 2026-12-09 except GPS (untested; needs the SIM back and an outdoor test). Cameras: all three stream through libcamera since 2026-12-11 (720p on the main camera).
3. **Phase 2 — Bring up the IMU** (the main contribution). Reach the sensors on the SSC buses with bit-banged GPIO buses and the existing IIO drivers, validate against Android.
   *Gate: accelerometer passes validation.* Done 2026-12-12 (river18 IMU over spi-gpio; matrix confirmed against Android's registry and flat reading; no per-pose Android data). Compass and light/proximity also read (river27, river28).
4. **Phase 3 — Upstream.** Sensor device-tree nodes to msm8953-mainline, then upstream Linux; update the wiki.
   *Gate: sensor nodes merged.*
5. **Phase 4 — Community category.** Three kernel upgrades, release testing, agreement with the MSM8953 maintainers.

Each phase ends at a gate; Phase 2 is the contribution, and Phases 3 and 4 depend on it landing.

## Phase 0 — Arrival checks

**Done 2026-12-09:** the stock Android checks passed, Motorola issued the unlock code and the bootloader was unlocked the same day; `dumpsys sensorservice` is in `devices/river/logs/2026-12-09-android-sensors.txt`. Items the repo has no record of are left unticked.

**Lesson (2026-12-11):** for any new phone, capture stock Android's ground truth *before* unlocking and installing Linux: a recording from each microphone, and the vendor's register values and settings for every feature ([guides/new-phone-before-linux.md](guides/new-phone-before-linux.md)). River skipped it; its microphones were found silent on Linux with no proof they ever worked, and the capture later needed a wipe of Nura and a stock re-flash.

Run every check on stock Android before unlocking: a fault found later cannot be told apart from a Linux problem.

- [x] Model is XT1962-4 with 4 GB RAM and 64 GB storage (Settings > About phone)
- [ ] Touch responds across the whole replaced screen, edges and corners included (touch worked on stock Android; edges and corners not recorded)
- [ ] Telcel SIM: a call, an SMS and 4G data (XT1962-4 lists LTE bands 4, 7 and 66, per [DeviceBeast](https://devicebeast.com/devices/motorola-moto-g7-lte-a-latam-64gb-xt1962-4))
- [ ] Wi-Fi, Bluetooth, a GPS fix, front and rear cameras
- [x] Developer options: enable OEM unlocking and USB debugging
- [x] In fastboot (Power + Volume Down), run `fastboot oem get_unlock_data`, join the lines without spaces and request a code on [Motorola's unlock site](https://motorola-global-portal.custhelp.com/app/standalone/bootloader/unlock-your-device-a); if Motorola says the device is not eligible, return it
- [ ] Record Phase 2's ground truth: `adb shell dumpsys sensorservice > android-sensors.txt` (done), then log the accelerometer with a sensor app lying flat and rotated 90° about each axis (not recorded)
- [ ] ~~List the sensor hub's firmware and config files~~: superseded, river has no sensor hub (see Phase 2)

## Phase 1 — Unlock and install Nura

**Done 2026-12-09, differently from the plan below:** prebuilt v26.12 images, no pmbootstrap and no microSD. Motorola's fastboot flashed `dtbo_a` and `boot_a` (lk2nd) but refused `userdata` ("flash permission denied"), so the rootfs went to `userdata` from lk2nd's own fastboot. The official image boots with SSH off and touch did not work, so the installed image is made from the official one, with SSH by key among its local changes. The first backup was every small partition read with `fastboot fetch` from lk2nd. Details: [devices/river/device.md](../devices/river/device.md).

Unlock with Motorola's code, flash the river DTBO that lk2nd needs, then let pmbootstrap install lk2nd and the generic MSM8953 rootfs ([Nura wiki: Moto G7](<https://wiki.nura.eco/wiki/Motorola_Moto_G7_(motorola-river)>)). Installing the rootfs to a microSD card is the wiki's suggestion, because of eMMC wear. Android will not boot on that slot until the stock DTBO is flashed back.

```bash
# 1. Unlock (wipes the phone)
fastboot oem unlock <CODE>

# 2. DTBO for lk2nd, from the dtbo-lk2nd releases page
fastboot flash dtbo dtbo-motorola-river.img

# 3. Build and install Nura (vendor: qcom, device: msm8953)
pmbootstrap init
pmbootstrap install                    # internal storage
# pmbootstrap install --disk /dev/sdX  # or a microSD card in a reader
pmbootstrap flasher flash_lk2nd
pmbootstrap flasher flash_rootfs       # skip for a microSD install
# Do not flash a kernel: lk2nd finds it inside the rootfs
```

If USB networking works but the screen stays black, the packaged lk2nd predates the river panel support: build lk2nd from its main branch (`make TOOLCHAIN_PREFIX=arm-none-eabi- lk2nd-msm8953`) and flash `build-lk2nd-msm8953/lk2nd.img` to `boot`.

**After the first boot**

- [x] SSH over USB: `ssh user@172.16.42.1` (key only, on the SSH-enabled image)
- [x] Wi-Fi joins your network (after fix 1)
- [x] Telcel data: `nmcli c add type gsm ifname '*' con-name telcel apn internet.itelcel.com`
- [ ] SMS in both directions (done) and a GPS fix (untested)
- [x] Copy `modemst1`, `modemst2`, `fsg` and `persist` off the phone with `dd` before changing anything else; they hold the IMEI and calibration (done with `fastboot fetch` from lk2nd instead, 58 partitions)
- [x] Adreno 506 firmware: not needed by hand; the image's firmware loads after the rootfs mounts (a530_pm4/pfp, 2026-12-09)
- [ ] Calls: switch to the earpiece profile manually in the audio settings, since output switching does not follow the dialer (sound in calls since riverX18)

## Phase 1b — Cameras

The front and depth cameras have drivers only on [draft PR #239](https://github.com/msm8953-mainline/linux/pull/239) (last updated November 23, 2026). The main camera's OV12A10 driver is on the kernel lists (tissot series v5, 720p only). All three stream on river's daily kernel. The G7 is a test bench for camera plumbing; real computer vision work runs on the F5 Pro.

| Camera | Sensor | Mainline status |
| --- | --- | --- |
| Front | s5k4h7yx | Working in draft PR #239 |
| Rear secondary | s5k5e9 | Working in draft PR #239 |
| Rear main (12 MP) | ov12a10 | Driver posted upstream (Xiaomi Mi A1 "tissot" series v5, 2026-11-27); streams 720p on river since 2026-12-11 (river17c); 12 MP modes still need the author |
| Focus motor (VCM) | — | Missing |

**First vision test**

1. ~~Apply PR #239 to the kernel package and rebuild it with `pmbootstrap build --force linux-postmarketos-qcom-msm8953`.~~ Done another way: the camera patches are in the self-built river kernels (river26, river29; [custom-kernel.md](guides/custom-kernel.md)).
2. ~~List the sensors with libcamera's `cam --list` and capture a frame from each.~~ Done: `cam` lists and captures all three (river21b, river26 night test).
3. Run a small OpenCV script on the phone (Alpine's `py3-opencv`) on a captured frame.
4. Writing an ov12a10 driver is a possible later contribution, after the IMU.

Left: step 3 on a captured frame, and a camera app.

## Phase 2 — Bring up the IMU on the SSC buses

The first plan assumed a Motorola sensor hub (an STM32 driven by `stml0xx` or `motosh`, as on the Moto G5 Plus). Research on 2026-12-10 found none on river. Stock Android runs every motion sensor through Qualcomm's ADSP sensor core (SSC): the vendor HAL list loads `sensors.ssc.so`, and river's sensor registry ([sensor\_def\_qcomdev.conf](https://raw.githubusercontent.com/LineageOS/android_device_motorola_river/lineage-23.0/configs/sensors/sensor_def_qcomdev.conf)) places the chips that `android-sensors.txt` names:

| Chip | Function | SSC bus | Address / CS | Interrupt | Mainline driver |
| --- | --- | --- | --- | --- | --- |
| LSM6DSM | Accelerometer, gyroscope | SPI bus `0x1006` | CS 0 | GPIO 42 | `st_lsm6dsx` (`st,lsm6dsm`, WHO\_AM\_I 0x6a) |
| MMC5603NJ | Magnetometer | I2C bus 4 | 0x30 | None (polled) | `mmc5633` (`memsic,mmc5603`), in 7.1 and the msm8953-mainline 7.1.3 branch |
| TMD3702 | Proximity, light | I2C bus 4 | 0x49 | GPIO 43 | None in mainline (`tsl2772` has no TMD3702 compatible); a local polled driver works (river28, in river29 daily: light and proximity read; proximity in iio-sensor-proxy since 2026-12-12, near level provisional; no response to a cover or a hand on 2026-12-18) |

The same registry declares an active "Moto dsp" device at 0x1A on SSC I2C bus 4 (interrupt GPIO 36); it is not an IMU hub, and whether the chip is fitted is unknown. Neither the downstream nor the mainline river device tree has sensor nodes; the Nura kernel log shows no sensor buses.

Sibling MSM8953 phones in msm8953-mainline (daisy, mido, tissot, vince, ysl, kuntao) reach the same kind of sensors without the ADSP: a bit-banged `i2c-gpio` bus on GPIO 14/15 (the `&i2c_4` pins) and stock IIO drivers, "because BLSP is protected by TZ as sensors are normally proxied via ADSP firmware" ([msm8953-xiaomi-daisy.dts](https://raw.githubusercontent.com/msm8953-mainline/linux/7.1.3/main/arch/arm64/boot/dts/qcom/msm8953-xiaomi-daisy.dts)).

For river this is untested. Two parts are inference, not documentation:

- SSC I2C bus 4 = BLSP1 QUP4 on GPIO 14/15. Well supported by the siblings.
- SSC SPI bus `0x1006` = BLSP2 QUP2 (`spi@7af6000`) on GPIO 20-23. Only CS on GPIO 22 comes from the mainline dtsi; MOSI 20, MISO 21 and CLK 23 are inferred. No sibling uses `spi-gpio` for an SSC SPI IMU, so this is new ground.

An alternative keeps the ADSP in charge: a work-in-progress Qualcomm SMGR IIO driver on branch [`barni2000/6.14/smgr`](https://github.com/msm8953-mainline/linux/compare/6.14/main...barni2000/6.14/smgr). It also needs QRTR patches and the binary `sns.reg`, which stock keeps in `/persist/sensors/`.

**Steps (done 2026-12-11/12 on test kernels, now in river29).** Done: pin claim river15; IMU river18; matrix river18/19b, checked against Android 2026-12-12; magnetometer river27 (after the IMU, not first); TMD3702 local polled driver river28; SMGR fallback not needed. Left: compass calibration, working proximity, rotation in Phosh (proximity in iio-sensor-proxy since 2026-12-12, near level provisional). The original plan:

1. ~~Read-only pre-check of `pinmux-pins`~~ Dropped 2026-12-10: pinctrl dumps are against the repo's safety rules, and the file only shows the kernel's own bookkeeping, not TrustZone or ADSP ownership. Instead a test kernel that only claims GPIO 20-23 as inputs (feature roadmap, Track D2) answers the ownership question.
2. **Magnetometer first** (lowest risk, sibling precedent). In the river device tree add an `i2c-gpio` bus on GPIO 14/15 with `memsic,mmc5603` at 0x30; enable `CONFIG_I2C_GPIO` and `CONFIG_MMC5633` (the module is not on the phone). Probe only 0x30 and 0x49, never the whole bus, because of the device at 0x1A. Leave `&i2c_4` and `&spi_6` disabled.
3. **IMU over `spi-gpio`** on GPIO 20-23 with `st,lsm6dsm`, no interrupt at first; success is WHO\_AM\_I 0x6a and an `iio:device`. If it reads 0x00 or 0xff, check pin roles, SPI mode and supplies (the sensor regulators are unknown; `pm8953_l10` and `pm8953_l6` are guesses from the siblings).
4. **Interrupt and mount matrix.** Add GPIO 42, then derive the mount matrix from the registry's axis map (accel 2/-1/3) and check its signs against Android.
5. **Proximity and light.** TMD3702 needs a new driver or a new variant of an existing one; later.
6. **Fallback** if the buses cannot be reached: the SMGR driver; first check whether the `persist` backup holds `sensors/sns.reg`.
7. **Validate against Android** with the table below, then set the mount matrix.

Keep the touch dtb (fix 4) and its `.dtb.orig` as known-good copies before any device-tree experiment.

| Check | Pass condition |
| --- | --- |
| Axes | Each axis reads +1 g and −1 g in the same poses Android recorded |
| At rest | About 9.8 m/s² total lying flat |
| Rate | Matches the rate in `android-sensors.txt` |
| Autorotate | `monitor-sensor` reports the right orientation and the shell rotates |

## Phase 3 — Upstream the sensor work

The G7 is already packaged through the generic `device-qcom-msm8953`, so there is no device package to write; the work lands in the kernel and on the wiki.

msm8953-mainline, pmaports and wiki work is written by Alexander himself: barni2000 does not merge AI-assisted work, and Nura's policy and wiki rules forbid AI-assisted contributions (see [docs/upstream/README.md](upstream/README.md)).

| Where | What | Reviewers |
| --- | --- | --- |
| [msm8953-mainline/linux](https://github.com/msm8953-mainline/linux) | River sensor device-tree nodes (existing drivers `st_lsm6dsx`, `mmc5633`); a new driver only for TMD3702, later | Val Packett (river maintainer) and the MSM8953 team |
| Upstream Linux (linux-arm-msm and linux-iio lists) | The same nodes, after the river board dts is in mainline (only with Val Packett, see [docs/upstream/kernel.md](upstream/kernel.md) section 2); a TMD3702 driver and binding if written | Kernel maintainers |
| [Nura pmaports](https://gitlab.nura.eco/nura/pmaports) | Kernel package bump; `iio-sensor-proxy` rules if needed | Nura team |
| Nura wiki | G7 page: sensors, install steps, the stale lk2nd note | Page maintainer ValPackett; any wiki editor |

- [ ] Ask in the MSM8953 Matrix room whether anyone has started on river's sensors or on the SMGR driver
- [ ] Open a PR with the sensor nodes against msm8953-mainline/linux
- [ ] Fix the wiki note that says lk2nd lacks river panel support

## Phase 4 — Community category

Categories depend on maintainer commitment, not features ([Device Categorization](https://docs.nura.eco/pmaports/main/packaging/device-categorization.html)). The generic MSM8953 port is already community, while the wiki lists `motorola-river` as testing with Val Packett as maintainer; since the G7 ships through the generic package, promotion is agreed with the MSM8953 maintainers and recorded on the wiki rather than a package move.

| Requirement | What it means for the G7 | Status |
| --- | --- | --- |
| Well-documented install on the wiki | Rewrite the G7 page around the generic port and current lk2nd | To do |
| Close-to-mainline kernel | Generic MSM8953 kernel, 7.1.3 | Met |
| Passes `pmbootstrap kconfig check --community` | Checked on the generic kernel package | To check |
| Automatic kernel upgrades work | lk2nd loads the kernel from the rootfs, so upgrades apply on reboot | Verify |
| Upgraded through 3 kernel releases | Test each generic kernel release on the G7 | Needs months |
| Maintainers join release testing | Test each Nura release on the G7 | Ongoing |
| Maintainer owns the device | You and Val Packett | Met (unlocked 2026-12-09) |

1. Agree with Val Packett and the MSM8953 maintainers that river is ready.
2. Show each requirement above in that thread.
3. Update the wiki category and the generic port's device table.

## Risks and open questions

The two risks that could have ended the G7 plan, Motorola refusing the unlock and a touch chip Linux cannot drive, are resolved. The open risks are in Phase 2.

| Risk | Effect | Fallback |
| --- | --- | --- |
| ~~Motorola rejects the unlock data~~ | Resolved: unlocked 2026-12-09 | — |
| ~~Replaced screen uses an unsupported touch chip~~ | Resolved: Himax HX83112A on the BOE panel; patched driver and device tree (fix 4) | A kernel package upgrade needs the out-of-tree module rebuilt |
| ~~SSC bus mapping is inferred (SPI `0x1006` to GPIO 20-23, pin roles)~~ | Resolved: GPIO 20-23 (SPI) and 14/15 (I2C) confirmed by river15, river18 and river27/28 | — |
| ADSP firmware or TZ owns the sensor buses | Bus contention; enabling the hardware QUP may reset the phone | Bit-bang only, keep `&i2c_4` and `&spi_6` disabled; siblings show this works for I2C |
| Unknown "Moto dsp" device at 0x1A on SSC I2C bus 4 | A full bus scan may upset it | Probe only 0x30 and 0x49 |
| Wrong interrupt polarity on GPIO 42/43 | Interrupt storm, boot hang | First experiment without interrupts |
| Bad device tree stops boot | No Nura until repaired | Keep river26 and Nura's own kernel as extlinux entries; recovery drilled 2026-12-12 (Nura's kernel from a RAM image through lk2nd, `artifacts/river/nura/ramboot-nura-7.1.3-msm8953.img`) |
| eMMC wear on a 2019 phone | Storage errors | The rootfs is on internal `userdata` now; move it to microSD if errors appear |
| Draft PR #239 changes under you | Rebase work | Build on top of it and stay in touch with its author |

**Open questions**

- [x] Does Motorola still issue unlock codes for the XT1962-4? Yes: code received and bootloader unlocked on 2026-12-09.
- [x] Which driver and chips sit behind the G7's sensor hub? No hub: LSM6DSM, MMC5603NJ and TMD3702 on the Qualcomm SSC, driven by the ADSP on stock (Phase 2).
- [x] Does the packaged lk2nd include the March 2026 river panel support? Yes: lk2nd 23.1-r0-postmarketos from the v26.12 image detects the BOE panel and the screen works.
- [x] SSC SPI `0x1006` = GPIO 20-23 and I2C bus 4 = GPIO 14/15: yes (river18, river27, river28, bit-banged). Open: whether TZ blocks the hardware QUPs (not tried).
- [ ] Which regulators feed the sensors?
- [x] Does river's `persist` hold `sensors/sns.reg`? Yes, 28163 bytes (backup 2026-12-10-fetch; Android harvest 2026-12-11). The SMGR route was not needed.

## References

- [Nura wiki: Motorola Moto G7 (motorola-river)](<https://wiki.nura.eco/wiki/Motorola_Moto_G7_(motorola-river)>)
- [Nura wiki: Qualcomm MSM8953 generic port](<https://wiki.nura.eco/wiki/Qualcomm_MSM8953_(qcom-msm8953)>)
- [lk2nd PR #654: panels and touchscreens for SDM632 Motorola phones](https://github.com/msm8916-mainline/lk2nd/pull/654) and [lk2nd releases](https://github.com/msm8916-mainline/lk2nd/releases)
- [msm8953-mainline/linux draft PR #239: Moto G7 device tree, cameras, battery](https://github.com/msm8953-mainline/linux/pull/239)
- [Reverse engineering the Motorola sensor hub (Ristovski)](https://ristovski.github.io/posts/moto-sensorhub/) (Moto G5 Plus; river has no such hub)
- [Downstream kernel for river (androidblobs)](https://github.com/androidblobs/kernel_motorola_river)
- [River sensor registry, LineageOS device tree (`sensor_def_qcomdev.conf`)](https://raw.githubusercontent.com/LineageOS/android_device_motorola_river/lineage-23.0/configs/sensors/sensor_def_qcomdev.conf)
- [Motorola bootloader unlock site](https://motorola-global-portal.custhelp.com/app/standalone/bootloader/unlock-your-device-a)
- [Nura Device Categorization](https://docs.nura.eco/pmaports/main/packaging/device-categorization.html)
