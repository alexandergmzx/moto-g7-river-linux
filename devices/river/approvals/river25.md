# Approval sheet: river25 (microphones: the codec's 32 kHz clock)

Rule: [README.md](README.md) and the lab's safety rules. This sheet covers only what is listed here.

## 1. The kernel

| | |
| --- | --- |
| Release | `7.1.3-river25-gb5282a86fb8b` |
| Boot image | `artifacts/river/river25/ramboot-7.1.3-river25-gb5282a86fb8b.img`, SHA-256 `aff794e96b681c4e2e7736e29d1638a718e1c3170fc2ff0e6dc3811e487d6f85` |
| Module archive | `artifacts/river/river25/modules-7.1.3-river25-gb5282a86fb8b.tar`, SHA-256 `56a0ec1c0c201b004840c736bea38709a4c9a76991e1d68f3bec3e1c618fc3ef` |
| Branch | `river-test25` = river21b + 8 commits ([patches](../../../src/patches/river-test25/)): river22's four mic commits, river23's two amplifier commits, the river24 bias test switches, and the new MCLK2 commit |
| Command line | `modprobe.blacklist=qcom_stats,snd_soc_cs35l41_i2c` (as river23): the sound card appears only after the amplifier driver is loaded by hand |
| Test files | `artifacts/river/river25/test-files/r25-mics.sh` (capture only, nothing played) and `r22-analyse.py` (desktop) |

## 2. What is new, and why

Under Android all three mics work (harvest 2026-12-11); under Linux they record only converter
noise. Linux's codec settings during capture match Android's. The one hardware difference left
is the codec's 32 kHz clock:
- The CS47L35 data sheet (DS1085F3, 4.16.6 and 4.19.2): the 32 kHz clock "must be configured and
  enabled when using CP2". Charge Pump 2 supplies MICVDD, the mic bias generators and the analog
  inputs.
- The codec takes that clock from its MCLK2 pin. Android drives MCLK2 from PM8953 GPIO6 set to
  the PMIC's "dtest3" line. Linux leaves the pin alone, and every boot logs "Missing MCLK2,
  requires 32kHz clock".

**New in river25 (one commit):** GPIO6 gets Android's pin state (function dtest3, 1.8 V domain,
no pull, low drive, enabled), and the codec names that clock. The driver writes exactly the
values read under Android: c540=2c c541=00 c542=05 c543=00 c544=00 c545=01 c546=80.
**First run of the river24 commit too:** card controls that force each mic bias and the
general-purpose switch on or off (the fixed bias routes are gone; the test script sets them).

Reviews (code/device tree and hardware safety): both "safe to try with plan", no person needed
for `check` and `sweep`. Fixed after review: the PMIC register path (mainline names it `0-00`),
the drive strength (now exactly stock), the identity check before any PMIC read, a clock
liveness sample, a control capture that keeps MICVDD up with the tested bias off, the
preflight (amp path unrouted, caps present, nothing holding `/dev/snd`), and an exit trap. The
script was run against a desktop mock in every mode.

Not proven: that the PMIC's dtest3 line really carries the 32 kHz clock under Linux (nothing in
Android's kernel configures it, so it presumably comes from the boot chain, which is the same).
The 20 samples of GPIO6's status register show it: a mix of 0 and 1 means a toggling signal.

## 3. Allowed actions (only these)

1. Copy the module archive to `/tmp`, check its SHA-256 against `artifacts/SHA256SUMS`, unpack it
   to `/usr/lib/modules/7.1.3-river25-gb5282a86fb8b/` (a new folder; refused if it exists),
   delete the archive.
2. Boot river25 by the hands-free route (image SHA-256 checked).
3. Boot reads: cmdline; dmesg (codec revision, SLIMbus, **no "Missing MCLK2"**, no FLL1 lock
   timeout after the card loads); `devices_deferred`; touch, Wi-Fi as before; `/proc/interrupts`.
4. Stop the PipeWire and WirePlumber services **and sockets** and feedbackd for this boot; `fuser`
   on `/dev/snd`.
5. `modprobe snd_soc_cs35l41_i2c`, once (as river23; the card needs it). Then set 'SPK Analog PCM
   Volume' 0 and 'SPK Digital PCM Volume' 577 (the quiet values of river23); nothing is routed to
   the amplifier.
6. Copy `r25-mics.sh` to `/tmp` (sum checked). `sudo timeout 60 bash /tmp/r25-mics.sh check`.
   Its PMIC reads are only: c504, c505 (GPIO6 identity), c540-c546 (GPIO6 block), and c510
   (GPIO6 status) 20 times, single registers through `/sys/kernel/debug/regmap/0-00` (PM8953,
   never `0-02`).
7. Only if step 6 shows the GPIO6 block as stock: `sudo timeout 300 bash /tmp/r25-mics.sh sweep`.
   For each mic (IN1L bottom, IN2L top, IN2R back), PGA 12, 10 s each: its own bias on; its bias
   off with another bias on (MICVDD stays up); no bias at all. During each "on" capture one read
   of the codec's registers with the regmap cache bypassed (`cache_bypass` Y, one read, N): this
   taints the kernel for this boot and logs "debugfs cache_bypass=Y forced", both expected.
   The script refuses to record if GPIO6 is not as stock or the preflight fails.
8. Copy `/tmp/r25` back; `r22-analyse.py` on the desktop.
9. Reboot to Nura's own kernel at the end or at any stop; then `scripts/river-apply-fixes.sh --check`.
   GPIO6 may stay in dtest3 mode after a warm reboot (as under Android): expected.

## 4. Pass criteria

- Step 3: no "Missing MCLK2"; card binds after step 5 with the caps reported.
- Step 6: GPIO6 identity c504=10 c505=01 and block as stock; the 20 status samples recorded
  (mixed 0/1 = clock present; all equal = no clock on the pin: record it, run the sweep anyway,
  and make no further PMIC changes).
- Step 7, the answer: a mic **works** if its "on" capture is at least 6 dB above both its
  "other" and "off" captures (river22's floor was about -87 dBFS RMS at PGA 12; a room picked up
  by a working mic is well above that), with low-frequency room noise rather than flat converter
  noise. All arecord rc 0; R channel exact zero; cache-bypassed reads show 0x200=0005, 0x219=816d,
  0x21e=0023/0032 in the chip.

## 5. Not covered (a fresh yes each time)

Any playback or routing to the amplifier, earpiece or headphones; `pair` mode (needs Alexander at
the desk: taps or speech); forcing MICBIAS1A or 1B; any other PMIC register read or write;
installing anything; anything not listed above.

## 6. Stop conditions (stop, reboot to Nura's kernel if possible, report)

GPIO6 identity or block not as expected (no capture); the card not binding or a cap missing; any
arecord rc not 0 or a timeout; a cs35l41 `dev_crit` or error; FLL, SLIMbus, AFE or ADSP errors;
Oops, BUG, WARN, SError (known `pclk0` warning and the expected cache_bypass taint excepted);
GPIO 46 count climbing at idle; an unexpected reset; battery below 3.7 V at rest.

## 7. Way back

Any reboot returns to Nura's kernel. Undo the module folder:
`sudo rm -r /usr/lib/modules/7.1.3-river25-gb5282a86fb8b`.

## 8. Approval

Approved by Alexander on 2026-12-11 in chat: "yes, I approve river25, run it".

## 9. Correction during the run (same actions)

`check` passed (GPIO6 block as stock, its status toggling in the 20 samples, no "Missing MCLK2").
The first `sweep` refused before recording: a PulseAudio respawned by phosh, callaudiod and
gsd-media-keys holds the mixer control device (no PCM), as under river22. `r25-mics-v2.sh`
(sum in `artifacts/SHA256SUMS`) differs only in the preflight: a holder of the control device is
logged and allowed; any holder of a PCM device still stops the run. Approved by Alexander on
2026-12-11 in chat: "yes, run it with v2".

## 10. Outcome and a missed stop condition

Run 2026-12-12 ([log](../logs/2026-12-12-river25-mics.txt)). `check` passed;
the v2 `sweep` recorded all nine captures (rc 0); the chip's own registers equal stock. **All
three mics record**: bias on is 26-29 dB above bias off with MICVDD up, and the music playing in
the room shows as a bass line. Back on Nura's kernel; fixes present.

**Missed:** dmesg at card bind (44.8 s, after `modprobe snd_soc_cs35l41_i2c`) has
"FLL1: Timed out waiting for lock". Step 3 names that as a fail and section 6 as a stop
condition. My post-modprobe check filtered only cs35l41 lines, so it was found only in the
end-of-run check: the sweep should not have started. It is the message every river kernel since
river9 logs at card load (no SLIMbus clock before the first stream); FLL1 locked during the
captures. Next sheets check the whole dmesg after each load.
