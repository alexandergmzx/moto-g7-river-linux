# FM receiver and optional River capture

These are local experimental patches. Apply each from the root of a clean
kernel checkout with `git apply --check` followed by `git apply` on the same file.
Use `sha256sum -c SHA256SUMS` in this folder to check the patch files.

| Series | Kernel base | Contents |
| --- | --- | --- |
| [WCNSS receiver](receiver/0001-wcnss.patch) | msm8953-mainline v7.1.3-r0, 7213855948c70fd165356526f1de1c3b6bf4d554 | V4L2 receiver, SMD transport, optional tests |
| [River audio](river-audio/0001-capture.patch) | local river-test30, b20106e2c1ae2dd87f242c6d6cc6e7dd7756918e | QDSP6 internal FM capture, River Madera link and board routing |

The second series requires the existing River sound card and device tree from
the local test kernel. The stock base lacks both. The receiver can build alone.
For the combined River test, apply both patches to river-test30. A checkout
of river-test31 already includes the capture patch.

## Compile the receiver

Start with the target arm64 kernel configuration in a separate output directory.
Enable RPMsg, media, V4L2, radio adapters and the Qualcomm platform.
Set the receiver to a module and keep diagnostic controls off for normal use.

```sh
scripts/config --file "$OUT/.config" -m RADIO_WCNSS_FM \
  -d RADIO_WCNSS_FM_TEST_HOOKS -d RADIO_WCNSS_FM_KUNIT_TEST
make ARCH=arm64 LLVM=1 O="$OUT" olddefconfig
grep -x CONFIG_RADIO_WCNSS_FM=m "$OUT/.config"
make ARCH=arm64 LLVM=1 O="$OUT" W=1 drivers/media/radio/
```

This checks the objects. A loadable module requires a matching full kernel build.
For a River image use the [test kernel guide](../../docs/guides/custom-kernel.md).
Do not install this on the daily kernel.

## Waiting for shutdown on disconnect

The [X04 disconnect run](../../devices/river/logs/2026-12-13-riverX04-unbind.txt)
woke a blocked reader and re-registered the radio. The first tune after
rebind timed out waiting for the firmware to enable the receiver. X04
closed the SMD endpoint immediately after sending the disable command.
SMD close resets the outgoing queue, so firmware may have missed that
command.

Apply [the follow-up patch](receiver/0002-wait-for-disable-on-remove.patch)
after the receiver patch. It lets the driver's teardown command wait up
to one second for the disable reply before closing the endpoint. In-flight
requests and blocked readers still wake as soon as removal starts.
The same deadline bounds an unresponsive firmware. The [X05 unbind/rebind run](../../devices/river/logs/2026-12-13-riverX05-unbind.txt)
passed disconnect, retune and V4L2 compliance with this patch. The earlier
run did not capture whether its disable reached firmware.

## River raw RDS framing

Apply [the River RDS patch](receiver/0003-decode-river-packed-rds.patch)
after the shutdown patch. It selects the packed format on Motorola River
and retains the existing formats for other devices. A packed group has
four little-endian words and four trailer bytes. A tag of 4 for the
third block indicates C-prime. The decoder keeps packed raw blocks
flagged as erroneous until integrity bits can be verified. Firmware
station-name and RadioText events still feed the existing controls.

Two stations corroborated the new word offsets through independent
firmware events. The [capture log](../../devices/river/logs/2026-12-13-riverX05-long-rds.txt)
contains frame and sample counts. The [X06 hardware test](../../devices/river/logs/2026-12-13-riverX06-rds.txt)
validated payload conversion on both stations and passed 48/48 compliance.

## Adding a receiver

The WCNSS core owns protocol state, command serialization, RDS and power.
The V4L2 handlers use a per-device band derived from the profile. The only
profile is WCN3660B, with a 200 kHz grid and a 75 µs default. The [X03 desk run](../../devices/river/logs/2026-12-13-riverX03-desk.txt)
confirmed tuning, seeking, single-loss recovery and audible 97.7 MHz reception.
The SMD adapter uses bounded retries on a full FIFO. Its close operation must
quiesce callbacks before returning. Keep the receive-only command allowlist.

For another WCN36xx part, first verify the channel, firmware command layout,
band encoding and timing. Select a new profile only with reliable identification.
For unrelated chips use their own V4L2 driver with the [shared tools](../../docs/guides/fm-radio.md).
Do not assume a compatible firmware protocol or audio path.

Kernel changes retain the licenses of the affected files. The receiver and
sound changes use GPL-2.0-only and the River device tree uses BSD-3-Clause.
