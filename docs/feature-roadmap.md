# Moto G7 (river): feature roadmap to "most of a working phone"

## Scope decisions, 2026-12-17

- **Plasma Mobile evaluation dropped.** Phosh stays the shell. Reached: a
  simulated package transaction, a staged package root and a nested smoke
  test under Phosh with software rendering. No native Plasma session ran.
- **Mobian paused** (resumed on 2026-12-24, below). Reached: a Debian trixie arm64 root on the TF card
  boots natively under the touch-gauge test kernel and returns to river29
  by itself; a firmware subset is staged. No login is configured and there
  is no Mobian interface.
- **Fingerprint reader** added as the last milestone, desk research only.

## Priority update, 2026-12-21

The first release should charge automatically from a PC USB port during
normal Phosh use, including screen blanking. Keep Linux awake during
charging, inhibit charging before system sleep and recheck inputs on
wake. Treat 80% stop and 75% resume as provisional targets. Use
independent voltage, temperature, current and timeout limits, and
keep fault stops latched. A gauge percentage alone cannot authorize
charging. Verify source type, stable input, real battery current,
hardware cutoff, thermal protection, termination and replug behavior
before enabling an installed charger. Keep wall charging and fast
charging outside the first release. Decide the 80 % stop and the 75 %
resume by estimated rest voltage (about 4.13 V and 4.08 V on the ATL
table at 25 C); the gauge percentage is shown, not trusted.

Approvals from 2026-12-21: no separate yes per run and no daily cap for
the supervised charging runs of the approved plan; charging under Linux
still only with Alexander at the phone and the cable in reach until a
hardware cutoff or the reset fallback is proven.

The order changed on 2026-12-21 after a fact-check of both cutoff tries:
short input dropouts appear also with charging off, so a read-only
dropout test comes before the third pulse.

Since 2026-12-23 the chip's cutoff is proven with the test module, not
yet with the charger driver's own timer setting or a hung kernel.
Supervision stays until that is shown or the reset fallback is proven.
Changed on 2026-12-24: Alexander allowed [charging without him at the
phone](../devices/river/approvals/README.md#changed-on-2026-12-24-charging-without-somebody-at-the-phone)
within the limits of that decision.

### Mobian, 2026-12-24

Resumed, in parallel with the remaining hardware work: a Mobian root on
the microSD card with river's own kernel, booted from RAM. The installed
system stays as it is. [Automatic charging](../devices/river/approvals/mobian-charging.md#outcome)
works there since 2026-12-24. The move is decided once charging, battery
display, sound, plug detection, vibration, sensors, rotation and cameras
work on both. SIM features follow later.

### Priority update, 2026-12-14 (history)

Daily use comes first. Resume PMI632 development, measure power use and
finish phone functions. Explore Plasma Mobile on Nura before deciding
whether to port Mobian. Keep the [contribution plan](upstream/kernel.md#1c-madera-suspend-fix-status)
for later. The December 10 track order below is historical.

### Milestone tracker (2026-12-23)

| Priority | Milestone | Current evidence and exit criteria |
| --- | --- | --- |
| 0 | Autonomous workflow | Standing authorization is in effect |
| 1 | Native charging | Both software stops (manual and 20 s timeout) passed on 2026-12-15; [step 1](../devices/river/approvals/river29-watchdog-bite.md) with charging off on 2026-12-20. The [hardware cutoff](../devices/river/approvals/river29-watchdog-cutoff.md#runs-of-2026-12-23) passed twice on 2026-12-23, then the [first long charge](../devices/river/approvals/riverX13.md#outcome-of-run-3-2026-12-23), 58 min at about 292 mA. The same day charging was off after a [crash and a restart](../devices/river/approvals/river29-charge-reset.md#outcome-of-2026-12-23), and the driver's [cable, voltage and temperature stops](../devices/river/approvals/river29-charge-stops.md#outcome-of-2026-12-23) passed. On 2026-12-24 the controller did a [whole automatic charge](../devices/river/approvals/riverX13-controller-charge.md#the-second-automatic-charge-passed) from RAM: started, stopped at about 75 % and stayed off by itself; charging also stayed off after a restart with the cable left in. [Unplug and replug while charging](../devices/river/approvals/riverX13-replug.md) passed the same day, and so did an [automatic charge on riverX15](../devices/river/approvals/riverX15-controller-charge.md), the kernel that also has the other hardware fixes and shows "Charging". riverX15 is [installed as the daily kernel](../devices/river/approvals/riverX15-daily.md#outcome) since the same day, and [automatic charging is installed on it](../devices/river/approvals/riverX15-charging.md#outcome): a restart and an emergency restart during a charge passed. The checks by hand passed on 2026-12-26, and riverX18 [charges to about 92 %](../devices/river/approvals/riverX18-92.md#outcome-2026-12-28) since 2026-12-28. Next: many ordinary charges, wall chargers. |
| 2 | Battery management | Current tracking is installed since [riverX12](../devices/river/approvals/riverX12-daily.md). The [low-battery guard](../devices/river/approvals/river-lowbatt.md) is installed since 2026-12-24, with silent notices since 2026-12-28. Since 2026-12-30 it judges the battery better under load, and the [percentage follows the voltage](../devices/river/fixes/README.md#battery-percentage-that-follows-the-voltage-2026-12-30). Next: a whole discharge with both. |
| 3 | Power management | Timed sleeps and one-press wake passed. Standby read 84 mA and 51 mA on a test kernel; [river29 as carried](../devices/river/approvals/river29-long-unplugged-run.md) reads 30.4 mA, steady, over 8.45 hours; the voltage suggests about 48, so the gauge's scale needs a check |
| 4 | Plasma Mobile | **Dropped 2026-12-17; Phosh stays.** Reached: simulated package transaction, staged package root, nested smoke test under Phosh with software rendering; no native session |
| 5 | Hardware completion | Bluetooth, USB hub, keys and microSD checked 2026-12-18. Cause found for proximity ([riverX08](../devices/river/approvals/riverX08.md#outcome)), likely cause for rotation; a plug is detected on [riverX09](../devices/river/approvals/riverX09.md#outcome); short vibrations are stronger on [riverX10](../devices/river/approvals/riverX10.md#outcome). All four passed by hand on 2026-12-24 ([record](../devices/river/approvals/riverX14.md#outcome)); GPS and the Camera app work. Open: compass, camera quality, a headset's microphone and button |
| 6 | Mobian on the microSD card | **Resumed 2026-12-24**, in parallel. Reached by 2026-12-17: Debian trixie arm64 root on the TF card boots natively under the touch-gauge test kernel and returns to river29; firmware subset staged. Since 2026-12-24 [Mobian with Phosh](research/river-mobian-port.md#first-start-2026-12-24) runs from the card, its kernel started from RAM by the PC, and [charges by itself](../devices/river/approvals/mobian-charging.md#outcome) |
| 7 | Daily-driver candidate | [riverX18](../devices/river/approvals/riverX18-daily.md) is the default since 2026-12-26, [riverX15](../devices/river/approvals/riverX15-daily.md) the way back. Both charge by themselves from a PC port ([record](../devices/river/approvals/riverX18-charging.md#outcome)). Five cold starts passed on riverX12. Check warm restart reliability (a [rare hang](../devices/river/worklist.md#shutdown-hang) when restarting into fastboot is unexplained) and recovery to riverX15. |
| 8 | Upstream contributions | Collect validation and evidence for each submission |
| 9 | Voice calls | **Done on 2026-12-26:** real calls in and out on riverX18, sound both ways ([record](../devices/river/approvals/riverX18-outdoor.md)). WhatsApp calls work both ways since 2026-12-27 ([record](../devices/river/approvals/river-apps.md#whatsapp-calls-and-a-4-pole-headset-2026-12-27)). Next: a call that wakes the phone |
| 10 | Fingerprint reader | Investigate the TrustZone route (desk research only, no hardware access). The reader is an Egistec ET516 on TrustZone-owned SPI (GPIO 96-99); matching runs in a closed TrustZone app |

Continue independent work across milestones while a hardware test is waiting.
See the [experiment records](../devices/river/approvals/README.md) and the [next session](../devices/river/next-session.md).

### 1. Charging and battery reporting

[Baseline](../devices/river/logs/2026-12-10-charging-and-sleep.txt) and
[prototype review](guides/charger-first-test.md). USB can power the phone
while battery current stays near zero. Since 2026-12-28 riverX18 charges
by itself from a PC port to about 92 % ([record](../devices/river/approvals/riverX18-92.md#outcome-2026-12-28)); a wall charger gave up to 2 A in one session with a test driver ([record](../devices/river/approvals/riverX18-dell-fast.md#outcome-2026-12-31)). Until that is installed, Motorola fastboot remains the route for wall chargers.

- [x] Check integration offline. A trial Git merge of river-test29
  (8437cb0261ec) and river-charger3 (97ba6d713a47) found one conflict,
  in sdm632-motorola-river.dts. In temporary sources, keeping the river29
  clock and GPIO definitions and adding a separate disabled charger node
  compiled with dtc. The decoded tree showed the disabled node linked to
  the JG30 battery. No merged kernel was built or installed.
- [x] Reproduce this on a separate development branch: done 2026-12-14 with the driver inactive ([record](../devices/river/approvals/river29-watchdog-short.md#the-charger-disabled-image)). The kernels made from it passed the checks by hand: riverX15 on 2026-12-26 ([record](../devices/river/approvals/riverX15-charging.md#outcome)), riverX18 with real calls the same day ([record](../devices/river/approvals/riverX18-outdoor.md)).
- [x] Exercise the actual driver logic with mocked register access: the whole driver runs on a simulated charger in `tests/river-charger/hw-deadman/` ([record](research/river-charger-hardware-deadman.md)). A frozen sensor is noticed ([tests](../devices/river/approvals/riverX18-92.md#tests-on-the-pc)). On the phone the cable, voltage and temperature stops passed ([record](../devices/river/approvals/river29-charge-stops.md#outcome-of-2026-12-23)), and a kill, sleep, restart and emergency restart ([record](../devices/river/approvals/riverX18-charging.md#outcome)).
- [ ] Independent protection when Linux hangs: the chip's own cutoff is proven ([record](../devices/river/approvals/river29-watchdog-cutoff.md#runs-of-2026-12-23)), a kernel that really freezes during a charge is still untested. Done: heat limits and the end of a charge by the falling current ([record](../devices/river/approvals/riverX18-92.md#outcome-2026-12-28)).
- [x] After separate approval, establish a read-only baseline, then run a
  supervised, bounded trial. Compare battery current direction, voltage
  trend and temperature. Verify stop and restoration. A status icon alone
  cannot establish charging. Done 2026-12-15 with three pulses of up to
  about 20 seconds
  ([record](../devices/river/approvals/river29-charging-pulses.md)).
- [ ] From the same trial plan, still open: measure USB input (only its
  limit was read back). Charging was off after a crash and an emergency restart
  ([record](../devices/river/approvals/river29-charge-reset.md#outcome-of-2026-12-23)) and after a restart with the cable left in
  ([record](../devices/river/approvals/riverX13-controller-charge.md#the-second-automatic-charge-passed)).
- [ ] Repeated cycles. Passed: the end of a charge ([record](../devices/river/approvals/riverX18-92.md#outcome-2026-12-28)), [replug](../devices/river/approvals/riverX13-replug.md), restart and emergency restart ([record](../devices/river/approvals/riverX18-charging.md#outcome)), sleep and waking by the cable ([record](../devices/river/approvals/riverX15-charging.md#outcome)). Left: many ordinary charges; the percentage across a restart; Linux's readings compared with UPower and the screen; one whole discharge between two long rests with the low-battery switch-off watched.

### 2. Daily phone acceptance

Use the daily kernel riverX18 with Phosh as the control. Record kernel, shell, screen
brightness, radios, time asleep, battery current and failed services for
each comparison. Start with short attended runs.

1. Measure unplugged suspend with the amplifier loaded and check post-wake
   audio. Check codec interrupts separately from RTC wake.
2. Finish earpiece routing, jack detection and media microphone selection.
   Defer live call audio, proximity during calls and call wake to the last milestone.
3. Check outdoor GPS, rotation, camera capture and autofocus, Bluetooth
   audio, vibration feedback and recovery after a cold boot.
4. Track FM metadata overruns, RDS flags and Wi-Fi restart separately.

### 3. Compare shells, then distributions (closed 2026-12-17)

Plasma was dropped and Mobian paused on 2026-12-17 (see the scope
decisions above). The plan below is kept as history. To resume Mobian:
bring up WLAN and the modem on the native boot (both were offline), add
console access and a login, then a Mobian interface.


[KDE lists Nura and Mobian](https://plasma-mobile.org/get/). First check
the Nura v26.12 aarch64 package index and simulate the Plasma transaction
in a disposable root filesystem. Check session manager, audio service,
modem, keyboard and kernel dependencies. Keep the installed Phosh login
and river29 recovery path. Verify the initramfs can select a separate
root before considering a microSD trial. RAM boot alone does not isolate
writes to the installed root filesystem.

Compare Phosh and Plasma on the same kernel with charging experiments
disabled. Record idle memory, interface responsiveness, graphics acceleration,
unlock, keyboard, scaling, calls, SMS, audio routes, camera, rotation,
notifications and suspend drain. Switch only after testing recovery and
checking for regressions against Phosh.

The [Mobian Qualcomm weekly images](https://images.mobian.org/qcom/weekly/)
did not list River or MSM8953 on December 14. Treat this as a
[port](https://blog.mobian.org/posts/2023/03/07/porting-to-new-devices/).
Start with a separate Debian arm64 root filesystem, River kernel, DTB,
matching modules and a compatible initramfs. Inventory firmware loading,
modem services, UCM profiles, graphics and touch. Prove boot, storage,
console access and return to Nura before adding a shell. Compare the same
shell on both distributions. No other Qualcomm board image is a River target.

## Radio progress

[FM tools and routing](guides/fm-radio.md) now use Linux V4L2. The receiver passed 48/48 compliance checks on River. X06 verified packed RDS on two stations and recovery after restarting WCNSS with Wi-Fi down. Raw RDS integrity flags and recovery with active Wi-Fi remain open. [RDS results](../devices/river/logs/2026-12-13-riverX06-rds.txt) · [Restart results](../devices/river/logs/2026-12-13-riverX06-wcnss.txt)

## Context

After 2026-12-10 the G7 runs Nura v26.12 with Wi-Fi, LTE data, SMS, calls without sound and
touch. That day also proved the working method: test kernels built on the desktop boot from
RAM with no key presses, one new thing per kernel, each change reviewed before it reaches the
phone. Still missing for a usable phone: sound, cameras, GPS (untested), screen rotation,
vibration, charging under Linux, and smaller items.

Alexander's decisions for this roadmap (2026-12-10):

| Topic | Decision |
| --- | --- |
| Priority | Audio (headphones, speaker, microphones; **not calls**), then cameras (front and both rear), then GPS, then rotation, then vibration, then the rest |
| Charging | Stays in Motorola's fastboot for now; the local charger driver stays parked |
| Upstream | Working phone first, upstream later. Everything is local test code; he picks later what to send and writes what must be his |
| His time | Mostly unattended. Follow the standing River authorization |
| Camera code | Fetch only the camera commits of draft PR #239 and the list series, as local test code with authors kept; never that PR's charger code |
| GPS | Outdoor session this weekend (12-13 December), SIM back in the phone |

Facts the plan rests on (checked 2026-12-10): `spi_7` works from Linux; the SLIMbus controller
talks to the ADSP and the CS47L35 codec answers at address `0x8a`; the camera platform (CAMSS,
CCI) is in the kernel and only switched off for river, but all three sensor drivers are
missing from the tree; the rotation sensor's driver exists but its bus pins are partly
guessed; GPS needs no kernel work; the vibration chip is the AW8691 (ID `0x91`), which no
driver accepts yet; the phone does not charge while Linux runs (about 2400 mAh usable: 8-10 h
active, 48 h idle awake, 80 h asleep).

## Principles

1. One new thing per test kernel, booted from RAM. Daily-kernel decision taken 2026-12-11
   (G3, option 2: extlinux boot entry). Since 2026-12-12 river29 (`7.1.3-river29-g8437cb0261ec`)
   booted by default from `/boot/river29/`. Since 2026-12-26 riverX18 does, with riverX15 second and
   Nura's `7.1.3-msm8953` third. Test kernels still boot from RAM.
2. Review before phone: every branch gets an adversarial review and a clean build first. A new
   driver is blacklisted at boot and loaded by name.
3. Whatever a file can prove is verified from the file (IDs, logs, captured frames, recorded WAV levels,
   sensor values, NMEA). Alexander only listens, looks, rotates, feels, or goes outdoors.
4. Battery budget: no unattended block plans more than 4 h of active load; every block ends
   with the phone charging in Motorola's fastboot or asleep; stop any test below 3.6 V.
5. Hard limits stay: GPIO 0-3 and 96-99 never; no gpio/pinctrl debugfs dumps; no I2C scans;
   never write AW8691 register 0x00; `pmi632_vib` off; never PR #239's charger code; never a
   voltage change on `pm8953_s4`; never the generic msm8953 sound card (its pins collide with
   river's codec); speaker only inside written limits.
6. Local first: commits are `LOCAL TEST ONLY`, Alexander sole author, binaries out of git with
   sums tracked. Nothing is drafted for Nura, msm8953-mainline or libcamera.
7. Every milestone names its failure sign and its way back (a normal reboot returns to the
   daily kernel riverX18; riverX15 and Nura's own kernel remain as the other boot entries).

## Step 0 — Standing River authorization

Follow the [River development policy](../devices/river/approvals/README.md).
Run routine development, reversible hardware checks and recovery independently.
Use one authorization per supervised charging experiment and record the runs.
Request physical help only for steps that need it.

## Track A: Audio (first priority; plan merged from three drafts after two reviews)

Full plan text: [audio plan](guides/audio-plan.md) (the merged result of the drafts and
reviews). Shape: one RAM-boot kernel, **river9**, built on
branch `river-test6`; every new driver a blacklisted module loaded one at a time; the codec
held awake right after its driver loads; `DCVDD`/`SPKVDD` on a placeholder regulator.

| # | Milestone | Desktop work | Phone test and pass | Needs Alexander |
| --- | --- | --- | --- | --- |
| A0 | Desk prep | Branch `river-test9`. Config: `MFD_MADERA`, `MFD_MADERA_SPI`, `MFD_CS47L35`, the codec via the new card's Kconfig. Backport NGD `disable_stream` (master `099460e42aa8`, about 90 lines). New: Madera SLIMbus stream glue `sound/soc/codecs/madera-slimbus.c` (350-500 lines; models `wcd9335.c`/`wcd934x.c`, port/channel numbers from Motorola's `madera-slimbus.c`), hooks in `cs47l35.c`, machine driver from `sound/soc/qcom/apq8096.c` plus Motorola's FLL/SYSCLK setup (about 200 lines), dts nodes (codec on `spi_7`: reset GPIO 68, IRQ 46 with pull-up; own sound-card node). Desktop WAV-check script. Review | Build clean; dtb checked; review "safe to try" | Approve the river9 sheet |
| A1 | Codec over SPI | none | `modprobe madera_spi` before NGD and ADSP: "CS47L35 silicon revision N", IRQ 46 count flat | no (sheet) |
| A2 | Sound card + tone generator | none | Card in `aplay -l`; tone into the headphone output at -64 dB total, **measured on the PC's line-in first** | 5 min: plug the cable into the PC |
| A3 | **First sound**: playback over SLIMbus | 1-2 fix rounds likely | Sine at -20 dBFS: line-in first, then earbuds; second play works; no slim/AFE errors | 10 min listening |
| A4 | Earpiece | route, volume ceiling (raw 104) | 2 s quiet bursts | 5 min |
| A5 | Survive normal use | boot-order fix (`softdep` or pd-mapper entry), codec reset/re-enumeration handling, NGD power-reference leak | Normal boot, 20 play/stop cycles, suspend/resume, 10 min playback | no |
| A6 | Microphones | routes for IN1L, IN2L, IN2R, headset IN1BR | `arecord` per mic; desktop script checks levels | 5 min: tap or speak near each mic |
| A7 | Loudspeaker (CS35L41) | `SND_SOC_CS35L41_I2C`, node at `i2c_2` 0x40 (reset 94, IRQ 63), codec-to-amp link, amp DSP bypassed, written gain ceiling, 400 Hz high-pass | 7a probe only (unattended); 7b 2 s bursts at the limits | 15 min at the desk; **decision: capped speaker without protection firmware** |
| A8 | UCM2 + PulseAudio | UCM profile under `devices/river/fixes/` with the ceilings | Phosh volume and output switching; 10 min without dropouts (in substance 2026-12-12: profile `fixes/ucm-drafts/mics-spk` installed with Headphones default, Speaker and Bottom/Top/Back mics; PulseAudio volume steps and Speaker/Headphones switching checked by the phone. The earpiece is in the profile since 2026-12-12; still open: its listening check, the Phosh check by hand, 10 min without dropouts) | 10 min |
| A7c | Louder loudspeaker (optional, later) | raise the kernel's analog cap from 8 (8.5 dB) toward stock's 17.5 dB (gain 17 in this phone's stock mixer file), without protection firmware | stepped short bursts with Alexander listening, then real music; stop before any rattle or warmth; settle below that | session at the desk; risk: speaker heat and excursion with no protection model |
| A9 | Jack detection (plug in and out works since riverX14; the headset's microphone and button are open) | port Cirrus's `madera-jack` (about 2,500 lines) | 20 plug/unplug cycles | 10 min |

Voice calls have sound since riverX18 (2026-12-26). Out of scope for now: speaker-protection
firmware. Effort: A0-A3 about a week of desktop work plus one session; through A8 4-6 weeks;
**A3 is the roadmap's highest technical risk**. If it stalls past three weeks, audio pauses at
A2 and Tracks B-E continue.

## Track B: Cameras

Order: platform, front, depth, main, autofocus, flash, app. Front first: its wiring is fully
documented and it matters most day to day; the depth camera reuses the front's supply rail;
the main camera has the best driver (posted to the lists, 720p only) but wiring nobody has
written and an inferred address.

| # | Milestone | Desktop work | Phone test and pass |
| --- | --- | --- | --- |
| B0 | Sources | Fetch the four PR #239 camera commits (`4f8f847cb5c6` river camera dts for reference, `b02a266ffad9` S5K4H7, `34f57e7c8127` S5K5E9, `b4f0fceaa9c9` config) and the tissot v5 (OV12A10) and LC898217XC v5 series into `src/patches/`; port the drivers to `drivers/media/i2c/`; hard review (they are work in progress) | Builds with `W=1` |
| B1 | CAMSS + CCI, no sensors | `&camss` (`vdda` = `pm8953_s3`) and `&cci` in the river dts; no config change | Two CCI adapters; `media-ctl -p` shows the pipeline; display and suspend unaffected |
| B2 | Front S5K4H7 | Node at `cci_i2c0` 0x10, CSIPHY2, 4 lanes, MCLK1, reset GPIO 132, GPIO 50 supply switch | Module by name: chip ID in dmesg; then a raw frame with `v4l2-ctl` and `cam -c1 -C1 -F`; the frame is checked on the PC |
| B3 | Depth S5K5E9 | Node at `cci_i2c1` 0x2d, CSIPHY0, 2 lanes, reset GPIO 129 | Chip ID; one frame; front still works |
| B4 | Main OV12A10 | Tissot v5 driver; node at 0x36, CSIPHY1, MCLK0, reset GPIO 40, supply switches GPIO 47/35 | ID `0x1241`; on a mismatch stop (unit may carry an S5K3L6); 720p frame |
| B5 | Autofocus + EEPROM (may fail) | LC898217XC driver with a local compatible at 0x72; `lens-focus`; at24 node | Sharpness changes between two frames of a printed page **No desk help needed** (decided 2026-12-12): runs unattended, frames judged on the PC; daylight and the phone propped up are the only needs. |
| B6 | Flash strobe | sysfs strobe first; then `V4L2_FLASH_LED_CLASS=m`, `flash-leds` on the main sensor | Strobe stops at its timeout, no fault; only above 3.8 V battery **No desk help needed** (decided 2026-12-12): runs unattended, frames judged on the PC; daylight and the phone propped up are the only needs. |
| B7 | Camera app | Userspace: libcamera software ISP, a preview app | Three cameras listed; preview and photo in Phosh, upright **No desk help needed** (decided 2026-12-12): runs unattended, frames judged on the PC; daylight and the phone propped up are the only needs. |

Needs Alexander: none at the desk (decided 2026-12-12); B5-B7 run unattended and frames are
judged on the PC. The only needs are daylight and the phone propped up. Expected to stay open: 12 MP stills, colour quality (tuning is weeks and cannot be
AI-assisted for libcamera), possibly autofocus. Effort: B0-B2 about a week; all of B 3-5 weeks.

## Track C: GPS

Done on 2026-12-26 on riverX18, outdoors with a SIM: a position after 121 and 211 s, 18 and 25 s at a second start
([record](../devices/river/approvals/riverX18-outdoor.md#outcome)). Open: a test under open sky.

- C1, unattended, read-only: `mmcli --location-status`, ModemManager version, memshare lines.
- C2, outdoors, 40 min, Alexander + unlocked SIM + open sky, battery above 60 %: enable NMEA,
  poll up to 15 min; fallbacks: engine-lock command, then XTRA assistance. Pass: a fix within
  50 m of a known point, time to first fix recorded. May fail on assistance data.
- C3: make the working setting persistent locally.

## Track D: Rotation (accelerometer) and the sensor buses

Bit-banged buses first; the ADSP route (SMGR, 3,300 lines that rework QRTR under the working
modem) only as a fallback.

- D0, desktop: pin table with a confidence per pin from Motorola's device tree and sensor
  configuration, the Android sensor log (`devices/river/logs/2026-12-09-android-sensors.txt`)
  for axis signs, and a copy of the `persist` backup. The planned pinmux read was dropped
  2026-12-10 (struck in `docs/roadmap.md`); D2 answers the ownership question instead.
- D1: magnetometer MMC5603 over `i2c-gpio` on GPIO 14/15 (pattern proven on eight sibling
  phones; `MMC5633=m`). Also the canary that taking sensor pins is harmless here. Only address
  0x30; never 0x1A; no scan.
  **D1 done 2026-12-12:** MMC5603 reads over i2c-gpio (river27) and is in the daily kernel
  river29. Still open: compass calibration (hard-iron offset).
- D2: pin-claim test: a kernel that only claims GPIO 20-23 as inputs. Pass: no reset.
- D3 (may fail): LSM6DSM over `spi-gpio` (`SPI_GPIO=m`), 1 MHz, 2 mA drive, no interrupt,
  loaded by name. Pass: WHO_AM_I `0x6a` and about 9.8 m/s² on one axis. Garbage means stop
  and re-examine on the desk, never permute pins on the phone.
- D4: interrupt GPIO 42 and the mount matrix. D5: `iio-sensor-proxy`; Phosh rotates
  (Alexander: 10 min turning the phone).
  **D5, 2026-12-18:** the accelerometer and iio-sensor-proxy followed the quarter turns, but
  Phosh never rotated the screen; likely cause: it ignores the sensor while its lock screen is up ([log](../devices/river/logs/2026-12-18-unplugged-and-handson.txt)).
  **2026-12-24:** unlocked and with the rotation lock off, the screen follows every quarter turn ([record](../devices/river/approvals/riverX14.md#outcome)).
- After D1 and D3, re-run the SLIMbus check: sensors and audio both involve the ADSP.

## Track E: Vibration

- E1: port the pending AW8695 list driver into `drivers/input/misc/` with an AW8691 (`0x91`)
  variant, cross-checked against Motorola's driver; no register-0 write; bounded play time.
- E2: node at `i2c_2` 0x5b, reset PMI632 GPIO 8, IRQ PM8953 GPIO 5; pass: ID and an input
  device with rumble. E3: `fftest` pulses (Alexander: 5 min, phone in hand). E4: feedbackd.
- **E1-E3 done 2026-12-12:** local aw8695 driver with an AW8691 variant; 300 ms and 1 s buzzes
  heard by the mics at 203 Hz and felt by Alexander (river27); loads at boot in river29. E4: the udev rule for
  feedbackd is installed since 2026-12-12. The stronger start ([riverX10](../devices/river/approvals/riverX10.md#outcome)) is in the daily
  kernel since riverX15, and taps while typing are felt since 2026-12-26 ([record](../devices/river/approvals/riverX15-charging.md#outcome)).

## Track F: the rest (fillers, after A-E)

Unattended: venus firmware name and a decode test; board thermistors; backlight control; the
panel's `SET_DISPLAY_OFF -110`. Five minutes of hands each: notification LED (is there one?),
OTG, Bluetooth pairing, the two-press wake. Larger: wake on call/SMS, Bluetooth audio,
voice calls, light/proximity sensor (new driver), deep sleep (weeks, may fail).

Done 2026-12-12: board thermistors (msm, chg, pa, xo, quiet zones; river-therm, in river29);
light/proximity TMD3702 via a local polled driver (river28, in river29; proximity in
iio-sensor-proxy since 2026-12-12 with a provisional near level, lux conversion open). Closed: notification LED (none on this phone). Open at
that point: venus, backlight control, `SET_DISPLAY_OFF -110`, OTG, Bluetooth pairing, the two-press
wake, wake on call/SMS, Bluetooth audio, voice calls, deep sleep.

Done 2026-12-18 on river29 ([log](../devices/river/logs/2026-12-18-unplugged-and-handson.txt)): Bluetooth pairing and audio to headphones; USB OTG
through a bus-powered hub (flash drive, both plug sides;
[record](../devices/river/approvals/river29-otg-host.md)); the two-press wake was not
reproduced (3 of 3 rounds). Proximity did not respond to a cover or a hand. Still open after
that: venus, backlight control, `SET_DISPLAY_OFF -110`, OTG Ethernet, keyboard and power
delivery through the hub, proximity, wake on call/SMS, voice calls, deep sleep.
Since then done: OTG Ethernet and keyboard (2026-12-18), proximity (2026-12-24), voice calls with sound (2026-12-26).

Done in Sitting 6 the same day ([record](../devices/river/approvals/river29-desk2.md)): a USB
keyboard and mouse through the hub, a Bluetooth keyboard paired and kept (typing and touchpad),
the volume keys in Phosh, microSD hot remove and insert. Ethernet through the hub
works too (retry the same day: 4 MB in 0.42 s).

## Track G: one daily kernel

- G1: branch `river-daily` = `river-custom` + gauge second round + touch follower + haptics
  reset + torch; one RAM boot; 24 h soak.
  **Built 2026-12-10:** `7.1.3-river11-g68c946143d9f`, branch `river-daily` (7 commits on
  `river-custom`: touch follower x3, gauge follow-current x3, haptics reset), boot image
  `artifacts/river/river11/ramboot-…img` (`15810d9d…`) with `qcom_qg.follow_current=1` on the
  command line. Not booted yet.
- G2: each feature joins only after its own single-feature kernel passed.
- G3 (decision, later): how to boot it daily (second boot entry beside Nura's kernel, or an
  installable package once audio is in), only after a recovery drill.
- **Now:** G1 superseded: river11 was never booted as the daily kernel; the combined kernels
  river21b and then river26 took its place. G3 decided 2026-12-11 (an extlinux boot entry from
  `/boot`, after a recovery drill), installed 2026-12-12. Daily kernel since 2026-12-12 is river29
  (`7.1.3-river29-g8437cb0261ec`), with river26 second and Nura's kernel third; since 2026-12-26 riverX18, with riverX15 second.

## Track H: housekeeping (notes refreshed 2026-12-10)

Still open, Alexander's own: the Nura v26.12 test report (its testing period ended 2026-12-13) and
the Tested-by for Luca's series. The original plan:

Refresh the stale notes found by the survey: `devices/river/next-session.md` (rewrite),
`device.md` "What works" (touch, IMU, GPS rows; add Bluetooth, OTG, keys, haptics),
`docs/roadmap.md` (GPS, microSD, touch, haptics, camera rows, the pinmux step), worklist notes
superseded by the 2026-12-10 logs (pclk0, USB wake, spi_7, haptics, RPM stats address).
Alexander's own: the Nura v26.12 test report by 2026-12-13 and the Tested-by for Luca's
series (facts are in `docs/upstream/wiki-and-testing.md` and `docs/upstream/kernel.md`).

## Sequence

The 2026-12-10 block plan is superseded: the work ran as river9 to river29, an Android
ground-truth trip on 2026-12-11/12, and the daily kernels river26 and then river29. Remaining
work:

- Camera: the app works with limits since 2026-12-24 ([first run](guides/river-camera-app.md#first-run-2026-12-24)); autofocus, 12 MP and quality in daylight remain open. Timed flash strobe passed on river29. [Strobe results](../devices/river/logs/2026-12-12-river29-strobe.txt)
- A headset's microphone and button ([record](../devices/river/approvals/river-apps.md#the-headsets-microphone-again-2026-12-30)); suspend with the amp loaded (A5). The earpiece was clear at the ear on 2026-12-18.
- Compass calibration (heading test away from the lab's iron).
- OTG: power delivery into the hub while the phone is host (storage, keyboard, mouse and Ethernet work since 2026-12-18).
- GPS under open sky (C2; take the SIM along, without one it is not tested).
- Charger development resumed on December 14.

## Decisions still open (asked when they come up)

Settled: 1 (line-in cable in use since 2026-12-11), 2 (capped speaker without protection
firmware in the installed profile since 2026-12-12), 4 (G3: extlinux boot entry, chosen
2026-12-11). Still open: 3 (email to Cirrus). Decision 5 resolved on December 14.

3. Email Cirrus (his own words) about Madera SLIMbus and jack code before anything is posted?

## Verification

- Per milestone: a log `devices/river/logs/<date>-river<N>-<topic>.txt` (through
  `scripts/redact.sh`) with kernel release, commands, pass/fail line, battery voltage at start
  and end; a worklist tick with the link; kernel, dtb, config, modules and boot image under
  `artifacts/river/river<N>/` with sums in `artifacts/SHA256SUMS`; review record in
  `docs/research/`; `next-session.md` rewritten; `scripts/check-private.sh` passes on every
  commit; `tests/run.sh` after any change to `flash.sh`/`lib.sh`.
- Existing tools reused: `scripts/river-ramboot-image.sh` (boot images),
  `scripts/river-apply-fixes.sh --check` (after every return to Nura's kernel), the hands-free
  route in `docs/guides/custom-kernel.md` section 5, the force-fastboot lk2nd in
  `artifacts/river/lk2nd-forcefastboot/`.
- Acceptance, in priority order: (1) music in headphones, quiet earpiece, capped speaker, a
  voice memo records, Phosh switches outputs; (2) front and main cameras take an upright photo
  in an app, depth camera captures, torch and flash work; (3) a GPS fix outdoors in a maps app;
  (4) the screen rotates; (5) vibration on notification and keyboard; (6) one kernel carries
  all of it plus gauge and touch, with a tested way back; (7) everything that worked on
  2026-12-10 still works (Wi-Fi, LTE, SMS, touch, sleep near 30 mA).

## Status log

- 2026-12-10, unattended block 0 done ([reports and reviews](research/river-block0-2026-12-10.md)):
  river9 (audio M0) built, session sheet corrected ([river9-session.md](guides/river9-session.md));
  camera driver sources on branch `river-camera-src` (S5K4H7, S5K5E9, OV12A10, LC898217XC build
  on 7.1.3); sensor pin table with confidences (D0); river10 with an AW8691 driver (E1); river11
  daily kernel (G1); GPS readiness read-only (C1); notes refreshed (H). Nothing new ran on the phone.
- 2026-12-11: river12 (camera platform B1: CAMSS and CCI, no sensors) built and reviewed, safe
  to try; camera tools found missing on the phone (decision 4 of the weekend list).
- 2026-12-11: river13 (front camera B2), river14 (magnetometer D1) and river15 (pin claim D2,
  with the TLMM hog fix `981aefd53b3c`) built and reviewed, all safe to try
  ([notes](research/river-block0b-2026-12-11.md)).
- 2026-12-11: **river9 on the phone: M1 passes, and audio crosses SLIMbus both ways** (tone capture
  and a bit-exact playback loopback, digital only). M2's analog tone and M3 wait for the line-in
  cable ([log](../devices/river/logs/2026-12-11-river9-audio.txt)).
- 2026-12-11: **first sound (A3/M3) passes**, measured on the PC line-in: playback from Linux over
  SLIMbus to the headphone output, +6.0 dB per step, no clipping up to the ceiling. One small
  stream-start click seen once; earbud check and earpiece still open.
- 2026-12-11: **B1-B3 pass on the phone**: camera platform up (river12); front S5K4H7 and depth
  S5K5E9 answer with their chip IDs (river13, river16). For frames, CAMSS needs every described
  camera bound at once ([log](../devices/river/logs/2026-12-11-camera-sheets.txt)).
- 2026-12-11: **D2 passes**: GPIO 20-23 can be claimed from Linux, no TrustZone fault, ADSP fine
  after 5 minutes ([log](../devices/river/logs/2026-12-11-river15-pin-claim.txt)). River18 (IMU) unblocked.
- 2026-12-11: fix round 2 built and reviewed ([notes](research/river-fix-round-2-2026-12-11.md)):
  river9b (the audio hang traced to `q6asm-dai` and fixed; a candidate fix for the start click),
  river17b (main camera: CAMSS graph and a driver deadlock fixed), river18 (IMU over spi-gpio).
  Approval sheets written; waiting for Alexander's yes.
- 2026-12-11: **river9b on the phone: the playback hang is fixed** (q6asm-dai fix; 4+2 files in
  one call and 20 separate starts, no -11). No click in 23 recorded starts at raw 96; stopped
  before the raw-48 click check by a too-short recording ([log](../devices/river/logs/2026-12-11-river9b-audio.txt)).
- 2026-12-11: **river9b passes** on the rerun: 20 starts at raw 96 and 10 at raw 48, all clean,
  no click above the line-in noise. A5's "20 play/stop cycles" is met for this kernel.
- 2026-12-11: **B4 partly**: river17b on the phone, the main camera OV12A10 is identified, binds and
  links; the first frame fails at stream start (CSIPHY1 timer clock stuck off)
  ([log](../devices/river/logs/2026-12-11-river17b-main-camera.txt)). Under investigation.
- 2026-12-11: **B4 passes at 720p: first camera frame** (river17c, the main camera, after the
  tissot PHY-timer clock fix) ([log](../devices/river/logs/2026-12-11-river17c-main-camera.txt)).
  The same fix covers CSIPHY0 and CSIPHY2, so the front and depth cameras should stream too.
- 2026-12-11: **D3 passes in substance**: river18 reads the LSM6DSM over spi-gpio (WHO_AM_I
  accepted, 1.007 g total, gyro offsets under 1 deg/s); the phone was tilted, so axis signs
  still need one flat read ([log](../devices/river/logs/2026-12-11-river18-imu.txt)).
- 2026-12-11: D4's mount matrix found from two reads Alexander set up (flat, upright): the IMU
  chip is turned 180 deg about Y, `mount-matrix = "-1","0","0", "0","1","0", "0","0","-1"`
  ([log](../devices/river/logs/2026-12-11-river18-imu.txt)).
- 2026-12-11: **B2 passes (front camera frame, 8 MP)**, B3 nearly (depth camera streams, its lens
  faced the desk); D5 half (river19b: iio-sensor-proxy sees the accelerometer; Phosh rotation
  needs Alexander) ([cameras](../devices/river/logs/2026-12-11-river20-front-depth.txt),
  [rotation](../devices/river/logs/2026-12-11-river19b-rotation.txt)).
- 2026-12-11: **river21b, the combined kernel, boots with audio, all three cameras and the IMU up by
  themselves** and the volume ceiling enforced in the kernel (A5's "normal boot" met). Function
  tests pending a rerun ([log](../devices/river/logs/2026-12-11-river21b-combined.txt)).
- 2026-12-11: **river21b passes**: on one kernel, with nothing loaded by hand, the headphone tests,
  main and front camera captures and the rotation sensor all pass; iio-sensor-proxy polls the
  sensor at boot (G1 met in substance; daily boot method still open).
- 2026-12-11: **A8 in substance and B7's base**: on river21b, sound plays through PulseAudio (river's sound server; found
  2026-12-12, first written here as PipeWire) with the UCM profile and the kernel cap (Phosh's maximum = raw 120); libcamera lists and runs all
  three cameras as the user, frames processed by the software ISP
  ([log](../devices/river/logs/2026-12-11-river21b-pipewire-libcamera.txt)).
- 2026-12-11: river22 (microphones: MICVDD, bias, input caps) and river23 (loudspeaker amplifier
  CS35L41 with kernel gain caps, no protection firmware) built and reviewed (code and safety, all
  "safe to try" or "with plan"); sheets river22, river23 (probe) and river23-2 (first sound,
  Alexander watching) written.
- 2026-12-11: A6: river22 powers and biases the mics as stock does, but they record no sound
  yet (wrong pins suspected; tap test next). A7a passes: river23 probes the CS35L41 (rev B0),
  boost set to Motorola's parts, caps in place ([mics](../devices/river/logs/2026-12-11-river22-mics.txt),
  [amp](../devices/river/logs/2026-12-11-river23-amp-probe.txt)).
- 2026-12-11: **A7b first step: the loudspeaker plays** (river23, clean at the written ceiling,
  bass filter measured); louder signals and a higher cap still to test
  ([log](../devices/river/logs/2026-12-11-river23-first-sound.txt)).
- 2026-12-12: A6 done: the mics work once the codec has its 32 kHz MCLK2 (river25, PM8953 GPIO6
  dtest3); river26 (everything that passed) is the daily kernel with the mic profile; holes
  mapped. A7b: clean up to -3 dBFS at the caps; Speaker device for the profile in review.
  A7c (louder than the 8.5 dB cap, toward stock's 17.5 dB) added as an optional later step.
- 2026-12-12: Speaker in the installed profile (`mics-spk`; PulseAudio volume and switching
  checked); loudspeaker clean to full scale at the caps, self-measured
  ([log](../devices/river/logs/2026-12-12-river26-spk-selftest.txt)).
- 2026-12-12: river27: the earpiece plays at its cap 104, the compass reads, the vibration
  buzzes ([log](../devices/river/logs/2026-12-12-river27.txt)). river28: TMD3702 light/proximity
  ([log](../devices/river/logs/2026-12-12-river28-light.txt)). river-therm: board thermistors
  ([log](../devices/river/logs/2026-12-12-river-therm-and-light.txt)).
- 2026-12-12: **river29 (river26 + earpiece cap, AW8691, MMC5603, TMD3702, thermistors) is the
  daily kernel** from `/boot`, with river26 and Nura kept
  ([log](../devices/river/logs/2026-12-12-river29.txt)).
- 2026-12-18: hands-on checks on river29 ([log](../devices/river/logs/2026-12-18-unplugged-and-handson.txt)): Bluetooth audio works; the earpiece is
  clear at the ear; all three mics record speech; USB OTG works through a bus-powered hub on
  both plug sides ([record](../devices/river/approvals/river29-otg-host.md)); the two-press
  wake was not reproduced (3 of 3 rounds). Proximity did not respond; Phosh did not rotate the
  screen; the compass test was inconclusive near the lab's iron and magnets.
- 2026-12-18: Sitting 6 ([record](../devices/river/approvals/river29-desk2.md)): USB keyboard
  and mouse through the hub, volume keys in Phosh, microSD hot remove and insert, and a
  Bluetooth keyboard paired and kept all work; Ethernet through the hub got a link and an address but no
  download at first; the retry the same day passed.
