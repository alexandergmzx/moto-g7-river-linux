# Changelog

## Phone Lab 0.1 source preview

River's first Nura v26.12 boot brought up the display but had no working
touchscreen. The lab now boots river29 by default, with the original
Nura kernel available as a fallback. The separate X06 RAM-boot test
adds the FM receiver and suspend fixes described below.
[First boot and device timeline](devices/river/device.md#timeline)

### From the first boot to river29

| Area | What changed |
| --- | --- |
| Control and recovery | Added key-based USB SSH, fixed the HX83112A touchscreen, and established backups and a RAM-boot workflow for testing new kernels. [Installed fixes](devices/river/fixes/README.md), [RAM boot guide](docs/guides/custom-kernel.md) |
| Networking and modem | Restored Wi-Fi and modem configuration. Verified LTE data with an active data plan, two-way SMS, and call establishment. [Network results](devices/river/device.md#network-telcel-measured-2026-12-09-indoors-weak-reception-spot) |
| Audio | Brought up headphones, all three internal microphones, the loudspeaker and earpiece with capped gain and selectable profiles. Headphones remain the default. [Audio status](devices/river/device.md#what-works) |
| Cameras and sensors | Verified streams from all three cameras with libcamera. Brought up the accelerometer, gyro, compass, light and proximity chip, and five board thermistors. [Camera log](devices/river/logs/2026-12-12-river26-cameras-night.txt), [river29 log](devices/river/logs/2026-12-12-river29.txt) |
| Power and controls | Added battery voltage, current and temperature readings, working torch control, and vibration. The battery percentage still freezes at boot. [Device status](devices/river/device.md#what-works) |

### FM and suspend experiments through X06

- **X03** verified receive-only V4L2 tuning and seeking, recovery from lost
  and delayed replies, concurrent access, injected RDS, and audible
  97.7 MHz loudspeaker playback. [X03 desk log](devices/river/logs/2026-12-13-riverX03-desk.txt)
- **X04** fixed the Madera interrupt warning in the tested idle sleep
  cycles. Active FM refused suspend, and 97.7 MHz played after wake.
  [X04 suspend log](devices/river/logs/2026-12-13-riverX04-suspend.txt)
- **X05** bounded the shutdown acknowledgment wait. A blocked reader
  disconnected on unbind, and a fresh handle tuned after rebind.
  [X05 disconnect log](devices/river/logs/2026-12-13-riverX05-unbind.txt)
- **X06** corrected River's packed RDS word layout. The two-station test
  matched firmware payloads on 97.7 and 107.3 MHz. FM recovered from a
  full WCNSS restart after Wi-Fi was brought down first. Both final checks
  passed V4L2 compliance 48/48. [RDS log](devices/river/logs/2026-12-13-riverX06-rds.txt),
  [restart log](devices/river/logs/2026-12-13-riverX06-wcnss.txt)

- **December 14 client check** confirmed programme-service and RadioText
  updates. The queue-draining fix passed a local regression test and
  still needs a hardware retest. [Client log](devices/river/logs/2026-12-14-riverX06-rds-text.txt)

### What still needs work

- **Daily use** — charging under Linux, call audio, headset mic and jack
  detection, GPS validation, camera app integration, and Phosh rotation.
  Bluetooth controller detection alone does not establish pairing.
- **FM** — X06 has only been tested from RAM. Raw RDS integrity and
  correction bits remain unverified, so the driver keeps the conservative
  error flags. WCNSS recovery with active Wi-Fi and support on other
  radio models remain open.
- **Release scope** — this is a source preview. The optional River audio
  patch needs the local sound stack described in the patch guide.
  [Build prerequisites and preview limits](docs/release-preview.md)
