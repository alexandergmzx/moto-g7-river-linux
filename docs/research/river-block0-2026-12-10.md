# River: first unattended block of the feature roadmap (2026-12-10)

Local test work, not code or text for submission. Each workstream was built by one pass and
reviewed by one or two others that tried to break it. Nothing here ran on the phone.

| Workstream | Branch | Verdicts |
| --- | --- | --- |
| Audio: test kernel river9 (audio plan M0) | `river-test9` | safe-to-try-with-plan, needs-fixes-first |
| Cameras: driver sources (B0) | `river-camera-src` | safe-to-try-with-plan |
| Rotation: sensor pin and wiring evidence (D0) | `none` | safe-to-try-with-plan |
| Vibration: AW8691 driver, test kernel river10 (E1) | `river-haptics` | safe-to-try-with-plan |

Follow-ups by the main session: the audio session sheet was corrected for every blocker of its
review (see [river9-session.md](../guides/river9-session.md)); `alsa-utils` was found already
installed on the phone (read-only check), so that blocker needed no change.

## Audio: test kernel river9 (audio plan M0)

### Report

I built test kernel river9 (audio plan M0) on the desktop. The full build passed. Nothing touched the phone, no tracked repo file changed, and nothing was written to artifacts/. Branch river-test9 (from river-test6) has 4 commits on top of river-test6, all titled "LOCAL TEST ONLY: ":

1. **NGD disable_stream backport** (master 099460e42aa8, fetched as one .patch from GitHub). It applied cleanly (`git apply --check`) and keeps Viken Dadhaniya as author, with the original tags in the body. Correction to the plan: the second file is drivers/slimbus/slimbus.h (+12), not include/linux/slimbus.h.
2. **Madera SLIMbus glue**, new file sound/soc/codecs/madera-slimbus.c, module snd-soc-madera-slimbus.
   - A slim_driver bound to slim1fa,6360. It has no slim id table, so udev never loads it by itself.
   - The SPI node has a local property "cirrus,slimbus-device". The glue looks up that SLIMbus device lazily with bus_find_device_by_of_node(&slimbus_bus) (madera-slimbus.c:112; slimbus_bus is exported at slimbus core.c:103-110).
   - New ops madera_slim_dai_ops: set/get_channel_map; hw_params calls madera_simple_dai_ops.hw_params first (madera-slimbus.c:233), then builds a slim_stream_config and allocates the stream; trigger does prepare+enable on start and disable+unprepare on stop (wcd9335.c:1957-1990 pattern); hw_free frees the stream.
   - Ports from Motorola's madera-slimbus.c:336-415: slim1 RX 0-1 and TX 8-11; slim2 RX 4-5 and TX 12-13 (madera-slimbus.c:57).
   - Hooks: cs47l35.c:41-43 and :1450/:1469 switch the two SLIMbus DAIs to the new ops; cs47l35.c:1729 calls madera_slim_init(); madera.h gets a pointer field and prototypes.
   - Copyright and origin are named in the file header (wcd9335.c's Linux Foundation and Linaro lines; Motorola's facts).
3. **Machine driver** sound/soc/qcom/river-madera.c (module snd-soc-river-madera, compatible motorola,river-madera-sndcard), based on apq8096.c with Linaro copyright and Srinivas Kandagatla credited.
   - Back-end fixup: 48 kHz, 2 channels, S16_LE.
   - Back-end hw_params copies the codec channel map to q6afe (144/145 for playback, 128-131 for capture), cut to the stream's channel count.
   - Card init: SLIMBUS_FRAMER_REF_GEAR (0x5E3) = 0x6 first, then FLL1 from SLIMCLK 1,536,000 Hz to 98.304 MHz, SYSCLK and DSPCLK (147.456 MHz) from FLL1. Values from Motorola's msm8952-slimbus.c:76-77 and :3221-3394.
   - Card remove disables FLL1.
   - Change from downstream: the gear is written before FLL1 uses SLIMCLK. Downstream writes it after, because its FLL runs from MCLK2 until a stream starts.
4. **LOCAL TEST dts**.
   - CS47L35 at spi_7 CS 0, 1 MHz. IRQ GPIO 46 level-low with a pin state (gpio, 2 mA, pull-up); reset GPIO 68 GPIO_ACTIVE_HIGH with a pin state (gpio, 2 mA, bias-disable, no output level).
   - AVDD, DBVDD1/2 and CPVDD1/2 on pm8953_l6. DCVDD and SPKVDD on a regulator-fixed placeholder with no voltage and no GPIO.
   - No S4, no clocks, no PM8953 GPIO6 change, i2c_7 still disabled.
   - Own sound node: MultiMedia1 playback, MultiMedia2 capture, SLIMBUS_0_RX/TX linked to cs47l35-slim1 (DAI index 3).
   - sound_card and wcd_codec stay disabled. Beyond the brief: I also disabled lpass_codec, because msm8953.dtsi has no status on it, so it was enabled by default.
   - Checked in the decompiled dtb: phandles point at tlmm, l6, the placeholder and codec@0,0; IRQ 46 type 8 (level-low); nothing in the codec node references S4.

Config: MFD_MADERA=m, MFD_MADERA_SPI=m, MFD_CS47L35=y, SLIMBUS=m, SLIM_QCOM_NGD_CTRL=m, SLIM_LADDR_TEST=m, SND_SOC_RIVER_MADERA=m (it selects SND_SOC_CS47L35 and SND_SOC_MADERA_SLIMBUS). GPIO_MADERA, REGULATOR_ARIZONA_MICSUPP and both CS35L41 options are off; CS35L41 is entirely absent.

Release 7.1.3-river9-g05910d14dcb7. The boot image to use is the one I built with river-ramboot-image.sh into out-river9/img-manual. The image from build-test-kernel.sh (out-river9/img/, 409426f1…) blacklists only qcom_stats: do not use it.

Also delivered:
- wavcheck.py, tested on synthetic WAVs: it found 997.0 Hz and -23.0 dBFS RMS for a -20 dBFS peak sine, and a 0.3000 s delay with correlation 1.000 in cross-correlation mode.
- Test tones for the session (997 Hz, -20 dBFS, 5 s and 2 s).
- The patch series as files.

Commits:

- de730b439c7f LOCAL TEST ONLY: slimbus: qcom-ngd-ctrl: Implement disable_stream callback (author Viken Dadhaniya; backport of master 099460e42aa8, applied unchanged)
- 4719d3cbb805 LOCAL TEST ONLY: ASoC: madera: SLIMbus stream glue for the CS47L35 SLIMbus DAIs (madera-slimbus.c new, cs47l35.c/madera.h hooks, codecs Kconfig/Makefile)
- 831c8f459920 LOCAL TEST ONLY: ASoC: qcom: river CS47L35 SLIMbus sound card (river-madera.c, based on apq8096.c by Srinivas Kandagatla)
- 05910d14dcb7 LOCAL TEST ONLY: river: CS47L35 on spi_7 and a river9 sound card (dts)

### Build evidence

1. Quick check, run first: modules_prepare, then `make ARCH=arm64 LLVM=1 O=out-river9/build W=1` on madera-slimbus.o, cs47l35.o, madera.o, river-madera.o and drivers/slimbus/. The first try failed: river-madera.c needed <linux/mfd/madera/core.h> before madera.h ("incomplete definition of type 'struct madera'", madera.h:453). After the fix it compiled with no warnings or errors. The river dtb with W=1 gave no dtc warnings. dt-schema is not installed, so dtbs_check was not run.

2. Full build: `build-test-kernel.sh <worktree> -river9 out-river9 -m MFD_MADERA -m MFD_MADERA_SPI -e MFD_CS47L35 -d MFD_MADERA_I2C -m SLIMBUS -m SLIM_QCOM_NGD_CTRL -m SLIM_LADDR_TEST -m SND_SOC_RIVER_MADERA -m SND_SOC_MADERA_SLIMBUS -d GPIO_MADERA -d REGULATOR_ARIZONA_MICSUPP -d SND_SOC_CS35L41_I2C -d SND_SOC_CS35L41_SPI`. Exit code 0, real 12m46s. Last lines of output:
"warnings:
drivers/power/supply/qcom-smbchg.c:1126:13: warning: variable 'ret' is uninitialized when used here [-Wuninitialized]
drivers/soc/qcom/pmic-sec-write.c:30:5: warning: no previous prototype for function 'qcom_pmic_sec_write' [-Wmissing-prototypes]
drivers/soc/qcom/pmic-sec-write.c:64:5: warning: no previous prototype for function 'qcom_pmic_sec_masked_write' [-Wmissing-prototypes]
release 7.1.3-river9-g05910d14dcb7
modules: 101 copied for 99 names"
All three warnings are in files I did not touch; the pmic-sec-write ones also appear in the river7 and river8 build logs. None come from the new or changed files.

3. Boot image: `scripts/river-ramboot-image.sh --build out-river9/build --modules out-river9/modstage --initramfs initramfs-phone --cmdline "<same cmdline as build-test-kernel.sh>" --out out-river9/img-manual --extra "<same as build-test-kernel.sh>" --blacklist "<15 modules>"`. Last lines:
"kernel 7.1.3-river9-g05910d14dcb7
… panic=10 modprobe.blacklist=qcom_stats,qcom_q6v5_pas,slim_qcom_ngd_ctrl,slim_laddr_test,slimbus,madera,madera_spi,irq_madera,pinctrl_madera,snd_soc_madera,snd_soc_wm_adsp,cs_dsp,snd_soc_cs47l35,snd_soc_madera_slimbus,snd_soc_river_madera
image …/out-river9/img-manual/ramboot-7.1.3-river9-g05910d14dcb7.img
sha256 3caf577222d60c50e3fdeba03739dc0e0430960a328e7c8813ad2aea5a68c3bb"

4. modules.dep:
- snd-soc-cs47l35.ko depends on snd-soc-madera-slimbus, snd-soc-madera, snd-soc-wm-adsp, cs_dsp and slimbus.
- snd-soc-river-madera.ko depends on snd-soc-qcom-common.
- irq-madera.ko and pinctrl-madera.ko have no module alias, so nothing loads them automatically: the sheet loads them by name.

The worktree was clean at build time (the release has no -dirty), and the nura repo status is clean.

### What it does to the hardware

None. Nothing talked to the phone: no fastboot, adb, ssh, scp or ping, nothing sent to 172.16.42.1 or \<LAN-IP>. All work was on the desktop: building, decompiling the dtb, and running wavcheck.py on synthetic WAVs.

### Open issues

- No independent review yet (plan M0 item 11). The code, dts and this sheet need an adversarial review before any yes.
- Plan M0 item 4 not done: I fetched only commit 099460e42aa8, as instructed, so master was not checked for a fix to the runtime-PM reference that qcom_slim_ngd_xfer_msg_sync keeps (qcom-ngd-ctrl.c:916-945). The backport's Link (…1084743-5-srini@kernel.org) is patch 5 of a series; the other patches are unseen.
- Plan correction: the backport's second file is drivers/slimbus/slimbus.h (+12), not include/linux/slimbus.h.
- irq-madera and pinctrl-madera have no MODULE_ALIAS (no platform alias in modules.alias), so nothing loads them automatically. The sheet loads them by name; without them the CS47L35 codec probe defers forever (cs47l35.c checks madera->irq_dev).
- When card init enables FLL1, madera_enable_fll takes a pm_runtime_get_sync on the codec, so the codec cannot autosuspend while the card is bound. That makes the plan's M3 optional power/control test show nothing. The card's remove callback disables FLL1 and drops the reference.
- If the SLIMbus clock is paused when the card loads, the FLL lock wait only logs a warning and leaves FLL1 enabled (madera_wait_for_fll's result is ignored). The tone test then depends on whether the bus clock runs (open unknown 1).
- Unverified on hardware:
- the SLIMbus framer ref gear 0x6, written before FLL1 (ordering differs from downstream);
- the ports and channels under the mainline stream API;
- SLIMbus Rates registers left at defaults;
- whether the ADSP AFE accepts SLIMBUS_0_RX without ACDB;
- whether the 26 MHz SPI speed works (the dts uses 1 MHz).
- Local DT property 'cirrus,slimbus-device' and compatible 'motorola,river-madera-sndcard' have no bindings; dtbs_check was not run because dt-schema is not installed on the desktop.
- lpass_codec (the SoC's internal digital codec) has no status in msm8953.dtsi, so it is enabled by default in Nura's tree. river9 disables it: one change beyond the brief, to keep its q6afe clock vote out of the test.
- MICVDD has no supply in the dts (a dummy regulator, with a warning). That is fine without mics; M6 needs the micsupp regulator or a real rail.
- SND_SOC_CS47L35=y together with SND_SOC_MADERA_SLIMBUS=m would fail to link (the dead-code call in cs47l35_probe aside, the ops reference). There is no Kconfig guard; it is fine for this all-module test config.
- Copying the image and module tar into artifacts/river/river9/ and recording the SHA-256 is Alexander's step (0.1); writing artifacts/ was not allowed during the session. device.md and the commit come after the session.
- The user unit names for PipeWire, WirePlumber and feedbackd on Nura are unverified (sheet step 1.6 reads them first).
- On regmap debugfs: the plan asks for 'single registers', but the registers file reads the whole 16-bit map whenever it is read. The sheet greps it; the reviewer should confirm that reading all registers on this codec is acceptable.

### Review 1: safe-to-try-with-plan

| Finding | Severity |
| --- | --- |
| Sheet step 4.5 breaks the plan's hearing rule 'never wear them during ... stream start or stop' (audio-plan.md:221, :532). It says to put the earbuds on only after aplay has started, but the 5 s file then stops while they are worn. It also says both 'resting loosely (not inserted)' and 'put on'. | major |
| The diagnostic ladder L3 (loopback) and L2 do not reset the HPOUT1 level before playing. If 4.4 already ran, HPOUT1 may still be at V up to 120 while SLIMRX1/2 stays routed to HPOUT1. | minor |
| The stop conditions name the interrupts by SPI number ('IRQ 163 (NGD) / 180 (BAM)'). /proc/interrupts shows the GIC numbers 195 and 212. | minor |
| If SYSCLK or DSPCLK setup fails in the card init, FLL1 stays enabled and keeps its codec runtime-PM reference. clocks_set stays false, so river_card_remove skips the teardown. | minor |
| The report says the glue has no autoload alias because it has 'no slim id table'. The real reason is that madera-slimbus.c has an of_match_table (slim1fa,6360) but no MODULE_DEVICE_TABLE(of, ...). The slimbus uevent emits an OF modalias. | minor |
| The register reads use 'sudo grep ... /sys/kernel/debug/regmap/spi0.0-cs47l35_16bit/registers'. That reads every readable 16-bit register over SPI, up to max_register 0x1b00. The plan asked for single registers (audio-plan.md:227). | minor |
| Sheet step 1.1 pipes tar data into 'ssh ... sudo tar'. If sudo asks for a password, there is no tty, so the copy fails or stalls. | minor |
| Plan M0 item 4 (check master for a fix to the qcom_slim_ngd_xfer_msg_sync runtime-PM leak) is still open, and so is the rest of the backport's series (patch 5 of a series). | minor |

I found no blocker in the code, the dts, the boot image or the safety limits. Corrections to the report:
(1) The glue is not autoloaded because madera-slimbus.c has no MODULE_DEVICE_TABLE(of). It does have an OF match table, so "no slim id table" is the wrong reason.
(2) In /proc/interrupts the NGD and BAM are GIC 195 and 212, not 163 and 180.
(3) The 'cs47l35.c:41-43' hook is at lines 35-44; small offset only.

Sheet changes to make before the session:
- 4.5: no earbuds during stream stop. Use a longer tone and remove the earbuds early, or skip earbuds.
- L2/L3: reset HPOUT1 Digital Volume to 48,48 first, line-in cable only.
- 1.1: copy the module tar with an interactive sudo.
- Optional: release FLL1 in river_codec_clocks when SYSCLK or DSPCLK setup fails.

My W=1 objects are in \<SCRATCH>/audio-river9-review0/build and the decompiled dtb is at \<SCRATCH>/audio-river9-review0/r9.dts.

### Review 2: needs-fixes-first

| Blocker | Fix |
| --- | --- |
| The sheet never checks that aplay, arecord and amixer exist on the phone. M2, M3, M4 and the ladder all depend on them. The RAM-booted kernel uses Nura's own rootfs, and nothing in the repo shows alsa-utils installed on river. | Add a read in the normal Nura boot, before the session day: `command -v aplay arecord amixer; apk info -e alsa-utils`. If any is missing, add a separate [YES] in that normal boot, with Wi-Fi up: `sudo apk add alsa-utils` (a file change on the phone, recorded in device.md). Repeat `command -v aplay arecord amixer` as step 1.4a in the river9 boot. The PC also needs `arecord` (alsa-utils) for step 0.2: check with `command -v arecord`. |
| Steps 4.2 and 4.6 cannot show the pass criterion 'aplay exits 0'. `aplay ... & ...; wait; echo rc=$?` prints the status of a bare `wait`, which is always 0. | Use `aplay -D hw:$C,0 /tmp/sine997_-20dBFS_48k_s16_5s.wav & P=$!; sleep 2; cat /proc/asound/card$C/pcm0p/sub0/status; sudo grep -E '^05f[567]:' /sys/kernel/debug/regmap/spi0.0-cs47l35_16bit/registers; wait $P; echo rc=$?`, the same in 4.4, 4.5 and 4.6, and `wait $P` for the arecord in L3. |
| The session depends on files in \<SCRATCH> that may be gone by session day, and the paths are given relatively. Step 1.1 also builds a fresh tar from modstage instead of the hashed tar. That tar carries uid 1000 ownership, which makes the module folder on the phone owned by the phone user. The sudo inside a piped ssh may also fail, because tar data on stdin leaves sudo no way to ask for a password. | In step 0.1, also copy wavcheck.py and both test WAVs into artifacts/river/river9/ and record their SHA-256. Write every path in absolute form (artifacts/river/river9/...). Replace 1.1 with: [YES] `scp <abs>/modules-7.1.3-river9-g05910d14dcb7.tar user@172.16.42.1:/tmp/`, then [YES] in an interactive `ssh -t` session: `sudo tar --no-same-owner -C /usr/lib/modules -xf /tmp/modules-7.1.3-river9-g05910d14dcb7.tar` (undo stays `sudo rm -r /usr/lib/modules/7.1.3-river9-g05910d14dcb7`). Run every later phone step in one interactive `ssh -t` session, so that sudo can ask for a password and `$C` persists. |
| The M4 gate 'Only if M1 showed GPIO 46 working' cannot be decided. M1's pass criterion shows only that GPIO 46 does not storm, not that it ever fires. The earpiece's thermal warning and shutdown depend on this IRQ. | Either define a positive IRQ proof that is safe and read-only (for example, record whether the msmgpio 46 count changes across the M3 stream start and stop, and treat 'no increment' as unproven), or rewrite the gate honestly: 'GPIO 46 has not been shown to fire; M4 runs without proven thermal IRQ, only under the 104 ceiling and 2 s bursts, and only with Alexander's explicit decision on that point.' Until then, skip M4 in river9. |
| The earbud step breaks the plan's hearing rule. The plan says never wear them while starting or stopping streams; the sheet has them put on after aplay starts, so they are worn when the 5 s stream stops. | In 4.5, keep the earbuds resting loosely and never inserted for the whole play. Or play a 30 s file at V=48 (desktop: make it like the 5 s one and add it to artifacts with its SHA-256), insert after 2 s and remove before 25 s. State the line-in precondition explicitly: 4.4 must have shown no start or stop peak above the tone's peak at V=48. |

| Finding | Severity |
| --- | --- |
| The L3 loopback pass line ('correlation near 1') is wrong for a pure sine. wavcheck's cross-correlation of a periodic tone gives an arbitrary delay and sign: two identical -20 dBFS 997 Hz files gave delay -2.5000 s and correlation -0.998. | major |
| There is no action when 'HPOUT1 Demux' does not read HPOUT. If it reads EPOUT, the HP route goes to the earpiece pins (cs47l35.c:1321-1324). | minor |
| The stop conditions omit an ADSP crash or remoteproc recovery. The plan says to reboot in that case and never to stop or restart the ADSP by hand. | minor |
| The interrupt numbers in the stop list are GIC SPI numbers. /proc/interrupts shows hwirq 195 (slim-ngd) and 212 (BAM). The grep by name works, but the numbers given will confuse whoever reads the table. | minor |
| After stopping the units in step 1.7, nothing checks that they are actually gone. feedbackd and pipewire can be restarted by D-Bus or socket activation. Separately, a udev alsa-restore rule may run `alsactl restore/init` when the card appears. | minor |
| Step 2.3 needs its own yes after 2.2, so the codec autosuspends (100 ms, madera-core.c:734-735) and is hard-reset again on `echo on` (madera-core.c:289-311). This is harmless before the NGD and ADSP load, but it is not 'right away' as the plan says. | minor |
| The battery voltage is read only once, at step 1.4, although the stop rule says 'under 3.6 V at rest'. | minor |
| Before M3 starts, the M2 'go on anyway after FLL timeout' leaves FLL1 enabled but unlocked, with SYSCLK on it. If the bus gear does not match 0x6, the FLL reference is off by a power of two. This is unverified. It is harmless at these levels, but the sheet should say that a wrong M3 frequency points at the gear or SLIMCLK. | minor |

Corrections to the report:
- The stop list's 'IRQ 163 (NGD) / 180 (BAM)' are GIC SPI numbers. /proc/interrupts shows GIC-0 195 and 212 (river6 log).
- 'aplay exits 0' cannot be read from `wait; echo rc=$?`, because a bare wait always returns 0.
- M1's pass criterion does not show that GPIO 46 works, so the M4 gate cannot be met as written.
- The sheet's earbud timing contradicts plan line 222.
- The module copy in 1.1 should use the hashed, root-owned tar, not a new tar from modstage owned by uid 1000.
- wavcheck's --ref correlation for a pure sine can come out at about -1 with an arbitrary delay, so 'correlation near 1' is not a valid L3 criterion. Use the absolute value plus the 997 Hz level check.

All my checks were reads on the desktop. I ran only wavcheck.py on their synthetic WAVs. Nothing touched the phone. I created no files besides the empty review folder \<SCRATCH>/audio-river9-review1/.

## Cameras: driver sources (B0)

### Report

B0 is done. The four camera drivers (S5K4H7, S5K5E9, OV12A10, LC898217XC VCM) build on 7.1.3 with W=1, and a full river kernel build with them as modules passed. Nothing was run on the phone. No river camera dts was written and no PR #239 charger code was fetched.

**Fetched** (files and sha256 in \<SCRATCH>/camera/patches/SOURCES.txt):
- PR #239: all four short ids resolved (HTTP 200). Only these were fetched: 4f8f847cb5c6 (Val Packett, dts, reference only), b02a266ffad9 (Luca Weiss, S5K4H7YX), 34f57e7c8127 (Vitalii Skorkin, S5K5E9) and b4f0fceaa9c9 (Val Packett, msm8953.config, reference only).
- From lore.kernel.org (t.mbox.gz, HTTP 200, no 403): the tissot v5 thread (msgid 20261127134507.125513-1-hikmahgumelar@gmail.com) and the LC898217XC v5 thread (20260411-media-i2c-lc898217xc-initial-driver-v5-2-c71ddcf40bad@mainlining.org). From them I kept tissot 4/7 (OV12A10 binding), 5/7 (OV12A10 driver) and LC 1/3 (binding), 2/3 (driver). Three review replies are saved in patches/reviews/.

**Branch** river-camera-src (from river-custom c3ef646d9d66), 8 commits:
- Six `git am` commits with the original authors: 364549f27f17 (Luca Weiss), 262b47e410d7 (Vitalii Skorkin), 114e506e5ce6 and 5a332b34e121 (Hikmah Gumelar), 9e2dd2550a0e and ed4c7023ad6f (Vasiliy Doylov).
- For the s5k4h7yx, s5k5e9 and ov12a10 commits, the Makefile hunk did not apply on 7.1.3 because the neighbouring lines differ. It was left out with `--exclude`. The s5k4h7yx Kconfig hunk applied with reduced context ("Context reduced to (1/1)"). The driver .c files are unchanged; the author headers stay in s5k4h7yx.c:4, s5k5e9.c:3 and lc898217xc.c:2. ov12a10.c v5 has no copyright line, only SPDX (ov12a10.c:1).
- 2d658dd83f6e "LOCAL TEST ONLY: ..." adds the three Makefile lines.
- 5cbf85a68252 "LOCAL TEST ONLY: ..." is the one compile fix. ov12a10's set_fmt and get_selection take a `const struct v4l2_subdev_client_info *ci` argument that 7.1.3's pad ops do not have (the build failed at ov12a10.c:619-620 with -Wincompatible-function-pointer-types). The argument was unused, so I dropped it.

**Wiring table** (Val = 4f8f847cb5c6 dts lines; R = docs/research/river-subsystems-2026-12-10.md):

| | Front S5K4H7YX | Aux/depth S5K5E9 | Main OV12A10 |
|---|---|---|---|
| Compatible | samsung,s5k4h7yx | samsung,s5k5e9 | ovti,ov12a10 |
| Address / bus | 0x10, &cci_i2c0 (Val) | 0x2d, &cci_i2c1 (Val) | CCI master 0 (R:1897); address not verified, may clash with 0x10 (R:1916) |
| CSIPHY / lanes | CSIPHY2 port@2, clock-lanes 7, 4 lanes, link 600 MHz marked FIXME (Val) | CSIPHY0 port@0, 2 lanes, link 480 MHz (Val) | CSIPHY1, 4 lanes (R:1897); driver accepts only 216 MHz and 4 lanes (ov12a10.c ~658) |
| MCLK | MCLK1, GPIO27, 24 MHz; driver needs exactly 24 MHz (s5k4h7yx.c:52,698) | MCLK2, GPIO28; Val uses 19.2 MHz, downstream 24 MHz (R:1885,1890); driver does not check the rate | MCLK0, GPIO26, 24 MHz; driver needs exactly 24 MHz (ov12a10.c:674) |
| Reset GPIO | 132, active-low ("standby" downstream) | 129, active-high (the driver drives it high to run) | 40 (R:1898) |
| Supplies | vdda = GPIO50 switch from L22, 2.8 V (Val sets regulator-always-on); vddd = L23; vddio = L6 | vana = same GPIO50 rail; vdig = L23; vio = L6 | avdd = L22 via GPIO47; dvdd = L2 1.2 V via GPIO35; dovdd = L6 (R:1898-1899); VCM vaf = L17 2.8 V |

- MCLK pins are at msm8953.dtsi:1182-1200; CCI pins are gpio29/30 and gpio31/32 (msm8953.dtsi:1204,1211).
- Downstream also lists a v_custom1 supply on S4 at 2.04 V for the main camera (R:1899). Repo rule 5 forbids any voltage on pm8953_s4, so do not model it.
- No camera pin is in GPIO 0-3 or 96-99.

Next step (B1/B2), optional: \<SCRATCH>/camera/full/img/ramboot-7.1.3-rivercam0-g5cbf85a68252.img (sha256 37b39acd14f08ef53cd71ab3d3e33e929530276104e4728743629d75be4282d7). It has no camera dts nodes, so the four modules will not bind. B0 does not need it booted.

Commits:

- 364549f27f17 WIP media: i2c: s5k4h7yx (Luca Weiss; PR #239 b02a266ffad9, Makefile hunk excluded)
- 262b47e410d7 media: i2c: Add S5K5E9 camera sensor driver (Vitalii Skorkin; PR #239 34f57e7c8127, Makefile hunk excluded)
- 114e506e5ce6 media: dt-bindings: media: i2c: add OmniVision OV12A10 (Hikmah Gumelar; tissot v5 4/7)
- 5a332b34e121 media: i2c: add ov12a10 image sensor driver (Hikmah Gumelar; tissot v5 5/7, Makefile hunk excluded)
- 9e2dd2550a0e media: dt-bindings: Add LC898217XC documentation (Vasiliy Doylov; v5 1/3)
- ed4c7023ad6f media: i2c: Add driver for LC898217XC VCM (Vasiliy Doylov; v5 2/3)
- 2d658dd83f6e LOCAL TEST ONLY: media: i2c: Makefile entries for s5k4h7yx, s5k5e9, ov12a10
- 5cbf85a68252 LOCAL TEST ONLY: media: i2c: ov12a10: build on 7.1.3 (no client_info arg)

### Build evidence

W=1 directory build:
- Build dir \<SCRATCH>/camera/build, using src/config-7.1.3-msm8953 plus VIDEO_S5K4H7YX, VIDEO_S5K5E9, VIDEO_OV12A10 and VIDEO_LC898217XC set to =m.
- olddefconfig kept all four =m, with V4L2_CCI_I2C=m, VIDEO_QCOM_CAMSS=m and I2C_QCOM_CCI=m. modules_prepare finished with rc=0.
- First W=1 build of the four objects failed (rc=2): "ov12a10.c:619:19: error: incompatible function pointer types ... const struct v4l2_subdev_client_info *" (and the same at 620). Fixed in 5cbf85a68252; ov12a10.o then built with rc=0.
- Final W=1 build of drivers/media/i2c/ (four new objects removed first so they recompile), rc=0. The only warnings are in new code. Output:
  CC [M] drivers/media/i2c/lc898217xc.o
  CC [M] drivers/media/i2c/ov12a10.o
  CC [M] drivers/media/i2c/s5k4h7yx.o
  CC [M] drivers/media/i2c/s5k5e9.o
  drivers/media/i2c/s5k5e9.c:432:29: warning: variable 'format' set but not used [-Wunused-but-set-variable]
  Warning: .../s5k4h7yx.c:143 struct member 'regmap' not described in 's5k4h7yx'
  These two were left alone: they do not stop the build.

Full build (build-test-kernel.sh, no W=1), with the same four symbols at -m, rc=0. Its only warnings are in qcom-smbchg.c:1126 and pmic-sec-write.c:30/64, not in camera code. Last lines:
  release 7.1.3-rivercam0-g5cbf85a68252
  modules: 101 copied for 99 names
  image .../full/img/ramboot-7.1.3-rivercam0-g5cbf85a68252.img
  sha256 37b39acd14f08ef53cd71ab3d3e33e929530276104e4728743629d75be4282d7
  rc=0
The four .ko files are in full/modstage/lib/modules/7.1.3-rivercam0-g5cbf85a68252/kernel/drivers/media/i2c/.

### What it does to the hardware

None. Desktop only: no fastboot, adb, ssh or ping, and nothing sent to the phone.

What each driver would do at probe, once a DT node exists (read from the code):
- **S5K4H7YX**
  - Gets the reset GPIO as GPIOD_OUT_LOW, which drives GPIO132 high (deasserted) with ACTIVE_LOW (s5k4h7yx.c:682).
  - Fails probe if MCLK is not exactly 24 MHz (:697-700).
  - Power on (:787-810): reset asserted, 10 ms, enable vdda/vddio/vddd, 10 ms, reset released, 8 ms, MCLK on, 15 ms.
  - Reads chip ID: 16-bit register 0x0000, expects 0x487b (:23-24, :650).
  - No other register writes at probe. Runtime PM idle then powers it off (:1012-1014).
  - Does not stream on probe: the mode table and 0x0100 stream-on are written only in start_streaming (:561, :579).
- **S5K5E9**
  - Requests reset as GPIOD_OUT_LOW (s5k5e9.c:712).
  - Power on (:515-534): reset low, enable vana/vdig/vio, 1-2 ms, xvclk on, 10 ms, reset high (high means running here), 18 ms.
  - Reads chip ID: 2 bytes at 0x0000, expects 0x559b (:643-647).
  - No other writes. Autosuspend powers it off after 1 s (:765-775).
  - Does not stream on probe: init state uses a TRY format, so no control writes; 0x0100=1 only at stream start (:259).
- **OV12A10**
  - Requests reset and powerdown as GPIOD_OUT_HIGH (both asserted) (ov12a10.c:676-677).
  - Fails probe if xvclk is not exactly 24 MHz (:674).
  - Power on (:361-379): enable avdd/dvdd/dovdd, xvclk on, 35 ms, powerdown released, reset pulsed (asserted 3-5 ms, then released), 35 ms.
  - Reads chip ID: 2 bytes at 0x300a, expects 0x5612 (:14-15, :690).
  - No other writes. Runtime PM idle then powers it off (:714-719).
  - Does not stream on probe: the common table (which includes software reset 0x0103), the mode table and 0x0100=1 are written only in set_stream (:554-566).
- **LC898217XC VCM**
  - Enables vdd and vana, then waits 8-10 ms (lc898217xc.c:58-63, :187).
  - No chip-ID read and no I2C traffic at all at probe.
  - Autosuspend turns the regulators off after 1 s (:228-230).
  - The DAC register (16-bit at 0x84, focus 0-2047) is written only when a control is set or on runtime resume, via __v4l2_ctrl_handler_setup (:23, :47, :96).
  - Does not stream (it is a lens driver).

### Test steps (as proposed)

```text
None needed for B0 (no phone work). For B1/B2 later: boot a kernel with &camss and &cci enabled and the front node (cci_i2c0 0x10, CSIPHY2, 4 lanes, MCLK1 24 MHz, reset GPIO132 active-low, GPIO50 VANA switch), then expect the chip ID 0x487b read to pass in dmesg. Each fastboot boot command needs its own approval.
```

### Open issues

- OV12A10 v5 will deadlock on any VIDIOC_SUBDEV_S_FMT. `sd.state_lock` is `&ov12a10->mutex` (ov12a10.c:710). The subdev ioctl path already locks that state (v4l2-subdev.c:1164-1169), and set_format then calls mutex_lock on the same mutex again (ov12a10.c:503). The automated review in the thread reports the same bug. Must be fixed before B4, or libcamera's format setup will hang. Not fixed here: it does not stop the build.
- OV12A10 v5 only offers 1280x720 (ov12a10.c:278-279), and only 4 lanes at 216 MHz with a 24 MHz MCLK. Zapolskiy's review asks for a 3-byte chip ID and the CCI helpers, so v6 will change. River's OV12A10 I2C address is still unknown and may clash with the S5K4H7 at 0x10 on cci_i2c0.
- S5K4H7YX is Luca Weiss's WIP. It has one hardcoded mode, link frequency 600 MHz (Val's DT marks it FIXME), and no binding. S5K5E9 has no binding either. dtbs_check will flag both compatibles in B1/B2.
- S5K5E9: Val's DT runs MCLK2 at 19.2 MHz while downstream uses 24 MHz, and the driver does not check the rate. Its 'reset' GPIO behaves as an enable (driven high to run). Its s_ctrl does not handle a -EINVAL return from pm_runtime_get_if_in_use (s5k5e9.c:450). The W=1 unused-variable warning at s5k5e9.c:432 is still there.
- LC898217XC v5 targets the XC part; river has the LC898217XH and it is not verified that they share the register map. Its address on river is unknown. Sakari Ailus's v5 review asks for style and runtime PM cleanups only.
- Val's DT sets regulator-always-on on the GPIO50 VANA rail. Decide in B2 whether to keep that.
- PR #239 config commit b4f0fceaa9c9 (msm8953.config) was not applied. The symbols are passed to the build script with -m instead.
- The main camera's downstream v_custom1 supply is pm8953_s4 at 2.04 V. Repo rule 5 forbids any voltage on pm8953_s4, so never model it in the dts.

### Review 1: safe-to-try-with-plan

| Finding | Severity |
| --- | --- |
| Some research-note line citations in the wiring table are wrong. R:1897-1899 and R:1916 do not cover the main camera: R:1897 is the S5K5E9 'Missing for river' text. The OV12A10 hardware lines are R:1933-1936 (MCLK0/GPIO26, reset GPIO40, GPIO47/GPIO35 enables, supplies including S4 2.04 V), and the 0x10 address-clash note is R:1957. | minor |
| The wiring table gives the VCM supply as 'vaf = L17 2.8 V'. That is the downstream value. River's mainline dts pins pm8953_l17 at exactly 2.85 V, so on this kernel the VCM gets 2.85 V. That is within the LC898217's normal 2.8 V class, but B2 should use the real figure. | minor |
| The wiring table leaves out one supply from Val's dts: &camss vdda-supply = <&pm8953_s3>. It is S3, not S4, so rule 5 is not involved. S3 is fixed at 984000-1240000 uV in river's dts. B1 needs it listed so nobody substitutes S4. | minor |
| S5K5E9 init_state sets only a TRY format (s5k5e9.c:410-425, set_fmt TRY branch at :328). The active state's format and the ACTIVE-path control updates (pixel_rate, vblank range) are never initialised at probe. This is functional, not a safety problem: no I2C traffic results. Expect wrong default format and pixel rate in B2. | minor |
| S5K5E9 s_ctrl treats any nonzero return of pm_runtime_get_if_in_use as 'powered' (s5k5e9.c:450). The report notes this correctly. Its probe error path after v4l2_subdev_init_finalize also skips v4l2_subdev_cleanup, a memory leak on a failed chip-ID read. Neither can harm hardware: the worst case is an I2C write to an unpowered sensor, which gets a NACK. | minor |
| The OV12A10 deadlock on VIDIOC_SUBDEV_S_FMT is confirmed (the report lists it as an open issue). Probe is not affected: init_state (ov12a10.c:583-589) does not call set_format. s_stream does not deadlock either, because camss calls v4l2_subdev_call(s_stream) without the state lock (camss-video.c:275). So it only hangs a userspace format ioctl. It must be fixed before B4. | minor |
| The authored git am commits for s5k4h7yx, s5k5e9 and ov12a10 had their Makefile hunk removed with --exclude, but their messages do not say so. This is documented only in the separate LOCAL TEST commit 2d658dd83f6e and in SOURCES.txt. The content is otherwise byte-identical. A one-line note in those commit bodies would make the change visible from git log alone. | minor |

Wiring-table citations: the main camera hardware is at R:1933-1936, not R:1897-1899, and the OV12A10 address-clash note is at R:1957, not R:1916. VCM vaf on river's mainline dts is L17 at 2.85 V (fixed min = max), not 2.8 V. Add the &camss vdda-supply = pm8953_s3 (fixed 0.984-1.24 V) from Val's dts to the table. S5K5E9 init_state initialises only a TRY format, so the active format and pixel rate are not set at probe (functional, to fix in B2). Everything else in the report (hashes, commits, authorship, build results, probe and power behaviour, open issues) checked out.

## Rotation: sensor pin and wiring evidence (D0)

### Report

TASK D0 (desktop evidence only). No kernel branch, build or boot. Nothing touched a phone. No tracked file in the repo or the kernel clone was changed (`git status` is clean in both).

Sources used:
- Downstream dts (LineageOS android_kernel_motorola_sdm632, lineage-23.0), saved in `<SCRATCH>/pins/dl/`.
- River sensor registry `configs/sensors/sensor_def_qcomdev.conf` (lineage-23.0, sha256 c3aebef5…), saved in `dl2/`. Line numbers below refer to it as "conf".
- Android dump `devices/river/logs/2026-12-09-android-sensors.txt`.
- Mainline clone, branch river-custom, c3ef646d9d66 (read only).
- A copy of the persist backup (its sum matches the local record). debugfs on the copy shows `/sensors/sns.reg`: 28163 bytes, dated 9-Dec-2026. I extracted it to `<SCRATCH>/pins/sns.reg` and then deleted the image copies. `persist2.img` has no `/sensors`.

(a) PIN TABLE

SSC I2C bus 4 (BLSP1 QUP4):
- SDA = GPIO14, SCL = GPIO15. Confidence: HIGH.
  - Registry "SSI GPIO configuration": items 2702 "I2C SDA_1" = 14 and 2703 "I2C SCL_1" = 15 (conf:543-549).
  - The registry persisted on this unit has the same values: sns.reg offset 0x1f00 holds `01 01 0e00 0f00 ffff…`.
  - Mainline `i2c_4` pins are gpio14/15, function blsp_i2c4, 2 mA, bias-disable (msm8953.dtsi:1062-1074).
  - TLMM function table: pinctrl-msm8953.c:1645-1646.
  - 8 msm8953-mainline sibling boards use i2c-gpio on 14/15, e.g. msm8953-xiaomi-daisy.dts:65-69 (also markw, mido, kuntao, tissot, ysl, vince, sdm450-rosy).
- Pull-ups: external resistors assumed, because the QUP config uses bias-disable. The rail they hang on is unknown. Confidence: MEDIUM.
- Devices on the bus:
  - MMC5603 at 0x30, no IRQ (conf:419-431; sns.reg 0x1a20).
  - TMD3702 at 0x49, IRQ GPIO43 (conf:459-471; sns.reg 0x1b1c).
  - "Moto dsp" at 0x1A, IRQ GPIO36 (conf:518-530; sns.reg 0x26e0). Whether this chip is fitted is unknown.

SSC SPI bus 0x1006 (LSM6DSM):
- Bus mapping 0x1006 = QUP6 = BLSP2 QUP2 = spi@7af6000 on GPIO20-23. Confidence: MEDIUM-HIGH. The same numbering puts I2C "bus 4" on BLSP1 QUP4 = 14/15, which the registry confirms. The numbering scheme itself is not documented anywhere I found.
- CS = GPIO22. Confidence: HIGH, given the mapping above.
  - Registry "CS for SPI" = 0 (conf:295, 310, 371, 386).
  - Downstream spi6_cs0 = gpio22 (downstream msm8953-pinctrl.dtsi:1463-1488).
  - Mainline cs-pins gpio22 (msm8953.dtsi:1136-1142).
- MOSI = GPIO20, MISO = GPIO21, CLK = GPIO23. Confidence: MEDIUM-HIGH. Never seen on river's board.
  - Qualcomm's own comment `/* MOSI, MISO, CLK */ pins = "gpio20", "gpio21", "gpio23"` (downstream msm8953-pinctrl.dtsi:1436-1437).
  - The same BLSP order (pin0 MOSI, pin1 MISO, pin2 CS, pin3 CLK; I2C on pins 2-3) is named in apq8016-sbc.dts:483-494.
  - Consistent with `i2c_6` on 22/23 (msm8953.dtsi:1168-1170).
- IRQ = GPIO42 for both accel and gyro ("gpio1", conf:291, 306, 367, 382; sns.reg 0x172e). Confidence: HIGH that it is the IMU's data-ready line. Unknown: which LSM6DSM INT pin it is, the trigger, and the bias. Downstream has no pinctrl for 42, 43 or 36.
- TLMM functions: gpio20-23 are blsp_spi6/blsp_uart6, plus blsp_i2c6 on 22/23 (pinctrl-msm8953.c:1652-1655). 42/43 are gcc_gp clocks or qdss only (1676-1677).
- Pin settings, in both downstream and mainline:
  - Active: 12 mA, no bias on 20/21/23; 2 mA, no bias on CS.
  - Sleep: gpio function, 2 mA, pull-down on 20/21/23; CS with no bias (downstream msm8953-pinctrl.dtsi:1432-1488; mainline msm8953.dtsi:1136-1165).
- APPS use of these pins: downstream `spi_6` is disabled (downstream msm8953.dtsi:701-725) and no river overlay touches GPIO 14/15/20-23/36/42/43. The only other downstream group on 20/21 is the blsp_uart6 console (msm8953-pinctrl.dtsi:54-75), but river's console is blsp1_uart0 (sdm632-moto-common-overlay.dtsi:18-22). The mainline river dts uses none of these pins; only 0-3 and 96-99 are reserved (sdm632-motorola-river.dts:484-489).
- SPI mode and speed: no registry item exists for either. The downstream controller limit is 19.2 MHz (msm8953.dtsi:711), which is not a device setting. Unknown.
- Chip identity: the registry lists two IMU sources, LSM6DSM (LSM6DS3TR-C) and ICM40605 (conf:241-314, "Num UUID Valid 2"). This unit's persisted SMGR config carries the LSM6DSM UUID (sns.reg 0x1710: bytes of 0xbe48af52e826fd3c/0x68534cfc401dc2ac, conf:287-288), and Android names LSM6DSM (dump line 13). Confidence: HIGH for this unit. The LSM6DSM and LSM6DS3TR-C share WHO_AM_I 0x6a in the mainline driver (st_lsm6dsx_core.c:612-629).

(b) SUPPLIES. Confidence: LOW for all three chips.
- No regulator node for sensors exists downstream: no SSC node in sdm632.dtsi, msm8953.dtsi or the river/moto overlays. The ADSP votes the sensor power itself.
- The registry gives vdd = 0x2 and vddio = 0x2 for every sensor (conf:298-299, 430-431, 470-471, 529-530). The encoding is undocumented. Identical values suggest one shared rail pair.
- Candidates:
  - VDDIO: pm8953_l6 at 1.8 V, which is always-on in mainline river (sdm632-motorola-river.dts:390-395).
  - VDD: pm8953_l10. This is the siblings' choice (daisy.dts:77-78). On river, downstream L10 is the SAR sensor's cap_vdd, raised to 3.0 V (sdm632-river-common-overlay.dtsi:131-134, 146). In mainline river it is 2.8-3.0 V and not always-on (sdm632-motorola-river.dts:412-415).
  - L5 is forced always-on downstream (river-common-overlay:232-235), but it is the eMMC vdd-io (moto-common-overlay:31-32).
- MMC5603: the mainline driver has no regulator or mount-matrix code (mmc5633.c: 0 matches), and the binding is trivial-devices. So D1 cannot switch its supply; D1 instead shows whether the rail is already on.
- TMD3702: rail unknown; it is not needed until a driver exists.

(c) MOUNT MATRIX
- Registry accel map 700/701/702 = 2, -1, 3 (conf:126-128). The unit's own sns.reg at 0xa00 holds `02 ff 03`, so this map is what the ADSP actually used; the QRD override at conf:608 does not apply here.
- Magnetometer map is 1, 2, 3 (conf:142-144; sns.reg 0xd00).
- The gyro map 800 = -1, -2, 3 (sns.reg 0xc00) matches the QRD default and disagrees with the accel map, while gyro_2 (10400) = 2, -1, 3 agrees with it. st_lsm6dsx reads one orientation for both sensors (st_lsm6dsx_core.c:2922-2923), so use the accel map and check the gyro sign in D4.
- Android samples at rest (dump:325-374, 50 samples): about (0.19, -0.51, 9.87) m/s², magnitude 9.88. Gravity sensor: (0.32, 0.11, 9.80) (dump:250).
  - Gravity is on Android +Z with a positive sign, so the phone was lying flat, screen up.
  - Chip Z = phone +Z under either reading of the map.
  - Only one pose was recorded, so the dump cannot fix the X/Y signs.
- Qualcomm's SMGR source for the map is not public (two searches found nothing), so two readings remain:
  - Candidate A (more likely; it matches how newer Qualcomm registries spell orientation, "x: +y"): phone_x = +chip_y, phone_y = -chip_x. DT: `mount-matrix = "0","1","0", "-1","0","0", "0","0","1";`
  - Candidate B (the transpose): `"0","-1","0", "1","0","0", "0","0","1"`.
- Predicted raw chip readings, phone flat and screen up: A gives (+0.51, +0.19, +9.87); B gives (-0.51, -0.19, +9.87). The 0.5 difference is only a weak hint.
- Deciding test for D4: hold the phone upright in portrait. A predicts raw chip X near -9.8 m/s²; B predicts +9.8.
- Whether iio-sensor-proxy expects Android's sign convention is checked in D5.

(d) SNIPPETS. Files in `<SCRATCH>/pins/snippets/`. Each is meant for one LOCAL TEST ONLY dts commit.

D1, `d1-mag-i2c-gpio.dtsi`: an i2c-gpio bus `i2c-sensors` with SDA 14 and SCL 15 (open-drain), delay-us 2 (about 100 kHz), a pinctrl state (gpio function, 2 mA, bias-disable), and only `magnetometer@30` with compatible memsic,mmc5603.
- Unverified: whether the pull-up and sensor rails are on under Linux.
- The mmc5633 driver reads register 0x39 but never compares the ID (mmc5633.c:134-137). A successful probe therefore does not prove the chip is there; pass on plausible field values (25-65 µT total; Z negative when flat and screen up, as Android showed -37 µT, assuming identity orientation).
- Probe writes CTRL0 0x1b (SET then RESET) and CTRL1 0x1c (mmc5633.c:144-159).
- Build with `-m MMC5633 -m I2C_GPIO`: Nura has I2C_GPIO=y (config line 2800), which would touch the pins at boot. Blacklist `i2c_gpio,mmc5633`.
- i2c-gpio sets I2C_CLASS_HWMON (i2c-gpio.c:427), which allows legacy auto-detect probes. I checked: none of the 61 auto-detecting HWMON-class drivers is enabled in the Nura config, so no address other than 0x30 is touched. Keep it that way.

D2, `d2-claim-20-23.dtsi`: a TLMM pinctrl hog. GPIO 20, 21 and 23 get gpio function, input-enable (clears output enable, pinctrl-msm.c:496-520), 2 mA and pull-down. GPIO 22 gets gpio function, input-enable, 2 mA and no bias. This mirrors the SoC's spi_6 sleep state.
- Unverified: whether TZ/XPU protects these TLMM registers. A fault means a reset, and that is exactly the pass/fail question.
- Whether CS has an external pull-up. Without one, CS floats (harmless).
- It applies when the built-in TLMM driver probes at boot, so it cannot be held back as a module.

D3, `d3-imu-spi-gpio.dtsi`: a spi-gpio bus with sck 23, mosi 20, miso 21, cs 22 (active-low) and num-chipselects 1. Pinctrl: 20/22/23 at 2 mA with no bias; 21 at 2 mA with pull-down, so a silent bus reads 0x00. Child `imu@0` with compatible st,lsm6dsm, spi-max-frequency 1 MHz, spi-cpol plus spi-cpha (mode 3), st,disable-sensor-hub. No interrupts, supplies or mount-matrix.
- Unverified: the MOSI/MISO/CLK roles, SPI mode 3 (my reading of ST practice; not checked against the datasheet here), and the supplies (the driver falls back to dummies).
- spi-gpio ignores the speed setting: `spidelay` is a no-op (spi-gpio.c:88), so the real clock is however fast the TLMM can toggle. Not measured.
- Build with `-m SPI_GPIO` (not set in Nura, config line 2853); ST_LSM6DSX_SPI is already m (6480). Blacklist `spi_gpio,st_lsm6dsx_spi`.
- Running these blacklists means calling `scripts/river-ramboot-image.sh` by hand, because build-test-kernel.sh fixes `--blacklist "qcom_stats"` (its line 22).
- Pass: no "unsupported whoami" (st_lsm6dsx_core.c:1663-1672) and about 9.8 m/s² on raw Z when flat. A whoami of 0x00 means nothing drives MISO.

All three snippets compile with cpp and dtc against `sdm632-motorola-river.dts` with no new warnings (5 each, the same 5 as the unmodified dts).

(e) PINMUX-DUMP DECISION
The planned read of `/sys/kernel/debug/pinctrl/*/pinmux-pins` (docs/roadmap.md:162) is dropped. `pinmux_pins_show` (pinmux.c:614-680) prints only Linux's own records (mux_owner, gpio_owner and the mux setting Linux applied). It never reads TLMM hardware. For pins Linux has not claimed (14/15/20-23/42/43 today), it prints "(MUX UNCLAIMED) (GPIO UNCLAIMED)" whether or not the ADSP has muxed them to its own bus, so it cannot answer the ownership question. Only the gpio debugfs dump reads the hardware registers (msm_gpio_dbg_show, pinctrl-msm.c:654-724), and that is exactly the dump the hard limit forbids (feature-roadmap.md:40-41). The research notes say TZ-owned pins can reset the phone (river-subsystems-2026-12-10.md:1721, 2164). The roadmap therefore replaces the read with evidence (this table) plus D1 and D2: claiming the pins on the phone is the real ownership test, with a RAM-booted kernel as the way back (feature-roadmap.md:126-133). Striking the step in docs/roadmap.md is Track H work; I did not do it, because tracked files are off-limits for this task.

### Build evidence

No kernel was built, because D0 is evidence only. The only build-like step was a syntax check: cpp (-nostdinc -undef -D__DTS__ -x assembler-with-cpp, includes from the clone) followed by dtc -@. I ran it on the scratch file t-<snippet>.dts, which #includes the clone's sdm632-motorola-river.dts plus one snippet.
- Results: "d1-mag-i2c-gpio cpp rc=0 / dtc rc=0 / 5 warnings", "d2-claim-20-23 cpp rc=0 / dtc rc=0 / 5", "d3-imu-spi-gpio cpp rc=0 / dtc rc=0 / 5". The unmodified river dts gives "rc=0 / 5", so the snippets add no warnings.
- The 5 warnings all come from the existing dtsi: four unique_unit_address (i2c and spi nodes sharing an address) and one graph_child_address. The last line of the log is: "msm8953.dtsi:2309.10-2319.6: Warning (graph_child_address): /soc@0/usb@7000000/ports: graph node has single child node 'port@0'".
- Decompiling the D3 dtb shows spi-sensors with sck <tlmm 0x17>, mosi 0x14, miso 0x15, cs 0x16 active-low, and imu@0 with spi-max-frequency 0xf4240. In D2 the tlmm node carries pinctrl-0 pointing at sensors-spi-claim-state.
- dt-schema (dtbs_check) was not run.

### What it does to the hardware

None performed: no fastboot, adb, ssh or network contact with the phone. What each snippet would do on the phone:

D1 (i2c-gpio plus MMC5603 at 0x30):
- What it does: GPIO14/15 are switched from whatever the ADSP set to the gpio function, 2 mA, no bias. They are requested as open-drain high. The TLMM has no native open-drain, so gpiolib emulates it: high means input, so both lines are released and pulled up externally. Lines are pulled low only during transfers. Only frames addressed to 0x30 are sent, about 100 kHz, from the mmc5633 probe (writes to CTRL0 0x1b and CTRL1 0x1c on the magnetometer) and from reads. No other address is touched; no enabled driver auto-detects on this HWMON-class bus.
- If I2C_GPIO stays =y, this happens at boot. With -m and a blacklist it happens only at modprobe.
- Worst case: the TLMM config registers for 14/15 are XPU-protected, so the access faults and the phone resets (the D1 canary). The way back is any reboot to Nura's kernel.
- Other failures cause no harm: if the ADSP also drives the bus, its sensor I2C fails because the mux is per pin and Linux wins; if the rail is off, lines read low and transfers time out. The device at 0x1A sees the address byte but is never addressed.

D2 (claim 20-23 as inputs):
- What it does: at TLMM probe during boot, four pins get the gpio function with output disabled. 20/21/23 get weak pull-downs and CS (22) has no bias. Nothing is driven, and the result equals the SoC's own spi_6 sleep state.
- Worst case: an XPU fault on the TLMM register write, so the phone resets during boot. Because the kernel is RAM-booted, a reboot returns to Nura.
- Lesser effects: an ADSP SPI bus that was active loses its pins; CS floats if there is no external pull-up. Neither harms the hardware.

D3 (spi-gpio plus LSM6DSM):
- What it does: only at `modprobe spi_gpio` (blacklisted otherwise), pins 20-23 get the gpio function at 2 mA. MOSI (20) is driven low, CLK (23) low and then idle-high for mode 3, and CS (22) high (inactive). MISO (21) is an input with pull-down.
- Then st_lsm6dsx_spi reads WHO_AM_I (0x0F). Only if the answer is 0x6a does it reset and configure the IMU's own registers (output data rate, full scale). On a mismatch it stops with no writes. No interrupt line, regulator or sensor-hub master is used.
- Worst case: a pin role is wrong, so a 2 mA SoC output fights the IMU's SDO or another driver on the same net for the length of a transfer. The current is limited by the 2 mA setting. Expect garbage, not damage.
- Other worst cases: an XPU fault, so a reset (D2 tests this beforehand); the ADSP re-muxes the pins later, so reads silently turn to garbage. Rule: stop and re-examine on the desk, never permute pins on the phone.

### Test steps (as proposed)

```text
none (D0 is desktop-only; D1, D2 and D3 each need their own approval sheet devices/river/approvals/river<N>.md once a kernel is built)
```

### Open issues

- SMGR axis-map direction is not proven, because Qualcomm's sns_ddf source is not public. Candidate A is [0,1,0; -1,0,0; 0,0,1] and B is its transpose. Decide in D4 with one portrait pose: A gives raw chip X near -9.8 m/s², B near +9.8. The Android dump has only the flat, screen-up pose.
- SPI pin roles MOSI=20, MISO=21, CLK=23 rest on Qualcomm's pinctrl comment and the BLSP pin convention, not on river's board. CS=22 depends on the 0x1006 = BLSP2 QUP2 mapping, which is inferred.
- Sensor supplies are unknown. The registry gives vdd/vddio = 0x2 for all sensors, encoding undocumented. The L10 (VDD) / L6 (VDDIO) pairing comes from sibling phones. D1 shows whether the rail is already on; adding vdd-supply to D3 would change L10 votes and needs its own review.
- The SPI mode (3 chosen) and the real bit-bang clock rate are unverified. spi-gpio ignores spi-max-frequency (spidelay no-op, spi-gpio.c:88).
- Nura has CONFIG_I2C_GPIO=y. Without '-m I2C_GPIO' plus a blacklist, D1 touches GPIO 14/15 at boot instead of at modprobe. The D2 pinctrl hog always applies at boot. build-test-kernel.sh hard-codes --blacklist qcom_stats, so run scripts/river-ramboot-image.sh by hand with the right blacklist.
- The mmc5633 driver never checks the chip ID value (mmc5633.c:134-137) and has no mount-matrix or regulator support. D1 must pass on plausible field values, not on probe success.
- Gyro registry map 800 (-1,-2,3) contradicts the accel map (2,-1,3) and looks like a leftover QRD default. st_lsm6dsx applies one matrix to both sensors, so check the gyro sign separately in D4.
- The ADSP could re-mux the SSC pins at runtime if its sensor manager starts. That would silently break the Linux bit-banged buses; watch for intermittent garbage.
- Which LSM6DSM interrupt pin (INT1 or INT2) is wired to GPIO42, and its trigger and bias, are unknown (D4).
- Whether iio-sensor-proxy uses the same sign convention as Android (+g on the up axis) is unchecked (D5).
- The 'Moto dsp' at 0x1A on the same I2C bus (IRQ GPIO36) is unidentified. Never address it.
- docs/roadmap.md:162 still lists the pinmux read. Striking it is Track H work; I left it alone because tracked files were off-limits for this task.
- Other river units may carry an ICM40605 instead of the LSM6DSM (the registry lists both UUIDs). This unit is LSM6DSM according to both sns.reg and the Android dump.

### Review 1: safe-to-try-with-plan

| Finding | Severity |
| --- | --- |
| The report gets the state of docs/roadmap.md wrong. It says roadmap.md:162 'still lists the pinmux read' and that striking it is left for Track H. In fact the step is already struck and marked dropped. | minor |
| The hardware_actions for D3 claim 'The current is limited by the 2 mA setting.' That overstates it. TLMM drive-strength picks the output driver strength, not a hard current limit, so a short against another push-pull output can draw more than 2 mA. The conclusion (brief contention at 1.8 V during a few microseconds of transfer, very unlikely to damage anything) still holds, but the wording should say 'weakest driver setting' and not 'current limit'. | minor |
| Two time-mismatched samples are used as if they came from the same pose. (1) The Gravity sample cited at dump:250 (0.32, 0.11, 9.80) was taken. The accelerometer samples (dump:325-374) were taken. (2) The D1 pass criterion 'Z negative when flat and screen up, as Android showed -37 uT' uses magnetometer samples (dump:314-323), whose pose is not recorded. Treating the magnetometer Z sign as a flat-pose reference is therefore unproven. D1 should pass on total field magnitude (my recomputation: about 52 uT from (35.7, 9.6, -37.0)) and not on the Z sign. | minor |
| The blacklist instruction is incomplete. The report tells the reader to run river-ramboot-image.sh by hand with 'blacklist i2c_gpio,mmc5633' or 'spi_gpio,st_lsm6dsx_spi'. It does not say to keep qcom_stats, which build-test-kernel.sh always blacklists. Note too that modprobe.blacklist only stops udev/alias autoload, so the manual 'modprobe spi_gpio' step still works. | minor |
| D2 uses input-enable. The qcom TLMM binding forbids it (it wants output-disable), so dtbs_check would flag it. The driver still clears OE for input-enable, so the electrical behaviour is as described. | minor |
| The mount matrix direction is inherently a guess. The report says so correctly and gives a deciding portrait test, but the snippets must not hard-code candidate A before D4. | minor |

I found no blockers, and nothing in the snippets can harm the phone or the user. These parts of the report need correcting:

1. docs/roadmap.md:162 already strikes the pinmux read ('Dropped 2026-12-10'). Remove the open issue that says it still needs striking.
2. Reword the D3 worst case. TLMM drive-strength 2 mA is the weakest driver setting, not a hard current limit. Contention is still brief and low-risk.
3. The Gravity sample, the magnetometer samples and the accelerometer samples were taken at different times. Only the 50 accelerometer samples support 'flat, screen up'. Base D1's pass criterion on total field magnitude (about 52 µT, plausible 25-65 µT) and not on the Z sign.
4. When calling river-ramboot-image.sh by hand, keep qcom_stats in the blacklist: --blacklist "qcom_stats,i2c_gpio,mmc5633" for D1 and "qcom_stats,spi_gpio,st_lsm6dsx_spi" for D3, plus the same --extra list as build-test-kernel.sh. Then name the image to use.
5. D2's input-enable violates qcom,tlmm-common.yaml:78-79. Use output-disable, or note that it is kept on purpose for a local test.

Well supported: the I2C pins 14/15, the device addresses and IRQs on bus 4, IMU CS 0, IRQ 42, and the chip identity on this unit. Inferred: the SPI pin roles and the 0x1006 = BLSP2 QUP2 mapping. Guesses: the sensor supplies, the SPI mode, and which of the two mount-matrix candidates is right (D4 decides it). Snippet files are in \<SCRATCH>/pins/snippets/.

## Vibration: AW8691 driver, test kernel river10 (E1)

### Report

I built the river10 kernel and boot image on the desktop. They contain a driver for river's AW8691 vibration chip and a river dts node for it. Nothing ran on the phone; the boot image is not tested.

What I did:
1. Applied two patches from AW8695 v4 (lore thread 20261119-aw8695_haptic_fp4_driver-v4-0-9d107334bdb2@fairphone.com) with their authors kept: 1/4 (binding, Griffin Kroah-Hartman) and 2/4 (driver, Luca Weiss).
2. Added a LOCAL TEST commit with an AW8691 variant, checked against Motorola's driver (LineageOS android_kernel_motorola_sdm632, lineage-23.0, drivers/misc/awinic/aw869x/).

The AW8691 cannot simply reuse the AW8695 code. Its register list ends at 0x42 (aw869x_reg.h:7-56), while the AW8695 setup writes registers 0x46-0x77. Its loop register is at 0x0B; the AW8695 driver's loop register 0x0F is TRG3_WAV_P on the AW8691 (aw869x_reg.h:18,22). Its SYSCTRL bits are laid out differently (aw869x_reg.h:158-169). So the variant has its own setup, RAM load, start and stop, copied from Motorola's driver:
- Start/stop: aw869x.c:485-510, 1221-1306, 2147-2164.
- Setup: SYSCTRL standby and ANACTRL=0x01 (aw869x.c:1158-1160).
- Settings: 12 kHz PWM clock and 6.25 V boost, Motorola's long-vibration values (aw869x.c:1281-1284).
- RAM: base address 0x1000, as in Motorola's aw869x_haptic.bin header (TheMuppets proprietary_vendor_motorola_river, lineage-23.0; bytes 2-3 = 0x1000).
- Waveform: a new 59-sample sine. Motorola's waveforms repeat every 59-60 samples, which at 12 kHz is about 203 Hz; the motor is listed at 205 Hz in Motorola's river overlay (drv2624 node).

Safety changes (they apply to both chips):
- Register 0x00 is never written. The vendor soft reset (0xAA, v4 patch line 981 in the mbox) is replaced by a reset-GPIO pulse, and the driver's register layer refuses writes to 0x00-0x02.
- Register 0x02 is read. Motorola's code reads it freely (aw869x.c:2279, 2289, 2309, 2367) and does not warn against it.
- Every vibration has a hard time limit: a timer stops it after `max_play_ms` (default 5000 ms, allowed 10-10000, writable at runtime). In the original driver an effect with no length ran until stopped.
- If a stop fails over I2C, the driver holds the chip in reset.
- On unload, failed probe or shutdown, the driver stops the motor and holds the chip in reset. It writes nothing to a chip whose ID did not match.
- The ID read retries 5 times with a reset pulse each time, as Motorola's probe does (aw869x.c:2429-2459).
- I fixed two problems an automated reviewer reported on the v4 thread: the driver could still run queued work after the module was unloaded, and a vibration request could be lost after resume.
- `aw8691_max_gain` sets the strength at full magnitude: default 0x0e (Motorola's long gain), maximum 0x20 (Motorola's short gain).

3. Added a LOCAL TEST river dts commit with the node at 0x5b on i2c_2:
- Reset: `reset-gpios = <&pmi632_gpios 8 GPIO_ACTIVE_LOW>`. This replaces river-test4's pin setting that drove GPIO 8 high.
- Interrupt: `interrupts-extended = <&pm8953_gpios 5 IRQ_TYPE_EDGE_FALLING>`, falling edge as in Motorola's driver (aw869x.c:2643).
- Interrupt pin: Motorola's `haptic_irq_default` settings (bias-disable, power-source 3).

The safety limits are untouched: nothing uses GPIO 0-3 or 96-99, pmi632_vib stays disabled, nothing sets a voltage on pm8953_s4, the generic sound card stays off, and none of PR #239's charger code is used. I did not modify, commit to or write into the nura repo or its artifacts/ folder.

Commits:

- 3172a2580202 dt-bindings: input: Add compatibility for Awinic AW8695 (author Griffin Kroah-Hartman, applied from v4 1/4)
- 1fa7dd84644e Input - aw8695: Add driver for AW8695 haptics (author Luca Weiss, co-developed by Griffin Kroah-Hartman, applied from v4 2/4)
- 834864ffba43 LOCAL TEST ONLY: Input: aw8695: AW8691 variant, no soft reset, bounded play time (also adds awinic,aw8691 to the binding and Kconfig help)
- cf72afe40b39 LOCAL TEST ONLY: river: AW8691 haptics node on i2c_2

### Build evidence

Quick W=1 checks (O=\<SCRATCH>/haptics/qb, CONFIG_INPUT_AW8695=m, after modules_prepare):
- `make W=1 drivers/input/misc/aw8695.o` ended with ' CC [M] drivers/input/misc/aw8695.o' and no warnings.
- `make W=1 drivers/input/misc/` returned rc=0 with 0 compiler 'warning:' lines. The only W=1 messages were two kernel-doc notes in the existing qcom-spmi-haptics.c (lines 195 and 696).
- `make W=1 qcom/sdm632-motorola-river.dtb` printed only ' DTC arch/arm64/boot/dts/qcom/sdm632-motorola-river.dtb' and returned rc=0. Decompiling the dtb shows haptics@5b with compatible "awinic,aw8691", reg 0x5b, interrupts-extended <pm8953_gpios 5 2>, reset-gpios <pmi632_gpios 8 1>, and no haptics-reset-release state.
- dt_binding_check / dtbs_check were not run: dtschema (dt-validate) is not installed.

Full build: `build-test-kernel.sh <worktree> -river10 <SCRATCH>/out-river10 -m INPUT_AW8695`. Last lines of run.log:
'drivers/power/supply/qcom-smbchg.c:1126:13: warning: variable 'ret' is uninitialized when used here [-Wuninitialized]'
'drivers/soc/qcom/pmic-sec-write.c:30:5 / :64:5: warning: no previous prototype ...'
'release 7.1.3-river10-gcf72afe40b39' / 'modules: 101 copied for 99 names' / 'exit=0'
The three warnings are in existing files; build.log has no aw8695 warnings (only the 'CC [M] aw8695.o', 'aw8695.mod.o', 'LD [M] aw8695.ko' lines). modinfo shows the parameters max_play_ms and aw8691_max_gain and the aliases for awinic,aw8691 and awinic,aw8695.

Boot image: `scripts/river-ramboot-image.sh` with the same arguments as the build script but `--blacklist "qcom_stats,aw8695"`. Last lines:
'cmdline ... panic=10 modprobe.blacklist=qcom_stats,aw8695'
'sha256 f2e05c2441c0635ff72c33402c4c7b3490cb4c6a3723bdbf33caeca247c0588c .../img-haptics/ramboot-7.1.3-river10-gcf72afe40b39.img'

### What it does to the hardware

None performed: desktop only, no command reached the phone. Below is what the driver does on river once Alexander runs modprobe. "Changes bits" means a read-modify-write that writes only if the value changes. Register numbers are from Motorola's aw869x_reg.h.

AT BOOT (module blacklisted): only the pin setup applies. Nothing touches PMI632 GPIO 8 any more: river-test4's drive-high setting is removed, so the pin keeps whatever state the boot chain left (in river3 the chip did not answer). PM8953 GPIO 5 is untouched until the driver binds.

AT PROBE (modprobe aw8695):
- Pins: PMI632 GPIO 8 set to push-pull, low drive strength, then requested as output with reset asserted (line low). PM8953 GPIO 5 set to input, bias-disable, power-source 3.
- Reset and ID, up to 5 tries: reset low 1-2 ms, release, wait 3.5-4 ms, read 0x00 and expect 0x91; 2-3 ms between tries. On a wrong ID the driver writes nothing to the chip and holds reset low.
- Read 0x02 (SYSINT, clears the chip's interrupt flags).
- 0x04 SYSCTRL: set bit0 (standby).
- 0x36 ANACTRL = 0x01.
- 0x03 SYSINTM: set bits 4 and 3 (mask the FIFO interrupts, which this driver never uses).
- 0x2E PWMDBG: bits 6:5 = 11b (12 kHz).
- 0x34 BSTCFG: bits 7:3 = 00001b (6.25 V boost); the peak-current bits are untouched.
- RAM load: 0x04 set bit5 (RAMINIT on); 0x21=0x10, 0x22=0x00 (base address 0x1000); 0x23=0x04, 0x24=0x00, 0x25=0x0C, 0x26=0x00 (FIFO thresholds); 0x40=0x10, 0x41=0x00 (RAM address); 64 single-byte writes to 0x42: header 01 10 05 10 3F, then the 59 sine bytes; 0x04 clear bit5.
- Then it requests the falling-edge interrupt and registers input device "aw8691".

PER EFFECT START (rumble level L above 0):
- First the stop sequence: 0x04 set bit0, wait 1-2 ms, 0x04 clear bit5, read 0x04 to check standby.
- 0x39 DATDBG = gain = ceil(L * aw8691_max_gain / 0xFFFF). Range 1..0x0E by default, at most 0x20. fftest strong rumble (0x8000) gives 0x08, weak rumble (0xC000) gives 0x0B.
- 0x07, 0x08, 0x09, 0x0A = 0x01 (waveform 1 in all four slots).
- 0x04 clear bit3 (RAM mode).
- 0x2B DATACTRL set bit3 (repeat).
- 0x04 clear bit0 (active), then set bit5 (RAMINIT).
- Read 0x02.
- 0x05 = 0x01 (GO).
- The time-limit timer starts with the first start of a vibration; changing the level does not extend it.

PER STOP (level 0, end of effect, time limit, input close, suspend, unload, shutdown):
- 0x04 set bit0 (standby), wait 1-2 ms, 0x04 clear bit5, read 0x04.
- If this fails or bit0 is not set, reset is held low and further plays are refused.
- Unload and shutdown also hold reset low afterwards.

INTERRUPT: reads 0x02, 0x30, 0x01 only.

NEVER: a write to 0x00, 0x01 or 0x02 (blocked in the driver's register layer); any access above 0x42; the AW8695-only registers 0x2D, 0x31-0x33, 0x35, 0x3E; the boost-mode bit (SYSCTRL bit 2 stays at its reset default, as in Motorola's driver).

Unverified: what the gain register 0x39 does exactly (Motorola writes 0x0E/0x20), the reset defaults of SYSINTM and of the boost mode, and whether power-source 3 is valid for PM8953 GPIO 5 in mainline (if not, pin setup fails with -EINVAL and the driver does not load; that harms nothing).

### Test steps (as proposed)

```text
river10 haptics session (E2/E3). Every step needs Alexander's approval of the river10 sheet first. Battery at least 3.6 V before starting; stop if it falls below.
0. Boot <SCRATCH>/out-river10/img-haptics/ramboot-7.1.3-river10-gcf72afe40b39.img (sha256 f2e05c24...) the hands-free way, after copying its module folder 7.1.3-river10-gcf72afe40b39 to the phone (new folder only). Check:
   - `uname -r` = 7.1.3-river10-gcf72afe40b39
   - /proc/cmdline contains modprobe.blacklist=qcom_stats,aw8695
   - `lsmod | grep aw8695` prints nothing
   - dmesg has no Oops/WARNING
1. `sudo modprobe aw8695`. Expect dmesg 'aw8691 ready, play time limit 5000 ms'. Failure signs:
   - 'Chip ID mismatch' or 'Failed to read ID register': no further steps.
   - a pinctrl error -22 on gpio5: power-source 3 rejected, see open issues.
   - 'Failed to init aw8691 sram'.
   Confirm with `readlink /sys/bus/i2c/devices/0-005b/driver` (ends in aw8695) and `grep -i 005b /proc/interrupts`.
2. Input device: `grep -A6 aw8691 /proc/bus/input/devices` shows Name="aw8691" and Handlers=eventN; `cat /sys/class/input/eventN/device/capabilities/ff` is not 0.
3. fftest needs `fftest` from Alpine's linuxconsoletools; installing it changes files on the phone, so it needs its own yes. Lengths are from fftest.c:309-330: effect 4 (strong rumble 0x8000) and effect 5 (weak rumble 0xC000) both last 5000 ms; effect 4 starts after 1000 ms. The other effects fail to upload; that is expected.
   - Short pulse: `echo 300 | sudo tee /sys/module/aw8695/parameters/max_play_ms`, then `sudo fftest /dev/input/eventN` and type 5. Expect about 0.3 s of buzz and dmesg 'Play time limit (300 ms) reached, stopping'.
   - Long pulse: `echo 5000 | sudo tee .../max_play_ms`, then effects 5 and 4. Expect about 5 s each, stopping by itself.
   - Strength: optionally `echo 0x20 | sudo tee /sys/module/aw8695/parameters/aw8691_max_gain` (Motorola's short-vibration gain, the highest allowed), then effect 5 again. Alexander notes how strong each feels.
4. Auto-stop check:
   - `echo 2000 | sudo tee .../max_play_ms`, then effect 5. The buzz must end at about 2 s, before fftest's 5 s, with the 'Play time limit (2000 ms)' line.
   - Start effect 5 again and press Ctrl-C at once: the buzz must stop when fftest exits (input close).
5. Suspend/resume:
   - Idle: `sudo rtcwake -m mem -s 15` (or the s2idle method used earlier); after resume dmesg has no aw8691 errors, and effect 5 still plays.
   - During playback: start effect 5, then suspend within 1-2 s. The motor must stop at suspend and must not restart after resume until a new effect is played.
6. rmmod: `sudo rmmod aw8695`. The input device disappears and the chip is held in reset. Optional single read `sudo i2cget -y 0 0x5b 0x00` should now fail (no answer in reset). Then `sudo modprobe aw8695` again: the probe must pass again (step 1 messages).
7. Collect dmesg (redacted) to devices/river/logs/; reboot to Nura's kernel.
STOP CONDITIONS: the motor runs past the time limit, a 'Failed to stop ... holding the chip in reset' line, any UVLO/over-current/over-temperature interrupt line, Oops/WARN, or the phone warms. Way back: `sudo rmmod aw8695` (holds the chip in reset) or reboot.
```

### Open issues

- Two AW8691 values are guesses: RAM base 0x1000 is taken from Motorola's waveform file, and the 12 kHz sample rate is worked out from that file's ~59-sample period at Motorola's 12KB clock setting. Neither is from a datasheet.
- The strength setting is unclear. What register 0x39 does is not documented; the default gain 0x0E (Motorola's long-vibration value) may feel weak. aw8691_max_gain can be raised at runtime up to 0x20 (Motorola's short-vibration gain), and no higher.
- The boost-mode bit (SYSCTRL bit 2), SYSINTM and SEQ_LOOP stay at their reset defaults, as in Motorola's driver; their values are not known.
- Writing the RAM byte by byte follows Motorola; the RAM contents are not read back to check them.
- The interrupt pin copies Motorola's power-source 3. If PM8953 GPIO 5 is an LV/MV pad type in mainline, the pin setup returns -EINVAL and the driver does not load. Fix: drop power-source from haptics_irq_default.
- The AW8695 code path also changed (soft reset replaced by a reset pulse, register-0 writes blocked) but cannot be tested on river.
- No dtbs_check or dt_binding_check: dtschema is not installed on the desktop.
- fftest is not known to be on the phone. Installing linuxconsoletools is a change on the phone and needs a separate yes.
- None of these commits may be submitted upstream: Nura and msm8953-mainline refuse AI-assisted work, and the ported v4 patches belong to their authors.

### Review 1: safe-to-try-with-plan

| Finding | Severity |
| --- | --- |
| The session sheet says the other fftest effects fail to upload. That is wrong. ff-memless emulates FF_PERIODIC whenever FF_RUMBLE is set, so fftest effect 0 (a 20 s sine) uploads and plays if typed. max_play_ms still caps it, but the envelope changes the level every ~50 ms, and each change runs aw8691_play_sine again (standby, 1 ms, restart). That gives a stuttering buzz and a lot of I2C traffic, which would confuse the test. | minor |
| The wrong boot image still sits next to the right one: out-river10/img/ramboot-7.1.3-river10-gcf72afe40b39.img has the same file name and blacklists only qcom_stats. If it were booted, udev would autoload aw8695 at boot. That breaks roadmap principle 2 (a new driver is blacklisted and loaded by name). It would not drive the motor, because probe never sets GO. | minor |
| Byte 0 of the RAM library header is 0x01, copied from AW8695 v4. Motorola's river library at the same base 0x1000 starts with 0x85. Its start/end table layout is the same: 6 waveforms, first start 0x1019 = 0x1000 + 1 + 6*4. How the AW8691 uses that first byte is undocumented. If it matters, the likely failure is no vibration rather than damage. | minor |
| The IRQ handler only logs over-current, over-temperature and UVLO. It does not stop playback; the chip's own protection and max_play_ms are the only stops. Motorola's driver behaves the same way, so this is not a regression. | minor |
| The hard limit applies to each playback, not in total. After the limit fires, level returns to 0, and any new non-zero level (a new effect, an EV_FF replay count above 1, or the next memless replay) starts a new 5 s window. That is still bounded by userspace's effect lengths, and nothing can make it run forever. The report's 'every vibration has a hard time limit' is accurate, but readers should know it is per start. | minor |
| The first modprobe of a motor driver belongs to the roadmap's 'needs a person watching' category. The sheet should say that step 1 onward runs only with Alexander holding the phone, not unattended under the standing yes. Installing linuxconsoletools is already marked as needing its own yes, which matches roadmap line 61-63 (installed system files). | minor |

Corrections to the report: (1) The report and sheet say fftest's 'other effects fail to upload'. Effect 0 (periodic sine, 20 s) does upload and play, because ff-memless emulates FF_PERIODIC (ff-memless.c:533-536). (2) The report's 'bytes 2-3 = 0x1000' is right, but bytes 0-1 of the blob are a checksum and byte 4 (the header's first byte) is 0x85, not the 0x01 the driver writes. (3) On the AW8691 the regmap also refuses writes to 0x15-0x1F and above 0x42, not only 0x00-0x02. That is harmless and matches Motorola's access table. (4) The time limit applies to each start of a vibration, not in total. Everything else I checked matches the code and outputs. Reviewer build dir: \<SCRATCH>/haptics-driver-review0/qb. Nothing was run against the phone, and nothing in the worktree or the nura repo was modified.

