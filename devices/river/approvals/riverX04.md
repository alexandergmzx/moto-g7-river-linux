# River X04 Madera suspend check — approved

On 2026-12-13 Alexander approved this X04 RAM test with “ok, do it”. The X03 run ended on river29.
Keep the existing boot entry and X03 modules untouched. Follow the
[lab rules](README.md). Approval covers this image and run only.

## Build and scope

Local branch `river-madera-pm` at `6a644246c355` on X03. The sole source
change is the [Madera IRQ patch](../../../patches/madera/README.md).
The aim is to reproduce the [X03 sequence](../logs/2026-12-13-riverX03-desk.txt)
and determine whether idle sleep and subsequent audio work without the warning.

The release is `7.1.3-riverX04-g6a644246c355`. Both files are under
`artifacts/river/riverX04/` and listed in the [checksum file](../../../artifacts/SHA256SUMS).
The boot arguments and configuration match X03 except for the release.
The build retains the same three compiler warnings outside the changed driver.

| File | SHA-256 |
| --- | --- |
| `ramboot-7.1.3-riverX04-g6a644246c355.img` | `d60164cf45b022065460c85859d4352ae33df79f51c9bbc906e1f191d04250a1` |
| `modules-7.1.3-riverX04-g6a644246c355.tar` | `c8a6530df0d0adc3de41d5e2269035c0aeef1056972083ac1ea666769045346a` |

## Proposed boot sequence

Verify the two hashes and the lk2nd image. Follow the [RAM boot guide](../../../docs/guides/custom-kernel.md)
using the explicit systemd reboot argument exercised on X03. Transfer the archive
to a fresh temporary directory and verify it again. Require the target release
directory to be absent. On River, from the temporary directory, run only after approval.

```sh
sudo tar -C /usr/lib/modules --no-same-owner -xf modules-7.1.3-riverX04-g6a644246c355.tar
sudo systemctl reboot --reboot-argument=bootloader
```

On the host pin the validated USB path as `$port`. Require product river,
slot a before the first boot. Require lk2nd-msm8953, lk2nd:device river and
lk2nd version 23.1-forcefastboot before the second boot. Stop on mismatch.

```sh
fastboot -s "$port" boot artifacts/river/lk2nd-forcefastboot/lk2nd-23.1-forcefastboot-msm8953.img
fastboot -s "$port" boot artifacts/river/riverX04/ramboot-7.1.3-riverX04-g6a644246c355.img
```

## Proposed hardware checks

Use USB power, earphones connected as antenna, no playback during sleep.
Before a write run `scripts/river-battery-check.sh write`. Require at least
3.80 V estimated and a verified backup. Stop below 3.75 V estimated, below
3.55 V raw twice, above 42 °C, or on loss of USB power.

1. Confirm the expected release, zero failed units and a clean kernel log.
   Check `cat /proc/interrupts` for the actual Madera parent line. Save
   relative counters and the IRQ wake state if exposed. Do not assume 100.
2. Start with the FM module unloaded. Run `rtcwake -m freeze -s 15` once.
   Record elapsed boot time including sleep. Confirm an RTC wake and inspect
   the new kernel messages before any further test.
3. Run `modprobe radio_wcnss_fm` and `v4l2-compliance -d /dev/radio0`.
   Require 48 passes, zero failures or warnings. Hold a tuned 97.7 MHz
   handle open. Repeat the freeze request and require the FM driver's
   refusal, a prompt return and a working station read.
4. Close that handle. Wait for debugfs stats to show receiver off and zero
   users. Repeat the idle RTC test. Require a clean wake again. Check the
   audio card, interrupt counters and sound routing after wake. Check that
   tuning still works, and that the FM input is off after the last close.
   Zero new interrupts alone is inconclusive without a known interrupt source.
5. Return to river29. Compare logs around both wakeups. A clean RTC wake
   alone cannot confirm codec interrupt delivery.

Stop on any new kernel warning, unexpected timeout or reset, stuck IRQ,
failed check or battery limit. Return with `sudo systemctl reboot` on Linux,
`fastboot continue` at lk2nd or `fastboot reboot` at Motorola fastboot.
Confirm river29 and zero failed units. Do not write partitions or change slots.

## Separate follow-up tests

Driver unbind and a WCNSS restart are outside this sleep check. After a
clean pass, use an independent run for each. For unbind, hold a blocked
RDS reader, require disconnect and prompt reader exit, close old handles,
rebind, rediscover the node and retune. A WCNSS restart can interrupt Wi-Fi
and Bluetooth. Test it last, over USB, with separate explicit permission.
Verify old handles disconnect, a new APPS_FM endpoint appears, and a fresh
open can tune. Never treat an old descriptor as the restarted receiver.

## Desk results

[Hardware log](../logs/2026-12-13-riverX04-suspend.txt). The unloaded and
bound idle checks passed. Active FM refused sleep and remained usable.
The X03 interrupt warning did not recur. The Madera line was wake-enabled,
but a new interrupt from the codec was not independently demonstrated.

## Post-wake listening check

After the silent checks Alexander confirmed “I’m here. Use 100% software
volume again with the same amplifier limits.” One temporary 97.7 MHz sample
on the loudspeaker for about 40 seconds. Analog gain at most 8, digital
at most 817. Restore the previous volume and route. No microphone.

The listener confirmed 97.7 MHz after wake. Cleanup passed. River29 was
restored with zero failed units. This run is closed. For future listening
tests, notify Alexander and wait for him to confirm he is ready before playback.
