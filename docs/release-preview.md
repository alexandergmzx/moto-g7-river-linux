# Phone Lab 0.1 source preview

State of the 0.1 preview. For today's state see the [River X18 beta](release-riverX18-beta.md).

This preview shares the Moto G7 River porting work as source, test
tools, and hardware results. The [changelog](../CHANGELOG.md) shows what improved
since the first Nura boot. Start with the [device status](../devices/river/device.md)
and [FM patch guide](../patches/fm/README.md). For an offline check, run
`tests/run.sh` from a Git checkout. It needs Bash, Python 3 and standard
Linux tools. A C compiler and Linux headers enable the V4L2 ABI check.

## What is included

- A receive-only WCNSS V4L2 FM patch series for msm8953-mainline
  v7.1.3-r0 and a V4L2 userspace client. Apply the receiver patches in
  numerical order. The [patch checksums](../patches/fm/SHA256SUMS) cover
  each file.
- An optional River audio patch for the local River sound stack and a
  separate Madera suspend fix. The audio patch uses the sound-card and
  device-tree prerequisites described in the patch guide.
- Hardware evidence for tuning, seeking, speaker playback, suspend and
  wake, driver reconnection, and recovery after WCNSS restart with
  Wi-Fi brought down first.

## Current limits

- X06 is a RAM-boot test kernel. The lab phone still uses river29 as its
  daily kernel. Charging under Linux and call audio remain open.
- River's packed RDS payload was verified on two stations. Raw block
  integrity bits are unknown, so the driver keeps raw blocks flagged
  conservatively. Recovery with Wi-Fi active and support on other
  receivers still need validation.
- The snapshot contains sources, documentation, and checksums. Build
  images, firmware, device backups, and local credentials are excluded.
  Flash and RAM-boot steps require the matching local prerequisites and
  an existing backup. Follow the [device guides](guides/README.md).

The source remains under the repository's existing licenses. See the
[license annotations](../REUSE.toml) and [upstream policies](upstream/README.md)
before proposing patches to another project.
