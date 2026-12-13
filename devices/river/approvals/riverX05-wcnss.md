# River X05 silent WCNSS restart

Alexander approved the silent USB restart with “Ok, keep working on it” on 2026-12-13.

Use the same image and modules verified in the [X05 rebind run](riverX05-unbind.md).
Boot from RAM on USB. Restarting WCNSS can interrupt Wi-Fi and Bluetooth.
Keep SSH on the USB link. This is an RF control test with no audio routing.

1. Verify the backup, the existing X05 module, the RAM image and battery.
   Use the X05 RAM boot sequence with the installed modules. On X05 check
   zero failed services and the kernel log. Run `sudo modprobe radio_wcnss_fm`.
2. Copy [restart-wcnss.py](../../../tests/river-fm-driver/restart-wcnss.py) and
   [disconnect.py](../../../tests/river-fm-driver/disconnect.py) to a fresh
   directory in phone /tmp. Verify the digests below and run
   `sudo timeout 90 python3 -I -u /tmp/<test-dir>/restart-wcnss.py --restart`.
3. The test identifies the remoteproc by name `a204000.remoteproc` and
   checks that it owns the APPS_FM channel. Require USB power, an idle
   receiver and a blocked read on 87.5 MHz before writing `stop` once to
   that remoteproc's `state` file. Require offline state, endpoint removal,
   ENODEV from the read and HUP/ERR on the old handle. Close it. Write
   `start` once to the verified remoteproc state file. Wait for the
   running state and new bound endpoint, then tune 97.7 MHz through a
   fresh handle.
4. Check that the receiver shuts down, the kernel log is clear and USB
   SSH still works. Run `sudo v4l2-compliance -d <rediscovered-node>` and
   expect 48 passes, zero failures or warnings. Read WCNSS status and
   confirm that the Wi-Fi interface reappears if present before the test.
5. Return to river29 and verify zero failed services. Use the same power
   limits and stop conditions as the X05 rebind run. If a check fails,
   stop and use its verified bootloader or Linux reboot recovery. An
   offline WCNSS can be recovered by rebooting to river29. Skip any
   second stop or start attempt.

| Script | SHA-256 |
| --- | --- |
| restart-wcnss.py | `4afd664ec91b3e2ea994027956923e5353bacbc5ba53cc49f0d352a26ab2c23c` |
| disconnect.py | `69f087ef31b77eb5a814c136c4d1abdd0057c10d3a9824b857f37f0256f60156` |

## Outcome

[The hardware log](../logs/2026-12-13-riverX05-wcnss.txt) records a stop
blocked in Wi-Fi removal and successive SMD command timeouts. This run was
stopped. A repeat needs a separately approved procedure that brings the
Wi-Fi interface down while WCNSS is still responsive, checks USB control,
and then stops the remoteproc. Such a repeat would cover FM restart with
Wi-Fi quiesced. Recovery with Wi-Fi active remains unverified.
