# River: audio, spi_7 ownership and haptics (research, 2026-12-10)

Research notes, not text or code for submission. Four topics researched from Motorola's
downstream kernel and device tree (LineageOS `android_kernel_motorola_sdm632`, `lineage-23.0`)
and the local mainline tree; each report is followed by a second pass that tried to refute
it. **Read the corrections**: they override the report where they disagree. Nothing here was
run on the phone. Dts snippets are LOCAL TEST material.

| Topic | Verdict on its proposed first step |
| --- | --- |
| River's audio hardware, from Motorola's sources | needs-changes |
| What mainline has and lacks for river audio | needs-changes |
| Who owns spi_7 (GPIO 135-138): Linux or TrustZone | safe-to-try |
| The haptics chip: which one, and why it did not answer | needs-changes |

## River's audio hardware, from Motorola's sources

### Report

Desktop-only research; nothing touched the phone, the repo or the kernel clone. Downloads are in \<SCRATCH>/audio/ (ds/ = Motorola kernel files, dev/ = LineageOS river device tree files). "DS:" below means https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/arch/arm64/boot/dts/qcom/.

The earlier map holds: CS47L35 on spi_7, audio over SLIMbus, CS35L41 at 0x40 on i2c_2, PM8953 analog codec off. Four points need correcting or adding:

- **MCLK2:** the dts has no clock property for the codec. The 32 kHz reference arrives on PM8953 GPIO6 (function "dtest3"), not from a clock node.
- **DCVDD:** it is listed as pm8953_s4, whose range on SDM632 is 1.036 to 2.04 V. The driver only enables it and never sets a voltage, so the real core rail is not known from source.
- **Generic msm8953 audio pins collide with river's Cirrus pins:** GPIO 68 (codec reset), 63 (amp IRQ) and 94 (amp reset) are generic codec pins in the base tree. This is concrete evidence for the "do not enable the generic codec" rule.
- **Pins 135-138:** spi_7 is exactly GPIO 135-138, the range Motorola lists as tz_gpio. The downstream kernel still drives spi_7 on them.

**Include chain.** sdm632-river-base.dts → sdm632-moto-base.dtsi → sdm632.dtsi → msm8953.dtsi (→ msm8953-audio.dtsi → msm-audio-lpass.dtsi, msm8953-wsa881x.dtsi), then sdm632-regulator.dtsi, then sdm450-pmi632.dtsi. Each board overlay (evt, evt2, dvt1b, na-evt, na-evt2) includes sdm632-river-common-overlay.dtsi → sdm632-moto-common-overlay.dtsi → sdm632-moto-pinctrl-overlay.dtsi, sdm632-river-pinctrl-overlay.dtsi, sdm632-river-audio-overlay.dtsi. All audio hardware is in sdm632-river-audio-overlay.dtsi and is the same for every revision. The only per-revision differences:
- EVT and EVT2 set qcom,model "msm8952-madera-epout-snd-card".
- NA overlays swap the amp tuning files to the -na.bin variants and use usecase indexes 4-7.
Which overlay the bootloader picks for XT1962-4 is unverified.

**1. Codec (DS:sdm632-river-audio-overlay.dtsi:181-301)**
- compatible "cirrus,cs47l35", reg 0 (chip select 0) on spi_7, spi-max-frequency 26 MHz.
- spi_7 is BLSP2 QUP3 at 0x7af7000, BAM 0x7ac4000, IRQs SPI 301 and 239, bus max 50 MHz, BAM pipes 8/9 (DS:sdm632-moto-common-overlay.dtsi:179-200).
- Reset TLMM 68: pinctrl output-high, pull-up, 2 mA. IRQ TLMM 46: type 0 (none, so the driver falls back to level-low), pull-up.
- MCLK: PM8953 GPIO6, function "dtest3", output-low, no pull. The overlay removes GPIO6 from qcom,gpios-disallowed (base has <3 6>, DS:pm8953.dtsi:118; overlay sets <3>, audio-overlay:117). The machine driver uses FLL1 from MCLK2 at 32768 Hz when idle and from SLIMCLK at 1.536 MHz while streaming, with SYSCLK 98.304 MHz and DSPCLK 147.456 MHz (techpack/audio/asoc/msm8952-slimbus.c:75-77, 3221-3262, 3318-3394). That GPIO6/dtest3 carries the PMIC sleep clock is inferred, unverified.
- Supplies: AVDD, DBVDD1, DBVDD2, CPVDD, CPVDD1, CPVDD2 = pm8953_l6 (1.8 V, DS:msm8953-regulator.dtsi:180-185). DCVDD = pm8953_s4. SPKVDD = dummy_vreg. No MICVDD-supply (internal charge pump; CONFIG_REGULATOR_MADERA_MICSUPP=y, river_defconfig:2536).
- Properties:
  - gpio-defaults: 16 entries; GPIO3 = 0x40, GPIO5/6 untouched, the rest 0x2000/0xf000.
  - micbias1 and micbias2: 2600 mV.
  - inmode <0 0 0 1 / 0 0 0 0>: only IN1BR single-ended, everything else differential analog; no digital mics.
  - out-mono <0 1 0 0 0 0>.
- Jack detection (cirrus,accdet acc@1): JD1 pin (no jd-use-jd2, no jd-invert), micd-clamp-mode 0x4 (JD1 low), micd-configs <0 1 2 0 0>, gpsw <1 0>, four button ranges (hook, voice assist, vol up, vol down).
- SLIMbus device: "cirrus,madera-slim-audio", elemental-addr [00 00 60 63 FA 01] = manufacturer 0x01FA, product 0x6360, device 0, instance 0. Logical address is assigned at runtime. Channels: RX 144-149, TX 128-134 (sound/soc/codecs/madera-slimbus.c:53-69).
- Codec DSP firmware: marley-dsp1-ultrasound.wmfw/.bin, marley-dsp2-aov-frontend.wmfw + marley-dsp2-aov-vrgain.bin, marley-dsp3-aov-control.wmfw + marley-dsp3-aov-model.bin. These are for ultrasound and always-on voice, not for plain playback.

**2. Speaker amp (audio-overlay:129-179)**
- "cirrus,cs35l41" at 0x40 on i2c_2 (BLSP1 QUP2, 0x78b6000, TLMM 6/7).
- Reset TLMM 94, IRQ TLMM 63 (type 0), both pull-up.
- VA and VP = dummy_vreg, so the real rails are unknown.
- Boost: peak 4500 mA, inductor 1000 nH, capacitor 15 µF. asp-sdout-hiz = 1. gpio-config2: src-select 4, output enabled.
- Audio reaches it from the codec's AIF1 over I2S: DAI link "MADERA-AMP", cs47l35-aif1 → cs35l41-pcm, codec is clock master, 48 or 96 kHz, 2 channels, S16, SCLK 1.536 MHz, control prefix "SPK" (techpack/audio/asoc/msm8952-dai-links.c:24, 78-83, 302-367, 530-547).
- Firmware: cs35l41-dsp1-spk-prot.wmfw/.bin, cs35l41-dsp1-spk-cali.bin, cs35l41-dsp1-spk-diag.wmfw, plus the ADSP-side crus_sp_rx0..7.bin tunings (msm-cirrus-playback on AFE port 16384, audio-overlay:376-381; LineageOS proprietary-files.txt:36-41, 320-327).

**3. Routing (LineageOS android_device_motorola_river, lineage-23.0, audio/mixer_paths.xml)**
- Speaker: SLIMRX1 → AIF1TX1 → CS35L41 (lines 763-770).
- Earpiece: codec SPKOUT, mono class-D (lines 784-801). The EVT variant file uses EPOUT through "HPOUT1 Demux" (lines 791-797).
- Headphones: SLIMRX5/6 → HPOUT1L/R (lines 809-819).
- Mics: mic1 = IN1L (mux A = IN1AL), mic2 = IN2L, mic3 = IN2R, headset mic = IN1R mux B (IN1BR) (lines 17-18, 201-205, 748-760, 827-834). Bias routing in the dts: IN1AL and IN2L on MICBIAS2A, IN2R on MICBIAS2B, IN1BR on MICBIAS1B, IN2L also through GPSW (audio-overlay:368-373).
- No external switches: cdc_us_euro_sw, cdc_comp_gpios and all WSA pin groups are disabled (audio-overlay:15-61). No HAC, ear-amp or USB-C audio switch GPIO appears in the river overlays.

**4. SoC side**
- Sound card: node sound-madera, "qcom,msm8952-audio-slim-codec", model "msm8952-madera-snd-card", qcom,cs47l35-cs35l41-intf, qcom,wcn-btfm, reg 0xc051000/0xc051004/0xc055000/0xc052000 (audio-overlay:303-374).
- SLIMbus controller: one node only, slim@c140000 "qcom,slim-ngd" (NGD), BAM at 0xc104000, IRQs SPI 163 (NGD) and 180 (BAM), qcom,apps-ch-pipes 0x600000, qcom,ea-pc 0x200, cell-index 1 (DS:msm8953.dtsi:830-841). There is no non-NGD controller node, and CONFIG_SLIMBUS_MSM_CTRL is off (river_defconfig:2062-2064).
- Back ends (msm8952-dai-links.c:369-510):
  - codec DAI slim1: SLIMBUS_0_RX/TX (16384/16385, main playback, capture and voice), SLIMBUS_3_RX/TX, SLIMBUS_4_RX.
  - codec DAI slim2: SLIMBUS_1_RX/TX (echo reference SLIM_1_TX), SLIMBUS_5_RX (headphones), SLIMBUS_6_RX.
  - hostless: SLIMBUS_4_TX, SLIMBUS_2 (ultrasound).
- ADSP: loaded by PIL as "adsp" (DS:msm8953.dtsi:2017-2056) and is the SLIMbus master. ACDB files: Bluetooth, General, Global, Handset, Hdmi, Headset, Speaker _cal.acdb (proprietary-files.txt:27-33).
- Build note: the Cirrus drivers are compiled from an out-of-tree vendor/cirrus/audio/dlkm (techpack/audio/asoc/Kbuild:85-87, 212-222). The in-tree sound/soc/codecs copies are not referenced by that Makefile, so they may not be exactly what shipped.

**5. GPIO table**

| Pin | Function | Source |
|---|---|---|
| TLMM 135 | spi_7 CLK | sdm632-moto-pinctrl-overlay.dtsi:15-27 |
| TLMM 136 | spi_7 CS0 | same, 43-54 |
| TLMM 137 | spi_7 MOSI | same, 15-27 |
| TLMM 138 | spi_7 MISO | same, 15-27 |
| TLMM 68 | CS47L35 reset | audio-overlay:80-87, 193 |
| TLMM 46 | CS47L35 IRQ | audio-overlay:72-78, 190 |
| TLMM 6, 7 | i2c_2 SDA/SCL (shared with haptics, SAR sensor, TPS61280) | msm8953-pinctrl.dtsi:822-830 |
| TLMM 94 | CS35L41 reset | audio-overlay:96-103, 136 |
| TLMM 63 | CS35L41 IRQ | audio-overlay:88-94, 137 |
| PM8953 GPIO6 | codec MCLK2 | audio-overlay:119-126 |

- The SLIMbus clock and data pads have no pinctrl entry in these files (unverified which pads they are).
- **Audio pins in 135-138:** all four spi_7 pins. River's qcom,tz_gpio list is 0-3 and 135-138 (DS:sdm632-river-common-overlay.dtsi:28-38). I found no consumer of that property in pinctrl-msm.c, gpiolib.c or gpiolib-sysfs.c.
- **Audio pins in 96-99:** none on river. The generic WSA reset is GPIO 96 (msm8953-pinctrl.dtsi:1261-1263) and river disables it.
- **Conflicts with the generic msm8953 audio pins:**
  - GPIO 68 is also cdc_pdm comp (67/68) and ext_amp_ctrl.
  - GPIO 63 is cross_conn_det.
  - GPIO 94/95 are wsa_vi.
  - The mainline tree has cdc_pdm_comp_lines on 67/68 (local msm8953.dtsi:1217-1228 on river-custom).

**Mainline side (river-custom, read-only).** spi_7 exists with pins and blsp2_dma 8/9 (msm8953.dtsi:1335-1365, 2745-2762). pm8953_l6 is always-on at 1.8 V; pm8953_s4 is 1.036-2.04 V and supplies L4-L7 (sdm632-motorola-river.dts:355-395). tlmm reserves only 0-3 and 96-99 (dts:489). There are no SLIMbus nodes.

### Proposed first step

Goal: one kernel log line, "CS47L35 silicon revision N", from a RAM-booted test kernel. Nothing is installed on the phone. This is a write to phone hardware state, so it needs Alexander's yes for the exact boot command, and it should wait until the pin 135-138 question is settled (see risks).

**Kernel config (modules, loaded by hand):** MFD_MADERA=m, MFD_MADERA_SPI=m, MFD_CS47L35=y. MFD_MADERA selects MADERA_IRQ and PINCTRL_MADERA (local drivers/mfd/Kconfig:346-353). Leave GPIO_MADERA, the micsupp regulator, SND_SOC_CS47L35, SLIMBUS and CS35L41 off. Keep the modules from auto-loading (blacklist madera and madera_spi) so the probe happens only on modprobe.

**dts (LOCAL TEST, not for submission):**
```
/* LOCAL TEST */
/ { cs47l35_dummy: regulator-cs47l35-dummy { compatible = "regulator-fixed"; regulator-name = "cs47l35-dummy"; }; };
&spi_7 {
	status = "okay";
	audio-codec@0 {
		compatible = "cirrus,cs47l35";
		reg = <0>;
		spi-max-frequency = <1000000>;	/* Motorola: 26000000 */
		interrupts-extended = <&tlmm 46 IRQ_TYPE_LEVEL_LOW>;
		interrupt-controller; #interrupt-cells = <2>;
		gpio-controller; #gpio-cells = <2>;
		reset-gpios = <&tlmm 68 GPIO_ACTIVE_HIGH>;
		AVDD-supply = <&pm8953_l6>;
		DBVDD1-supply = <&pm8953_l6>;
		DCVDD-supply = <&cs47l35_dummy>;
	};
};
```
Left out on purpose: clocks (no MCLK2, the driver only warns), any PM8953 GPIO6 setup, cirrus,* properties, the amp, SLIMbus. The reset flag is ignored by the driver, which sets raw levels (madera-core.c:279, 284).

**What it drives:**
- Pins: TLMM 135/137/138 and 136 switch to blsp_spi7 (135/137/138 at 12 mA, 136 at 2 mA). TLMM 68 becomes an output, low then high. TLMM 46 becomes an interrupt input. No pin in 96-99.
- Clocks: GCC_BLSP2_QUP3_SPI_APPS_CLK and GCC_BLSP2_AHB_CLK; DMA channels 8/9 of blsp2_dma.
- Regulators: only reference counts on pm8953_l6 (already always-on). pm8953_s4 is not referenced, so no RPM request is sent.

**Chip accesses in order (local madera-core.c:497-746):**
1. Reads of IRQ1_RAW_STATUS_1 until BOOT_DONE (25 ms limit).
2. Read of register 0x0; expect 0x6360.
3. Only if the ID matches: write IRQ1_STATUS_1 (acknowledge boot done), read HARDWARE_REVISION, write the cs47l35 patch table (0x460 onward, cs47l35-tables.c:17), set CLOCK_32K_1 to enabled with source MCLK2.
4. The IRQ child writes interrupt mask registers and claims the GPIO 46 interrupt (irq-madera.c:161-223). The pinctrl child writes nothing without DT pin states.
5. After 100 ms idle the core runtime-suspends; a later resume hard-resets the chip through GPIO 68.

**Reading the result:**
- "CS47L35 silicon revision N": codec alive, SPI wiring and reset confirmed.
- "Polling BOOT_DONE_STS timed out" or "Unknown device ID": the chip is unpowered (DCVDD rail not up under mainline), held off, or SPI is not reaching it. The driver then puts reset low again and exits.

**Abort conditions:** any crash or hang at modprobe (possible TrustZone ownership of 135-138), or an interrupt storm on GPIO 46.

### What the check corrected (first step: needs-changes)

Changes the proposed first step needs (it stays LOCAL TEST and needs Alexander's yes for the exact boot command, and must wait until the measurement finishes):

1. **Add TLMM pin states to the codec node, as Motorola does.** Motorola's are in DS:sdm632-river-audio-overlay.dtsi:71-87 and 194-195.
   - GPIO 46: function gpio, bias-pull-up, 2 mA, input.
   - GPIO 68: function gpio, 2 mA, no output-high in the state, so the driver's GPIOD_OUT_LOW decides the first level.
   - pinctrl-0 must reference only TLMM states. madera-pinctrl shares the codec's DT node (local drivers/pinctrl/cirrus/pinctrl-madera-core.c:1011), and its hog lookup skips states that belong to another controller.
   - Without the pull-up on 46, a level-low IRQ while the chip is in reset (which happens on every runtime resume) risks an interrupt storm.

2. **Keep the reset flag GPIO_ACTIVE_HIGH.** The initial GPIOD_OUT_LOW request does honour the flag (madera-core.c:389-397).

3. **Say how the modules reach the phone.** They have to be packed into the RAM-boot initramfs together with the modprobe.d blacklist. Copying them to the rootfs is a separate write to the phone that needs approval.

4. **Treat GPIO 135-138 / TrustZone as a real blocker, with both sources shown.**
   - Against: Motorola's tz-gpio binding text says the AP crashes if it touches the listed GPIOs (\<SCRATCH>/spi7-trustzone-verify/tz-gpio.txt). The downstream path of that file was not recorded, so cite it as unverified.
   - For: Motorola's own kernel muxes these pins and drives spi_7 on them with qcom,use-pinctrl.
   - Mainline does more TLMM writes than downstream. Its spi_7 sleep state switches 135-138 to function "gpio" with pull-down on 135/137/138, and CS 136 floats (bias-disable) (local msm8953.dtsi:1351-1365). Downstream keeps blsp_spi7 in sleep (moto-pinctrl-overlay:29-67).
   - blsp2_dma is qcom,controlled-remotely (local msm8953.dtsi:2614-2625). For the smallest test, consider dropping dmas/dma-names from spi_7 in the LOCAL TEST overlay so no BAM channel is touched.

5. **Reading a DCVDD dummy result.** The dummy switches nothing, so no rail can be set to a wrong voltage. A pass proves DCVDD is already powered by the board; a timeout cannot tell an unpowered DCVDD from a SPI or reset fault. Mark the '~1.2 V DCVDD' figure as unverified (no datasheet cited).

6. **Persistent state.** None expected beyond the current boot. Register writes (IRQ ack, cs47l35 patch, CLOCK_32K_1, IRQ masks) are volatile. GPIO 68 is left output-low after a failure or removal until reboot. There is no SPI write before the ID check. Regulators only get reference counts on the always-on L6, and S4 is not referenced. No pin in 96-99 is driven.

Map corrections and additions:

7. **NA vs production overlay.** NA overlays exist only for EVT and EVT2 (board-id (1<<8|0x45) with 0xA100/0xA200). DVT1B (0x45, 0xB1B0) has no NA variant and uses the non-epout model (Makefile:13-17; overlay board-ids at dts:22-24). A production XT1962-4 that matches DVT1B would get the SPKOUT handset path and the non-NA amp tunings. The bootloader's matching rule is unverified.

8. **Codec GPIO3 is a clock output.** The machine driver writes 0x1704 = 0 then 0x40 ('Ensures that GPIO3 is set to an output clock') and sets the SLIMbus framer ref gear to 0x6 (msm8952-slimbus.c:3389-3394). This matches gpio-defaults GPIO3 = 0x40. Where that clock goes is unknown.

9. **Headphone path** goes through ISRC2INT1/2 (mixer_paths.xml:809-819).

10. **Hostless links.** SLIMBUS_4_TX and the SLIMBUS_2 ultrasound links are on cs47l35-slim1, and there is also a SLIMBUS_6 hostless link (dai-links:85-130).

11. **Loudspeaker playback** uses SPK PCM Source = DSP (mixer_paths.xml:767), so stock relies on the amp's protection firmware. This supports the low-gain caution.

| Claim | Verdict | Why |
| --- | --- | --- |
| No consumer of qcom,tz_gpio was found, which implies the tz_gpio list may be harmless (the report treats it as an open question only). | overstated | The report never looked up what the property means. Motorola's binding text for it says the listed GPIOs are restricted by TZ and that the kernel will crash if the AP touches them. It is a do-not-touch list for the /sys/private GPIO debug dump. So 'no consumer in pinctrl-msm.c' does not lower the risk. The counter-evidence is still real: Motorola enables spi_7 with qcom,use-pinctrl on exactly these pins (sdm632-moto-common-overlay.dtsi:189-197, 202; sdm632-river-audio-overlay.dtsi:181-184), and stock audio works. The two sources disagree, and both should be shown. |
| The first step's pin list: TLMM 46 'becomes an interrupt input', and the snippet needs no TLMM pin configuration. | wrong | Motorola puts bias-pull-up on GPIO 46 and output-high with pull-up on GPIO 68 through the codec's pinctrl-0. The LOCAL TEST snippet leaves both out, so GPIO 46 keeps whatever bias the bootloader or reset left; the TLMM reset default is commonly pull-down (unverified for this pin). The IRQ is level-low. Each runtime resume asserts the hard reset (madera-core.c runtime_resume, madera_enable_hard_reset), and while the chip is in reset its IRQ output may be undriven (unverified). Together these make an interrupt storm plausible, not just an abort condition. |
| The reset flag is ignored by the driver, which sets raw levels. | overstated | Only partly true. The first request is devm_gpiod_get_optional(..., GPIOD_OUT_LOW), which is a logical level and does follow the active-high/low flag. Later toggles use raw values. With GPIO_ACTIVE_HIGH the result is physical low at request, which is correct. With ACTIVE_LOW the pin would first go physically high. Keep ACTIVE_HIGH. |
| 'Nothing is installed on the phone' while MFD_MADERA/MADERA_SPI are built as modules that are loaded by hand and blacklisted. | unsupported | The .ko files and the modprobe blacklist have to exist somewhere on the phone. Unless they are packed into the RAM-booted initramfs, copying them to the rootfs is a file change on the phone's system, which needs its own approved command under the lab's safety rules. The plan does not say which. |
| A codec core normally wants about 1.2 V, so S4 (1.036-2.04 V) is unlikely to be the direct DCVDD. | unsupported | No datasheet is cited, so this is unverified. The inference that S4 must sit near 1.9 V or higher, because it feeds 1.8 V LDOs including always-on L6, is sound from the dts. The 1.2 V figure for CS47L35 DCVDD is recalled, not sourced. |
| Headphones: SLIMRX5/6 -> HPOUT1L/R. | overstated | The path goes through the ISRC2 interpolators: SLIMRX5 -> ISRC2INT1 -> HPOUT1L and SLIMRX6 -> ISRC2INT2 -> HPOUT1R. |
| Back ends: SLIMBUS_4_TX and SLIMBUS_2 are 'hostless' as a group separate from slim1/slim2. | overstated | They are hostless, but they are also bound to codec DAI cs47l35-slim1. There is also a SLIMBUS_6 Hostless Playback link. The SLIMBUS_4_TX entry still carries the tasha 'vifeedback' comment. |

### Claims and evidence

| Claim | Evidence | Confidence |
| --- | --- | --- |
| All river board overlays share one audio description (sdm632-river-audio-overlay.dtsi); EVT/EVT2 only change qcom,model to the epout card and the NA overlays only change amp tuning files and usecase indexes. | DS:sdm632-river-common-overlay.dtsi:14-16; sdm632-river-evt-overlay.dts:59-63; sdm632-river-evt2-overlay.dts:49-53; sdm632-river-dvt1b-overlay.dts (no audio changes); sdm632-river-na-audio-overlay.dtsi:13-28; Makefile:12-17, 53-62 | high |
| Codec is cirrus,cs47l35 on spi_7 (BLSP2 QUP3, 0x7af7000) chip select 0 at up to 26 MHz, reset TLMM 68, IRQ TLMM 46 with type 0 and pull-up. | DS:sdm632-river-audio-overlay.dtsi:71-87, 181-195; DS:sdm632-moto-common-overlay.dtsi:179-200 | high |
| spi_7 uses TLMM 135 (CLK), 136 (CS0), 137 (MOSI), 138 (MISO), and river's qcom,tz_gpio list names exactly 0-3 and 135-138. | DS:sdm632-moto-pinctrl-overlay.dtsi:15-67 (comment 'MOSI, MISO, CLK' for gpio137, gpio138, gpio135); DS:sdm632-river-common-overlay.dtsi:28-38 | high |
| No driver among pinctrl-msm.c, gpiolib.c and gpiolib-sysfs.c reads qcom,tz_gpio or tlmm-tz; the downstream kernel drives spi_7 on 135-138 itself. | grep over the three downloaded files returned no match; spi_7 node has qcom,use-pinctrl with those pins (sdm632-moto-common-overlay.dtsi:189-197). Whole tree not searched. | medium |
| The codec node has no clocks property; MCLK is PM8953 GPIO6 with function dtest3, and the overlay un-disallows GPIO6 for this. | DS:sdm632-river-audio-overlay.dtsi:106-127, 195; DS:pm8953.dtsi:102-119 (qcom,gpios-disallowed = <3 6>) | high |
| The codec clocks from FLL1: reference MCLK2 at 32768 Hz when idle, SLIMCLK at 1.536 MHz while a SLIMbus stream runs; SYSCLK 98.304 MHz, DSPCLK 147.456 MHz, OPCLK 12.288 MHz. | techpack/audio/asoc/msm8952-slimbus.c:75-77, 3221-3262, 3318-3354, 3393-3394; drivers/mfd/madera-core.c:574-602 (32k source defaults to MCLK2) | high |
| That PM8953 GPIO6/dtest3 carries the PMIC 32.768 kHz sleep clock is an inference from the driver's 32768 Hz setting; no file states which signal dtest3 is. | unverified; only DS:sdm632-river-audio-overlay.dtsi:119-126 and msm8952-slimbus.c:3324-3326 | low |
| Codec supplies: AVDD, DBVDD1/2, CPVDD/1/2 = pm8953_l6 (1.8 V); DCVDD = pm8953_s4; SPKVDD = dummy fixed regulator; MICVDD internal. | DS:sdm632-river-audio-overlay.dtsi:197-204; DS:msm8953-regulator.dtsi:178-186; DS:sdm632-moto-common-overlay.dtsi:124-129; river_defconfig:2535-2536 | high |
| pm8953_s4 on SDM632 is 1.036-2.04 V (sdm632-regulator.dtsi overrides msm8953-regulator.dtsi's 1.9-2.05 V) and the Madera driver only enables DCVDD without setting a voltage, so the actual DCVDD rail and voltage are not determined by source. | DS:sdm632-regulator.dtsi:22-26 vs DS:msm8953-regulator.dtsi:85-93; include order DS:sdm632.dtsi:14-16; drivers/mfd/madera-core.c:731, 767 (regulator_get/enable only) | high |
| Inputs are all analog: only IN1BR is single-ended (headset mic), the others differential; no digital mics are configured. | DS:sdm632-river-audio-overlay.dtsi:230-233; include/dt-bindings/sound/madera.h:14-16; cell order per local Documentation/devicetree/bindings/sound/cirrus,madera.yaml:34-45 (downstream order assumed the same) | medium |
| Headset detection uses the codec's own accessory detect: JD1 pin, clamp mode JD1 low, micd-configs <0 1 2 0 0>, four button thresholds; no SoC GPIO is involved. | DS:sdm632-river-audio-overlay.dtsi:236-261; drivers/extcon/extcon-madera.c:2370-2374, 2527-2531; header defines MADERA_MICD_CLAMP_MODE_JD1L 0x4 | high |
| SLIMbus codec device: compatible cirrus,madera-slim-audio, elemental address manufacturer 0x01FA, product 0x6360, device index 0, instance 0; channel numbers RX 144-149 and TX 128-134. | DS:sdm632-river-audio-overlay.dtsi:63-69 (bytes [00 00 60 63 FA 01], decoded by analogy with tasha [00 01 A0 01 17 02] at msm8953-audio.dtsi:360); drivers/mfd/madera-core.c:32 (CS47L35_SILICON_ID 0x6360); sound/soc/codecs/madera-slimbus.c:53-69 | high |
| Speaker amp: cirrus,cs35l41 at 0x40 on i2c_2, reset TLMM 94, IRQ TLMM 63, VA/VP dummy regulators, boost 4500 mA / 1000 nH / 15 uF, asp-sdout-hiz 1, gpio-config2 src-select 4 with output enable. | DS:sdm632-river-audio-overlay.dtsi:88-103, 129-153; sound/soc/codecs/cs35l41.c:47-50, 1681-1693 | high |
| The amp is fed from the codec's AIF1 over I2S (codec-to-codec link MADERA-AMP, codec is clock master, 48 or 96 kHz stereo S16, SCLK 1.536 MHz), not over SLIMbus. | techpack/audio/asoc/msm8952-dai-links.c:24, 302-367, 530-547, 2045-2051 | high |
| On production units the earpiece is the codec's SPKOUT and the loudspeaker is the CS35L41; EVT units use EPOUT for the earpiece. Headphones are HPOUT1 fed from SLIMRX5/6. | LineageOS android_device_motorola_river lineage-23.0 audio/mixer_paths.xml:763-770, 784-801, 809-819; diff against audio/mixer_paths_madera_epout.xml (handset -> handset-epout) | medium |
| Mics: mic1 = IN1L (IN1AL), mic2 = IN2L, mic3 = IN2R, headset mic = IN1BR; biases MICBIAS2A/2A/2B/1B respectively. | audio/mixer_paths.xml:17-18, 201-205, 748-760, 827-834; DS:sdm632-river-audio-overlay.dtsi:368-373 | medium |
| Sound card: sound-madera, qcom,msm8952-audio-slim-codec, model msm8952-madera-snd-card; the generic int_codec, PM8953 analog codec, WSA881x, MI2S pin groups, cdc_us_euro_sw, cdc_comp_gpios and dai_slim are disabled. | DS:sdm632-river-audio-overlay.dtsi:15-61, 303-374 | high |
| Only one SLIMbus controller exists downstream: NGD at 0xc140000 with BAM at 0xc104000, IRQs SPI 163/180, qcom,apps-ch-pipes 0x600000, qcom,ea-pc 0x200; no non-NGD controller. | DS:msm8953.dtsi:830-841; river_defconfig:2062-2064 | high |
| Back ends: SLIMBUS_0_RX/TX, 3_RX/TX, 4_RX on codec DAI slim1; SLIMBUS_1_RX/TX, 5_RX, 6_RX on slim2; SLIMBUS_4_TX and SLIMBUS_2 hostless. Main playback and capture use SLIMBUS_0, headphones SLIMBUS_5_RX, echo reference SLIM_1_TX. | techpack/audio/asoc/msm8952-dai-links.c:85-125, 369-510; mixer_paths.xml:316, 465, 810, 865 | high |
| Firmware and calibration dependencies: three marley-dsp* sets for the codec DSPs, cs35l41-dsp1-spk-prot/cali/diag for the amp, crus_sp_rx0-7.bin, seven ACDB files, and the adsp PIL image. | DS:sdm632-river-audio-overlay.dtsi:155-177, 263-299; LineageOS proprietary-files.txt:27-41, 320-327, 340-344; DS:msm8953.dtsi:2044 | high |
| The generic msm8953 audio pin groups overlap river's Cirrus pins: GPIO 68 (cdc_pdm comp, ext_amp_ctrl), 63 (cross_conn_det), 94/95 (wsa_vi), and generic WSA reset is GPIO 96. | DS:msm8953-pinctrl.dtsi:472-491, 1175-1182, 1202-1209, 1232-1239, 1261-1263; local river-custom msm8953.dtsi:1217-1228 | high |
| The shipped Cirrus drivers are built from an out-of-tree vendor/cirrus/audio/dlkm directory; the in-tree sound/soc/codecs Makefile has no rule for cs47l35, cs35l41 or madera. | techpack/audio/asoc/Kbuild:85-87, 212-222; grep of sound/soc/codecs/Makefile found no madera/cs47l35/cs35l41 entries | medium |
| Mainline's Madera core reads the device ID before any register write; the probe sequence is: reset GPIO low, enable AVDD/DBVDD1, enable DCVDD, reset high, poll IRQ1_RAW_STATUS_1, read register 0. | local river-custom drivers/mfd/madera-core.c:396, 497-595; 210-238 | high |
| Mainline has spi_7 with pin states and DMA, pm8953_l6 always-on at 1.8 V, and reserves only TLMM 0-3 and 96-99 on river; it has no SLIMbus nodes. | local river-custom arch/arm64/boot/dts/qcom/msm8953.dtsi:1335-1365, 2745-2762; sdm632-motorola-river.dts:355-395, 489; grep for slim/c140000 in msm8953.dtsi returned nothing | high |

### Risks

- spi_7 is on TLMM 135-138, which Motorola lists as tz_gpio next to 0-3. If TrustZone owns them under the mainline boot chain, muxing or driving them could fault and reset the phone; mainline reserves only 0-3 and 96-99. Settle this before the first probe.
- The real DCVDD rail is unknown. pm8953_s4 has a 1.036-2.04 V range on SDM632 and also feeds L4-L7, L16 and L19; a codec core normally wants about 1.2 V. Never add a voltage request on S4 for the codec; changing S4 could affect the 1.8 V rails.
- GPIO 68, 63 and 94 are generic msm8953 codec pins in both trees. Enabling the generic wcd/lpass audio nodes would drive the CS47L35 reset and the CS35L41 reset and IRQ lines.
- The CS35L41 boost values (4500 mA peak, 1000 nH, 15 uF) and the protection firmware guard the speaker. First sound without the protection firmware needs low gain; the stock paths set SPK AMP PCM Gain 17-18 on top of DSP protection.
- The earpiece is driven by the codec's class-D SPKOUT on production units, which can deliver far more power than an earpiece driver needs; start at a very low digital volume.
- i2c_2 is shared by the amp (0x40), haptics (0x5A/0x5B), the SAR sensor (0x28) and a TPS61280 (0x75); no bus scans.
- MFD_MADERA force-selects the IRQ and pinctrl children, so the first probe is not strictly ID-read-only: it also writes the patch table, the 32 kHz clock register and the interrupt masks once the ID matches.
- The downloaded in-tree Cirrus driver sources may differ from the out-of-tree modules Motorola shipped; DT property meanings were read from the in-tree copies.
- The routing conclusions (earpiece on SPKOUT, mic assignment) come from LineageOS mixer files, not from a schematic; a hardware revision with a different mic layout is hinted at by the comment 'rev 05 has mic 3 at 2R'.

### Open questions

- Which overlay does the bootloader select for this XT1962-4 (board-id 0x45 with revision 0xA100, 0xA200 or 0xB1B0; NA or not)? It decides the earpiece path (SPKOUT vs EPOUT) and the amp tuning files. The hardware revision from the bootloader variables or the stock Android logs would answer it.
- What actually feeds the codec's DCVDD, and at what voltage? A read of the regulator summary on the phone (after the current measurement) would show what S4 sits at under mainline.
- What signal is PM8953 GPIO6 'dtest3', and does mainline's PMIC GPIO driver expose it so a 32.768 kHz clock can be modelled for mclk2? Without it the codec has no idle reference, only SLIMCLK during streams.
- Does TrustZone on river really own TLMM 135-138, given that Motorola's own kernel uses spi_7 on them? The tzgpio topic should settle it.
- Which SoC pads carry SLIMbus clock and data on msm8953? No pinctrl entry exists in the downstream files read.
- Does river's ADSP firmware bring up the SLIMbus framer for the Madera device under mainline's NGD driver the way FP3's does for a WCD codec?
- What do micd-configs bias value 2 and gpsw <1 0> select on the CS47L35? This needs the datasheet field tables.
- Is marley-dsp3-aov-model.bin shipped? The LineageOS blob list shows the dsp3 wmfw but the model .bin was not seen in the lines checked.

## What mainline has and lacks for river audio

### Report

Desktop-only research; nothing touched the phone, the repo or the kernel clone. Downloads are in \<SCRATCH>/audio/.

River audio still has one genuinely new piece of code to write: the Madera SLIMbus stream glue. Everything else is device tree, config, or changes to existing drivers. There is no MI2S shortcut visible in Motorola's sources.

Abbreviations: "local" = src/linux-msm8953 at river-custom (v7.1.3-r0-14-gc3ef646d9d66); "DS" = LineageOS/android_kernel_motorola_sdm632 branch lineage-23.0; "master" = torvalds/linux master fetched today.

Three things differ from, or add to, the repo's notes:

- **`disable_stream` is not in the v7.1.3-r0 tree.** worklist.md:165 says the NGD power fix is "already in mainline (099460e42aa8)". That holds for master (2026-10-02) but local qcom-ngd-ctrl.c has no such callback, so it would need a local backport.
- **The NGD controller may never come up if its module loads after the ADSP has booted.** It registers only on a PDR "up" or an "lpass" SSR power-up event. The in-kernel pd-mapper has no msm8953 entry and CONFIG_QCOM_PD_MAPPER is unset, so only the SSR event can fire.
- **A SLIMbus device appears only if it has a DT child.** Under NGD the kernel asks the ADSP for the logical address of each DT-declared device; nothing is auto-discovered. For Madera the derived compatible is "slim1fa,6360", reg <0 0> (not verified on hardware).

What exists and what is missing:

- **Madera in mainline:** MFD core with SPI and I2C, irq, gpio, pinctrl, LDO1/MICSUPP regulators, and the cs47l35 codec with "cs47l35-slim1/2" DAIs. Those DAIs have no SLIMbus stream code behind them, in local or master.
- **Jack detection:** no Madera extcon or jack driver in mainline; the "madera-extcon" MFD cell has no driver.
- **Cirrus out-of-tree repo:** no SLIMbus code for Madera on the three branches I grepped (v4.14-madera, v5.15-madera, v6.6-madera-peart). It does have extcon-madera.c (about 3,470 lines) and, on v6.6-madera-peart, madera-jack.c.
- **Motorola downstream:** madera-slimbus.c, 534 lines, written against the old Qualcomm SLIMbus API, so it is a functional reference only.
- **Qualcomm side:** ADSP, APR and all q6 services already come up on river (boot log). The msm8953 sound card is fork-only and supports MI2S back ends only; msm8953.dtsi has no SLIMbus nodes in local or master.
- **Glue size:** about 300 lines minimum, 450-500 with channel bookkeeping and device-status handling, judged from wcd9335.c. Machine-driver work comes on top.

Pending upstream work: lore search returned 403 for all three queries, so I cannot say whether anything is pending on the lists. GitHub issue search on msm8953-mainline found nothing for "madera"; "cs47l35" and "cs35l41" hit only PR #239; "slimbus" hit issue #255 (the Fairphone 3 work). Two more queries hit the rate limit and were not run.

### Proposed first step

Smallest step with evidence on the phone: bring up the SLIMbus NGD controller only, with no codec driver and no sound card, in a RAM-booted test kernel. Every command that writes to the phone needs Alexander's yes.

1. Config versus Nura's (src/config-7.1.3-msm8953):
   - Add CONFIG_SLIMBUS=m and CONFIG_SLIM_QCOM_NGD_CTRL=m (currently "# CONFIG_SLIMBUS is not set", line 6855).
   - Already satisfied: QCOM_RPROC_COMMON=m, QCOM_QMI_HELPERS=m, QCOM_PDR_HELPERS=m, QCOM_BAM_DMA=y, DMA_ENGINE=y, NET=y, QRTR_SMD=m, DYNAMIC_DEBUG=y.
   - Not needed yet: MFD_MADERA, MFD_MADERA_SPI, MFD_CS47L35, SND_SOC_CS35L41_I2C. That keeps spi_7 (GPIO 135-138) untouched.

2. Device tree, LOCAL TEST only, modelled on local msm8996.dtsi:3518-3539 with downstream addresses (DS msm8953.dtsi:830-841):

   /* LOCAL TEST */
   slimbam: dma-controller@c104000 { compatible = "qcom,bam-v1.7.0"; qcom,controlled-remotely; reg = <0x0c104000 0x2a000>; interrupts = <GIC_SPI 180 IRQ_TYPE_LEVEL_HIGH>; #dma-cells = <1>; qcom,ee = <1>; /* num-channels and qcom,num-ees: values 23 and 3 come from the FP3 fork per the repo's notes, unverified */ };
   slim_msm: slim-ngd@c140000 { compatible = "qcom,slim-ngd-v1.5.0"; reg = <0x0c140000 0x2c000>; interrupts = <GIC_SPI 163 IRQ_TYPE_LEVEL_HIGH>; dmas = <&slimbam 3>, <&slimbam 4>; dma-names = "rx", "tx"; #address-cells = <1>; #size-cells = <0>;
     slim@1 { reg = <1>; #address-cells = <2>; #size-cells = <0>;
       codec@0,0 { compatible = "slim1fa,6360"; reg = <0 0>; /* derived from elemental-addr [00 00 60 63 FA 01], unverified */ }; }; };

3. Load order: the NGD module must be loaded before the ADSP boots (for example from the initramfs or early module list). Otherwise no SSR "after powerup" event arrives and the controller stays down.

4. Evidence to collect (reads only):
   - dmesg lines "SLIM controller Registered" and "SLIM SAT: Rcvd master capability".
   - Presence of /sys/bus/slimbus/devices/ with the controller and a "1fa:6360:0:0" device.
   - Absence of "Failed to get logical address". Enabling dyndbg for slimbus core.c shows "setting slimbus l-addr" on success.
   - "QMI wait timeout" or "qmi init fail" would mean the ADSP's SLIMbus QMI service is not reachable.

5. Expected limit: the codec may not answer the address query, because without the Madera MFD driver nothing in Linux drives its reset line (GPIO 68) or supplies. A controller that registers and exchanges capabilities is already the result this step is for. The codec's SPI node is the next step, once the GPIO 135-138 TrustZone question is settled.

### What the check corrected (first step: needs-changes)

The first step has no persistent effect: the kernel boots from RAM, writes no partitions, and leaves spi_7, GPIO 68 and all PMIC rails untouched. The NGD node has no regulators or pins. It does need these changes before it is offered for a yes:

(1) Timing. Run it only after the current sleep-current measurement has finished. NGD runtime resume sends a QMI SLIMbus power-on request to the ADSP (qcom-ngd-ctrl.c:1180-1189), which changes LPASS power state. Treat any later current numbers as a different configuration.

(2) BAM IRQ hazard. bam_dma_irq reads registers before pm_runtime_get_sync (bam_dma.c:888-900), and the IRQ is requested at probe. For the very first boot, consider leaving the BAM and NGD 'interrupts' as they are but watch for a reset in the first seconds after the modules load. Better: keep CONFIG_SLIM_QCOM_NGD_CTRL=m and load it by hand only after confirming the boot is otherwise healthy, so a reset is clearly tied to it. Label num-channels=23 and qcom,num-ees=3 as unverified fork values, not downstream values (downstream gives neither; DS msm8953.dtsi:833-841). Do not take pipe numbers 3/4 as confirmed for msm8953; downstream apps-ch-pipes 0x600000 means pipes 21/22, which do not match 3/4 directly (unverified).

(3) Load order. The ADSP auto-boots at about 11.8 s (dmesg:522-524; qcom_q6v5_pas.c:1016-1025, auto_boot). A hand-loaded NGD module will miss the SSR AFTER_POWERUP event. Getting the 'SLIM controller Registered' evidence then needs an ADSP stop/start through remoteproc sysfs. That is a runtime write on the phone: not persistent, but it needs its own explicit yes, and it also restarts the APR/q6 services. Alternatively, make slimbus.ko and slim-qcom-ngd-ctrl.ko load before qcom_q6v5_pas (softdep or initramfs). That is a change to a phone file and also needs a yes.

(4) Mark the 'qcom,slim-ngd-v1.5.0' offsets assumption as unverified (downstream says only 'qcom,slim-ngd'). On a mismatch the NGD reads wrong offsets after power-up; that should fail with errors, not hang (unverified).

(5) Fix the risk list. The disable_stream risk belongs to the later streaming step, not to step 1. Downstream channel numbers are per-stream bases (128/132/134 TX, 144/146/148 RX; madera-slimbus.c:53-59), not the ranges 128-133/144-149.

(6) Wording. 'No MI2S shortcut' is right for the downstream DT. Whether the board is wired that way is still unverified without a schematic; the codec's AIF2/AIF3 pins are configured but not tied to an SoC port.

Downloads for this check: \<SCRATCH>/audio-mainline-gap-verify/.

| Claim | Verdict | Why |
| --- | --- | --- |
| Load-order risk is a corner case: the NGD module just has to be loaded before the ADSP boots, for example from the initramfs. | overstated | The risk is understated. On river the ADSP is auto-booted at remoteproc probe (auto_boot = true in msm8996_adsp_resource, which msm8953 uses) about 11.8 s into boot. The SSR notifier only delivers events that happen after it registers. A udev-autoloaded slimbus module will race the ADSP boot, and if it loses there is no PDR fallback (QCOM_PD_MAPPER is unset). The report also left open which pas struct msm8953 uses; that is now settled. |
| Risk: the BAM node's wrong values 'could hang or crash on first use'. | overstated | This misses an earlier exposure point. bam_dma probe requests the BAM IRQ (SPI 180, level-high) right away. The handler bam_dma_irq calls process_channel_irqs, which reads BAM registers before it takes pm_runtime_get_sync. If that line asserts while the ADSP-owned BAM is unclocked, the CPU reads unclocked registers, and on Qualcomm SoCs that usually means a bus error and a reset. Separately, qcom,num-ees/num-channels (3/23) are not from downstream: they come from the FP3 fork via the repo notes. If qcom,ee >= num-ees, probe returns -EINVAL. That one is harmless. |
| Risk: without the disable_stream backport the ADSP may keep a clock vote after a stream stops, distorting the sleep-current work. | overstated | This doesn't apply to the proposed first step, which creates no streams. The real effect of step 1 on sleep current is different: the NGD runtime resume sends a QMI power request to the ADSP to switch the SLIMbus on, and that changes ADSP/LPASS power state. So the step must not run while the current measurement is in progress, and the numbers taken afterwards will not be comparable. |
| SLIMbus channel numbers are RX 144-149 and TX 128-133. | unsupported | The madera-slimbus.c defines are per-stream base numbers, not contiguous ranges: TX_STREAM_1/2/3 = 128/132/134 and RX_STREAM_1/2/3 = 144/146/148. So slim1 TX can start at 128 with up to 4 channels, which already goes past 133 if slim3 is counted. The exact ranges were not re-derived here: treat them as unverified. |

### Claims and evidence

| Claim | Evidence | Confidence |
| --- | --- | --- |
| Mainline Madera MFD supports SPI and I2C only; cs47l35 is in both ID tables. There is no SLIMbus transport for Madera. | local drivers/mfd/madera-spi.c:114-116, drivers/mfd/madera-i2c.c:114-116; drivers/mfd/Kconfig:346-372 (MFD_MADERA, MFD_MADERA_I2C, MFD_MADERA_SPI). `git grep -l -i madera` lists no slimbus file. | high |
| Mainline has the Madera sub-drivers for irq, gpio, pinctrl, LDO1 and MICSUPP, but no extcon or jack driver. The MFD still creates a "madera-extcon" cell that nothing binds to. | local drivers/irqchip/irq-madera.c, drivers/gpio/gpio-madera.c, drivers/pinctrl/cirrus/pinctrl-madera-core.c and pinctrl-cs47l35.c, drivers/regulator/Kconfig:159-173 (arizona-ldo1/micsupp cover MFD_MADERA). drivers/mfd/madera-core.c:85-96 (cs47l35_devs incl. "madera-extcon"). drivers/extcon/ listing has no madera file; master drivers/extcon/Makefile has no madera entry. | high |
| Mainline cs47l35 exposes DAIs cs47l35-aif1/2/3 (madera_dai_ops) and cs47l35-slim1/slim2 (madera_simple_dai_ops), plus SLIMRX1-6/SLIMTX1-6 widgets and a SLIMBUSCLK supply. No SLIMbus API call exists in madera.c or cs47l35.c, in local or master. | local sound/soc/codecs/cs47l35.c:1355-1458 (DAIs), :588-589, :658-675, :765-782 (widgets). sound/soc/codecs/madera.c:3348-3363: madera_dai_ops has set_tdm_slot, neither ops struct has set_channel_map. grep for slim_*( and linux/slimbus in master madera.c and cs47l35.c: 0 hits; master cs47l35.c:1424-1459 same DAIs. | high |
| Motorola's downstream adds the missing glue: madera-slimbus.c (534 lines) plus a 57-line header, with its own madera_slim_dai_ops and DAPM event hooks on the SLIMTX/SLIMRX widgets. It uses the old Qualcomm API (slim_define_ch, slim_connect_src/sink, slim_control_ch, slim_query_ch) and a global stashed slim_device. | DS sound/soc/codecs/madera-slimbus.c:16 (stashed_slim_dev), :137-166, :252-281, :388-407, :466-534 (driver "madera-slim-audio"). DS sound/soc/codecs/cs47l35.c:821-846, :931-956 (madera_slim_tx_ev/rx_ev), :1536-1571 (slim DAIs use madera_slim_dai_ops). DS sound/soc/codecs/madera.c:3700-3715 (set_channel_map = madera_set_channel_map). | high |
| Downstream port and channel numbering for the glue: slim1 uses RX device ports from 0 and TX ports from 8; slim2 uses RX from 4 and TX from 12. SLIMbus channel numbers are RX 144-149 and TX 128-133. Downstream TX is fixed at 48 kHz, 16 bit. | DS sound/soc/codecs/madera-slimbus.c:53-59 (stream bases), :131 (fixup_prop 48000,16), :336-366 (idx_step 0/8 and 4/12), :388-407. DS techpack/audio/asoc/msm8952-slimbus.c:2154-2160. | high |
| The Cirrus out-of-tree repo has no SLIMbus stream code for Madera on the three branches grepped (v4.14-madera, v5.15-madera, v6.6-madera-peart). It does carry extcon-madera.c (3,471-3,487 lines on v4.9 to v5.4) and madera-jack.c on v6.6-madera-peart. | https://raw.githubusercontent.com/CirrusLogic/linux-drivers/<branch>/sound/soc/codecs/madera-slimbus.c returns 404 on v4.9, v4.14, v4.19, v5.4, v5.10-madera. grep for slim_*( / set_channel_map in madera.c and cs47l35.c of v4.14-madera, v5.15-madera, v6.6-madera-peart: 0 hits. GitHub contents API listing of sound/soc/codecs and drivers/extcon per branch. Other branches were not grepped. | medium |
| Only the NGD SLIMbus controller driver remains in mainline (qcom-ctrl.c was removed). It matches "qcom,slim-ngd-v1.5.0" and "qcom,slim-ngd-v2.1.0", both with the same register offsets. In-tree users are msm8996, sdm845 and kodiak. | local drivers/slimbus/Makefile (only qcom-ngd-ctrl.o); `git log -- drivers/slimbus/qcom-ctrl.c` top commit 7cbba32a2d62 "slimbus: qcom: remove unused qcom controller driver". local drivers/slimbus/qcom-ngd-ctrl.c:1430-1434. arch/arm64/boot/dts/qcom/msm8996.dtsi:3518-3539, sdm845.dtsi:4041, kodiak.dtsi:2972. | high |
| The NGD controller registers the bus only after a PDR "avs/audio" / "msm/adsp/audio_pd" up event or an SSR "lpass" AFTER_POWERUP event, and then waits up to 1 s for the ADSP's SLIMbus QMI service. On msm8953 the PDR path is unlikely to fire: the in-kernel pd-mapper has no msm8953 entry and CONFIG_QCOM_PD_MAPPER is unset. | local drivers/slimbus/qcom-ngd-ctrl.c:1468-1488 (notify), :1450-1466 (up worker, QMI wait), :1646-1663 (pdr_add_lookup, qcom_register_ssr_notifier("lpass")). local drivers/soc/qcom/qcom_pd_mapper.c:577-607 (no msm8953/msm8937). src/config-7.1.3-msm8953:5971. msm8953 ADSP ssr_name: local drivers/remoteproc/qcom_q6v5_pas.c:899-905 or :1016-1026 (all adsp entries use "lpass"; which struct msm8953 uses was not checked). Whether a userspace pd-mapper runs on Nura is unverified. | medium |
| The NGD probe needs an available child node with a reg property (the slim@1 node), otherwise it returns -ENODEV. SLIMbus devices are created only from DT children whose compatible parses as "slim<manf>,<prod>" with reg = <dev_index instance>. After the capability exchange the controller asks the ADSP for each such device's logical address. | local drivers/slimbus/qcom-ngd-ctrl.c:1508-1557 (of_qcom_slim_ngd_register), :1232-1246 (notify_slaves, error text "Failed to get logical address"), :1089-1129 (address query to the manager), :1272 ("SLIM SAT: Rcvd master capability"). local drivers/slimbus/core.c:197-240, :418-462 (success is only dev_dbg "setting slimbus l-addr"). | high |
| The NGD disable_stream callback is in master but not in the v7.1.3-r0 tree. The repo's worklist line saying it is "already in mainline" is correct for master only. | master drivers/slimbus/qcom-ngd-ctrl.c:1094 and :1705; commit 099460e42aa8 (2026-10-02, "slimbus: qcom-ngd-ctrl: Implement disable_stream callback") via GitHub commits API. local: `git grep disable_stream river-custom -- drivers/slimbus/` hits only slimbus.h:377,421 and stream.c:422-423. devices/river/worklist.md:164-166. | high |
| q6afe already has SLIMBUS_0..6 RX/TX ports with a set_channel_map op, so the ADSP side of a SLIMbus back end exists in mainline. | local sound/soc/qcom/qdsp6/q6afe-dai.c:37-56 (q6slim_hw_params), :408-410, :449-481 (q6slim_set_channel_map), :730-736, :762-768. sound/soc/qcom/qdsp6/q6afe.c:675-702. | high |
| In this tree msm8953.dtsi wires the ADSP remoteproc with APR over SMD and the services q6core, q6afe (+dais, clocks), q6asm, q6adm/routing, q6mvm, q6cvs, q6cvp. The river dts enables &lpass. On river the ADSP boots and all seven APR services are added. | local arch/arm64/boot/dts/qcom/msm8953.dtsi:3080-3207; q6afe dais declared: PRIMARY_MI2S_RX, TERTIARY_MI2S_TX, QUINARY_MI2S_RX (:3127-3145). sdm632-motorola-river.dts:235-236. devices/river/logs/2026-12-09-nura-dmesg.txt:522-536 ("remote processor adsp is now up", aprsvc 4:3,4,7,8,9,a,b). | high |
| The only msm8953 machine driver is apq8016_sbc.c with the fork-only compatible "qcom,msm8953-qdsp6-sndcard". It handles MI2S ports only and has no SLIMbus back-end or channel-map code. Master does not have this compatible at all, although master's msm8953.dtsi has the apr/q6 nodes. | local sound/soc/qcom/apq8016_sbc.c:23, :176-209, :316, :386-388; grep for slim/set_channel_map in that file: no hits. local msm8953.dtsi:2986-3066 (sound-card@c051000: MultiMedia1-4, voice, PRIMARY_MI2S_RX and TERTIARY_MI2S_TX links to &lpass_codec/&wcd_codec). master sound/soc/qcom/apq8016_sbc.c:330-331 (only apq8016 and msm8916); master msm8953.dtsi:2180-2216. | high |
| Other msm8953 phones in this tree get audio from the internal PM8953 analog codec plus the LPASS digital codec on Primary/Tertiary MI2S, with an extra amp on Quinary MI2S (ocean, Fairphone 3). None uses SLIMbus; neither msm8953.dtsi nor the river dts contains any slim node. | local arch/arm64/boot/dts/qcom/sdm632-motorola-ocean.dts:217, :360-380, :429; sdm632-fairphone-fp3.dts:293, :316-339. `git grep -c slim river-custom -- msm8953.dtsi sdm632-motorola-river.dts`: no hits. | high |
| Downstream SLIMbus hardware description for msm8953: NGD at 0xc140000 (size 0x2c000), BAM at 0xc104000 (size 0x2a000), interrupts SPI 163 (bus) and 180 (BAM). River's codec SLIMbus device has elemental address [00 00 60 63 FA 01]. | DS arch/arm64/boot/dts/qcom/msm8953.dtsi:830-841. DS arch/arm64/boot/dts/qcom/sdm632-river-audio-overlay.dtsi:63-69. The mainline form "slim1fa,6360" reg <0 0> is derived by analogy with WCD9335 (local apq8096-db820c.dtsi:976) and is unverified on hardware; BAM pipe numbers 3/4 are taken from msm8996.dtsi:3533 and the repo's notes on the FP3 fork, unverified for river. | medium |
| Model for the glue: wcd9335/wcd934x build a slim_stream_config (channel list + port mask) and call slim_stream_allocate in hw_params, slim_stream_prepare+enable on trigger start, disable+unprepare on stop, and take channel numbers from the machine driver through set_channel_map. The SLIMbus-specific code in wcd9335.c is roughly 260 lines for streams and probe, about 490 with mux bookkeeping and the SLIMbus IRQ handler. | local sound/soc/codecs/wcd9335.c:1715-1792 (78 lines), :1957-1987 (31), :1989-2019 (31), :2021-2066 (46), :5075-5097 (23), :5099-5149 (51), :1260-1378 (mux/mixer, 116), :2963-2982 (20), :3906-3978 (73). wcd934x.c:1693-1770, :1872-1902, :1904-1986, :5816-5822. API: local drivers/slimbus/stream.c:101, :204, :359, :412, :449, :479; include/linux/slimbus.h:134-143. | high |
| Honest size of a Madera SLIMbus glue: about 300 lines minimum (slim_driver bound to the SLIMbus device, a link to the SPI-probed codec, set_channel_map, hw_params, trigger), 450-500 with per-DAI channel tracking and device-status handling. It also needs machine-driver work (SLIMbus back ends, channel map, FLL/SYSCLK setup). This is an estimate, not measured. | Sizes above from wcd9335.c; downstream equivalent is 534 lines (DS sound/soc/codecs/madera-slimbus.c). Downstream clocking lives in the machine driver: DS techpack/audio/asoc/msm8952-slimbus.c:3313-3365 (msm_madera_init). Whether Madera needs register writes to map ports (as WCD does via its interface device) is unverified; the downstream glue writes none. | medium |
| SND_SOC_CS47L35 has no prompt and nothing selects it except SND_SOC_ALL_CODECS (imply). A local Kconfig change or a select from a machine driver is needed to build the codec. MFD_CS47L35 is a bool under MFD_MADERA. | local sound/soc/codecs/Kconfig:1118-1120, :102 (imply), :1395-1407 (SND_SOC_MADERA defaults from CS47L35). drivers/mfd/Kconfig:382-387. `git grep -E "(select\|imply) SND_SOC_CS47L35"`: only Kconfig:102. | high |
| Nura's config lacks everything Cirrus- and SLIMbus-specific but has all prerequisites. Unset: SLIMBUS, MFD_MADERA, SND_SOC_CS35L41_I2C/SPI, QCOM_PD_MAPPER. Present: QCOM_RPROC_COMMON=m, QCOM_QMI_HELPERS=m, QCOM_PDR_HELPERS=m, QCOM_BAM_DMA=y, DMA_ENGINE=y, QRTR=m, QRTR_SMD=m, QCOM_APR=m, SPI_QUP=y, I2C_QUP=y, REGMAP_SPI=y, REGMAP_IRQ=y, DYNAMIC_DEBUG=y, all SND_SOC_QDSP6_*=m, SND_SOC_APQ8016_SBC=m. | src/config-7.1.3-msm8953:6855, :3223, :4576-4577, :5971, :5896, :5977, :5972, :5562, :5544, :1596-1597, :5991, :2860, :2807, :1805, :1808, :7703, :4465-4488. Dependencies: local drivers/slimbus/Kconfig (SLIM_QCOM_NGD_CTRL depends on QCOM_RPROC_COMMON, selects QMI and PDR helpers), so NGD can only be a module here. | high |
| Mainline CS35L41 supports I2C and SPI with compatible "cirrus,cs35l41"; one DAI "cs35l41-pcm". The binding requires compatible, reg and #sound-dai-cells; with the internal boost (boost-type 0, the default) it also requires boost-peak-milliamp, boost-ind-nanohenry and boost-cap-microfarad. Optional: VA/VP supplies, reset-gpios, interrupts, asp-sdout-hiz, gpio1/gpio2 settings. The driver always sets up the on-chip DSP through wm_adsp. | local sound/soc/codecs/cs35l41-i2c.c:64-66, cs35l41-spi.c:66-68; cs35l41.c:29-30, :974-984, :1025-1071, :1084-1122, :1231-1245. Documentation/devicetree/bindings/sound/cirrus,cs35l41.yaml:17-68, :160-190, example :204-215. Kconfig: sound/soc/codecs/Kconfig:823-839 (selects SND_SOC_WM_ADSP). | high |
| On river the amp is fed from the codec, not from the SoC: downstream uses a codec-to-codec link "MADERA-AMP" from cs47l35-aif1 to cs35l41-pcm (I2S, codec-side clock consumer, fixed params). Downstream amp values: boost peak 4500 mA, inductor 1000 nH, cap 15 uF, at 0x40 on i2c_2. | DS techpack/audio/asoc/msm8952-dai-links.c:24 (CS35L41_CODEC_NAME "cs35l41.2-0040"), :530-546, :2045 (enabled by qcom,cs47l35-cs35l41-intf). DS sdm632-river-audio-overlay.dtsi:129-143, :313. Boost values as recorded in docs/research/river-subsystems-2026-12-10.md:358-365 (not re-read today). Whether the qcom machine-driver DT parsing in mainline can express a codec-to-codec link is unverified. | medium |
| No MI2S shortcut is visible. Every downstream back end that binds the Madera codec uses SLIMbus (cs47l35-slim1/slim2 on SLIMBUS_0/1/3/4). The Quaternary MI2S back end shown binds to snd-soc-dummy, and the river overlay disables the primary and quinary MI2S pin groups. The only AIF link is codec AIF1 to the amp. | DS techpack/audio/asoc/msm8952-dai-links.c:369-510 (msm8952_madera_be_dai), :1427-1443 (Quaternary MI2S RX with snd-soc-dummy). DS sdm632-river-audio-overlay.dtsi:31-37 (cdc_pri_mi2s_gpios, cdc_quin_mi2s_gpios disabled), :59-69, :337-338 (generic dai_mi2s2/3/5 CPU DAIs still listed). The codec's AIF2/AIF3 pins are configured (:210-224) but nothing ties them to an SoC port. Board-level wiring cannot be proven without a schematic: unverified. | medium |
| Within Motorola's sdm632 kernel only river has Cirrus audio overlays; ocean, channel and ginna have no audio overlay there, and mainline ocean uses the PM8953 codec. So no sibling in this tree shares the codec. | GitHub git-tree listing of DS arch/arm64/boot/dts/qcom (1,081 entries, not truncated): audio files are msm8953-audio.dtsi, msm8953-audio-cdp.dtsi, sdm632-ext-audio-mtp.dtsi, sdm632-river-audio-overlay.dtsi, sdm632-river-na-audio-overlay.dtsi. local sdm632-motorola-ocean.dts:360-429. Other Motorola phones outside this kernel with CS47L35 were not checked: unverified. | medium |
| Pending upstream work: lore.kernel.org search was blocked (HTTP 403 on three queries; not circumvented). On msm8953-mainline, "madera" has 0 hits; "cs47l35" and "cs35l41" hit only open PR #239 (river); "slimbus" hits issue #255 (closed, Fairphone 3 WCD9326), #197, and PRs #242 and #137. Queries "river audio" and "slim-ngd" hit the GitHub rate limit and were not run. | https://lore.kernel.org/all/?q=madera+slimbus, ?q=msm8953+slimbus, ?q=cs47l35+slimbus: 403. https://api.github.com/search/issues?q=<term>+repo:msm8953-mainline/linux results of 2026-12-10. The FP3 fork commit exists: https://github.com/llg179org/linux/commit/fc85f08ea5f3 ("arm64: dts: qcom: sdm632-fairphone-fp3: wire up WCD9335 audio", 2026-08-30); per the repo's notes it is AI co-authored and usable as a test reference only. | high |

### Risks

- GPIO 135-138 (spi_7, the codec's control bus) are flagged in devices/river/worklist.md:24-26 as possibly TrustZone-owned (open question). The river dts reserves only GPIO 0-3 and 96-99 (local sdm632-motorola-river.dts:489). Enabling spi_7 before this is settled could reset the phone; the proposed first step deliberately avoids it.
- Load-order race: with no PDR path on msm8953, the NGD controller only comes up on the ADSP's SSR power-up event. If the module loads after the ADSP is up, nothing happens until the ADSP is restarted, and a restart is a write to the phone that needs consent.
- The BAM node is 'controlled-remotely' and owned by the ADSP. Wrong qcom,ee, pipe numbers or interrupt values could hang or crash on first use; the values come from msm8996 and the FP3 fork, not from a river measurement.
- The NGD hardware version on msm8953 is assumed to match "qcom,slim-ngd-v1.5.0" register offsets. Downstream only says "qcom,slim-ngd" (DS msm8953.dtsi:832).
- Without the disable_stream backport (master 099460e42aa8) the ADSP may keep a clock vote after a stream stops, which would distort the sleep-current work now in progress on river.
- Madera DCVDD comes from pm8953_s4 downstream (DS sdm632-river-audio-overlay.dtsi:195-202). The repo's notes say the mainline river dts allows 1.036-2.04 V on that rail; the voltage must be checked before the codec node is enabled.
- CS35L41 is a boosted amplifier with a 4.5 A peak setting; wrong boost values or unprotected playback can damage the speaker. First sound should be at low volume, as the worklist already says.
- Upstream policy: Nura and msm8953-mainline refuse AI-assisted contributions, and the FP3 SLIMbus reference fork is AI co-authored. All of this is research notes and local test material only; nothing here is text for submission.

### Open questions

- Does river's ADSP firmware expose the SLIMbus QMI service over QRTR/SMD? The boot log shows the PF_QIPCRTR family registered (devices/river/logs/2026-12-09-nura-dmesg.txt:516) but no evidence of an IPCRTR channel on the lpass edge.
- Does anything on Nura provide a pd-mapper for msm8953 (userspace pd-mapper, or a locally added table entry)? Without one, is the SSR-only bring-up reliable enough?
- Will the CS47L35 report present on SLIMbus while held in whatever state the bootloader left GPIO 68 and its supplies, or only after the Madera MFD driver has powered and reset it? Does it need any register write to enable its SLIMbus interface?
- Are GPIO 135-138 really TrustZone-protected on river, as Motorola's tree is said to list? This decides whether the codec's SPI control path can be used at all from mainline.
- How should the SLIMbus device and the SPI-probed codec be linked in mainline terms (downstream uses a global pointer)? A phandle from the codec node to the slim device, as wcd9335 does for its interface device, is one model; Cirrus maintainers may have a preference or unpublished code.
- Is there pending list traffic about Madera SLIMbus or msm8953 SLIMbus nodes? lore search returned 403 today; it needs checking by hand in a browser.
- Can the qcom machine-driver DT parsing express the cs47l35-aif1 to cs35l41 codec-to-codec link, or does that need new machine-driver code?
- What does PM8953 GPIO6 function "dtest3" actually output (the codec's MCLK2 32 kHz input), and how should it be modelled in mainline? Carried over from the repo's notes, still unverified.
- Which BAM pipe numbers, num-channels and num-ees are right for msm8953? Downstream gives qcom,apps-ch-pipes = <0x600000> and qcom,ea-pc = <0x200> (DS msm8953.dtsi:838-839), which do not map directly onto the mainline dmas property.

## Who owns spi_7 (GPIO 135-138): Linux or TrustZone

### Report

Verdict: on river, GPIO 135-138 / spi_7 are owned by the normal-world kernel, not TrustZone. Three independent lines of source evidence agree, though none of this was checked on the phone (nothing was run on it).

Abbreviations: DS = https://raw.githubusercontent.com/LineageOS/android_kernel_motorola_sdm632/lineage-23.0/ ; ML = src/linux-msm8953 (river-custom, base 7.1.3). Downloaded copies are in \<SCRATCH>/tzgpio/ (ds/, drv/, vp/, lk2nd/).

**1. Where the "TrustZone" statement comes from**
- Repo origin: docs/research/river-subsystems-2026-12-10.md:2566, copied into devices/river/worklist.md:24-26.
- It cites a real node: DS arch/arm64/boot/dts/qcom/sdm632-river-common-overlay.dtsi:28-38, `qcom,tz_gpio { tlmm-tz = <0>,<1>,<2>,<3>,<135>,<136>,<137>,<138>; }`.
- That node is only a skip-list for a debug sysfs interface (`/sys/private/`), per DS Documentation/devicetree/bindings/arm/msm/tz-gpio.txt:3-12. It does not establish ownership.
- I found no kernel code that reads it in the files I fetched (pinctrl-msm.c, pinctrl-msm8953.c, gpiolib*.c, pinctrl core/pinmux/pinconf, spi_qsd.c, ets_fps.c). Whether a consumer exists elsewhere is unverified.
- The list is demonstrably stale on river: the same file hands GPIO 0 to a driver (sdm632-river-common-overlay.dtsi:63), and the same tree drives 135-138 as spi_7.
- It also disagrees with mainline on a sibling: ali downstream lists 0-3 (sdm450-ali-common-overlay.dtsi:30-36), mainline ali reserves <95 5>, <111 1>, <126 1> (ML arch/arm64/boot/dts/qcom/sdm450-motorola-ali.dts:312). Ocean agrees on both sides (96-99).

**2. Downstream drives spi_7 and the codec from Linux**
- Controller: DS sdm632-moto-base.dtsi:17 and :32 (label, alias spi7); sdm632-moto-common-overlay.dtsi:179-201 (`qcom,spi-qup-v2`, reg 0x07af7000 + BAM 0x07ac4000, IRQ 301 and 239, BLSP2 AHB and QUP3 SPI clocks, `qcom,use-bam`, pipes 8/9, `qcom,use-pinctrl`, status disabled).
- Pins: sdm632-moto-pinctrl-overlay.dtsi:15-67 (gpio135/137/138 and CS gpio136, function `blsp_spi7`).
- River enables it with the codec as child: sdm632-river-audio-overlay.dtsi:181-195 (`&spi_7` okay, `cs47l35@0`, 26 MHz, IRQ tlmm 46, reset tlmm 68).
- Drivers are ordinary: drivers/spi/spi_qsd.c:2761 and :103-175; drivers/mfd/madera-spi.c:107-128; river_defconfig:2049, :2440-2442.
- Qualcomm's base msm8953.dtsi has no spi_7 at all (only spi_3, spi_6; msm8953.dtsi:675, :701). Its only use of 135-138 is `sec_mi2s` (msm8953-pinctrl.dtsi:547-576).

**3. Fingerprint contrast (GPIO 96-99)**
- Downstream has no SPI controller for it. No node at 0x7af8000 exists in msm8953.dtsi, and no river or moto file references spi_8, i2c_8 or GPIO 96-99.
- The sensor is a platform device with only IRQ 48, reset 8 and LDO-enable 39 (sdm632-river-common-overlay.dtsi:216-230).
- Its driver is a platform driver whose read/write are stubs (drivers/input/misc/ets_fps.c:427-442, :752, :768).
- That is the pattern of a bus driven from the secure side. The mapping to 96-99 comes from mainline, not downstream: ML arch/arm64/boot/dts/qcom/sdm632-motorola-river.dts:485-489, `gpio-reserved-ranges = <0 4>, <96 4>` with the comment "96-99: fingerprint reader (SPI)" (commit 09bea351d929, in upstream/7.1.3/main).
- The ownership itself is set in TrustZone's own configuration and is not visible in any kernel source; that part is from general knowledge, unverified here. The only dts expression is `gpio-reserved-ranges` (ML Documentation/devicetree/bindings/pinctrl/qcom,tlmm-common.yaml:47-52).
- Mainline msm8953.dtsi has no reserved ranges; they are per board. Many other boards reserve <135 4> (mido, tissot, vince, daisy, fp3 and others), so 135-138 being secure is common elsewhere, just not on river.

**4. The running kernel already reads these pins' config registers at every boot**
- gpiolib calls `get_direction` for every non-reserved line at registration (ML drivers/gpio/gpiolib.c:1282-1284), which reads the TLMM control register (ML drivers/pinctrl/qcom/pinctrl-msm.c:603-615).
- 135-138 are not reserved on river and the phone boots (devices/river/logs/2026-12-09-nura-dmesg.txt:2, :5). So those four TLMM registers are readable from Linux.
- This covers the pins only, not the QUP block at 0x7af7000.

**5. Numbering and mainline state**
- Downstream spi_7 = mainline `spi_7: spi@7af7000` = BLSP2 QUP3 (ML arch/arm64/boot/dts/qcom/msm8953.dtsi:2745-2763): `qcom,spi-qup-v2.2.1`, GIC_SPI 301, GCC_BLSP2_QUP3_SPI_APPS_CLK + GCC_BLSP2_AHB_CLK, blsp2_dma 8/9, disabled.
- Pin states exist: msm8953.dtsi:1335-1366 (cs gpio136, 135/137/138, `blsp_spi7`; sleep = gpio).
- `i2c_7` shares the same address (msm8953.dtsi:2725); enable only one.
- TLMM functions on 135/136: sec_mi2s, blsp_spi7, blsp_i2c7; on 137/138: sec_mi2s, blsp_spi7 (ML drivers/pinctrl/qcom/pinctrl-msm8953.c:1769-1772, :734-736; identical downstream :1620-1623).
- The mainline river dts enables only i2c_3 so far, so BLSP2 is not yet exercised on river. Ocean uses i2c_5 on BLSP2 with <96 4> reserved (ML sdm632-motorola-ocean.dts:184, :394).
- The Nura config lacks the codec drivers: `# CONFIG_MFD_MADERA is not set` (src/config-7.1.3-msm8953:3223); SPI_QUP=y (:2860).

**6. Read-only verification options**
- The repo has no stock Android boot log. Its only Android log is devices/river/logs/2026-12-09-android-sensors.txt.
- lk2nd's river entry has no GPIO information (lk2nd/device/dts/msm8953/sdm632-mtp-3.dts:84-118).
- `/proc/device-tree/soc@0/pinctrl@1000000/gpio-reserved-ranges` only confirms the dtb.
- The best outside evidence is the river dts author's statement in https://github.com/msm8953-mainline/linux/pull/239: "I can get both cs47l35 and cs35l41 to attach". No dts for that is published; the river branch has no spi_7 node (vp/river-river.dts).

**Repo inconsistency to fix**
- docs/research/river-subsystems-2026-12-10.md:281 proposes a grep in pinctrl debugfs for pins 135-138, which the worklist rule forbids.

### Proposed first step

Acceptable on a RAM-booted test kernel, as a bus-only test first, once the running measurement is finished and with Alexander's yes for the boot command.

**Step A (answers the ownership question with the least side effects):** enable only the controller, no codec child, the same pattern as the existing "enable i2c_2 with no devices" commit 0c16db04294b.

```
/* LOCAL TEST ONLY: not for submission */
&spi_7 {
	status = "okay";
};
```

- At probe this enables the BLSP2 AHB and QUP3 clocks, muxes GPIO 135-138 to `blsp_spi7`, and writes QUP_SW_RESET at 0x7af7000 (spi-qup.c:1163).
- Pass: dmesg shows the spi-qup controller at 7af7000.spi registered and the phone stays up.
- Fail: an immediate reset or hang during early boot, before or at the spi-qup probe line.

**Preconditions:**
- RAM boot only; nothing written to /boot or any partition.
- Do not add 135-138 to `gpio-reserved-ranges` (the pinmux would then be refused, pinctrl-msm.c:161-167).
- Keep `i2c_7` disabled (same address).
- Still no gpio or pinctrl debugfs dumps.
- Capture the serial or pstore log, or film the screen, because a secure fault may leave no log.

**Step B (only after A passes):** add `cs47l35@0` with the downstream values (26 MHz, IRQ tlmm 46, reset tlmm 68, supplies pm8953_l6 and pm8953_s4 at the voltages the tree already uses). This needs CONFIG_MFD_MADERA, MFD_MADERA_SPI and MFD_CS47L35, which are off in src/config-7.1.3-msm8953:3223. Expected pass is a madera ID/revision line; this is a separate review because the driver writes codec registers and touches regulators.

**What a failure leaves behind:** nothing persistent is expected. A RAM-booted kernel is gone after the reset and the phone comes back on the installed Nura kernel. No flash or PMIC configuration is written by step A. The one known oddity is the reboot-reason behaviour recorded in docs/research/river-open-questions-2026-12-10.md:461, so the phone could land in fastboot or lk2nd instead of booting straight through.

### What the check corrected (first step: safe-to-try)

Overall the verdict holds: going by the downstream sources, spi_7 on GPIO 135-138 is used by the normal Linux kernel on every river variant, not by TrustZone. The best evidence is the include chain. Every river overlay pulls in the common overlay, which pulls in the audio overlay that enables &spi_7 with the cs47l35 child, in the same dtb as tz_gpio. Stock audio therefore runs SPI transfers on that bus from Linux. That stock audio works is assumed and was not checked on this unit. Corrections:

1. Restate the tz_gpio finding. The binding text (tz-gpio.txt:5-8) itself claims the listed GPIOs are TZ-restricted and would crash the kernel if accessed. The node is Motorola's own TZ claim, and the same dtb contradicts it. It is not a harmless debug list.

2. Drop or downgrade the GPIO 0 / drv2624 argument as evidence that the list is stale. Whether drv2624 probes on this hardware is open. Rest the conclusion on the spi_7 contradiction only.

3. Fix the citation: status disabled is at sdm632-moto-common-overlay.dtsi:202, not inside 179-201.

4. Step A preconditions to add:
- Run it only after the running measurement has finished, and only after Alexander says yes to the exact boot command.
- Use mainline's existing spi_7 node unchanged: do not add pins to gpio-reserved-ranges, keep i2c_7 disabled.
- Record a failure mode the report leaves out. A secure-side fault on Qualcomm may send the SoC into the crash-dump / download path (QDLoader 9008, or Motorola's ramdump screen) or hang it, rather than rebooting cleanly. This is general knowledge, unverified for river's TZ. Recovery would then be a long power-key press, not an automatic return to Nura.
- Known persistent side effect: the reboot-reason / PON state (docs/research/river-open-questions-2026-12-10.md, reboot-reason section around :455-465). Nothing on flash is written.
- The first QUP access in probe is a register read (IO mode) before the SW_RESET write. Either one answers the ownership question.

5. The codec-supply risk in step A is smaller than stated. pm8953_l6 (the codec's IO and analog supply downstream) is 1.8 V always-on in the mainline river dts (:390-395), so the lines driven at mux time go into a powered IO domain. That the codec is otherwise in a sane state while its reset GPIO 68 is left as the bootloader set it is unverified.

6. Step B needs its own supply review before anything is enabled. DCVDD on CS47L35 is required by the mainline binding (cirrus,madera.yaml:46-56). Downstream feeds it from S4 at 1.9-2.05 V (msm8953-regulator.dtsi:87-92), while mainline river allows S4 1.036-2.04 V (:364-367). Before Step B, check which voltage DCVDD really sees and whether the mainline madera driver calls regulator_set_voltage on it; both are unverified. Replace 'at the voltages the tree already uses' with explicit voltages taken from a cited source.

7. Keep the worklist ban on gpio and pinctrl debugfs dumps. Fix line 281 of docs/research/river-subsystems-2026-12-10.md, as the report says.

| Claim | Verdict | Why |
| --- | --- | --- |
| The downstream qcom,tz_gpio node is 'only a skip-list for a debug sysfs interface' and 'does not establish ownership' (summary section 1), presented as if it carries no ownership information. | overstated | The binding's own text says the list exists because TZ restricts those GPIOs and the kernel will crash if they are accessed from the AP. So it is Motorola's own written claim that 0-3 and 135-138 are TZ-protected. It does not configure ownership, but it is not neutral either. The case against it rests on the same dtb driving spi_7 from Linux, not on the node being only a debug aid. The summary understates how strongly the node points the other way. |
| The list is 'demonstrably stale' because the same file hands GPIO 0 to a driver (sdm632-river-common-overlay.dtsi:63). The claim is rated high confidence. | overstated | Line 63 is ti,nvctrl-gpio in the drv2624 node on i2c_2. The report's own open questions say this node may not probe on this hardware, which has the AW869x haptic. A node that never probes never requests GPIO 0, so this half of the argument is weak. The spi_7/codec half holds: both are pulled in for every river variant through the same common overlay. That half alone supports 'contradictory', but 'demonstrably stale' at high confidence for the whole list is too strong for 0-3. |
| Step B: add cs47l35 with supplies 'pm8953_l6 and pm8953_s4 at the voltages the tree already uses'. | unsupported | S4 has no single voltage the tree already uses. Mainline river allows 1.036-2.04 V; downstream allows 1.9-2.05 V with init 1.9 V. Downstream wires DCVDD straight to S4. The mainline binding makes DCVDD-supply required for cs47l35. The phrase hides a real question: which voltage the codec's digital core sees and whether the mainline madera driver ever sets it. That belongs in Step B's separate review. |
| sdm632-moto-common-overlay.dtsi:179-201 includes 'status disabled'. | wrong | Minor citation slip: status = "disabled" is on line 202, and the node closes at 203. All property values match. |
| Step A risk notes: the codec's supply state under Nura 'was not checked'. | overstated | It can be partly answered from source. The codec's IO supplies (DBVDD1/2, AVDD and CPVDD in downstream) are pm8953_l6, which the mainline river dts pins at 1.8 V always-on with boot-on. So driving SPI lines into the codec's IO domain does not feed an unpowered domain on the IO side. Whether DCVDD (S4) is on remains unverified. |

### Claims and evidence

| Claim | Evidence | Confidence |
| --- | --- | --- |
| The repo's '135-138 listed as TrustZone' note originates from the research notes and correctly quotes a real downstream node. | docs/research/river-subsystems-2026-12-10.md:2566; devices/river/worklist.md:24-26; downstream arch/arm64/boot/dts/qcom/sdm632-river-common-overlay.dtsi:28-38 (tlmm-tz = 0,1,2,3,135,136,137,138). | high |
| The downstream qcom,tz_gpio node is a skip-list for a debug sysfs interface (/sys/private), not an ownership declaration. No consumer of it was found in the downstream files fetched. | Downstream Documentation/devicetree/bindings/arm/msm/tz-gpio.txt:3-12. grep for tz_gpio/tlmm-tz found nothing in drivers/pinctrl/qcom/pinctrl-msm.c, pinctrl-msm8953.c, drivers/gpio/gpiolib.c, gpiolib-of.c, gpiolib-sysfs.c, gpiolib-legacy.c, drivers/pinctrl/core.c, pinmux.c, pinconf.c, pinconf-generic.c, drivers/spi/spi_qsd.c, drivers/input/misc/ets_fps.c. A consumer elsewhere in the tree is unverified (no full-tree search was possible; grep.app returned 429). | medium |
| River's downstream tz_gpio list contradicts the same tree's own use of those pins, so it is stale or copied. | sdm632-river-common-overlay.dtsi:63 (ti,nvctrl-gpio = <&tlmm 0 0>) versus :30-33; sdm632-moto-pinctrl-overlay.dtsi:15-67 muxes gpio135-138 as blsp_spi7 for the HLOS SPI driver. Ali: downstream sdm450-ali-common-overlay.dtsi:30-36 lists 0-3, mainline sdm450-motorola-ali.dts:312 reserves <95 5>, <111 1>, <126 1>. Ocean matches on both sides: downstream sdm632-ocean-common-overlay.dtsi:26-32 (96-99), mainline sdm632-motorola-ocean.dts:394 (<96 4>). | high |
| Downstream, spi_7 is a normal HLOS spi-qup controller that river enables with the CS47L35 as its SPI child, driven by ordinary kernel drivers. | sdm632-moto-base.dtsi:17,32; sdm632-moto-common-overlay.dtsi:179-201 (compatible qcom,spi-qup-v2, reg 0x07af7000 0x600 and 0x07ac4000 0x1f000, interrupts 0 301 0 and 0 239 0, clk_gcc_blsp2_ahb_clk + clk_gcc_blsp2_qup3_spi_apps_clk, qcom,use-bam, pipes 8/9, qcom,use-pinctrl, qcom,master-id 84, status disabled); sdm632-river-audio-overlay.dtsi:181-195 (&spi_7 status okay, cs47l35@0, spi-max-frequency 26000000, interrupts <46 0>, reset-gpios tlmm 68); drivers/spi/spi_qsd.c:2761, :103-175, :2228; drivers/mfd/madera-spi.c:107-128; arch/arm64/configs/river_defconfig:2049, :2440-2442, :4425-4426. | high |
| Qualcomm's base downstream msm8953.dtsi has no spi_7; the node is Motorola's addition. Qualcomm's only use of GPIO 135-138 there is sec_mi2s. | Downstream msm8953.dtsi:675 (spi_3), :701 (spi_6), no match for 7af7000 or 7af8000; msm8953-pinctrl.dtsi:547-576 (sec_tlmm_lines, function sec_mi2s); msm8953-pinctrl.dtsi has blsp_spi3 and blsp_spi6 only (:1378-1467). | high |
| The fingerprint sensor has no SPI controller in the downstream HLOS device tree: it is a platform device with only IRQ, reset and LDO GPIOs, and its kernel driver does no SPI transfers. | sdm632-river-common-overlay.dtsi:216-230 (egistec,et516; gpio_irq tlmm 48, gpio_rst tlmm 8, gpio_ldo3p3_en tlmm 39); drivers/input/misc/ets_fps.c:427-442 (read/write stubs), :752, :768 (platform_driver); river_defconfig:1884 (CONFIG_INPUT_EGISTEC_FPS=y). No &spi_8, &i2c_8 or tlmm 96-99 reference in any sdm632-river* or sdm632-moto* file. Downstream names no pins for the sensor bus; '96-99' comes from mainline only. | high |
| Mainline msm8953.dtsi has no gpio-reserved-ranges; the river dts reserves <0 4>, <96 4> and not 135-138. Many other msm8953 boards reserve <135 4>. | src/linux-msm8953/arch/arm64/boot/dts/qcom/sdm632-motorola-river.dts:484-489 (comment '0-3: touch panel firmware (SPI)', '96-99: fingerprint reader (SPI)'), commit 09bea351d929 (Val Packett, adjusted by Barnabás Czémán), contained in upstream/7.1.3/main. <135 4> in msm8953-xiaomi-mido.dts:280, -tissot.dts:244, -vince.dts:251, -daisy.dts:265, sdm632-fairphone-fp3.dts:465, msm8953-asus-common.dtsi:395 and others. How the river ranges were determined is unverified (commit message gives no reason; lore search returned 403; PR 239 comments do not discuss it). | high |
| In mainline, a reserved pin can be neither muxed nor read, and every non-reserved pin's TLMM control register is read once at gpiochip registration. The installed Nura kernel therefore already reads the control registers of GPIO 135-138 at every boot without a reset. | ML drivers/gpio/gpiolib.c:1270-1288 (get_direction for every valid line); drivers/pinctrl/qcom/pinctrl-msm.c:603-615 (msm_gpio_get_direction reads msm_readl_ctl), :784, :161-167 (pinmux request refuses invalid lines), :731-775 (valid mask from reserved ranges). Phone boots this kernel: devices/river/logs/2026-12-09-nura-dmesg.txt:2,5. Inference, not observed directly: no log line shows the read. It says nothing about the QUP block at 0x7af7000. | medium |
| Numbering: downstream spi_7 = mainline spi_7 = BLSP2 QUP3 at 0x07af7000, GIC_SPI 301, GCC_BLSP2_QUP3_SPI_APPS_CLK + GCC_BLSP2_AHB_CLK, blsp2_dma channels 8/9. Mainline already has the node (disabled) and the pin states; i2c_7 shares the address. | ML arch/arm64/boot/dts/qcom/msm8953.dtsi:2745-2763 (spi_7), :2725-2737 (i2c_7 at the same reg), :1321-1366 (i2c_7 and spi_7 pin states: cs gpio136 2 mA, gpio135/137/138 12 mA, function blsp_spi7; sleep function gpio), :2614-2625 (blsp2_dma at 0x07ac4000, GIC_SPI 239, qcom,controlled-remotely, no status property so enabled); include/dt-bindings/clock/qcom,gcc-msm8953.h:73; drivers/clk/qcom/gcc-msm8953.c:4060. Added by commit 73f7dc09f8e3. | high |
| TLMM functions selectable on GPIO 135 and 136 are sec_mi2s, blsp_spi7, blsp_i2c7 (plus gpio); on 137 and 138 sec_mi2s, blsp_spi7 (plus gpio). GPIO 96/97 are blsp_spi8; 98/99 blsp_i2c8, blsp_spi8, gcc_plltest. Downstream and mainline tables are identical. | ML drivers/pinctrl/qcom/pinctrl-msm8953.c:1769-1772, :1730-1733, :702-708, :734-740; downstream drivers/pinctrl/qcom/pinctrl-msm8953.c:1620-1623, :1580-1583. | high |
| The author of the mainline river device tree reports that the CS47L35 and CS35L41 attach under mainline on river; no device tree for that is published. | https://github.com/msm8953-mainline/linux/pull/239 (PR body, 'Missing: audio ... I can get both cs47l35 and cs35l41 to attach'); https://raw.githubusercontent.com/valpackett/linux/river/arch/arm64/boot/dts/qcom/sdm632-motorola-river.dts has no spi_7, cs47 or cs35 match, only gpio-reserved-ranges at :496. Author's statement, not independently verified. | medium |
| The repo holds no stock Android boot log and lk2nd's river entry carries no GPIO information, so neither can confirm ownership. | devices/river/logs/ (only Android file is 2026-12-09-android-sensors.txt; no log mentions spi, 7af7000 or reserved-ranges for this bus); https://raw.githubusercontent.com/msm8916-mainline/lk2nd/main/lk2nd/device/dts/msm8953/sdm632-mtp-3.dts:84-118 (match-device, dtb-files, panel only). | high |
| spi-qup probe touches the QUP block itself (software reset write), so a bus-only test with no child device already answers the ownership question for 0x7af7000. | ML drivers/spi/spi-qup.c:1163 (writel_relaxed(1, base + QUP_SW_RESET)), :962-966 (DMA channel requests), :1194 (runtime PM autosuspend). The local tree already used the same pattern for i2c_2: commit 0c16db04294b on branch river-test3. | high |
| The mechanism by which TrustZone owns pins or a QUP on msm8953 is not visible in any kernel source. | General knowledge that it is set in TrustZone's own configuration and enforced by hardware access protection: unverified here, no source read for it. The only dts-level expression is gpio-reserved-ranges: ML Documentation/devicetree/bindings/pinctrl/qcom,tlmm-common.yaml:47-52; the downstream tz-gpio.txt:5-8 states the same consequence ('linux kernel will crash if these gpios are accessed in AP'). | medium |

### Risks

- HLOS ownership of the QUP3 register block at 0x7af7000 is inferred from the downstream device tree and one author's statement, not observed on this phone. Firmware on this unit could differ from what Motorola's kernel assumed, in which case step A resets the phone.
- BLSP2 (AHB clock, BAM at 0x7ac4000) has not been exercised on river under mainline; only i2c_3 on BLSP1 is enabled today. Ocean uses BLSP2 with the same fingerprint reservation, but river itself is untested.
- A TrustZone fault may reset the phone with no kernel log, so a failure can look like a random reboot unless serial, pstore or a screen recording is in place.
- After an abnormal reset the phone may stop in fastboot or lk2nd instead of booting Nura (reboot-reason behaviour still open in docs/research/river-open-questions-2026-12-10.md:461).
- Step B is a different risk class from step A: the madera driver writes codec registers, toggles reset GPIO 68 and requests regulators pm8953_l6 and pm8953_s4. Wrong regulator constraints are a hardware risk unrelated to TrustZone.
- Muxing 135-138 to SPI drives clock, data and chip-select into the codec whether or not it is powered. Downstream does the same, but the codec's supply state under Nura was not checked.
- The worklist rule against gpio/pinctrl debugfs dumps should stay: 0-3 and 96-99 are skipped only because the dtb reserves them, and the correctness of those ranges on this unit rests on the mainline author's work, not on anything verified here.
- docs/research/river-subsystems-2026-12-10.md:281 still proposes a pinctrl debugfs grep for pins 46, 68, 135-138, which contradicts the worklist safety note; someone following that line would break the repo's own rule.

### Open questions

- Which pins does the Egistec sensor's SPI really use on river? Downstream names none; '96-99' comes only from the mainline river dts comment (sdm632-motorola-river.dts:487), and how its author determined the ranges is not documented (lore search returned 403, not circumvented).
- Why does mainline reserve GPIO 0-3 on river ('touch panel firmware (SPI)') while downstream hands GPIO 0 to the drv2624 node (sdm632-river-common-overlay.dtsi:63)? Is that node even probed on this hardware variant (the phone has the AW869x haptic)?
- Is there any consumer of qcom,tz_gpio in the Motorola kernel (the /sys/private interface from tz-gpio.txt)? None was found in the files fetched; a full-tree search was not possible without cloning.
- Does the blsp2_dma controller (enabled by default in msm8953.dtsi:2614-2625) already probe cleanly on river today? The saved dmesg has no line for it either way.
- Are the codec supplies (pm8953_l6, pm8953_s4) on under Nura's kernel, and at which voltages? Needed before step B.
- Should the worklist safety note be reworded now (135-138 not TrustZone per source, pending the bus-only test), or only after step A passes on the phone? That is Alexander's call.
- Would a stock or LineageOS boot log from another river owner (a madera line on spi7.0) be obtainable as independent confirmation without flashing this phone?

## The haptics chip: which one, and why it did not answer

### Report

Desktop-only research; nothing touched the phone, the repo or the kernel clone. Downloads are in \<SCRATCH>/haptics/ (river include chain in dts/).

Most likely reason neither address answered: the chip's reset line was never driven. The only haptics chip enabled for production river boards is the Awinic AW869x at 0x5B on i2c@78b6000, and its reset is PMI632 GPIO 8. Motorola's driver drives that pin low then high before every ID read. The mainline river dts never configures that pin, so it sits in whatever state the boot chain left; that state is not known.

- **Which chip:** the DRV2624 at 0x5A is declared in river's common overlay but disabled there; only the two EVT0 overlays (board rev 0xA100) swap it in. There is no PVT overlay in the LineageOS tree, so a PVT, non-NA unit most likely uses DVT1B, which leaves the AW869x enabled. That overlay selection is inferred, not verified. Ocean and channel carry a DRV2624 plus an AW8624 at 0x7f instead.
- **Supply:** neither haptics node has a supply property and neither driver touches a regulator, so the AW869x probably sits on always-on rails. Whether its VBAT comes through the TPS61280 boost (0x75, enable on TLMM 111) is unknown.
- **Power-up and ID:** downstream holds reset low 1 ms, high 1 ms, then reads register 0x00 and accepts only 0x91 (AW8691). The pending mainline AW8695 driver waits 3.5 ms and expects 0x95; the AW8697 series expects 0x97. DRV2624 reads 0x0X in register 0x00, DRV2625 0x1X.
- **Pin conflicts:** nothing else in river's downstream include chain uses PMI632 GPIO 8. PM8953 GPIO 5 is also the enable of `adv_vreg`, but river's base dts deletes that node.
- **Mainline:** no AW8691 support exists or is pending. The pending "AW8695 haptic driver" v4 (2026-11-19, message-id 20261119-aw8695_haptic_fp4_driver-v4-0-9d107334bdb2@fairphone.com) covers only "awinic,aw8695", ID 0x95. It no longer has any F0 detection, so the planned "skip F0" tweak is probably unnecessary; an AW8691 port mainly needs the ID and a check of register differences. `aw86927.c` covers AW86927 and AW86938 only; DRV2624 has no mainline driver and no patch on patchwork.

Side finding: the mainline river dts drives PMI632 GPIO 7 high as "backlight enable", while Motorola's tree puts backlight enable on PM8953 GPIO 7. This is unrelated to haptics but worth checking.

lore.kernel.org search and HTML pages returned 403; thread mboxes worked, and the series list comes from the patchwork.kernel.org API.

### Proposed first step

Add this to the river dts of the RAM-booted test kernel (LOCAL TEST only, not for submission, no driver bound):

```
/* LOCAL TEST: release the haptics chip's reset, no driver */
&i2c_2 {
	status = "okay";
};

&pmi632_gpios {
	pinctrl-names = "default";
	pinctrl-0 = <&haptics_reset_release>;

	haptics_reset_release: haptics-reset-release-state {
		pins = "gpio8";
		function = "normal";
		output-high;
		/* no power-source, no bias: keep what the boot chain left,
		 * as Motorola's kernel does */
	};
};
```

**What it does electrically:** PMI632 GPIO 8 becomes a push-pull output driven high, at the supply level the boot chain already selected (the driver writes back the value it read at probe). That is the same condition Motorola's kernel creates. The AW869x reset is active low, so the chip leaves reset into standby; nothing vibrates without a play command over I2C. PM8953 GPIO 5 (interrupt) and TLMM 9 stay untouched.

**Optional read before building:** the pad's current state (direction, level, function, vin-N) is in the PMI632 controller's own `pinconf-pins` file under `/sys/kernel/debug/pinctrl/`. It reads only PMI632 registers, not TLMM, but the worklist says "no pinctrl dumps", so Alexander has to allow it. The exact directory name is unverified.

**Reads afterwards** (single reads, no scan, no writes):
1. `ls -l /sys/bus/i2c/devices/` to confirm which i2c-N is `78b6000.i2c` (it was i2c-0 on river3).
2. `sudo i2cget -y N 0x5b 0x00` — expect 0x91 (AW8691). 0x95 would be an AW8695, 0x97 an AW8697.
3. `sudo i2cget -y N 0x5a 0x00` — expect "Read failed". 0x0X would be a DRV2624, 0x1X a DRV2625.
4. If both still fail: `dmesg | grep -i -E 'i2c|qup'` to tell a plain no-answer from a bus timeout. Optionally `sudo i2cget -y N 0x75 0x00` (TPS61280 revision register) as a check that the bus works; whether it answers with its enable low is unverified.

Never write register 0x00 (0xAA is a soft reset), and do not read 0x02 (reading it clears interrupt flags).

**Worst case:**
- If the boot chain left the pad on a higher supply than the chip's reset input tolerates, the pin would be over-driven. This is unlikely, because Android drives it the same way, and the optional read above would show the vin selection first.
- Standby current of the released chip is added to the sleep-current figure; the size is unverified.
- If a PVT board routes this pin elsewhere, an unknown net is driven high. No downstream source suggests that.

The change lives only in the RAM-booted kernel and is gone after a reboot. It should run after the current battery measurement is finished.

### What the check corrected (first step: needs-changes)

The direction is sound: drive PMI632 GPIO 8 high and leave TLMM 9 and PM8953 GPIO 5 alone. It cannot reset the phone: it writes only the PMI632 pad block at 0xc700, which has no other downstream user. It enables no regulator. Make these changes before using it:

1. Set the output buffer explicitly so a high actually reaches the pin. Without it, a boot-chain open-drain or zero-strength setting gives a false 'Read failed'. LOCAL TEST:

```
&pmi632_gpios {
	pinctrl-names = "default";
	pinctrl-0 = <&haptics_reset_release>;
	haptics_reset_release: haptics-reset-release-state {
		pins = "gpio8";
		function = "normal";
		drive-push-pull;
		qcom,drive-strength = <PMIC_GPIO_STRENGTH_LOW>;
		output-high;
	};
};
```

The PMIC_GPIO_* macros are already pulled in through pm8953.dtsi:7. Keep power-source unset, as the report says: the volt value of PMI632 vin-0 and vin-1 is unverified. If someone later wants to set it, copying the 0 that the mainline river dts uses on pmi632 gpio7 is a guess, not evidence.

2. Make sure the node sits under &pmi632_gpios. A "gpio8" under &tlmm would drive the fingerprint reset (river-pinctrl-overlay.dtsi:46-73).

3. Never reference TLMM 0, the DRV2624 nvctrl-gpio: it is TrustZone-owned (common-overlay.dtsi:27-38; mainline gpio-reserved-ranges <0 4>). Never enable pmi632_vib.

4. Drop the optional PMI632 pinconf-pins debugfs read. The worklist safety note forbids pinctrl dumps (worklist.md:24). If the pad state is wanted, Alexander has to decide that explicitly. It is not needed: with the explicit push-pull and strength above, the boot state does not matter for whether the line goes high.

5. Change 'gone after a reboot' to: the pad state may survive a warm reboot (unverified); a full power-off clears it, and Motorola's own kernel drives the pin the same way.

6. Keep the reads as proposed. Single i2cget of register 0x00 at 0x5b: expect 0x91. Then 0x5a: expect a failed read. Optionally 0x75 reg 0x00. Never write 0x00, never read 0x02, no bus scan. Run nothing until the current battery measurement on the phone is finished. Each command that writes to the phone (booting the test kernel) needs Alexander's yes.

7. Add to the risks: the board-id radio field (non-NA overlays use radio 0, NA uses 1, the phone reports 4) makes the overlay selection for this unit unverified. The supporting evidence for the AW8691 is the earlier note that Val Packett's river has one.

Worst case after these changes: the pin is driven at whatever supply the boot chain selected, as under Android. If PVT boards had rewired it (no evidence), an unknown net would see a logic high. There is no rail, no reset line of the SoC, and no TZ pin involved.

| Claim | Verdict | Why |
| --- | --- | --- |
| Proposed first step: 'PMI632 GPIO 8 becomes a push-pull output driven high ... That is the same condition Motorola's kernel creates.' | overstated | The mainline driver reads buffer type (CMOS vs open-drain) and output strength from the pad at probe and writes them back unchanged; only an explicit drive-push-pull / qcom,drive-strength changes them. If the boot chain left the pad open-drain (NMOS) or at strength 0 ('no' strength), output-high does not drive the line high, the chip stays in reset, and the test gives a false negative. The snippet sets neither property. |
| 'The change lives only in the RAM-booted kernel and is gone after a reboot.' | overstated | The DT change is not persistent, but the PMI632 GPIO pad registers it writes (EN_CTL, MODE_CTL, DIG_OUT_SOURCE) sit in the PMIC. Whether a warm reset (reboot without power-off) puts them back to defaults depends on the PON reset configuration, and nobody has checked that. Until something reconfigures the pad, the next boot (lk2nd, a stock kernel, or another test kernel) may still see GPIO 8 driven high. That is probably harmless, because Motorola's driver drives it the same way, but 'gone after a reboot' is not shown. |
| A PVT, radio-4 unit most likely uses the DVT1B overlay (claim confidence medium). | unsupported | The direction is plausible, but the report misses one detail of the board-id encoding. The non-NA overlays use board-id <0x45 rev>, so the radio field is 0. The NA overlays use (RIVER_RADIO_NA << 8 \| 0x45), so radio is 1. Nothing uses radio 4, so an exact match fails for this phone whichever overlay applies, and how the bootloader falls back is entirely unverified. The DVT1B inference rests only on it being the newest revision. There is also independent evidence the report does not cite: the earlier research says Val Packett's unit has the AW8691. |
| The DRV2624 node description (ti,nvctrl-gpio = <&tlmm 0 0>) is reported without any safety caveat. | unsupported | TLMM 0 is TrustZone-owned. The same river common overlay lists it in qcom,tz_gpio (tlmm-tz 0-3, 135-138), and the mainline river dts reserves it (gpio-reserved-ranges <0 4>). Any later DRV2624 experiment must never reference TLMM 0. It also hints that the DRV2624 wiring is an EVT0 leftover. |
| Mainline status covers only AW869x and DRV2624 drivers; nothing else in mainline is relevant to river haptics. | unsupported | The report leaves out that the local mainline pmi632.dtsi already has the PMI632 internal vibrator (pmi632_vib, "qcom,pmi632-vib", served by pm8xxx-vibrator.c), status disabled. Motorola deletes this node on river, so it must stay disabled: enabling it would drive a vibrator output that river does not use. The worklist already says so; the report should have flagged it as the one haptics path mainline does support and that must not be used. |

### Claims and evidence

| Claim | Evidence | Confidence |
| --- | --- | --- |
| River's downstream haptics nodes are both on &i2c_2: drv2624@5a (compatible "ti,drv2624", ti,nrst-gpio = <&pmi632_gpios 8 0>, ti,nvctrl-gpio = <&tlmm 0 0>, no IRQ, no supply) and aw869x_haptic@5B (compatible "awinic,aw869x_haptic", reset-gpio = <&pmi632_gpios 8 0>, irq-gpio = <&pm8953_gpios 5 0>, haptic-context-gpio = <&tlmm 9 0>, status okay, no supply). The IRQ pin state is PM8953 gpio5, bias-disable, power-source 3. The common overlay disables the DRV2624. | arch/arm64/boot/dts/qcom/sdm632-river-common-overlay.dtsi:41-89 (nodes), :91-99 (haptic_irq_default), :101-103 (&drv2624 status disabled). Local copy: \<SCRATCH>/haptics/dts/sdm632-river-common-overlay.dtsi | high |
| i2c_2 is the bus at 0x78b6000 (BLSP1 QUP2) on TLMM GPIO 6/7, both downstream and in the local mainline tree, so the reads on river3 went to the right bus. | Downstream arch/arm64/boot/dts/qcom/msm8953.dtsi:752-774 (i2c_2: i2c@78b6000) and msm8953-pinctrl.dtsi:822-834 (gpio6, gpio7, blsp_i2c2). Mainline: git show river-custom:arch/arm64/boot/dts/qcom/msm8953.dtsi:2516-2534 and :1002-1007. Log: devices/river/logs/2026-12-10-river3-sleep-current.txt ("i2c-0 is now 78b6000"). | high |
| Only the EVT0 overlays (board-id rev 0xA100, non-NA and NA) enable the DRV2624 and disable the AW869x. EVT2 (0xA200), NA-EVT2 and DVT1B (0xB1B0) do not touch haptics, so the AW869x stays enabled. No PVT overlay is built. | sdm632-river-evt-overlay.dts:23,30-38; sdm632-river-na-evt-overlay.dts:24,31-39; sdm632-river-evt2-overlay.dts:23-53; sdm632-river-na-evt2-overlay.dts:24-48; sdm632-river-dvt1b-overlay.dts:23-47; arch/arm64/boot/dts/qcom/Makefile:12-17 and :53-62. | high |
| A PVT, radio-4 (non-NA) XT1962-4 most likely uses the DVT1B overlay and therefore has the AW869x, not the DRV2624. This is inferred: how Motorola's bootloader maps hwrev PVT to an overlay is unverified, and RIVER_RADIO_NA is defined as 1, so radio 4 is not the NA variant. | sdm632-river-common-overlay.dtsi:25 (#define RIVER_RADIO_NA 1); Makefile:12-17 (no PVT dtbo). The bootloader's selection rule was not read anywhere: unverified. | medium |
| On the sibling phones the DRV2624 at 0x5a sits next to an AW8624 at 0x7f, not an AW869x. River is the only one of the three with the aw869x node. | sdm632-ocean-common-overlay.dtsi:378-401 (drv2624@5a, aw8624_haptic@7f); sdm632-channel-common-overlay.dtsi:93-116. Status lines for those nodes were not read, so which is populated on ocean/channel is unverified. | medium |
| The downstream AW869x driver needs only the reset GPIO to talk to the chip. It requests reset as output low and IRQ as input, then per attempt drives reset low, waits 1 ms, drives it high, waits 1 ms and reads register 0x00. It accepts only 0x91 ("aw8691 detected") and retries up to 5 times. It uses no regulator. Reset is therefore active low (high = running). | drivers/misc/awinic/aw869x/aw869x.c:2408-2421 (hw_reset), :2429-2459 (read_chipid), :2615-2631 (gpio requests), :49-52 (retry constants); aw869x_reg.h:7 (AW869X_REG_ID 0x00). grep for regulator/vdd in aw869x.c returned nothing. | high |
| The haptic-context GPIO (TLMM 9) is only read as an input to pick a gain; it is not needed for an ID read and need not be touched. | drivers/misc/awinic/aw869x/aw869x.c:1195-1215 (gpio_get_value, gain 0x20 / 0x06). | high |
| The downstream DRV2624 driver drives NRST low, waits 1 ms, drives it high, waits 2 ms, reads register 0x00 and accepts a high nibble of 0x00 (DRV2624) or 0x10 (DRV2625). | drivers/misc/drv2624_mmi.c:1502-1530; include/linux/drv2624_mmi.h:38-39 (DRV2624_REG_ID 0x00, DRV2624_ID 0x02). | high |
| Motorola's river defconfig builds both the AW869X and the DRV2624 driver, so the kernel config says nothing about which chip is fitted. | arch/arm64/configs/river_defconfig:1277 (CONFIG_INPUT_DRV2624_HAPTICS=y), :1305-1307 (CONFIG_INPUT_AWINIC_HAPTIC=y, CONFIG_AW869X_HAPTIC=y, AW8624 not set). | high |
| Nothing else in river's downstream include chain (54 files) uses PMI632 GPIO 8. The only other pmi632_gpios users are gpio3 and gpio4 as thermistor inputs, and Motorola defines no pinctrl state for gpio8, so under Android its supply level and pull are whatever the boot chain left. | grep over \<SCRATCH>/haptics/dts/: pmi632_gpios appears only in sdm450-pmi632.dtsi:49-63 (gpio3, gpio4) and sdm632-river-common-overlay.dtsi:62,81. | high |
| PM8953 GPIO 5 has one other downstream user, the fixed regulator adv_vreg, but river's base dts deletes that node. On river the pin is only the haptics interrupt. | msm8953-regulator.dtsi:875-881 (adv_vreg, gpio = <&pm8953_gpios 5 0>); sdm632-river-base.dts:37 (/delete-node/ &adv_vreg). The river audio overlay only adds PM8953 gpio6 (sdm632-river-audio-overlay.dtsi:106-126). | high |
| In the local mainline tree nothing configures PMI632 GPIO 8: the river dts touches only pmi632 gpio7. The spmi-gpio driver reads each pad's supply, pull, mode and function from the hardware at probe and leaves them alone, so on river3 the reset pin was in the boot-chain state, which is unknown. | git show river-custom:arch/arm64/boot/dts/qcom/sdm632-motorola-river.dts:292-299; pmi632.dtsi:213-221; drivers/pinctrl/qcom/pinctrl-spmi-gpio.c:939-950 and :1132-1142 (populate from hardware). The actual boot default of the pad was not read: unverified. | high |
| In the mainline spmi-gpio driver, DT GPIO number 8 maps to line offset 7 (gpioN = offset N-1), and the pad registers for PMI632 gpio8 start at 0xc700. | drivers/pinctrl/qcom/pinctrl-spmi-gpio.c:115 (PMIC_GPIO_PHYSICAL_OFFSET 1), :794-805 (of_xlate subtracts it), :1138 (pad->base = reg + i * range), :1267 (pmi632-gpio has 8 pins); pmi632.dtsi:215 (reg 0xc000). | high |
| Driving the pin as an output from Linux changes only mode and level. The driver writes the supply selection, pull, buffer type and strength back with the values it read at probe. A gpio-hog does not set the pin function, whereas a pinctrl state with function = "normal" does. | drivers/pinctrl/qcom/pinctrl-spmi-gpio.c:535-538 (PIN_CONFIG_LEVEL sets output_enabled and out_value), :579-655 (register writes from cached pad values), :751-760 (direction_output), :633-640 (function goes into the output source register). | high |
| Mainline has no AW8691/AW8695 driver. drivers/input/misc/aw86927.c in this tree handles AW86927 (ID 0x9270) and AW86938 (0x9380), read from registers 0x57/0x58. drv260x.c matches only DRV2604/2604L/2605/2605L; drv2665 and drv2667 are separate chips. No DRV2624 patch exists on patchwork in linux-input, linux-arm-msm or devicetree-bindings. | git ls-tree river-custom drivers/input/misc (aw86927.c, drv260x.c, drv2665.c, drv2667.c only); aw86927.c:146-149, :749-757, :864; drv260x.c:650-653; drv2665.c:291; drv2667.c:468; https://patchwork.kernel.org/api/patches/?project=linux-input&q=drv2624 returned 0 results. | high |
| The pending AW8695 series is "[PATCH v4 0/4] AW8695 haptic driver." by Griffin Kroah-Hartman (driver by Luca Weiss), 2026-11-19, message-id 20261119-aw8695_haptic_fp4_driver-v4-0-9d107334bdb2@fairphone.com. It lists only "awinic,aw8695" (added to awinic,aw86927.yaml, with Rob Herring's ack), checks chip ID 0x95, waits 3.5-4 ms after releasing reset, and uses an active-low reset GPIO. AW8691 is not covered. Patchwork state is "new". | https://lore.kernel.org/all/20261119-aw8695_haptic_fp4_driver-v4-2-9d107334bdb2@fairphone.com/t.mbox.gz (saved as \<SCRATCH>/haptics/v4.mbox: lines 85-160 cover, 296-320 binding, 521 CHIPID, 818-827 reset, 975 ID check, 1298 compatible, 1467-1472 FP4 node); https://patchwork.kernel.org/api/patches/?project=linux-input&q=aw8695 | high |
| v4 of the AW8695 driver no longer has F0 detection (the cover letter says devicetree-dependent variables were hardcoded and unnecessary functions removed). The worklist's planned "AW8691 tweak (no F0 read)" is therefore probably moot; an AW8691 port would mainly need the 0x91 ID and a check of register differences. | v4.mbox cover lines 118-121; grep for f0 in v4.mbox finds no F0 code, whereas the 2022 v1 has usleep_range(f0_trace_ms ...) (lore-t.mbox:2152). Register-level AW8691 vs AW8695 differences were not compared: unverified. | medium |
| A second related series is pending: "Input: Add Awinic AW8697 haptics driver" v3 by Armandas Kvietkus, 2026-10-13. It is the same register family (ID register 0x00, soft reset 0xaa, chip ID 0x97) and does not list AW8691. | https://lore.kernel.org/all/20261013-mainlining-v3-2-fca981f62b57@proton.me/t.mbox.gz (saved as aw8697v3.mbox: lines 33, 71-76, 299-301); patchwork state "new". | high |
| The original 2022 series (message-id 20220408115311.237039-1-luca.weiss@fairphone.com) was never merged as a driver. Its FP4 dts patch was accepted and then reverted in 2023, which is why the local tree only has a comment "awinic,aw8695 @ 5a" in the FP4 dts. | patchwork linux-arm-msm list: 20220408115311.237039-3 accepted, 20230827122842.63741-3-krzysztof.kozlowski@linaro.org revert accepted; git show river-custom:arch/arm64/boot/dts/qcom/sm7225-fairphone-fp4.dts:710. | high |
| The mainline river dts drives PMI632 GPIO 7 high as backlight enable, but Motorola's tree puts backlight enable on PM8953 GPIO 7. The two sources disagree; which is right was not determined. | git show river-custom:arch/arm64/boot/dts/qcom/sdm632-motorola-river.dts:257 and :292-299 (&pmi632_gpios gpio7 output-high) versus downstream sdm632-river-common-overlay.dtsi:334-343 and :356 (&pm8953_gpios gpio7, qcom,platform-bklight-en-gpio = <&pm8953_gpios 7 0>). | high |
| The same bus carries a TPS61280 boost converter at 0x75 whose enable pin is TLMM 111 (output-high downstream). Its register 0x00 is a revision register, which could serve as a read-only check that the bus works. Whether it answers with its enable low, and whether it feeds the haptics chip, is unverified. | sdm632-river-common-overlay.dtsi:66-75; sdm632-river-pinctrl-overlay.dtsi:15-24; drivers/platform/msm/tps61280.c:28 (TPS61280_REVISION 0x00). The mainline river dts has no gpio111 reference. | medium |

### Risks

- The boot-chain state of PMI632 GPIO 8 (direction, level, supply selection, function) is unknown. The snippet deliberately keeps the supply selection, so if it is wrong for the chip, the snippet does not correct it.
- The overlay for hwrev PVT is inferred (DVT1B). If a later board revision changed the haptics wiring, the public LineageOS tree would not show it.
- If the chip's VBAT comes through the TPS61280 and that converter is off under mainline (TLMM 111 is not driven by the river dts), releasing reset will not be enough. Enabling the converter is a separate step that affects a power path and needs its own research.
- Releasing reset leaves the chip in standby for the whole session, which slightly changes sleep-current numbers taken on that kernel.
- A pinctrl hog on the PMI632 GPIO controller takes effect at PMIC probe on every boot of that kernel; keep it out of any kernel meant for the charger or sleep tests.
- Reading the PMI632 pinconf-pins debugfs file conflicts with the wording of the worklist safety note ("no pinctrl dumps"), although it does not touch TLMM. It needs Alexander's explicit decision.
- The AW8691 register map may differ from the AW8695 beyond the chip ID. The pending v4 driver has only been shown to check 0x95, so a port needs a register comparison against Motorola's aw869x_reg.h first.
- Upstream policy: kernel-list contributions need AI disclosure, and the river dts node goes through msm8953-mainline, which takes human-authored work only. These notes are research and must not be turned into submission text.

### Open questions

- What state does the boot chain leave PMI632 GPIO 8 in (input, output low, or disabled; which supply selection)? Only a read on the phone can tell.
- Did the river3 reads fail with a plain no-answer or with a bus timeout? dmesg from that boot would tell; a timeout would point to bus pull-ups or pinmux, not reset.
- How does Motorola's bootloader choose an overlay for hwrev PVT when the tree only has EVT, EVT2 and DVT1B? Does stock firmware ship a PVT dtbo that the LineageOS tree lacks?
- Does the TPS61280 at 0x75 feed the haptics chip's VBAT, and what is TLMM 111 doing under mainline?
- Which is the real backlight-enable pin on river: PMI632 GPIO 7 (mainline dts) or PM8953 GPIO 7 (Motorola)? What is PMI632 GPIO 7 connected to?
- What do the PMI632 GPIO supply selections (vin-0, vin-1) correspond to in volts? Neither tree documents this for PMI632.
- Has anyone replied to the AW8695 v4 series besides the automated review bot, and would its authors accept an AW8691 ID? lore search returned 403, so only the thread mbox was read.
- What does TLMM 9 (haptic-context-gpio) sense on river? The driver only uses it to pick a gain.

