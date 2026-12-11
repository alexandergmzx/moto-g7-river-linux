# River: ground truth from stock Android (harvest checklist and kit)

What to collect while river runs stock Android 10 (build QPUS30.52-16-2-13, rooted by a
Magisk-patched boot image started from RAM), why, and how. It belongs to Stage 2 of the plan
"ground truth from stock Android, and microphones that work" (decided 2026-12-11); this file
is its Stage 0.4. The kit is `scripts/android-harvest/`; its self-test is
`tests/android-harvest/run.sh`.

Nothing here has run on the phone yet. Every claim about stock Android below is either
cited (file:line in this repo) or marked *inferred*.

## Rules for the session

- **Read only.** The kit reads files and runs listing commands as root
  (`adb exec-out su -c …`). Its only writes on the phone are to its own tracefs instance
  (`<tracefs>/instances/harvest`: create, set events, filters and buffer size, clear,
  remove; in offline steps also lines written to the instance's `trace_marker` by a bounded
  loop that copies `/sys/class/power_supply/*/uevent`, `hv_trace_sampler`). That is a change
  on the phone's kernel state in RAM, not a file on storage, and is listed here so the
  session's approval covers it explicitly.
- **CQATest** (Motorola's factory app, steps m01-m04): open only the audio tests the steps
  name. Other items in its menus can write to the phone (MAC addresses, personalization,
  setup and calibration items; *inferred* from their names: `WiFiMac`, `BluetoothMac`,
  `Personalization`, `SetupWizard`, `TriCamCalibration` in its manifest), and `persist` must
  never be written.
- Every command goes through `hv_guard` in `scripts/android-harvest/common.sh` before it is
  sent (also in `--dry-run`). The test suite asserts the blocklist on the actual reads.
- The person's own actions in the sitting (photos, videos, recordings, settings toggles)
  are normal Android use. They write to `userdata`, which is erased when Nura is restored.
- Stop conditions: any unexpected reboot, a battery under 3.7 V or 30 %, the phone getting
  hot to the touch, or a readiness report that is not READY. After a stop the kit runs its
  cleanup (trace instance removed); nothing else needs undoing.

### Blocklist (never, in any block)

| Never | Why | Where it is enforced |
| --- | --- | --- |
| `/sys/kernel/debug/gpio`, `/d/gpio`, any pinctrl debugfs (`pinconf-pins`, `pinmux-pins`) | reads TrustZone-owned TLMM pins (worklist.md:26-27; plan, rule 6) | guard (also quoted or backslashed spellings); `check-reads.py` |
| Recursive reads of debugfs or a parent of it (`tar`, `find`, `grep -r`, `ls -R`, `du` on `/`, `/sys`, `/sys/kernel`, `/sys/kernel/debug`, `/d`) | would open gpio, pinctrl and every `registers` file | guard |
| `<debugfs>/spmi/*`, and the downstream regmap access files `regmap/*/data`, `address`, `count` | raw PMIC bus access; reads at whatever address was last set | guard |
| A full PMIC register sweep; whole-file reads of a PMIC regmap | unknown read side effects; only listed registers | list loader (max 256 per entry, no `full` for `pmic`), guard, `check-reads.py` |
| PMI632 QG `0x4809` (STATUS2) | probably clear-on-read; reading it can erase the good-OCV flag (river-open-questions-2026-12-10.md:175-177, :210; charger-first-test.md:142) | `deny` line in `regmap-list.txt`; `check-reads.py` |
| Any PMI632 QG register (`0x4800`-`0x48ff`) | the fuel gauge is off this session's checklist and Linux charging stays parked (Alexander, 2026-12-11) | `deny` line; `check-reads.py` |
| SPMI interrupt strobes `0x..14`, `0x..16` | write-only LATCHED_CLR/EN_CLR; the reviewed pre-flight reads skip them (charger-first-test.md:163) | `deny-low` line; `check-reads.py` |
| AW8691 (i2c_2 `0x5b`) register `0x02`; in practice no AW8691 register read at all | interrupt status (plan Stage 0.4); its writes are seen in the trace instead | `deny` line; guard (no i2c tools) |
| Vibrator sysfs attributes (`/sys/class/leds/vibrator/*`) | some aw869x attributes start the motor or an F0 calibration when read (*inferred* from the driver's sysfs design; listing only) | guard (also any `/sys/class/leds/<glob>/` that could expand to `vibrator`) |
| Register writes of any kind; `i2cdetect/i2cdump/i2cget/i2cset` (they are in `/vendor/bin` as toybox applets), `devmem` | no scans, no raw bus access (feature-roadmap.md:40-43; worklist.md:209) | guard |
| `0x1A` on SSC I2C bus 4 ("Moto dsp") | unidentified part (docs/roadmap.md:224; river-block0-2026-12-10.md:445) | not addressed by the kit at all |
| File writes on the phone (except the trace instance), `setprop`, `settings put`, `svc`, `am`, `pm` other than `pm list packages`, `reboot`, `mount`, module loads | read-only contract | guard |
| `/vendor/bin/hardware_revisions.sh` | rewrites `/data/vendor/hardware_revisions/*` (stock `vendor/bin/hardware_revisions.sh`:58 removes them, then rewrites); the kit reads the files Android already wrote | guard |
| `utags`, raw `/dev/block/*` reads, `persist` file contents | private identifiers; `persist` is read from the 2026-12-10 backup instead (plan, Stage 0.1) | guard |
| `tinyplay`, `tinycap`, `tinymix` with a control or value | no audio path changes from the kit; the person drives audio through Android | guard |

## Session order

| Block | Who | Time | Content |
| --- | --- | --- | --- |
| U0 | unattended | about 20 min | `u0.sh`: boot logs, identity, kernel config, live device tree, modules, services, every static per-subsystem item, register blocks from the list, one idle snapshot, and the **readiness report** (`u0/READINESS.txt`). After a second cold boot done by Alexander (never by the kit): `u0.sh --boot-logs-only`. |
| H | Alexander, prompted | about 45 min, one sitting | `h.sh --rehearse` first (step R0, no hands), then `h.sh`: 39 steps from `h-steps.txt`; each step: before snapshot, write trace on, the person acts, during snapshot, end, trace saved, kernel and Android logs since the step's start, after snapshot. Notes typed at a prompt go into `h/steps.tsv`. |
| O | outdoors | about 40 min | GPS (subsystem 18). **Not in this round**; listed so that nothing is planned twice. |
| U1 | unattended | about 15 min | `u1.sh final` (last snapshots, photos/videos/recordings pulled, checksums). Optional and short: `u1.sh sleep` (10 min by default, at most 30; one unplug and replug, an SMS and a call from a second phone in the middle). No charge log: the battery gauge is not on the checklist and Linux charging stays parked (Alexander, 2026-12-11). |

Everything lands in `backups/river/<UTC>-android-harvest/` (git-ignored, except its top-level `SHA256SUMS`): `u0/`, `h/`, `u1/`,
`index.tsv` (every capture with status `ok`, `absent`, `empty`, `error`, `timeout`,
`refused`), `harvest.log`, `layout/` (regmap layout per map), `SHA256SUMS` (tracked by git,
like every `backups/` run's sums) and `SHA256SUMS.private` (git-ignored: the sums of the small
identity files, `u0/id/*`, `cmdline.txt`, `bootprops.txt`, whose hashes could be brute-forced
back to a serial).

How to run (each command is read-only except the trace instance; review the dry run first):

```sh
scripts/android-harvest/u0.sh --dry-run        # prints every adb command, runs none
scripts/android-harvest/u0.sh                  # U0; ends with u0/READINESS.txt
scripts/android-harvest/h.sh --rehearse        # step R0, no hands
scripts/android-harvest/h.sh                   # the sitting (or --from <id>, --only <ids>)
scripts/android-harvest/u1.sh sleep            # optional, 10 min
scripts/android-harvest/u1.sh final
tests/android-harvest/run.sh                   # self-test against a fake phone
```

`h.sh` refuses to start unless `u0/READINESS.txt` says READY and the rehearsal completed.
Offline steps (USB-C out, wall charger, HDMI) need the PC cable out: the trace keeps
recording in the phone's buffer (`buffer_size_kb` 4096 per CPU), a bounded loop on the phone
writes `power_supply` samples into the same trace every 10 s (36 rounds at most, it stops when
the step's trace is switched off), and the kernel log, `logcat` and the trace are read after
the cable is back. If adb loses the phone in an online step, `h.sh` asks for the cable before
the next snapshot instead of filling the step with failed captures.

### Before the sitting

- **adb key**: the first `adb` contact shows "Allow USB debugging?" on the phone; tick
  "Always allow from this computer" and tap Allow (until then `u0.sh` stops with state
  `unauthorized`).
- **Magisk**: the first `su` from the shell shows Magisk's superuser request; tap Grant
  ("Forever"). Magisk denies by itself after a few seconds, and `u0.sh` then stops with
  "su does not give root".
- **Jack cable**: the PC line-in cable in the phone's jack makes Android route media, ringtones
  and calls to it. Take it out before a01 (the steps say so) and leave it out up to a12. The adb-over-Wi-Fi alternative
(live snapshots during those steps) needs Wi-Fi joined on Android, which the plan avoids
(Android stays offline so no update touches the slots); not used.

## Global captures (G1-G15)

| # | What | How (kit) | Answers |
| --- | --- | --- | --- |
| G1 | Live device tree: `/sys/firmware/fdt` and a tar of `/sys/firmware/devicetree/base` | U0 `kernel/` | which of the 5 overlays in `dtbo_b.img` this unit applies (board revision): river-audio-haptics-2026-12-10.md:235, audio-plan.md:585, river-subsystems-2026-12-10.md:749 |
| G2 | Kernel config `/proc/config.gz` | U0 | `CONFIG_DEVMEM`, regmap/trace options, what stock builds as modules |
| G3 | Loaded modules and their parameters (`/proc/modules`, `/sys/module/*/parameters/*`) | U0 | the Cirrus/Awinic module set in use; module options Motorola sets |
| G4 | Boot logs: `dmesg`, `logcat -b all`, `/proc/last_kmsg`, pstore; a second cold boot | U0 `boot-1/`; `u0.sh --boot-logs-only` | probe order, firmware loads, codec/amp/haptics IDs, ADSP and SLIMbus bring-up |
| G5 | `/proc/interrupts` idle and per step | every snapshot | which IRQ lines fire in each use case (GPIO 46 codec, 63 amp, PM8953 GPIO 5 haptics, GPIO 42/43 sensors) |
| G6 | `regulator_summary` idle and per step | every snapshot | rails per use case: S4 and DCVDD, L6, L10, camera rails (audio-plan.md:586; river-audio-haptics-2026-12-10.md:523) |
| G7 | `clk_summary` idle and per step | every snapshot | MCLK, sleep clock, camera MCLKs, SLIMbus clock while streaming (audio-plan.md:577) |
| G8 | Write trace per step: `regmap:regmap_reg_write` (all maps: codec over SPI, PMICs over SPMI, amp over I2C) and `i2c:i2c_write` filtered to 0x40/0x5a/0x5b/0x75/0x28/0x30/0x49; plus the charger driver's own reads, `regmap:regmap_reg_read` filtered to PMI632 slave 2 below `0x1700` | `h.sh`, own tracefs instance; an event is switched on only if the kernel accepted its filter | the exact register sequences stock uses: mic bias and input routing, amp power-up and boost, haptics play, charger configuration; charger status as the driver reads it while the PC cable is out |
| G9 | Mixer and DAPM: `tinymix -D 0` (read-only listing), every DAPM widget under `<debugfs>/asoc`, `/proc/asound` PCM status | snapshots of kind `audio` | which inputs, muxes, biases and paths stock really powers per use case |
| G10 | `power_supply/*/uevent`, thermal zones | every snapshot; every 10 s into the trace during offline steps | charger state, currents, temperatures |
| G11 | Identity: `getprop`, `/proc/cmdline`, `/sys/devices/soc0`, `/data/vendor/hardware_revisions/*`, `/sys/hardware_revisions/*`, `/proc/bootinfo` | U0 `id/` (private) | board id and hardware revision, PMIC revisions, panel and touch IDs |
| G12 | Services and HALs: `service list`, `dumpsys -l`, `lshal`, `ps`, `/vendor/etc/init` | U0 `svc/` | which daemons drive sensors, audio, haptics, camera |
| G13 | Firmware in use: `/vendor/firmware`, `/vendor/firmware_mnt/image` listings plus the boot log's firmware lines | U0 `audio/firmware-ls.txt`, G4 | speaker protection, haptics waveform, touch firmware names (river-subsystems-2026-12-10.md:756) |
| G14 | Sleep statistics: `rpm_stats`, `rpm_master_stats`, `wakeup_sources`, `suspend_stats`, `dumpsys batterystats` | snapshots of kind `power`; optional `u1.sh sleep` | does stock reach vdd-min/XO shutdown (river-subsystems-2026-12-10.md:1620) |
| G15 | Manifest and sums | `index.tsv`, `SHA256SUMS` | completeness; every item has a file or a recorded `absent` |

The register blocks read in snapshots are in `scripts/android-harvest/regmap-list.txt`, each
with its source; groups decide which snapshot kind reads them (`boot` = U0's idle read).

## Subsystems (1-21)

Columns per subsystem: open questions (with the repo line that asks them), what is captured
and how, whether hands are needed, and the functional check that tells working from broken.

### 1. Microphones (the reason for the session)

- Open: no mic answers on IN1L, IN2L, IN2R with MICBIAS2A/2B on, taps and speech leave no
  trace (devices/river/logs/2026-12-11-river22-mics.txt:69-74); IN1L mux B and IN1R mux A never
  captured (same log:57-59, :73-74); stock's mixer file notes a board revision moving mic 3
  ("rev 05 has mic 3 at 2R", stock `mixer_paths.xml`:203, quoted in the same log:57); the mics
  were never tested under Android on this unit (plan, decisions); mapping of mics to inputs
  (audio-plan.md:588); `micd-configs` bias 2 and the GP switch (audio-plan.md:589;
  river-audio-haptics-2026-12-10.md:241).
- Capture: for each recording use case (rear video, front video, CQATest's primary, second
  and tertiary mic loopbacks, its mic analyser, headset mic, each call mode): the full
  CS47L35 16-bit register map during the recording, DAPM widget states, `tinymix` listing,
  PCM hw_params, the regmap write trace from the start of the app to its stop, MICBIAS/MICVDD
  regulators in `regulator_summary`. The videos are pulled by `u1.sh final` (`/sdcard/DCIM`,
  …). Every mic step uses the same spoken and timed tap protocol (h-steps.txt, "TAPS"), so
  each recording channel and each snapshot can be matched to a hole.
- Stock has no voice recorder app (none in the `system_a` and product app folders, read
  2026-12-11 from `backups/river/2026-12-11-stock-vendor-oem/system_a.img`); the camera's
  video is the "record and pull the file" check. Motorola's factory app CQATest
  (`/system/product/priv-app/CQATest`, package `com.motorola.motocit`, dialer code
  `*#*#2486#*#*` in its manifest) has `AudioPrimaryMicLoopBack`, `AudioSecondMicLoopBack`,
  `AudioTertiaryMicLoopBack`, `AudioMicAnalyze` and `AudioSample` (with a mic selector): one
  test per microphone, so the codec snapshot during each names that mic's input pin and bias
  directly. How the menus look is *inferred*; a step whose test is missing is skipped with
  `s`.
- How: H steps a04, a05 (videos), m01-m04 (CQATest), a09-a12 (headset and calls). U0 holds the
  idle reference.
- Functional check: each video's audio shows the taps and the spoken words on the desktop
  (`ffmpeg -i <video> -ac 2 <wav>`, then `scripts/wavcheck.py`, `scripts/tone-segments.py`);
  per hole, the channel whose level rises is that mic; in m01-m03 the input powered in the
  codec map and DAPM is that mic's pin, and the typed note says which hole was loudest. If
  the mics are silent under Android too, the fault is hardware (plan, Stage 3).

### 2. Loudspeaker (CS35L41)

- Open: real VA/VP rails, stock "SPK AMP PCM Gain" vs "Analog PCM Volume", speaker power
  rating (audio-plan.md:587); protection firmware and calibration in use (river-subsystems-
  2026-12-10.md:756); TPS61280 at 0x75 and TLMM 111 role (river-subsystems-2026-12-10.md:755;
  river-audio-haptics-2026-12-10.md:674).
- Capture: amp registers (power, boost, ports, sources, gain, IRQ status) at three volumes,
  the write trace from stream start (boost and gain sequence), I2C writes to 0x40 and 0x75,
  regulators, `dumpsys media.audio_flinger`.
- How: H a01-a03 (hands: start a ringtone preview at three volumes).
- Check: amp registers move with the volume; no amp IRQ status bits set; the trace shows the
  power-up order the Linux driver must match.

### 3. Earpiece

- Open: SPKOUT vs EPOUT by board revision (audio-plan.md:585; river-audio-haptics-2026-12-10.md:235);
  SPKVDD rail (river-subsystems-2026-12-10.md:774, :786).
- Capture: codec map, DAPM and trace during a call on the earpiece.
- How: H a10 (hands, needs the SIM and a second phone).
- Check: DAPM shows SPKOUT (or EPOUT) powered during the call; volume registers.

### 4. Headphones, 4-pole headset, jack detection and buttons

- Open: Madera jack detection, `micd-configs` and GP switch meaning (audio-plan.md:589;
  river-subsystems-2026-12-10.md:576-610; worklist.md:269).
- Capture: input events (`getevent -lt`) while plugging and pressing buttons, extcon state,
  codec accessory-detect and mic-detect registers (in the full map), trace of the detect
  sequence, headset-mic recording.
- How: H a08, a09, a12 (hands).
- Check: plug and button events appear with their key codes; extcon reports HEADSET; the
  headset mic recording has the speech.

### 5. Voice call audio

- Open: q6voice SLIMbus ports and the voice back end (audio-plan.md:590;
  river-subsystems-2026-12-10.md:526-575).
- Capture: `/proc/asound` PCM status, DAPM, tinymix, codec map and trace during the call in
  three modes; `dumpsys media.audio_flinger`/`audio_policy`.
- How: H a10-a12 (hands).
- Check: which SLIMbus TX/RX ports and mixer routes are live during a call.

### 6. Codec platform: clocks, supplies, SLIMbus

- Open: PM8953 GPIO 6 `dtest3` as the 32 kHz MCLK2 (audio-plan.md:584;
  river-audio-haptics-2026-12-10.md:237, :372); what feeds DCVDD and S4's voltage
  (audio-plan.md:586; river-subsystems-2026-12-10.md:754); SLIMbus rates registers
  (audio-plan.md:579); port and channel numbers (audio-plan.md:578); servreg/pd-mapper
  (audio-plan.md:583; river-audio-haptics-2026-12-10.md:366).
- Capture: PM8953 GPIO 5-7 configuration registers (list entry `pm8953-gpio5-7`),
  `regulator_summary`, `clk_summary`, codec FLL/SYSCLK/SLIMbus registers in the full map, boot
  log lines of the ADSP and SLIMbus, `service list`/`lshal` for servreg.
- How: U0 (unattended) plus every audio step.
- Check: GPIO 6 mode/source registers decode to a clock function; S4 voltage visible.

### 7. Vibration (AW8691)

- Open: PMI632 GPIO 8 state left by the boot chain (river-audio-haptics-2026-12-10.md:671);
  TLMM 9 `haptic-context-gpio` (:678); boost bit, SYSINTM, SEQ_LOOP values and strength
  register 0x39 (river-block0-2026-12-10.md:601-603); TPS61280 (:674).
- Capture: I2C writes to 0x5b during keyboard taps and a long press (the trace is the only
  look at this chip: no reads), PMI632 GPIO 8 and PM8953 GPIO 5 registers, `ls` of the
  vibrator class directory, interrupts.
- How: H v01 (hands).
- Check: the trace shows the register sequence for a short and a long vibration (gain,
  mode, RAM or RTP play), which the local driver can be compared with.

### 8. Charger (PMI632 SMB5)

- Open: charger state and configuration under a working driver (river-open-questions-2026-12-10.md:93-100);
  power-on defaults, watchdog, termination and recharge (:94, :95, :100); `0x1358`, `0x1661`
  (:97); JEITA (charger-first-test.md:157, :335); ICL override `0x1365` bit 4 and `0x1107`
  (charger-first-test.md:114, :337); do Android's settings persist into Linux (plan, Stage 2,
  return step).
- Capture: one quick read of the reviewed charger register list (charger-first-test.md:143-177)
  at U0 idle and in the USB-C "in" steps: on the PC port (u01: before, during, after) and
  around the wall charger (u03: before and after on the PC; while on the wall charger, the
  driver's own register reads and writes in the trace and `power_supply` samples every 10 s);
  `power_supply` uevents. No long charge log (Alexander, 2026-12-11: Linux charging stays
  parked).
- How: U0 idle; H u01, u03.
- Check: float voltage, fast-charge current and input limit on the PC port; on the wall
  charger, the charger type (`POWER_SUPPLY_REAL_TYPE`) and input current in the samples.

### 9. Fuel gauge (PMI632 QG): not harvested

Off the checklist (Alexander, 2026-12-11): the gauge is not on his list and Linux charging
stays parked. No QG register is read (`deny` line for `0x4800`-`0x48ff`); the `power_supply`
uevents in each snapshot still show what Android reports.

### 10. Sleep, wake, RPM statistics

- Open: does stock reach vdd-min or XO shutdown (river-subsystems-2026-12-10.md:1620;
  device.md:177); wake on incoming call or SMS (worklist.md:256; river-subsystems-2026-12-10.md:1621);
  two Power presses to wake (worklist.md:252).
- Capture: `rpm_stats`, `rpm_master_stats`, `wakeup_sources`, `suspend_stats`, `batterystats`
  before and after a 10-minute sleep with an SMS and a call in the middle; `/proc/interrupts`.
- How: U1 `sleep`, optional (one unplug and replug, a second phone).
- Check: vdd-min count rising under Android; the wakeup source of the SMS and call.

### 11. Display, backlight, panel power

- Open: backlight-enable pin (PMI632 GPIO 7 vs PM8953 GPIO 7) (river-audio-haptics-2026-12-10.md:675);
  LCDB bias rails (river-subsystems-2026-12-10.md:1691-1696); `SET_DISPLAY_OFF -110`
  (river-open-questions-2026-12-10.md:349-351); brightness control untested (device.md:165).
- Capture: both GPIO 7 register sets (list entries `pm8953-gpio5-7`, `pmi632-gpio7-8`),
  backlight class values at minimum and maximum, `regulator_summary`, `dumpsys display`, the
  trace while dragging the brightness slider and while blanking.
- How: U0; H d02, k01.
- Check: which GPIO 7 is an output driven high; which registers the slider writes.

### 12. Touch

- Open: touch across blank/unblank and sleep (river-open-questions-2026-12-10.md:352;
  river-subsystems-2026-12-10.md:1618).
- Capture: `getevent -lt` during edge and corner strokes and a pinch; I2C device list; boot log
  lines of the stock touch driver.
- How: H d01 (hands).
- Check: edges and corners reach the full range; two contacts reported.

### 13. Keys and notification LED

- Open: volume keys in use (device.md:181); is there a notification LED (worklist.md:359;
  river-subsystems-2026-12-10.md:2567).
- Capture: `getevent -lp` (U0), `getevent -lt` during presses, a typed note on the LED.
- How: H k01, k02 (hands, eyes).
- Check: key codes for each button; LED present or not, recorded in the step note.

### 14. Sensors (IMU, magnetometer, light, proximity, SAR)

- Open: accelerometer and gyroscope axis signs (river-block0-2026-12-10.md:435, :441;
  worklist.md:324); magnetometer chip ID and field values (river-block0b-2026-12-11.md:349);
  LSM6DSM interrupt pin (river-block0-2026-12-10.md:443); light/proximity TMD3702 behaviour
  (worklist.md:321); sensor supplies (docs/roadmap.md:236; river-block0-2026-12-10.md:437);
  whether the ADSP sensor manager uses the SSC buses (river-block0b-2026-12-11.md:352);
  `persist` `sensors/sns.reg` (docs/roadmap.md:237; read from the backup, not here).
- Capture: `dumpsys sensorservice` (recent events per sensor) in six resting poses, during
  rotations, with a magnet, while covering the proximity window and under a bright light;
  `regulator_summary` and interrupts per pose; the listing of `/mnt/vendor/persist/sensors`.
- How: H s01-s10 (hands, 8 minutes). The 2026-12-09 log
  (devices/river/logs/2026-12-09-android-sensors.txt:13-40) has the sensor list only.
- Check: gravity on the expected axis with the expected sign in each pose (compare with
  river18's mount matrix, docs/feature-roadmap.md:260-261); magnet swings the field;
  proximity toggles near/far; light rises and falls.

### 15. Cameras

- Open: link frequency and frame timing of the front sensor (river-block0b-2026-12-11.md:172;
  river-subsystems-2026-12-10.md:2571); S5K5E9 MCLK 19.2 vs 24 MHz (river-block0-2026-12-10.md:280);
  main camera 12 MP modes and the OV12A10 vs S5K3L6 question (river-subsystems-2026-12-10.md:2602-2603);
  autofocus LC898217XH and EEPROM (worklist.md:336; river-subsystems-2026-12-10.md:2564-2565);
  orientation (river-block0b-2026-12-11.md:174); the GPIO 50 rail (river-block0-2026-12-10.md:282).
- Capture: `dumpsys media.camera`, the boot log's sensor probe lines, `clk_summary` and
  `regulator_summary` while each camera streams, logcat (sensor names, modes and
  resolutions the HAL selects), photos pulled at the end.
- How: H c01-c05, a04, a05 (hands).
- Check: each camera's photo exists and its EXIF and logcat name the sensor and mode; rails
  and clocks per camera recorded. CCI writes do not pass the I2C core and are not traced
  (*inferred* from the downstream CCI driver design).

### 16. Torch and flash

- Open: strobe with timeout (worklist.md:236); charger reverse-boost coordination
  (river-subsystems-2026-12-10.md:1711).
- Capture: LED class brightness during torch, the regmap trace of the PMI632 flash block
  (writes only: its fault registers are not read), `regulator_summary`.
- How: H c02, c03 (hands).
- Check: the flash and torch currents and timer values written by stock.

### 17. USB-C: host (OTG), device, charging sources, DisplayPort

- Open: OTG untested on Linux (device.md:180; worklist.md:264); the wiki's `status_otg`
  (river-subsystems-2026-12-10.md:1622); VBUS limit; orientation handling; the alt-mode
  question (Alexander's addition, expected unsupported).
- Capture: PMI632 Type-C and VBUS registers, `/sys/class/typec`, `/sys/class/dual_role_usb`,
  extcon, USB devices with speed, mounts, `sm list-disks`/`list-volumes`, `dumpsys usb`, the
  trace and logs across each offline step; U0 lists `typec`, `drm`, `usbpd` nodes and any
  alt-mode SVIDs.
- How: H u01 (PC port, file transfer: online), u02 (flash drive both orientations:
  offline), u03 (wall charger: offline), u04 (HDMI/DP adapter, optional: offline). CQATest
  also lists `UsbTypeC`, `UsbOverDP`, `HdmiInfo` and `Hostmode` tests (manifest); not in the
  steps, but they may name what stock thinks of DisplayPort.
- Check: the drive mounted in both orientations (logs and `sm` after replug); charger type
  and input current for PC port and wall charger; DisplayPort: any DP node or SVID 0xff01 in
  `typec-dp-nodes.txt`, otherwise "unsupported" is recorded.

### 18. GPS (block O, not in this round)

- Open: engine lock, XTRA, time to first fix (worklist.md:276-279; docs/feature-roadmap.md:113-119).
- Capture later: `dumpsys location`, `/vendor/etc/gps.conf` (already in the `vendor_a` copy),
  logcat of the location HAL during an outdoor fix.

### 19. Thermal

- Open: board thermistors (msm, charger, quiet) as zones (worklist.md:347).
- Capture: every thermal zone with type, temperature and trip points; cooling devices
  (U0 `thermal/zones.txt`, every snapshot).
- Check: the zone names stock exposes for board thermistors and their ADC channels.

### 20. Board identity, overlay, pin ownership

- Open: board revision and overlay (river-audio-haptics-2026-12-10.md:235, :673;
  river-subsystems-2026-12-10.md:749); TZ GPIO set 135-138 vs 96-99 (river-audio-haptics-2026-12-10.md:519-521;
  river-subsystems-2026-12-10.md:2566); SLIMbus pads (river-audio-haptics-2026-12-10.md:239).
- Capture: G1 (live device tree; the `qcom,tz_gpio` node and every pinctrl state are in it,
  read from the tree, not from pinctrl debugfs), G11 identity, `/proc/cmdline`
  (`androidboot.hwrev` and board id; *inferred* field names).
- Check: decompile `kernel/fdt.dtb` with `dtc -I dtb -O dts` and diff against the 5 overlays
  of `dtbo_b.img`; the matching overlay is the board revision.

### 21. Boot chain, reboot reasons, slots

- Open: what sets the fastboot reason (river-open-questions-2026-12-10.md:461-463).
- Capture: PM8953 PON reason and spare registers `0x0808`-`0x0810`, `0x088c`-`0x088f`
  (list entry `pm8953-pon`), `ro.boot.bootreason`, slot properties in `getprop`.
- Check: values after a normal boot and after the second cold boot.

Not harvested (they work on Linux or are out of scope): Wi-Fi, LTE, SMS, Bluetooth pairing,
microSD (device.md:167-179); fingerprint, NFC, IR, FM (worklist.md:376-379).

## Privacy

- The run folder is raw and private: `getprop` (serial), `/proc/cmdline`
  (`androidboot.serialno`), `soc0/serial_number`, hardware revision files (memory lot
  codes), the device tree, `logcat` (radio and Bluetooth lines). It stays in `backups/`
  (git-ignored) and is never committed.
- Excerpts for `devices/river/logs/` go through `scripts/redact.sh` (serials, IMEIs, ICCIDs,
  phone numbers, the identifiers in `private.md`). `redact.sh` does not strip MAC addresses;
  until it does, pipe through `sed -E 's/([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}/REDACTED-MAC/g'`
  as well. `scripts/check-private.sh` must pass on every commit.
- `utags` is never read on the phone and never pasted; the board revision comes from the
  device tree and `getprop`.

## Tools on the phone

Checked in the extracted `vendor_a` (build -2-13) on 2026-12-11:

| Tool | On stock? | Note |
| --- | --- | --- |
| `tinymix` | yes, `/vendor/bin/tinymix` (aarch64, dynamic, Android linker) | read-only listing `tinymix -D 0` is all the kit uses |
| `tinyplay` | yes, `/vendor/bin/tinyplay` | not used (guard refuses it) |
| `tinycap` | **no** (not in `/vendor/bin`, not in `oem`) | not needed: recordings come from Android's own apps, the ground truth is the codec state while they record |
| `cplay` | yes, `/vendor/bin/cplay` | compressed playback; not used |
| `toybox` | `/system/bin/toybox` and `/vendor/bin/toybox_vendor` (0.8.0-android) | `dd`, `timeout`, `tar`, `date`, `find`, `sha256sum` |
| `devmem` | a `toybox_vendor` applet | useless and refused: needs `/dev/mem` (`CONFIG_DEVMEM` off on stock per the plan; G2 confirms) |
| `i2cdetect`, `i2cdump`, `i2cget`, `i2cset` | `toybox_vendor` applets | refused by the guard |
| `getevent` | yes (`/vendor/bin/getevent` -> toolbox; also in `/system/bin`) | input events |
| `busybox` | not on stock; Magisk carries its own at `/data/adb/magisk/busybox` (*inferred* from Magisk's layout; Magisk's own file) | not needed by the kit |

So no executable has to be pushed to the phone. If a `tinycap` is wanted later (it would be a
file written to the phone, `/data/local/tmp`, and needs its own yes): build it from source
(tinyalsa: github.com/tinyalsa/tinyalsa, or AOSP `external/tinyalsa`) as a static aarch64
binary; the desktop has no aarch64 C library yet (`gcc-aarch64-linux-gnu` plus
`libc6-dev-arm64-cross`, or the Android NDK, would be needed). Prebuilt static candidates
(not downloaded, to be checked before any use): osm0sis's Android NDK static busybox builds;
Termux packages are dynamically linked against Termux's prefix and do not run standalone.

## Self-test

`tests/android-harvest/run.sh` runs u0, h (rehearsal, an events step, an online step with a
typed note, an offline step with its `power_supply` sampler, a skipped step) and u1 (sleep,
final) against a fake
phone: a fake `adb` executes every root command with `dash` on a fake tree whose regmap files
follow the kernel's debugfs layout (`drivers/base/regmap/regmap-debugfs.c`: fixed-width lines,
offsets counted over readable registers, the `range` file). Logging `dd` and `cat` stubs
record every read; `check-reads.py` asserts the blocklist on them and on the dry-run listing.
It also checks missing paths (logged `absent`, never fatal), a wrong line width (one probe
read, then the map is disabled and readiness fails), a missing amplifier map, the list
loader's limits, the guard (38 forbidden commands, quoted, globbed and recursive variants
included, and 15 allowed ones), that the fuel gauge is never read, that identity files are
summed only in `SHA256SUMS.private`, that `--dry-run` calls
nothing, that only the trace instance is written, and that every phone command parses under
`busybox ash` and `mksh` too (when installed). The real `adb` is poisoned in PATH.

Limits of the self-test: the phone shell is `dash`, not `mksh` (not installed on the
desktop); the Android tools are stubs; the regmap line width of the stock 4.9 kernel and the
debugfs directory names are checked only on the phone (U0's readiness report).
