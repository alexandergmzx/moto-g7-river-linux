# Mainline Linux on the Motorola Moto G7

![Nura and Phosh running on the Moto G7, with Sound Settings and terminal hardware detection](docs/media/river/portfolio-cover.png)

This project documents bringing up Linux on the Moto G7 (`river`), from an
initial Nura boot with a dead touchscreen to touch, LTE, working audio, and
three camera streams. It combines local kernel work, existing upstream
patches, device configuration, and hardware testing.

[Hardware status](#hardware-status) · [Photos and screenshots](#photos-and-screenshots) · [Engineering notes](#engineering-notes) · [Source preview](docs/release-preview.md)

## Hardware status

| Area | Status | Verified results |
| --- | --- | --- |
| Touch and connectivity | Working on river29 | Touch, Wi-Fi, LTE data, two-way SMS, USB SSH |
| Audio | Partial on river29 | Headphones, loudspeaker, and earpiece playback. Three internal microphones. Calls connect without audio. |
| Cameras | Partial on river29 | Three streams through libcamera. Camera app integration is open. |
| Sensors and controls | Partial on river29 | Motion, compass, light, proximity, five board thermistors, vibration, torch, and tested strobe. Automatic rotation and GPS validation are open. |
| Battery | Partial on river29 | Voltage, current, and temperature. Battery percentage freezes after boot. Linux charging is open. |
| FM radio | Experimental on X06 | 48/48 V4L2 compliance checks and packed RDS validated on two stations. Playback was tested on X03 and X04. |

[Device status and evidence](devices/river/device.md#what-works) · [Changelog](CHANGELOG.md)

## Photos and screenshots

[Phosh app grid](docs/media/river/phosh.png) · [Sound Settings](docs/media/river/sound.png) · [Hardware terminal](docs/media/river/hardware.png)

| Rear main | Front | Rear depth sensor |
| --- | --- | --- |
| [![Main camera sample](docs/media/river/camera-main-preview.png)](docs/media/river/camera-main.png) | [![Front camera sample](docs/media/river/camera-front-preview.png)](docs/media/river/camera-front.png) | [![Depth sensor sample](docs/media/river/camera-depth-preview.png)](docs/media/river/camera-depth.png) |

[Capture resolutions and methods](docs/showcase.md#camera-streams)

## Engineering notes

- **First boot.** Diagnosed and recovered touch on the replacement Himax panel, then enabled Wi-Fi and mobile connectivity. [Device timeline](devices/river/device.md#timeline)
- **river29.** Integrated camera streaming, audio, and sensors into the daily test kernel. [Installed fixes and evidence](devices/river/fixes/README.md)
- **X06.** Tested the WCNSS FM receiver, RDS, and restart recovery on a separate RAM-boot kernel. [FM driver and test guide](docs/guides/fm-radio.md)

[Illustrated project tour](docs/showcase.md) · [Technical guides](docs/guides/README.md) · [Upstream contribution notes](docs/upstream/README.md)

## Build and test

The source preview documents build prerequisites and device guides. Run
`tests/run.sh` for the offline test suite. [Source preview](docs/release-preview.md)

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
