# River X03 FM desk run on USB

On 2026-12-13 Alexander authorized hardware validation in chat with "You can use the phone for the hardware validations" and "run it yourself". The [lab rules](README.md) apply. Local authentication is still required.

| Item | Value |
| --- | --- |
| Kernel | `river-fm-x03`, commit `dc87d4d1b934`, release `7.1.3-riverX03-gdc87d4d1b934` |
| RAM image SHA-256 | `5f7a5d16f7c0513a2ba6238161f7b1c7ed537c8213f211b7346e13eec18df4ff` |
| Modules SHA-256 | `101c2a4594cfa402b301aefdaa389b539c5749ff83aa013d6ef7fd3e31803057` |
| Receiver patch SHA-256 | `d0a9cb704d05aa8ff4f2668c9cf34e338216e756e8c464e0922da9b463a2f2bb` |

The two artifacts are under `artifacts/river/riverX03/`. The X02 boot arguments match.
Only the local version changed in the build configuration. The FM changes address
power cycling, replies, poll readiness and suspend. SMD FIFO retries are bounded.
ARM64 compilation and module linking succeeded with the same three unrelated
warnings as X02. Modem backup checksums passed.

## Local run

The initial lab helper `build/riverX03/run` checked hashes
and voltage and staged the archive under a new temporary path. The corrected boot sequence uses the following
commands. Here `rel` is the release above. The module folder must be absent.

```sh
sudo -v
sudo -n tar -C /usr/lib/modules --no-same-owner -xf modules.tar
sudo systemctl reboot --reboot-argument=bootloader
fastboot boot artifacts/river/lk2nd-forcefastboot/lk2nd-23.1-forcefastboot-msm8953.img
fastboot boot "artifacts/river/riverX03/ramboot-$rel.img"
```

Verify river and slot a first, then lk2nd-msm8953, river and version 23.1
before the second boot. On X03 execute `sudo python3 -I -u -c "$desk"`
where desk is the local test source `build/riverX03/desk.py`. Its SHA-256 is
`3550458b5025d3b77c27967f92e9194bc4cbbacf3b0556d1efa884b5a232d4fe`.
It runs `modprobe radio_wcnss_fm`, `v4l2-ctl -d /dev/radio0 --all`,
`v4l2-compliance -d /dev/radio0`, tune/seek, bounded receiver tests,
`rtcwake -m freeze -s 15` active and idle, driver unbind/rebind and
`modprobe -r radio_wcnss_fm`. Only the FM debugfs injection, drop and delay
controls and the FM driver bind/unbind files are in scope. No WCNSS restart.
Return with `sudo reboot` on Linux, `fastboot continue` at lk2nd or
`fastboot reboot` at Motorola fastboot. Check for river29 over USB.
Listening needs earphone confirmation and is separate from this automatic pass.

## Limits

USB connected, estimated voltage at least 3.80 V before writes and at least
3.75 V throughout. Earphones attached as antenna. Alexander requested the loudspeaker for listening. Use the existing gain caps, 60% initial volume,
70% ceiling. Use an unused module folder, a RAM boot and temporary captures.
Leave the daily boot entry, partitions and installed files untouched.
Enable diagnostic hooks on this test build only.

## Proposed sequence

1. Check idle open and status send no frames. Run V4L2 compliance against the
   X02 baseline of 48 passes and zero warnings.
2. Tune and seek in both directions. Check RDS poll waits for data, verify both
   injected layouts and check malformed input counters. Record absent RF data
   separately. Stop if the helper exits early.
3. Drop one station reply. Expect one timeout, then successful status. Delay
   a reply and check that a later request cannot consume stale data.
4. Try two overlapping handles with bounded repeats. Verify a single power
   session, shutdown after three seconds idle and at least 500 ms before restart.
5. Check suspend refusal during active use and successful idle suspend and wake.
6. Listen briefly through the V4L2 River profile. Verify cleanup, restored
   volume and routing, closed capture device and receiver shutdown.
7. Test driver unbind with a blocked reader, then rebind and retune. Expect
   disconnect notification and no hanging handles. A WCNSS restart requires
   explicit inclusion in the final approval and goes last.

Stop on any unexpected timeout, stalled firmware, kernel warning, audio routing
fault, voltage breach, unexpected reset or failed check. End playback and
return to river29 if possible. Record the outcome in the device log.
Outdoor RDS capture needs a separate sheet and a signal check first.

## First outcome

See the [desk log](../logs/2026-12-13-riverX03-desk.txt). The test stopped
after two injected losses. Both debugfs fault selectors persist until cleared.
Before a retry, clear each selector in a finally block, check the hit count
and keep the same image and module folder. The old combined helper is retired.
Use the explicit systemd reboot argument and verify the USB path and product.
For listening, the speaker limits are analog 8 and digital 817. Use the
earphones as the antenna and restore the previous profile after playback.

## Repeat approval

On 2026-12-13 Alexander answered “yes” to repeating the corrected test and
playing FM through the capped loudspeaker. Reuse the verified RAM image and
the installed module directory. Clear each fault selector before checking
recovery. Keep the earphones connected as the antenna. Use the guarded
river-speaker profile for a short sample on 107.3 MHz, then verify cleanup.

## Longer listening sample

On 2026-12-13 Alexander requested “Yes, play it now for about 40 seconds.”
Use a fresh RAM boot with the same checks and hashes, limited to the
loudspeaker check. Measure only the active speaker monitor stream in memory
for three seconds. Keep peak and RMS values only. No microphone or recordings.
Skip suspend and unbind. Return to river29.

Alexander requested a repeat of the same sample on 2026-12-13 because he
missed it. Repeat only the listening check with the same limits and cleanup.

## One speaker-only volume check

After hearing mostly static, Alexander asked “use the 100% of the loudspeaker”
and “continue” on 2026-12-13. One temporary speaker-only check at 100% software
volume after comparing local FM signals. No other streams, no microphone,
no increase to the hardware limits (8 and 817), no change to normal defaults.
Restore the previous sink volume and profile immediately after the sample.

Alexander requested “try 977 again” on 2026-12-13. Use the same RAM boot,
temporary 100% speaker-only limit and gain checks for 97.7 MHz alone.

## Final status

[Repeat log](../logs/2026-12-13-riverX03-desk.txt). Reply recovery and
active suspend refusal passed. Stop on the idle suspend warning in
madera_suspend_noirq. The separately requested listening checks confirmed
audible reception at 97.7 MHz. Back on river29. No pending device actions.
