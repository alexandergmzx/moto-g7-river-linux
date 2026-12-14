# River under stock Android: ground truth for the Linux drivers (2026-12-11)

Inputs: the Android harvest `backups/river/2026-12-12-android-harvest-2` (stock
QPUS30.52-16-2-13, rooted; `u0/` unattended dumps, `h/<step>/` register-write traces and
before/during/after snapshots, `h/steps.tsv` with Alexander's notes), the stock vendor backup
`backups/river/2026-12-11-stock-vendor-oem` (mixer files, firmware), the stock device tree
taken live (`u0/kernel/fdt.dtb`) and Motorola's AW869x driver source. What each step was meant
to answer is in [the harvest guide](../guides/android-harvest.md); the steps themselves are in
`scripts/android-harvest/h-steps.txt`. Linux status is in
[device.md](../../devices/river/device.md).

The microphones are written up separately:
[river-mics-android-vs-linux-2026-12-11.md](river-mics-android-vs-linux-2026-12-11.md).

Conventions:

- `H` = `backups/river/2026-12-12-android-harvest-2`.
- **FACT** = read straight from a capture. **INFERRED** = a reading of one, not checked.
- Times are UTC and kernel uptime. The phone's clock reads 2021-01-25: phone epoch = real
  epoch - 185451996 s (`h/steps.tsv` phone-epoch rows, constant across steps). Its logcat and
  dumpsys local times (UTC-5 zone) therefore read real UTC + 8 h 33 min 24 s as time of day.
- Nothing on the phone was changed for this note. No identifiers are quoted; the live
  `/proc/cmdline` and the fdt hold some, so neither is quoted whole.

## Gaps in the harvest (read first)

- **No clock data.** All 81 `clk_summary.txt` captures say "absent": stock 4.9 has no
  `clk_summary`, though `debugfs/clk` exists with link count 308, i.e. about 306 clock folders
  (`H/u0/kernel/debugfs-ls.txt`). A rerun
  would read each clock's own folder. Also absent: `rpm_stats`, `backlight`, `usb-devices`.
- The offline samplers (`H/h/u02.sampler.txt`, `u03.sampler.txt`) recorded nothing.
- **Not run or not useful:** u03 wall charger (5 s, only SDP seen), u04 HDMI/DP adapter,
  a09-a12 (headset buttons, calls, earpiece), long vibration, the optional sleep step. Suspend
  count and APSS `xo_count` stay 0 (the phone was on USB throughout).
- Sensor steps s01-s10: no app held the raw accelerometer, gyroscope or magnetometer, so the
  poses gave no raw vectors (details under Sensors).

## Speaker (CS35L41, Android i2c-2 0x40)

### What Android does

**FACT: the amplifier settings do not follow the volume.** a02 (middle) and a03 (maximum) give
the same amplifier registers while playing; only interrupt-status registers differ
(`H/h/a02/during/regmap-cs35l41.txt` against `H/h/a03/...`). Android applies media volume
before the amplifier. (a01's "during" snapshot came after the preview stopped: amp off.)

Values while playing (`H/h/a03/during/regmap-cs35l41.txt`):

| Reg | Name | Idle | Playing | Meaning |
|---|---|---|---|---|
| 0x2014 | PWR_CTRL1 | 0 | 0x1 | global enable |
| 0x2018 | PWR_CTRL2 | 0x20 | 0x3721 | amp on, boost on, monitors VP/VBST/temp/V/I on |
| 0x201c | PWR_CTRL3 | 0x01000000 | 0x01000010 | Class H on |
| 0x2024 | AMP_OUT_MUTE | 0x10 | 0x0 | unmuted only while playing |
| 0x4800 | SP_ENABLES | 0 | 0x10000 | ASPRX1 on |
| 0x4c00 | DAC_PCM1_SRC | 0x08 (ASPRX1) | **0x32 (DSP1TX1)** | speaker fed from the protection firmware |
| 0x6000 | AMP_DIG_VOL_CTRL | 0xbff8 | 0xbff8 | 816 = **-0.125 dB** |
| 0x6c04 | AMP_GAIN_CTRL | 0x93 | **0x233** | PCM analog gain 17 = **17.5 dB** |
| 0x3800-0x3818 | boost | 4.5 A peak, 1 µH, 15 µF | same | |
| 0x2c04 | PLL_CLK_CTRL | 0x370 | same | PLL from 1.536 MHz bit clock |
| 0x4804-0x4840 | audio port | I2S, 16-bit, SDOUT Hi-Z | same | |
| 0x6404/0x6408 | VPBR/VBBR | 0x02aa1905 | same | brownout set, not enabled |

- **Power-up order** (`H/h/a01/trace.txt:81-127`): 0x6c04=0x233, 0x4c00=0x32, 0x2018=0x3720,
  0x201c=0x1000010, 0x4800=0x10000, 0x2018=0x3721, power-up patch (0x2084=0x2f1aa0 inside the
  0x40 unlock), 0x1303c=0, 0x2014=1, firmware mailbox (0x13020=2, CSPL RESUME), 0x2024=0.
  Power-down (`:1981-2023`) is the reverse, with PAUSE (0x13020=1) before 0x2014=0.
- **Ringtone safety ramp** (FACT): 0x6000 goes from -6.125 dB to -0.125 dB in 1 dB steps every
  0.2-0.3 s (`MotSpeakerHelper: Safety Ramp`, `H/h/a01/logcat.txt:431,497`). Ringtone only; key
  sounds (k01) never write 0x6000.
- **Protection firmware** `cs35l41-dsp1-spk-prot.wmfw` + `.bin` load at boot; calibration
  CAL_R 0x26c9, ambient 28 °C, status 1, checksum consistent (`H/h/a03/during/tinymix.txt`).
  **FACT: across all steps the firmware never limited anything**: attenuation 0x7fffff,
  over-temperature, over-excursion, abnormal-mute and reduce-power counters 0, gain about 1.0.
  INFERRED: CAL_R ≈ 7.10 Ω (Cirrus's usual 5.857/8192 Ω per step); firmware temperature peaked
  near 38 °C during m02 and its logged maximum near 41 °C (assuming Q14).
- No amp interrupts, no error bits in IRQ1_STATUS1 in any snapshot. No I2C write to 0x75
  (TPS61280).

### What Linux has today (river26)

Linux values come from code and device tree; no Linux register dump during playback exists.

- Analog gain capped at 8 = 8.5 dB, i.e. **9 dB below stock** (17.5 dB). Digital cap 817 =
  0 dB (stock 816 after the ramp). No ramp.
- DAC source ASP (0x08) direct; no firmware, routes cut. PWR_CTRL2 should be 0x0021 (no
  monitors, they are DAPM supplies only a capture stream or the firmware enables). Class H on,
  as stock. Linux sets GLOBAL_EN before AMP_EN (stock the reverse); playback is clean, so no
  change needed. Linux never writes 0x2024 (presumably 0).
- Same as stock: boost 0x3800-0x3818, GPIO2 interrupt function, SDOUT Hi-Z, PLL source.

### Next

1. Fix the comment in `src/patches/river-test26/0005-…patch` (lines 72-77): it cites gain 18 and
   AIF1TX +4 dB from a downstream tree; this unit's stock `mixer_paths.xml` has **17 and 32
   (0 dB)**, and the trace agrees.
2. Keep the 8.5 dB cap until there is a protection path. Matching stock loudness safely needs
   the firmware (Motorola's files; redistribution unclear), CAL_R and ambient fed to it, DAC
   source 0x32 and the monitors. Mainline cs35l41 loads firmware through wm_adsp but has no
   calibration path for this case.
3. Optional: one Linux register dump during playback, to confirm PWR_CTRL2 and 0x2024.

## Vibration (AW8691, Android i2c-2 0x5b, driver aw869x v1.4.0)

### What Android does

- Probe at boot (`H/u0/boot-1/dmesg.txt`): "aw8691 detected", `aw869x_haptic.bin` (RAM library)
  and `aw869x_rtp.bin` loaded.
- **Short effects (v01, FACT)**: 12 plays (10 keyboard taps on library waveform 5, 2
  long-presses on waveform 3), all with the same writes: stop (SYSCTRL 0x04=0x25, 0x05),
  0x07-0x0a=05 00 00 00, **gain 0x39=0x20**, PWM 0x2e=0x61 (12 kHz), **0x34=0x5d (8.75 V,
  3.5 A)**, DATACTRL 0x2b=0x00 (no repeat), SYSCTRL 0x24, GO 0x05=0x01. No stop after GO; the
  waveform ends by itself. No aw869x interrupts.
- **Ringtone haptics (a01-a03) stream (RTP)**: gain 0x20, **0x34=0x45 (8 V, 3.5 A)**,
  SYSINTM 0x3f→0x2f (FIFO-almost-empty on), 512-byte writes to 0x06. The interrupt fires only
  here.
- **Open driver questions answered** (from `river-block0-2026-12-10.md`):
  - RAM base 0x1000: confirmed (RTP chunk 512 = base>>3; library header `8d28 1000 …`). The
    library has 6 waveforms; 2 (9544 samples) is the long one, 1/3/5 are 323 samples.
  - SYSCTRL bit 2 (boost mode) is 1 in every value written back; Motorola never sets it, so it
    is the chip's state after reset. The local driver also runs in boost mode.
  - SYSINTM at runtime 0x3f. SEQ_LOOP never written. Peak current 3.5 A, never written by the
    play paths.
  - Long vibration (`HAPTIC_LONG`: 6.25 V, gain 0x0e, waveform 2 repeated) was **not exercised**
    (no call made); known only from source.

### What Linux has today

device.md lists vibration as "no driver yet"; the local river-haptics driver (in river27 with
0007, not yet run) compares as follows:

| | Android short | Android RTP | Local driver |
|---|---|---|---|
| Boost 0x34 | 0x5d (8.75 V) | 0x45 (8 V) | 6.25 V, set once at init |
| Gain 0x39 | 0x20 | 0x20 | level × 0x0e, max 0x20 |
| Waveform | library 5 or 3, one slot | stream | own 59-sample sine in all 4 slots |
| Repeat 0x2b | none | n/a | loops until stop or max_play_ms |
| RAM header byte 0 | 0x8d (checksum) | n/a | 0x01 |
| PWM | 12 kHz | 12 kHz | 12 kHz |
| Start/stop sequence | 0x04→0x24→GO; 0x25→0x05 | | same |

### Next

1. The sequence matches; only strength values differ. Run river27 as planned.
2. Device tree: PMI632 GPIO 8 high, as stock at idle (output, enabled).
3. Optional parity: short effects (under ~100 ms) at 8.75 V / gain 0x20, single waveform, no
   repeat; long rumble stays at 6.25 V / 0x0e with repeat. Raising the max gain to 0x20 matches
   every effect Android used.
4. Optional: Motorola's library (waveform 2 long, 5 click) instead of the sine; needs the vendor
   file at runtime and its checksum byte.
5. Not needed: streaming mode, FIFO interrupts, the context GPIO (TLMM 9).
6. Unknown until river27: whether 6.25 V / 0x0e feels like Android's long vibration.

## Sensors

### What Android does

- **47 sensors** (`H/u0/sensors/dumpsys-sensorservice.txt`): LSM6DSM accel/gyro (200/208 Hz),
  MMC5603NJ magnetometer (100 Hz), TMD3702 proximity and light, SX933x CapSense Ch0-2, QTI
  fusion sensors on the ADSP, Motorola Display Rotate, Flatup/down, Stowed, gestures. Same list
  as 2026-12-09.
- **FACT: everything except SAR runs on the ADSP's SSC.** During s01-s10 the AP saw no sensor
  GPIO interrupt and no I2C/SPI traffic; only `qcom,smd-adsp` counted. INFERRED: supports the
  open question whether the ADSP sensor manager uses the SSC buses
  (`river-block0b-2026-12-11.md:352`), without proving it.
- **SAR (sx933x)** sits on the AP's I2C bus 2 at 0x28, interrupt GPIO 86; that interrupt stayed
  0 all run and its input devices sent nothing during s08.
- Rates used: camera app and `OrientationEventListener` ask for 20 ms; delivered at about
  52 Hz (accel, gyro) and 49.6 Hz (magnetometer).
- **Orientation:** Display Rotate followed every pose (flat -1, portrait 0, upside down 2, left
  edge down 1, right edge down 3). Raw flat reads only: (-0.04, 0.10, 9.87) and (-0.13, 0.20,
  9.89) m/s², +Z with screen up, consistent with river18's inverted chip Z. **The X/Y sign
  question (river19 against river19b) is not decided** by this harvest.
- **Gyroscope:** no client during s07; at rest 0.00 rad/s on all axes.
- **Magnetometer:** no client during s08 (its events are touches; the fingerprint sensor was
  touched too). The only field data, from the camera session after c05: (625.3, -90.7, 354.7)
  µT, |B| ≈ 724 µT, heading accuracy unusable; on 2026-12-09 it was ≈ 52 µT. The chip works;
  INFERRED: a hard-iron offset from the magnet, or the magnet still nearby.
- **Proximity:** s09 not recorded (no listener with the screen on), but lock-screen
  registrations during a02/a03 logged both 5.0 (far) and 0.0 (near). Works.
- **Light:** two active clients throughout, yet no ALS event in any dump and no lux in logcat.
  Not answered; cause (HAL or dumpsys) unknown.
- **persist:** `/mnt/vendor/persist/sensors/` holds `sensors_settings` (2 bytes, factory date)
  and `sns.reg` (28163 bytes, rewritten on this boot; `H/u0/sensors/persist-ls.txt`). Answers `docs/roadmap.md:239` (yes); compare with the
  pre-Android persist backup before using.
- No sensor-related AP regulator changes (supplies are under ADSP/RPM).

### What Linux has today

Accelerometer and gyroscope work through LSM6DSM on bit-banged SPI (river18), mount matrix in
place, iio-sensor-proxy sees it (river19b). No magnetometer, light, proximity or SAR.

### Next

1. IMU X/Y signs: Phosh Part B with Alexander, or an Android rerun with an app holding the
   accelerometer in each pose.
2. Magnetometer read with the magnet far away (Android, or Linux with river14).
3. Proximity and ALS with screen on: a later capture with an app holding them.
4. SAR is on an AP bus (I2C 2, 0x28, GPIO 86): a candidate for a plain Linux driver if wanted.
5. Diff persist `sns.reg` against the pre-Android backup.

## Cameras

### What Android does

| ID | Facing, mount | Sensor | Stock mode | Bayer | AF |
|---|---|---|---|---|---|
| 0 | back, 90 | OV12A10 (EEPROM GT24P64B) | 4096×3072 @ 30 fps, op_pix_clk 448 MHz, PDAF | BGGR | yes |
| 1 | front, 270 | S5K4H7 | 3264×2448 @ 30 fps, op_pix_clk 292.8 MHz | GRBG | none |
| 2 | back, 90 | S5K5E9 | full 2592×1944, mode not logged | GRBG | none |

- FACT: 4096×3072 with 1.25 µm pixels confirms OV12A10, not S5K3L6.
- Per step: c01 main alone (preview 1440×1080, ZSL and JPEG 4096×3072); c02 main with flash;
  c03 torch, no camera open; **c04 portrait runs main and depth together in lock-step** (depth
  on VFE0, main and front on VFE1); c05 front. All five photos exist (`H/u1/final/media.tar`).
- **Power and pins** (stock DT, all supplies seen enabled live):

| | Supplies | GPIOs | MCLK | PHY/CSID, CCI |
|---|---|---|---|---|
| Main | L6 1.8 V, L2 1.2 V, L22 2.8 V, L17 2.8 V (AF), **S4 2.04 V** | MCLK0 26, reset 40, VANA0 47, VDIG0 35 | 24 MHz | PHY1/CSID1, master 0 |
| Front | L6, L23 1.2 V, L22 | MCLK1 27, standby 132, VANA1 50 | 24 MHz | PHY2/CSID1, master 0 |
| Depth | L6, L23, L22 | MCLK2 28, reset 129, VANA 50 (shared) | **24 MHz** | PHY0/CSID0, master 1 |

  S4 goes from 1036 mV to 2040 mV while the main camera is open.
- **Autofocus** (c01, c04): minimum focus 10 cm; actuator position 82-99 at 10 cm, 611-626
  across the room, 505-561 at ~50 cm (HAL units). Actuator chip not named anywhere.
- **Flash and torch** (PMI632 flash block 0xD300, FACT writes, INFERRED currents with the stock
  12.5 mA step): pre-flash ≈ 200 mA for 2.13 s, main flash ≈ 1000 mA for 0.149 s (1.28 s safety
  timer), torch ≈ 120-125 mA. Only channel 0 (LED1) ever lit.

### What Linux has today

river26: all three stream through libcamera (main 720p, front 8 MP, depth 5 MP); torch at
100 mA. Not yet: autofocus, flash strobe, daylight quality, a camera app.

- GPIO 50/47/35 switches from L22 and L2 match stock.
- **Depth MCLK: stock 24 MHz, Linux 19.2 MHz** (answers `river-block0-2026-12-10.md:280`;
  caveat: userspace could set its own rate, not captured).
- Stock adds an S4 2.04 V vote for the main camera; Linux does not.
- Orientation: stock mounts 90/270/90, Linux `rotation` 270/90/270. INFERRED: these agree under
  libcamera's (360 - rotation) conversion (from memory of libcamera, not rechecked); one frame
  check would close `river-block0b-2026-12-11.md:174`.
- INFERRED link rates (4 lanes, RAW10): front ≈ 366 MHz against Linux's 600 MHz FIXME; main
  12 MP ≈ 560 MHz (Linux 720p uses 216 MHz).

### Next

1. Try the depth sensor at 24 MHz MCLK; try the front link at ≈ 366 MHz.
2. Check whether the missing S4 vote matters for the main sensor at full resolution.
3. Autofocus: identify the actuator (EEPROM GT24P64B may hold module data; `/persist/camera`
   calibration folders are empty). Position range above is the target.
4. Flash strobe: stock's pre-flash and main-flash currents above are the reference.
5. Still open: depth mode and link timing, camera clock rates (no `clk_summary`).

## USB and power

### What Android does

- **Type-C model (FACT):** no `typec` class, no USB PD (`PD=0`), no altmodes, no DRM DP node;
  only `dual_role_usb` (ufp/dfp, automatic role only) and extcon from SMB5.
- **PC port (u01):** SDP, default current, 500 mA input limit, MTP configured; charger heartbeat
  FV 4400 mV, FCC 2000 mA. The battery showed -539 mA while "Charging", `bms` +539 mA for the
  same current (INFERRED: Qualcomm's negative-is-charging convention on `battery`).
- **Type-C registers** (decoded with mainline `qcom_pmic_typec_port.c` defines): attached, CC
  orientation in 0x150B bit 1 (confirmed by flipping), legacy A-to-C cable (INFERRED), 0x1544 =
  EN_TRY_SNK with DRP as mainline writes, **0x1546 = 0: VCONN under hardware control** (mainline
  takes software control).
- **Host mode (u02, FACT):** a USB 2.1 hub (with Gigabit LAN, a flash disk and a USB Billboard
  device) enumerated high-speed in both orientations; the vfat volume mounted both times. OTG
  VBUS is switched by CMD_OTG 0x1140 = 1/0 (matches mainline `qcom_usb_vbus-regulator.c`); OTG
  current limit never written, idle 0x1152 = 1.5 A; enable by command, not pin. Two glitches
  (hub power cycle, one `cannot reset (err = -71)`), cause unknown. The hub is USB 2 only, so
  SuperSpeed wiring is not shown.
- **DisplayPort: unsupported on stock** (no typec/altmode/DP; the hub's Billboard device suggests
  no alt mode entered, INFERRED).
- Wall charger: not tested (see Gaps).

### What Linux has today

Charging is disabled while Linux runs (charges in Motorola's fastboot); charger driver built
(river2), parked. OTG untested. The river dts caps `pmi632_vbus` at 1.0 A.

### Next

1. OTG test on Linux with the same hub, both orientations. Note the 1.0 A cap against stock's
   1.5 A, and VCONN control (hardware on stock, software in mainline).
2. Record DisplayPort as unsupported.
3. Wall-charger type and input current, sleep statistics off USB: need a new capture.

## Other

### Display and backlight

- **FACT (three sources): the backlight enable is PM8953 GPIO 7, not PMI632 GPIO 7.** Stock DT
  puts `qcom,platform-bklight-en-gpio` on PM8953 pin 7; that pin is low with the screen off and
  high in every screen-on snapshot. PMI632 GPIO 7 is an input with pull-down, low, everywhere.
  The local dts drives PMI632 GPIO 7 high (`bklt_en_default`, `sdm632-motorola-river.dts:292-298`)
  and never manages the real pin (it keeps the bootloader's high). What PMI632 GPIO 7 connects to
  is unknown.
- Stock screen-on order (k01): `mdss_dsi_on` → LCDB LDO/NCP stepped to 5.5 V in ~17 ms →
  PM8953 GPIO 7 high → panel on commands; off: panel 0x28, 0x10 → GPIO 7 low.
- LCDB: 5.5 V, range 4.0-6.0 V; no enable/disable write seen, only voltage writes. Linux uses
  dummy vsp/vsn.
- Brightness is DCS over DSI (12-bit, max 4095), as the local panel driver does. Stock reads DCS
  0x0A after panel-on and gets 0x00; INFERRED: readback from this BOE panel fails on stock too,
  relevant to the `SET_DISPLAY_OFF -110` question.

### Keys and LED

- Volume up: `gpio_keys`, TLMM 85, active low, 15 ms debounce, wakeup. Volume down and Power:
  `qpnp_pon`. All clean. The local dts has the same pins but no `wakeup-source` and no
  `debounce-interval` on volume up.
- **No notification LED (FACT: no LPG or tri-LED write while charging screen-off; Alexander saw
  none).** The DT declares one; INFERRED: not fitted. Close the LED item as "none".

### Thermal

- 50 zones; board thermistor trips: xo and pa 65 °C, msm 40 °C, chg 43 °C, quiet 47 °C. Board
  zones use the `user_space` governor (thermal-engine).
- ADC channels (live fdt): PM8953 VADC chg_therm 0x11, msm_therm 0x13, xo_therm 0x32, pa_therm0
  0x36; PMI632 ADC5 typec_therm 0x52, quiet_therm 0x53, smb_therm 0x54. Linux has only the two
  PMIC die sensors and bat_therm.
- Peaks during c04/c05: quiet_therm within 0.6 °C of its trip, chg_therm within 0.3 °C; CPU cores up
  to 66.1 °C, L2 66.4 °C (c04).

### Earpiece and headphones

- **FACT: the earpiece is the codec's SPKOUT (OUT4L)** on this unit (stock handset playback
  routes to OUT4L; at idle DSP1's "ultrasound" firmware drives SPKOUT). Settles SPKOUT against
  EPOUT. SPKOUT is class D: start the Linux earpiece at a very low volume.
- Headphones (a08): 3-pole detected as HEADPHONE; the PC line-in cable is classified as
  LINE-OUT at idle; expect the same under Linux. Stock HPOUT1 volume 120, the same ceiling as
  Linux's cap.

### Next (Other)

1. dts: PM8953 GPIO 7 as the panel or backlight enable; stop driving PMI632 GPIO 7.
   msm8953-mainline material: notes only, no drafted text (upstream policy).
2. LCDB: wire vsp/vsn at 5.5 V when the driver lands; check whether stock turns it off at
   screen-off (one read of 0xec46, screen on and off).
3. Volume up: add `wakeup-source` and `debounce-interval = <15>`.
4. Board thermistors: use the channel map above for a thermal dts follow-up.
5. Earpiece: SPKOUT route, low volume first, under a sheet.
