# River X05 outdoor RDS capture — pending location confirmation

Use the [verified X05 image and installed modules](riverX05-unbind.md).
First boot in the usual USB setup. Before any capture, notify Alexander
and wait until he confirms the phone is outdoors with the wired earphones
plugged in as an antenna. Keep USB connected if it safely reaches the
chosen spot. If it cannot reach, arrange a separately approved unplugged
run before proceeding. The capture reads RDS metadata and uses no audio playback or recording.

1. Check battery and USB power again, then load the FM receiver and
   discover the V4L2 radio node. Verify that the receiver is idle.
2. Stage [the V4L2 client](../../../scripts/fm-radio) under phone /tmp.
   Run `fm-radio --device <radio-node> rds --mhz 97.7 --seconds 45` over
   the control link. Keep the output in the lab's ignored build directory.
   Confirm station frequency, signal, stereo and driver sync status.
   Record debugfs counters for layout, received groups, bad blocks and
   overruns without saving any audio. A timeout can mean no RDS data.
3. On the host, run
   `python3 tests/river-fm-driver/summarize-rds.py < capture.txt`.
   Count valid groups separately from blocks flagged erroneous. Require
   two consistent observations of each segment at the same PI before
   claiming a station name. A strong signal or sync alone is insufficient.
   The current check validates the station name and leaves RadioText for
   later if needed. Preserve raw evidence if all flags are erroneous.
4. Wait for receiver shutdown and return to river29. Apply the ordinary
   X05 stop conditions. Review any station text before adding it to
   the public candidate.
