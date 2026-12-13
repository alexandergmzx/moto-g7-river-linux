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

## Wi-Fi alternative
Alexander authorized preparation for the unplugged test on 2026-12-13 and asked for a signal before unplugging.

The USB cable cannot reach outdoors. Stage the test on USB first. Verify
the Wi-Fi SSH connection against River's known host key using
`HostKeyAlias=172.16.42.1`. Verify the same X05 release and reachability
on Wi-Fi while USB is still connected. Network addresses and credentials
stay out of tracked files and logs.

On USB, copy the FM client and `scripts/river-batt-guard.sh` to a fresh
phone /tmp directory. Load the FM module. Verify there are no existing
test or watchdog units, then start the previously used battery watchdog.

```sh
sudo systemd-run --unit=river-battguard -p RuntimeMaxSec=5min \
  sh /tmp/<test-dir>/river-batt-guard.sh -u river-x05-rds.service
scripts/river-battery-check.sh start
```

Wait for Alexander to confirm that the phone is outdoors with the wired
earphones attached, after telling him that the watchdog is active and he
can unplug. Recheck voltage and watchdog status over verified Wi-Fi SSH.
Require an estimated voltage of at least 3.85 V for capture start and no
battery stop event. Via Wi-Fi, run one supervised capture unit.

```sh
sudo systemd-run --unit=river-x05-rds -p RuntimeMaxSec=60s -p User=user \
  -p Requires=river-battguard.service -p After=river-battguard.service \
  sh /tmp/<test-dir>/capture.sh
```

The wrapper runs the same 45-second 97.7 MHz query and writes temporary
block output and the exit code. The host collects the files and checks
that the receiver powered down. If Wi-Fi drops, the capture unit remains
bounded and the watchdog can stop it. Ask Alexander to reconnect USB
as soon as the capture ends or if the link drops. Verify USB, stop the
watchdog and return to river29. The watchdog retains its normal low
battery shutdown policy.

## Outcome

Alexander confirmed he was outdoors and the wired earphones were connected.
The watchdog had enough time for a shorter 13-second capture. The receiver
then powered down. The [capture log](../logs/2026-12-13-riverX05-outdoor-rds.txt)
records 592 blocks with 591 error flags. Examine the saved data and the
firmware block-status encoding before requesting another outdoor run.
