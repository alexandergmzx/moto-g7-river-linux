# River X05 silent FM disconnect retest

Alexander approved this separate Moto G7 RAM boot with “Yes” on 2026-12-13. The [X04 run](../logs/2026-12-13-riverX04-unbind.txt)
released the reader and restored the node, then timed out on firmware enable.
X05 retains the [Madera fix](../../../patches/madera/README.md) and adds
a bounded wait for the firmware disable reply before closing SMD.
This test exercises FM driver unbind and bind over USB. Playback, suspend
and firmware restart are outside its scope.

The verified artifacts are under `artifacts/river/riverX05/`.

| File | SHA-256 |
| --- | --- |
| `ramboot-7.1.3-riverX05-gad7c829c7ae1.img` | `29c5c6f76ae5b501bfe539bf2fb0e38ec12d0f34d7dd2d37e3c2cae7cca3f50c` |
| `modules-7.1.3-riverX05-gad7c829c7ae1.tar` | `34bef0658393b304345ee1bf13852e04940f05e47f1ca7e5c349bcda677ffb56` |

Disconnect test source SHA-256
`b7d1566e79b1e09f72361d7c02f100497a9699198856b367921e3ee2b776c3a1`.

## Proposed actions

Repeat the [X04 disconnect procedure](riverX04-unbind.md) with the X05 image
and release. Verify the backup, the image and module archive hashes, USB
power and battery. Transfer the X05 archive into a fresh temporary directory
and verify it again. Require the X05 module directory to be absent before
installing. Unpack the archive using the command below from that directory.

```sh
sudo tar -C /usr/lib/modules --no-same-owner -xf modules-7.1.3-riverX05-gad7c829c7ae1.tar
sudo systemctl reboot --reboot-argument=bootloader
```

Follow the [X04 RAM boot checks](riverX04.md) using the X05 image in the second
boot command. Load the FM module by hand and run the [disconnect test](../../../tests/river-fm-driver/disconnect.py)
over SSH as root with a 60-second timeout and these arguments.
Check the kernel log for a disable timeout as well as errors during reopen.

```sh
--unbind --release 7.1.3-riverX05-gad7c829c7ae1
```

Require the reader to wake with ENODEV and the old handle to report HUP and
ERR. Verify the receiver disappears, then rebind once and require correct
tuning and shutdown on a new descriptor. Run V4L2 compliance and require
48 passes and zero warnings. Use the same power limits, stop conditions
and recovery as X04. Return to river29 and check services.

## Outcome

The [X05 attempt](../logs/2026-12-13-riverX05-unbind.txt) ended before
unbind because the RDS read returned spontaneously on 97.7 MHz. The
firmware reported 37 received groups with errors on all 148 blocks.
Rebind recovery is still pending. The approved run is closed.

## Proposed retry

Reuse the installed X05 modules and the same verified RAM image. Start
the blocking read at 87.5 MHz, then check 97.7 MHz on the fresh handle
after rebind. The runner still requires a blocked read before unbind.
If the lower frequency also returns data early, preserve that result.
The revised source SHA-256 is
`69f087ef31b77eb5a814c136c4d1abdd0057c10d3a9824b857f37f0256f60156`.

```sh
--unbind --release 7.1.3-riverX05-gad7c829c7ae1 --block-khz 87500
```

Alexander approved the 87.5 MHz retry with “Yes” on 2026-12-13.

## Retry outcome

The run passed read cancellation, old descriptor disconnect, rebind,
retune, delayed shutdown, 48/48 V4L2 compliance and module unload.
See the [X05 log](../logs/2026-12-13-riverX05-unbind.txt).
