# Guides

How-tos distilled from the work on river (Moto G7) since 2026-12-09. Commands that write
to a phone need Alexander's yes first (lab safety rules). Owners of another river: read
[flashing-river.md](flashing-river.md) and [backups.md](backups.md) first, and compare your panel and
battery with [device.md](../../devices/river/device.md#identity); this phone has a replacement screen.

| Guide | What it covers |
| --- | --- |
| [new-phone-before-linux.md](new-phone-before-linux.md) | **Step one for any new phone:** test every feature and capture stock Android's ground truth before unlocking or installing Linux, and why |
| [flashing-river.md](flashing-river.md) | Both fastboots, DTBO and lk2nd from Motorola's, the rootfs to `userdata` from lk2nd's |
| [shell-without-touch.md](shell-without-touch.md) | Build an SSH-enabled copy of the official image with `debugfs`, and why the debug shell did not work |
| [backups.md](backups.md) | Partitions with `scripts/backup-modem.sh`, the root filesystem with `scripts/river-rootfs-backup.sh`, rebuilding the restore image, and the no-restore rule |
| [modem-and-sim.md](modem-and-sim.md) | Modem fixes in symptom order, SIM PIN, Telcel data, SMS, bands and 2G/3G/4G results |
| [building-the-touch-module.md](building-the-touch-module.md) | Building the patched Himax module on the phone against the running kernel |
| [river9-session.md](river9-session.md) | Session sheet for first sound: river9, codec over SPI, SLIMbus, the tone generator, then playback measured on the PC first |
| [audio-plan.md](audio-plan.md) | River audio bring-up: milestones from codec control to Phosh, merged from three draft plans after two reviews |
| [slimbus-first-test.md](slimbus-first-test.md) | First audio step: bring up only the SLIMbus controller and check that the codec answers on the bus, with test kernel river6. Run 2026-12-10 (evening, Mexico City): codec answered on SLIMbus ([log](../../devices/river/logs/2026-12-10-river6-slimbus.txt)) |
| [charger-approval.md](charger-approval.md) | One page: what the charger test changes, what protects the battery, what does not, and what Alexander approves step by step |
| [charger-first-test.md](charger-first-test.md) | Plan, complete register list and pre-flight reads for the first supervised test of a local PMI632 charger driver. The river2 build never ran; a river29-based build ran three supervised pulses on 2026-12-15 ([record](../../devices/river/approvals/river29-charging-pulses.md)) |
| [custom-kernel.md](custom-kernel.md) | A river kernel with the pending battery, flash and touch series: build on the PC, boot from RAM through lk2nd with `scripts/river-ramboot-image.sh`. Built and booted 2026-12-10 |
| [upgrading-river.md](upgrading-river.md) | `apk upgrade` without losing the fixes or the boot menu: what packages rewrite, the kernel hold, the read-only check, a 15-minute drill |
| [android-harvest.md](android-harvest.md) | Ground truth from stock Android: what to capture per subsystem, the session order (U0, H, O, U1), the blocklist, privacy, and the read-only kit `scripts/android-harvest/` with its self-test. River run done 2026-12-11/12 (Mexico City); results in [android-ground-truth-2026-12-11.md](../research/android-ground-truth-2026-12-11.md) |
| [fm-radio.md](fm-radio.md) | FM radio: the shared V4L2 client `scripts/fm-radio` (playback tested on X03 and X04, compliance on X06; the installed kernel riverX18 has the receiver), and the older river31 tool `scripts/river-radio.py`. For the radio app see phone-apps.md |
| [esp32-debugging.md](esp32-debugging.md) | Debugging an ESP32-S3 through its own USB port with one command, from a PC or from the phone |
| [charging.md](charging.md) | Charging River under Linux: which charger gives what, what the status says, what to do when it does not charge |
| [river-fastboot-topup.md](river-fastboot-topup.md) | Charging river in Motorola's fastboot: when, the steps, what voltage to expect, and combining it with a partition backup |
| [river-camera-app.md](river-camera-app.md) | The installed camera app (Snapshot), how to check each of the three cameras, and one alternative (Plasma Camera) with its size and install and removal commands |
| [phone-apps.md](phone-apps.md) | Everyday apps on Phosh: which app for what, their state, and installing the Alpine packages with `scripts/river-packages.sh` |
