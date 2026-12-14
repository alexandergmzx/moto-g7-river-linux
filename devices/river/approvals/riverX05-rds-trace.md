# River X05 indoor RDS status check

Alexander approved the silent indoor trace with “Yes” on 2026-12-13. Use the [existing X05 RAM image and modules](riverX05-unbind.md)
over USB. The [outdoor capture](../logs/2026-12-13-riverX05-outdoor-rds.txt)
showed repeating RDS payloads but 591 of 592 blocks flagged as erroneous.
This check captures the original status bytes that were lost when those
frames were translated to V4L2 blocks.

1. Verify the installed FM module, image, backup and power. RAM-boot X05
   using the approved image hashes and verify the release. Keep USB
   attached and the earphone antenna connected. Load `radio_wcnss_fm`.
2. Start with the receiver idle. Record the current end of the kernel log.
   Enable only the frame receive message by writing
   `module radio_wcnss_fm func fm_dispatch format "rx " +p` to
   `/sys/kernel/debug/dynamic_debug/control`. Verify that exactly one
   callsite is active. Record frames only during the capture.
3. Copy [fm-radio](../../../scripts/fm-radio) into phone /tmp and run
   `fm-radio --device <radio-node> rds --mhz 97.7 --seconds 30` over
   USB SSH. A capture with no data remains useful as an indoor comparison.
   Disable the same dynamic debug callsite with `-p` on exit. Fetch the
   new lines for the radio only. Keep raw frames and any station text
   private until reviewed. Check receiver off, zero users and the kernel log.
4. On the host, run
   `python3 tests/river-fm-driver/rds-status.py < rds-frame-trace.txt`.
   Report counts by block position and whether valid payload and firmware
   station-name or text events agree. Leave error flags unchanged unless
   the raw evidence supports their meaning. Return River to river29.

The normal River USB power and stop criteria apply. This test has no
speaker playback and no wireless restart. If there are no raw groups
indoors, preserve that finding and review the data before scheduling
another outdoor run.

The LineageOS [UAPI header](https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-20/include/uapi/media/radio-iris.h)
names a status byte without specifying its values. Its [handler](https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-20/drivers/media/radio/radio-iris.c)
uses a different two-byte block layout and does not decode this status byte.

## Outcome

[The indoor trace](../logs/2026-12-13-riverX05-indoor-rds.txt) preserved
121 complete raw events. A packed little-endian interpretation is more
consistent with station-name segments and RadioText fragments than the
current interleaved interpretation. This is a diagnostic result. Neither
integrity flags nor sustained RDS reception have been validated. The
phone is back on river29.

## Proposed longer indoor capture
Alexander approved both silent USB captures with “Yes” on 2026-12-13.

Pending separate approval. Repeat the same verified X05 RAM boot, USB and
dynamic-debug checks. Allow a bounded two-minute capture on 97.7 MHz and
one minute on 107.3 MHz. Keep the wired antenna and phone position fixed.
Capture each frequency to its own files. Preserve firmware event bytes,
V4L2 block output, frame/drop counts, tuning signal and sync. Check for
PS or RadioText events and compare them with the payload assembled from
each layout. Count repeated complete names, contradictory segments,
sync and the trailing bytes by block position. Report absent or weak
RDS on either station separately. Disable tracing and restore river29.

## Longer capture outcome

Both approved captures completed. The [two-station comparison](../logs/2026-12-13-riverX05-long-rds.txt)
corroborates little-endian words with independent firmware PS and RadioText
events. The trailing bytes carry positional tags, but block integrity
bits still need independent verification. River is back on river29.
