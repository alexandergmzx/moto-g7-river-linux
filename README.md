# Mainline Linux on the Motorola Moto G7

![Nura and Phosh running on the Moto G7, with Sound Settings and terminal hardware detection](docs/media/river/portfolio-cover.png)

This project documents bringing up Linux on the Moto G7 (`river`), from an
initial Nura boot with a dead touchscreen to touch, LTE, working audio, and
three camera streams. It combines local kernel work, existing upstream
patches, device configuration, and hardware testing.

## The phone behind this

This Moto G7 arrived dirty, in a transparent case that had turned brown, with a cracked screen, cracked back glass and a weak battery. It was cleaned, down to its USB and headphone sockets, its screen was replaced by hand, and on 2026-12-09 it started Linux for the first time, with a picture and no touch. By 2026-12-26 it carried a phone call with sound in both directions, on a kernel built here.

The aim is to give it a second life as the computer of a small machine: first a satellite model on the bench, then a balloon payload, then a drone's companion computer over 4G, with small AI models running on the phone itself. **None of that is built yet.** A first piece works on the desk: a [small board on the phone's USB port](companion/README.md) that notices when the phone falls silent. After better charging and a newer kernel come a first AI model on the phone and motors on that board; the phone already reads, restarts and debugs an ESP32-S3 board over USB ([timeline](devices/river/device.md#timeline)).

[Progress since first boot](#progress-since-first-boot) · [Photos and screenshots](#photos-and-screenshots) · [Engineering notes](#engineering-notes) · [River X18 beta](docs/release-riverX18-beta.md)

## Progress since first boot

| Area | First Nura boot | Current results |
| --- | --- | --- |
| Touch and connectivity | Display worked. Touch, Wi-Fi, and the modem needed fixes. | Working touch, Wi-Fi, LTE data, two-way SMS, USB SSH, Bluetooth audio and keyboard, and USB OTG through a hub (storage, keyboard, mouse, Ethernet, serial, and debugging an ESP32-S3 board). |
| Audio | Codec unavailable. | Headphones, loudspeaker, earpiece, and three internal microphones. Phone calls in and out with sound in both directions ([record](devices/river/approvals/riverX18-outdoor.md)). WhatsApp calls too, on the loudspeaker ([record](devices/river/approvals/river-apps.md#whatsapp-calls-and-a-4-pole-headset-2026-12-27)). |
| Cameras | No streams. | Main, front, and rear depth sensors stream through libcamera. The Camera app takes photos with all three, the main camera's still small (1024 by 576) ([first run](docs/guides/river-camera-app.md#first-run-2026-12-24)). |
| Sensors and controls | Hardware bring-up pending. | Motion, compass, light, five board thermistors, vibration, torch, and tested strobe. Proximity and automatic rotation work since riverX14. GPS finds its position. |
| Battery | No gauge. | Voltage, current, and temperature readings. The battery percentage follows the voltage since 2026-12-30. It charges by itself from the USB port of a PC that is awake, slowly (300 mA) and up to about 92 % ([record](devices/river/approvals/riverX18-92.md#outcome-2026-12-28)). Wall chargers do not charge it by themselves yet; one session with a test driver gave up to 2 A ([record](devices/river/approvals/riverX18-dell-fast.md#outcome-2026-12-31)). Until then Motorola's fastboot is the way for those ([how](docs/guides/river-fastboot-topup.md)). |
| FM radio | No receiver support. | The installed kernel has the receiver, and the radio app loads its driver while open ([guide](docs/guides/fm-radio.md)). V4L2 compliance passed 48/48 checks and packed RDS was verified on two stations. Playback was tested on X03 and X04. On riverX18, outdoors, 3 of 3 stations were good by ear and RDS showed the station's name. |

The installed kernel is riverX18, since 2026-12-26 ([record](devices/river/approvals/riverX18-daily.md#outcome)). Calls with sound, SMS, LTE data, GPS and FM
were tested on it outdoors ([record](devices/river/approvals/riverX18-outdoor.md)); some other results come from the kernels before it, river29 to riverX15,
and the device page names them row by row.

[Device status and evidence](devices/river/device.md#what-works) · [Changelog](CHANGELOG.md)

## Photos and screenshots

[Phosh app grid](docs/media/river/phosh.png) · [Sound Settings](docs/media/river/sound.png) · [Hardware terminal](docs/media/river/hardware.png)

| Rear main | Front | Rear depth sensor |
| --- | --- | --- |
| [![Main camera sample](docs/media/river/camera-main-preview.png)](docs/media/river/camera-main.png) | [![Front camera sample](docs/media/river/camera-front-preview.png)](docs/media/river/camera-front.png) | [![Depth sensor sample](docs/media/river/camera-depth-preview.png)](docs/media/river/camera-depth.png) |

[Capture resolutions and methods](docs/showcase.md#camera-streams)

## Engineering notes

- **First boot.** Diagnosed and recovered touch on the replacement Himax panel, then enabled Wi-Fi and mobile connectivity. [Device timeline](devices/river/device.md#timeline)
- **river29.** Integrated camera streaming, audio, and sensors into the test kernel. [Installed fixes and evidence](devices/river/fixes/README.md)
- **riverX18.** The installed kernel since 2026-12-26: riverX15 plus sound in calls. [Record](devices/river/approvals/riverX18-daily.md#outcome)
- **riverX15.** The installed kernel from 2026-12-24 to 2026-12-26, now the way back, with all hardware fixes so far. It charges by itself from a PC port ([record](devices/river/approvals/riverX15-charging.md#outcome)). [Record](devices/river/approvals/riverX15-daily.md#outcome)
- **riverX12.** The installed kernel from 2026-12-20 to 2026-12-24. It counts the current, so the battery percentage moves with use. [Record](devices/river/approvals/riverX12-daily.md#outcome)
- **X06.** Tested the WCNSS FM receiver, RDS, and restart recovery on a separate RAM-boot kernel. [FM driver and test guide](docs/guides/fm-radio.md)

[Illustrated project tour](docs/showcase.md) · [Technical guides](docs/guides/README.md) · [Upstream contribution notes](docs/upstream/README.md)

## Build and test

The [River X18 beta](docs/release-riverX18-beta.md) lists what works and what is missing; the kernel download is the
[River X18 alpha](docs/release-riverX18.md)'s. The
[0.1 preview](docs/release-preview.md) documents build prerequisites. Run `tests/run.sh` for the offline test suite.

Hands-on tests on the phone use fixed [vibration cues](devices/river/approvals/README.md#cues-in-hands-on-tests-since-2026-12-23):
one buzz for the next step, two for finished, three for stop.

## Contributing upstream

What these fixes mean for Nura, msm8953-mainline, lk2nd, the Linux kernel and the wiki,
and how each project takes contributions, is tracked in
[docs/upstream/](docs/upstream/README.md).

## How this repo is written

Parts of the code and notes were written with AI assistance; they are local test work and are not submitted to projects that do not accept AI-assisted contributions.

## License

Scripts and tests: [MIT](LICENSE). Docs, notes and logs: [CC BY-SA 4.0](LICENSES/CC-BY-SA-4.0.txt).
Files derived from the Linux kernel keep their upstream licenses (GPL-2.0-only for the touch
driver, BSD-3-Clause for device-tree sources). Details in [REUSE.toml](REUSE.toml).
