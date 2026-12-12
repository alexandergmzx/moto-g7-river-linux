# POCO F5 on Nura (legacy)

> Imported from the earlier planning document "Linux mobile - IMU & Community Roadmap", tab "POCO F5 (legacy)", on 2026-12-10. This file is now the source; the doc is no longer updated.

Archived on December 8, 2026: the POCO F5 (`marble`) leaves the lab (decided December 9, 2026), and the Moto G7 is now the Nura phone. The unit was the 12/256 GB global model, and everything worked on stock Android. This tab keeps the F5 plan as it stood, for reference if an F5 comes back into the plan.

## Decision

The Moto G7 reached a working Linux phone the same night, while the F5 is locked and the Xiaomi unlock takes days.

The rule, set before testing: the G7 becomes the Nura phone if its modem and Wi-Fi work and touch works or has a known fix.

| Gate | Result on the G7 (Nura v26.12, December 9) |
| --- | --- |
| Modem | Registers on Telcel LTE, IMEI intact; LTE data about 13 Mbit/s; SMS sent and received; calls connect (no audio yet) |
| Wi-Fi | Works |
| Touch | Works: the replacement BOE screen has a Himax HX83112A, enabled with a 13-line driver patch and a device-tree node |

Fixes needed on the G7: the Wi-Fi NV file, rmtfs slot suffix, Motorola modem files for tqftpserv, and the Himax touch driver. They are documented in the local repository under devices/river/fixes.

The port is in the wiki's testing category, but its packages live only in iLtanaka's pmaports fork, so it cannot be picked in pmbootstrap yet ([Nura wiki: POCO F5](<https://wiki.nura.eco/wiki/Xiaomi_POCO_F5_/_Redmi_Note_12_Turbo_(xiaomi-marble)>)):

| Area | Status today |
| --- | --- |
| Kernel | Linux 7.2.8 with device patches on the mainline SM8450/SM8475 base |
| Boot | Stock ABL → U-Boot on `boot_b` → extlinux; Android can stay on slot A |
| Packaging | iLtanaka's pmaports fork, branch `marble`, not upstream; no merge request as of November 20, 2026 |
| Display, touch, GPU (Freedreno, Turnip), audio, Wi-Fi, Bluetooth | Working |
| LTE data, SMS, calls | Working; APN set by hand; calls need out-of-tree AudioReach patches |
| GPS | Working with patched libqmi and ModemManager |
| Cameras | Main OV64B40 and ultra-wide IMX355 stream; front, macro, autofocus and flash do not |
| IMU | Accelerometer, gyroscope and magnetometer work through the SLPI; magnetometer not calibrated |
| Fingerprint, NFC, IR | Not working |

**Done means three things:**

1. Accelerometer, gyroscope and magnetometer validated with correct orientation, a calibrated magnetometer and timestamps aligned with camera frames.
2. `device-xiaomi-marble` and its kernel merged into pmaports in the testing category.
3. The port promoted to community, with you as co-maintainer alongside iLtanaka.

## Phase 0 — Arrival checks

Run every stock-Android test first, because Xiaomi's unlock approval can take days. Unlocking erases all data, so it comes last ([Nura wiki: POCO F5](<https://wiki.nura.eco/wiki/Xiaomi_POCO_F5_/_Redmi_Note_12_Turbo_(xiaomi-marble)>)).

**Global or China unit?** Check the model number in *Settings > About phone* (model numbers from the [Nura wiki](<https://wiki.nura.eco/wiki/Xiaomi_POCO_F5_/_Redmi_Note_12_Turbo_(xiaomi-marble)>)):

| Model number | Variant | Unlock path |
| --- | --- | --- |
| 23049PCD8G | POCO F5 (global) | Global Xiaomi Community app |
| 23049PCD8I | POCO F5 (India) | Global Xiaomi Community app |
| 23049RAD8C | Redmi Note 12 Turbo (China) | China path only; not usable for this plan |

**Expected unit:** the global 12/256 GB model; confirm the model and ROM on the phone itself.

**Checklist**

- [ ] Note the model number, RAM/storage and HyperOS version; confirm the ROM is global, not CN, and that no other Xiaomi account is signed in (Settings > Xiaomi account), since Find Device would lock the phone after a reset
- [ ] On stock HyperOS, test screen, touch, Wi-Fi, a Telcel call and data, both rear cameras and GPS, all before unlocking
- [ ] Developer options: confirm the OEM unlocking / Mi Unlock status entries are present
- [ ] In fastboot (Volume Down + Power), check `fastboot getvar unlocked` in case it is already unlocked
- [ ] Request unlock permission: Mi account older than 30 days, Xiaomi Community app 5.3.31 or later set to Global, *Me > Unlock bootloader*; requests open Beijing time; SIM inserted; one device per account per year ([requirements](https://github.com/zenfyrdev/bootloader-unlock-wall-of-shame/blob/main/brands/xiaomi/README.md))
- [ ] Once approved, bind the account in *Developer options > Mi Unlock status* and unlock with the official Mi Unlock tool on a Windows PC
- [ ] Before flashing, capture `adb shell dumpsys sensorservice` and sensor-app logs (the Phase 2 ground truth)
- [ ] Back up `persist`, `modemst1`, `modemst2` and `fsg`: they hold the IMEI and calibration; never erase them
- [ ] Never write the boot-chain LUNs; Xiaomi EDL needs an authorized account, so it is not a recovery path

## Phase 1 — Install the current port

Once unlocked, install from iLtanaka's fork exactly as the wiki describes; this is your baseline before changing anything ([Nura wiki: POCO F5](<https://wiki.nura.eco/wiki/Xiaomi_POCO_F5_/_Redmi_Note_12_Turbo_(xiaomi-marble)>)). Use the dual-boot layout: Android stays on slot A for side-by-side sensor and camera comparisons. Both layouts erase Android's user data, and Android needs a data wipe before its next start.

```bash
# 1. U-Boot on slot B (fastboot: Volume Down + Power); Android stays on slot A
fastboot getvar current-slot # ask twice: the first answer after a reboot can be wrong
fastboot getvar current-slot
fastboot flash boot_b boot-uboot.img # from the u-boot-marble releases
fastboot set_active b
fastboot reboot

# 2. Build the images from iLtanaka's fork
git clone -b marble https://github.com/iLtanaka/pmaports.git
git -C pmaports remote add upstream https://gitlab.nura.eco/nura/pmaports.git
git -C pmaports fetch --depth=1 upstream main
pmbootstrap --aports=./pmaports init # vendor: xiaomi, codename: marble, UI: Phosh or Plasma Mobile
pmbootstrap build firmware-xiaomi-marble # must be built first
pmbootstrap install --split # add --fde --add postmarketos-buffybox-unl0kr for encryption

# 3. Phone: hold Volume Down while U-Boot starts → "Enable USB mass storage"
scripts/marble-install list # from the u-boot-marble repository
scripts/marble-install install --layout dual --pmos-size 64G --dry-run
scripts/marble-install install --layout dual --pmos-size 64G
```

**After the first boot**

- [ ] Set Telcel's APN by hand: Nura does not detect it
- [ ] For GPS, install libqmi with commit 532de37 and ModemManager with MR 1463, then test `mmcli -m 0 --location-enable-gps-nmea --location-enable-gps-raw`
- [ ] If the phone boots Android again, ABL fell back to slot A after repeated boots: run `fastboot set_active b`
- [ ] Record a baseline: `uname -a`, `dmesg`, which cameras stream, battery drain at idle. You will compare against it in every later phase.
- [ ] Say hello to iLtanaka (maintainer) and Halhadus (tester); you will need them for Phases 3 and 4.

## Phase 1b — Validate the cameras and start computer vision

Both rear cameras stream today, so computer vision can start on day one; the missing front and macro sensors and autofocus are where you can contribute. Frames go through camss and libcamera's software ISP ([Nura wiki: POCO F5](<https://wiki.nura.eco/wiki/Xiaomi_POCO_F5_/_Redmi_Note_12_Turbo_(xiaomi-marble)>)).

**Camera validation**

| Sensor | Position | Status | Mode |
| --- | --- | --- | --- |
| OmniVision OV64B40 (64 MP) | Rear main | Streams | 4624×3472, 30 fps |
| Sony IMX355 (8 MP) | Rear ultra-wide | Streams | 1640×1232, 120 fps |
| Samsung S5K3P9SP04 (16 MP) | Front | Not enabled | — |
| GalaxyCore GC02M1 (2 MP) | Rear macro | Not enabled | — |

- [ ] `cam -l` lists the OV64B40 and the IMX355
- [ ] The OV64B40 tuning file with BlackLevel 4096 is at `/usr/share/libcamera/ipa/simple/ov64b40.yaml`; without it the image is gray
- [ ] Account for the device-tree rotation: 270° for the OV64B40, 90° for the IMX355
- [ ] Record with the hardware encoder through ffmpeg `h264_v4l2m2m`; plasma-camera records in software
- [ ] Save `dmesg` and libcamera logs for any failure and report them to iLtanaka
- [ ] Possible contributions: enable the front and macro sensors, then autofocus

**First computer-vision pipeline (ultra-wide IMX355)**

1. **Capture:** feed frames into OpenCV through GStreamer's `libcamerasrc` and an `appsink`, or through PipeWire.
2. **Pick a mode:** the IMX355's 1640×1232 at 120 fps suits fast motion; image processing runs on the CPU (libcamera's software ISP), and the Adreno 725 is available through Freedreno (OpenGL) and Turnip (Vulkan) for heavier filters.
3. **Calibrate:** run a checkerboard calibration in OpenCV; a wide lens may need the fisheye model instead of the standard one.
4. **First task:** detect ArUco markers and estimate their pose; it doubles as a check that the calibration is right.
5. **Later:** after Phase 2, log IMU samples alongside frames for visual-inertial work.

## Phase 2 — Validate the IMU

On the POCO F5 the accelerometer, gyroscope, magnetometer, light and proximity sensors already work through the SLPI sensor core, so this phase validates rather than implements: correct axes, a calibrated magnetometer and timestamps that line up with camera frames ([Nura wiki: POCO F5](<https://wiki.nura.eco/wiki/Xiaomi_POCO_F5_/_Redmi_Note_12_Turbo_(xiaomi-marble)>)). On SD845-and-newer Qualcomm chips the hypervisor blocks direct sensor access, so every sensor is read through the Sensor Low Power Island (SLPI) DSP ([Nura wiki: Snapdragon Sensor Core](https://wiki.nura.eco/wiki/Qualcomm_Snapdragon_Sensor_Core)).

| Layer | Role | POCO F5 status |
| --- | --- | --- |
| SLPI firmware | DSP that owns the sensors | Running on the port |
| hexagonrpcd | Serves the DSP its sensor config and registry files from Android | Running |
| [libssc](https://libssc.dylanvanassche.be/docs/) | Talks to the SLPI over QMI; upstream supports `accel`, `magn`, `light`, `proximity`, `rotv` | Gyroscope works on the port; find out how it is read |
| iio-sensor-proxy | D-Bus service desktop apps use | Accelerometer, compass, light, proximity only |

**Steps**

1. **Capture references on stock Android (Phase 0).** Run `adb shell dumpsys sensorservice > android-sensors.txt` to record every sensor's name, vendor and rate. With a sensor test app, log accelerometer, gyroscope and magnetometer readings lying flat, then rotated 90° about each axis. These are your ground truth for axis orientation.
2. **Confirm the DSP path on Nura.** Check the SLPI remoteproc state is `running`, `hexagonrpcd` is active, and `qrtr-lookup` lists service 400 (the Sensor Core).
3. **Read every sensor.** `ssccli --sensor accel`, then `magn`, `light`, `proximity`; add `--debug` on failures. Ask iLtanaka how the gyroscope is read (a patched libssc or something else) and read it the same way. The porter's [marble-device-support](https://github.com/iLtanaka/marble-device-support) layer already ships the accelerometer mount matrix (a udev rule for libssc) and an iio-sensor-proxy rule that enables the accelerometer and proximity sensor; install it before comparing axes.
4. **Magnetometer.** Compare its X/Y/Z vector against the stock-Android log, fix any axis flip with the device's mount matrix ([Nura wiki: Magnetometer](https://wiki.nura.eco/wiki/Magnetometer)), then calibrate it: the port ships it uncalibrated.
5. **Gyroscope.** Check its bias at rest and its axes against Android. If its support is out of tree, help upstream it to libssc.
6. **Expose the IMU to your computer-vision code.** Since iio-sensor-proxy has no gyroscope API, read libssc directly. It is GObject-based, so Python works through PyGObject; a small bridge can publish `sensor_msgs/Imu` for ROS2.
7. **Upstream.** Send calibration and mount-matrix fixes with the device package.

**Validation**

| Sensor | Test | Pass when |
| --- | --- | --- |
| Accelerometer | Lie flat, then on each edge | About 9.8 m/s² on the expected axis, matching the Android log |
| Gyroscope | Rotate slowly about each axis | Sign and axis match the Android log; near 0 rad/s at rest |
| Magnetometer | Turn a full circle flat | Heading sweeps 0–360° smoothly in `monitor-sensor` |
| Sample rate | Stream 60 s | Rate matches what you requested, no gaps |
| Timestamps | Log IMU with camera frames | Clock domain known, so IMU and frames can be aligned |

## Phase 3 — Get into Nura's repo (testing)

Testing is the entry category and its bar is low: a close-to-mainline kernel no older than the oldest supported LTS, built with LLVM, and a port that builds and boots ([Device Categorization](https://docs.nura.eco/pmaports/main/packaging/device-categorization.html)). The 7.2-based fork already clears the kernel bar, so this phase is packaging plus upstreaming the port's out-of-tree patches, done together with iLtanaka.

**Merge request contents**

| Package | What goes in | Note |
| --- | --- | --- |
| `device-xiaomi-marble` | `deviceinfo`, APKBUILD, udev rules, hexagonrpcd config, UCM2 voice profile | `deviceinfo_flash_kernel_on_update="false"`: boot-deploy writes the kernel and DTB to `/boot`, `boot_b` is never rewritten |
| Kernel | The marble patches on the SM8450/SM8475 base | Prefer a shared SM8450-family kernel package over a device-only fork, if one exists |
| `firmware-xiaomi-marble` | GPU, DSP, Wi-Fi, modem and SLPI firmware, plus sensor config files | Packaging firmware in pmaports is the preferred method ([Firmware Packages](https://docs.nura.eco/pmaports/main/packaging/firmware-packages.html)) |
| U-Boot | `boot-uboot.img` from u-boot-marble, chainloaded by the stock ABL | Decide with the Nura team how a chainloaded U-Boot is shipped |

**Out-of-tree patches to upstream**

- [ ] GPS: libqmi commit 532de37 and ModemManager MR 1463 (client identification for QMI LOC)
- [ ] Calls: AudioReach voice routing patches for `snd-q6apm` and `snd-soc-sc8280xp`, plus the DSP voice profile
- [ ] Speakers: the `aw88261` fixes for the AW88263S register layout
- [ ] Charging: the Xiaomi authentication handshake in `qcom_battmgr` (about 23 W)
- [ ] Cameras: shared RCG ops in `camcc-sm8450`, camss C-PHY lane tables and IOMMU mask, the out-of-tree `ov64b40` driver
- [ ] Video encoding: the Iris secure buffer region
- [ ] Haptics: the out-of-tree PM8350B driver

**Checklist**

- [ ] Kernel builds with LLVM
- [ ] `pmbootstrap build` passes for every new package against upstream pmaports
- [ ] Open the MR; you are listed as a maintainer alongside iLtanaka
- [ ] After merge: remove the "not yet added" notice from the wiki page

## Phase 4 — Promote to community

Community has no fixed feature list; it asks for a well-kept kernel and maintainers who show up for releases ([Device Categorization](https://docs.nura.eco/pmaports/main/packaging/device-categorization.html)). The slowest requirement is time: the kernel must go through at least three upgrades while in the repo.

| Requirement | What it means for the POCO F5 | Status |
| --- | --- | --- |
| Well-documented install on the wiki | Rewrite the page for the official package, not the fork | To do |
| Close-to-mainline kernel | Already 7.2-based | Met |
| Passes `pmbootstrap kconfig check --community` (incl. firewall) | Run it on the kernel package and fix the flagged options | To check |
| Automatic kernel upgrades work | boot-deploy already writes new kernels to `/boot` through U-Boot and extlinux | Verify on the packaged version |
| Upgraded through 3 kernel releases | Track each mainline release in the kernel package | Needs months |
| Kernel no older than 6 months | Keep rebasing; never let it sit | Ongoing |
| Maintainers join the release workflow | Join the testing channel and test each Nura release on the device | Ongoing |
| Maintainer owns the device | You and iLtanaka | Met with the device in hand |

**Promotion request**

1. Confirm every requirement above in a checklist on the MR.
2. Open an MR that moves the device files from `testing` to `community`.
3. Allow at least one week of review; the MR needs four approvals from Nura team members.
4. After merge: update the wiki category and enable prebuilt images for the device.

## Risks and open questions

The two risks most likely to stall everything come before Nura is even installed: a China unit, and Xiaomi not granting the unlock.

| Risk | Impact | Mitigation |
| --- | --- | --- |
| A China model | No global unlock path | Check for the global model and ROM first; do not use a China unit for this plan |
| Xiaomi denies or delays the unlock (account under 30 days, one device per year, China unit) | Blocks every phase | Use a Mi account older than 30 days; confirm a global model and check `fastboot getvar unlocked` first |
| Unlock approval takes long | Stock tests and the unlock drift apart | Finish every stock test first |
| Many out-of-tree patches (GPS, calls, charging, cameras) | Slow review for the testing MR | Upstream them in pieces before the MR |
| ABL falls back to slot A after repeated boots | Nura seems to vanish | `fastboot set_active b` |
| EDL is unusable | A bad write to the boot chain can brick the phone | Write only LUN 0; back up `persist`, `modemst1`, `modemst2`, `fsg` |
| Magnetometer uncalibrated | Wrong heading for computer vision | Calibrate in Phase 2 |
| Porter becomes unavailable | You maintain alone | The Nura fork has been quiet since October 20 while the porter works on other marble projects; learn the kernel tree early; community allows a single maintainer |

**Open questions**

- [ ] How does the port read its gyroscope: patched libssc or something else?
- [ ] Is there a shared SM8450-family kernel package in pmaports to target?
- [ ] Does the kernel build with LLVM today?
- [ ] What is the dependable way to back up `persist`, `modemst1`, `modemst2` and `fsg`, which are not on LUN 0?
- [ ] What clock do libssc sample timestamps use, for aligning IMU with camera frames?

## References

- [Nura wiki: Xiaomi POCO F5 / Redmi Note 12 Turbo](<https://wiki.nura.eco/wiki/Xiaomi_POCO_F5_/_Redmi_Note_12_Turbo_(xiaomi-marble)>) — install, boot flow, hardware status, patches
- [iLtanaka's pmaports fork](https://github.com/iLtanaka/pmaports) — branch `marble`
- [Nura wiki: Qualcomm Snapdragon Sensor Core](https://wiki.nura.eco/wiki/Qualcomm_Snapdragon_Sensor_Core) — SLPI, hexagonrpcd, libssc
- [Nura wiki: Sensors](https://wiki.nura.eco/wiki/Sensors) and [Magnetometer](https://wiki.nura.eco/wiki/Magnetometer) — testing and mount matrix
- [libssc documentation](https://libssc.dylanvanassche.be/docs/) and [source](https://codeberg.org/DylanVanAssche/libssc)
- [hexagonrpcd man page](https://manpages.ubuntu.com/manpages/plucky/man1/hexagonrpcd.1.html) — which Android files it serves
- [Nura docs: Device Categorization](https://docs.nura.eco/pmaports/main/packaging/device-categorization.html)
- [Nura docs: Firmware Packages](https://docs.nura.eco/pmaports/main/packaging/firmware-packages.html)
- [Xiaomi HyperOS unlock requirements](https://github.com/zenfyrdev/bootloader-unlock-wall-of-shame/blob/main/brands/xiaomi/README.md)
