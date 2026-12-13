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

## Proposed follow-up with Wi-Fi quiesced

Use the verified X06 RAM image and USB boot procedure from
[the X06 test sheet](riverX06-rds.md). Requires separate approval.
Check that USB SSH is active and that wlan0 is the sole WCNSS Wi-Fi
interface. Before starting the FM reader, disconnect Wi-Fi while
firmware is still responsive. Set wlan0 unmanaged for this boot,
take it down and verify the administrative UP flag is clear.

```sh
sudo nmcli device disconnect wlan0
sudo nmcli device set wlan0 managed no
sudo ip link set dev wlan0 down
```

Check the kernel log and USB connectivity again. If any teardown
command times out, stop here and return to river29. Otherwise run
the same guarded stop/start check after recording the X06 release
and the updated script digest. Test the old handle, the new endpoint,
tuning and V4L2 compliance. Restore river29 and verify its Wi-Fi comes
back. This isolates FM restart with Wi-Fi down. It does not validate
recovery while an active Wi-Fi connection is being torn down.

X06 command after staging the two scripts under the same temporary
path as before. Updated restart script SHA-256 `afabad90c2f743366ff2e5ed953f5a6114adf6e942e7bab2e6d1c3078d275df8`.
The disconnect script digest above is unchanged.

```sh
sudo timeout 90 python3 -I -u /tmp/<test-dir>/restart-wcnss.py --restart --release 7.1.3-riverX06-g530c641776f4
```

Alexander approved the X06 repeat with Wi-Fi down with “Yes” on 2026-12-13.

### X06 outcome

X06 booted with zero failed services. NetworkManager reported that wlan0
was not active when the disconnect command ran. It was connected by the
time the read-only follow-up checked. Neither remoteproc write was issued.
The follow-up kernel log also contained two clock update warnings from
`drivers/clk/qcom/clk-rcg2.c` in the boot sequence. The test stopped.
For any future retry, check the boot log first and let NetworkManager
settle before deciding whether a disconnect is needed.

River29 recovered with zero failed services and Wi-Fi connected.
The previous boot journal identified both warnings as
`pclk0_clk_src` from `msm_dsi_host_power_on`, the same display warning
documented in the [River17c log](../logs/2026-12-11-river17c-main-camera.txt).
For a fresh retry, accept only these pre-existing boot warnings after
checking the clock name and call trace. Continue to stop on new warnings
during the test. Wait for NetworkManager to report connected or
disconnected before running the applicable teardown steps.

Alexander approved the retry after confirming the known display warning and allowing Wi-Fi to settle. The revised restart script digest is `6fe024a97ebd7d42b4f016431b323b7343f0cc2f3fb74afeb3a8cae8706cd2bf`. The `--boot-warnings` argument carries only the verified count from the boot log.

### X06 Wi-Fi-down retry outcome

After Wi-Fi disconnected and wlan0 was down, the stop reached WCNSS
offline and disconnected the old FM descriptor in 1.793 seconds.
The trace showed the shutdown-service timeout and one FM
`no reply to 0x4c02` / `disable receiver failed: -110` pair. The
script stopped before start. River29 recovered with zero failed services
and Wi-Fi reconnected. No second stop or start was attempted.

For a further separately approved retry, allow only that exact pair
between the stop request and verified offline state. Require endpoint
removal and a disconnected old handle before allowing start. The
revised script recognizes the pair only in that phase, and still
rejects a failed enable reply or any new fault after start. Add
`--allow-stop-disable-timeout` to the X06 command.
Updated restart script SHA-256 `e353a08b30d7ff258319babb88ad5bd255f710827f7001ae944706fdce82654b`.

Alexander approved the silent stop/start retry with “Ok, continue then” on 2026-12-13.

### Final X06 result

Stop and start completed with Wi-Fi down. The old read disconnected,
a new handle tuned 97.7 MHz and compliance passed 48/48. The stop-phase
disable timeout matched the approved exception. See the
[hardware log](../logs/2026-12-13-riverX06-wcnss.txt).
