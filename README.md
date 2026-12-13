# Phone lab

Scripts, notes and evidence for running mainline Linux on hobby phones: flashing them
safely, backing up what cannot be replaced, and preparing fixes for upstream projects.
The main device is a Motorola Moto G7 (`river`) running [Nura](https://nura.eco) (the
renamed postmarketOS) on the generic MSM8953 port.

[Release preview](docs/release-preview.md) describes the source package and prerequisites.
The [changelog](CHANGELOG.md) follows River from the first Nura boot through X06.

## What river runs now (2026-12-12)

River boots **river29** by default: a local test kernel built from msm8953-mainline 7.1.3 with
pending upstream series and local drivers added. Nura's own kernel stays on `/boot` as a
fallback entry. Every other test kernel boots from RAM and adds only its own module folder
under `/usr/lib/modules/`; nothing else installed changes.
Details: [device.md](devices/river/device.md), [custom kernel guide](docs/guides/custom-kernel.md),
[daily-kernel plan](devices/river/approvals/river29-daily.md).

| Area | State under Linux |
| --- | --- |
| Basics | Touch, display, Wi-Fi, LTE data, SMS, SSH, microSD. Calls connect, without audio. |
| Audio | Headphones, all three mics and the loudspeaker (at written caps) in the installed UCM profile. The earpiece plays and has its own profile; Headphones stays the default ([audio plan](docs/guides/audio-plan.md), [mics log](devices/river/logs/2026-12-12-river25-mics.txt), [speaker log](devices/river/logs/2026-12-12-river26-speaker.txt), [earpiece profile](devices/river/approvals/river29-quickwins.md)). |
| Cameras | Main, front and depth cameras stream through libcamera ([night log](devices/river/logs/2026-12-12-river26-cameras-night.txt)). |
| Sensors | Accelerometer and gyroscope ([log](devices/river/logs/2026-12-11-river18-imu.txt)), compass, light sensor, five board thermistors ([log](devices/river/logs/2026-12-12-river29.txt)). |
| Vibration | The AW8691 motor buzzes on request ([log](devices/river/logs/2026-12-12-river27.txt)). |
| Torch | Works, including the Phosh button. |
| FM radio | X06 RAM-boot testing passed 48/48 V4L2 checks, verified the packed RDS payload on two stations, and confirmed recovery after a WCNSS restart with Wi-Fi down. [V4L2 driver and optional audio](patches/fm/README.md), [listening tools](docs/guides/fm-radio.md). [X03 on hardware](devices/river/logs/2026-12-13-riverX03-desk.txt) passed 48/48 compliance checks, tuning, seeking and injected RDS. Single-loss recovery passed on repeat. The listener confirmed 97.7 MHz on the loudspeaker. The [X04 sleep checks](devices/river/logs/2026-12-13-riverX04-suspend.txt) passed without the earlier interrupt warning. River29 has no FM support. |
| Not yet | Charging under Linux, call audio, jack detection, GPS, a camera app, Phosh rotation. |

The full table, with stock Android for comparison, is in [device.md](devices/river/device.md#what-works).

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
| `devices/<codename>/` | `device.md` (facts, timeline, what works), `flash.conf` (flash plan), `flash.log`, dated `logs/`, and for river `fixes/` (what is installed on the phone, with undo). `private.md` holds serials, IMEIs and other identifiers and is git-ignored. |
| `devices/_template/` | Copy it to add a phone. |
| `docs/` | [Roadmap](docs/roadmap.md), [device comparison](docs/device-comparison.md), [guides](docs/guides/README.md), [upstream contribution notes](docs/upstream/README.md), archive. |
| `scripts/` | `flash.sh`, `backup-modem.sh`, `river-apply-fixes.sh`, `river-ramboot-image.sh`, `river-build-test-kernel.sh`, `pc-linein-record.sh`, `wavcheck.py`, `tone-segments.py`, `upstream-clone.sh`, `river-radio.py`, privacy helpers. |
| `tests/` | `run.sh`: tests for `flash.sh` against a fake fastboot; more tests for the radio, mic, harvest and battery tools. No phone involved. |
| `images/`, `artifacts/` | Git-ignored binaries; their SHA-256 sums are tracked. |
| `backups/` | Git-ignored phone backups; their sums stay local (some partitions hold the IMEI). |
| `src/` | Git-ignored clones of upstream projects (`scripts/upstream-clone.sh`). |

## Quick start

```sh
scripts/install-hooks.sh                 # once per clone: publishing guards (pre-commit, commit-msg, pre-push)
tests/run.sh                             # flash.sh tests, no phone needed
scripts/flash.sh river --no-device       # check river's plan, images and checksums
scripts/flash.sh river                   # also read the attached phone; writes nothing
scripts/flash.sh river --execute         # flash, from a terminal, after typing the codename
scripts/backup-modem.sh river            # read partitions back from lk2nd's fastboot
scripts/river-apply-fixes.sh --check     # which river fixes are on the running phone
scripts/river-ramboot-image.sh --help    # boot image for trying a self-built kernel from RAM
```

## Safety

- Nothing writes to a phone without a typed confirmation, and `flash.sh` re-checks the
  phone's identity, slot and partition size before every write.
- Partitions holding the IMEI, calibration or the boot chain (`modemst*`, `fsg`, `persist`,
  `abl`, `xbl`, `tz`, `sbl1`, `aboot` and others) cannot be written by these scripts at all.
- Back up a phone before its first write; backups are read-only and never written back.
- Test kernels run under [approval sheets](devices/river/approvals/README.md): each sheet
  names the boot image checksum, the allowed steps, the stop conditions and a battery floor.
  Anything touching charging, partitions or installed files needs a separate yes.
- Battery decisions use the voltage, never the percentage, because river's gauge does not
  track charge yet and Linux does not charge it ([battery rule](devices/river/approvals/README.md#battery-rule-since-2026-12-12)).
- Publishing guards (`scripts/install-hooks.sh`): `check-private.sh` refuses the identifiers
  kept in the git-ignored `private.md` files, and `check-publish.sh` refuses credit lines, local
  scratch paths, home-network and global IPv6 addresses and MACs (logs go through
  `scripts/redact.sh`), at commit time and again before every push.
- On river: never change the active slot; hold only Volume Down to reach lk2nd (both volume
  keys enter EDL); do not upgrade the kernel package until the touch module is rebuilt
  ([guide](docs/guides/building-the-touch-module.md)).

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
