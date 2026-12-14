# Moto G7 (river): feature roadmap to "most of a working phone"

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
| His time | Mostly unattended. **A standing yes per approved test kernel** replaces the yes per command, inside a written list |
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
   boots by default from `/boot/river29/`. river26 is the second entry and Nura's
   `7.1.3-msm8953` the third; their files are unchanged. Test kernels still boot from RAM.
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
   daily kernel river29; river26 and Nura's own kernel remain as the other boot entries).

## Step 0: the standing yes (approved by Alexander 2026-12-11, in force)

Today's rule ("a yes covers that one command only") makes unattended phone work impossible.
Change, in his local rules file (git-ignored) and mirrored in the worklist's safety notes:

- Per test kernel an **approval sheet** `devices/river/approvals/river<N>.md` is written:
  boot image SHA-256, what is new in it, the exact list of allowed actions, the stop
  conditions, the battery floor.
- Alexander approves the sheet once in chat; the approval (date, his words) is recorded in it.
- Inside the sheet these steps are allowed without asking again: copy that kernel's module folder
  (new folder only); boot it the hands-free way; load the modules the sheet names; run the
  captures and reads the sheet names (to `/tmp`, RAM); reboot to Nura's kernel; put the phone
  into Motorola's fastboot to charge and bring it back.
- Always outside any sheet (a fresh yes each time): anything touching charging registers or a
  charger driver, partitions, `/boot`, installed system files, the speaker above its written
  limits, the first load of anything the review marked "needs a person watching", and any
  step after an unexpected reset or a failed pass criterion (stop and report).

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
| A8 | UCM2 + PulseAudio | UCM profile under `devices/river/fixes/` with the ceilings | Phosh volume and output switching; 10 min without dropouts (in substance 2026-12-12: profile `fixes/ucm-drafts/mics-spk` installed with Headphones default, Speaker and Bottom/Top/Back mics; PulseAudio volume steps and Speaker/Headphones switching checked by the phone. Still open: earpiece in the profile, the Phosh check by hand, 10 min without dropouts) | 10 min |
| A7c | Louder loudspeaker (optional, later) | raise the kernel's analog cap from 8 (8.5 dB) toward stock's 18 dB, without protection firmware | stepped short bursts with Alexander listening, then real music; stop before any rattle or warmth; settle below that | session at the desk; risk: speaker heat and excursion with no protection model |
| A9 | Jack detection (later) | port Cirrus's `madera-jack` (about 2,500 lines) | 20 plug/unplug cycles | 10 min |

Out of scope for now: voice calls (needs new q6voice SLIMbus entries), speaker-protection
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

## Track C: GPS (this weekend)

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
- After D1 and D3, re-run the SLIMbus check: sensors and audio both involve the ADSP.

## Track E: Vibration

- E1: port the pending AW8695 list driver into `drivers/input/misc/` with an AW8691 (`0x91`)
  variant, cross-checked against Motorola's driver; no register-0 write; bounded play time.
- E2: node at `i2c_2` 0x5b, reset PMI632 GPIO 8, IRQ PM8953 GPIO 5; pass: ID and an input
  device with rumble. E3: `fftest` pulses (Alexander: 5 min, phone in hand). E4: feedbackd.
- **E1-E3 done 2026-12-12:** local aw8695 driver with an AW8691 variant; 300 ms and 1 s buzzes
  heard by the mics at 203 Hz and felt by Alexander (river27); loads at boot in river29. Open:
  E4 feedbackd (udev has no `FEEDBACKD_TYPE`), strength control (boost).

## Track F: the rest (fillers, after A-E)

Unattended: venus firmware name and a decode test; board thermistors; backlight control; the
panel's `SET_DISPLAY_OFF -110`. Five minutes of hands each: notification LED (is there one?),
OTG, Bluetooth pairing, the two-press wake. Larger: wake on call/SMS, Bluetooth audio,
voice calls, light/proximity sensor (new driver), deep sleep (weeks, may fail). Parked: charger.

Done 2026-12-12: board thermistors (msm, chg, pa, xo, quiet zones; river-therm, in river29);
light/proximity TMD3702 via a local polled driver (river28, in river29; proximity not yet in
iio-sensor-proxy, lux conversion open). Closed: notification LED (none on this phone). Still
open: venus, backlight control, `SET_DISPLAY_OFF -110`, OTG, Bluetooth pairing, the two-press
wake, wake on call/SMS, Bluetooth audio, voice calls, deep sleep; charger parked.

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
  (`7.1.3-river29-g8437cb0261ec`), with river26 second and Nura's kernel third.

## Track H: housekeeping (notes refreshed 2026-12-10)

Still open, Alexander's own: the Nura v26.12 test report by 2026-12-13 and the Tested-by for
Luca's series. The original plan:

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

- Rotation in Phosh (D5).
- Camera app, autofocus and 12 MP capture remain open. Timed flash strobe passed on river29. [Strobe results](../devices/river/logs/2026-12-12-river29-strobe.txt)
- Earpiece in the audio profile; jack detection (A9); suspend with the amp loaded (A5).
- Feedbackd (E4); proximity in iio-sensor-proxy; compass calibration.
- GPS outdoors (C2, needs the SIM back).
- Charger (parked).

## Decisions still open (asked when they come up)

Settled: 1 (line-in cable in use since 2026-12-11), 2 (capped speaker without protection
firmware in the installed profile since 2026-12-12), 4 (G3: extlinux boot entry, chosen
2026-12-11). Still open: 3 (email to Cirrus), 5 (when to revisit the charger).

3. Email Cirrus (his own words) about Madera SLIMbus and jack code before anything is posted?
5. When to revisit the charger (speaker, camera and GPS tests are battery-limited without it).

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
  A7c (louder than the 8.5 dB cap, toward stock's 18 dB) added as an optional later step.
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
