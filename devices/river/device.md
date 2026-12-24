# Moto G7 (river)

Serial, IMEI and network names are in `private.md` next to this file (git-ignored).
Logs are stripped of them with `scripts/redact.sh`.

## Identity

| Field | Value |
| --- | --- |
| Model | Moto G7, XT1962-4 (`sku`), 4 GB / 64 GB eMMC, SDM632 |
| Serial | see `private.md` |
| IMEI | see `private.md` (read from Motorola fastboot, 2026-12-09) |
| Screen | Replaced (BOE panel, Himax HX83112A touch); touch works on Nura after fix 4 |
| Bootloader | MBM-2.1-river_retail-f238a87f119-210125, `securestate: flashing_unlocked` |
| Baseband | M632_43.192.01.165R RIVER_LATAM_CUST, carrier `openmx` |
| Last stock build | motorola/river/river:10/QPUS30.52-16-2-13 |
| Slots | A/B; active `a`. Slot b content unknown: never `set_active` on this phone |

## The two fastboots

| | Motorola fastboot | lk2nd fastboot |
| --- | --- | --- |
| How to enter | Power + Volume Down from off; also Volume Down held from power-on, and `reboot bootloader` from Linux (no keys) | Press and hold Volume Down **only**, and only once the screen lights up (earlier lands in Motorola's; both volume keys = EDL; leave EDL by holding Power 10 to 15 s). Without keys: start `artifacts/river/lk2nd-forcefastboot/…img` from Motorola's fastboot with `fastboot boot` (RAM only) |
| USB ID | 22b8:2e80 "Fastboot river S" | 18d1:d00d |
| `getvar product` | `river` | `lk2nd-msm8953` |
| Identity | `sku XT1962-4` | `lk2nd:device river`, `lk2nd:compatible motorola,river` |
| `boot_a` | whole partition, 0x2000000 | 0x1F80000, after a virtual `lk2nd` of 0x80000 |
| Writes | refused `userdata` ("flash permission denied") | accepts every partition, protected ones included |
| Reads | none | `fastboot fetch`, `max-fetch-size` 0x1FE00000 |
| lk2nd version | | 23.1-r0-postmarketos, panel `qcom,mdss_dsi_mot_boe_624_1080p_vid_v0` |
| `fastboot boot` | starts `lk2nd.img` from RAM, which then boots Nura directly | starts a kernel image from RAM (header v0, dtb appended to `Image.gz`); see [custom-kernel.md](../../docs/guides/custom-kernel.md) |
| Other | `getvar battid`: SB18C34004 (ATL battery); `getvar reason` says why it stopped here | |

After `reboot bootloader` the reboot reason stays stored: leave Motorola's fastboot with
`fastboot reboot`, which clears it. Leaving any other way (starting lk2nd from RAM) makes the
next plain reboot stop in Motorola's fastboot again.

Sizes: `system_a` 2,952,790,016 bytes (the 3.25 GB rootfs image does not fit), `userdata`
53,729,016,832 bytes, `dtbo_a` 8 MiB.

## Getting a shell

`ssh -o UserKnownHostsFile=devices/river/.known_hosts user@172.16.42.1` (key only;
passwords are refused; `sudo` asks for the PIN, written `<PIN>` in this repo; the value is in
`devices/river/private.md`, git-ignored).

Official images boot with SSH off and touch does not work, so the image first installed was
`images/river/…-sshd.img`, made from the official image. Local settings, user credentials
among them, are not documented here. The SSH part of the changes, in its root filesystem: `80-pmbootstrap-install-disable-sshd.preset` removed, `sshd.service` enabled,
`/home/user/.ssh/authorized_keys` (this PC's `id_ed25519.pub`, 10000:10000, 700/600) and
`/etc/ssh/sshd_config.d/10-local.conf` (`PasswordAuthentication no`,
`KbdInteractiveAuthentication no`), written with `debugfs -w` and checked with `e2fsck -fn`.
The initramfs debug shell does not work on this image as shipped: `telnetd` exists only inside
`busybox-extras`, without a link. A RAM-booted image that adds the link works
(`scripts/river-ramboot-image.sh --debug-shell`, then `telnet 172.16.42.1`).
Since 2026-12-12 (return from Android) `userdata` holds `20261211-nura-river-restore.img`
(`backups/river/2026-12-11-restore-image`), built from the -sshd image's layout and the
2026-12-11 rootfs copy, so it keeps the same SSH setup.

## Touchscreen

Fixed on 2026-12-09 for Nura's kernel by fix 4 (see `fixes/README.md`). The daily river29
kernel has its own `himax_hx83112b` driver (branch `river-custom`) and does not use fix 4.
Original diagnosis:
the kernel's river device tree expects a Novatek NT36672A at I2C 0-0001
(`novatek,nt36672a-ts`); the driver fails with `Error reading from 0x78: -6`. lk2nd detects
the panel as `qcom,mdss_dsi_mot_boe_624_1080p_vid_v0`. The replacement screen most likely
carries another touch controller. Logs: `logs/2026-12-09-nura-*.txt`.

## Network (Telcel, measured 2026-12-09 indoors, weak-reception spot)

Bands the modem reports as supported: 2G GSM 850/900/1800/1900; 3G WCDMA bands 1, 2, 4,
5, 8; 4G LTE bands 1, 2, 3, 4, 5, 7, 12, 17, 28, 66. Nura restricts none of them (the
modem's band preference allows all). Telcel's LTE bands are 4, 7 and 66.

Each mode pinned with `mmcli -m any --set-allowed-modes=<mode>`, then restored to
`--set-allowed-modes='2g|3g|4g' --set-preferred-mode=4g`:

| Mode | Registered on | Signal | Ping 1.1.1.1 | Download |
| --- | --- | --- | --- | --- |
| 4G | LTE band 7 (2600 MHz), EARFCN 2825 | RSRP -98 dBm, RSRQ -8 dB, SNR 23 dB | 10/10, 49 ms avg | 0.9 to 1.65 MB/s |
| 3G | WCDMA 1900 (band 2), UARFCN 9715 | RSSI -61 dBm, Ec/Io -3.5 dB | 10/10, 115 ms avg | 0.49 MB/s |
| 2G | GSM 1900, ARFCN 729 | 81 % | none: packet data detached | none |

2G registers for calls and SMS (circuit-switched attached) but Telcel gives it no packet
data here. LTE band 7 penetrates buildings poorly; this spot has weak reception, so these
are floor values, not the phone's limits.

## Timeline

| Date | Event |
| --- | --- |
| 2026-12-09 | Stock Android checks; `android-sensors.txt` saved |
| 2026-12-09 | Bootloader unlocked with Motorola's code |
| 2026-12-09 | Motorola fastboot: `dtbo_a` ← `dtbo-motorola-river.img`, `boot_a` ← `…-lk2nd.img`; `userdata` refused |
| 2026-12-09 | lk2nd fastboot: `userdata` ← official `20261207-1652-nura-v26.12-phosh-qcom-msm8953.img` (by Alexander); Nura v26.12 boots; touch dead |
| 2026-12-09 | Local copy of the rootfs image edited (sshd symlink); kept as `-edited-20261209`, never flashed |
| 2026-12-09 | Backup of every small partition with `fastboot fetch` from lk2nd (`2026-12-10-fetch`) |
| 2026-12-09 | Debug shell tried (Volume Down at the splash): not entered; this image's ramdisk has no `telnetd` anyway |
| 2026-12-09 | lk2nd fastboot: `userdata` ← `…-sshd.img` (SSH by key enabled); boots; SSH by key works |
| 2026-12-09 | Wi-Fi fixed (NV file), modem fixed (rmtfs `-S a`, persist RFS copy for tqftpserv); IMEI matches; registered on TELCEL LTE. See `fixes/README.md` |
| 2026-12-09 | Mobile data bearer connects but traffic stalls (first SIM: line without a data plan; see the next rows) |
| 2026-12-09 | Wi-Fi joined; internet works |
| 2026-12-09 | Touch fixed: Himax HX83112A at 0x48, patched driver + device tree (fix 4); survives reboot |
| 2026-12-09 | SMS to own number: sent to the network, rejected by the SMS centre (RP cause 21) |
| 2026-12-09 | Second Telcel SIM with data: LTE data works (ping 20/20, HTTPS, 5 MB at 1.65 MB/s). The earlier stall was the first line having no data plan |
| 2026-12-09 | SMS to own number sent and received (Chatty); call to *264 connected (no audio) |
| 2026-12-09 | 2G/3G/4G each tested; see Network |
| 2026-12-10 | Patched dtb also installed at `/boot/dtbs/qcom/` (stock kept as `.orig`) so package upgrades cannot revert touch |
| 2026-12-10 | Testing Luca Weiss's HX83112A series v1: his module (`2de9ee34`) and a dtb without `l10` always-on (`8f7e06e1`) installed in `updates/` and both dtb paths; clean probe. `river-apply-fixes.sh --check` reports fix 4 as different until a version is chosen |
| 2026-12-10 | Luca's series: module reload, suspend/resume (146 s s2idle) and 5 cold boots pass; a probe with the screen off fails silently and is not retried ([log](logs/2026-12-10-hx83112a-luca-v1.txt)) |
| 2026-12-10 | Root filesystem and `/boot` backed up over SSH (`2026-12-10-rootfs`) |
| 2026-12-10 | Session settings for testing without touch; see `fixes/README.md` |
| 2026-12-10 | **Self-built kernel 7.1.3-river1 booted from RAM** through lk2nd `fastboot boot` (debug shell, nothing mounted): fuel gauge, ADC, flash LED and in-tree HX83112A load; torch lights at 100 mA ([log](logs/2026-12-10-river1-testkernel.txt)) |
| 2026-12-10 | Test kernel's modules copied to `/usr/lib/modules/7.1.3-river1-g29dc0087d85a/` (new folder; Nura's untouched) |
| 2026-12-10 | 7.1.3-river1 booted from RAM again, full system: Wi-Fi, modem, GPU, touch; battery 79 % in Phosh, torch button works. The installed kernel is still Nura's 7.1.3-msm8953 |
| 2026-12-10 | 55 min of s2idle on battery (test kernel): no fuel-gauge resting sample, about 54 mV lost ([log](logs/2026-12-10-charging-and-sleep.txt)) |
| 2026-12-10 | Charger registers read: charging is disabled under Linux; Motorola's fastboot charges |
| 2026-12-10 | lk2nd built with `LK2ND_FORCE_FASTBOOT=1` started from RAM out of Motorola's fastboot: hands-free way into lk2nd's fastboot. `fastboot continue` booted Nura's own kernel, which is what runs now |
| 2026-12-10 | Put in Motorola's fastboot to charge (battery 4.045 V at rest); booted back into Nura after about a minute, 4.049 V, so no real charge yet |
| 2026-12-10 | In Motorola's fastboot again to charge (4.046 V at rest when entering). Leave for an hour or more; back with `fastboot reboot`. The Power key there selects START and boots |
| 2026-12-10 | Back from 95 min in Motorola's fastboot (`fastboot reboot`): battery rests at 4.092 V, charging had finished ("Battery OK"). Full for the bootloader is about 80 % of the cell's design capacity (4.20 V float; the cell allows 4.40 V) |
| 2026-12-10 | Touch version decided: Luca Weiss's series stays installed (nothing changed on the phone; artifact and source names swapped on the desktop; `--check` reports four fixes present) |
| 2026-12-10 | Test kernel's modules copied to `/usr/lib/modules/7.1.3-river3-g0c16db04294b/` (new folder); 7.1.3-river3 booted from RAM without keys |
| 2026-12-10 | Sleep current measured: about 30.6 mA in s2idle ([log](logs/2026-12-10-river3-sleep-current.txt)) |
| 2026-12-10 evening | Module folders for test kernels river4-8 copied to `/usr/lib/modules/` (new folders). river4 booted from RAM: haptics chip identified, AW8691 at i2c_2 0x5B ([log](logs/2026-12-10-river4-haptics-id.txt)) |
| 2026-12-10 evening | river7 booted from RAM: touch as a panel follower works, including a load with the screen off ([log](logs/2026-12-10-river7-touch-follower.txt)) |
| 2026-12-10 evening | river5 booted from RAM: spi_7 (GPIO 135-138) probes from Linux, no reset ([log](logs/2026-12-10-river5-spi7-bus.txt)) |
| 2026-12-10 evening | river6 booted from RAM: SLIMbus controller up, talks to the ADSP; the CS47L35 codec answers on SLIMbus (logical address 0x8a) ([log](logs/2026-12-10-river6-slimbus.txt)) |
| 2026-12-11 | river9 under its approval sheet: codec over SPI, SLIMbus, sound card; tone capture and playback loopback pass ([log](logs/2026-12-11-river9-audio.txt)) |
| 2026-12-11 | Packages installed with Alexander's yes: `v4l-utils` 1.32.0-r1 (with `v4l-utils-libs`), `libcamera-tools` (with `gtest`), for camera tests (`media-ctl`, `v4l2-ctl`, `cam`) |
| 2026-12-11 | river12, river13, river16 under approved sheets: camera platform up; front and depth sensors answer ([log](logs/2026-12-11-camera-sheets.txt)) |
| 2026-12-11 | river15 under its sheet: GPIO 20-23 claimed from Linux without a fault; ADSP unaffected after 5 min ([log](logs/2026-12-11-river15-pin-claim.txt)) |
| 2026-12-11 | river9b under its sheet: the river9 playback hang is fixed (several files in one call, 20 + 10 separate starts, no -11), no start click above the line-in noise; a first run stopped on a too-short recording and was rerun with a yes ([log](logs/2026-12-11-river9b-audio.txt)) |
| 2026-12-11 | river17b under its sheet: the main camera OV12A10 binds, links to CSIPHY1 and takes its 720p format; streaming fails (CSIPHY1 timer clock stuck off, EBUSY), stopped and back on Nura's kernel ([log](logs/2026-12-11-river17b-main-camera.txt)) |
| 2026-12-11 | river17c under its sheet: **first camera frame**: the main camera OV12A10 streams 720p RAW10 after the tissot PHY-timer clock fix ([log](logs/2026-12-11-river17c-main-camera.txt)) |
| 2026-12-11 | river18 under its sheet: **the rotation sensor answers** (LSM6DSM, WHO_AM_I accepted over bit-banged SPI on GPIO 20-23); accelerometer reads 1 g; flat and upright reads give the mount matrix (chip turned 180 deg about Y); ADSP unaffected ([log](logs/2026-12-11-river18-imu.txt)) |
| 2026-12-11 | river19b Part A: mount matrix in place, iio-sensor-proxy sees the accelerometer ("face-up" lying screen up) ([log](logs/2026-12-11-river19b-rotation.txt)) |
| 2026-12-11 | river20: **front camera frame** (8 MP, a real scene); depth camera streams correctly sized sensor data (lens on the desk, scene unseen); stopped on an over-broad clock criterion ([log](logs/2026-12-11-river20-front-depth.txt)) |
| 2026-12-11 | river21b (combined kernel): audio, three cameras and IMU come up by themselves, volume capped at 120 by the kernel; run 2: **audio, main and front camera captures and the rotation sensor all pass on the one kernel** ([log](logs/2026-12-11-river21b-combined.txt)) |
| 2026-12-11 | Installed with a yes: the headphone UCM2 profile (`/usr/share/alsa/ucm2/Motorola/river`, `conf.d/river`) and `user` added to group `video` ([fixes](fixes/README.md)) |
| 2026-12-11 | river21b second session: **sound through PipeWire** with the UCM profile (100 % = raw 120, the ceiling; 150 % stays at 120) and **three cameras through libcamera** as the user ([log](logs/2026-12-11-river21b-pipewire-libcamera.txt)) |
| 2026-12-11 | river22: mic supply and bias come up as on stock (registers), but **the mics record no sound** (converter noise only, music playing, cable in or out); tap test next ([log](logs/2026-12-11-river22-mics.txt)) |
| 2026-12-11 | river23 part A: **the loudspeaker amplifier answers** (CS35L41 rev B0), boost configured to Motorola's parts, caps in place, nothing routed ([log](logs/2026-12-11-river23-amp-probe.txt)) |
| 2026-12-11 | river23 part B with Alexander: **first loudspeaker sound** (CS35L41, no firmware), clean, at the kernel cap; quiet as expected at -20 dBFS ([log](logs/2026-12-11-river23-first-sound.txt)) |
| 2026-12-12 | Android trip go/no-go, read only: Motorola fastboot `slot-successful:_a` Yes, `slot-bootable:_a` Yes, `slot-retry-count:_a` 6, `slot-successful:_b` No, `slot-retry-count:_b` 0, `max-download-size` 512 MB; lk2nd `max-download-size`/`max-fetch-size` 0x1fe00000. Partition backup `2026-12-12-fetch` |
| 2026-12-11 | **Left Nura for stock Android** (plan `devices/river-android`): `erase userdata` OKAY (run first, by hand, while flash.sh had refused on a size-parsing bug: Motorola pads `partition-size` to 16 hex digits; fixed in `scripts/lib.sh`, test added); then `dtbo_a` and `boot_a` <- stock QPUS30.52-16-2-13 (OKAY; "Image signed with key bad key" is the unlocked-bootloader note); `current-slot` a; reboot into Android's first boot. Way back: `devices/river-return` with the restore image |
| 2026-12-11 | Stock Android rooted: Magisk v30.7-patched -2-13 boot image (`images/river/tools/boot-13-magisk-v30.7.img`) flashed to `boot_a` after its RAM boot fell into recovery. **Android harvest** run `backups/river/2026-12-12-android-harvest-2` (U0, one prompted sitting, U1 final; 1069 files, sums checked). **All three mics record under Android** (primary = bottom, secondary = top, tertiary = back; same inputs and bias as river22; Android adds the ISRC2 decimator and re-locks FLL1 during capture). Magnet step s08 recorded no field data (no app had the magnetometer on; the touches in it are the magnets on the screen), but the MMC5603NJ reported about 725 µT around the camera steps against about 52 µT on 2026-12-09: it answers, and the strong magnet likely left a hard-iron offset (or was near). Skipped by decision: calls, headset mic (no 4-pole headset), earpiece, sleep test |
| 2026-12-11 | **Back on Nura** (plan `devices/river-return`, run with a yes): `dtbo_a` <- dtbo-motorola-river, `boot_a` <- lk2nd, reboot (lk2nd opened its fastboot by itself), `userdata` <- the 2026-12-11 restore image, reboot (all OKAY, 392 s). Nura v26.12 boots, root 48.7 GB, Wi-Fi up, fixes 1-4 present, module folders river1..river23 back. Modem: `sim-missing` (no SIM in the phone). Fresh fetch `2026-12-12-fetch-2`; the restore image's link under `images/` removed (the copy in `backups/` stays) |
| 2026-12-11 | river25 under its sheet: the codec gets its 32 kHz MCLK2 from PM8953 GPIO6 (dtest3, as on stock; the pin toggles). **The three mics record under Linux**: bias on 26-29 dB above bias off, background music visible as a bass line and confirmed by Alexander by ear; chip registers equal stock ([log](logs/2026-12-12-river25-mics.txt), [analysis](../../docs/research/river-mics-android-vs-linux-2026-12-11.md)). Missed stop condition: the usual "FLL1: Timed out waiting for lock" at card bind, found after the run |
| 2026-12-11 | river26 (everything that passed in one kernel, card and amplifier loading at boot) under its sheet: the mic profile `ucm-drafts/mics-v2` (from a copy in /tmp, not installed) records Bottom, Top and Back microphones with only their own biases on; amplifier off throughout; FLL1 message once at card bind, no other error ([log](logs/2026-12-12-river26.txt)). Top mic 0.4 dB under the sheet's level criterion in a quieter room |
| 2026-12-12 | **river26 is the default kernel** (decision G3, option 2, [plan and outcome](approvals/river26-daily.md)): `/boot/river26/` (kernel, initramfs, dtb), `extlinux.conf` default river26 with Nura's own entry kept (`extlinux.conf.nura` backup), mic profile installed. Recovery drill first (Nura's kernel from a RAM image). Boots in 39 s: headphones and three mics in PipeWire, amplifier off |
| 2026-12-12 | Mic-to-hole check through PipeWire with Alexander (spoken label + puff at each hole): bottom = IN1L, top = IN2L, back = IN2R, as the profile names them (moderate confidence) ([log](logs/2026-12-12-river26-mic-holes.txt)). The 200.7 Hz line on the back mic is most likely desk vibration (it fades when the phone is lifted) |
| 2026-12-12 | Loudspeaker at the caps (digital 0 dB, analog 8.5 dB) with louder signals: 997 Hz bursts at -14, -10, -6, -3 dBFS all clean by ear, no amp error ([log](logs/2026-12-12-river26-speaker.txt)) |
| 2026-12-12 | Loudspeaker self-measured by the phone's own mics: clean to full scale at the caps, 20 s pink noise steady ([log](logs/2026-12-12-river26-spk-selftest.txt)). **Speaker added to the installed audio profile** (mics-spk): PulseAudio volume steps clean to 100 %, Speaker/Headphones switching turns the amp on/off; Headphones stays default ([log](logs/2026-12-12-river26-speaker-profile.txt)) |
| 2026-12-12 | river27 from RAM: **earpiece plays** (self-measured, clean to its -12 dB cap), **compass reads** (MMC5603, no reset; hard-iron offset from the magnets), **vibration buzzes** (Alexander nearby, fresh yes; heard by the mics, stops on time) ([log](logs/2026-12-12-river27.txt)) |
| 2026-12-12 | **river29 is the default kernel** ([plan and outcome](approvals/river29-daily.md)): river26 + earpiece cap, vibration driver, compass, light/proximity chip, board thermistors. `/boot/river29/`, `extlinux.conf` default river29 with river26 and Nura kept (`extlinux.conf.river26` backup). Boots in under 40 s, everything loads by itself, amplifier off, no failed units. Overnight before it: river26 7 h stable on USB power, no errors, never suspended ([log](logs/2026-12-12-river26-sleep.txt)) |
| 2026-12-12 | river30 from RAM ([sheet](approvals/river30.md)): **FM receiver works under Linux**: the Wi-Fi/BT firmware offers `APPS_FM`; enable, tune, RSSI and seek from userspace (seek found 91.3 MHz at -82); no effect on Wi-Fi/BT ([log](logs/2026-12-12-river30-fm.txt)). Gauge follow-current: 77 % at boot, steady on USB. Back on river29. Earlier the same day: earpiece profile, Phosh vibration rule, proximity level installed; flash strobe passes; 25 old module folders removed ([sheet](approvals/river29-quickwins.md)) |
| 2026-12-12 | river31 from RAM ([sheet](approvals/river31.md)): **FM radio plays under Linux**: new INT_FM_TX DSP port records the FM core's audio; La Z (107.3 MHz) recorded through earphones as antenna and heard by Alexander. Reception weak (stations near the noise floor); the antenna setting persists until reboot. Back on river29 |
| 2026-12-12 | FM test outdoors, phone unplugged, controlled over Wi-Fi ([sheet](approvals/river31-outdoor.md)): first run of the battery watchdog; **La Z 107.3 received with RDS lock (SINR 18), 95.9 at SINR 29 in stereo**, all recorded cleanly ([log](logs/2026-12-12-river31-fm-outdoor.txt)). Back on river29 |
| 2026-12-12 | **Live FM radio on the loudspeaker** under Linux (river31 from RAM, [sheet](approvals/river31-live.md)): La Z, 97.7 and 91.3 played live, stereo with RDS, earphones as antenna; Alexander: "All 3 sound great" ([log](logs/2026-12-12-river31-fm-live.txt)). Back on river29 |
| 2026-12-12 | `river-radio` tune/seek tool tested on river31 at the desk ([sheet](approvals/river31-radio.md)): start, tune, seek up and down, status, stop with full cleanup; heard on the loudspeaker. FM marked done; next for FM is a kernel radio driver ([worklist](worklist.md)) |
| 2026-12-12 | riverX02 desk run ([sheet](approvals/riverX02.md)): lazy power-on, compliance 48/48, settle 0 works, injected RDS decodes; stopped at the concurrency step when the firmware stalled under rapid power cycling; four driver fixes found for riverX03; no RDS indoors. Back on river29 |
| 2026-12-13 | [riverX03 desk test](logs/2026-12-13-riverX03-desk.txt) from RAM. New module directory installed, 48/48 compliance, tune, seek and injected RDS passed. Single-loss recovery and active suspend refusal passed on repeat. Idle suspend warned in irq_madera. 97.7 MHz audible on the loudspeaker. |
| 2026-12-13 | [riverX04 suspend test](logs/2026-12-13-riverX04-suspend.txt) from RAM with new modules. Two idle RTC wakes without the Madera warning, 48/48 compliance, active FM refused suspend, 97.7 MHz audible on the speaker after wake. Back on river29. |
| 2026-12-13 | [X04 FM disconnect](logs/2026-12-13-riverX04-unbind.txt) released the reader, but re-enable timed out. [X05](logs/2026-12-13-riverX05-unbind.txt) installed its test modules and tuned. A repeat at 87.5 MHz passed unbind, rebind, retune at 97.7 MHz and 48/48 compliance. |
| 2026-12-13 | [X05 WCNSS restart](logs/2026-12-13-riverX05-wcnss.txt) stopped in Wi-Fi teardown; river29 recovered. riverX06 from RAM: [packed RDS](logs/2026-12-13-riverX06-rds.txt) decoded on two stations, and a [WCNSS restart with Wi-Fi down](logs/2026-12-13-riverX06-wcnss.txt) passed with retune and 48/48 compliance. Back on river29 |
| 2026-12-14 | [X06 RDS text check](logs/2026-12-14-riverX06-rds-text.txt) from RAM: 7 programme-service and 29 RadioText updates on 97.7 MHz; the client left its raw queue unread (593 FIFO overruns), fixed in the client. Back on river29 |
| 2026-12-14 | Charger-disabled river29 RAM images (charger module excluded) reach SSH. PMI632 watchdog observer v1, v2 and v3, each with Alexander's yes and one USB cable cycle: no bark seen; watchdog control restored to `00`, charge enable stayed clear ([record](approvals/river29-watchdog-short.md#earlier-runs-2026-12-14-and-2026-12-15)) ([log](logs/2026-12-14-river29-watchdog.txt)) |
| 2026-12-15 | [Standing development authorization](approvals/README.md) for routine River work |
| 2026-12-15 | Watchdog observer v4 (charger-disabled RAM image, charge enable clear): the first attempt saw no cable cycle; the retry counted one bark IRQ 129.372 s after reconnect. Control restored to `00`, bark IRQ masked. Hardware bite and current cutoff not verified ([log](logs/2026-12-15-river29-watchdog-and-pulses.txt)) |
| 2026-12-15 | **First supervised charging pulses under Linux**, from a RAM-booted trial image (`oops=panic`) and trial charger module, Alexander at the phone. A first preflight stopped before module load (`panic_on_oops` 0, battery discharging). Then two pulses of 298-360 mA: the manual stop and the 20 s confirmation timeout both cleared charge enable; after unload all 25 saved registers matched preflight. Back on river29, which still never charges. Hardware cutoff, thermal protection, termination and recharge remain open ([record](approvals/river29-charging-pulses.md)) ([log](logs/2026-12-15-river29-watchdog-and-pulses.txt)) |
| 2026-12-15 | Trace calibration on one more manual pulse (up to 358 mA): one enable and one disable write 7.196 s apart, no dropped events; the first gauge sample after the disable still read 358 mA (gauge latency) |
| 2026-12-16 | Touch unbound after a restart; waking the panel and binding again restored it (confirmed by Alexander). **`river-touch-recover` service and script installed** on river29 ([fixes](fixes/README.md#river29-touchscreen-recovery-2026-12-16)); recovery after a real failed probe not yet seen |
| 2026-12-17 | river29-touch-gauge test kernel from RAM (river29 plus the touch panel follower and gauge current tracking, charger compiled out; named outside the riverX series): ten RAM boots passed across the control and successive image revisions (not a ten-boot soak of one image), touch and the River sound card registered, no failed services. **The gauge counter moves** (-458 uAh in one short window); the percentage still stays frozen ([log](logs/2026-12-17-touch-gauge.txt)) |
| 2026-12-17 | In Motorola's fastboot to charge: 3.99 V before, 4.076 V on return to river29 |
| 2026-12-17 | RTC suspend checks on USB power: `rtcwake -m freeze` for 15 s (touch-gauge) and 120 s (gap-gauge-1 revision); suspend count 0 to 1 each time, the gauge counted the sleep, touch and sound card present after wake. Unplugged drain not measured ([log](logs/2026-12-17-touch-gauge.txt)) |
| 2026-12-17 | On the touch-gauge image with full modules temporarily mounted from `/tmp` (nothing installed changed): all three cameras delivered 12 viewfinder frames each in `cam`; accelerometer, gyroscope, compass and light/proximity enumerated in IIO; Bluetooth HCI appeared. No pairing ([log](logs/2026-12-17-cameras-sensors.txt)) |
| 2026-12-17 | **TF card (microSD) erased with Alexander's authorization** (it held earlier tests) and repartitioned: one ext4 partition with a Debian trixie arm64 test root. No eMMC partition written. Under the touch-gauge test kernel from RAM, Debian reached multi-user and **returned to river29 by itself**; the first attempt needed a Power-key restart (test timer bug, fixed). A firmware subset (ADSP, WCNSS, Venus, GPU; no NV or calibration files) copied to the card; on the next boot WCNSS and ADSP ran, the modem stayed offline and no WLAN interface appeared. Output-only USB status service; no login configured. The SD and eMMC `mmcblk` numbers swap between boots |
| 2026-12-17 | Plasma Mobile package root staged on the card; a nested smoke test under Phosh with software rendering only, no native session. **Decision: Plasma evaluation dropped (Phosh stays), Mobian paused** ([feature roadmap](../../docs/feature-roadmap.md)) |
| 2026-12-17 | X06 RDS retest on 97.7 MHz at -98 dBm: no groups arrived, inconclusive. Battery guard `scripts/river-batt-guard.sh` fixed (no-USB from the USB ADC alone; powers off when blind or hot on battery); host tests and a dry run on river29 pass |
| 2026-12-18 | Watchdog short-bark on the charger-disabled test image from RAM ([record](approvals/river29-watchdog-short.md)): bark 16.4 s after arming with USB present; every register restored; river29 then read `1042 00`, `1615 00`, `1651 00`, `1653 8f`. Sitting 1 on the touch-gauge image: touch works after a suspend (one and two fingers) |
| 2026-12-18 | Two unattended unplugged runs on the touch-gauge image from RAM ([record](approvals/touch-gauge-unplugged-run.md)), guard running, no trip. Second run (gauge resume fix): nine timed 540 s sleeps all woke on time; the kernel booked about 51 mA asleep with Wi-Fi on or off, against about 84 mA booked in the first run (unexplained, open); awake with the screen off about 72 mA (Wi-Fi off) and 78 mA (Wi-Fi on); kernel counter within 2-6 % of a 1 s current log, no re-anchor ([log](logs/2026-12-18-unplugged-and-handson.txt)) |
| 2026-12-18 | Hands-on checks on river29 ([log](logs/2026-12-18-unplugged-and-handson.txt)): **Bluetooth audio works** (headphones paired, three tones heard, pairing removed); **earpiece clear at the ear** (three tones, round A and B); all three microphones record speech; headphone sound stops on unplug and returns at the same level, jack detection static (not ported); the two-press Power-key wake did not happen (3 of 3 rounds). **Proximity does not respond** (97-107 counts covered, uncovered and with a hand at 3 cm, while light read 0 when covered). **The accelerometer follows the turns but Phosh never rotated the screen.** Compass inconclusive: iron and magnets near the desk; to repeat elsewhere |
| 2026-12-18 | **USB OTG works** through a bus-powered USB-C hub (its power-delivery and Ethernet ports empty; [record](approvals/river29-otg-host.md)): the phone became host and source, 5.02 V out, flash drive enumerated and a 16 MiB raw read passed on both plugs, 260-377 mA from the battery across both runs, no over-current; back to device mode on the PC cable. A second run with the plug turned over: **both plug sides work** |
| 2026-12-18 | Sitting 6 at the desk on river29 ([record](approvals/river29-desk2.md), [log](logs/2026-12-18-unplugged-and-handson.txt)): **a USB keyboard and a USB mouse work through the hub**; Ethernet through the hub not passed (`r8152` bound, link 1000 full, DHCP address and gateway, but the download through it failed with "host unreachable"; cause under investigation; the round's gateway ping went to `0.0.0.1` by a pattern bug; "Hub Ethernet" profile not created); hub draw up to about 920 mA (median 586 mA), near the 1 A limit. **Volume keys work in Phosh**; music moves between speaker and headphones; **microSD hot remove and insert works**. **Bluetooth keyboard paired, trusted and kept**: typing and its touchpad work, it reconnects by itself in 13 s after an off/on |
| 2026-12-18 | Ethernet retry through the hub, wired network only ([record](approvals/river29-desk2.md), [log](logs/2026-12-18-unplugged-and-handson.txt)): **Ethernet works**: gateway ping 5/5, 4 MB through the wired port in 0.42 s, route to the PC stayed on Wi-Fi; the first run's failure came from the round (it pinged `0.0.0.1`). A **"Hub Ethernet" profile is kept** for daily use (autoconnect when the hub with a cable is plugged in) |
| 2026-12-18 | All 58 partitions fetched again (`2026-12-19-fetch`, read only; modem and calibration partitions equal to the last fetch of 12-12), then a 40 min charge in Motorola's fastboot: 3.98 V to 4.07 V. Rehearsals only: charger timer test with charging off ([record](approvals/river29-watchdog-bite.md)) and a long unplugged run ([record](approvals/river29-long-unplugged-run.md)). Candidate kernel riverX07 built, not booted ([record](approvals/riverX07.md)) |
| 2026-12-19 | Long unplugged run on river29 as carried ([record](approvals/river29-long-unplugged-run.md)): 8.45 h, 50 of 50 timed sleeps, no guard trip, 4.097 V to 3.963 V. Asleep 30.4 mA by the gauge, no climb; the rest voltage gives about 48 mA at 3000 mAh, so the cross-check failed (cell capacity or gauge scale, open). Afterwards, read only: rotation diagnosis (lock screen up since the session start, rotation lock on), upgrade check (kernel package not held, 19 updates pending, none a kernel), root filesystem backup `2026-12-19-rootfs` |
| 2026-12-19 | riverX08 from RAM ([record](approvals/riverX08.md)), face down, no hands: **the proximity emitter had no supply under Linux; with `pm8953_l10` on, the reading rises from 103 to 780 and follows the drive current.** Covered against uncovered still needs hands |
| 2026-12-19 | riverX07, the next daily candidate, from RAM, two hands-free runs ([record](approvals/riverX07.md#outcome)). First run stopped by a hang during a restart, an older fault also seen on river29 ([worklist](worklist.md#shutdown-hang)). Second run: 11 boots, 20 display cycles, four timed sleeps, caps and FM driver passed; the FM recording missed the script's limit because of a click in the silence sample and is good by analysis |
| 2026-12-19 | riverX09 from RAM ([record](approvals/riverX09.md#outcome)): **the kernel sees the plug in the headphone jack**, with stock's register value; one register check unusable, plug moves by hand open |
| 2026-12-19 | riverX10 from RAM ([record](approvals/riverX10.md#outcome)): **short vibrations start about 8 dB stronger** with stock's boost voltage, long ones unchanged; the first run was unusable because the test image lacked the microphone supply |
| 2026-12-19 | Shutdown comparison: 81 restarts into Motorola's fastboot in 69 minutes, riverX07 from RAM and the installed river29 in turn, **no hang on either** ([worklist](worklist.md#shutdown-hang)). The rare hang stays unexplained |
| 2026-12-20 | **riverX07 passed a 10-hour endurance run** from RAM on USB ([record](approvals/riverX07.md#outcome)): 16 boots, 64 timed sleeps, 320 screen cycles, 16 clean restarts into fastboot, no failed check. A first run on 12-19 ended after 225 minutes when a restart hung. Not installed; river29 stays the daily kernel |
| 2026-12-20 | riverX11 from RAM ([record](approvals/riverX11.md#outcome)), phone screen down: silent gates passed; the sound check stopped itself at today's level (997 Hz 1.5 dB short), so nothing louder was played |
| 2026-12-20 | **riverX12 = riverX07 plus one gauge fix** ([record](approvals/riverX12.md#outcome)): found why long sleeps on the cable looked measured, fixed it, full acceptance run passed from RAM. Not installed. Before it, 60 min of charging in Motorola's fastboot: 4.08 V to 4.10 V |
| 2026-12-20 | **Charging step 1, charging off** ([record](approvals/river29-watchdog-bite.md#outcome)): the charger timer restarts when the kernel confirms in time; when it runs out, no reset and no register change. riverX12 from RAM: 126 min of endurance with one restart hang, touch and speaker by hand passed, chosen as the next daily candidate |
| 2026-12-20 | Short unplugged run of riverX12 (45 min, 5 of 5 sleeps on time, about 51 mA asleep, gauge errors 0) and the **bad-boot drill passed** ([record](approvals/river-bad-boot-drill.md#outcome)): lk2nd stopped in its own fastboot by itself; river29 back with its menu unchanged |
| 2026-12-20 | **riverX12 installed as the daily kernel** ([record](approvals/riverX12-daily.md#outcome)): lk2nd menu riverX12, river29, postmarketOS; every check passed from RAM and from the disk. river29 stays second; undo with `build/roadmap/install-x12/install.sh undo`. Writes only to `/boot` and `/usr/lib/modules`, nothing flashed |
| 2026-12-20 | **Charging step 2, cutoff with a charging pulse, two tries, both ABORTED before the bark** ([record](approvals/river29-watchdog-cutoff.md)): first at 0.53 s (202 mA from the battery at the start), second at 5.05 s after 380-453 mA into the battery (the charger paused and restarted its input). Charging off verified and settings restored both times |
| 2026-12-21 | Long unplugged run on riverX12 ran the rehearsal schedule by mistake, so it does not count as standby ([record](approvals/riverX12-daily.md#trial-period)): 8.96 h, 1152 sleeps, no guard trip, 4.097 V to 3.878 V at rest. Desk fact-check of the cutoff tries: the same short input dropouts also come with charging off, so a read-only dropout test comes before the next pulse. Backups `2026-12-20-rootfs` and `2026-12-21-fetch` copied to the second disk |
| 2026-12-21 | **Why the charging pulses stopped: reading the USB input voltage ADC restarts the charger's input** ([record](approvals/river29-watchdog-cutoff.md#runs-a-and-b-2026-12-21)): 278 of 278 dropouts in six read-only rounds came right after such a read, none without. Pulse tools reworked and rehearsed without charging. [riverX13](approvals/riverX13.md) (riverX12 plus the charger driver, 300 mA) ran from RAM: same as riverX12 in every check, and its driver wrote nothing while unarmed |
| 2026-12-23 | Battery found nearly empty (3.446 V at rest, 1 %) after a sleep blocker without a release kept the phone awake on battery while the PC was off ([record](approvals/riverX12-daily.md#trial-period)). Blocker replaced by one that follows USB power ([fixes](fixes/README.md#temporary-stay-awake-on-the-pc-cable-2026-12-21)) |
| 2026-12-23 | Restart test ([record](approvals/river29-charge-reset.md)) and safety stops ([record](approvals/river29-charge-stops.md)) updated and rehearsed on the phone without charging: both passed, settings unchanged. First version of the [automatic charge control](../../docs/research/river-charge-controller-design.md) written, tested on the PC only |
| 2026-12-23 | **Charging step 2 passed: the charger chip cuts the battery current by itself** ([record](approvals/river29-watchdog-cutoff.md#runs-of-2026-12-23)), twice, 8.4 to 8.6 s after its timer's bark. Then **the first long charge under Linux** ([record](approvals/riverX13.md#outcome-of-run-3-2026-12-23)): riverX13 from RAM, 58 min at about 292 mA, 3.814 V to 3.889 V at rest, no stop; back on riverX12 with charging off. Before it, about 3.5 h in Motorola's fastboot: 3.444 V to 3.847 V |
| 2026-12-23 | **Charging steps 3 and 4 passed**, short charges at 291 mA from RAM images: charging was off after a crash and after a restart ([record](approvals/river29-charge-reset.md#outcome-of-2026-12-23)); the driver stopped the charge at the cable pull, above a lowered voltage limit and above a lowered temperature limit ([record](approvals/river29-charge-stops.md#outcome-of-2026-12-23)). Back on riverX12, charging off, settings as before; then 45 min in Motorola's fastboot, 3.829 V to 3.891 V |
| 2026-12-23 | First run of the charge controller on riverX12, **without charging**: passed ([record](approvals/riverX13-controller.md#step-1-2026-12-23)). Nothing installed |
| 2026-12-24 | Charge controller without charging: cable out and back recognised ([record](approvals/riverX13-controller.md#step-2-2026-12-24)). Charge to the ceiling [rehearsed](approvals/riverX13-ceiling.md) from RAM without the driver: passed, back on riverX12 with charging off |
| 2026-12-24 | Test kernel riverX14 from RAM (riverX12 with the proximity supply, headphone plug detection and the stronger vibration together): hands-free acceptance passed, 11 stages, volume caps unchanged ([record](approvals/riverX14.md#outcome)). Back on riverX12, nothing installed; the hand checks are pending |
| 2026-12-24 | Low-battery guard, part without hands: passed on riverX12 ([page](../../docs/research/river-lowbatt-short-trial.md)). The microSD card's test root of 2026-12-17 was backed up (`build/mobian/card-backup`) and replaced by the Mobian root, read back equal and checked ([page](../../docs/research/river-mobian-port.md)); it has not been started. Internal storage unchanged |
| 2026-12-24 | [Everyday apps](approvals/river-apps.md) installed on riverX12: 35 Alpine packages (recorder, notes, terminal, video, tuner, translator, song finder, `iw`, `tmux`), none upgraded or removed. Kernel package held at 7.1.3-r2; copy of the boot menu as `extlinux.conf.riverX12`; menu unchanged, no restart. Backup `2026-12-24-rootfs` taken before, with a second copy. The apps are not opened yet |
| 2026-12-24 | Everyday apps installed on riverX12 by a separate job, no upgrade ([record](approvals/river-apps.md)). Charging from RAM images with nobody at the phone: rehearsal passed, **charging was off after an emergency restart with the cable left in**, and **the charger chip cut the current by itself under the real driver** ([record](approvals/riverX13-controller-charge.md)) |
| 2026-12-24 | **First automatic charge under Linux**, riverX13 from RAM: the controller started by itself at 3.897 V at rest, charged 439 mAh in 91 min at about 293 mA and stopped by itself at a reading of 4.190 V; battery at most 28.7 °C. Not passed as a whole: it began a new charge 11 min later, which the watcher ended. Restart point lowered to 4.030 V ([record](approvals/riverX13-controller-charge.md#the-first-automatic-charge)). Back on riverX12, charging off, 4.077 V |
| 2026-12-24 | **Automatic charge under Linux passed**, riverX13 from RAM, corrected controller: from 4.007 V at rest, 31 min, 148 mAh, stopped by itself at a reading of 4.190 V and stayed off for 30 min (4.072 V at rest); battery at most 29.1 °C. The restart with the cable left in and the chip's own cutoff passed a second time before it ([record](approvals/riverX13-controller-charge.md#the-second-automatic-charge-passed)). Between the two charges the battery was emptied by 125 mAh with processor load. Back on riverX12, nothing installed |
| 2026-12-24 | [Unplug and replug kit](approvals/riverX13-replug.md) rehearsed on riverX13 from RAM, driver unarmed: passed. Before it the battery was emptied by 90 mAh. Test kernel [riverX15](approvals/riverX15.md) (riverX14 plus charger and battery display fix) built, not yet run. Back on riverX12, charging off, 4.015 V |
| 2026-12-24 | [FM radio app](approvals/river-apps.md#fm-radio-trial) installed on riverX12 with two small packages: it plays, and the sound settings come back after Stop and after killing the app, its driver helper, or app and sound together. **Open: the sound is about 20 dB weaker than in the acceptance recording**, already in the phone's digital signal and the same with the lab tool, so not the app; probably reception. No restart |
| 2026-12-24 | All everyday apps opened on riverX12 ([record](approvals/river-apps.md#all-installed-apps-opened-2026-12-24)). **The Camera app works with all three cameras**, main camera video at about 23 frames per second. Sound Recorder records. Video does not play by default: the hardware H.264 decoder freezes it, the software decoder works in Video Player; Clapper has a second fault |
| 2026-12-24 | Five adapted apps installed on riverX12 and tried without hands: Wi-Fi analyzer, network scan, level, sound meter, pedometer ([record](approvals/river-apps.md#five-adapted-apps-2026-12-24)). All work; no packages, no restart. Motion sensor rate now 416 Hz |
| 2026-12-24 | **Unplug and replug during an automatic charge passed**, riverX13 from RAM: charging went off within 1 s of the pull, stayed off without the cable, and started again by itself 133 s after the replug ([record](approvals/riverX13-replug.md)). Back on riverX12, charging off, 4.021 V, nothing installed |
| 2026-12-24 | **Checks by hand on riverX14 from RAM passed** ([record](approvals/riverX14.md#outcome)): headphone plug seen in 8 of 8 moves, the stronger vibration felt in 4 of 4 pairs, the screen follows every turn, proximity sees a hand above the glass (240 free, over 900 near; the installed level of 150 must rise to about 500 with that kernel). A hand right on the glass is open. Back on riverX12, charging off, 4.012 V |
| 2026-12-24 | **Low-battery guard switched the phone off cleanly** on riverX12, with the limit raised for the test and the cable out ([page](../../docs/research/river-lowbatt-short-trial.md)). Not installed. 3.99 V, charging off |
| 2026-12-24 | **Mobian with Phosh started from the microSD card** with riverX12's kernel from RAM ([result](../../docs/research/river-mobian-port.md#first-start-2026-12-24)): touch, keyboard, rotation, Wi-Fi and Bluetooth scans, headphone sound and all three cameras work after small fixes on the card. Internal storage read-only throughout |
| 2026-12-24 | [riverX15](approvals/riverX15.md#outcome) (all hardware fixes, charger and battery display in one kernel) passed its hands-free acceptance from RAM, all 12 stages, charger never armed. Back on riverX12, charging off, 4.004 V |
| 2026-12-24 | **Video plays on riverX12** ([fix](../../docs/guides/phone-apps.md#video-playback)): Clapper and Video Player show 1080p at about 30 frames per second. Four small files under `/usr/local`; no package, boot file or kernel changed |
| 2026-12-24 | **Automatic charge on riverX15 passed**, from RAM ([record](approvals/riverX15-controller-charge.md)): 4.005 to 4.070 V at rest, 128 mAh in 26 min, own stop at a reading of 4.190 V, off for 30 min after; battery at most 27.4 °C. **The battery status said "Charging" for the first time under Linux.** Back on riverX12, charging off |
| 2026-12-24 | New Mobian image with the [everyday apps](../../docs/research/river-mobian-port.md#everyday-apps-2026-12-24) written to the microSD card, read back equal and checked, then started from RAM: 32 apps ran without a crash; camera picture and radio not tried. Back on riverX15 by itself. Internal storage unchanged |
| 2026-12-24 | **riverX15 installed as the daily kernel** ([record](approvals/riverX15-daily.md#outcome)): lk2nd menu riverX15, riverX12, postmarketOS; every check passed from RAM and from the disk. It adds proximity that sees a hand, headphone plug detection, the stronger vibration and the battery display fix. The charger driver is on the disk and not loaded, so the phone does not charge under Linux yet. The river29 entry is gone from the menu, its files stay |
| 2026-12-24 | **The call sound path opens on riverX16** (riverX15 plus call audio), started once from RAM without a SIM ([record](approvals/riverX16.md#outcome-of-part-a)): the audio processor accepted it 11 of 11 times, also with music, and q6voiced opens and closes it. No real call yet. Back on riverX15, nothing installed |
| 2026-12-24 | **The phone charges by itself under Linux.** Automatic charging installed on riverX15 ([record](approvals/riverX15-charging.md#outcome)): 300 mA from a PC port, starts and stops by itself. Passed: kills, a sleep, a restart and an emergency restart during a charge; charging was off each time the phone came back. Open: the checks by hand (Power held, cable in while asleep, riverX12) and a frozen kernel |
| 2026-12-09 | Decision: the POCO F5 (marble) leaves the lab; the G7 is the development phone |

## Backups

| Folder (under `backups/river/`) | Method | Content |
| --- | --- | --- |
| `2026-12-10-fetch` | `scripts/backup-modem.sh river` from lk2nd fastboot, after the first Nura boot | 58 partitions, 495 MB: everything except `userdata`, `system_*`, `vendor_*`, `oem_*`. Each read twice and identical; `persist` passes `e2fsck -fn`. |
| `2026-12-10-rootfs` | `sudo tar --one-file-system` of `/` and `/boot` over SSH, zstd on the desktop, before the first self-built kernel | 1.59 GB, 145,561 entries, reads back end to end. File-level, taken from the running system: for restoring files, not a partition image. Holds the home folder and network secrets: keep it private. |
| `2026-12-11-stock-vendor-oem` | `sudo dd` of `vendor_a`, `oem_a`, `system_a` over SSH from Nura (read-only), each sum equal to the one taken on the phone (twice) | Stock QPUS30.52-16-2-13 system/vendor/oem: Motorola's shipped audio, touch and haptics modules, mixer files, firmware; the answer key for the Linux drivers |
| `2026-12-11-rootfs` | as `2026-12-10-rootfs`, before the Android trip | 1.97 GB zstd, 169,379 entries (equal to `find -xdev` on the phone); restore source |
| `2026-12-11-restore-image` | built on the desktop (fakeroot, `mke2fs -d`) from the -sshd image's layout and the rootfs copy above | `20261211-nura-river-restore.img`, 10.2 GB, same UUIDs; `e2fsck` clean; flashed to `userdata` by `devices/river-return/flash.conf` |
| `2026-12-12-fetch` | `scripts/backup-modem.sh river` from lk2nd fastboot (RAM boot), before the Android trip | 58 partitions, each read twice; `persist` e2fsck clean; modemst1/2, fsg_a/b, persist, persist2, frp, misc, utags, devinfo byte-identical to `2026-12-10-fetch` |
| `2026-12-12-android-harvest` | earlier harvest run under rooted stock Android 13, U0 only | 116 files, 18 MB; superseded by `2026-12-12-android-harvest-2` |
| `2026-12-12-android-harvest-2` | harvest script under rooted stock Android 13 (U0, one prompted sitting, U1 final) | 1069 files, sums checked, 328 MB; ground truth for the drivers ([notes](../../docs/research/android-ground-truth-2026-12-11.md)) |
| `2026-12-12-fetch-2` | `scripts/backup-modem.sh river` from lk2nd fastboot (RAM boot), after the return from Android | 58 partitions, each read twice. Differs from both pre-trip fetches only in `modemst1`, `modemst2`, `persist`, `persist2`, `utags`, `utagsBackup`, `frp`, `logs` (Android writes these); the pre-trip `2026-12-10-fetch` stays the reference |
| `2026-12-19-fetch` | `scripts/backup-modem.sh river` from lk2nd fastboot (RAM boot), on 2026-12-18 local date | 58 partitions, each read twice, sums verified. `modemst1`, `modemst2`, `persist` and `fsg` equal `2026-12-12-fetch-2` |
| `2026-12-19-rootfs` | `scripts/river-rootfs-backup.sh` over SSH from running river29 | 1.8 GB zstd, 159,762 entries, listing checked. File-level, for restoring files. Holds the home folder and network secrets: keep it private. One copy only |

Truly empty on this phone: `boot_a` past lk2nd, `carrier`, `devinfo`, `dpo`, `fsc`, `metadata`,
`mota`, `msadp`, `padA`, `ssd`, `syscfg`, `vbmeta_a`, `vbmeta_b`. Slot b holds firmware
(`sbl1`, `aboot`, `tz`, `modem`, …) close to slot a's but not byte-identical; `boot_b` and
`dtbo_b` are still the stock Android ones. Nura's `rmtfs` runs read-only (`-r`), so the first
boot did not write `modemst1`/`modemst2`.

## What works

State on 2026-12-18 (dated notes in the rows). "Nura v26.12" is Nura's own kernel 7.1.3-msm8953 with fixes 1-4, still on `/boot` as the
third boot entry; from 2026-12-12 the phone booted **river29** by default ([plan](approvals/river29-daily.md)), and since 2026-12-20 it boots
**riverX15**, riverX12 plus proximity, plug detection, the stronger vibration and [automatic charging](approvals/riverX15-charging.md#outcome) ([record](approvals/riverX15-daily.md#outcome)), with riverX12 second.
The last column describes river29's results unless a row says otherwise. Other test kernels boot from RAM;
each adds only its own module folder under `/usr/lib/modules/` and changes nothing else installed. Plans: [feature roadmap](../../docs/feature-roadmap.md).

| Feature | Stock Android | Nura v26.12 | Test kernels |
| --- | --- | --- | --- |
| Touch | Works | Works (fix 4: Luca Weiss's HX83112A series; a load with the screen off fails silently) | **river29:** own `himax_hx83112b` driver, works. It is not a panel follower: after a restart the chip can stay unbound, handled by `river-touch-recover` (2026-12-16, [fixes](fixes/README.md)). **riverX12, daily since 2026-12-20:** the panel-follower version, which starts the chip with the screen and needs no such recovery ([record](approvals/riverX12-daily.md#outcome)) |
| Display, GPU | Works | Works; brightness control untested | Same |
| USB networking, SSH | | Works (SSH key only) | Same |
| Wi-Fi | Works | Works after fix 1 | Same |
| Mobile data (Telcel) | Works | Works (LTE; 20/20 ping, 5 MB at 1.65 MB/s). Needs a SIM with a data plan | Not repeated on river29: no SIM in the phone since 2026-12-11 |
| SMS | | Works both ways (to own number; incoming lands in Chatty). A line without credit gets RP cause 21 | Not repeated on river29 (no SIM) |
| Calls | | Connect (call to *264 went active); no audio | Not repeated on river29 (no SIM); call audio not built |
| GPS | | Untested: ModemManager offers GPS and XTRA; the modem needs a SIM first ([log](logs/2026-12-10-gps-readiness.txt)) | |
| Audio | Works (all three mics, speaker; harvest 2026-12-11) | None (no codec driver) | **river29, daily:** headphones (capped, PulseAudio volume), **three mics** (bottom IN1L, top IN2L, back IN2R; needed the codec's 32 kHz MCLK2 from PM8953 GPIO6, river25), **loudspeaker** (CS35L41 at written caps, no protection firmware; clean to full scale, self-measured) — all in the installed UCM profile, Headphones default ([mics](logs/2026-12-12-river25-mics.txt), [profile](logs/2026-12-12-river26-speaker-profile.txt)). Earpiece plays in river29 (cap 104, self-measured in river27) and has its own profile, installed 2026-12-12 ([sheet](approvals/river29-quickwins.md)); clear at the ear on 2026-12-18. Not yet: jack detection ([riverX09](approvals/riverX09.md) built, not booted), headset mic, call audio |
| Battery level | Works | None (no gauge driver) | **riverX12, daily:** voltage, current and temperature read (QGauge v1), and the percentage follows the current (`follow_current=1`); not yet compared over a full charge. On river29 the percentage is set at boot and then stays frozen (no resting sample) |
| Charging | Works | **No charging while Linux runs**; charges in Motorola's fastboot (`sudo reboot bootloader`, back with `fastboot reboot`), up to 4.09 V at rest, about 80 % of design | **riverX15, daily: charges by itself from a PC port since 2026-12-24** ([record](approvals/riverX15-charging.md#outcome)), 300 mA, stop at about 75 %; not from wall chargers or a sleeping PC. Before that, from RAM: **a whole automatic charge on 2026-12-24**, started and stopped by the controller at about 75 % ([record](approvals/riverX13-controller-charge.md#the-second-automatic-charge-passed)); a first long charge on 2026-12-23, 58 min at about 292 mA ([riverX13](approvals/riverX13.md#outcome-of-run-3-2026-12-23)). The chip's own cutoff is proven ([record](approvals/river29-watchdog-cutoff.md#runs-of-2026-12-23)). Off after a crash and a restart ([record](approvals/river29-charge-reset.md#outcome-of-2026-12-23)), also with the cable left in; cable, voltage and temperature stops work ([record](approvals/river29-charge-stops.md#outcome-of-2026-12-23)). Unplug and replug while charging works ([record](approvals/riverX13-replug.md)). Open: termination, the checks by hand, wall chargers |
| Torch / flash LED | Works | None | Torch works, including the Phosh button. Timed strobe passed ([log](logs/2026-12-12-river29-strobe.txt)) |
| Vibration | Works | None | **river29, daily:** driver loads at boot (input "aw8691"). **Buzzes under Linux** (river27, 2026-12-12, Alexander nearby): AW8691 via the local AW8695 port (never reads 0x02), 300 ms and 1 s buzzes heard by the mics at 203 Hz, stopped on time ([log](logs/2026-12-12-river27.txt)). feedbackd, which Phosh uses, has had the motor since the udev rule of 2026-12-12 ([sheet](approvals/river29-quickwins.md)); a vibration from Phosh itself is not recorded yet. A stronger start for short vibrations is built, not booted ([riverX10](approvals/riverX10.md)) |
| Suspend | | s2idle; waking needed two Power presses; a plugged cable wakes it | Asleep about 30.6 mA on the lean river3, 84 mA and 51 mA in two runs on the touch-gauge kernel (difference unexplained); river29 as carried: 30.4 mA by the same gauge, steady over 8.45 h, about 1.7 %/h by rest voltage; the two methods disagree by 1.44, scale or cell capacity unchecked ([run](approvals/river29-long-unplugged-run.md)). The SoC never reaches its low-power modes (RPM stats, river3). The two-press wake was not reproduced on river29 (3 of 3 rounds, 2026-12-18) |
| microSD | | Works, UHS SDR104, 74 MB/s read; hot remove and insert works (2026-12-18, river29) | Since 2026-12-17 the card holds a Debian test root (Mobian paused); the SD and eMMC `mmcblk` numbers swap between boots |
| Bluetooth | Works | Controller up (`hci0`); **audio to a paired headphone works** (2026-12-18, river29); **keyboard paired and kept**, typing and its touchpad work, reconnects by itself (2026-12-18) | |
| USB OTG | | **Works** through a bus-powered hub: host mode, 5 V out, flash drive read, both plug sides (2026-12-18); **USB keyboard and mouse through the hub work**; **Ethernet through the hub works** (RTL8153B, 4 MB in 0.42 s; a "Hub Ethernet" profile is kept for daily use); power delivery through the hub untested | |
| Volume and Power keys | Works | Registered; **volume keys work in Phosh** (2026-12-18, river29) | |
| Cameras | Works | None | **river29, daily:** all three stream through libcamera (main OV12A10 720p 30 fps, front S5K4H7 8 MP 25.7 fps, depth S5K5E9 5 MP 7.5-10 fps); real scenes seen from all three (main and front first in river17c/river20; depth too in the river26 night pass, 60 frames). Timed flash strobe passes. Not yet: image-quality check in daylight, a photo from a camera app (Snapshot is installed, not tried, [guide](../../docs/guides/river-camera-app.md)), autofocus, flash with a capture ([night log](logs/2026-12-12-river26-cameras-night.txt)) |
| Accelerometer, gyroscope, magnetometer, light, proximity | Works | None (no device-tree nodes; river has no sensor hub, the chips sit on SSC buses) | **Accelerometer and gyroscope work** (LSM6DSM over bit-banged SPI, river18; mount matrix measured, [log](logs/2026-12-11-river18-imu.txt)). iio-sensor-proxy sees it (river19b). **Magnetometer reads** (river27: MMC5603 over bit-banged I2C, steady, about 580 uT from a hard-iron offset after the magnet test, [log](logs/2026-12-12-river27.txt)). **Light sensor works** (TMD3702, river28: reacts to room light, 0 in the dark; iio-sensor-proxy HasAmbientLight). **river29, daily:** IMU, compass and light/proximity chip load at boot; five board thermistors read 24-28 C ([log](logs/2026-12-12-river29.txt)). **2026-12-18:** the accelerometer follows quarter turns but Phosh did not rotate the screen; proximity did not respond (97-107 counts covered and uncovered), so the near level cannot be set; the compass offset moves with strong fields (about 62-66 uT total after the magnet step, against about 550 uT before), heading test to repeat away from the lab's iron. iio-sensor-proxy has offered proximity since 2026-12-12 ([test](approvals/river29-quickwins.md)). Not yet: Phosh rotating, proximity ([riverX08](approvals/riverX08.md) built, not booted), compass calibration |
| Fingerprint, NFC, IR, notification LED | Fingerprint works; no notification LED | Not feasible or no hardware (see worklist, Closed) | |

## Images

| File | Source |
| --- | --- |
| `dtbo-motorola-river.img` | github.com/barni2000/dtbo-lk2nd release v2025.12.21 (SHA-256 matches GitHub's asset digest) |
| `…-lk2nd.img`, rootfs `.img` | images.nura.eco/bpo/v26.12/qcom-msm8953/phosh/20261207-1652/ (published `.xz` SHA-256 checked) |
