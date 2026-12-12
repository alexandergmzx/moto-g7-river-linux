# Phone lab

Scripts, notes and evidence for running mainline Linux on hobby phones: flashing them
safely, backing up what cannot be replaced, and preparing fixes for upstream projects.
The main device is a Motorola Moto G7 (`river`) running [Nura](https://nura.eco) (the
renamed postmarketOS) on the generic MSM8953 port.

## Devices

| Codename | Phone | OS | State (2026-12-12) |
| --- | --- | --- | --- |
| [`river`](devices/river/device.md) ([worklist](devices/river/worklist.md)) | Moto G7, XT1962-4, replaced BOE screen | Nura v26.12, Phosh | Local test kernel river29 as default boot entry ([fixes and installed files](devices/river/fixes/README.md)): Wi-Fi, LTE data, SMS, calls (no audio), touch, headphones, three mics, loudspeaker (capped), vibration, IMU, compass, light/proximity, cameras. Not yet: charging, call audio, earpiece in the profile, jack detection, GPS. |
| [`mondrian`](devices/mondrian/device.md) | POCO F5 Pro, 23013PC75G | LineageOS, then Magisk + ROS 2 | Bootloader locked; unlock requested next. |

The POCO F5 (`marble`) left the lab; its plan is archived in
[docs/archive/poco-f5.md](docs/archive/poco-f5.md).

## Layout

| Path | What it holds |
| --- | --- |
| `devices/<codename>/` | `device.md` (facts, timeline, what works), `flash.conf` (flash plan), `flash.log`, dated `logs/`, and for river `fixes/` (what is installed on the phone, with undo). `private.md` holds serials and IMEIs and is git-ignored. |
| `devices/_template/` | Copy it to add a phone. |
| `docs/` | [Roadmap](docs/roadmap.md), [device comparison](docs/device-comparison.md), [guides](docs/guides/README.md), [upstream contribution notes](docs/upstream/README.md), archive. |
| `scripts/` | `flash.sh`, `backup-modem.sh`, `river-apply-fixes.sh`, `river-ramboot-image.sh`, `river-build-test-kernel.sh`, `pc-linein-record.sh`, `wavcheck.py`, `tone-segments.py`, `upstream-clone.sh`, privacy helpers. |
| `tests/` | `run.sh`: tests for `flash.sh` against a fake fastboot; no phone involved. |
| `images/`, `backups/`, `artifacts/` | Git-ignored binaries; their SHA-256 sums are tracked. |
| `src/` | Git-ignored clones of upstream projects (`scripts/upstream-clone.sh`). |

## Quick start

```sh
scripts/install-hooks.sh                 # once per clone: block identifiers from commits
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
- On river: never change the active slot; hold only Volume Down to reach lk2nd (both volume
  keys enter EDL); do not upgrade the kernel package until the touch module is rebuilt
  ([guide](docs/guides/building-the-touch-module.md)).

## Contributing upstream

What these fixes mean for Nura, msm8953-mainline, lk2nd, the Linux kernel and the wiki,
and how each project takes contributions, is tracked in
[docs/upstream/](docs/upstream/README.md).

## License

Scripts and tests: [MIT](LICENSE). Docs, notes and logs: [CC BY-SA 4.0](LICENSES/CC-BY-SA-4.0.txt).
Files derived from the Linux kernel keep their upstream licenses (GPL-2.0-only for the touch
driver, BSD-3-Clause for device-tree sources). Details in [REUSE.toml](REUSE.toml).
