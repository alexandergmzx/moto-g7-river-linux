# Nura Linux on the Motorola Moto G7

The first Nura v26.12 boot on the Moto G7 (`river`) brought up the display
with a dead touchscreen. The phone now boots a local river29 kernel with
working touch, LTE, audio and three camera streams. Nura's kernel remains
available as a fallback. [Illustrated tour and hardware evidence](docs/showcase.md)

| Phosh app grid | Sound Settings |
| --- | --- |
| ![Phosh app grid in portrait at 200% scale](docs/media/river/phosh.png) | ![Sound Settings in portrait at 200% scale](docs/media/river/sound.png) |

![Terminal in landscape at 200% scale showing the kernel, detected cameras and sensor availability](docs/media/river/hardware.png)

### Camera samples

| Rear main | Front | Rear depth sensor |
| --- | --- | --- |
| ![Rear main camera sample showing floor and cables](docs/media/river/camera-main.png) | ![Front camera sample showing a ceiling light](docs/media/river/camera-front.png) | ![Rear depth sensor sample showing headphones and cables](docs/media/river/camera-depth.png) |

Full frames from libcamera on river29, rotated upright. [Capture details](docs/showcase.md#camera-streams)

| Area | First Nura boot | Current results |
| --- | --- | --- |
| Touch and connectivity | Touch, Wi-Fi and modem needed fixes | Touch, Wi-Fi, LTE data, two-way SMS and USB SSH |
| Audio | Codec unavailable | Headphones, capped loudspeaker and earpiece, three internal microphones |
| Cameras | No streams | Main, front and rear depth sensor stream through libcamera |
| Sensors and controls | Hardware bring-up pending | Motion, compass, light, proximity, five board thermistors, vibration, torch and tested strobe |
| Battery | No gauge | Voltage, current and temperature. Percentage freezes after boot. |
| FM radio | No receiver | X06 RAM-boot experiment. V4L2 compliance 48/48 and packed RDS checked on two stations. |

Calls connect without audio. Charging under Linux, GPS validation, headset
jack detection, camera app integration and automatic rotation are open.
FM playback was demonstrated on X03 and X04. FM is absent from river29.
[Device status](devices/river/device.md#what-works) · [Changelog](CHANGELOG.md) · [Source preview](docs/release-preview.md)

## Devices

| Codename | Phone | OS | State (2026-12-12) |
| --- | --- | --- | --- |
| [`river`](devices/river/device.md) ([worklist](devices/river/worklist.md)) | Moto G7, XT1962-4, replaced BOE screen | Nura v26.12, Phosh | Local test kernel river29 as default boot entry ([fixes and installed files](devices/river/fixes/README.md)). See the table above. |
| [`mondrian`](devices/mondrian/device.md) | POCO F5 Pro, 23013PC75G | LineageOS, then Magisk + ROS 2 | Bootloader locked; unlock requested next. |

The POCO F5 (`marble`) left the lab; its plan is archived in
[docs/archive/poco-f5.md](docs/archive/poco-f5.md).

## Layout

| Path | What it holds |
| --- | --- |
| `devices/<codename>/` | `device.md` (facts, timeline, what works), `flash.conf` (flash plan), `flash.log`, dated `logs/`, and for river `fixes/` (what is installed on the phone, with undo). |
| `devices/_template/` | Copy it to add a phone. |
| `docs/` | [Roadmap](docs/roadmap.md), [device comparison](docs/device-comparison.md), [guides](docs/guides/README.md), [upstream contribution notes](docs/upstream/README.md), archive. |
| `scripts/` | `flash.sh`, `backup-modem.sh`, `river-apply-fixes.sh`, `river-ramboot-image.sh`, `river-build-test-kernel.sh`, `pc-linein-record.sh`, `wavcheck.py`, `tone-segments.py`, `upstream-clone.sh`, `river-radio.py`. |
| `tests/` | `run.sh`: tests for `flash.sh` against a fake fastboot; more tests for the radio, mic, harvest and battery tools. No phone involved. |
| `images/`, `artifacts/` | Git-ignored binaries; their SHA-256 sums are tracked. |
| `backups/` | Git-ignored phone backups; their sums stay local (some partitions hold the IMEI). |
| `src/` | Git-ignored clones of upstream projects (`scripts/upstream-clone.sh`). |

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
