# From first boot to a working Moto G7

Nura v26.12 first reached the display on December 9, 2026. By December 12,
river29 was the daily kernel. The newer X06 FM results came from a separate
RAM boot. [Device timeline](../devices/river/device.md#timeline)

## Phosh on River

The built-in display uses 200% scale. The app grid and Sound Settings are
shown in portrait. The terminal uses landscape to show the hardware results.

| Phosh app grid | Sound Settings |
| --- | --- |
| ![Phosh app grid in portrait](media/river/phosh.png) | ![Audio input and output settings in portrait](media/river/sound.png) |

![Landscape terminal showing the running kernel, three detected camera sensors and sensor proxy results](media/river/hardware.png)

## Software and hardware

```mermaid
flowchart TD
  UI[Phosh and applications] --> Userspace[Linux userspace]
  Userspace --> Kernel[riverX18 kernel and device configuration]
  Kernel --> Touch[Himax touchscreen]
  Kernel --> Camera[Qualcomm camera pipeline]
  Kernel --> Audio[Cirrus Logic audio and board sensors]
  Userspace --> FM[Radio app and WCNSS FM receiver]
```

The device notes distinguish upstream components, adapted patches, and local
configuration. [Installed fixes](../devices/river/fixes/README.md) · [Upstream status](upstream/README.md)

## Touch, networking and recovery

Key-based USB SSH made it possible to diagnose the replacement display's
Himax touch controller. The lab also restored Wi-Fi and modem configuration
and verified LTE data and two-way SMS. Backups and RAM boot made it
possible to iterate while preserving a working boot entry.
[Installed fixes](../devices/river/fixes/README.md) · [Kernel guide](guides/custom-kernel.md)

## Sound, sensors and controls

The local sound stack brought up three microphones, headphones, the loudspeaker
and earpiece. Headphones remain the default profile. The vibration driver,
torch and timed flash also passed hardware checks. River29 reads five board
temperatures, and the sensor proxy exposes motion and ambient light. On river29
the proximity channel did not respond; it works since riverX14.
[Microphone results](../devices/river/logs/2026-12-12-river25-mics.txt) · [River29 checks](../devices/river/approvals/river29-quickwins.md)

## Camera streams

| Sensor | Role | Captured frame before rotation |
| --- | --- | --- |
| OV12A10 | Rear main | 1272 × 720 |
| S5K4H7 | Front | 3256 × 2448 |
| S5K5E9 | Rear depth sensor | 2584 × 1944 |

These full frames were captured with libcamera's `cam` tool on river29.
Each sample uses the last frame of a 60-frame run to give auto-exposure
time to settle. Rotation is the only change to the frame. The rear depth
sensor sample shows the sensor's image. The Camera app takes
photos with all three since 2026-12-24; autofocus remains open. [Earlier three-camera test](../devices/river/logs/2026-12-12-river26-cameras-night.txt)

| Rear main | Front | Rear depth sensor |
| --- | --- | --- |
| ![Full OV12A10 rear main frame showing floor and cables](media/river/camera-main.png) | ![Full S5K4H7 front frame showing a ceiling light](media/river/camera-front.png) | ![Full S5K5E9 rear depth sensor frame showing headphones and cables](media/river/camera-depth.png) |


## FM radio from RAM

- X03 verified tuning, seeking and audible loudspeaker playback.
  [Desk test](../devices/river/logs/2026-12-13-riverX03-desk.txt)
- X04 completed idle wake cycles without the earlier Madera warning.
  X05 restored operation after driver unbind and rebind.
  [Suspend](../devices/river/logs/2026-12-13-riverX04-suspend.txt) · [Reconnect](../devices/river/logs/2026-12-13-riverX05-unbind.txt)
- X06 scored **48/48** in V4L2 compliance, verified packed RDS on two
  stations and recovered after WCNSS restart with Wi-Fi down. RDS integrity
  flags and recovery with active Wi-Fi still need validation.
  [RDS](../devices/river/logs/2026-12-13-riverX06-rds.txt) · [Restart](../devices/river/logs/2026-12-13-riverX06-wcnss.txt)
- December 14 firmware metadata testing produced programme-service and
  RadioText updates. The queue-draining fix passed a local regression
  test and still needs a hardware retest.
  [Client results](../devices/river/logs/2026-12-14-riverX06-rds-text.txt)

## Remaining work

Calls with sound, automatic rotation and GPS positions work, and the phone
charges by itself from the USB port of a PC. Open: wall chargers as an
installed function (one session gave up to 2 A), GPS under open sky and compass calibration. How exact the battery percentage is over
whole days is being checked. [Full feature matrix](../devices/river/device.md#what-works)

## Capture new gallery images

Over USB, open the unlocked Phosh app grid and use
`scripts/river-showcase-capture screens`. For camera samples, place a matte test
chart with color, text and fine detail against a neutral background. Aim the
appropriate lens and run the script with `main`, `front` or `depth` in place
of `screens`. Use the same target and lighting for each sensor.

Review captures privately under `captures/river/`. Crop screenshots to exclude
the clock, notifications and personal details. Rotate camera frames to match
the chart and strip metadata when exporting PNGs. Check screenshot text with
OCR and inspect all pixels for location clues, reflections and identifiers.
Record the original frame dimensions from the capture log. Add only the final
approved PNGs and their exact path and SHA-256 entries to the publishing allow
list. [Privacy policy](privacy-policy.md) · [Capture script](../scripts/river-showcase-capture)
