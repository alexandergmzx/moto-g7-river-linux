# River X06 silent indoor RDS decoder test

Alexander approved the silent X06 test with “Yes” on 2026-12-13.
This test uses USB and the wired earphones as an antenna. It compares
the patched decoder against the original firmware bytes, then returns
the phone to river29.

## Verified build

Release `7.1.3-riverX06-g530c641776f4`. Files are under
`artifacts/river/riverX06/`. Boot arguments match X05 and the only
configuration change is the release name.

| File | SHA-256 |
| --- | --- |
| ramboot-7.1.3-riverX06-g530c641776f4.img | `6d27bb22a78df3db8b500970d07d34b8312ff0530785d3ed148843876453a88a` |
| modules-7.1.3-riverX06-g530c641776f4.tar | `0c83ab53c8920648c148754952fa1a6a2a4262f7bb6ea288b8603c69f3c0639b` |

## Test procedure

1. Verify the backup, image and module archive checksums, USB identity
   and the battery. Follow the [X04 RAM boot procedure](riverX04.md) with
   X06 files. Install only the new X06 module directory and boot from RAM.
2. Check the expected release and zero failed services. Load the receiver
   and enable the one receive-frame debug callsite as in the [X05 trace](riverX05-rds-trace.md).
   Capture RDS for two minutes on 97.7 MHz and one minute on 107.3 MHz.
   Save each station's raw trace and V4L2 blocks separately. Disable
   tracing after each capture. Check the receiver shuts down and no
   new kernel warnings, drops or overruns appear.
3. Compare each V4L2 stream with the corresponding raw trace using
   [check-packed-output.py](../../../tests/river-fm-driver/check-packed-output.py).
   Require at least one complete read group, at least 90% of complete
   V4L2 groups matched including C-prime flags, and no blocks missing the
   conservative error flag. The 90% match threshold allows for capture
   boundaries and is a parser check. Report absent RDS as inconclusive.
   Compare the packed words with firmware station-name and RadioText
   events independently. Keep raw output in the ignored build tree.
4. Run V4L2 compliance against the rediscovered node. Expect 48 passed,
   zero failures and warnings. Verify receiver idle, then restore river29
   and verify zero failed services.

The ordinary River USB power, stop and recovery conditions apply.
The two-station baseline is in the [X05 log](../logs/2026-12-13-riverX05-long-rds.txt).
The capture does not use playback, unplugging or a wireless restart.

## Outcome

Both stations passed the payload check. V4L2 compliance passed 48/48.
See the [hardware log](../logs/2026-12-13-riverX06-rds.txt) for exact counts.
Trailer error and correction bits remain unverified.

## Firmware metadata client follow-up

Alexander approved the silent indoor 97.7 MHz check with “Yes” on
2026-12-14. Reuse the same X06 image and installed modules over USB.
Load the receiver and run `fm-radio --device /dev/radio0 rds-text 97.7 --seconds 60`
from a fresh temporary directory. Verify station metadata and receiver
shutdown, then return to river29.

[The metadata test](../logs/2026-12-14-riverX06-rds-text.txt) displayed
programme-service and RadioText updates. The client now drains the raw
block queue, which overran in this test when no raw reader was active.
