# Moto G7 on Nura — IMU, CV & Community Roadmap

> Imported from the earlier planning document "Linux mobile - IMU & Community Roadmap", tab "Moto G7 on Nura", on 2026-12-10. This file is now the source; the doc is no longer updated.

Dec 9, 2026 · @Alexander Gomez

## Goal and starting point

The goal is a Moto G7 (codename `motorola-river`, XT1962-4, 4/64 GB) on Nura with a working IMU, upstreamed so the device can move from testing to the community category. The G7 already runs the generic MSM8953 mainline port, so the contribution is what is missing: the accelerometer and other sensors, which stock Android runs through Qualcomm's ADSP sensor core, not a Motorola sensor hub (see Phase 2). The POCO F5 Pro (`mondrian`) runs LineageOS with ROS 2 for heavier computer vision, and the POCO F5 leaves the lab: the G7 passed its own tests on December 9.

The POCO F5 Pro plan is in POCO F5 Pro, and the archived POCO F5 plan in POCO F5 (legacy).

## Decision: the POCO F5 leaves the lab

Decided on December 9, 2026: the Moto G7 runs Nura with Wi-Fi, LTE data, SMS, calls (no audio yet) and touch, after four fixes kept in the local repository. The POCO F5 leaves the lab. The decision, its evidence and the F5 plan are in [POCO F5 (legacy)](archive/poco-f5.md).

The G7 boots the generic MSM8953 mainline port (kernel 7.1.3) with Wi-Fi, mobile data, SMS and GPS working; audio and every sensor are broken ([Nura wiki: Moto G7](<https://wiki.nura.eco/wiki/Motorola_Moto_G7_(motorola-river)>)).

| Feature | State | Note |
| --- | --- | --- |
| Flashing, USB networking, storage, microSD | Works |  |
| Screen, touch | Works | Panel support merged into lk2nd on March 4, 2026 ([PR #654](https://github.com/msm8916-mainline/lk2nd/pull/654)); a replaced screen may carry a touch chip Linux lacks |
| 3D acceleration | Works | Adreno 506; the generic package needs the GPU firmware installed by hand ([MSM8953 port](<https://wiki.nura.eco/wiki/Qualcomm_MSM8953_(qcom-msm8953)>)) |
| Wi-Fi, Bluetooth | Works |  |
| Mobile data, SMS, GPS | Works |  |
| Calls | Partial | No audio path |
| Battery | Partial | Fuel gauge overreacts to voltage swings ([draft PR #239](https://github.com/msm8953-mainline/linux/pull/239)) |
| Camera | Partial | Front and wide sensors in the draft PR; the main camera has no driver |
| Audio, haptics | Broken |  |
| Accelerometer, magnetometer, light, proximity | Broken | The Phase 2 target |

**Done means**

1. The accelerometer (and any gyroscope or magnetometer the hub exposes) reports correct axes on Nura, checked against Android's readings.
2. The driver and device-tree changes are merged into the msm8953-mainline kernel and sent upstream.
3. The wiki page shows the new state, and `motorola-river` moves from testing to community with a named maintainer.

**Other devices in the plan**

| Device | Role | Status |
| --- | --- | --- |
| POCO F5 Pro | LineageOS + Magisk; ROS 2 Humble in an Ubuntu chroot for vision prototyping on the Snapdragon 8+ Gen 1 | On HyperOS 3.0.5 (Android 15); bootloader unlock pending |
| Pixel 6a | Stock Android for now; later GrapheneOS, LineageOS or Nura experiments | Not in the lab yet |
| iPad 9 | Tester for Project Cascadia's A13 track (iPad 9 is on its next-devices list) | Needs an RP2350 board and the iPad's own IM4M; A13 track quiet since November 3, while work moved to A5, A10 (iPad 7, GPU) and A12 (iPad 8, GPU) |

**Roadmap at a glance** (the doc's diagram, as text): make the IMU work first, then upstream it; community takes months of upkeep.

1. **Phase 0 — Arrival checks.** Check model, touch and Telcel 4G; request Motorola's unlock code before anything else.
   *Gate: bootloader unlocked.*
2. **Phase 1 — Install Nura.** DTBO, lk2nd and the generic MSM8953 rootfs on microSD; Telcel APN; then the two mainline cameras.
   *Gate: Wi-Fi, data, SMS and GPS work on Nura.*
3. **Phase 2 — Bring up the IMU** (the main contribution). Map Motorola's sensor hub, reproduce its protocol, write the IIO driver, validate against Android.
   *Gate: accelerometer passes validation.*
4. **Phase 3 — Upstream.** Driver and device tree to msm8953-mainline, then upstream Linux; update the wiki.
   *Gate: driver merged.*
5. **Phase 4 — Community category.** Three kernel upgrades, release testing, agreement with the MSM8953 maintainers.

Each phase ends at a gate; Phase 2 is the contribution, and Phases 3 and 4 depend on it landing.

## Phase 0 — Arrival checks


- [ ] Model is XT1962-4 with 4 GB RAM and 64 GB storage (Settings > About phone)
- [ ] Touch responds across the whole replaced screen, edges and corners included
- [ ] Telcel SIM: a call, an SMS and 4G data (XT1962-4 lists LTE bands 4, 7 and 66, per [DeviceBeast](https://devicebeast.com/devices/motorola-moto-g7-lte-a-latam-64gb-xt1962-4))
- [ ] Wi-Fi, Bluetooth, a GPS fix, front and rear cameras
- [ ] Developer options: enable OEM unlocking and USB debugging
- [ ] In fastboot (Power + Volume Down), run `fastboot oem get_unlock_data`, join the lines without spaces and request a code on [Motorola's unlock site](https://motorola-global-portal.custhelp.com/app/standalone/bootloader/unlock-your-device-a); if Motorola says the device is not eligible, return it
- [ ] Record Phase 2's ground truth: `adb shell dumpsys sensorservice > android-sensors.txt`, then log the accelerometer with a sensor app lying flat and rotated 90° about each axis
- [ ] List the sensor hub's firmware and config files: `adb shell ls -R /vendor/firmware /vendor/etc | grep -i -E 'sensor|hub'`

## Phase 1 — Unlock and install Nura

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

- [ ] SSH over USB: `ssh user@172.16.42.1`
- [ ] Wi-Fi joins your network
- [ ] Telcel data: `nmcli c add type gsm ifname '*' con-name telcel apn internet.itelcel.com`
- [ ] SMS in both directions and a GPS fix
- [ ] Copy `modemst1`, `modemst2`, `fsg` and `persist` off the phone with `dd` before changing anything else; they hold the IMEI and calibration
- [ ] Install the Adreno 506 firmware by hand; the generic package does not pull it ([MSM8953 port](<https://wiki.nura.eco/wiki/Qualcomm_MSM8953_(qcom-msm8953)>))
- [ ] Calls: switch to the earpiece profile manually in the audio settings, since output switching does not follow the dialer

## Phase 1b — Cameras

Two of the G7's cameras have mainline drivers, both only in a draft kernel PR, and the 12 MP main camera has none ([draft PR #239](https://github.com/msm8953-mainline/linux/pull/239), last updated November 23, 2026). The G7 is a test bench for camera plumbing; real computer vision work runs on the F5 Pro.

| Camera | Sensor | Mainline status |
| --- | --- | --- |
| Front | s5k4h7yx | Working in draft PR #239 |
| Rear secondary | s5k5e9 | Working in draft PR #239 |
| Rear main (12 MP) | ov12a10 | No driver yet |
| Focus motor (VCM) | — | Missing |

**First vision test**

1. Apply PR #239 to the kernel package and rebuild it with `pmbootstrap build --force linux-postmarketos-qcom-msm8953`.
2. List the sensors with libcamera's `cam --list` and capture a frame from each.
3. Run a small OpenCV script on the phone (Alpine's `py3-opencv`) on a captured frame.
4. Writing an ov12a10 driver is a possible later contribution, after the IMU.

## Phase 2 — Bring up the IMU behind the sensor hub

The G7's motion sensors sit behind Motorola's sensor hub, a separate microcontroller that mainline Linux has no driver for; the draft kernel PR lists the proximity sensor as "not part of the sensor hub" ([PR #239](https://github.com/msm8953-mainline/linux/pull/239)). On the Moto G5 Plus that hub is an STM32L051T8 running Motorola firmware, with a BMI160 accelerometer and an AKM09912 magnetometer behind it, driven by the `stml0xx` kernel driver ([Ristovski, 2021](https://ristovski.github.io/posts/moto-sensorhub/)). The G7's chips and driver are still to be confirmed.

**Steps**

1. **Map the hub on the G7.** In the downstream kernel ([androidblobs/kernel\_motorola\_river](https://github.com/androidblobs/kernel_motorola_river)), find the hub's device-tree node and defconfig: I2C bus and address, interrupt and reset GPIOs, firmware file name, and whether `stml0xx` or `motosh` binds it.
2. **Match it to Android.** Read the sensor names and vendors in Phase 0's `android-sensors.txt` to learn which chips are behind the hub.
3. **Reach it from Nura.** Add the hub to the river device tree with plain I2C access and confirm it answers with `i2cdetect`.
4. **Reproduce the protocol in userspace.** From the downstream driver's command map (reset, firmware version, sensor enable, data read), talk to the hub from Python over `/dev/i2c-N` until accelerometer samples come back.
5. **Check the firmware question.** On the G5 Plus the MCU keeps its firmware in its own flash and Android only reflashes it on a version change; if the G7 works the same way, Nura needs no proprietary blob.
6. **Write the kernel driver.** An IIO driver plus a device-tree binding, accelerometer first, so `iio-sensor-proxy` and `monitor-sensor` pick it up.
7. **Validate against Android** with the table below, then set the mount matrix.

| Check | Pass condition |
| --- | --- |
| Axes | Each axis reads +1 g and −1 g in the same poses Android recorded |
| At rest | About 9.8 m/s² total lying flat |
| Rate | Matches the rate in `android-sensors.txt` |
| Autorotate | `monitor-sensor` reports the right orientation and the shell rotates |

## Phase 3 — Upstream the sensor work

The G7 is already packaged through the generic `device-qcom-msm8953`, so there is no device package to write; the work lands in the kernel and on the wiki.

| Where | What | Reviewers |
| --- | --- | --- |
| [msm8953-mainline/linux](https://github.com/msm8953-mainline/linux) | Sensor-hub driver, its binding and the river device-tree node, coordinated with draft PR #239 | Val Packett (river maintainer) and the MSM8953 team |
| Upstream Linux (linux-arm-msm and linux-iio lists) | The same driver and binding, once settled in the MSM8953 tree | Kernel maintainers |
| [Nura pmaports](https://gitlab.nura.eco/nura/pmaports) | Kernel package bump; `iio-sensor-proxy` rules if needed | Nura team |
| Nura wiki | G7 page: sensors, install steps, the stale lk2nd note | Anyone |

- [ ] Ask in the MSM8953 Matrix room whether anyone has started on the Motorola hub; other Motorola MSM8953 phones may share it
- [ ] Open the driver against msm8953-mainline/linux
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
| Maintainer owns the device | You and Val Packett | Met once unlocked |

1. Agree with Val Packett and the MSM8953 maintainers that river is ready.
2. Show each requirement above in that thread.
3. Update the wiki category and the generic port's device table.

## Risks and open questions

The two risks that could end the G7 plan both show up in Phase 0: Motorola refusing the unlock and a touch chip Linux cannot drive.

| Risk | Effect | Fallback |
| --- | --- | --- |
| Replaced screen uses an unsupported touch chip | Display works, touch does not | SSH plus a USB-OTG mouse; ask Val Packett for a matching device tree |
| Sensor hub protocol is undocumented | Phase 2 takes longer | The downstream `stml0xx` / `motosh` source is the specification |
| Hub needs Motorola firmware loaded by Linux | A proprietary blob in the package | Check Phase 2 step 5 before writing the driver |
| eMMC wear on a 2019 phone | Storage errors | Run the rootfs from microSD |
| Draft PR #239 changes under you | Rebase work | Build on top of it and stay in touch with its author |

**Open questions**

- [ ] Does Motorola still issue unlock codes for the XT1962-4?
- [ ] Which driver and chips sit behind the G7's sensor hub?
- [ ] Does the packaged lk2nd include the March 2026 river panel support?

## References

- [Nura wiki: Motorola Moto G7 (motorola-river)](<https://wiki.nura.eco/wiki/Motorola_Moto_G7_(motorola-river)>)
- [Nura wiki: Qualcomm MSM8953 generic port](<https://wiki.nura.eco/wiki/Qualcomm_MSM8953_(qcom-msm8953)>)
- [lk2nd PR #654: panels and touchscreens for SDM632 Motorola phones](https://github.com/msm8916-mainline/lk2nd/pull/654) and [lk2nd releases](https://github.com/msm8916-mainline/lk2nd/releases)
- [msm8953-mainline/linux draft PR #239: Moto G7 device tree, cameras, battery](https://github.com/msm8953-mainline/linux/pull/239)
- [Reverse engineering the Motorola sensor hub (Ristovski)](https://ristovski.github.io/posts/moto-sensorhub/)
- [Downstream kernel for river (androidblobs)](https://github.com/androidblobs/kernel_motorola_river)
- [Motorola bootloader unlock site](https://motorola-global-portal.custhelp.com/app/standalone/bootloader/unlock-your-device-a)
- [Nura Device Categorization](https://docs.nura.eco/pmaports/main/packaging/device-categorization.html)
