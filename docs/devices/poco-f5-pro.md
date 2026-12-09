# POCO F5 Pro — LineageOS, root and ROS 2

> Imported from the earlier planning document "Linux mobile - IMU & Community Roadmap", tab "POCO F5 Pro", on 2026-12-10. This file is now the source; the doc is no longer updated.

The F5 Pro (`mondrian`, 23013PC75G, 12/256 GB) gets official LineageOS (current builds are Android 17), then Magisk root and an Ubuntu chroot running ROS 2 Humble; its cameras and IMU reach ROS 2 through an Android bridge app, because Android keeps them behind its own services ([LineageOS install guide](https://wiki.lineageos.org/devices/mondrian/install/variant1/)). It is the fast phone for computer vision, separate from the Moto G7 Nura work. Its 30 W Qi wireless charging is listed as supported on LineageOS.

## Before unlocking

- [ ] Model is exactly 23013PC75G
- [ ] Stock firmware is Android 15 with the latest security update; install pending HyperOS updates while they stay on Android 15, and recheck the guide before taking an Android 16 one
- [ ] On stock, confirm SMS, calls and VoLTE once, so the carrier profile is provisioned
- [ ] Remove every Google account (factory reset protection) and back up internal storage

## Unlock

1. Request the unlock with a Xiaomi account older than 30 days in the Xiaomi Community app (*Me > Unlock bootloader*; requests open Beijing), and link the account in *Developer options > Mi Unlock status*.
2. After approval and the wait Mi Unlock shows, unlock with Mi Unlock on a Windows PC; this wipes the phone.

## Install LineageOS

```bash
# Fastboot: power off, then hold Volume Down + Power
fastboot flash boot boot.img
fastboot flash dtbo dtbo.img
fastboot flash vendor_boot vendor_boot.img
fastboot reboot bootloader
fastboot flash recovery recovery.img
fastboot reboot recovery          # the LineageOS logo must appear

# In LineageOS Recovery: Factory reset > Format data,
# then Apply update > Apply from ADB
adb -d sideload lineage-<version>-mondrian-signed.zip
# Sideload any add-on (such as Google apps) the same way before the first boot,
# then choose Reboot system now
```

A sideload that stops at 47% or prints `adb: failed to read command` can still have succeeded; a signature failure on the LineageOS zip means a corrupt download.

## Root and ROS 2

| Layer | What runs there |
| --- | --- |
| LineageOS | Base system, without built-in root since 17.1 ([XDA](https://www.xda-developers.com/lineageos-dropping-superuser-addonsu-implementation-favor-magisk-manager)) |
| Magisk | Root |
| Ubuntu 22.04 arm64 chroot | ROS 2 Humble from apt ([arm64 guide](https://learn.arm.com/install-guides/ros2/)), OpenCV, your nodes |
| [sensors\_for\_ros](https://github.com/sloretz/sensors_for_ros) | Publishes cameras, accelerometer, gyroscope, magnetometer, barometer and light as ROS 2 topics; Humble only, built from source with the Android NDK |
| Desktop (optional) | RViz and Gazebo over Wi-Fi via DDS |

1. Root with Magisk, following its install guide.
2. Build an Ubuntu 22.04 arm64 rootfs, bind-mount `/proc`, `/sys` and `/dev`, and install ROS 2 Humble.
3. Build and install sensors\_for\_ros, then run `ros2 topic list` inside the chroot.

- [ ] DDS discovery works between the bridge app and the chroot on the same phone
- [ ] Camera frame rate through the bridge is enough for vision nodes (`ros2 topic hz`)

Rootless Termux with proot is not a fallback: a 2024 report had every node fail with `getifaddrs: Permission denied` ([ROS Discourse](https://discourse.openrobotics.org/t/discussion-ros2-on-mobile-devices/15289/30)). [jros2](https://discourse.openrobotics.org/t/getting-ros-2-running-on-android-it-s-easier-than-you-think/54606) (May 2026) is an option for a custom bridge app in Java.

## Risks

| Risk | Effect | Fallback |
| --- | --- | --- |
| HyperOS moves the F5 Pro to Android 16 before unlock | LineageOS firmware requirement may change | Recheck the install guide before updating |

## References

- [LineageOS install guide for mondrian](https://wiki.lineageos.org/devices/mondrian/install/variant1/)
- [LineageOS builds for mondrian (TheCustomROM)](https://thecustomrom.com/roms/lineageos/mondrian)
- [sensors\_for\_ros](https://github.com/sloretz/sensors_for_ros)
- [Xiaomi HyperOS unlock requirements](https://github.com/zenfyrdev/bootloader-unlock-wall-of-shame/blob/main/brands/xiaomi/README.md)
