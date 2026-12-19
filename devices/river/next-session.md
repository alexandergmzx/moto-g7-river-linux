# River next session (2026-12-18)

The [standing authorization](approvals/README.md) applies to future work.
Earlier test approvals below describe those runs.

Short list for the next time Alexander is at the desk or answering in chat; the plan behind it
is the [feature roadmap](../../docs/feature-roadmap.md), the full list the [worklist](worklist.md).
Replace this file's contents each time.

## First priority — charging and daily use

Follow the [December 14 plan](../../docs/feature-roadmap.md). Start with
a separate river29-based build with charging disabled. The integration
worktree is `build/river-charger/linux` on `river29-charger-disabled`,
with the resolved merge staged. Build output is in
`build/river-charger/out`. The River device tree and both power-supply
objects compiled. The full kernel and module build also passed. The
compiled charger node is disabled and references the existing battery.
The [host regression test](../../tests/river-charger/test_disable.py)
passed the confirmation deadline, register write and read failures,
stuck enable bit and recovery after a verified retry. The real restoration
routine passed checks for masked writes, deferred IRQ restoration, skipped
limits while charge state is uncertain and a failed restore write.

The charger-disabled regression image is in `build/river-charger/ramboot`.
SHA-256 is `3266567ff463dfe55018f3cd9cd941351ab7bf21573258c24cc099b273b227bf`.
The linked module is excluded from the staged modules and initramfs addon.
The image RAM-booted with the charger module absent and reached SSH.
The installed root lacked matching modules. Touch, sound and gauge
devices were absent, and nftables, zram swap and tqftpserv failed.
Repeat the hardware comparison with matching modules available to the
running root from early boot. In a second trial, mounting matching modules
from `/tmp` after SSH came up restored the Himax input device and battery
telemetry. USB SSH worked, and all failed services cleared after restarting
them and resetting the tqftpserv start limit. The charger module stayed
absent. ALSA still had no card. The kernel reported a SLIMbus QMI timeout
and deferred the sound card while waiting for the codec's SLIMbus address.
Compare with a control boot before attributing this to the charger changes.

A follow-up RAM image staged the extra modules outside the initramfs module
search path, then copied them to a tmpfs at the root handoff. The River
ALSA card and Himax input device appeared on that boot. The gauge needed
additional modules. With the full module set temporarily mounted, the
gauge read 4.010 V and restarting the modem slot service cleared the only
remaining failed unit. The charger module stayed absent. This verified
device enumeration and telemetry. Test actual playback and touchscreen
response separately.

The next RAM image included the SDAM supplier for the gauge and the
modem memory services at handoff. It reached SSH with the ALSA playback
and capture devices, Himax input, a 3.995 V battery reading and zero
failed units. The modem UIM oneshot eventually exited successfully.
The charger module was absent. Read-only checks on the previous boot
showed charge enable clear, JEITA disabled and the charger watchdog off.
No charging current was enabled during these tests.

The local integration worktree now latches a stop when a confirmation
expires. The sysfs handler also rejects a confirmation that arrives
after the deadline while the timeout work is pending. A fresh module
load is required to start again. The charger module rebuilt and the host
test passed both timeout paths, including refusal of the next heartbeat.

The software deadline requires a running CPU. River's recorded handover
had both watchdog enable bits clear. The integration now preserves the
inherited bite configuration and refuses an armed probe before charger
writes if the timer is enabled, enabled on plug-in, or unreadable.
The module rebuilt and mocked register tests cover those cases.

Qualcomm downstream revisions differ. One [sets the charge-disable bit
on watchdog bite](https://android.googlesource.com/kernel/msm/+/a47556e04e2a7eb83b2608116b9d9f04057d6202/drivers/power/supply/qcom/qpnp-smb5.c).
The [revision referenced earlier](https://android.googlesource.com/kernel/msm/+/1a4b384857a9b5ec3dceebc060096f7cf88f82ec/drivers/power/supply/qcom/qpnp-smb5.c)
clears it. Neither establishes River's actual expiry behavior.

### Watchdog test preparation

The [read-only baseline script](../../scripts/river-charger-baseline.sh)
ran on river29 with the charger module absent. Charge enable was clear,
watchdog control was `00`, watchdog timeout configuration was `8f`,
and both watchdog interrupt bits were clear. The gauge showed 4.011 V,
0 mA and 29.3 °C. Miscellaneous interrupt status was `08`.
The [downstream PMI632 device tree](https://github.com/LineageOS/android_kernel_xiaomi_sdm439/blob/lineage-20/arch/arm64/boot/dts/qcom/pmi632.dtsi)
names bit 3 AICL completion, and bits 0 and 1 watchdog snarl and bark.
It gives no separate bite interrupt on this peripheral. A bark event can
show the timer ran. It cannot establish bite or current cutoff.

The baseline script now accepts `--watch N` for timestamped observations.
It reads the real-time and latched interrupt registers, watchdog settings
and charge enable. It exits on a failed read, a loaded charger module or
charge enable set. A five-sample river29 control run showed real-time
status `08`, latched status `00`, and charge enable `00` throughout.
The running kernel exposes the register map read-only.

For a separately approved first hardware test, use a dedicated diagnostic
with the charge-enable bit verified clear before and throughout the test.
Keep charging limits untouched. Save the watchdog configuration and IRQ
state, observe a baseline, then check for a fresh bark event with no
automatic watchdog petting. Stop on a readback mismatch, reset, missing
telemetry or any indication of charging. Verify that saved configuration
is restored before leaving the test. Establish a reliable bite observable
before calling the expiry test complete. A later supervised trial would
need to verify actual cutoff with measured battery current. Keep thermal
protection and charge termination open. The river2 procedure is historical.

Use the plug-in trigger for the first diagnostic design. Qualcomm's
[SMB5 setup](https://android.googlesource.com/kernel/msm/+/a47556e04e2a7eb83b2608116b9d9f04057d6202/drivers/power/supply/qcom/qpnp-smb5.c)
uses it. The [direct timer enable example](https://android.googlesource.com/kernel/msm/+/1ddf2bd61a91685f279eae990ede23cfd74a03ff%5E2..1ddf2bd61a91685f279eae990ede23cfd74a03ff/)
is for an SMB1355 parallel charger, so it does not establish equivalent
behavior on River. Confirm a Wi-Fi SSH connection before the supervised
USB disconnect and reconnect so logging can run independently of the
USB link. Keep the diagnostic's write interface limited to the watchdog
configuration under test.

### Watchdog diagnostic ready for review

The [diagnostic source](../../tests/river-charger/watchdog/river_pmi632_watchdog.c)
and [host test](../../tests/river-charger/watchdog/test_watchdog.py) are
in the repository. The AArch64 module built against the charger-disabled
kernel. The host test passed default read-only behavior, stale interrupt
and charge-enable refusal, fresh bark, timeout, interruption and failed
configuration and restoration writes.

- RAM image under `build/river-charger/ramboot-handoff-baseline/`,
  SHA-256 `2bddb1f99338cb884f34e828def732fd8a0b540c3ce60aef59c4059b4b567226`.
- Diagnostic module `build/river-charger/watchdog-module/river_pmi632_watchdog.ko`,
  SHA-256 `800cbf18dcfbb661f0e6a5cee34c2b4d4d95c6a5e2bcf5d5d253c6befa41ec05`.
- On the RAM boot, verify the charger module is absent and Wi-Fi SSH
  works. Stage only the diagnostic in `/tmp`. Run
  `sudo insmod /tmp/river_pmi632_watchdog.ko` and inspect the logged
  baseline. Then unload it with `sudo rmmod river_pmi632_watchdog`.
- Pending separate approval, run
  `sudo insmod /tmp/river_pmi632_watchdog.ko observe=1` over Wi-Fi.
  The diagnostic requires charge enable clear, no stale watchdog latch,
  control `00` and timeout configuration `8f`. Its only write is a
  masked update of `1651` to set bits 6 and 1, followed by a masked
  restore of those bits and readback of the original byte.
  Once the observing message appears, disconnect and reconnect USB
  once. A fresh bark ends the observation, otherwise it ends after
  600 samples or an error. The diagnostic leaves the timeout settings,
  charge-enable command and interrupt latches untouched.
- Save the log and read-only baseline again. Stop on a reset, unexpected
  charging state or failed restoration. A successful run observes a
  bark and verifies restored control `00` with charge enable clear.
  Unload the diagnostic if loaded and return to river29. A timeout
  is inconclusive about whether the timer started or the latch was visible.

**Run result, 2026-12-14.** Alexander replied "Ok, I approve" for this
watchdog-register test and confirmed the one USB disconnect and reconnect.
The Wi-Fi trace recorded USB dropping below 0.05 V and returning to about
5 V. Watchdog control read `42` during the observation. No bark was seen
before timeout. The diagnostic read back restored control `00`.
Postflight also read charge enable `00`, latched status `00`, timeout
configuration `8f`, and battery current 0 mA at 4.011 V and 28.5 °C.
This run leaves watchdog startup and bark visibility unresolved.
Desktop traces are in `build/river-charger/watchdog-*.txt`.

### Follow-up watchdog check

The revised diagnostic requires USB present at baseline and logs the
PMIC's USB-present transitions. It reads both live and latched watchdog
status and records whether a bark followed a detected reconnect. The
observation window is 180 seconds. The only write remains the masked
watchdog control update and restoration at `1651`. The host test now
checks the disconnect and reconnect sequence and a live bark with
the latch clear. The module rebuilt successfully.

Use the same RAM image and procedure with
`build/river-charger/watchdog-module-v2/river_pmi632_watchdog.ko`
(SHA-256 `e54cb6b000ce06f1fb3ba84797d96325575595ee1df38a39c28e2da06433a5a8`).
Approval for the first module covered the first run. Obtain separate
approval before running the revised module with `observe=1`.
Alexander replied "Ok, I approve" for the revised test on 2026-12-14.
If the PMIC sees the cycle and neither status reports bark, the result
still leaves watchdog operation unverified. Do not infer a cutoff.

**Follow-up result, 2026-12-14.** Alexander confirmed the cable cycle.
The PMIC reported USB absent at 67.263 seconds and present at 70.623
seconds of uptime. Neither live nor latched status showed a bark before
the observer timed out at 219.128 seconds. This rules out a missed PMIC
plug-in transition in this run. The module restored control `00`. The
postflight read charge enable `00`, watchdog configuration `8f` and
0 mA at 4.011 V and 28.7 °C. Desktop traces are in
`build/river-charger/watchdog-v2-*.txt`. Review the timer prerequisites
and interrupt routing before another cycle with different settings.

### Interrupt routing review

The daily kernel reads the PMIC miscellaneous interrupt enable byte
(`1615`) as `00`. The bark line is configured for a rising edge in
`1611` through `1613`. The watchdog observer set the charger peripheral's
bark-enable bit in `1651` and never requested an SPMI interrupt. The
kernel's PMIC arbiter enables interrupt delivery separately when it
unmasks the Linux IRQ. Its acknowledge path clears the peripheral latch.
The baseline tool now captures IRQ configuration and samples the enable
byte. The value during the previous run was not sampled.

Compare with Qualcomm's [downstream initialization and IRQ handling](https://android.googlesource.com/kernel/msm/+/a47556e04e2a7eb83b2608116b9d9f04057d6202/drivers/power/supply/qcom/qpnp-smb5.c).
It enables the charging path before configuring the watchdog, and
registers a bark handler. Neither difference establishes why River's
charge-disabled observer timed out. A useful follow-up would count the
Linux bark IRQ with a handler that does not pet the timer, verify the
SPMI route and cleanup, and keep charge enable clear. A repeat using
only polling would leave the same ambiguity.

### Routed bark test ready for approval

Use the same RAM image with
`build/river-charger/watchdog-module-v3/river_pmi632_watchdog.ko`
(SHA-256 `334e9125b8e4f32db2824aae22269814292c89a0eaf40679671b21f67e80f52c`).
The ARM64 module and host checks passed. The no-argument load still
reads only. The `observe=1` load now also requires bark masked and the
existing rising-edge configuration. It requests the device-tree
`wdog-bark` IRQ and verifies the PMIC enable bit before changing
watchdog control. The handler only increments a count.

This revision adds IRQ-controller side effects to the previous
watchdog transaction. Linux can program the bark trigger, clear its
pending latch, unmask the bark line, acknowledge events and mask the
line on free. The PMIC arbiter's peripheral access gate can remain
enabled until reboot. The diagnostic verifies that bark is masked
after cleanup and reads back restored watchdog control. Charge enable
and charging limits are never written. The host checks exercise an
IRQ-only event, failed unmask, failed cleanup, read-only mode and the
earlier timeout and restore cases. IRQ routing itself remains untested
on the phone.

With separate approval, follow the prior USB/Wi-Fi procedure on the
RAM boot and perform one reconnect after the observer reports ready.
Alexander replied "ok, I approve" for the routed test on 2026-12-14.
Capture the IRQ count and the live and latched bits. A positive IRQ
count would establish bark delivery. Even that would leave actual
charge cutoff unverified. Return to river29 after the postflight.

**Routed result, 2026-12-14.** Alexander confirmed the cable cycle.
The PMIC reported USB absent at 108.681 seconds and present at 111.757
seconds of uptime. The enable byte read `02` during observation, and
Linux listed the edge IRQ with zero interrupts. The run timed out at
220.420 seconds with no bark. This left 108.663 seconds after reconnect,
short of the 128 seconds implied by the downstream bark encoding for
`8f`. The diagnostic restored control `00` and masked the bark IRQ.
Postflight reads verified the IRQ enable byte, watchdog control and
charge enable all returned to or stayed at `00`.
Desktop traces are in `build/river-charger/watchdog-v3-*.txt`.
Base the next observation window on the PMIC reconnect timestamp so
the cable timing cannot shorten the post-reconnect observation.

The revised module is built at
`build/river-charger/watchdog-module-v4/river_pmi632_watchdog.ko`
(SHA-256 `ab531f9e18a5d7ec77d1523bc12d03d5069026811622f94286da53eefe5b1d70`).
It waits up to 120 seconds for the first cable cycle and starts a
150-second window when the PMIC reports USB present again. Additional
reconnects cannot extend the deadline. The host test confirms that a
reconnect just before the first deadline still gets 150 seconds.
Use the same RAM image and register scope. The longer observation
requires fresh approval before repeating the hardware test.

**Longer-window attempt, 2026-12-15.** Alexander replied "i approve".
The read-only preflight passed. The observer reported no USB disconnect
or reconnect during its first 120 seconds, so the 150-second
post-reconnect observation did not start. Watchdog control restored to
`00`, the bark IRQ was masked again and charge enable stayed clear.
This attempt adds no evidence about bark after a reconnect.
Desktop traces are in `build/river-charger/watchdog-v4-*.txt`.

**Longer-window retry, 2026-12-15.** Alexander requested the same test
again and completed the cable cycle. The PMIC saw USB return at 65.246
seconds of uptime. The Linux handler counted one bark at 194.618
seconds, 129.372 seconds after reconnect. Live and latched polling
both read zero at that sample. The diagnostic restored control `00`
and masked the bark IRQ. Postflight verified charge enable `00`,
watchdog control `00` and IRQ enable `00`. This establishes timer
startup and bark delivery with charge enable clear. Hardware bite
and current cutoff remain unverified. Desktop traces are in
`build/river-charger/watchdog-v4-retry-*.txt`.

Supervised charging pulses, 2026-12-15 (manual stop, timeout stop, trace calibration): [record](approvals/river29-charging-pulses.md).

### Charge-command readback and hardware cutoff preparation

The next module verifies the charge command immediately after enabling
and before refreshing an active session. The periodic guard uses the
same check. An unreadable command or a mismatch latches a stop. The
host test covers the PMIC clearing the command before a confirmation
and an enable write that returns success without taking effect. The
ARM64 module rebuilt successfully. Its SHA-256 is
`4b08b023bdfdf8c7a3b308b3ef1e372f328937fab568d80bd69d743964dacf15`.
The new module has not run on the phone.

The current trial driver deliberately keeps the hardware timer off
and stops on a bark event. Using that handler in a cutoff experiment
would make a software stop look like a hardware cutoff. Prepare a
separate supervised mode with an instrumented, count-only bark handler,
separate timestamps for the PMIC status and battery current, and a
bounded software stop that reports whenever it acts. First verify the
proposed watchdog timing with charge enable clear. Preserve the
qualified voltage and current limits. Require an observed drop in
battery current before any software disable write to claim a hardware
cutoff. If the software stop acts first, the result is inconclusive.
Neither a bark nor charge-command readback alone proves zero current.

The host regression also checks that an unexpected already-enabled
charge command blocks a new session and that periodic work latches a
cutoff without waiting for a confirmation. Both cases passed.

For the cutoff test, trace successful PMIC writes to charge command
`0x1042` using the kernel's existing `regmap:regmap_reg_write` event.
Enable the event in a dedicated trace instance and filter for the
register and River's PMIC map name, verified from the event output.
Use a common boot-time clock for the IRQ, the trace and the voltage and
current samples. The register event records successful writes only, so
retain separate driver stop logs and fail the comparison if the trace
overruns or any stop attempt preceded the measured current drop.
Calibrate tracing on a manual-stop pulse before relying on it for
the watchdog experiment. The build has event tracing enabled.

The [trace check](../../scripts/river-charger-trace-check.sh) passed on
river29 with the charger module absent. The isolated trace instance
accepted read and write filters for PMIC map `0-02` and register
`0x1042`. It captured a zero-value read between boot-time markers and
reported no matching write. The later manual pulse
[calibrated write capture](approvals/river29-charging-pulses.md).

The river2 plan is historical. An armed charging trial requires separate
approval under the local operating notes.

## Scope decisions (2026-12-17)

- Plasma Mobile evaluation dropped; Phosh stays. Reached: simulated package
  transaction, staged package root, nested smoke test under Phosh with
  software rendering; no native session.
- Mobian paused. Reached: a Debian trixie arm64 root on the TF card boots
  natively under the touch-gauge test kernel and returns to river29;
  firmware subset staged. No login, no Mobian interface.
- Fingerprint reader: last milestone, desk research on the TrustZone route
  only ([feature roadmap](../../docs/feature-roadmap.md)).

## Later — proposed first Linux contribution

Keep the [Madera suspend fix](../../patches/madera/README.md) separate from FM.
X03 warned about an unbalanced interrupt enable. X04 passed two RTC wake
cycles on USB power. Codec interrupt delivery after resume remains unproven.

- [x] Reproduce the redundant pair in the host test and verify all three
  patched cases. On December 14 the [Linux master driver](https://github.com/torvalds/linux/blob/master/drivers/irqchip/irq-madera.c)
  matched the X03 and v7.1.3-r0 driver (Git blob `b32982c11515`).
- [ ] Check pending irqchip and Madera patches for the same fix. If one
  exists, test that version first. Otherwise pin the target kernel commit,
  review IRQ core ordering and marker lifetime, build with and without
  PM sleep, and run checkpatch on the isolated change.
- [ ] Prepare a RAM-boot experiment record. Keep river29 as default.
  Identify a repeatable codec event while awake and record its interrupt
  count. Repeat after several RTC wakes with FM unloaded. Compare matched
  builds with and without the fix. Stop on a warning or lost event.
  Record codec-triggered wake separately only if directly observed.
- [ ] Collect sanitized logs, build IDs, configuration and test results.
  If the mechanism is still uncertain, start with a bug report. Otherwise
  check the maintainer list and [submission guidance](../../docs/upstream/kernel.md)
  with Alexander before he authors and signs off on a single patch.

## FM follow-up

Repeat the [X06 metadata test](logs/2026-12-14-riverX06-rds-text.txt)
with the updated client under the standing authorization. On 97.7 MHz over 60 seconds,
check for text updates, zero new FIFO overruns (previously 593), zero
transport drops and a clean close with zero users.

The [X04 sleep checks](logs/2026-12-13-riverX04-suspend.txt) passed with and without the FM module loaded. [Reply recovery passed](logs/2026-12-13-riverX03-desk.txt) with corrected fault control. Codec IRQ delivery still needs a known interrupt source. Wait for Alexander to confirm he is ready before playing any speaker sample. The [X04 disconnect test](logs/2026-12-13-riverX04-unbind.txt) released the reader, but re-enable timed out. [X05 passed](logs/2026-12-13-riverX05-unbind.txt) unbind and rebind with a bounded disable wait and a blocked read on 87.5 MHz. The firmware delivered RDS groups, but all their blocks were flagged as erroneous. 97.7 MHz confirmed by ear on the speaker. Prefer it for reception tests and skip 95.9 MHz.

The [WCNSS restart](logs/2026-12-13-riverX05-wcnss.txt) stopped in Wi-Fi teardown. River29 recovered. The [X06 retry](logs/2026-12-13-riverX06-wcnss.txt) passed with Wi-Fi down, including retune and compliance. Active Wi-Fi teardown recovery remains open. The [outdoor RDS capture](logs/2026-12-13-riverX05-outdoor-rds.txt) yielded 592 blocks, with 591 marked erroneous. The [long indoor traces](logs/2026-12-13-riverX05-long-rds.txt) confirm packed words against independent firmware text on two stations. The [X06 test](logs/2026-12-13-riverX06-rds.txt) validated the River decoder on both stations. Error and correction bits remain unverified.

## State of the phone

- Boots **river29** by default from `/boot` since 2026-12-12 (river26 second,
  Nura's own kernel third; way back in [approvals/river29-daily.md](approvals/river29-daily.md)).
- Audio profile installed: Headphones (default), Speaker, Earpiece, Bottom/Top/Back microphones; sound
  server PulseAudio. Fixes 1-3 present; fix 4 (touch module) is for Nura's kernel only.
- Overnight log analysed: river26 7 h stable on USB power, no errors, but it never suspended
  ([log](logs/2026-12-12-river26-sleep.txt)): suspend with the amp loaded is still untested.

## Done overnight (2026-12-12)

- Loudspeaker self-measured clean to full scale at the caps; Speaker added to the profile; volume
  and switching checked by the phone's own mics.
- river27: earpiece plays (clean to its -12 dB cap), compass reads (hard-iron offset from the
  magnets), vibration buzzes and stops on time (heard and felt by Alexander).
- Cameras: all three show real scenes (60 frames needed for auto-exposure).
- Light/proximity (river28) and the five board thermistors (river-therm) work.
- IMU axes confirmed against Motorola's registry and Android; Android ground-truth note written.

## Done at the desk (2026-12-18)

Details in the [device timeline](device.md#timeline) and the
[log](logs/2026-12-18-unplugged-and-handson.txt).

- Bluetooth audio to paired headphones works; the earpiece is clear at the ear (both rounds);
  all three microphones record speech; headphone sound returns at the same level after a
  replug.
- USB OTG through the hub works on both plug sides ([record](approvals/river29-otg-host.md)).
- The two-press Power wake was not reproduced on river29 (3 of 3 rounds).
- Touch works after a suspend (touch-gauge image); two unplugged runs ended without a guard trip.
- Proximity did not respond and Phosh did not rotate the screen: both need a fix first.

## Waiting for a yes (each one line)

1. **Vibration strength:** the driver ignores the stronger gain settings; next step copies
   Android's boost setting (a kernel and a buzz test, measured by the mics).
2. **Louder speaker (A7c, optional):** raise the 8.5 dB cap toward stock's 17.5 dB, stepped ([riverX11](approvals/riverX11.md)).

## Done at the desk: Sitting 6 (2026-12-18)

[Record](approvals/river29-desk2.md), [log](logs/2026-12-18-unplugged-and-handson.txt).

- A USB keyboard and a USB mouse work through the hub; volume keys work in Phosh; music moves
  between speaker and headphones; the microSD card can be taken out and put back.
- The Bluetooth keyboard is paired and kept; typing and its touchpad work; it reconnects by
  itself after an off/on.
- Ethernet through the hub works (retry the same day: gateway ping 5/5, 4 MB in 0.42 s); the
  first run's failure came from the round (its ping went to `0.0.0.1`). The "Hub Ethernet"
  profile is kept for daily use.

## Next desk sitting

- Charging step 1: the charger timer's second stage with charging off, about 8 minutes seated,
  one cable pull. Rehearsed; needs its own yes ([record](approvals/river29-watchdog-bite.md)).
- A long unplugged run of river29 as carried ([record](approvals/river29-long-unplugged-run.md)).
- RAM acceptance of the next daily kernel candidate riverX07, without hands, then five minutes
  for touch and speaker after a wake ([record](approvals/riverX07.md)).

## Later (after a fix, or in another place)

- Screen rotation in Phosh, once the cause is found ([worklist](worklist.md)).
- Proximity, once the chip's settings are read back ([worklist](worklist.md)).
- Compass heading test away from the lab's iron and magnets.
- Power delivery into the hub while the phone is host (research first).
- Suspend off USB on river29 with the amplifier loaded.
