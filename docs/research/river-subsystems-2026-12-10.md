# Moto G7 (river): remaining subsystems, research notes (2026-12-10)

Read-only research into what is left on river after the first install: hardware (from Motorola's
downstream kernel and device configs), mainline status, what river lacks, effort, checks, tests and
upstream routes. Each area was cross-checked by a second reader; its corrections follow each area
and take precedence. These are notes for planning, not text for submission upstream. The worklist is
[devices/river/worklist.md](../../devices/river/worklist.md).


## Audio, haptics, FM radio

AUDIO, HAPTICS AND FM ON MOTO G7 "river": FINDINGS (read-only research, 2026-12-10)

Main finding: river's audio is built differently from every other msm8953 phone that msm8953-mainline supports. The generic Nura and msm8953 audio setup cannot be switched on for river. That setup is the PM8953 analog codec plus msm8916-wcd-digital on Primary and Tertiary MI2S, the qcom,msm8953-qdsp6-sndcard driver, and the msm8953-wcd UCM sequences.

Downstream river hardware (sdm632-river-audio-overlay.dtsi):
- The internal codec is turned off: &int_codec, &pmic_analog_codec, both WSA881x nodes and the PRI/QUIN MI2S pin groups are all set to "disabled".
- All analog audio goes through a Cirrus Logic CS47L35 "Marley" (Madera family) codec. It is controlled over SPI (spi_7 at 0x7af7000, interrupt on TLMM 46, reset on TLMM 68).
- Audio data moves between the ADSP and the CS47L35 over SLIMbus (slim_msm at 0xc140000).
- The loudspeaker is driven by a Cirrus CS35L41 boosted amplifier at address 0x40 on i2c_2 (0x78b6000, reset on TLMM 94, interrupt on TLMM 63). The CS47L35 feeds it over its AIF1 I2S port.
- The earpiece is driven by the CS47L35's own SPKOUT output on production boards. Early EVT/EVT2 boards use EPOUT instead.
- The headphones use the CS47L35 HPOUT1 output. Jack detection and headset buttons use the CS47L35's accessory-detect block.
- The machine driver is qcom,msm8952-audio-slim-codec with the "qcom,cs47l35-cs35l41-intf" property (techpack/audio/asoc/msm8952-slimbus.c and msm8952-dai-links.c).

Mainline status:
- Drivers for the CS47L35 (MFD and ASoC), the CS35L41 and the Qualcomm SLIMbus NGD controller all exist. None of them is enabled in Nura's kernel config: CONFIG_SLIMBUS, CONFIG_MFD_MADERA and CONFIG_SND_SOC_CS35L41_I2C are all unset.
- msm8953.dtsi has no SLIMbus nodes.
- The mainline cs47l35.c already has "cs47l35-slim1" and "cs47l35-slim2" interfaces, but with simple ops only. There is no SLIMbus device driver or stream setup for Madera. That glue is the main new code needed; the downstream equivalent is madera-slimbus.c, 534 lines.
- There is no Madera jack detection in mainline.
- The q6voice interface code in the fork only knows MI2S ports.
- There is no UCM profile for any Madera phone.
- PR #239 adds nothing for river audio. Its author lists audio as missing ("bonkers setup essentially outsourcing all DSP to an external Cirrus chip").

Nearest precedent: SLIMbus already works on another msm8953 phone with mainline, the Fairphone 3 (WCD9326 codec), in llg179's fork (msm8953-mainline issue #255, July–August 2026). That work describes the DT nodes, an NGD fix, a SLIMbus backend for apq8016_sbc and a SLIMbus voice path. It is AI co-authored, so it can serve as a test reference only. The msm8953-mainline maintainer has said he will not merge AI-assisted work (issue #263).

Haptics:
- Production river boards (DVT1B overlay and the shared common overlay) enable an Awinic haptics chip at 0x5B on i2c_2. The downstream driver accepts only chip ID 0x91, which is the AW8691. Reset is PMI632 GPIO8 and the interrupt is PM8953 GPIO5.
- The TI DRV2624 at 0x5A is enabled only on EVT0 boards. Val Packett's unit has the AW8691.
- Mainline has no driver for either chip:
  - aw86927.c handles only the AW86927 and AW86938, which are a different generation.
  - drv260x.c handles only the DRV2604/2605.
  - Luca Weiss's 2022 AW8695 driver was never merged. Val Packett's AW8691 changes to it are not public.
- The PMI632 LDO vibrator is deleted on river downstream, so leave pmi632_vib disabled.

FM radio: there is nothing in mainline. The downstream radio-iris driver talks to the WCNSS chip over SMD, and FM audio uses the AFE INT_FM ports. Treat FM as not feasible.

Rough plan, in order:
1. Kernel config (config-only).
2. SLIMbus nodes for msm8953 (DT).
3. CS47L35 and CS35L41 DT nodes.
4. Madera SLIMbus glue (new driver).
5. Machine driver changes: SLIMbus backend, Madera clocks, the codec-to-codec link to the amplifier.
6. UCM2 profile for river.
7. q6voice SLIMbus ports, for in-call audio.
8. Jack detection (driver port).
9. AW8691 haptics driver (port), which can be done in parallel at any time.

Nothing in this report was run on the phone. Every check listed is a read-only command for the user to run.

### Audio – overall topology (what river actually has)

Effort class: **new-driver**

**Hardware:** Downstream file sdm632-river-audio-overlay.dtsi. It disables &int_codec, &pmic_analog_codec, &wsa881x_i2c_f, &wsa881x_i2c_45, &cdc_pri_mi2s_gpios, &cdc_quin_mi2s_gpios, &cdc_us_euro_sw and &dai_slim. It enables &slim_msm with child "madera-codec" (compatible "cirrus,madera-slim-audio", elemental-addr = [00 00 60 63 FA 01]).

Codec: CS47L35 at &spi_7 reg 0, spi-max-frequency 26000000, interrupts TLMM 46, reset-gpios TLMM 68.

Amplifier: CS35L41 at &i2c_2 address 0x40.

Sound card node sound-madera: compatible "qcom,msm8952-audio-slim-codec", qcom,model "msm8952-madera-snd-card" (EVT/EVT2 boards use "msm8952-madera-epout-snd-card"), with qcom,cs47l35-cs35l41-intf.

Backend ports on the ADSP: SLIMBUS_0_RX/TX (16384/16385), SLIMBUS_1, SLIMBUS_3, SLIMBUS_4 and SLIMBUS_5_RX, plus INT_FM and BT SCO.

Two extra downstream-only blocks, msm-cirrus-playback (ADSP-side Cirrus speaker protection, crus_sp_rx0..7.bin, afe-port-id 16384) and aov_trigger ("mmi,aov-trigger"), are not needed on mainline.

**Mainline status:** All other msm8953-mainline phones share one audio design: ocean (TFA9874 amp at 0x34 on i2c_2 via QUINARY_MI2S_RX), potter, FP3 (AW8898), daisy, tissot, mido, vince, onclite, casuarina and asus (TFA9895). Each uses &wcd_codec ("qcom,pm8916-wcd-analog-codec") plus &lpass_codec ("qcom,msm8916-wcd-digital-codec") on PRI/TER MI2S through sound-card@c051000 ("qcom,msm8953-qdsp6-sndcard").

River's mainline DTS has only &lpass status okay. The ADSP boots, APR comes up, and no card is created.

PR #239 contains no river audio commits. Its description says the author could get cs47l35 and cs35l41 to attach but not the routing.

**Missing for river:** Everything below: SLIMbus controller, CS47L35 node, Madera SLIMbus glue, CS35L41 node, machine-driver support, UCM, voice ports, jack detection and kernel config.

WARNING: do not try the generic route of enabling &wcd_codec and &sound_card. Downstream disables the PM8953 analog codec on river, so that path is probably not wired. It would also mux the CDC PDM and PRI MI2S pins, which may be used for other things on river.

**Effort:** Multi-part, several weeks or more. Only the Madera SLIMbus glue is a genuinely new driver. The rest is DT, config and changes to existing drivers. No other mainline phone pairs a Madera codec with Qualcomm SLIMbus, so there is no direct template.

**Read-only check:**

```text
cat /proc/asound/cards   (expect '--- no soundcards ---')
ls /dev/snd
dmesg | grep -i -E 'adsp|lpass|apr|q6|asoc'
for r in /sys/class/remoteproc/remoteproc*; do echo $r $(cat $r/name) $(cat $r/state); done
cat /sys/firmware/devicetree/base/soc@0/spi@7af7000/status | tr -d '\0'; echo
cat /sys/firmware/devicetree/base/soc@0/i2c@78b6000/status | tr -d '\0'; echo
```

**Test checklist:**

```text
[ ] ALSA card registered (model, for example, "motorola-river")
[ ] Speaker playback
[ ] Earpiece playback
[ ] Headphone playback
[ ] Primary mic capture
[ ] Secondary mic capture
[ ] Headset mic capture
[ ] In-call downlink and uplink on earpiece, speaker and headset
[ ] Jack insert/remove and headset buttons
[ ] No xruns over 10 minutes
[ ] Audio survives suspend/resume (s2idle)
[ ] Audio survives an ADSP restart
[ ] Power after playback stops returns to the idle baseline
```

**Upstream route:** DTS and fork-only drivers go through msm8953-mainline/linux PRs (human-authored only), then linux-arm-msm for DTS (Bjorn Andersson, Konrad Dybcio).

ASoC/qcom and SLIMbus changes go to Srinivas Kandagatla (linux-sound and linux-arm-msm lists).

Madera and CS35L41 changes go to Cirrus (Charles Keepax, Richard Fitzgerald; linux-sound and patches@opensource.cirrus.com).

UCM goes to msm8953-mainline/alsa-ucm-conf, then a Nura pmaports bump of soc-qcom-msm8953.

Mainline requires AI-assistance disclosure. msm8953-mainline and Nura accept no AI-assisted work.

**Sources:** https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/arch/arm64/boot/dts/qcom/sdm632-river-audio-overlay.dtsi ; https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/arch/arm64/boot/dts/qcom/sdm632-river-evt-overlay.dts ; https://github.com/msm8953-mainline/linux/blob/v7.1.3-r0/arch/arm64/boot/dts/qcom/sdm632-motorola-river.dts ; https://github.com/msm8953-mainline/linux/blob/v7.1.3-r0/arch/arm64/boot/dts/qcom/msm8953.dtsi#L2986 ; https://github.com/msm8953-mainline/linux/blob/v7.1.3-r0/arch/arm64/boot/dts/qcom/sdm632-motorola-ocean.dts ; https://github.com/msm8953-mainline/linux/pull/239 ; https://wiki.nura.eco/wiki/Motorola_Moto_G7_(motorola-river) (status_audio = N, status_calls = P)

### Audio – kernel config in Nura (quick win, needed by everything)

Effort class: **config-only**

**Hardware:** n/a

**Mainline status:** In Nura's config-postmarketos-qcom-msm8953.aarch64 (kernel 7.1.3, msm8953-mainline tag v7.1.3-r0), these are NOT set:
- CONFIG_SLIMBUS
- CONFIG_MFD_MADERA
- CONFIG_SND_SOC_CS35L41_I2C
- CONFIG_INPUT_AW86927 (irrelevant for river)
- CONFIG_INPUT_DRV260X_HAPTICS
- CONFIG_MEDIA_RADIO_SUPPORT

Already present: CONFIG_SPI_QUP=y, CONFIG_I2C_QUP=y, CONFIG_QCOM_BAM_DMA=y, CONFIG_INPUT_FF_MEMLESS=y, CONFIG_SND_SOC_APQ8016_SBC=m, the full set of CONFIG_SND_SOC_QDSP6_* options including Q6VOICE, CONFIG_INPUT_PM8XXX_VIBRATOR=m, CONFIG_INPUT_QCOM_SPMI_HAPTICS=m.

**Missing for river:** Enable, as modules where possible:
- SLIMBUS
- SLIM_QCOM_NGD_CTRL
- MFD_MADERA
- MFD_MADERA_SPI
- MFD_CS47L35
- SND_SOC_CS47L35 (pulls in SND_SOC_MADERA and the wm_adsp/cs_dsp firmware code)
- SND_SOC_CS35L41_I2C
- later, the Kconfig symbol of whichever AW869x driver gets ported

All symbol names were checked against upstream Kconfig.

**Effort:** Hours. On its own it changes nothing until the DT nodes exist. It must go into the shared msm8953 config, which touches every device.

**Read-only check:**

```text
zcat /proc/config.gz 2>/dev/null | grep -E 'CONFIG_(SLIMBUS|SLIM_QCOM|MFD_MADERA|MFD_CS47L35|SND_SOC_CS47L35|SND_SOC_CS35L41|SND_SOC_MADERA|MEDIA_RADIO)' || grep -E 'SLIMBUS|MADERA|CS35L41' /boot/config-* 2>/dev/null
```

**Test checklist:**

```text
[ ] Modules load (lsmod | grep -E 'slim|madera|cs47l35|cs35l41')
[ ] No new probe errors on the other msm8953 devices sharing the config
```

**Upstream route:** Nura pmaports MR on device/community/linux-postmarketos-qcom-msm8953 (no AI-assisted content). The fork's msm8953 config fragments live in msm8953-mainline/linux arch/arm64/configs.

**Sources:** https://gitlab.nura.eco/nura/pmaports/-/blob/main/device/community/linux-postmarketos-qcom-msm8953/config-postmarketos-qcom-msm8953.aarch64 ; https://gitlab.nura.eco/nura/pmaports/-/blob/main/device/community/linux-postmarketos-qcom-msm8953/APKBUILD ; https://github.com/torvalds/linux/blob/master/drivers/slimbus/Kconfig ; https://github.com/torvalds/linux/blob/master/drivers/mfd/Kconfig ; https://github.com/torvalds/linux/blob/master/sound/soc/codecs/Kconfig

### Audio – SLIMbus controller (msm8953 NGD + BAM)

Effort class: **dts+existing-driver-change**

**Hardware:** Downstream msm8953.dtsi (L830) node slim_msm: slim@c140000:
- compatible "qcom,slim-ngd"
- reg <0xc140000 0x2c000> (slimbus_physical) and <0xc104000 0x2a000> (slimbus_bam_physical)
- interrupts <0 163 0>, <0 180 0>
- qcom,apps-ch-pipes = <0x600000>, qcom,ea-pc = <0x200>

The ADSP is the bus master (framer). The madera device is the satellite.

**Mainline status:** Driver: drivers/slimbus/qcom-ngd-ctrl.c, compatibles "qcom,slim-ngd-v1.5.0" and "qcom,slim-ngd-v2.1.0" (fork qcom-ngd-ctrl.c L1430). The 2026 NGD fix series ("Fix probe error path ordering" through "Avoid ABBA on tx_lock/ctrl->lock", commits 120134fe75c6..55f2ea9ff83c) is already in v7.1.3-r0.

No SLIMbus nodes exist in the fork's msm8953.dtsi. msm8996 uses the same layout pattern upstream (slimbam at 0x9184000, slim-ngd@91c0000 v1.5.0).

Proven on msm8953 by llg179's Fairphone 3 work (issue #255; commit fc85f08ea5f3 on llg179org/linux):
- slimbam: dma-controller@c104000 { compatible "qcom,bam-v1.7.0"; qcom,controlled-remotely; reg <0x0c104000 0x2a000>; interrupts GIC_SPI 180; qcom,ee=<1>; qcom,num-ees=<3>; num-channels=<23>; }
- slim_msm: slim-ngd@c140000 { compatible "qcom,slim-ngd-v1.5.0"; reg <0x0c140000 0x2c000>; interrupts GIC_SPI 163; dmas <&slimbam 3>, <&slimbam 4>; dma-names "rx","tx"; slim@1 { reg = <1>; ... } }

The earlier "QDSP6SS 0x0c20002c bit 3" framer quirk was later reverted as unnecessary (commit 9e57a4ca9037). Its message says the log lines "capability exchange timed-out" and "TX timed out:MC:0xd" also appear on working boots.

The same fork adds "slimbus: qcom-ngd-ctrl: implement disable_stream" (693f4e5c99f6). Without it, the ADSP keeps an XO vote after capture.

This work is AI co-authored (per its commit trailer) and is not in msm8953-mainline.

**Missing for river:** - slimbam and slim-ngd nodes (in msm8953.dtsi, status disabled, enabled in the river DTS)
- a slim@1 child holding the Madera device
- CONFIG_SLIMBUS and CONFIG_SLIM_QCOM_NGD_CTRL
- optionally the disable_stream fix (power)

The msm8953 NGD hardware version is assumed to be the same as v1.5.0. This is not measured on river.

**Effort:** Days of DT work if the FP3 result carries over. The driver change (disable_stream) affects power only. The risk is whether river's ADSP firmware brings the framer up for a Madera satellite the way FP3's does for its WCD.

**Read-only check:**

```text
ls /sys/bus/slimbus/devices 2>&1   (expect: no such directory today)
dmesg | grep -i -E 'slim|ngd'
ls /sys/firmware/devicetree/base/soc@0/ | grep -i -E 'slim|c140000|c104000'
```

**Test checklist:**

```text
[ ] dmesg shows qcom,slim-ngd-ctrl c140000.slim-ngd probing without a fatal error
[ ] The satellite enumerates: a device appears under /sys/bus/slimbus/devices and gets a logical address (FP3 log equivalent: 'SLIM SAT: Rcvd master capability')
[ ] Survives an ADSP restart (echo stop/start on the ADSP remoteproc state; run only after other tests pass)
[ ] After capture stops, LPASS no longer holds XO (RPM master stats or idle power back to baseline)
```

**Upstream route:** msm8953.dtsi nodes: msm8953-mainline PR, then linux-arm-msm.

NGD driver fixes: Srinivas Kandagatla (SLIMbus maintainer, linux-sound).

The llg179 commits are AI co-authored, so the msm8953-mainline maintainer will not take them (issue #263: 'i will not merge any AI assisted stuff'). Use them only to confirm the hardware works. A human contributor must write any submission independently.

**Sources:** https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/arch/arm64/boot/dts/qcom/msm8953.dtsi#L830 ; https://github.com/msm8953-mainline/linux/blob/v7.1.3-r0/drivers/slimbus/qcom-ngd-ctrl.c#L1430 ; https://github.com/torvalds/linux/blob/master/arch/arm64/boot/dts/qcom/msm8996.dtsi#L3556 ; https://github.com/torvalds/linux/blob/master/arch/arm64/boot/dts/qcom/apq8096-db820c.dtsi#L976 ; https://github.com/msm8953-mainline/linux/issues/255 ; https://github.com/msm8953-mainline/linux/issues/255#issuecomment-5064230675 ; https://github.com/llg179org/linux/commit/fc85f08ea5f3 ; https://github.com/llg179org/linux/commit/9e57a4ca9037 ; https://github.com/llg179org/linux/commit/693f4e5c99f6 ; https://github.com/msm8953-mainline/linux/issues/263#issuecomment-6899295728

### Audio – CS47L35 (Madera) codec: control over SPI, supplies and clocks

Effort class: **dts-only**

**Hardware:** Downstream &spi_7 (BLSP2 QUP3, 0x07af7000; pins gpio135/137/138 data and clock, gpio136 chip-select) node cs47l35@0:
- compatible "cirrus,cs47l35", spi-max-frequency 26000000
- interrupt-parent tlmm, interrupts <46 0>, interrupt-controller, gpio-controller
- reset-gpios <&tlmm 68 0>
- pinctrl: marley_irq_default (gpio46 pull-up), marley_reset_default (gpio68 output-high), madera_mclk_default (PM8953 gpio6, function "dtest3")
- supplies: AVDD, DBVDD1, DBVDD2, CPVDD, CPVDD1, CPVDD2 = pm8953_l6; DCVDD = pm8953_s4; SPKVDD = dummy
- cirrus,micbias1 and cirrus,micbias2 = <2600 1 1 1 1 1 1 0>
- cirrus,inmode = <0 0 0 1 0 0 0 0>, cirrus,out-mono = <0 1 0 0 0 0>
- cirrus,gpio-defaults (AIF1, AIF2, AIF3 pins)
- an accdet block
- DSP firmware (optional): marley-dsp1-ultrasound.wmfw/.bin, marley-dsp2-aov-frontend.wmfw, marley-dsp3-aov-control.wmfw

Clocks in the downstream machine driver (msm8952-slimbus.c L3220–3345):
- FLL1 reference is MCLK2 at 32768 Hz when idle and SLIMCLK at 1.536 MHz during playback
- SYSCLK = 294912000/3 (98.304 MHz), DSPCLK = 294912000/2 (147.456 MHz), OPCLK = 12.288 MHz

**Mainline status:** Mainline has:
- drivers/mfd/madera-core.c and madera-spi.c (SPI id "cs47l35")
- sound/soc/codecs/cs47l35.c with outputs EPOUTP/N, SPKOUTP/N, "HPOUT1 Demux", ISRC widgets and SLIMTX/SLIMRX mixers
- bindings: Documentation/devicetree/bindings/mfd/cirrus,madera.yaml (compatible "cirrus,cs47l35"; clocks mclk1/mclk2/mclk3, where mclk2 must be an always-on 32k clock; AVDD/DBVDD1/CPVDD1/DCVDD/MICVDD supplies; reset-gpios) and sound/cirrus,madera.yaml (cirrus,inmode, cirrus,out-mono, cirrus,dmic-ref, cirrus,max-channels-clocked)

madera-core warns "Missing MCLK2, requires 32kHz clock".

mainline madera.h defines MADERA_FLL_SRC_MCLK2 (1) and MADERA_FLL_SRC_SLIMCLK (3).

Not enabled in Nura's config. There is no node in the river DTS.

**Missing for river:** A &spi_7 codec@0 node (status okay) with compatible "cirrus,cs47l35", the TLMM 46 interrupt, TLMM 68 reset (polarity not verified: downstream uses flag 0 with idle output-high, and the binding treats reset as active-low), supplies, #sound-dai-cells, cirrus,inmode and cirrus,out-mono from downstream, plus pinctrl.

An MCLK2 32 kHz clock description. Downstream routes something out of PM8953 GPIO6 with function "dtest3". It is not verified that this is the 32 kHz sleep clock, or how to model it in mainline: probably sleep_clk plus a pm8953_gpios pinctrl state.

The DCVDD supply voltage needs checking. Downstream uses pm8953_s4, which the river mainline DTS constrains to 1.036–2.04 V.

**Effort:** About a day of DT work, plus care over the clock and supply questions. Getting DCVDD wrong could stress the codec, so check it against downstream or a schematic before powering it.

**Read-only check:**

```text
cat /sys/firmware/devicetree/base/soc@0/spi@7af7000/status | tr -d '\0'; echo   (expect disabled)
ls /sys/bus/spi/devices/ 2>&1
If debugfs is already mounted:
grep -E 'pin (46|68|135|136|137|138) ' /sys/kernel/debug/pinctrl/1000000.pinctrl/pinmux-pins
grep -E 'gpio6' /sys/kernel/debug/pinctrl/*pm8953*/pinmux-pins 2>/dev/null
```

**Test checklist:**

```text
[ ] madera-core probes and logs the CS47L35 device ID and revision
[ ] No 'Missing MCLK2' warning
[ ] /sys/bus/spi/devices/spi*.0/driver points to madera
[ ] The codec's IRQ line appears in /proc/interrupts
[ ] Madera GPIO and pinctrl chips register
[ ] Regmap readable through debugfs
[ ] No supply or regulator errors
[ ] Codec component listed in /sys/kernel/debug/asoc/components
```

**Upstream route:** DTS through msm8953-mainline PR, then linux-arm-msm. Any madera-core or binding change goes to Cirrus (Charles Keepax, Richard Fitzgerald; linux-sound, patches@opensource.cirrus.com; tree github.com/CirrusLogic/linux-drivers).

**Sources:** https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/arch/arm64/boot/dts/qcom/sdm632-river-audio-overlay.dtsi ; https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/arch/arm64/boot/dts/qcom/sdm632-moto-common-overlay.dtsi ; https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/techpack/audio/asoc/msm8952-slimbus.c#L3220 ; https://github.com/torvalds/linux/blob/master/Documentation/devicetree/bindings/mfd/cirrus,madera.yaml ; https://github.com/torvalds/linux/blob/master/Documentation/devicetree/bindings/sound/cirrus,madera.yaml ; https://github.com/torvalds/linux/blob/master/drivers/mfd/madera-core.c ; https://github.com/torvalds/linux/blob/master/drivers/mfd/madera-spi.c ; https://github.com/torvalds/linux/blob/master/sound/soc/codecs/madera.h ; https://github.com/msm8953-mainline/linux/blob/v7.1.3-r0/arch/arm64/boot/dts/qcom/msm8953.dtsi#L2745

### Audio – Madera SLIMbus data path (main blocker)

Effort class: **new-driver**

**Hardware:** Downstream sound/soc/codecs/madera-slimbus.c (534 lines) keeps a stashed slim_device and drives the bus with the old Qualcomm SLIMbus API (slim_define_ch, slim_connect_src/sink, slim_control_ch) from DAPM events, through madera_slim_tx_ev, madera_slim_rx_ev and madera_set_channel_map.

SLIMbus channel numbers: RX {144..149}, TX {128..133} (msm8952-slimbus.c L2155–2160).

The machine driver's back-end links bind cs47l35-slim1 and slim2 to SLIMBUS_0, 1, 3 and 4 (msm8952-dai-links.c).

**Mainline status:** Upstream cs47l35.c defines DAIs "cs47l35-slim1" (L1424) and "cs47l35-slim2" (L1443) with .ops = &madera_simple_dai_ops. Mainline has no Madera slim_driver, no slim_stream_allocate/prepare/enable calls and no set_channel_map for these DAIs.

Mainline SLIMbus devices are matched by "slim<manf>,<prod>" plus reg = <dev_index instance> (drivers/slimbus/core.c L216).

The WCD9335 maps the same way: downstream [00 01 A0 01 17 02] becomes upstream "slim217,1a0" reg <1 0>. By that analogy, river's madera elemental-addr [00 00 60 63 FA 01] would be compatible "slim1fa,6360", reg = <0 0>. This is derived and not verified on hardware.

No public mainline or fork work exists on Madera over Qualcomm SLIMbus.

**Missing for river:** New code: a SLIMbus device driver for the Madera interface, bound to "slim1fa,6360" (derived), linked to the SPI-probed codec. It needs to:
- implement set_channel_map/hw_params with slim_stream_* (model on wcd9335.c / wcd934x.c)
- map SLIMRX1–8 and SLIMTX1–8 to slave ports
- handle rate and word length
- switch FLL1 to the SLIMCLK reference while streaming

It also needs a DT child under slim@1.

**Effort:** Likely weeks. The downstream file is a usable functional reference but is written against a different SLIMbus API, so it means a rewrite rather than a port. Cirrus may have unpublished internal code, so ask them first.

**Read-only check:**

```text
Nothing to inspect on the phone yet. Confirm the absence with:
zcat /proc/config.gz | grep -E 'SLIMBUS|MADERA'
ls /sys/bus/slimbus 2>&1
```

**Test checklist:**

```text
[ ] The Madera SLIMbus device enumerates with a logical address
[ ] aplay at 48 kHz, 16-bit, 2 channels on the SLIMBUS_0_RX front end: SLIMRX1/2 widgets power up (/sys/kernel/debug/asoc/<card>/dapm)
[ ] FLL1 locks with no 'FLL' errors
[ ] arecord on SLIMBUS_0_TX gives non-silent data
[ ] Repeated open/close (100 times) without leaking channels
[ ] Rate switching works or is refused cleanly
[ ] ADSP restart recovers
```

**Upstream route:** Cirrus Madera maintainers (Charles Keepax, Richard Fitzgerald; linux-sound, patches@opensource.cirrus.com) for the codec side. Srinivas Kandagatla for anything that touches the SLIMbus core or NGD. Disclose AI assistance if any. A mainline submission would also want a second Madera-on-SLIMbus user, or a river DTS in mainline, to justify it.

**Sources:** https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/sound/soc/codecs/madera-slimbus.c ; https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/techpack/audio/asoc/msm8952-slimbus.c#L2155 ; https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/techpack/audio/asoc/msm8952-dai-links.c ; https://github.com/torvalds/linux/blob/master/sound/soc/codecs/cs47l35.c#L1424 ; https://github.com/torvalds/linux/blob/master/drivers/slimbus/core.c#L216 ; https://github.com/torvalds/linux/blob/master/arch/arm64/boot/dts/qcom/apq8096-db820c.dtsi#L976 ; https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/arch/arm64/boot/dts/qcom/sdm632-ext-audio-mtp.dtsi (tasha elemental-addr [00 01 A0 01 17 02])

### Audio – CS35L41 loudspeaker amplifier

Effort class: **dts-only**

**Hardware:** Downstream &i2c_2 (BLSP1 QUP2 at 0x78b6000; SDA/SCL on gpio6/gpio7) node cs35l41@40:
- compatible "cirrus,cs35l41", reg 0x40
- reset-gpios <&tlmm 94 0> (pinctrl output-high, pull-up)
- irq TLMM 63 (pull-up)
- VA-supply and VP-supply = dummy_vreg
- cirrus,boost-peak-milliamp 4500, cirrus,boost-ind-nanohenry 1000, cirrus,boost-cap-microfarad 15
- cirrus,asp-sdout-hiz 1
- cirrus,gpio-config2 { gpio-src-select 4, gpio-output-enable }

On-chip DSP firmware: cs35l41-dsp1-spk-prot.wmfw, cs35l41-dsp1-spk-prot.bin, cs35l41-dsp1-spk-cali.bin, cs35l41-dsp1-spk-diag.wmfw. NA boards use *-na.bin from sdm632-river-na-audio-overlay.dtsi, which only the NA EVT and EVT2 overlays include.

Data path: codec-to-codec link "MADERA-AMP" from cs47l35-aif1 to cs35l41-pcm (CS35L41_CODEC_NAME "cs35l41.2-0040"), I2S, CBS_CFS, S16_LE 48 kHz or 96 kHz, 2 channels, 1.536 MHz SCLK.

mixer_paths "speaker" route: SLIM_0_RX Channels One; SPK AMP PCM Gain 18; AIF1TX1 Input 1 = SLIMRX1; SPK PCM Source = DSP; SPK AMP Enable Switch 1.

The same bus also carries sx933x@28 (SAR sensor), tps61280@75 (TI boost, enable on TLMM 111) and the haptics chips.

**Mainline status:** sound/soc/codecs/cs35l41-i2c.c has an OF match for "cirrus,cs35l40" and "cirrus,cs35l41".

Binding cirrus,cs35l41.yaml covers reset-gpios, interrupts, VA-supply, VP-supply, #sound-dai-cells = 1, cirrus,boost-peak-milliamp, cirrus,boost-ind-nanohenry, cirrus,boost-cap-microfarad, cirrus,asp-sdout-hiz, cirrus,boost-type, cirrus,gpio1/2-src-select (gpio2: 4 = push-pull INTB, matching downstream), cirrus,gpio2-output-enable and cirrus,subsystem-id.

wm_adsp requests firmware as 'cirrus/' + '<part>-dsp1-spk-prot[-<system_name>].wmfw/.bin' (wm_adsp.c L760–805). Without cirrus,subsystem-id that is cirrus/cs35l41-dsp1-spk-prot.wmfw and .bin.

The "PCM Source" mux has ASP or DSP inputs, so the DSP can be bypassed.

There is no mainline equivalent of downstream msm-cirrus-playback (ADSP-side protection).

Not enabled in Nura's config.

**Missing for river:** - &i2c_2 status okay
- an amplifier node at 0x40: reset TLMM 94 (flag not verified, probably GPIO_ACTIVE_LOW), interrupt TLMM 63 level-low, boost values copied exactly from downstream, gpio2 options, #sound-dai-cells = <1>, sound-name-prefix "SPK"
- VA and VP supplies (downstream uses dummy; VP is probably vph_pwr, VA 1.8 V; not verified)
- CONFIG_SND_SOC_CS35L41_I2C
- the codec-to-codec link from the CS47L35 in the machine driver
- firmware placed under cirrus/: msm-firmware-loader links vendor/firmware/* flat into the firmware path, so the cirrus/ prefix will not match without packaging or symlinks

**Effort:** Hours of DT work, but it only makes sound once the CS47L35, SLIMbus and machine-driver pieces exist. Speaker safety: start with PCM Source = ASP (DSP bypassed), low gain and short tones. Wrong boost inductor or capacitor values can damage the part.

**Read-only check:**

```text
cat /sys/firmware/devicetree/base/soc@0/i2c@78b6000/status | tr -d '\0'; echo   (expect disabled)
P=$(cat /sys/module/firmware_class/parameters/path); echo $P; ls -l $P 2>/dev/null | grep -i -E 'cs35l41|crus_sp|marley'
If debugfs is mounted:
grep -E 'pin (6|7|63|94|111) ' /sys/kernel/debug/pinctrl/1000000.pinctrl/pinmux-pins
```

**Test checklist:**

```text
[ ] Probe logs the CS35L41 ID and revision
[ ] IRQ visible in /proc/interrupts
[ ] No boost or short-circuit errors at power-up
[ ] With PCM Source=ASP: a quiet 1 kHz tone through the speaker
[ ] Raise volume gradually, checking for distortion or thermal warnings in dmesg
[ ] Load 'Protection' firmware (DSP1 Preload Switch); confirm wm_adsp finds cirrus/cs35l41-dsp1-spk-prot.wmfw and .bin
[ ] Ten minutes of playback at moderate volume
[ ] Suspend/resume
```

**Upstream route:** DTS through msm8953-mainline, then linux-arm-msm. If driver changes are needed, they go to Cirrus (David Rhodes, Richard Fitzgerald; linux-sound). Firmware placement and symlinks are a Nura packaging question: msm-firmware-loader or the device package.

**Sources:** https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/arch/arm64/boot/dts/qcom/sdm632-river-audio-overlay.dtsi ; https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/arch/arm64/boot/dts/qcom/sdm632-river-na-audio-overlay.dtsi ; https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/techpack/audio/asoc/msm8952-dai-links.c#L530 ; https://github.com/LineageOS/android_device_motorola_river/blob/lineage-23.0/proprietary-files.txt ; https://github.com/LineageOS/android_device_motorola_river/blob/lineage-23.0/audio/mixer_paths.xml ; https://github.com/torvalds/linux/blob/master/sound/soc/codecs/cs35l41-i2c.c#L64 ; https://github.com/torvalds/linux/blob/master/Documentation/devicetree/bindings/sound/cirrus,cs35l41.yaml ; https://github.com/torvalds/linux/blob/master/sound/soc/codecs/wm_adsp.c#L760 ; https://gitlab.nura.eco/nura/msm-firmware-loader/-/blob/main/msm-firmware-loader.sh

### Audio – machine driver / sound card (ADSP back ends, clocks, amp link)

Effort class: **dts+existing-driver-change**

**Hardware:** Downstream machine driver techpack/audio/asoc/msm8952-slimbus.c and msm8952-dai-links.c:
- back ends SLIMBUS_0_RX/TX on cs47l35-slim1, SLIMBUS_1 on slim2, plus SLIMBUS_3 and SLIMBUS_4
- the "MADERA-AMP" codec-to-codec link
- msm_madera_init sets FLL1 from MCLK2 32768 Hz to SYSCLK, then DSPCLK and OPCLK 12.288 MHz
- an MCLK DAPM event switches FLL1 to SLIMCLK at 1.536 MHz
- the ADSP firmware does the routing (ASM, ADM, AFE)

**Mainline status:** The fork's sound/soc/qcom/apq8016_sbc.c ("qcom,msm8953-qdsp6-sndcard") only maps MI2S iomux registers (mic-iomux, spkr-iomux, pri-iomux, quin-iomux).

msm8953.dtsi's q6afedai declares only PRIMARY_MI2S_RX, TERTIARY_MI2S_TX and QUINARY_MI2S_RX. Its sound_card has fixed Primary and Tertiary MI2S links to lpass_codec and wcd_codec, which river must delete or override.

Mainline q6afe supports SLIMBUS_0–6 ports; apq8096-db820c uses SLIMBUS_6_RX and SLIMBUS_0_TX with wcd9335.

llg179's FP3 work adds "ASoC: qcom: apq8016_sbc: add SLIMbus backend, the FP3 WCD9335 card ..." (8714603bd1c8) and "do not latch the SLIMbus channel-map setup" (f6f9ea0211f8 / 0eed9f3dcba5). This is AI co-authored and not in msm8953-mainline.

**Missing for river:** - q6afedai dai entries for SLIMBUS_0_RX/TX (and maybe more)
- the river sound card: delete the inherited PRI/TER links; add SLIMbus playback and capture links to cs47l35-slim1; add a codec-to-codec link cs47l35-aif1 to cs35l41 with fixed params (48 kHz, S16, 2 channels)
- Madera clock setup (FLL1, SYSCLK, DSPCLK) in a link init callback, or through DT-described clocks if that can be agreed
- DAPM routes for the micbias wiring (IN1AL/IN2L to MICBIAS2A, IN2R to MICBIAS2B, IN1BR to MICBIAS1B)
- model = "motorola-river" (so UCM conf.d matching works)

**Effort:** One to two weeks once the SLIMbus glue exists. A codec-to-codec link plus SLIMbus back ends in apq8016_sbc is a non-trivial extension, and maintainers may prefer a new small machine driver.

**Read-only check:**

```text
cat /proc/asound/cards
cat /proc/asound/pcm 2>/dev/null
dmesg | grep -i -E 'q6afe|q6asm|q6adm|apr|snd|asoc'
ls /sys/bus/apr/devices/ 2>/dev/null   (exact names not verified)
```

**Test checklist:**

```text
[ ] Card registers with model motorola-river
[ ] amixer -c0 contents shows Madera controls and SPK-prefixed CS35L41 controls
[ ] aplay -D hw:0,0 plays through the speaker and earpiece paths
[ ] arecord -D hw:0,1 captures
[ ] Card survives an ADSP remoteproc restart
[ ] No 'q6afe port start failed' errors
```

**Upstream route:** QCOM ASoC (Srinivas Kandagatla; linux-sound and linux-arm-msm), with a DT binding update for the sound card compatible. msm8953-mainline for the fork-only apq8016_sbc msm8953 code (human-authored only).

**Sources:** https://github.com/msm8953-mainline/linux/blob/v7.1.3-r0/sound/soc/qcom/apq8016_sbc.c ; https://github.com/msm8953-mainline/linux/blob/v7.1.3-r0/arch/arm64/boot/dts/qcom/msm8953.dtsi#L2986 ; https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/techpack/audio/asoc/msm8952-slimbus.c#L3318 ; https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/techpack/audio/asoc/msm8952-dai-links.c#L369 ; https://github.com/torvalds/linux/blob/master/arch/arm64/boot/dts/qcom/apq8096-db820c.dtsi#L1021 ; https://github.com/llg179org/linux/commit/8714603bd1c8

### Audio – earpiece, microphones, headphones (UCM2 profile)

Effort class: **config-only**

**Hardware:** From river mixer_paths.xml (LineageOS device tree):
- Earpiece on production boards, path 'handset' -> 'handset-spkout': SPKOUT Input 1 = SLIMRX1, Speaker Digital Volume 128, Speaker Digital Switch 1. The CS47L35 class-D output drives the receiver.
- Earpiece on EVT/EVT2 boards (mixer_paths_madera_epout.xml): HPOUT1 Demux = EPOUT, HPOUT1L/R Input 1 = SLIMRX1/2.
- Speaker: via the CS35L41 (see that item).
- Headphones: HPOUT1L/R fed from SLIMRX5/6 through ISRC2INT1/2, HPOUT1 Digital Volume 120.
- Handset mic: IN1L, then ISRC2DEC1, then SLIMTX1 (IN1L Volume 12). 'AOV' sets In Rate to SYNCCLK rate 3 (96 kHz ADC) with LHPF.
- Second mic (mic2): ISRC2DEC2.
- Headset mic: IN1R Mux B, then ISRC2DEC4, then SLIMTX1.
- Dual-mic endfire: SLIMTX1 = ISRC2DEC1, SLIMTX2 = ISRC2DEC4.

**Mainline status:** msm8953-mainline/alsa-ucm-conf has profiles for Fairphone/fp3, Motorola/potter, Xiaomi daisy, mido, onclite, oxygen and vince, plus conf.d for casuarina, asus-ze520kl/ze552kl, huawei-milan and cd-18781y. All are built on ucm2/codecs/msm8953-wcd sequences. Nothing covers Madera.

Nura packages this repo in soc-qcom-msm8953-ucm, pinned to _ucm_commit 501bb905f2a3 (2026-10-06).

The Nura wiki's MSM8953 page says each device needs its own UCM file.

Mainline cs47l35.c control names match the downstream ones ("Speaker Digital Switch", "HPOUT1 Demux", ISRC2DEC1, SLIMTX mixers), so the mixer_paths routes translate almost one to one.

**Missing for river:** ucm2/conf.d/motorola-river/motorola-river.conf and ucm2/Motorola/river/HiFi.conf, with Speaker, Earpiece, Headphones, Mic, Headset Mic and a VoiceCall verb (or the per-device voice controls the msm8953 configs use). After that, bump the pin in Nura pmaports.

**Effort:** Days, once the kernel card exists. It needs real listening tests. Earpiece output level must start low: the class-D SPKOUT is driving a receiver.

**Read-only check:**

```text
ls /usr/share/alsa/ucm2/conf.d/ | grep -i -E 'moto|potter|river'
ls /usr/share/alsa/ucm2/Motorola/ 2>/dev/null
wpctl status 2>/dev/null | head -40
```

**Test checklist:**

```text
[ ] alsaucm -c motorola-river list _verbs and list _devices/HiFi
[ ] Speaker playback
[ ] Earpiece playback at a safe level
[ ] Headphones, left and right channels correct
[ ] Primary mic record
[ ] Second mic record
[ ] Headset mic record
[ ] wireplumber shows the right ports
[ ] Switching devices mid-playback
[ ] Phosh volume keys
```

**Upstream route:** PR to github.com/msm8953-mainline/alsa-ucm-conf (no AI). Then a Nura pmaports MR bumping _ucm_commit in device/community/soc-qcom-msm8953/APKBUILD. Eventually alsa-project/alsa-ucm-conf.

**Sources:** https://github.com/LineageOS/android_device_motorola_river/blob/lineage-23.0/audio/mixer_paths.xml ; https://github.com/LineageOS/android_device_motorola_river/blob/lineage-23.0/audio/mixer_paths_madera_epout.xml ; https://github.com/msm8953-mainline/alsa-ucm-conf ; https://github.com/msm8953-mainline/alsa-ucm-conf/blob/master/ucm2/Motorola/potter/HiFi.conf ; https://gitlab.nura.eco/nura/pmaports/-/blob/main/device/community/soc-qcom-msm8953/APKBUILD ; https://wiki.nura.eco/wiki/Qualcomm_Snapdragon_450/625/626/632_(MSM8953) ; https://github.com/torvalds/linux/blob/master/sound/soc/codecs/cs47l35.c

### Audio – voice calls (calls connect, no audio)

Effort class: **dts+existing-driver-change**

**Hardware:** Downstream voice runs entirely in the ADSP. The voice back ends are SLIMBUS_0_RX and SLIMBUS_0_TX, with the same Madera mixer paths as handset/speaker/headset (voice-handset -> handset, and so on).

**Mainline status:** Nura uses q6voiced with /usr/share/q6voiced/q6voiced.conf set to q6voice_card=0 and q6voice_device=4 (soc-qcom-msm8953-modem). river has no ALSA card, so there is nothing for q6voiced to open.

The fork's q6voice-dai.c only exposes MI2S port mixers (PRI_MI2S_TX through QUIN_MI2S_TX, and PRIMARY..QUINARY_MI2S_RX Voice Mixer). There is no SLIMbus voice port.

The q6voice stack (q6mvm, q6cvp, q6cvs, q6voice-dai) is fork-only, from 2020–2021 commits carried in the base of PR #239.

llg179org has "ASoC: q6voice-dai: add the SLIMbus voice path" (faac4c7dff1c). It is AI co-authored and not in msm8953-mainline.

The Nura wiki says calls work on most msm8953 devices with the earpiece selected by hand. Those devices have the WCD/MI2S path that river lacks.

**Missing for river:** - the whole sound card (items above)
- SLIMBUS_0_RX/TX voice mixer controls in q6voice-dai
- a UCM VoiceCall verb or devices
- a q6voiced device number that matches river's card (may differ from 4)
- earpiece and mic routes

**Effort:** Small once playback and capture over SLIMbus work. The q6voice-dai change is adding port entries.

**Read-only check:**

```text
rc-service q6voiced status 2>/dev/null; pgrep -a q6voiced
cat /usr/share/q6voiced/q6voiced.conf /etc/conf.d/q6voiced 2>/dev/null
grep -i q6voice /var/log/messages 2>/dev/null | tail -20
```

**Test checklist:**

```text
[ ] Call to *264: downlink audible on the earpiece
[ ] Uplink heard by the far end
[ ] Speakerphone toggle
[ ] Wired headset during a call
[ ] DTMF
[ ] Incoming call
[ ] Call volume keys
[ ] Ten-minute call with no dropouts
[ ] Audio returns to normal playback after the call
```

**Upstream route:** msm8953-mainline (q6voice is fork-only, human-authored submissions only). Mainline q6voice upstreaming is a separate long-term effort with QCOM ASoC (Srinivas Kandagatla).

**Sources:** https://gitlab.nura.eco/nura/pmaports/-/blob/main/device/community/soc-qcom-msm8953/q6voiced.conf ; https://wiki.nura.eco/wiki/Qualcomm_Snapdragon_450/625/626/632_(MSM8953) ; https://github.com/msm8953-mainline/linux/blob/v7.1.3-r0/sound/soc/qcom/qdsp6/q6voice-dai.c#L191 ; https://github.com/llg179org/linux/commit/faac4c7dff1c ; https://github.com/LineageOS/android_device_motorola_river/blob/lineage-23.0/audio/mixer_paths.xml

### Audio – headset jack detection and buttons

Effort class: **driver-port**

**Hardware:** CS47L35 accessory detect (downstream cirrus,accdet acc@1):
- init-mic-delay-ms 200, micd-detect-debounce-ms 600, micd-bias-start-time 8, micd-rate 6, micd-dbtime 1, micd-clamp-mode 0x4, cirrus,gpsw <1 0>
- micd-ranges: 100 = HEADSETHOOK, 150 = VOICE_ASSIST, 295 = VOLUME_UP, 1257 = VOLUME_DOWN
- downstream driver: drivers/extcon/extcon-madera.c
- audio-routing includes IN2L to GPSW

**Mainline status:** Mainline has no Madera accessory detection: madera.c has no jack code, and the madera bindings have no micd/accdet properties. arizona-jack.c exists only for the older Arizona codecs.

**Missing for river:** Port extcon-madera.c as an ASoC jack (the way Arizona jack handling moved into sound/soc/codecs/arizona-jack.c), extend the binding, and register the jack from the machine driver. Until then, headphones can be selected by hand in UCM.

**Effort:** Weeks. It is low priority: playback to headphones works without detection.

**Read-only check:**

```text
cat /proc/bus/input/devices | grep -i -E 'headset|jack'   (expect nothing)
```

**Test checklist:**

```text
[ ] evtest shows SW_HEADPHONE_INSERT and SW_MICROPHONE_INSERT on plug and unplug (3-pole and 4-pole)
[ ] Hook, volume-up and volume-down buttons give the right key codes
[ ] No false triggers during calls
[ ] PipeWire switches automatically
```

**Upstream route:** Cirrus Madera maintainers on linux-sound, with a binding update on devicetree@vger.kernel.org.

**Sources:** https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/arch/arm64/boot/dts/qcom/sdm632-river-audio-overlay.dtsi ; https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/drivers/extcon/extcon-madera.c ; https://github.com/torvalds/linux/blob/master/sound/soc/codecs/madera.c ; https://github.com/torvalds/linux/tree/master/sound/soc/codecs (arizona-jack.c, no madera jack)

### Haptics – Awinic AW8691 (production river)

Effort class: **driver-port**

**Hardware:** Downstream sdm632-river-common-overlay.dtsi, &i2c_2 node aw869x_haptic@5B:
- compatible "awinic,aw869x_haptic", reg 0x5B
- reset-gpio <&pmi632_gpios 8 0>
- irq-gpio <&pm8953_gpios 5 0> (pinctrl haptic_irq_default: gpio5, bias-disable, power-source 3)
- haptic-context-gpio <&tlmm 9 0> (purpose unknown)
- status okay

The same file disables drv2624@5a ("&drv2624 { status = \"disabled\"; }"). EVT and NA-EVT overlays (board-id 0xA100) re-enable the DRV2624 and disable the aw869x. The EVT2 (0xA200) and DVT1B (0xB1B0) overlays do not change haptics.

The downstream driver drivers/misc/awinic/aw869x/aw869x.c accepts only ID 0x91 in register 0x00 ("aw8691 detected").

Firmware: aw869x_haptic.bin (RAM waveform) and aw869x_rtp_*.bin ringtones.

The PMI632 vibrator (qcom,vibrator@5700) is deleted on river (sdm632-river-base.dts).

**Mainline status:** No mainline driver for AW8691 or AW8695.

Upstream drivers/input/misc/aw86927.c (compatible "awinic,aw86927"; also supports AW86938 since 2026-03) reads chip ID from registers 0x57/0x58 (0x9270 / 0x9380). That is a different generation and does not apply.

Luca Weiss posted "Input - aw8695: Add driver for AW8695 haptics" in April 2022: a 1391-line aw8695-haptics.c, RAM mode only, chip ID 0x95, with F0 detection. Jeff LaBundy reviewed it. It was never merged; there is no aw8695 file in upstream drivers/input/misc. The exact DT compatible could not be verified.

PR #239's author: 'my variant has the AW8691, I've added it to the AW8695 driver but it tries to read the f0 thingy which is apparently absent on this model'. That change is not public: valpackett/linux branch 'river' has no aw8695 file.

The fork has qcom,pmi632-vib (pm8xxx-vibrator) as pmi632_vib, status disabled. Keep it disabled on river.

**Missing for river:** - a driver: port or revive Luca's aw8695 with an AW8691 variant that skips F0 detection and calibration, exposing FF_RUMBLE (memless) the way upstream haptic drivers do
- a DT binding
- a river node on &i2c_2: reg 0x5b, reset-gpios <&pmi632_gpios 8 ...> (polarity not verified), interrupts-extended <&pm8953_gpios 5 ...> (trigger type not verified), pinctrl for PM8953 gpio5
- &i2c_2 enabled
- optional RAM waveform (Luca's driver uploads a built-in sine)

Chip identification needs a test DTB that enables i2c_2 with no driver bound, PMI632 GPIO8 high, then i2cget -y <bus> 0x5b 0x00: 0x91 means AW8691. Read single registers only; do not run a full i2cdetect scan, because the bus also carries cs35l41@40, sx933x@28 and tps61280@75.

**Effort:** One to two weeks. The unmerged 2022 driver plus the downstream aw869x.c give a full register map. It can be done independently of audio. Feedbackd (Phosh) will use it once /dev/input/eventX advertises FF_RUMBLE.

**Read-only check:**

```text
cat /proc/bus/input/devices | grep -i -E 'vib|haptic|rumble'   (expect nothing)
cat /sys/firmware/devicetree/base/soc@0/i2c@78b6000/status | tr -d '\0'; echo
P=$(cat /sys/module/firmware_class/parameters/path); ls -l $P 2>/dev/null | grep -i aw869x
If debugfs is mounted: grep -i gpio8 /sys/kernel/debug/pinctrl/*pmi632*/pinconf-pins 2>/dev/null; grep -i gpio5 /sys/kernel/debug/pinctrl/*pm8953*/pinconf-pins 2>/dev/null
Optional, run by the user in the bootloader (read-only): fastboot getvar all, and look for the hardware revision field; the field name is not verified. EVT (0xA100) means DRV2624; otherwise AW8691.
```

**Test checklist:**

```text
[ ] Probe reads ID 0x91
[ ] Input device with FF_RUMBLE appears
[ ] fftest /dev/input/eventN plays rumble effects
[ ] Short and long pulses felt
[ ] Interrupt line (PM8953 gpio5) in /proc/interrupts if used
[ ] feedbackd vibrates on keyboard tap and notification
[ ] No vibration stuck on after suspend/resume
[ ] No effect on cs35l41/sx933x on the same bus
```

**Upstream route:** linux-input (Dmitry Torokhov) plus devicetree list. The binding and driver could revive Luca Weiss's series: contact the author, keep his authorship, and add AW8691 support as a separate patch. Disclose AI assistance if any. The river DTS node goes through msm8953-mainline (human-authored only).

**Sources:** https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/arch/arm64/boot/dts/qcom/sdm632-river-common-overlay.dtsi ; https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/arch/arm64/boot/dts/qcom/sdm632-river-evt-overlay.dts ; https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/arch/arm64/boot/dts/qcom/sdm632-river-dvt1b-overlay.dts ; https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/arch/arm64/boot/dts/qcom/sdm632-river-base.dts ; https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/drivers/misc/awinic/aw869x/aw869x.c#L2429 ; https://github.com/LineageOS/android_device_motorola_river/blob/lineage-23.0/proprietary-files.txt ; https://github.com/torvalds/linux/blob/master/drivers/input/misc/aw86927.c#L146 ; https://lkml.iu.edu/hypermail/linux/kernel/2204.1/04016.html ; https://lore.kernel.org/r/20220408115311.237039-1-luca.weiss@fairphone.com ; https://github.com/msm8953-mainline/linux/pull/239 ; https://github.com/valpackett/linux/tree/river ; https://github.com/msm8953-mainline/linux/blob/v7.1.3-r0/drivers/input/misc/pm8xxx-vibrator.c#L287 ; https://github.com/msm8953-mainline/linux/blob/v7.1.3-r0/arch/arm64/boot/dts/qcom/pmi632.dtsi#L203

### Haptics – TI DRV2624 (EVT0 boards only)

Effort class: **new-driver**

**Hardware:** Downstream &i2c_2 node drv2624@5a:
- compatible "ti,drv2624"
- ti,rated_voltage 0x49, ti,overdrive_voltage 0x9A, ti,rated_voltage_reduced 0x19, ti,overdrive_voltage_reduced 0x55
- ti,lra_freq 0xCD (205 Hz), ti,lra_drive, ti,auto_cal, ti,auto_cal_time 0x02, ti,sample_time 0x1D, ti,drive_time 0x10
- ti,nrst-gpio <&pmi632_gpios 8 0> (shared with the AW869x reset)
- ti,nvctrl-gpio <&tlmm 0 0>

The driver is drivers/misc/drv2624_mmi.c. It reads register 0x00, where a high nibble of 0x00 means DRV2624 and 0x10 means DRV2625.

Enabled only in sdm632-river-evt-overlay.dts and sdm632-river-na-evt-overlay.dts (board-id 0xA100).

**Mainline status:** No mainline driver. drv260x.c matches only ti,drv2604, ti,drv2604l, ti,drv2605 and ti,drv2605l. No DRV2624 patch was found on lore; only downstream copies exist, for example Pixel 'bonito' kernels.

Note: TLMM 0–3 are gpio-reserved-ranges in the river mainline DTS (touch panel firmware SPI), so the nvctrl pin would collide.

**Missing for river:** Only relevant if the user's unit is an EVT0 board, which is unlikely for a retail XT1962-4. That would need a new driver and binding.

**Effort:** Skip unless the 0x5a register read shows a DRV2624. Production boards use the AW8691.

**Read-only check:**

```text
Same as the AW8691 item. Identification after a test DTB enabling i2c_2: i2cget -y <bus> 0x5a 0x00 should return 0x0X for DRV2624, or no ACK if the part is not fitted.
```

**Test checklist:**

```text
[ ] Only if the part is fitted: probe ID check
[ ] Auto-calibration
[ ] FF_RUMBLE effects
```

**Upstream route:** linux-input. Possibly extend drv260x-style bindings; a new driver needs TI-family maintainer review.

**Sources:** https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/arch/arm64/boot/dts/qcom/sdm632-river-common-overlay.dtsi ; https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/drivers/misc/drv2624_mmi.c#L1516 ; https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/arch/arm64/boot/dts/qcom/Makefile ; https://github.com/torvalds/linux/blob/master/drivers/input/misc/drv260x.c#L649 ; https://git.evolution-x.org/Evolution-X-Devices/kernel_google_msm-4.14/commit/7f072754a6794de44116d9100a777474584a4fc1

### FM radio (WCNSS iris FM)

Effort class: **not-feasible**

**Hardware:** Downstream msm8953.dtsi node qcom,iris-fm { compatible = "qcom,iris_fm"; }. Drivers are drivers/media/radio/radio-iris.c and radio-iris-transport.c (SMD transport). FM audio enters LPASS through the INT_FM_RX/TX AFE ports (msm-dai-q6-dev.12292/12293 in the sound-madera asoc-cpu list). It needs wired headphones as the antenna. River's WLAN/BT is the WCN3660B (mainline wcnss_iris compatible "qcom,wcn3660b").

**Mainline status:** No FM support in mainline or msm8953-mainline: there is no iris radio driver, and qcom_wcnss/wcn36xx only handle WLAN and BT. CONFIG_MEDIA_RADIO_SUPPORT is not set in Nura. msm8953.dtsi's q6afedai has no INT_FM ports. No ongoing effort was found.

**Missing for river:** Everything: a new V4L2 radio driver over the WCNSS rpmsg/SMD FM channel, q6afe INT_FM port support, the audio routing, and working headphone audio first (which depends on the whole audio stack).

**Effort:** It would be a new driver with no reference outside downstream and no community demand. Park it.

**Read-only check:**

```text
ls /dev/radio* 2>&1
zcat /proc/config.gz | grep MEDIA_RADIO
```

**Test checklist:**

```text
[ ] Not applicable until a driver exists
```

**Upstream route:** linux-media for a radio driver, plus QCOM ASoC for INT_FM ports. Not recommended now.

**Sources:** https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/arch/arm64/boot/dts/qcom/msm8953.dtsi ; https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/drivers/media/radio/radio-iris.c ; https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/arch/arm64/boot/dts/qcom/sdm632-river-audio-overlay.dtsi ; https://gitlab.nura.eco/nura/pmaports/-/blob/main/device/community/linux-postmarketos-qcom-msm8953/config-postmarketos-qcom-msm8953.aarch64

### Open questions

- Which board revision is the user's XT1962-4? The LineageOS kernel builds river overlays only for EVT (board-id 0x45/0xA100), EVT2 (0xA200), DVT1B (0xB1B0) and the NA EVT/EVT2 variants. Retail units most likely load DVT1B, which means AW8691 haptics, earpiece on CS47L35 SPKOUT and non-NA CS35L41 tuning. This is inferred, not measured. Confirm with a single i2cget at 0x5b and 0x5a after a test DTB, or from the bootloader's hardware revision getvar (field name not verified).
- Is the CS47L35 AIF2 or AIF3 wired to any SoC MI2S pins? That would allow a SLIMbus-free path. Downstream disables the PRI and QUIN MI2S pin groups but keeps QUAT MI2S clock code. This cannot be verified without schematics.
- Does river's ADSP firmware bring up the SLIMbus framer for the Madera satellite under mainline PAS boot? This works for FP3's WCD9326, but river has not been tested.
- Is the derived SLIMbus compatible "slim1fa,6360", reg <0 0> right? It comes from downstream elemental-addr [00 00 60 63 FA 01] by analogy with WCD9335 and was not checked on hardware.
- What is the MCLK2 32 kHz source for the CS47L35? Downstream muxes PM8953 GPIO6 to function "dtest3". How to describe it in mainline (sleep_clk plus pinctrl?) is unverified.
- Is the CS47L35 DCVDD really fed from pm8953_s4 as downstream says? What voltage does S4 sit at on river, and is that within the codec's DCVDD limits?
- What do TPS61280 at 0x75 on i2c_2 (enable on TLMM 111, output-high downstream) and haptic-context-gpio TLMM 9 do? Does the speaker amp or the haptics need the TPS61280 enabled?
- Do the vendor_a/vendor_b partitions on this phone still hold cs35l41-dsp1-spk-prot.wmfw/.bin and aw869x_haptic.bin? And how should Nura expose them under firmware/cirrus/, since msm-firmware-loader links vendor/firmware/* flat?
- Is Val Packett's AW8691 adaptation of the AW8695 driver published anywhere? It is not in valpackett/linux branch 'river'. What is the exact DT compatible in Luca Weiss's 2022 AW8695 binding? lore.kernel.org was not readable from here.
- Is the msm8953 SLIMbus NGD hardware version actually v1.5.0? The FP3 work assumes it and it works there; downstream only says qcom,ea-pc = <0x200>.

### Cross-check (takes precedence)

12 claims confirmed, 5 refuted or unverifiable.

- **refuted** (Nura kernel config): CONFIG_SLIMBUS, CONFIG_MFD_MADERA and CONFIG_SND_SOC_CS35L41_I2C are unset. Enabling SLIMBUS, SLIM_QCOM_NGD_CTRL, MFD_MADERA, MFD_MADERA_SPI, MFD_CS47L35, SND_SOC_CS47L35 and SND_SOC_CS35L41_I2C is a config-only step.
  **Correction:** The unset symbols are confirmed (https://gitlab.nura.eco/nura/pmaports/-/raw/main/device/community/linux-postmarketos-qcom-msm8953/config-postmarketos-qcom-msm8953.aarch64). The step is not config-only, though. SND_SOC_CS47L35 and SND_SOC_MADERA are hidden tristates with no prompt (https://raw.githubusercontent.com/torvalds/linux/master/sound/soc/codecs/Kconfig, around line 1129). Only SND_SOC_ALL_CODECS implies them, or a machine-driver Kconfig select, so a defconfig line alone gets dropped. The machine-driver Kconfig (apq8016_sbc or a new river card) must select or imply SND_SOC_CS47L35. The list is also missing two symbols: REGULATOR_ARIZONA_MICSUPP (the CS47L35 MFD registers madera-micsupp, which supplies MICVDD and the micbiases) and GPIO_MADERA. MFD_CS47L35 is a bool that depends on MFD_MADERA (https://raw.githubusercontent.com/torvalds/linux/master/drivers/mfd/Kconfig).

- **refuted** (SLIMbus disable_stream fix): The disable_stream fix exists only in llg179's AI-co-authored fork (693f4e5c99f6), so it is unusable for an upstreamable route.
  **Correction:** A human-authored equivalent is in mainline: "slimbus: qcom-ngd-ctrl: Implement disable_stream callback" by Viken Dadhaniya (Qualcomm), signed off by Srinivas Kandagatla, commit 099460e42aa8c2ff941d2650a047937073ef9f7f, committed 2026-10-02 (https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/commit/?id=099460e42aa8c2ff941d2650a047937073ef9f7f). Upstream master (7.4-rc6) has qcom_slim_ngd_disable_stream at line 1094. The fork's v7.1.3-r0 does not have it (only enable_stream, at line 996). Cherry-pick or backport the upstream commit, or wait for the fork to rebase. The llg179 commit 693f4e5c99f6 does carry an AI co-author trailer.

- **refuted** (q6afe DT entries): River needs q6afedai dai entries for SLIMBUS_0_RX/TX in msm8953.dtsi.
  **Correction:** Not needed. q6afe-dai.c registers every port, SLIMbus included, from q6dsp_audio_ports_set_config(). of_q6afe_parse_dai_data() only reads DT children for MI2S qcom,sd-lines (https://raw.githubusercontent.com/torvalds/linux/master/sound/soc/qcom/qdsp6/q6afe-dai.c, lines 1072-1170). db820c uses SLIMBUS_6_RX and SLIMBUS_0_TX without any q6afedai dai@ entries. What is actually needed: q6slim_set_channel_map (line 451) needs the slave channel numbers. The machine driver must call snd_soc_dai_get_channel_map() on the codec DAI and then set_channel_map() on the CPU DAI, as apq8096.c does at lines 39-82. So the new Madera SLIMbus DAI ops must implement get_channel_map (downstream madera-slimbus.c has madera_get_channel_map at line 421).

- **refuted** (CS47L35 DT details): Binding supplies are AVDD, DBVDD1, CPVDD1, DCVDD and MICVDD. The downstream properties (cirrus,micbias1/2, cirrus,gpio-defaults, inmode, out-mono) can be carried over. Getting DCVDD wrong in DT could stress the codec.
  **Correction:** (1) For cirrus,cs47l35 the mainline binding also requires SPKVDD-supply, DBVDD2-supply and CPVDD2-supply, plus gpio-controller, #gpio-cells, interrupt-controller and #interrupt-cells (https://raw.githubusercontent.com/torvalds/linux/master/Documentation/devicetree/bindings/mfd/cirrus,madera.yaml). SPKVDD feeds SPKOUT, which drives the earpiece on production boards. Downstream used dummy_vreg, so the physical rail (probably vph_pwr) still has to be identified. (2) cirrus,gpio-defaults and the cirrus,micbiasN arrays are downstream-only. Mainline uses madera pinctrl groups (aif1/aif2/aif3; AIF1 is needed for the CS35L41 link) and MICBIASx regulator child nodes (wlf,arizona.yaml schema). cirrus,inmode and cirrus,out-mono do exist in the mainline sound binding. (3) madera-core never calls regulator_set_voltage on DCVDD. It only enables it (line 299), and CS47L35 has no internal LDO1 (only CS47L85/WM1840 do, lines 506-528). Pointing DCVDD-supply at pm8953_s4 therefore cannot change the codec's voltage. The real risk is editing S4's constraints in the river DTS. Whether S4 physically feeds DCVDD is still unverified.

- **unverifiable** (Effort classes): Effort classes: SLIMbus controller = dts plus existing driver change; CS47L35 = dts-only; CS35L41 = dts-only; Madera SLIMbus glue = new driver; jack = driver port; AW8691 = driver port (1-2 weeks).
  **Correction:** Broadly reasonable, with three adjustments. (1) CS47L35 is not dts-only: it needs a Kconfig select for the hidden SND_SOC_CS47L35, an MCLK2 32 kHz clock model (PM8953 gpio6 'dtest3'; fixed-clock plus pinctrl is a guess) and the SPKVDD rail identified. (2) The SLIMbus controller driver change is now a cherry-pick of upstream 099460e42aa8, but ADSP framer bring-up for a Madera satellite is an unknown that could block everything. (3) The AW8691 work is a revive-and-extend of an unmerged 2022 series plus a new binding, likely the smallest self-contained upstreamable item. Every Madera audio item depends on the SLIMbus framer working on river, and that has not been tested.

**Suggested priority:** 1) Identify the board and the parts, read-only, before writing any code. Board-id or hardware revision. One test DTB that enables i2c_2 with no drivers bound, then single i2cget reads at 0x5b register 0x00 (expect 0x91) and 0x5a. Do not scan the whole bus: cs35l41@40, sx933x@28 and tps61280@75 share it. 2) Haptics (AW8691). It is independent of audio and the fastest daily-use win (feedbackd/Phosh). Revive Luca Weiss's 2022 'awinic,aw8695' series with his agreement, add an AW8691 variant that skips F0 detection, then add the river node on &i2c_2 (reset PMI632 gpio8, IRQ PM8953 gpio5). Route: linux-input plus a devicetree binding; the river DTS through msm8953-mainline (human-authored). Ask Val Packett whether the AW8691 change can be shared. 3) Audio stage A, control path only: &spi_7 CS47L35 and &i2c_2 CS35L41 nodes that probe, with no sound yet. Needs the Kconfig select for SND_SOC_CS47L35, REGULATOR_ARIZONA_MICSUPP, the MCLK2 32 kHz clock, and the SPKVDD/DCVDD rails checked. Ask Val, who already got both to attach. 4) Audio stage B, SLIMbus controller: slimbam and slim-ngd nodes in msm8953.dtsi, written independently from downstream, the upstream msm8996/db820c layout and z3ntu's human 2022 FP3 branch; backport upstream 099460e42aa8. The test that decides everything after it: does the Madera satellite get a logical address? 5) Audio stage C: Madera SLIMbus slim_device driver (stream setup plus get/set_channel_map, FLL to SLIMCLK). Ask Cirrus (Charles Keepax, Richard Fitzgerald) first. This is the main new code and the largest upstream contribution. 6) Machine driver: SLIMbus back ends plus a CS47L35 AIF1 to CS35L41 codec-to-codec link, in apq8016_sbc or a small new river card. Then a UCM2 profile based on mixer_paths.xml and the wm5102 UCM sequences. 7) Voice: q6voice-dai SLIMBUS_0 ports and a q6voiced device number for river's card. 8) Jack detection (port extcon-madera into ASoC, like arizona-jack). Low priority, because headphones can be selected by hand. 9) DRV2624 only if the 0x5a read shows one; FM radio is parked.

**Missed by the first reader:**

- A human-authored msm8953 SLIMbus DT reference exists: Luca Weiss's branch https://github.com/z3ntu/linux/commits/msm8953-5.16-fp3audio/ (commits e49f019a, 7822cb3e, dc4249d5). Luca cited it in https://github.com/msm8953-mainline/linux/issues/255. It is usable as a non-AI reference, unlike the llg179 commits.
- The NGD disable_stream fix is already in mainline as human-authored commit 099460e42aa8c2ff941d2650a047937073ef9f7f (Viken Dadhaniya / Srinivas Kandagatla, 2026-10-02). Backport it instead of pointing at the AI-co-authored 693f4e5c99f6.
- SND_SOC_CS47L35 and SND_SOC_MADERA are hidden Kconfig symbols, so a defconfig change is not enough; a machine-driver select or imply is needed. Also missing from the config list: REGULATOR_ARIZONA_MICSUPP and GPIO_MADERA (https://raw.githubusercontent.com/torvalds/linux/master/sound/soc/codecs/Kconfig).
- The mainline cirrus,madera binding requires SPKVDD-, DBVDD2- and CPVDD2-supply for cs47l35. SPKVDD powers the SPKOUT earpiece path on production boards, and its real rail is unknown (downstream uses dummy_vreg).
- Downstream cirrus,gpio-defaults and cirrus,micbiasN arrays have no mainline equivalent. Use madera pinctrl groups (aif1 for the amp link) and MICBIAS regulator child nodes (wlf,arizona.yaml).
- q6afe SLIMbus DAIs need no DT dai@ entries. The required piece is the channel-map handshake: the codec DAI's get_channel_map feeds q6slim_set_channel_map, as apq8096.c does. So the new Madera SLIMbus DAI ops must provide get_channel_map.
- madera-core never sets the DCVDD voltage. The DCVDD risk lies only in changing pm8953_s4 constraints in the river DTS, not in the DCVDD-supply phandle.
- Val Packett already got cs47l35 and cs35l41 to attach (PR #239 text). Asking for those DT fragments would save stage-A work.
- The AW8695 2022 compatible is verifiable: "awinic,aw8695" (https://lkml.iu.edu/hypermail/linux/kernel/2204.1/00512.html). Its binding is built around F0 properties that the AW8691 reportedly lacks, so the binding needs per-variant optional properties.
- msm8953-mainline/alsa-ucm-conf includes ucm2/codecs/wm5102 (Arizona, the closest Cirrus relative to Madera), a better starting template than msm8953-wcd.
- The Nura wiki also lists status_haptics = N for river. The checklist should flip it, along with status_audio and status_calls, after testing.
- The audio overlay is included by every river board variant through the common overlay. Only the earpiece path (SPKOUT vs EPOUT on EVT/EVT2) and the CS35L41 tuning (-na bins on NA EVT/EVT2) differ by variant.
- Not re-verified by this pass: the ocean TFA9874 / other-device audio claims, the wm_adsp firmware-name line numbers, msm-firmware-loader's flat linking, and the TPS61280's role (only its enable pin, TLMM gpio111 output-high, was confirmed).

## Power and platform

POWER and PLATFORM on river (Nura v26.12, msm8953-mainline v7.1.3-r0, lk2nd 23.1), from read-only web and source research on 2026-12-10. Nothing was run on the phone.

Battery: Nura's packaged kernel has no battery support at all. v7.1.3-r0 has no qcom_qg.c. Its qcom_smbx.c only knows qcom,pmi8998-charger and qcom,pm660-charger. CONFIG_CHARGER_QCOM_SMB2 is off. pmi632.dtsi has no charger@1000 or qgauge node, and the river dts has no battery node. So the "Partial" battery on the wiki, and in docs/roadmap.md line 32, describes draft PR #239's branch, not the installed kernel.

PR #239's "fuelgauge overreacts to voltage swings" comes from the crude QGauge driver it carries. That driver sets capacity on a straight line between the min and max design voltages, using the live averaged voltage. The sentence is in the PR body; the wiki river page only shows status_battery = P.

Upstream routes for the battery:
- **Fuel gauge:** Val Packett's QGauge series v1 (2026-11-12, changes requested, no v2 yet). It computes capacity with power_supply_batinfo_ocv2cap from the last good OCV. River therefore needs `ocv-capacity-celsius` and `ocv-capacity-table-N` in its battery node. The data exists downstream in qg-batterydata-jg30-{atl,scud}-3000mah.dtsi; downstream uses `qcom,pc-temp-v2-lut` when discharging, 6 temperatures by 56 points.
- **Charger:** Robin Snyders' SMB5 series for qcom_smbx (v4, 2026-08-20). It covers pm8150b and pm7250b, not pmi632, so a PMI632 follow-up is still needed. PR #239 already has pmi632 match data (3 A max).
- **Ocean (G7 Power):** its dts has been in mainline since Dec 2022, but neither mainline nor msm8953-mainline gives it a battery, charger or type-C node. It solves nothing here.

Suspend: only s2idle. The msm8953 tree has PSCI CPU and cluster idle states, forced by an out-of-tree "force-psci-domains" patch. There is no MPM (CONFIG_QCOM_MPM is off; PR #153 was closed unmerged) and no RPM stats node, so whether vdd-min or XO shutdown is ever reached cannot be seen today. SMD/QRTR interrupts are not wake-enabled, in mainline or in v7.1.3-r0, so incoming calls or SMS probably do not wake the phone from s2idle (per PR #153; not tested on river).

pclk0 warning: harmless (the display works). It appears because the river dts's simple-framebuffer lists GCC_MDSS_PCLK0_CLK and pclk0_clk_src in gcc-msm8953.c has no CLK_OPS_PARENT_ENABLE. sdm660-mainline PR #229 fixed the same warning with that flag. Ocean, potter and mido have the same framebuffer clock, so it is likely family-wide.

Clocks, thermal and GPU:
- **cpufreq (CPR4):** works but is out of tree. No CPR4 driver and no msm8953 entry in qcom-cpufreq-nvmem in mainline.
- **Thermal:** SoC tsens zones and cooling are present. River's board thermistors (msm_therm, chg_therm, quiet_therm) are missing; that would be dts-only work and is optional.
- **GPU:** devfreq is configured (OPPs up to 725 MHz on SDM632).

USB: OTG is fully described and configured (pmi632 typec, vbus regulator, dwc3 role switch); the wiki says Y. It only needs a test done over Wi-Fi SSH, because USB networking drops in host mode.

Kernel and boot hygiene:
- **The patched dtb reverts more often than documented.** boot-deploy (run by mkinitfs) copies the stock /boot/dtbs/qcom/sdm632-*.dtb flat to /boot every time. mkinitfs's trigger fires on changes under /lib/firmware/*, /usr/lib/udev, /usr/share/deviceinfo, /usr/share/kernel/* and others. So a firmware, udev or deviceinfo upgrade can also put back the stock /boot/sdm632-motorola-river.dtb and remove touch, not only a kernel upgrade.
- **Touch module rebuilds:** the kernel package ships no -dev headers (Alpine's akms cannot rebuild the module automatically) and CONFIG_MODVERSIONS is off.
- **lk2nd:** the package only installs /boot/lk2nd.img inside the rootfs. Updating lk2nd means running `fastboot flash lk2nd` by hand from lk2nd's fastboot.

Contribution policy: msm8953-mainline and Nura do not accept AI-assisted contributions, and mainline needs disclosure. The useful contributions from this phone are the user's own test reports and Tested-by lines on the QGauge and SMB5 series.

### Battery fuel gauge (PMI632 QGauge)

Effort class: **dts+existing-driver-change**

**Hardware:** PMI632 QG block at SPMI pmic@2 0x4800, SDAM nvram@b100 (learned capacity) and nvram@b600 (pmi632_sdam_7), battery thermistor on PMI632 ADC5 0x4a (BAT_THERM_100K_PU), battery ID on 0x4b. River battery: Motorola JG30 (part SB18C34004), 3000 mAh, 4.4 V, 100 kOhm NTC with beta 4250.

**Mainline status:** Mainline (torvalds/linux master, 7.4-rc6): no drivers/power/supply/qcom_qg.c and no fuel-gauge node in pmi632.dtsi.

Upstream series "Add driver for Qualcomm QGauge (qcom_qg) fuel gauge" v1, Val Packett, 2026-11-12, 5 patches:
1. Binding qcom,qg.yaml with compatibles qcom,pmi632-qg and qcom,pm6150-qg.
2. qcom_qg.c, 807 lines.
3. iio: qcom-spmi-adc5 adds ADC5_BAT_THERM_100K_PU.
4. pmi632 bat_therm channel@4a.
5. pmi632 node `pmi632_qgauge: fuel-gauge@4800` with 7 IRQs and `nvmem = <&pmi632_sdam_2>` (nvram@b100).

Patchwork state is changes-requested:
- Krzysztof Kozlowski: binding filename, dtbs_check.
- Uwe Kleine-König: style.
- Luca Weiss: the fixed bat_therm lookup table only fits 100k NTCs. FP3, also PMI632 with a 100k NTC, is "fine-ish".

No v2 on patchwork as of 2026-12-10. The cover letter credits PR #242 (Marc Lainez) for using power_supply_batinfo_ocv2cap.

Nura's kernel (msm8953-mainline v7.1.3-r0): no qcom_qg.c, no qgauge node, no channel@4a, and no QG Kconfig symbol.

Draft PR #239 (open, head b4f0fcea) carries "WIP! power: supply: Add crude driver for QGauge" (Danila Tikhonov) plus fixes. Its only compatible is qcom,pm6150-qg; its node is `qgauge@4800` with compatible "qcom,pmi632-qg", "qcom,pm6150-qg" and nvmem sdam_7. qcom_qg_get_capacity() interpolates linearly between voltage_min_design and voltage_max_design from the averaged live voltage. That is the "fuelgauge overreacts to voltage swings" quoted in the PR #239 body. The Nura wiki river page shows only status_battery = P; the sentence was not found on the wiki.

**Missing for river:** 1. A kernel carrying the QGauge series. Nura 7.1.3-r2 has nothing.
2. River dts: `battery: battery { compatible = "simple-battery"; ... }` and `&pmi632_qgauge { monitored-battery = <&battery>; status = "okay"; }`. PR #239 commit bc569af6a6f3 has a starting battery node: charge-full-design-microamp-hours = <3000000>, constant-charge-current-max-microamp = <1500000>, voltage-min-design-microvolt = <3400000>, voltage-max-design-microvolt = <4400000>.
3. OCV tables are mandatory with v1. Capacity comes only from power_supply_batinfo_ocv2cap(batt_info, ocv) and returns -ENODATA without an OCV, so the battery node needs ocv-capacity-celsius and ocv-capacity-table-N (see the battery-profile item).
4. v1 has no coulomb counting (its commit message says so). Capacity changes only at boot (PON OCV) and when the PMIC records a new good OCV in a quiet period.
5. Battery temperature needs the adc5 patch (3/5) plus channel@4a.

**Effort:** The driver is written by others and under mainline review. The river side is a battery node with OCV tables, enabling the node, and testing. Getting it into Nura depends on msm8953-mainline picking up the series or a later kernel; that was not verified. Expect days of testing, not driver writing.

**Read-only check:**

```text
Over SSH:
- `ls /sys/class/power_supply/` shows today only the type-C port.
- `zcat /proc/config.gz | grep -E 'QCOM_QG|CHARGER_QCOM_SMB2|QCOM_SPMI_ADC5|NVMEM_SPMI_SDAM'`
- `ls /sys/firmware/devicetree/base/soc@0/spmi@200f000/pmic@2/` should show no qgauge/fuel-gauge@4800 and no charger@1000.

Battery voltage today without a gauge: the PMI632 ADC (adc@3100 on pmic@2, channel@84 vbat_sns, channel@83 vph_pwr) is enabled and QCOM_SPMI_ADC5=m.
- `for d in /sys/bus/iio/devices/iio:device*; do echo $d; readlink -f $d; cat $d/name; ls $d | grep -E 'vbat_sns|vph_pwr|usb_in|chg_temp|bat_id|die_temp'; done`
- Then `cat` the matching `*vbat_sns_input`. Attribute names carry the DT label through extend_name. Check the unit by comparing with the expected 3.4 to 4.4 V.
```

**Test checklist:**

```text
Before: keep the stock 7.1.3 /boot files, the .dtb.orig and the touch module. A test kernel replaces /boot, and recovery from lk2nd is not yet tested.

With a kernel carrying QG (v2 preferred) and a river battery node with OCV tables:
1. A battery appears in /sys/class/power_supply; `upower -d` lists it; Phosh shows a percentage.
2. voltage_now is within 3.4 to 4.4 V and close to the ADC vbat_sns reading.
3. current_now is positive while charging and negative on battery. Casey's PR #239 commit inverted the sign for upower.
4. temp is near ambient after 30 min at rest (100k NTC, beta 4250).
5. Capacity at boot is plausible. Start a GPU-heavy app and then idle: capacity must not jump by more than about 5 points (the PR #239 failure mode).
6. Capacity updates after screen-off rest (new good OCV). Note how stale it gets during continuous use (no coulomb counter).
7. charge_full (SDAM learned) is read and compared with charge_full_design 3000000.
8. Log one full discharge (time vs capacity vs voltage). 0% should come near 3.4 V, not with a sudden power-off.
9. Readings are sane after suspend/resume.
10. Save the qcom_qg probe lines from dmesg.
```

**Upstream route:** Mainline Linux: driver and binding through the power-supply tree (Sebastian Reichel, linux-pm); pmi632.dtsi through Qualcomm arm64 dts (Bjorn Andersson, linux-arm-msm). Val Packett owns the series and the river dts.

The contribution from this phone is the user's own test of v2 on river: a reply with results and a Tested-by only for what was actually exercised. Mainline needs AI help disclosed in anything submitted.

The river battery node belongs in the river board dts (msm8953-mainline now, mainline when river goes upstream). msm8953-mainline and Nura do not accept AI-assisted contributions: report results in PR #239 or the MSM8953 Matrix room and let the maintainers carry the node.

**Sources:** - QG v1 cover: https://patchwork.kernel.org/project/linux-arm-msm/cover/20261112170841.2189322-1-val@packett.cool/
- QG v1 driver 2/5: https://patchwork.kernel.org/project/linux-arm-msm/patch/20261112170841.2189322-3-val@packett.cool/
- QG v1 pmi632 node 5/5: https://patchwork.kernel.org/project/linux-arm-msm/patch/20261112170841.2189322-6-val@packett.cool/
- QG v1 adc5 3/5 (Luca's NTC comment): https://patchwork.kernel.org/project/linux-arm-msm/patch/20261112170841.2189322-4-val@packett.cool/
- PR #239: https://github.com/msm8953-mainline/linux/pull/239
- PR #239 crude QG driver: https://github.com/valpackett/linux/blob/b4f0fceaa9c92aa6d943ff7dc493b9bc617ef1f6/drivers/power/supply/qcom_qg.c
- PR #239 river battery commit: https://github.com/valpackett/linux/commit/bc569af6a6f3
- PR #239 qgauge node commit: https://github.com/valpackett/linux/commit/272154b67f19
- PR #242: https://github.com/msm8953-mainline/linux/pull/242
- Issue #117 (FP3 QG): https://github.com/msm8953-mainline/linux/issues/117
- v7.1.3-r0 pmi632.dtsi: https://github.com/msm8953-mainline/linux/blob/v7.1.3-r0/arch/arm64/boot/dts/qcom/pmi632.dtsi
- v7.1.3-r0 river dts: https://github.com/msm8953-mainline/linux/blob/v7.1.3-r0/arch/arm64/boot/dts/qcom/sdm632-motorola-river.dts
- v7.1.3-r0 adc5 driver: https://github.com/msm8953-mainline/linux/blob/v7.1.3-r0/drivers/iio/adc/qcom-spmi-adc5.c
- Nura kernel config: https://gitlab.nura.eco/nura/pmaports/-/blob/v26.12/device/community/linux-postmarketos-qcom-msm8953/config-postmarketos-qcom-msm8953.aarch64
- Nura wiki river page: https://wiki.nura.eco/index.php?title=Motorola_Moto_G7_(motorola-river)&action=raw

### Charger (PMI632 SMB5 / SCHG)

Effort class: **dts+existing-driver-change**

**Hardware:** PMI632 charger block at 0x1000 (SCHG, SMB5 generation), USB input on the PMI632 type-C port. Downstream river values (&pmi632_charger in sdm632-river-common-overlay.dtsi):
- qcom,fcc-max-ua = <3000000>, qcom,fv-max-uv = <4400000>, qcom,usb-icl-ua = <3000000>, qcom,iterm-ma = <146>
- qcom,mmi-temp-zones (Motorola temperature zones)
- qcom,enable-charging-limit with upper 75 and lower 60
- thermal-mitigation steps from 3000 down to 300 mA

**Mainline status:** Mainline master qcom_smbx.c matches only qcom,pmi8998-charger and qcom,pm660-charger.

SMB5 series by Robin Snyders, v4 2026-08-20: "[v4,2/2] power: supply: qcom_smbx: add SMB5 support" plus a binding adding pm8150b and pm7250b. It contains no pmi632 compatible. Patchwork lists it as handled-elsewhere, so its merge state could not be verified; master 7.4-rc6 still lacks the pm8150b compatible. Other qcom_smbx patches are in-next (Fabricio Akio; David Heidelberg's vbus series v3).

Nura's v7.1.3-r0: qcom_smbx.c without pmi632; CONFIG_CHARGER_QCOM_SMB2 is not set (only CONFIG_CHARGER_QCOM_SMBCHG=y, which is for PMI8950/8994).

PR #239 (draft):
- qcom_smbx.c with pmi632_match_data (gen SMB5, current_step_size_ua 50000, current_limit_max_ua 3000000), from Luca Weiss's and Casey Connolly's squashed WIP fixes.
- pmi632.dtsi `pmi632_charger: charger@1000`, compatible "qcom,pmi632-charger", interrupts usb-plugin, bat-ov, wdog-bark and usbin-icl-change, io-channels usbin_i and usbin_v (commit 478b0007651b).

In PR #242, Val said SMB5 should go into qcom_smbx and pointed to Snyders' v4. A commenter there found that a separate pmi632 charger driver disabled hardware JEITA with no temperature fold-back in the gauge.

**Missing for river:** 1. The SMB5 support merged, then a PMI632 entry (binding compatible plus match data) in qcom_smbx.
2. A `charger@1000` node in pmi632.dtsi.
3. River dts `&pmi632_charger { monitored-battery = <&battery>; status = "okay"; }`.
4. Battery temperature (from QG) so charging health and temperature limits work.

Today: whether the PMI632 charges autonomously with hardware defaults while no driver is loaded has not been measured on river. Issue #117 reports FP3 "charging seems to work even without charger support in kernel".

**Effort:** The driver framework exists (qcom_smbx plus SMB5 v4). The PMI632 delta is small and already written in PR #239. Waits on SMB5 landing upstream; Val Packett and Luca Weiss are the people working on it.

**Read-only check:**

```text
- `cat /sys/class/typec/port0/power_role` with a charger plugged: expect sink.
- From the PMI632 IIO ADC (see the fuel-gauge item), read the attributes containing usb_in_v_div_16 (channel@8), usb_in_i_uv (channel@7), chg_temp (channel@9) and vbat_sns. Compare plugged with unplugged, and watch vbat_sns rise over 10 to 20 min plugged in. This shows whether hardware-default charging happens without a driver.
- `sudo dmesg | grep -iE 'smb|charger|vbus'`
```

**Test checklist:**

```text
Before any driver, measure only (read-only):
1. USB input voltage and current from the ADC with the PC port, then a 5 V wall charger.
2. vbat_sns trend while plugged.

With a kernel carrying SMB5 plus PMI632:
3. A usb/charger supply appears; online toggles on plug and unplug; the battery status goes Charging, then Discharging.
4. constant_charge_current_max matches the dts (1.5 A conservative vs 3 A downstream).
5. Float voltage is 4.4 V; charging terminates near full (iterm ~146 mA downstream).
6. Charge from 20% to full on a wall charger and record the time.
7. Watch the battery temperature during fast charge; do not leave it unattended until temperature-based limits are confirmed.
8. Phone-on-PC (SDP 500 mA) vs DCP detection.
9. Unplug and replug 10 times: no stuck state.
```

**Upstream route:** Mainline power-supply tree (linux-pm) for the qcom_smbx PMI632 entry and binding, after SMB5 v4 lands; Qualcomm dts for the pmi632.dtsi node. Authors: Val Packett and Luca Weiss, whose PMI632 bits are in PR #239. The user's part is testing and an own-words test report or Tested-by. The river dts enablement goes through the river dts owner (msm8953-mainline, no AI-assisted contributions).

**Sources:** - SMB5 v4 2/2: https://patchwork.kernel.org/project/linux-arm-msm/patch/20260820-submit-qcom-smbx-send-v1-v4-2-818dabb2771e@snyders.xyz/
- SMB5 v4 1/2 (binding): https://patchwork.kernel.org/project/linux-arm-msm/patch/20260820-submit-qcom-smbx-send-v1-v4-1-818dabb2771e@snyders.xyz/
- Mainline qcom_smbx.c: https://github.com/torvalds/linux/blob/master/drivers/power/supply/qcom_smbx.c
- v7.1.3-r0 qcom_smbx.c (lines 1040-1042): https://github.com/msm8953-mainline/linux/blob/v7.1.3-r0/drivers/power/supply/qcom_smbx.c
- PR #239 qcom_smbx.c (pmi632_match_data): https://github.com/valpackett/linux/blob/b4f0fceaa9c92aa6d943ff7dc493b9bc617ef1f6/drivers/power/supply/qcom_smbx.c
- PR #239 charger node commit: https://github.com/valpackett/linux/commit/478b0007651b
- PR #239 Kconfig commit: https://github.com/valpackett/linux/commit/0a650c72594e
- PR #242 discussion: https://github.com/msm8953-mainline/linux/pull/242
- Issue #117: https://github.com/msm8953-mainline/linux/issues/117
- Downstream river overlay (lines 271-298): https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/arch/arm64/boot/dts/qcom/sdm632-river-common-overlay.dtsi
- Nura kernel config: https://gitlab.nura.eco/nura/pmaports/-/blob/v26.12/device/community/linux-postmarketos-qcom-msm8953/config-postmarketos-qcom-msm8953.aarch64

### Battery profile data for river (OCV tables for simple-battery)

Effort class: **dts-only**

**Hardware:** JG30 3000 mAh pack, two downstream vendor profiles: qg-batterydata-jg30-atl-3000mah.dtsi (qcom,battery-type "JG30-ATL-3000mah") and qg-batterydata-jg30-scud-3000mah.dtsi ("JG30-SCUD-3000mah"). Both have:
- qcom,max-voltage-uv = <4400000>, qcom,fastchg-current-ma = <3000>
- qcom,batt-id-kohm = <82> (the same in both)
- qcom,battery-beta = <4250>, qcom,battery-therm-kohm = <100>

**Mainline status:** The mainline simple-battery binding supports ocv-capacity-celsius, ^ocv-capacity-table-[0-9]+$ (pairs of microvolts and percent), charge-term-current-microamp, factory-internal-resistance-micro-ohms and resistance-temp-table.

PR #239's river battery node has only charge-full-design, constant-charge-current-max (1.5 A, commented as conservative versus downstream 3 A), and voltage min/max design 3.4 V and 4.4 V. It has no OCV tables.

Downstream river (&mtp_batterydata in sdm632-river-common-overlay.dtsi): qcom,batt-id-range-pct = <15>, df-serialnum = "SB18C34004", includes both JG30 profiles. &pmi632_qg: qcom,vbatt-cutoff-mv = <3350>, qcom,vbatt-empty-mv = <3000>, qcom,vbatt-low-mv = <3400>, qcom,qg-iterm-ma = <250>.

Downstream qg-battery-profile.c maps qcom,pc-temp-v1-lut to TABLE_SOC_OCV1 and v2 to TABLE_SOC_OCV2. lookup_soc_ocv() uses OCV1 when charging and OCV2 when discharging; likewise fcc1 when charging and fcc2 when discharging.

**Missing for river:** 1. Convert the discharge table qcom,pc-temp-v2-lut (ATL: columns -10/0/10/25/40/50 °C, 56 SOC rows from 10000 to 0 in 0.01% units, data in 0.1 mV, e.g. 43905 = 4.3905 V at 100% and -10 °C) into ocv-capacity-celsius = <(-10) 0 10 25 40 50> and ocv-capacity-table-0..5. That is 56 points per table, under the 100-point limit.
2. Optionally add charge-term-current-microamp (downstream 146 mA charger, 250 mA QG).
3. Pick ATL or SCUD. Both IDs are 82 kOhm, so the ID resistor cannot choose. FCC at 25 °C on discharge: 3040 mAh ATL vs 2990 mAh SCUD.
4. Decide whether voltage-min-design stays 3.4 V; downstream cutoff is 3.35 V and empty 3.0 V.

**Effort:** Mechanical data translation into the river battery node. No driver change. Its value depends on the QG item; tables without the driver do nothing.

**Read-only check:**

```text
- Battery ID today: read the PMI632 ADC attribute whose name contains bat_id (channel@4b, already in pmi632.dtsi) and note the value for the record.
- On the PC, read the two downstream profiles (URLs in sources) and compare the pc-temp-v2-lut 25 °C columns of ATL vs SCUD.
- Stock Android logs could name the profile in use; this repo has only android-sensors.txt, so the profile on this unit is unknown.
```

**Test checklist:**

```text
1. With QG plus tables: rest the phone 1 h at room temperature, read voltage_ocv and capacity, and check them against the 25 °C table by hand.
2. Repeat at about 50%, and with a cold phone (about 10 °C) to confirm the temperature interpolation.
3. Compare ATL and SCUD tables on the same discharge log; pick the one with less drift.
4. Confirm a full charge reads 100% after charge termination.
```

**Upstream route:** The battery node lives in sdm632-motorola-river.dts: msm8953-mainline first (maintainers; no AI-assisted contributions), then mainline with the river board dts (Val Packett). Describe where the data is (downstream file, table, units, v2 = discharge) in a test report and let the dts owner add it.

**Sources:** - ATL profile: https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/arch/arm64/boot/dts/qcom/qg-batterydata-jg30-atl-3000mah.dtsi
- SCUD profile: https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/arch/arm64/boot/dts/qcom/qg-batterydata-jg30-scud-3000mah.dtsi
- River overlay (lines 243-268): https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/arch/arm64/boot/dts/qcom/sdm632-river-common-overlay.dtsi
- Downstream qg-battery-profile.c (lines 47-55, 397-414): https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/drivers/power/supply/qcom/qg-battery-profile.c
- Mainline battery.yaml: https://github.com/torvalds/linux/blob/master/Documentation/devicetree/bindings/power/supply/battery.yaml
- PR #239 battery commit: https://github.com/valpackett/linux/commit/bc569af6a6f3

### Suspend (s2idle) and battery-life measurement

Effort class: **config-only**

**Hardware:** SDM632 PSCI v1.0 firmware. Per-CPU idle state cpu-pc (arm,psci-suspend-param 0x40000003). Cluster domain states cluster-ret, cluster-gdhs and cluster-pc (0x41000033, 0x41000043, 0x41000053) on power-domain-cluster0 and power-domain-cluster1.

**Mainline status:** msm8953-mainline v7.1.3-r0 msm8953.dtsi:
- idle-states and cluster-idle-states, with a psci node carrying `force-psci-domains`.
- That property is out-of-tree: "psci: Allow forcing PSCI domains", Alejandro Tafalla, listed in issue #262 under commits to upstream.
- The repo's dmesg shows "psci: OSI mode supported." and "psci: [Firmware Bug]: failed to set PC mode: -1" (devices/river/logs/2026-12-09-nura-dmesg.txt lines 28-33).

Linux offers "deep" in /sys/power/mem_sleep only if firmware implements PSCI SYSTEM_SUSPEND, so s2idle only is expected.

The Nura wiki SoC page lists status_suspend = Y. Kernel config: SUSPEND=y, PM_SLEEP=y, CPU_IDLE=y, ARM_PSCI_CPUIDLE_DOMAIN=y, PM_WAKELOCKS=y.

Known issues on msm8953 phones:
- Issue #167 (xiaomi-vince, open since 2024): s2idle entry and resume misbehaviour that drains the battery.
- Wake on call and SMS: see the next item.
- Deep sleep and RPM stats: see the item after it.

**Missing for river:** No baseline exists: suspend has never been tried on river (docs/upstream/kernel.md line 72). Phone-specific unknowns:
- whether touch (Himax, not a panel follower, only answers while the panel is on) survives resume
- Wi-Fi (wcn36xx) reconnect
- modem registration after resume
- whether Phosh auto-suspends at all with no battery power_supply
- real standby drain, which needs either the QG driver or ADC vbat_sns readings over hours

**Effort:** Measurement and testing only; nothing to change for s2idle itself. Fixes for problems found would go to other items (wakeup, touch driver).

**Read-only check:**

```text
- `cat /sys/power/mem_sleep /sys/power/state`
- `grep . /sys/devices/system/cpu/cpu0/cpuidle/state*/name`
- After any suspend: `grep -r . /sys/devices/system/cpu/cpu*/cpuidle/state*/s2idle/` (usage and time inside s2idle)
- `sudo cat /sys/kernel/debug/pm_genpd/pm_genpd_summary` and `sudo cat /sys/kernel/debug/pm_genpd/power-domain-cluster0/idle_states` (cluster states actually used)
- `grep -H . /sys/power/suspend_stats/*`
- `sudo cat /sys/kernel/debug/wakeup_sources`
- `journalctl -b -g 'PM: suspend|PM: resume'`
- `sudo dmesg | grep -i psci`
- `gsettings get org.gnome.settings-daemon.plugins.power sleep-inactive-ac-type` and `... sleep-inactive-battery-type`
- `upower -d`
```

**Test checklist:**

```text
Use Wi-Fi SSH; USB networking may drop.
1. Note the ADC vbat_sns value, then `systemctl suspend` (a deliberate test, not read-only).
2. Wake with the power key (pm8941_pwrkey) and also try volume down (pm8941_resin).
3. After resume, check:
   - display on
   - touch responds; if not, the Himax bind workaround from fix 4
   - Wi-Fi reassociates
   - `mmcli -m any` is still registered
   - USB networking returns
4. Read the s2idle usage and time counters and the genpd cluster idle state usage.
5. Repeat 10 cycles and check suspend_stats fail = 0.
6. Overnight: screen off, suspended for 8 h. Compare vbat_sns (or, later, QG voltage_ocv and capacity) before and after; record the drop per hour.
7. Same 8 h without suspend (screen off only) for comparison.
```

**Upstream route:** Report results (yours, own words) to msm8953-mainline as an issue or in the MSM8953 Matrix room, and on the Nura wiki river page and the v26.12 test report. Real fixes, if any, go to mainline in the affected driver (with disclosure) or to msm8953-mainline via its maintainers.

**Sources:** - msm8953.dtsi v7.1.3-r0 (idle states lines 239-283, psci 544-604): https://github.com/msm8953-mainline/linux/blob/v7.1.3-r0/arch/arm64/boot/dts/qcom/msm8953.dtsi
- cpuidle-psci-domain.c (force-psci-domains): https://github.com/msm8953-mainline/linux/blob/v7.1.3-r0/drivers/cpuidle/cpuidle-psci-domain.c
- Issue #262: https://github.com/msm8953-mainline/linux/issues/262
- Issue #167: https://github.com/msm8953-mainline/linux/issues/167
- Nura wiki SoC page: https://wiki.nura.eco/index.php?title=Qualcomm_Snapdragon_450/625/626/632_(MSM8953)&action=raw
- Nura kernel config: https://gitlab.nura.eco/nura/pmaports/-/blob/v26.12/device/community/linux-postmarketos-qcom-msm8953/config-postmarketos-qcom-msm8953.aarch64
- Local dmesg: \<REPO>/devices/river/logs/2026-12-09-nura-dmesg.txt
- Touch caveat: \<REPO>/devices/river/fixes/README.md

### Wake from s2idle on incoming call or SMS (modem SMD/QRTR wakeup)

Effort class: **dts+existing-driver-change**

**Hardware:** Modem (MPSS remoteproc 4080000.remoteproc). QMI over IPCRTR on the SMD edge; SMD edge IRQ through the GIC.

**Mainline status:** In both msm8953-mainline v7.1.3-r0 and mainline master, drivers/rpmsg/qcom_smd.c requests the edge IRQ with IRQF_TRIGGER_RISING only. Neither qcom_smd.c nor net/qrtr/smd.c has any wakeup handling, so during s2idle the edge IRQ is suspended unless marked as a wakeup source.

PR #153 discussion (2024):
- Vladimir Lypak: "To wake on phone call/message there should be at least enable_irq_wake on some modem IRQ, otherwise kernel disables it in suspend."
- Bert Karwatzki (spasswolf) got FP3 waking on calls and SMS with an out-of-tree patch "qrtr: smd: Enable waking up for calls", which filters QRTR source ports (otherwise it wakes every few seconds), plus `echo enabled > .../remoteproc0:smd-edge.IPCRTR.-1.-1/power/wakeup`.
- He noted the port numbers may not be universal.

PR #153 was closed unmerged on 2026-02-25. No upstream series for this was found on patchwork.

**Missing for river:** Kernel support to keep a modem IRQ wake-enabled with sensible filtering. Until then the expectation, inferred from PR #153 and not tested on river, is that a suspended river misses calls and SMS until woken by the power key.

**Effort:** A change in existing drivers (rpmsg qcom_smd and/or net/qrtr). No dts change expected. The design question (which ports or services should wake) is the hard part.

**Read-only check:**

```text
- `find /sys/devices/platform/soc@0/4080000.remoteproc -path '*IPCRTR*' -name wakeup 2>/dev/null` (the file exists only if a driver declared wakeup)
- `grep -iE 'smd|apss|ipcc|smp2p' /proc/interrupts` (note counts before and after a suspend test)
- `sudo cat /sys/kernel/debug/wakeup_sources | head -40`
```

**Test checklist:**

```text
1. Over Wi-Fi SSH, suspend the phone and call it from another phone: does it ring or wake? Record yes or no.
2. Same with an SMS.
3. After waking with the power key, check whether the missed call or SMS appears (Chatty and calls) and how long ModemManager takes to show it.
4. Note the /proc/interrupts deltas for the SMD/smp2p IRQs across the suspend.
```

**Upstream route:** Mainline linux-arm-msm (rpmsg: Bjorn Andersson; qrtr: netdev) by a kernel developer. Point the msm8953 community at the PR #153 evidence with river results written by the user. Nura cannot fix this in packaging alone, except perhaps a udev rule writing power/wakeup if a driver exposes it (could not verify any does).

**Sources:** - PR #153: https://github.com/msm8953-mainline/linux/pull/153
- v7.1.3-r0 qcom_smd.c (lines 1421-1422): https://github.com/msm8953-mainline/linux/blob/v7.1.3-r0/drivers/rpmsg/qcom_smd.c
- Mainline qcom_smd.c: https://github.com/torvalds/linux/blob/master/drivers/rpmsg/qcom_smd.c
- Mainline net/qrtr/smd.c: https://github.com/torvalds/linux/blob/master/net/qrtr/smd.c

### SoC low-power states beyond s2idle (RPM sleep stats, MPM, vdd-min/XO shutdown)

Effort class: **unknown**

**Hardware:** RPM message RAM (rpm_msg_ram sram@60000 in msm8953.dtsi). Downstream nodes:
- qcom,rpm-stats@200000: reg <0x200000 0x1000>, <0x290014 0x4>, <0x29001c 0x4>
- qcom,rpm-master-stats@60150: reg <0x60150 0x5000>, masters APSS, MPSS, PRONTO, TZ, LPASS
- MPM wake-gic@601d4: compatible "qcom,mpm-gic-msm8953", vMPM 0x601d4, IPC 0xb011008, GIC SPI 171, 96 IRQs

**Mainline status:** msm8953.dtsi v7.1.3-r0 has no rpm-stats, master-stats or MPM node.

Nura config:
- CONFIG_QCOM_STATS=m, but no DT node to bind, so no /sys/kernel/debug/qcom_stats is expected.
- CONFIG_QCOM_RPM_MASTER_STATS not set.
- CONFIG_QCOM_MPM not set.

Mainline drivers exist:
- qcom_stats.c compatibles include qcom,rpm-stats and qcom,msm8916-rpm-stats.
- Mainline msm8916.dtsi uses `sram@290000 { compatible = "qcom,msm8916-rpm-stats"; reg = <0x00290000 0x10000>; }`.
- irq-qcom-mpm.c exists.

msm8953-mainline PR #153 (spasswolf, MPM for msm8953 plus pinctrl wake map) was closed unmerged on 2026-02-25. Vladimir Lypak: "MPM is responsible for deep sleep state which is hard to enter and will need a lot of changes." Issue #269 (APQ8053) shows someone reading RPM master stats on a custom build. Not verified how.

**Missing for river:** 1. Visibility: an RPM stats node (which compatible fits msm8953's offset-at-0x290014 layout needs checking) to see whether vdd-min or XO shutdown is ever reached during s2idle.
2. MPM and system-level sleep: a larger SoC-wide project, not river-specific.

**Effort:** The RPM stats part is likely dts-only (existing qcom_stats driver plus one node) and SoC-wide. MPM/vdd-min is open-ended; maintainers call it hard. Neither is river-specific.

**Read-only check:**

```text
- `ls /sys/kernel/debug/qcom_stats 2>&1` (root; expect missing)
- `lsmod | grep -E 'qcom_stats|rpm_master'`
- `zcat /proc/config.gz | grep -E 'QCOM_STATS|RPM_MASTER_STATS|QCOM_MPM'`
- `ls /sys/firmware/devicetree/base/soc@0/ | grep -iE 'stats|mpm|sram'`
```

**Test checklist:**

```text
Once a build has the stats node:
1. Read vmin and xosd counts before and after a 30 min s2idle. If the counts do not increase, the SoC never left the cluster-level states, which explains drain.
2. Repeat with Wi-Fi off and with the modem in airplane mode, to see which master blocks sleep (needs master stats).
```

**Upstream route:** SoC-wide, through the msm8953 maintainers (barni2000, Vladimir Lypak) and then mainline linux-arm-msm. The user's contribution would be river drain measurements as a test report. Not a river dts task.

**Sources:** - Downstream msm8953-pm.dtsi (lines 270-282): https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/arch/arm64/boot/dts/qcom/msm8953-pm.dtsi
- Downstream msm8953.dtsi (lines 244-251): https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/arch/arm64/boot/dts/qcom/msm8953.dtsi
- Mainline qcom_stats.c (lines 399-406): https://github.com/torvalds/linux/blob/master/drivers/soc/qcom/qcom_stats.c
- Mainline msm8916.dtsi (lines 534-537): https://github.com/torvalds/linux/blob/master/arch/arm64/boot/dts/qcom/msm8916.dtsi
- PR #153: https://github.com/msm8953-mainline/linux/pull/153
- Issue #269: https://github.com/msm8953-mainline/linux/issues/269
- Nura kernel config: https://gitlab.nura.eco/nura/pmaports/-/blob/v26.12/device/community/linux-postmarketos-qcom-msm8953/config-postmarketos-qcom-msm8953.aarch64

### Boot warning "pclk0_clk_src: rcg didn't update its configuration"

Effort class: **dts+existing-driver-change**

**Hardware:** GCC pclk0_clk_src (cmd_rcgr 0x4d000, clk_pixel_ops, parent DSI0 PHY PLL) in drivers/clk/qcom/gcc-msm8953.c. River panel driver panel-motorola-river-624-boe.c (driver name "panel-boe-624-v0", compatible "motorola,river-624-boe", ctx->panel.prepare_prev_first = true). The river dts simple-framebuffer@90001000 lists `<&gcc GCC_MDSS_PCLK0_CLK>`.

**Mainline status:** The message is a WARN in update_config() in clk-rcg2.c: the RCG did not latch a new configuration in time. In v7.1.3-r0 and in mainline, pclk0_clk_src has `.flags = CLK_SET_RATE_PARENT` only.

Precedent: sdm660-mainline PR #229 (Fabricio Akio, closed 2026-10-06, cherry-picked into qcom-sdm660-7.2.y) set CLK_OPS_PARENT_ENABLE on pclk0_clk_src and pclk1_clk_src in mmcc-sdm660.c:
- Cause: the RCGs are still running from the bootloader at the first modeset, and the new parent (DSI PLL) is not enabled when the rate is set.
- "The display works without any of them."
- It only triggers with a framebuffer node that lists the MDSS pixel clock.
- Side effect: some boots log "DSI PLL lock failed".

The same flag fixes are upstream for dispcc-sm8750 and sm7150 pixel/byte clocks. In v7.1.3-r0, ocean, potter and mido also list GCC_MDSS_PCLK0_CLK in their simple-framebuffer, so the warning is likely family-wide, not specific to the river panel (not verified on those phones).

**Missing for river:** Nothing functional; the display works. Optional cosmetic fix: CLK_OPS_PARENT_ENABLE on pclk0_clk_src (and pclk1_clk_src) in gcc-msm8953.c, tested for the "DSI PLL lock failed" side effect. The WARN also marks the kernel tainted (W), which muddies bug reports.

**Effort:** Driver-only flag change in gcc-msm8953.c, no dts; one or two lines. Needs testing across several msm8953 boards because the clock is SoC-wide.

**Read-only check:**

```text
- `sudo dmesg | grep -B2 -A30 "rcg didn't update"` (save the call trace: which caller, e.g. clk_pixel_set_rate or the DSI link clock setup)
- `cat /proc/sys/kernel/tainted`
- `sudo grep -E 'pclk0|byte0|dsi0' /sys/kernel/debug/clk/clk_summary`
- `sudo dmesg | grep -i 'pll'`
```

**Test checklist:**

```text
1. Cold boot 5 times: does the WARN appear every boot, and only once (first modeset)?
2. Blank and unblank the screen in Phosh 10 times: no new warnings, panel and touch OK.
3. After suspend/resume: no new warnings.
4. If a test kernel with the flag exists: the WARN is gone, there is no "DSI PLL lock failed", and the display comes up on 10 boots.
```

**Upstream route:** SoC-wide clock driver, so msm8953-mainline maintainers first, then mainline clk (Bjorn Andersson). Raise it as an observation with the trace and the PR #229 precedent in the MSM8953 Matrix room or an issue, written by the user. Someone without AI assistance can author the patch for msm8953-mainline; a mainline submission would need disclosure.

**Sources:** - sdm660 PR #229: https://github.com/sdm660-mainline/linux/pull/229
- v7.1.3-r0 gcc-msm8953.c (lines 1334-1346): https://github.com/msm8953-mainline/linux/blob/v7.1.3-r0/drivers/clk/qcom/gcc-msm8953.c
- v7.1.3-r0 river panel driver: https://github.com/msm8953-mainline/linux/blob/v7.1.3-r0/drivers/gpu/drm/panel/msm8953-generated/panel-motorola-river-624-boe.c
- v7.1.3-r0 river dts: https://github.com/msm8953-mainline/linux/blob/v7.1.3-r0/arch/arm64/boot/dts/qcom/sdm632-motorola-river.dts
- Mainline gcc-msm8953.c: https://github.com/torvalds/linux/blob/master/drivers/clk/qcom/gcc-msm8953.c
- Linaro report of the same WARN on sdm845: https://regressions.linaro.org/lkft/linux-stable-rc-linux-5.15.y/v5.15.177-25-gcd260dae49a3/log-parser-test/exception-disp_cc_mdss_pclk0_clk_src-rcg-didnt-update-its-configuration
- PR #239 maintainer note on panel drivers: https://github.com/msm8953-mainline/linux/pull/239

### CPU frequency scaling (CPR4, APCS clocks)

Effort class: **config-only**

**Hardware:** Kryo 250, two clusters of four. APCS clock controller (apcs-msm8953). CPR4 power controller at b018000 (qcom-cpr4pd, genpds cpr_pd_pwr and cpr_pd_perf). Speed-bin fuse cpu_speed_bin.

**Mainline status:** Works on river in the msm8953 tree. The repo dmesg shows "qcom-cpr4pd b018000.power-controller: speed_bin=6 fusing_revision=2" and OPPs 614.4 to 1804.8 MHz on both clusters. sdm632.dtsi sets the big cores to cpu_perf_opp with power-domains <&cpu_pdN>, <&cpr 1>.

All of this is out of tree: mainline master has no drivers/pmdomain/qcom/cpr4pd.c and no drivers/clk/qcom/apcs-msm8953.c, and qcom-cpufreq-nvmem.c has no msm8953 entry. Issue #262 notes the interconnect patches wait for cpufreq to go upstream first.

Nura config: CPUFREQ_DT=y, ARM_QCOM_CPUFREQ_NVMEM=y, QCOM_CPR4PD=y, default governor schedutil.

Issue #269 (APQ8053, open): the ADSP audio stalls; the reporter tied it to the lowest CPU OPP, whose bus vote is 100.8 MHz, but says the stalls continued with the minimum frequency raised to 844.8 MHz. It is relevant once river has audio.

**Missing for river:** Nothing; it works as measured (614 to 1804 MHz). Keep issue #269 in mind when audio arrives on river. The boot message "CPU0: Running at unlisted initial frequency: 748800 kHz" is cosmetic.

**Effort:** Nothing to do for river. Upstreaming CPR4 and apcs-msm8953 is SoC-wide maintainer work.

**Read-only check:**

```text
- `grep . /sys/devices/system/cpu/cpufreq/policy*/{scaling_available_frequencies,scaling_cur_freq,scaling_governor,cpuinfo_max_freq}`
- `cat /sys/devices/system/cpu/cpufreq/policy0/stats/time_in_state /sys/devices/system/cpu/cpufreq/policy4/stats/time_in_state`
- `sudo dmesg | grep -iE 'cpr|cpufreq'`
```

**Test checklist:**

```text
1. Under load (8 busy loops) both policies reach 1804800; at idle they drop to 614400 and 633600.
2. time_in_state increases at all OPPs over a day.
3. No CPR errors in dmesg after suspend/resume.
```

**Upstream route:** msm8953 maintainers (barni2000, Vladimir Lypak) to mainline linux-arm-msm / linux-pm. No river-specific contribution needed; the user can include cpufreq results in test reports.

**Sources:** - v7.1.3-r0 sdm632.dtsi: https://github.com/msm8953-mainline/linux/blob/v7.1.3-r0/arch/arm64/boot/dts/qcom/sdm632.dtsi
- v7.1.3-r0 msm8953.dtsi (cpu_opp from line 298): https://github.com/msm8953-mainline/linux/blob/v7.1.3-r0/arch/arm64/boot/dts/qcom/msm8953.dtsi
- Mainline qcom-cpufreq-nvmem.c: https://github.com/torvalds/linux/blob/master/drivers/cpufreq/qcom-cpufreq-nvmem.c
- Issue #262: https://github.com/msm8953-mainline/linux/issues/262
- Issue #269: https://github.com/msm8953-mainline/linux/issues/269
- Local dmesg (lines 254-326): \<REPO>/devices/river/logs/2026-12-09-nura-dmesg.txt

### Thermal zones (SoC tsens and board thermistors)

Effort class: **dts-only**

**Hardware:** tsens0 thermal-sensor@4a9000 ("qcom,msm8953-tsens", "qcom,tsens-v2"); PMIC temp alarms pm8953_temp and pmi632_temp ("qcom,spmi-temp-alarm").

Downstream river board thermistors:
- msm_therm on pm8953 VADC channel 0x13 via MPP4
- chg_therm on pm8953 VADC 0x11 via MPP2
- quiet_therm on pmi632_adc_tm channel 0x53
- battery temperature via QG

**Mainline status:** v7.1.3-r0:
- msm8953.dtsi has thermal-zones cpu0-7, gpu-thermal and others. sdm632.dtsi deletes cpu1/2/3-thermal and makes cpu0-thermal (tsens 13) cool all four little cores; cpu4-7 use tsens 5-8.
- CPU trips: passive 80 °C, critical 100 °C. gpu-thermal: tsens 15, passive 70 °C. CPUs and GPU have #cooling-cells.
- pm8953_vadc has only die temperature and reference channels; pm8953_mpps is disabled; pmi632_adc_tm is disabled.

Nura config: QCOM_TSENS=y, CPU_THERMAL=y, DEVFREQ_THERMAL=y, QCOM_SPMI_TEMP_ALARM=m, QCOM_SPMI_ADC_TM5=m, governors step_wise, power_allocator, bang_bang and user_space.

The Nura wiki SoC page lists status_thermal = Y.

**Missing for river:** Nothing needed for safety of the SoC. Optional:
- board skin and charger thermistors (msm_therm, chg_therm, quiet_therm) as dts: pm8953 MPP analog inputs, VADC channels, and a thermal-sensor provider such as pmi632 adc-tm or generic-adc-thermal; this needs checking
- battery temperature, which comes with QG

**Effort:** Optional dts work for board thermistors. Low priority compared with battery and charger.

**Read-only check:**

```text
- `for z in /sys/class/thermal/thermal_zone*; do echo "$z $(cat $z/type) $(cat $z/temp) $(cat $z/policy)"; done`
- `for c in /sys/class/thermal/cooling_device*; do echo "$c $(cat $c/type) $(cat $c/cur_state)/$(cat $c/max_state)"; done`
- `sudo dmesg | grep -iE 'tsens|thermal|temp-alarm'`
```

**Test checklist:**

```text
1. Idle temperatures plausible (25 to 45 °C).
2. Under an 8-thread CPU load plus GPU load for 10 min, watch the cpu zones. If 80 °C is reached, scaling_cur_freq should drop (cooling state rises) and come back after the load stops.
3. No critical shutdown.
4. Compare the case feel with the readings (no board skin sensor today).
```

**Upstream route:** Board thermistor nodes would go in the river dts through msm8953-mainline maintainers (no AI-assisted contributions); battery temperature comes with the QG series. Report thermal behaviour in test reports.

**Sources:** - v7.1.3-r0 msm8953.dtsi (thermal-zones from line 3215): https://github.com/msm8953-mainline/linux/blob/v7.1.3-r0/arch/arm64/boot/dts/qcom/msm8953.dtsi
- v7.1.3-r0 sdm632.dtsi: https://github.com/msm8953-mainline/linux/blob/v7.1.3-r0/arch/arm64/boot/dts/qcom/sdm632.dtsi
- v7.1.3-r0 pm8953.dtsi: https://github.com/msm8953-mainline/linux/blob/v7.1.3-r0/arch/arm64/boot/dts/qcom/pm8953.dtsi
- Downstream river overlay (lines 375-470): https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/arch/arm64/boot/dts/qcom/sdm632-river-common-overlay.dtsi
- Nura wiki SoC page: https://wiki.nura.eco/index.php?title=Qualcomm_Snapdragon_450/625/626/632_(MSM8953)&action=raw

### GPU frequency scaling (Adreno 506 devfreq)

Effort class: **config-only**

**Hardware:** Adreno 506 at 1c00000.gpu. gpu_opp_table in msm8953.dtsi: 19.2, 133.3, 216, 320, 400, 510, 560 and 650 MHz; sdm632.dtsi adds opp-725000000 (required-opps rpmpd_opp_turbo). Zap shader qcom/msm8953/motorola/river/a506_zap.mdt.

**Mainline status:** Works in the msm8953 tree; the GPU runs with firmware. Nura config: PM_DEVFREQ=y, DEVFREQ_THERMAL=y; gpu-thermal uses the GPU as cooling device. The repo dmesg shows the a530_pm4/pfp firmware loaded at about 18 s after a first failure in the initramfs (harmless retry). Boot also logs "supply vdd/vddcx not found, using dummy regulator" for adreno.

**Missing for river:** Nothing known.

**Effort:** Verification only.

**Read-only check:**

```text
- `ls /sys/class/devfreq/`
- `cat /sys/class/devfreq/1c00000.gpu/{governor,available_frequencies,cur_freq,min_freq,max_freq}`
- `cat /sys/class/devfreq/1c00000.gpu/trans_stat`
```

**Test checklist:**

```text
1. Idle: cur_freq at the lowest OPP.
2. Run a GL load (Phosh animations, a browser WebGL page): cur_freq rises to 650 or 725 MHz; trans_stat counts increase.
3. After the load, it drops back.
4. GPU zone temperature stays under the 70 °C passive trip or throttles cleanly.
```

**Upstream route:** None needed for river.

**Sources:** - v7.1.3-r0 msm8953.dtsi (gpu node around lines 1940-2030): https://github.com/msm8953-mainline/linux/blob/v7.1.3-r0/arch/arm64/boot/dts/qcom/msm8953.dtsi
- v7.1.3-r0 sdm632.dtsi: https://github.com/msm8953-mainline/linux/blob/v7.1.3-r0/arch/arm64/boot/dts/qcom/sdm632.dtsi
- Local dmesg (lines 352-374, 555-556): \<REPO>/devices/river/logs/2026-12-09-nura-dmesg.txt

### USB-C OTG / host mode and VBUS

Effort class: **config-only**

**Hardware:** PMI632 `pmi632_typec: typec@1500` ("qcom,pmi632-typec", 8 interrupts) and `pmi632_vbus: usb-vbus-regulator@1100` ("qcom,pmi632-vbus-reg", "qcom,pm8150b-vbus-reg"). DWC3 at usb@7000000 with role switch through the usb-c-connector port endpoint to usb_dwc3_hs.

**Mainline status:** River dts v7.1.3-r0:
- `&pmi632_typec` is okay, with usb-c-connector: power-role = "dual", data-role = "dual", self-powered, typec-power-opmode = "default", pd-disable.
- `&pmi632_vbus` is okay with regulator-min-microamp = <500000> and regulator-max-microamp = <1000000>.
- The msm8953 tree's pmi632.dtsi puts `vdd-vbus-supply = <&pmi632_vbus>` on the typec node. Mainline moved it to `vbus-supply` in the connector (commit 3643ea101fd7, 2026-05-19, as in mainline sdm632-fairphone-fp3.dts).

Nura config: TYPEC=y, TYPEC_QCOM_PMIC=m, TYPEC_TCPM=y, REGULATOR_QCOM_USB_VBUS=y, USB_ROLE_SWITCH=y, USB_DWC3_DUAL_ROLE=y.

The Nura wiki river infobox says status_otg = Y; who tested it and on which kernel is not stated. The repo dmesg shows the expected fw_devlink cycle notes between the typec connector and usb@7000000. FP3 mainline enabled the same block in 2024 (commit 90053b1574f8, "enables USB role switching").

**Missing for river:** Probably nothing; needs a test on this unit. For a future mainline river dts, follow the connector vbus-supply convention.

**Effort:** Test only. No code or dts change expected in the msm8953 tree.

**Read-only check:**

```text
- `ls /sys/class/typec/`
- `grep -H . /sys/class/typec/port0/{data_role,power_role,port_type,power_operation_mode} 2>/dev/null`
- `cat /sys/class/usb_role/*/role`
- `for r in /sys/class/regulator/regulator.*; do echo "$r $(cat $r/name) $(cat $r/state 2>/dev/null)"; done | grep -i vbus`
- `lsmod | grep -E 'qcom_pmic_typec|tcpm'`
- `sudo dmesg | grep -iE 'typec|dwc3|xhci|vbus'`
```

**Test checklist:**

```text
Do it from Wi-Fi SSH, because USB networking (the usual SSH path) disappears in host mode, and with the battery reasonably charged.
1. Plug a USB-C OTG adapter with a USB flash drive. Expect: power_role [source], data_role [host], usb_role host, vbus regulator enabled; dmesg shows xhci-hcd and a new sd device; `lsusb` lists it.
2. Read a file from the drive.
3. Plug a USB keyboard: keys work in Phosh.
4. Unplug: roles return to sink/device; reconnect to the PC and USB networking (172.16.42.1) comes back.
5. Repeat plug and unplug 5 times.
6. A higher-draw device (hub or HDD) at the 1 A VBUS limit: note behaviour, and stop if VBUS faults repeat.
7. Record results for the wiki and the test report.
```

**Upstream route:** Nothing to submit for msm8953-mainline. Record results on the Nura wiki river page and in the v26.12 test report, in the user's own words. For mainline later, the river dts would use the connector vbus-supply form.

**Sources:** - v7.1.3-r0 river dts: https://github.com/msm8953-mainline/linux/blob/v7.1.3-r0/arch/arm64/boot/dts/qcom/sdm632-motorola-river.dts
- v7.1.3-r0 pmi632.dtsi (lines 47-75): https://github.com/msm8953-mainline/linux/blob/v7.1.3-r0/arch/arm64/boot/dts/qcom/pmi632.dtsi
- Mainline FP3 dts: https://github.com/torvalds/linux/blob/master/arch/arm64/boot/dts/qcom/sdm632-fairphone-fp3.dts
- Mainline vbus-supply move: https://github.com/torvalds/linux/commit/3643ea101fd7
- Mainline FP3 USB-C commit: https://github.com/torvalds/linux/commit/90053b1574f8
- Nura wiki river page: https://wiki.nura.eco/index.php?title=Motorola_Moto_G7_(motorola-river)&action=raw
- Nura kernel config: https://gitlab.nura.eco/nura/pmaports/-/blob/v26.12/device/community/linux-postmarketos-qcom-msm8953/config-postmarketos-qcom-msm8953.aarch64

### Kernel package upgrades and the locally built touch module

Effort class: **config-only**

**Hardware:** Kernel linux-postmarketos-qcom-msm8953 7.1.3-r2 (source tag v7.1.3-r0, release string 7.1.3-msm8953). Out-of-tree /lib/modules/7.1.3-msm8953/updates/himax_hx83112b.ko (patched for HX83112A).

**Mainline status:** Nura v26.12 and pmaports main both ship pkgver 7.1.3, pkgrel 2. msm8953-mainline's newest branch is 7.1.3/main (no 7.2 yet), so no kernel version bump is pending as of 2026-12-10.

Kernel APKBUILD:
- builds with LLVM and pahole
- installs dtbs to /boot/dtbs
- deletes /usr/lib/modules/*/build and source
- has no -dev subpackage

Config: MODVERSIONS off, MODULE_SIG=y but not forced (the unsigned module loads and taints the kernel), DEBUG_INFO_BTF=y (pahole needed), IKCONFIG_PROC=y, in-tree TOUCHSCREEN_HIMAX_HX83112B=m.

Alpine's akms rebuilds out-of-tree modules through kernel-hooks, but its build runs `make -C $kernel_srcdir M=...`, so it needs a prepared kernel tree. The msm8953 kernel package provides none; untested whether akms could be pointed at the hand-prepared tree from the touch guide.

A pkgrel-only rebuild keeps the release string, so the old module would still load (vermagic match, no MODVERSIONS check) against a possibly changed config. Rebuild after any kernel package change, not only version bumps.

**Missing for river:** A routine:
1. Check what an upgrade would change before running it.
2. Hold the kernel until a module rebuild is possible.
3. Run `scripts/river-apply-fixes.sh --check` after every upgrade and reboot.

The lasting fix is in-tree HX83112A support plus the river dts node, so no local module is needed. That route is in docs/upstream/kernel.md and is outside this area.

**Effort:** Process and local tooling only; nothing to submit.

**Read-only check:**

```text
- `uname -r`
- `apk policy linux-postmarketos-qcom-msm8953 lk2nd-msm8953 device-qcom-msm8953 firmware-qcom-msm8953 soc-qcom-msm8953`
- `apk version -l '<'` (uses the cached index; refreshing it with `apk update` writes only the cache)
- `cat /etc/apk/world`
- `ls /lib/modules/`
- `modinfo -F vermagic /lib/modules/$(uname -r)/updates/himax_hx83112b.ko`
- `cat /proc/sys/kernel/tainted`
- From the PC: `scripts/river-apply-fixes.sh --check`
```

**Test checklist:**

```text
Before any `apk upgrade`:
1. Run the simulated upgrade (`apk upgrade --simulate`) and note whether the kernel, firmware, udev, systemd or deviceinfo packages are in it.
2. If the kernel changes, plan a module rebuild and keep the old .ko and dtb.

After the upgrade and reboot:
3. `uname -r`; river-apply-fixes.sh --check shows all four fixes present.
4. Touch works.
5. Wi-Fi, modem and data still work.
6. The rmtfs drop-in and tqftpserv files are still in place.
7. Record the kernel version for the Phase 4 "three kernel upgrades" requirement.
```

**Upstream route:** None for this item. Nura's kernel follows msm8953-mainline tags; ending the local module needs the in-tree driver change. Per policy that is mainline with disclosure, not msm8953-mainline or Nura.

**Sources:** - Nura v26.12 kernel APKBUILD: https://gitlab.nura.eco/nura/pmaports/-/blob/v26.12/device/community/linux-postmarketos-qcom-msm8953/APKBUILD
- Nura main kernel APKBUILD: https://gitlab.nura.eco/nura/pmaports/-/blob/main/device/community/linux-postmarketos-qcom-msm8953/APKBUILD
- Nura kernel config: https://gitlab.nura.eco/nura/pmaports/-/blob/v26.12/device/community/linux-postmarketos-qcom-msm8953/config-postmarketos-qcom-msm8953.aarch64
- msm8953-mainline repo: https://github.com/msm8953-mainline/linux
- akms man page: https://github.com/jirutka/akms/blob/master/akms.8.adoc
- akms build script: https://github.com/jirutka/akms/blob/master/akms-build
- Touch guide: \<REPO>/docs/guides/building-the-touch-module.md
- Fix script: \<REPO>/scripts/river-apply-fixes.sh

### Patched river dtb reverted by boot-deploy on non-kernel upgrades

Effort class: **config-only**

**Hardware:** Boot partition (ext2, deviceinfo_boot_filesystem). lk2nd reads /boot/extlinux/extlinux.conf; the patched /boot/sdm632-motorola-river.dtb is what lk2nd loads.

**Mainline status:** device-qcom-msm8953 deviceinfo sets deviceinfo_generate_extlinux_config="true" and deviceinfo_dtb="qcom/apq8053-* qcom/msm8953-* qcom/sdm450-* qcom/sdm632-*".

boot-deploy:
- append_or_copy_dtb() copies every matching /boot/dtbs*/qcom/sdm632-*.dtb flat into /boot on every run.
- find_dtb() searches /boot/dtbs* first.
- create_extlinux_config() rewrites extlinux.conf with `fdtdir /` and no overlay lines.

postmarketos-mkinitfs runs boot-deploy at the end of every run (cmd/mkinitfs/main.go). Its apk trigger fires on /lib/firmware/*, /usr/lib/systemd/boot, /usr/lib/udev, /usr/libexec/pmos-tests-initramfs, /usr/share/deviceinfo, /usr/share/kernel/*, /usr/share/mkinitfs-triggers, /usr/share/mkinitfs/* and /usr/share/plymouth.

So a firmware, udev/systemd or deviceinfo package upgrade, not only a kernel upgrade, can replace the patched /boot/sdm632-motorola-river.dtb with the stock copy from /boot/dtbs/qcom/. The touch guide (line 123) and fix 4 only mention kernel upgrades. lk2nd itself supports `fdtoverlays` / `devicetree-overlay` in extlinux.conf (lk2nd/boot/extlinux.c line 56), but boot-deploy overwrites extlinux.conf.

**Missing for river:** Awareness and a check. Options for the user to decide; these are writes, not done here:
- also install the patched dtb at /boot/dtbs/qcom/sdm632-motorola-river.dtb, so mkinitfs re-copies the patched one until the kernel package reinstalls /boot/dtbs
- or always run the fixes check after any upgrade

Whether Nura would accept a supported overlay hook in boot-deploy was not verified.

**Effort:** Local procedure; possibly a small change in the fix script and guides in this repo.

**Read-only check:**

```text
- `sha256sum /boot/sdm632-motorola-river.dtb /boot/sdm632-motorola-river.dtb.orig /boot/dtbs/qcom/sdm632-motorola-river.dtb`
- `cat /boot/extlinux/extlinux.conf`
- `ls -la --time-style=full-iso /boot/*.dtb | head`
- `journalctl -b -1 -g 'boot-deploy|mkinitfs'` (if logged)
- From the PC: `scripts/river-apply-fixes.sh --check`
```

**Test checklist:**

```text
1. Record the three hashes now.
2. After the next `apk upgrade` that touches firmware, udev or systemd: re-hash and see whether /boot/sdm632-motorola-river.dtb changed back to the .orig hash.
3. If it did: touch is dead after the reboot; re-apply fix 4, and update the guide to say any mkinitfs trigger, not only kernel upgrades.
4. Confirm lk2nd still boots with `fdtdir /`.
```

**Upstream route:** None required. A possible Nura feature request (user-written) would be supported local dtb overlays through boot-deploy, given that lk2nd already parses fdtoverlays.

**Sources:** - device-qcom-msm8953 deviceinfo: https://gitlab.nura.eco/nura/pmaports/-/blob/v26.12/device/community/device-qcom-msm8953/deviceinfo
- boot-deploy-functions.sh (lines 380-421, 1144-1178, 1377-1411): https://gitlab.nura.eco/nura/boot-deploy/-/blob/main/boot-deploy-functions.sh
- mkinitfs trigger list (lines 16-26): https://gitlab.nura.eco/nura/pmaports/-/blob/v26.12/main/postmarketos-mkinitfs/APKBUILD
- mkinitfs main.go (lines 192-207): https://gitlab.nura.eco/nura/postmarketos-mkinitfs/-/blob/main/cmd/mkinitfs/main.go
- lk2nd extlinux.c: https://github.com/msm8916-mainline/lk2nd/blob/main/lk2nd/boot/extlinux.c
- Fix 4: \<REPO>/devices/river/fixes/README.md
- Touch guide: \<REPO>/docs/guides/building-the-touch-module.md

### lk2nd updates and A/B slot state

Effort class: **config-only**

**Hardware:** lk2nd at the first 512 KiB of boot_a (virtual partition `lk2nd`, 0x80000). Motorola A/B: slot a is active; boot_b and dtbo_b are still stock Android.

**Mainline status:** Nura's lk2nd is main/lk2nd 23.1-r0 on both v26.12 and main; upstream's latest release is 23.1 (2026-07-14). The lk2nd-msm8953 subpackage only installs build-lk2nd-msm8953/lk2nd.img to /boot/lk2nd.img inside the rootfs. The APKBUILD has no trigger or install script, so an lk2nd package upgrade never reaches boot_a by itself.

The lk2nd README: "`fastboot flash lk2nd lk2nd.img` can be used to update lk2nd directly from its fastboot interface"; `fastboot flash boot` from lk2nd writes with a 512 KiB offset.

lk2nd 23.1 already has the river panel support (PR #654). The wiki notice saying a self-built lk2nd is needed is stale.

qbootctl (a device-qcom-msm8953 dependency) can report slot state with -c, -b SLOT and -n SLOT. Alpine ships qbootctl-openrc and qbootctl-systemd subpackages. Not verified: whether Nura marks slot a successful every boot, and how Motorola's bootloader treats the retry count when booting lk2nd.

**Missing for river:** Nothing urgent. Future: a BOE touch mapping in lk2nd (in the repo's lk2nd notes) needs a release, then a pmaports bump, then a manual `fastboot flash lk2nd`. Verify slot a is marked bootable and successful so the phone never falls back to slot b's stock boot image.

**Effort:** Checks and a documented manual procedure only.

**Read-only check:**

```text
- `apk info -v lk2nd-msm8953`
- `ls -l /boot/lk2nd.img; sha256sum /boot/lk2nd.img`
- `sudo cmp -n "$(stat -c%s /boot/lk2nd.img)" /boot/lk2nd.img /dev/disk/by-partlabel/boot_a && echo installed-lk2nd-matches-package` (reads only)
- `qbootctl -c; qbootctl -b a; qbootctl -n a`
- `systemctl list-unit-files | grep -i qboot`
```

**Test checklist:**

```text
When an lk2nd update is due:
1. Back up the first 512 KiB of boot_a (already in backups/river).
2. From lk2nd's fastboot: `fastboot flash lk2nd <new lk2nd.img>`.
3. Reboot and check that lk2nd still reports `lk2nd:device river` and the BOE panel.
4. Display and touch work; Nura boots.
5. Volume Down still enters lk2nd fastboot.

For the slots, after 5 consecutive reboots: `qbootctl -c` still prints a and `-n a` reports successful.
```

**Upstream route:** None for river now. lk2nd changes go to msm8916-mainline/lk2nd (GitHub PRs; one disclosed AI-assisted PR was merged, per the repo's lk2nd notes). Packaging bumps go to Nura pmaports by maintainers.

**Sources:** - Nura lk2nd APKBUILD: https://gitlab.nura.eco/nura/pmaports/-/blob/v26.12/main/lk2nd/APKBUILD
- lk2nd releases: https://github.com/msm8916-mainline/lk2nd/releases
- lk2nd README: https://github.com/msm8916-mainline/lk2nd/blob/main/README.md
- device-qcom-msm8953 APKBUILD: https://gitlab.nura.eco/nura/pmaports/-/blob/v26.12/device/community/device-qcom-msm8953/APKBUILD
- qbootctl: https://github.com/linux-msm/qbootctl
- Alpine qbootctl APKBUILD: https://gitlab.alpinelinux.org/alpine/aports/-/blob/master/community/qbootctl/APKBUILD
- Nura wiki river page: https://wiki.nura.eco/index.php?title=Motorola_Moto_G7_(motorola-river)&action=raw
- Local: \<REPO>/devices/river/device.md
- Local: \<REPO>/docs/upstream/lk2nd.md

### Open questions

- Will Val Packett post QGauge v2, and will msm8953-mainline carry QGauge and SMB5 plus a PMI632 entry in a 7.1.x or 7.2 tag that Nura packages? Nothing was found as of 2026-12-10.
- Was Robin Snyders' SMB5 v4 (2026-08-20) applied to the power-supply tree? Patchwork says handled-elsewhere, mainline 7.4-rc6 lacks it, and git.kernel.org linux-next could not be read (bot wall).
- Which JG30 profile (ATL or SCUD) matches this unit's battery? Both have qcom,batt-id-kohm = <82>; downstream also lists df-serialnum SB18C34004.
- Does PMI632 charge river's battery with hardware defaults while no charger driver is loaded, and at what current? FP3 reports yes (issue #117); river is not measured.
- Does the Himax touch (not a panel follower) survive s2idle resume and screen blank/unblank, or does it need the manual bind from fix 4?
- Does Phosh/gsd-power auto-suspend at all on river when there is no battery power_supply (sleep-inactive-ac-type vs battery-type)?
- Does s2idle ever reach RPM vdd-min or XO shutdown on msm8953? This needs an RPM stats node; which qcom_stats compatible fits msm8953's 0x200000 + offset-at-0x290014 layout is not verified.
- Does an incoming call or SMS wake river from s2idle? Expected no, per PR #153 and the lack of wake-enabled SMD IRQs; not tested on river.
- The Nura wiki says status_otg = Y for river: tested by whom, on which kernel? Not stated on the page.
- Does Nura's qbootctl systemd unit mark slot a successful on every boot, and what does Motorola's bootloader do with the retry count when lk2nd is in boot_a?
- Does the pclk0 WARN also appear on ocean, potter and mido? They list GCC_MDSS_PCLK0_CLK in simple-framebuffer in v7.1.3-r0; not verified on those phones.
- Out of area but related to PMI632: river's haptics. PMI632 has vibrator@5700 (qcom,pmi632-vib), but downstream river uses an Awinic aw869x_haptic@5B and PR #239 says AW8691; which one is wired on this unit?

### Cross-check (takes precedence)

19 claims confirmed, 2 refuted or unverifiable.

- **refuted** (Charger (PMI632 SMB5 / SCHG)): The PMI632 delta for qcom_smbx is small and already written in PR #239 (pmi632_match_data). It only waits on SMB5 v4 landing.
  **Correction:** Do not test PR #239's charger code on river. In PR #239's qcom_smbx.c, the only float-voltage write (lines 1133-1134) uses the SMB2 encoding for every generation: sel = (voltage_max_design_uv - 3487500)/7500 + 1 = 122 for 4.4 V. PMI632 encodes float voltage as 3.6 V + 10 mV per step (downstream qpnp-smb5.c smb5_pmi632_params: min_u 3600000, max_u 4800000, step_u 10000, register CHGR_BASE 0x1000 + 0x70). Selector 122 therefore asks for about 4.82 V on a 4.4 V cell. PR #242 independently read back 0x50 for 4.400 V on PMI632, which confirms the encoding.

SMB5 itself is also not settled:
- v4 has review comments from David Heidelberg (2026-09/10).
- Robin announced v5 with a second reg entry in the binding (0x1000 plus 0x1100 on SMB5), and OTG is being moved out of smbx into qcom_usb_vbus-regulator.
- So PR #239's single-reg charger@1000 node and its match data will have to be redone against v5 fields (fv_min_uv, fv_step_uv, fcc_step_ua, icl_step_ua).

Sources:
- https://github.com/valpackett/linux/blob/b4f0fceaa9c92aa6d943ff7dc493b9bc617ef1f6/drivers/power/supply/qcom_smbx.c
- https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/drivers/power/supply/qcom/qpnp-smb5.c (lines 34-48)
- https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/drivers/power/supply/qcom/smb5-reg.h (line 88)
- https://github.com/msm8953-mainline/linux/pull/242
- https://patchwork.kernel.org/project/linux-arm-msm/patch/20260820-submit-qcom-smbx-send-v1-v4-2-818dabb2771e@snyders.xyz/

- **refuted** (SoC low-power states (RPM stats, MPM)): Effort unknown: which qcom_stats compatible fits msm8953's 0x200000 plus offset-at-0x290014 layout needs checking.
  **Correction:** This can be resolved from source:
- Mainline qcom_stats.c 'qcom,rpm-stats' uses rpm_data with dynamic_offset = true and reads the stats offset at reg + RPM_DYNAMIC_ADDR (0x14). That is exactly downstream msm8953's offset_addr <0x290014>.
- Mainline sdm630.dtsi already has 'sram@290000 { compatible = "qcom,rpm-stats"; reg = <0x00290000 0x10000>; }', and msm8996, sm6115 and sm6125 use the same compatible.
- So the likely fix is one SoC-dtsi node (dts-only, SoC-wide), with CONFIG_QCOM_STATS=m already set in Nura. It is not yet verified on msm8953 hardware.
- Master stats need CONFIG_QCOM_RPM_MASTER_STATS, which is off, plus 'qcom,rpm-master-stats' nodes.
- Mainline msm8953.dtsi also has no stats node.
The rest of the item is confirmed: no stats or MPM node in v7.1.3-r0, QCOM_MPM off, PR #153 closed unmerged, the Vladimir 'MPM ... hard to enter' quote, and downstream wake-gic@601d4 with GIC SPI 171 and 96 IRQs.
Sources:
- https://github.com/torvalds/linux/blob/master/drivers/soc/qcom/qcom_stats.c (lines 20, 255-257, 355-362, 399-406)
- https://github.com/torvalds/linux/blob/master/arch/arm64/boot/dts/qcom/sdm630.dtsi (line 1266)
- https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/arch/arm64/boot/dts/qcom/msm8953-pm.dtsi

**Suggested priority:** 1. Protect what already works (now, process only). Expect that any upgrade firing a mkinitfs trigger (firmware, udev, systemd, deviceinfo, kernel) will put the stock river dtb back and kill touch. Check with 'apk upgrade --simulate', hold the kernel, and run river-apply-fixes.sh --check after every upgrade. This matters most for daily use.

2. Charging safety baseline, read-only, before Dec 13. Watch the PMI632 ADC vbat_sns, usb_in_v_div_16 and usb_in_i_uv plugged vs unplugged to see whether the hardware charges with no driver loaded (FP3 does). If debugfs regmap is exposed, read FLOAT_VOLTAGE_CFG (pmic@2 0x1070) read-only. Never boot PR #239's qcom_smbx on river: it programs about 4.82 V.

3. s2idle baseline for the v26.12 test report:
   - power-key wake, then touch, Wi-Fi and modem after resume
   - 10 cycles with rtcwake using the pm8953 RTC alarm
   - overnight drain from vbat_sns readings
   - pstore/ramoops (already in the river dts) to catch crashes
   - whether Phosh suspends at all without a battery supply
   Report it in your own words.

4. Wake-on-call/SMS test (expected: no). Report the river result against the PR #153 evidence.

5. Quick verifications for the same report: OTG over Wi-Fi SSH, cpufreq range, thermal throttling, GPU devfreq.

6. Battery percentage. Build a test kernel from v7.1.3-r0 plus the QGauge series (v1 now, v2 when posted), plus a river battery node with converted ATL and SCUD pc-temp-v2-lut OCV tables and constant-charge-voltage-max 4.4 V. Without a charger driver, nothing writes float voltage. Compare drift and send an honest Tested-by on v2 for what was exercised. This is the biggest daily-use gain and the most upstream-useful contribution.

7. Charger. Wait for SMB5 v5 (second reg entry, OTG moved out). Then test a PMI632 entry using the 3.6 V / 10 mV float-voltage encoding and confirm the readback is 0x50, never unattended at first. Send a Tested-by.

8. Panel power. Once Dmitry Baryshkov's LCDB driver (in-next) and a pmi632 LCDB node land, the river panel needs vsp/vsn supplies (today they are dummies). This is a dts follow-up for the river dts owner and saves power at screen-off.

9. RPM stats node for msm8953 ('qcom,rpm-stats' at sram@290000, as on sdm630). It is SoC-wide and dts-only, and gives vdd-min/XO-shutdown visibility. Raise it as an observation for the maintainers.

10. pclk0 warning: capture the trace and report it with the PR #229 context. It is cosmetic and upstream acceptance is uncertain.

11. Later or optional: board thermistors (msm_therm, chg_therm, quiet_therm), the PMI632 flash LED (needs charger reverse-boost coordination), a charging LED via the PMI632 LPG, and BCL/low-SOC protection.

**Missed by the first reader:**

- PR #239's charger float-voltage bug. qcom_smbx.c line 1133 encodes float voltage the SMB2 way (3487.5 mV base, 7.5 mV steps, +1) even for gen=SMB5 PMI632. PMI632 uses 3.6 V plus 10 mV per step, up to 4.8 V (downstream qpnp-smb5.c smb5_pmi632_params), so 4.4 V design becomes selector 122, about 4.82 V. The researcher listed PR #239's pmi632 match data as reusable. Sources: https://github.com/valpackett/linux/blob/b4f0fceaa9c92aa6d943ff7dc493b9bc617ef1f6/drivers/power/supply/qcom_smbx.c and https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/drivers/power/supply/qcom/qpnp-smb5.c
- SMB5 is heading to v5 with a binding change: charger reg becomes <0x1000>, <0x1100> on SMB5, and OTG moves to qcom_usb_vbus-regulator (David Heidelberg and Robin Snyders, 2026-10-27/28). PMI632 already has a separate usb-vbus-regulator@1100 node, so the future PMI632 charger node and match data must follow v5, not PR #239. Source: https://patchwork.kernel.org/project/linux-arm-msm/patch/20260820-submit-qcom-smbx-send-v1-v4-2-818dabb2771e@snyders.xyz/
- LCDB panel bias:
- River's panel driver logs 'panel-boe-624-v0 1a94000.dsi.0: supply vsn not found, using dummy regulator' and the same for vsp (local dmesg lines 349-350).
- Downstream river uses vsp_disp-supply = <&lcdb_ldo_vreg> and vsn_disp-supply = <&lcdb_ncp_vreg> (overlay lines 359-360).
- Dmitry Baryshkov's 'regulator: add Qualcomm LCDB driver' v2 is in-next; its binding has qcom,pmi632-lcdb with a pm8150l-lcdb fallback.
- Val posted 'arm64: dts: qcom: pmi632: Add LCDB regulator node' (pmi632_lcdb: regulator@ec00 on pmic@3, 2026-11-09, changes-requested), and Luca posted FP3 LCDB wiring (2026-11-13).
- Today the bias stays as the bootloader left it and cannot be cut at screen-off.
Source: https://patchwork.kernel.org/project/linux-arm-msm/list/?q=lcdb
- The RPM stats compatible can be settled from source: 'qcom,rpm-stats' with dynamic offset at +0x14 matches downstream offset_addr 0x290014, and sdm630.dtsi uses sram@290000 with this compatible. That makes the item dts-only, not 'unknown'.
- RTC alarm wake:
- pm8953.dtsi has an enabled rtc@6000 'qcom,pm8941-rtc' with no allow-set-time, and Nura has RTC_DRV_PM8XXX=m.
- rtcwake with /sys/class/rtc/rtc0/wakealarm is the natural way to automate s2idle cycles, and alarm-clock wakeups depend on it.
- Whether the RTC can be set, or alarms work on river, could not be verified.
Source: https://github.com/msm8953-mainline/linux/blob/v7.1.3-r0/arch/arm64/boot/dts/qcom/pm8953.dtsi
- pstore/ramoops is already set up for crash capture: the river dts reserves ramoops@ef000000 (console-size 0x40000, pmsg), and dmesg lines 160-163 show it registered. Check /sys/fs/pstore after a failed suspend or resume.
- Contribution-policy nuance: the QGauge v1 driver patch itself carries 'Assisted-by: LLM'. Marc Lainez said in PR #242 that he 'heavily used AI'. msm8953-mainline's no-AI rule could therefore matter for whether it carries the series, independent of the user's own testing.
- Ready-made msm8953 test base for charger and gauge: z3ntu's branch msm8953-6.17.7/main-wip-charger carries smb5 and qgauge and 'seems to work fine on FP3' (issue #117). Check its float-voltage handling before using it on river. Source: https://github.com/msm8953-mainline/linux/issues/117
- Luca Weiss's generic battery-NTC series (bat-temp-adc v2, 2026-02-20) is the alternative to QG v1's hardcoded ADC5_BAT_THERM_100K_PU. Luca says PMI632 with a 100k NTC (FP3) is 'fine-ish' as-is; river's 100k NTC with beta 4250 probably is too (not verified).
- PMI632 flash LED (camera torch; wiki status_cameraflash = N):
- Konrad Dybcio posted 'PMI632 flash/torch support' (leds-qcom-flash, 2026-12-02).
- CONFIG_LEDS_QCOM_FLASH is not set in Nura.
- z3ntu warned in PR #242 that PMI632 flash is powered by the charger in reverse boost and needs charger coordination (VBUS limited to 5 V).
Source: https://patchwork.kernel.org/series/1229749/
- Battery-protection features downstream river has and mainline lacks for PMI632: &bcl_soc and &pmi632_low_soc (brownout and low-SOC mitigation). The Qualcomm PMIC BCL hwmon series v5 (2026-11-23) covers newer PMICs, not PMI632. A charging LED (&pmi632_rgb red labelled 'charging') would need the pmi632 LPG enabled plus a charger power_supply.
- Converting the OCV tables raw maps 0% to about 2.8-2.9 V OCV, far below the 3.35 V cutoff. Expect sudden shutdowns at a few percent unless the dts owner rescales the tables or upower's critical action is set conservatively.
- Effort labels: pclk0 is driver-only (no dts), and wake-on-call is a driver change plus maybe a binding property for the QRTR ports, not a dts change.
- Phosh-side wake keys are configured by gmobile hwdb. device-qcom-msm8953 ships 61-gmobile-wakeup-lenovo-cd18781y.hwdb for one board only, so 'wake with volume down' may wake the kernel without lighting the screen in Phosh. Source: https://gitlab.nura.eco/nura/pmaports/-/blob/v26.12/device/community/device-qcom-msm8953/61-gmobile-wakeup-lenovo-cd18781y.hwdb
- Off-mode charging (phone off and plugged in, Motorola bootloader then lk2nd) was not addressed; could not verify how river behaves.

## Cameras, fingerprint and other peripherals

CAMERAS, FINGERPRINT and OTHER PERIPHERALS on river (Moto G7 XT1962-4, SDM632). Research only: nothing was run on the phone and no file was written. The read-only checks below are for you to run over SSH. Do not dump /sys/kernel/debug/gpio or pinctrl debugfs: the river dts reserves GPIOs 0-3 and 96-99 for TrustZone, and touching TZ-owned pins can reset the phone.

DONE
- microSD works: your Nura dmesg shows "sdhci_msm 7864900.mmc: Got CD GPIO", and the wiki says SD Y.
- USB role switch and OTG plumbing are in the river dts (pmi632_typec dual-role, pmi632_vbus 0.5-1 A); the wiki says OTG Y.
- GPS plumbing is present: memshare gps@0 with the 0x93000000 region in your dmesg, CONFIG_QCOM_MEMSHARE_QMI_SERVICE=m, and ModemManager reports gps-raw/gps-nmea/agps. The wiki says GPS Y, but it is still untested on your unit.
- All SoC camera plumbing exists:
  - The mainline CAMSS driver has qcom,msm8953-camss (commit 7ee35e07ccbf, in the media/v6.13-1 pull).
  - Mainline has the msm8953 CCI compatible and CCI nodes.
  - msm8953-mainline v7.1.3-r0 has camss@1b00020 and cci@1b0c000, both disabled.
  - The Nura v26.12 kernel builds VIDEO_QCOM_CAMSS=m and I2C_QCOM_CCI=m.
  - libcamera's simple pipeline lists "qcom-camss" with the software ISP enabled.

LEFT TO DO, cameras (river has three)
- Front S5K4H7: cci_i2c0 0x10, CSIPHY2, 4 lanes.
- Rear aux/depth S5K5E9: cci_i2c1 0x2d, CSIPHY0, 2 lanes.
- Rear main OV12A10: CCI master 0, CSIPHY1, 4 lanes. Its module also has an LC898217XH VCM, a GT24P64B EEPROM and a PMI632 flash.
- The front and aux sensor drivers exist only on Val Packett's PR #239 branch: s5k4h7yx is Luca Weiss's WIP, s5k5e9 is by Vitalii Skorkin. Neither is in the v7.1.3-r0 tag or posted on linux-media as far as patchwork shows. The river camera DT commit is 4f8f847cb5c6.
- New since your roadmap was written:
  - An OV12A10 driver is on the list: Hikmah Gumelar's Xiaomi Mi A1 (tissot) series v5, 2026-11-27, review state changes-requested. The same series adds the mainline msm8953 CAMSS node and a gcc csiphy-timer clock fix.
  - An LC898217XC VCM driver is pending (v5, 2026-04-11).
  - Konrad Dybcio posted PMI632 flash/torch support on 2026-12-02 (v1; the binding has Rob Herring's ack). It adds subtype 0x05 with 2 channels.
- The Nura config still lacks CONFIG_LEDS_QCOM_FLASH and every river sensor driver.

NOT FEASIBLE
- Fingerprint: Egistec ET516 on a TrustZone-owned SPI, with matching done in the TZ app; libfprint only has USB Egis drivers.
- NFC: absent on XT1962-4; LineageOS enables its PN553 only for XT1962-5.
- IR: none.

LOW VALUE / NEW DRIVER
- SAR: SX9331 (WHOAMI 0x3113) at i2c_2 0x28, IRQ GPIO86. Your stock dump shows three Semtech CapSense channels, so it is fitted. Mainline has no SX933x driver. It matters only for RF power back-off, which would also need a userspace bridge to ModemManager's Modem.Sar interface (available since 1.20).

DEPENDS ON THE AUDIO AREA
- 3.5 mm jack detection is done by the CS47L35 (madera) accessory detect, which mainline lacks; downstream has extcon-madera.c.

SMALL DTS ITEMS
- Notification LED: downstream keeps only the PMI632 red channel, labelled "charging". Whether a physical LED exists could not be verified.
- Haptics: AW8691 at i2c_2 0x5B. The AW8695 driver is pending (Fairphone v4), and Val found the f0 read fails on AW8691.

Your roadmap's camera table (docs/roadmap.md lines 115-131) says the OV12A10 has "No driver yet". That is outdated now: the v5 driver above is on the list.

Policy: everything below lists routes and tests only. Kernel contributions need AI-use disclosure; Nura and msm8953-mainline accept no AI-assisted work.

### Camera platform: CAMSS + CCI (shared by all three cameras)

Effort class: **dts-only**

**Hardware:** SDM632 CAMSS at 0x1b00020 (compatible "qcom,msm8953-camss", CSIPHY0/1/2, CSID, ISPIF, VFE) and CCI at 0x1b0c000 ("qcom,msm8953-cci", buses cci_i2c0 and cci_i2c1). Downstream sensor clocks: MCLK0 on GPIO26, MCLK1 on GPIO27, MCLK2 on GPIO28. Val's river camera DT gives camss vdda-supply = pm8953_s3.

**Mainline status:** Mainline:
- camss.c matches "qcom,msm8953-camss". Commits c830aff08d51 (binding) and 7ee35e07ccbf (resources) went in through the media/v6.13-1 pull.
- CCI: d202341d9b0c adds the msm8953 compatible (i2c-for-6.19); 842c0aa3e042 adds the msm8953.dtsi CCI nodes (qcom-arm64-for-6.20); d07c7775ca17 (Loic Poulain, 2026-10-04) switches msm8953 to the CCI v2 timing config.
- Mainline msm8953.dtsi has no camss node yet. It is patch 6/7 "arm64: dts: qcom: msm8953: add CAMSS node and MCLK pinctrl states" in the tissot series v5 (2026-11-27). Patch 1/7 "clk: qcom: gcc-msm8953: fix csi_phytimer_clk_src 100MHz parent" is under review by Bryan O'Donoghue.

msm8953-mainline v7.1.3-r0: msm8953.dtsi already has camss@1b00020 and cci@1b0c000, both status disabled.

Nura v26.12 kernel config: CONFIG_VIDEO_QCOM_CAMSS=m, CONFIG_I2C_QCOM_CCI=m, CONFIG_MEDIA_CONTROLLER=y.

The river dts at the tag enables neither node, which matches your finding of Venus-only video nodes.

**Missing for river:** - &camss and &cci enablement in sdm632-motorola-river.dts: CSIPHY ports, cci0/cci1 pinctrl, and fixed regulators for the GPIO-switched supplies (GPIO50 VANA for front and aux; GPIO47 VANA and GPIO35 VDIG for main).
- Everything except the main camera is in PR #239 commit 4f8f847cb5c6 "XXX arm64: dts: qcom: sdm632: motorola-river: Add cameras", which is not in the tag.
- Possibly the gcc csiphy-timer fix if CSIPHY timer clocks misbehave.

**Effort:** The driver and SoC dtsi are already in msm8953-mainline, so this is board DT only and Val has already written it. It is only useful once at least one sensor driver is built in. Small.

**Read-only check:**

```text
Run over SSH, all read-only:
- `ls /dev/media* /dev/video*; v4l2-ctl --list-devices` (expect only Venus).
- `cat /proc/device-tree/soc@0/camss@1b00020/status /proc/device-tree/soc@0/cci@1b0c000/status` (expect "disabled").
- `lsmod | grep -E 'camss|cci'`
- `i2cdetect -l` (expect no Qualcomm CCI adapters).
```

**Test checklist:**

```text
- [ ] Kernel with the PR #239 camera commits boots; dmesg shows qcom-camss probe with no errors.
- [ ] `i2cdetect -l` lists two CCI adapters.
- [ ] `media-ctl -p -d /dev/media0` shows msm_csiphy0-2, msm_csid0-1, ispif and vfe entities linked to the sensor subdevs.
- [ ] No CSIPHY timer or clock errors while streaming; if there are, retest with gcc patch 1/7 from the tissot series.
- [ ] One suspend/resume (s2idle) cycle with the camera idle, then with it streaming.
- [ ] Display still OK (the MDSS and CAMSS clocks share GCC).
```

**Upstream route:** - The SoC parts reach mainline through other people's series (CCI already merged; CAMSS node in tissot v5). Your contribution is testing: a Tested-by on the tissot patches 1/7 and 6/7, from river hardware, with the kernel's AI-assistance disclosure.
- The river camera DT goes to linux-arm-msm only after the sensor drivers are accepted. On PR #239 Val wrote "They should be sent for the list first". It stays Val's work in msm8953-mainline.

**Sources:** - https://github.com/torvalds/linux/blob/master/drivers/media/platform/qcom/camss/camss.c (line ~5811)
- https://github.com/torvalds/linux/commit/7ee35e07ccbf
- https://github.com/torvalds/linux/commit/842c0aa3e042
- https://github.com/torvalds/linux/commit/d202341d9b0c
- https://github.com/torvalds/linux/commit/d07c7775ca17
- https://lkml.iu.edu/hypermail/linux/kernel/2510.3/10115.html
- https://patchwork.kernel.org/project/linux-media/cover/20261127134507.125513-1-hikmahgumelar@gmail.com/
- https://patchwork.kernel.org/project/linux-media/patch/20261127134507.125513-2-hikmahgumelar@gmail.com/
- https://raw.githubusercontent.com/msm8953-mainline/linux/v7.1.3-r0/arch/arm64/boot/dts/qcom/msm8953.dtsi
- https://raw.githubusercontent.com/msm8953-mainline/linux/v7.1.3-r0/arch/arm64/boot/dts/qcom/sdm632-motorola-river.dts
- https://github.com/valpackett/linux/commit/4f8f847cb5c6
- https://gitlab.nura.eco/nura/pmaports/-/blob/v26.12/device/community/linux-postmarketos-qcom-msm8953/config-postmarketos-qcom-msm8953.aarch64

### Front camera: Samsung S5K4H7 (driver name s5k4h7yx), 8 MP

Effort class: **driver-port**

**Hardware:** Downstream (sdm632-camera-sensor-mot-river-overlay.dtsi, camera@1):
- CCI master 0, CSIPHY2 (csiphy-sd-index 2), CSID1.
- MCLK1 on GPIO27 at 24 MHz; standby/reset GPIO132; VANA 2.8 V switched by GPIO50 (from L22); VDIG L23 1.2 V; VIO L6 1.8 V.
- Mount angle 270; no actuator; OTP EEPROM "s5k4h7".

camera_config.xml: FRONT, LaneMask 0x1F (4 data lanes + clock), f/2.2, 2.671 mm.

Val's DT: node `s5k4h7yx@10` on &cci_i2c0, compatible "samsung,s5k4h7yx", reset-gpios GPIO132 active-low, data-lanes <1 2 3 4>, link-frequencies 600000000 marked "// FIXME", rotation 90, orientation 0.

**Mainline status:** - Not in mainline: no drivers/media/i2c/s5k4h7*.c on torvalds master.
- Not in msm8953-mainline v7.1.3-r0 either.
- Only on PR #239: commit b02a266ffad9 "WIP media: i2c: s5k4h7yx" (author Luca Weiss, 2026-02-01, 1070 lines) and config commit b4f0fceaa9c9. Val's PR text lists "front camera (s5k4h7yx)" as working.
- Patchwork linux-media has no s5k4h7 posting.
- libcamera has no sensor-properties or gain-helper entry for it.

**Missing for river:** - The driver in a Nura or msm8953-mainline kernel (cherry-pick b02a266ffad9, 4f8f847cb5c6 and b4f0fceaa9c9 onto v7.1.3-r0, or build Val's river branch).
- A DT binding.
- Settling the FIXME link frequency and confirming rotation against Android's mount angle of 270.

**Effort:** An out-of-tree WIP driver exists and is reported working on river. The remaining work is the driver author's upstreaming (cleanup, binding, CCI helpers) plus your testing. Medium, but not your code to write.

**Read-only check:**

```text
Nothing to probe on the current kernel. Confirm it is absent:
- `modinfo s5k4h7yx` (expect not found)
- `ls /sys/bus/i2c/devices/`
```

**Test checklist:**

```text
- [ ] dmesg shows the chip ID read OK on cci_i2c0 0x10.
- [ ] `cam -l` lists a front-facing camera.
- [ ] `cam -c <id> -C 10` captures frames without CSID or VFE errors.
- [ ] The image is upright in portrait and mirrored correctly in a preview app (gnome-snapshot, or megapixels if it has a river config).
- [ ] Exposure and white balance converge (software ISP).
- [ ] Frame rate stable at the listed modes.
- [ ] After closing the app, the L23 and GPIO50 supplies turn off (`cat /sys/kernel/debug/regulator/regulator_summary`).
- [ ] Front and aux share GPIO50 VANA: open each one after the other and check neither breaks the other.
```

**Upstream route:** Driver: linux-media, by its author (Luca Weiss). Ask on the PR #239 thread or in msm8953-mainline chat whether he plans to post it. Your part is a river Tested-by once it is posted, with the kernel's AI disclosure.

**Sources:** - https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/arch/arm64/boot/dts/qcom/sdm632-camera-sensor-mot-river-overlay.dtsi
- https://github.com/LineageOS/android_device_motorola_river/blob/lineage-23.0/configs/camera/camera_config.xml
- https://github.com/valpackett/linux/commit/b02a266ffad9
- https://github.com/valpackett/linux/commit/4f8f847cb5c6
- https://github.com/msm8953-mainline/linux/pull/239
- https://gitlab.freedesktop.org/camera/libcamera/-/blob/master/src/libcamera/sensor/camera_sensor_properties.cpp

### Rear auxiliary (depth) camera: Samsung S5K5E9, 5 MP

Effort class: **driver-port**

**Hardware:** Downstream camera@2:
- CCI master 1, CSIPHY0, CSID0.
- MCLK2 on GPIO28 at 24 MHz; reset GPIO129; VANA via GPIO50; VDIG L23; VIO L6.
- Mount angle 90; EEPROM "mot_s5k5e9".

camera_config.xml: Position BACK_AUX, LaneMask 0x7 (2 data lanes), f/2.2, 1.98 mm.

Val's DT calls it the "Wide camera": `s5k5e9@2d` on &cci_i2c1, compatible "samsung,s5k5e9", MCLK2 at 19.2 MHz (downstream uses 24 MHz), reset GPIO129 active-high, data-lanes <0 1>, link frequency 480 MHz, orientation 1 (back), rotation 270.

**Mainline status:** - Not in mainline or msm8953-mainline v7.1.3-r0.
- PR #239 commit 34f57e7c8127 "media: i2c: Add S5K5E9 camera sensor driver" (author Vitalii Skorkin, 829 lines) carries it. Val's PR text lists "wide camera (s5k5e9)" as working.
- No s5k5e9 posting found on linux-media patchwork.
- No libcamera database entry.

**Missing for river:** - The driver in the running kernel.
- A binding.
- Confirming whether 19.2 MHz or 24 MHz MCLK is right (the driver may only have 19.2 MHz register tables).
- Rotation sign check.

**Effort:** Same situation as the front camera: the driver exists out of tree. It is an aux/depth sensor of low practical value, but the easiest to bring up because it has its own CCI master.

**Read-only check:**

```text
`modinfo s5k5e9` (expect not found). Nothing else is visible until camss and cci are enabled.
```

**Test checklist:**

```text
- [ ] Chip ID read on cci_i2c1 0x2d.
- [ ] `cam -l` shows a back camera.
- [ ] Capture at the full 2592x1944 mode (or the driver's listed modes) over 2 lanes without CSID errors.
- [ ] Orientation correct.
- [ ] Runs while the front camera is idle.
- [ ] Note it is fixed-focus (no VCM).
```

**Upstream route:** linux-media, by its author (Vitalii Skorkin, who also appears as a co-developer on the LC898217XC series). You only test and report.

**Sources:** - https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/arch/arm64/boot/dts/qcom/sdm632-camera-sensor-mot-river-overlay.dtsi
- https://github.com/LineageOS/android_device_motorola_river/blob/lineage-23.0/configs/camera/camera_config.xml
- https://github.com/valpackett/linux/commit/34f57e7c8127
- https://github.com/valpackett/linux/commit/4f8f847cb5c6
- https://github.com/msm8953-mainline/linux/pull/239

### Rear main camera: OmniVision OV12A10, 12 MP

Effort class: **dts+existing-driver-change**

**Hardware:** Downstream camera@0 ("OV12A10 REAR"):
- CCI master 0 (the same master as the front S5K4H7), CSIPHY1, CSID1.
- MCLK0 on GPIO26 at 24 MHz; reset GPIO40; VANA enable GPIO47; VDIG enable GPIO35.
- Supplies: VIO L6 1.8 V, VDIG L2 1.2 V, VANA L22 2.8 V, VAF L17 2.8 V, v_custom1 S4 2.04 V.
- Mount angle 90; uses led_flash0, actuator0 and eeprom0.

camera_config.xml: SensorName mot_ov12a10, ActuatorName lc898217xh, EepromName mot_gt24p64b, FlashName pmic, BACK, LaneMask 0x1F (4 lanes), f/1.8, 3.95 mm, HFOV 64.1.

The vendor blobs also contain libmmcamera_mot_s5k3l6.so, but camera_config.xml does not list it, so it is probably not used on river.

Val's DT defines the pin group `cam_sensor_main_default` (GPIO40, 47, 35) but no sensor node.

**Mainline status:** No driver in mainline or msm8953-mainline. Val's PR #239 says "main camera (couldn't find a ready-made driver for ov12a10...)".

New: Hikmah Gumelar's series "Enable front and rear cameras on Xiaomi Mi A1 (tissot)" v5 (2026-11-27) is on the list:
- 4/7 binding "ovti,ov12a10".
- 5/7 driver drivers/media/i2c/ov12a10.c (770 lines).
- The tissot node uses camera@10 on cci_i2c0 with avdd/dvdd/dovdd supplies, reset and powerdown GPIOs, MCLK0 at 24 MHz, 4 lanes, link frequency 216 MHz.
- The linux-arm-msm patchwork state is "changes-requested". Vladimir Zapolskiy's v5 review asks for a 3-byte chip ID, one struct field per line, and "CCI interfaces shall be used".

libcamera has no entry for it.

**Missing for river:** - The OV12A10 driver, once accepted (or backported from v5+).
- A river DT node with fixed regulators for GPIO47 VANA and GPIO35 VDIG, CSIPHY1 4-lane port, MCLK0, and the extra S4 2.04 V supply (purpose unclear).
- River's OV12A10 I2C address: could not verify. If it is 0x10 it collides with s5k4h7yx@10 on the same cci_i2c0 master.
- Autofocus and EEPROM: see the next row.

**Effort:** The driver now exists upstream (pending). River needs board DT plus possibly mode or link-frequency additions for river's lane config, and resolving the CCI address question. Medium. Testing this driver on a second device (river) is a useful contribution.

**Read-only check:**

```text
Nothing to see on the current kernel.

Address question: the stock vendor partition was not backed up (backups exclude vendor_*). Options are a LineageOS vendor extract of libmmcamera_mot_ov12a10.so, or, later, an `i2cdetect -l` scan on cci_i2c0 with only the main camera powered (not read-only: it powers the rail).
```

**Test checklist:**

```text
- [ ] OV12A10 driver probes and reads its chip ID.
- [ ] No address clash with S5K4H7 (both nodes probe).
- [ ] Capture each mode over 4 lanes, then full-resolution stills.
- [ ] Rotation correct (mount angle 90).
- [ ] Exposure and gain controls work in `cam` and gnome-snapshot.
- [ ] Long streaming (5 min) without CSIPHY or VFE overflow.
- [ ] Power-down releases L2, L22, L17 and the GPIO47/35 enables.
```

**Upstream route:** - linux-media and linux-arm-msm: follow the tissot series; reply with a river Tested-by on the OV12A10 patches when they are final, with the kernel's AI disclosure.
- The river DT for the main camera goes in a later river camera patch.
- In msm8953-mainline, flag on PR #239 that a driver now exists. Report only; don't draft code.

**Sources:** - https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/arch/arm64/boot/dts/qcom/sdm632-camera-sensor-mot-river-overlay.dtsi
- https://github.com/LineageOS/android_device_motorola_river/blob/lineage-23.0/configs/camera/camera_config.xml
- https://github.com/LineageOS/android_device_motorola_river/blob/lineage-23.0/proprietary-files.txt
- https://patchwork.kernel.org/project/linux-media/cover/20261127134507.125513-1-hikmahgumelar@gmail.com/
- https://patchwork.kernel.org/project/linux-media/patch/20261127134507.125513-6-hikmahgumelar@gmail.com/
- https://patchwork.kernel.org/project/linux-arm-msm/patch/20261127134507.125513-6-hikmahgumelar@gmail.com/
- https://patchwork.kernel.org/project/linux-media/patch/20261127134507.125513-8-hikmahgumelar@gmail.com/
- https://github.com/msm8953-mainline/linux/pull/239

### Main camera autofocus (VCM) and module EEPROM

Effort class: **unknown**

**Hardware:** - Actuator: onsemi LC898217XH (camera_config.xml ActuatorName "lc898217xh"; blob libactuator_lc898217xh.so). Downstream node `qcom,actuator@0` on CCI master 0 with cam_vaf L17 2.8 V. The I2C address is in the userspace lib: `0xe4` in 8 bits, so `0x72` (read from the copy of the vendor partition on 2026-12-31). Its table also holds 128 and 729, most likely the start position and the number of steps.
- EEPROM: Giantec GT24P64B, 64 Kbit (EepromName "mot_gt24p64b"), on CCI master 0. Address could not verify.
- The libactuator_dw9763/dw9767 blobs are not referenced by river's camera_config.xml.

**Mainline status:** - VCM: no LC898217 driver in mainline. Mainline drivers/media/i2c has only ad5820, ak7375, dw9714, dw9719, dw9768 and dw9807-vcm.
- Pending: "media: i2c: lc898217xc: initial driver" v5 (2026-04-11, Vasiliy Doylov, tested on OnePlus 6). XC and XH share what is used: one 16-bit position register, `0x84` (stock library against v5, 2026-12-31).
- msm8953-mainline has a "simple lens" driver (drivers/media/i2c/simple-lens.c; Nura CONFIG_VIDEO_SIMPLE_LENS=m) that matches only "powerlogics,zc535".
- EEPROM: the at24 binding lists "giantec,gt24p64a" but not gt24p64b. CONFIG_EEPROM_AT24=m in Nura.
- Precedent: the Fairphone 3 added a BL24S64 EEPROM on CCI (aef72ebe9c86, cfc22c2121cb).

**Missing for river:** - A VCM driver that handles the LC898217XH (possibly the XC driver plus a compatible), and its DT node with VAF L17.
- An EEPROM DT node (at24 fallback, plus perhaps a new giantec,gt24p64b binding entry).
- Lens linkage (`lens-focus` phandle) from the OV12A10 node.

**Effort:** It depends on whether XH works with the XC driver; if it does, this is DT plus a compatible string. The EEPROM is DT plus a binding line. Autofocus in libcamera's software ISP is limited anyway, so this is lower priority than getting images.

**Read-only check:**

```text
None on the current kernel; the CCI buses are disabled.
```

**Test checklist:**

```text
- [ ] VCM subdev appears (`media-ctl -p` shows a lens entity linked to ov12a10).
- [ ] `v4l2-ctl -d /dev/v4l-subdevN --set-ctrl focus_absolute=<0..max>` moves focus visibly (a write test).
- [ ] No clicking at power-off (check the VCM release sequence).
- [ ] EEPROM: once bound, read `/sys/bus/nvmem/devices/*/nvmem` and compare against the stock calibration (read-only dump).
```

**Upstream route:** - linux-media: test the LC898217XC series on river once you have images. An XH variant would be a small follow-up by whoever owns the driver.
- at24 binding: devicetree and linux-i2c (eeprom) lists.

**Sources:** - https://github.com/LineageOS/android_device_motorola_river/blob/lineage-23.0/configs/camera/camera_config.xml
- https://github.com/LineageOS/android_device_motorola_river/blob/lineage-23.0/proprietary-files.txt
- https://patchwork.kernel.org/project/linux-media/patch/20260411-media-i2c-lc898217xc-initial-driver-v5-2-c71ddcf40bad@mainlining.org/
- https://github.com/torvalds/linux/blob/master/Documentation/devicetree/bindings/eeprom/at24.yaml
- https://github.com/torvalds/linux/tree/master/drivers/media/i2c
- https://raw.githubusercontent.com/msm8953-mainline/linux/v7.1.3-r0/drivers/media/i2c/simple-lens.c
- https://github.com/torvalds/linux/commit/cfc22c2121cb

### Camera flash / torch LED (PMI632 flash block)

Effort class: **dts+existing-driver-change**

**Hardware:** PMI632 flash LED controller at 0xd300 (SID 3; downstream compatible "qcom,qpnp-flash-led-v2"), 2 channels: flash_0/flash_1 max 1500 mA, torch_0/torch_1 max 500 mA.

The river overlay uses only pmi632_flash0 at 625 mA (flash) and pmi632_torch0 at 100 mA (torch), via led_flash0 ("qcom,camera-flash") with switch0. camera_config.xml FlashName is "pmic" (libflash_pmic.so).

**Mainline status:** - Torvalds master leds-qcom-flash.c knows only subtypes 0x03 (PMI8998), 0x04 (PM8150) and 0x07 (4-channel). The binding has no PMI632 compatible.
- Pending: Konrad Dybcio's "PMI632 flash/torch support" v1 (2026-12-02, series 1229749).
  - 1/3 binding "qcom,pmi632-flash-led" (Rob Herring Acked-by, 2026-12-08).
  - 2/3 adds FLASH_SUBTYPE_2CH_PMI632_VAL 0x05 with max_channels 2 on the PMI8998 register map.
  - 3/3 adds node `pmi632_flash: led-controller@d300` (disabled) to pmi632.dtsi.
  - Tested on an SM6115P Lenovo Tab P11.
- msm8953-mainline pmi632.dtsi at the tag has no flash node.
- Nura config: "# CONFIG_LEDS_QCOM_FLASH is not set", CONFIG_LEDS_CLASS_FLASH=m.
- Wiki infobox: status_cameraflash = N.
- Nura issue #4043 (xiaomi-daisy, msm8953) shows the same "no torch" situation.

**Missing for river:** - Backport the three patches.
- Enable CONFIG_LEDS_QCOM_FLASH=m in the msm8953 kernel config.
- River DT: enable &pmi632_flash with one led child (led-sources = <1>, color white, function flash; led-max-microamp about 100 mA for torch; flash-max-microamp about 625 mA; flash-max-timeout-us). Exact values need checking against the binding.
- Optionally `flash-leds` in the OV12A10 node for V4L2 flash.

**Effort:** Kernel support is in flight (16-line series). River work is a config line plus a small DT node. Small, and probably the cheapest visible feature to add.

**Read-only check:**

```text
- `ls /sys/class/leds/` (expect no flash or torch).
- `zcat /proc/config.gz 2>/dev/null | grep LEDS_QCOM_FLASH`, if config.gz exists.
```

**Test checklist:**

```text
- [ ] With the backported series and DT: dmesg shows leds-qcom-flash probing PMI632 subtype 0x05 with 2 channels.
- [ ] /sys/class/leds/<white:flash> appears with the expected max_brightness.
- [ ] Torch: write the lowest brightness, check the LED lights, then turn it off.
- [ ] Flash: set `flash_brightness`, set `flash_timeout`, write `flash_strobe`, and confirm it auto-stops at the timeout.
- [ ] No fault (`flash_fault` empty) and no thermal derate after 3 strobes.
- [ ] Phosh torch quick setting appears and works.
- [ ] Battery-low behaviour: downstream disabled flash below 10% SoC (qcom,flash-disable-soc); note the behaviour.
```

**Upstream route:** - linux-leds and linux-arm-msm: reply to Konrad's series with a river Tested-by (PMI632 on SDM632 is a second SoC), with the kernel's AI disclosure.
- The river DT node is a separate later patch.
- Nura: the kernel config change would be the maintainer's; a test report in issue 5102 can note it is missing.

**Sources:** - https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/arch/arm64/boot/dts/qcom/pmi632.dtsi
- https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/arch/arm64/boot/dts/qcom/sdm632-camera-sensor-mot-river-overlay.dtsi
- https://github.com/torvalds/linux/blob/master/drivers/leds/flash/leds-qcom-flash.c
- https://patchwork.kernel.org/project/linux-arm-msm/cover/20261202-topic-pmi632_flash-v1-0-b4a092729377@oss.qualcomm.com/
- https://patchwork.kernel.org/project/linux-arm-msm/patch/20261202-topic-pmi632_flash-v1-2-b4a092729377@oss.qualcomm.com/
- https://patchwork.kernel.org/project/linux-arm-msm/patch/20261202-topic-pmi632_flash-v1-3-b4a092729377@oss.qualcomm.com/
- https://gitlab.nura.eco/nura/pmaports/-/work_items/4043
- https://wiki.nura.eco/wiki/Motorola_Moto_G7_(motorola-river)

### Camera userspace: libcamera simple pipeline + software ISP, apps

Effort class: **config-only**

**Hardware:** Userspace only; consumes the CAMSS media graph and the RAW Bayer output of the three sensors.

**Mainline status:** - libcamera master simple.cpp has `{ "qcom-camss", {}, true }` in supportedDevices, meaning the software ISP is enabled for CAMSS.
- camera_sensor_properties.cpp and the libipa camera_sensor_helper.cpp have no entries for s5k4h7yx, s5k5e9, ov12a10 or s5k5e8. libcamera then logs missing static properties and uses a default gain model.
- Nura wiki (MSM8953 page): "Camera is able to perform RAW capture. It can be used with megapixels or libcamera based applications like kamoso or gnome-snapshot."

**Missing for river:** - Nothing blocks a first image once the kernel exposes the sensors.
- Optional quality work: sensor properties (unit cell size), analogue-gain helpers and software-ISP tuning files per sensor.
- A megapixels (libmegapixels) config for river if you want megapixels.

**Effort:** No kernel work. The libcamera database and helper entries are small upstream libcamera patches for later. libcamera's own AI-contribution policy was not checked.

**Read-only check:**

```text
- `apk info -v libcamera 2>/dev/null; command -v cam qcam gnome-snapshot`
- `cam -l` (expect 0 cameras today).
```

**Test checklist:**

```text
- [ ] `cam -l` lists 3 cameras (front, back, back aux) with sensible names.
- [ ] Per camera: `cam -c N -C 30` reports a steady fps.
- [ ] `cam -c N -C 1 -F/tmp/x#.ppm` saves a viewable frame.
- [ ] gnome-snapshot preview and photo.
- [ ] Software ISP: exposure converges indoors and outdoors, no green or magenta cast.
- [ ] CPU load during preview with `top` (the software ISP runs on CPU or GPU).
- [ ] Switching cameras doesn't hang.
```

**Upstream route:** - libcamera-devel mailing list (sensor helpers and properties), after the kernel drivers are accepted (libcamera keys on the kernel sensor name).
- Test results go in the river wiki camera row (currently P).

**Sources:** - https://gitlab.freedesktop.org/camera/libcamera/-/blob/master/src/libcamera/pipeline/simple/simple.cpp
- https://gitlab.freedesktop.org/camera/libcamera/-/blob/master/src/libcamera/sensor/camera_sensor_properties.cpp
- https://gitlab.freedesktop.org/camera/libcamera/-/blob/master/src/ipa/libipa/camera_sensor_helper.cpp
- https://wiki.nura.eco/wiki/Qualcomm_Snapdragon_450/625/626/632_(MSM8953)

### Fingerprint reader (rear)

Effort class: **not-feasible**

**Hardware:** Egistec ET516. Downstream node `et320` with compatible "egistec,et516" (sdm632-river-common-overlay.dtsi): IRQ GPIO48, reset GPIO8, 3.3 V LDO enable GPIO39 (pinctrl fps_* in sdm632-river-pinctrl-overlay.dtsi).

The SPI bus belongs to TrustZone: the mainline river dts has `gpio-reserved-ranges = <0 4>, <96 4>` with the comment "96-99: fingerprint reader (SPI)". GPIOs 98/99 are i2c_8 (BLSP2 QUP4) pins in msm8953.dtsi.

Android side: android.hardware.biometrics.fingerprint@2.1-service-ets, vendor.egistec.hardware.fingerprint@2.0.so and uinput-egis.idc/.kl. Your firmware has the egtzappfingerprint TrustZone app.

**Mainline status:** - No Linux support anywhere.
- The LineageOS kernel tree has no Egistec driver source; the HAL talks to the TZ app.
- libfprint's Egis drivers (egis0570, egismoc, etes603) are all USB devices; there is no SPI or TrustZone-bound Egis driver.
- The wiki infobox has no fingerprint row.

**Missing for river:** Everything: SPI access is TZ-owned, so Linux cannot read the sensor, and image capture and matching live in a closed QSEE app with an undocumented protocol.

**Effort:** TZ-bound sensor. Making it work would mean reverse-engineering the egtzappfingerprint QSEE interface and having a QSEECOM path on msm8953 mainline. Verdict: do not pursue.

**Read-only check:**

```text
None. Do NOT read GPIO 96-99 (or dump /sys/kernel/debug/gpio): they are reserved because touching them faults in TrustZone. If you ever need to confirm the reservation, `cat /proc/device-tree/soc@0/pinctrl@1000000/gpio-reserved-ranges | xxd` is safe.
```

**Test checklist:**

```text
- [ ] Only confirm the reservation stays in future river dts versions, so no driver or debug tool touches GPIO 96-99.
- [ ] Mark fingerprint N in your Nura v26.12 test report.
```

**Upstream route:** None. Optionally note "fingerprint: Egistec ET516 on TZ SPI, unsupported" on the river wiki page.

**Sources:** - https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/arch/arm64/boot/dts/qcom/sdm632-river-common-overlay.dtsi
- https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/arch/arm64/boot/dts/qcom/sdm632-river-pinctrl-overlay.dtsi
- https://raw.githubusercontent.com/msm8953-mainline/linux/v7.1.3-r0/arch/arm64/boot/dts/qcom/sdm632-motorola-river.dts
- https://github.com/LineageOS/android_device_motorola_river/blob/lineage-23.0/proprietary-files.txt
- https://gitlab.freedesktop.org/libfprint/libfprint/-/tree/master/libfprint/drivers

### SAR / capacitive proximity (RF power back-off): Semtech SX9331

Effort class: **new-driver**

**Hardware:** Semtech SX933x family: downstream sx933x.h has SX933X_WHOAMI_VALUE 0x00003113, and the Makefile builds it as CONFIG_SARSENSOR_SX9331. Node `sx933x@28` (compatible "Semtech,sx933x") on i2c_2 (BLSP1 QUP2, 0x78b6000), address 0x28, IRQ GPIO86, cap_vdd-supply pm8953_l10 (raised to 3.0 V by the river overlay).

Three channels (Semtech,button-flag 0x07); registers are 16-bit addresses with 32-bit values (reg-init 0x8020...).

Your stock-Android dump (devices/river/logs/2026-12-09-android-sensors.txt) shows "Moto CapSense Ch0/Ch1/Ch2" from vendor semtech, active with one connection each, so the chip is fitted on your unit.

i2c_2 also carries AW869x haptics (0x5B), DRV2624 (0x5A, disabled), TPS61280 (0x75) and the CS35L41 amplifier (0x40, audio overlay).

**Mainline status:** - Mainline and msm8953-mainline v7.1.3-r0 iio/proximity have only sx9310, sx9324, sx9360 and sx9500 (+ sx_common). These use 8-bit register maps, so SX9331 is not a simple ID addition.
- No sx9331 or sx933x posting on linux-iio patchwork.
- Val's PR #239 lists "sx933x prox sensor (not part of the sensor hub)" as missing.
- i2c_2 is disabled in the river dts.
- ModemManager has had a Modem.Sar D-Bus interface since 1.20 (Enable, SetPowerLevel; mmcli --sar-status / --sar-enable / --sar-set-power-level).

**Missing for river:** - A new IIO driver (SX933x register map).
- i2c_2 enablement and the DT node.
- A userspace daemon mapping proximity to a ModemManager SAR power level. Whether river's modem firmware supports QMI SAR could not be verified.

**Effort:** A new IIO proximity driver of roughly sx9360 size with a different regmap, plus userspace glue. Its only benefit is regulatory RF power back-off near the body; nothing on Linux consumes it today. Low priority. Enabling i2c_2 is a shared prerequisite with haptics and the CS35L41 amp.

**Read-only check:**

```text
- `mmcli -m any --sar-status`: shows whether the modem exposes dynamic SAR.
- `ls /sys/bus/i2c/devices/` (i2c_2 / 78b6000 absent today).
```

**Test checklist:**

```text
- [ ] After i2c_2 and a driver: WHOAMI reads 0x3113.
- [ ] IIO proximity channels 0-2 change when a hand covers the antenna areas (bottom and top edges).
- [ ] The IRQ on GPIO86 fires on threshold crossing with no interrupt storm at idle.
- [ ] Idle current unchanged.
- [ ] Compensation works after a USB plug (downstream recalibrates on USB power_supply changes).
- [ ] If the modem supports SAR: `mmcli --sar-enable` and set-power-level change the reported state.
```

**Upstream route:** linux-iio (IIO maintainer Jonathan Cameron) plus the devicetree binding; the river DT goes in later. Kernel only, with AI disclosure. Effort is only justified if someone needs SAR compliance.

**Sources:** - https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/arch/arm64/boot/dts/qcom/sdm632-river-common-overlay.dtsi
- https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/include/linux/input/sx933x.h
- https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/drivers/misc/sx933x_sar.c
- https://github.com/torvalds/linux/tree/master/drivers/iio/proximity
- https://github.com/msm8953-mainline/linux/pull/239
- https://gitlab.freedesktop.org/mobile-broadband/ModemManager/-/blob/main/introspection/org.freedesktop.ModemManager1.Modem.Sar.xml
- \<REPO>/devices/river/logs/2026-12-09-android-sensors.txt

### GPS / GNSS (modem-integrated)

Effort class: **config-only**

**Hardware:** The GNSS engine is in the MSM8953 modem (MPSS), reached through QMI LOC over QRTR. The modem borrows memory through memshare: msm8953.dtsi node `memshare` ("qcom,memshare") with `mpss@0` / `memshare_gps: gps@0` using `gps_mem` at 0x93000000. Your dmesg shows "reserved mem ... gps@93000000".

Android used Qualcomm's loc stack with gps.conf `NTP_SERVER=time.izatcloud.net`, `CAPABILITIES=0x77` and the xtra-daemon.

**Mainline status:** - msm8953-mainline v7.1.3-r0 has drivers/soc/qcom/memshare.c; Nura config has CONFIG_QCOM_MEMSHARE_QMI_SERVICE=m and CONFIG_QCOM_QMI_HELPERS=m. Whether memshare is in mainline was not verified.
- CONFIG_GNSS is not set, so there is no /dev/gnss0. That is fine: the modem GPS goes through ModemManager.
- Wiki river infobox: status_gps = Y. MSM8953 page: "GPS can be used through ModemManager a working SIM card will be needed" and "Sometimes it does not report values then you will need `qmicli -d qrtr://0 --loc-set-engine-lock=none`".
- Wiki GPS page: only XTRA assistance reportedly works (SUPL agps-msa/msb not, based on OnePlus 6); geoclue "just works" with ModemManager.
- gnss-share's default config uses device_driver="stm" with /dev/gnss0 (drivers stm, stm_serial, mm), so "gnss-share inactive" on river is expected.
- Open msm8953 report: pmaports #4040 (xiaomi-daisy, `mmcli --location-get` empty).

**Missing for river:** Probably nothing to build; it needs a real test.

Possible blockers:
- memshare not loaded.
- Modem engine lock.
- No XTRA servers in Telcel's carrier config (then inject XTRA by hand).
- ModemManager older than 1.23 needs an unlocked SIM. Your SIM has a PIN, so unlock it first.

**Effort:** Test and documentation work. If the engine lock is needed, a persistent fix would be a Nura packaging question (not yours to submit).

**Read-only check:**

```text
- `mmcli -m any --location-status` (capabilities, enabled sources, "assistance servers").
- `mmcli -m any | grep -i 'carrier config'`
- `lsmod | grep -i memshare; journalctl -b -k | grep -iE 'memshare|gps'`
- `systemctl status geoclue ModemManager --no-pager`
- `ModemManager --version`
```

**Test checklist:**

```text
- [ ] Outdoors with open sky, SIM unlocked, Wi-Fi on.
- [ ] `mmcli -m any --location-enable-gps-nmea` and `--location-enable-gps-raw` (a modem state change, harmless).
- [ ] Poll `mmcli -m any --location-get` every 30 s; record cold time to first fix, satellites, and lat/lon accuracy against a known point.
- [ ] If no NMEA at all after 15 min: apply the wiki's engine-lock command and retry.
- [ ] If slow: download XTRA from the assistance server listed in --location-status and `mmcli -m any --location-inject-assistance-data=<file>`; compare time to first fix.
- [ ] geoclue: `/usr/libexec/geoclue-2.0/demos/where-am-i`, then the Satellite app and GNOME Maps.
- [ ] Repeat with mobile data off and Wi-Fi off.
- [ ] Check memshare messages in dmesg during the fix.
- [ ] After the test, disable the GPS sources to save power.
```

**Upstream route:** - Nura: report the result in the v26.12 testing issue (#5102) and the wiki river page (GPS row already Y; add evidence).
- If it fails, open a pmaports issue tagging the maintainer, as the testing template says. Written by you; no AI-drafted text.

**Sources:** - https://raw.githubusercontent.com/msm8953-mainline/linux/v7.1.3-r0/arch/arm64/boot/dts/qcom/msm8953.dtsi (memshare, lines ~517-540)
- https://github.com/msm8953-mainline/linux/tree/v7.1.3-r0/drivers/soc/qcom
- https://gitlab.nura.eco/nura/pmaports/-/blob/v26.12/device/community/linux-postmarketos-qcom-msm8953/config-postmarketos-qcom-msm8953.aarch64
- https://wiki.nura.eco/wiki/Qualcomm_Snapdragon_450/625/626/632_(MSM8953)
- https://wiki.nura.eco/wiki/GPS
- https://gitlab.nura.eco/nura/gnss-share/-/blob/main/gnss-share.conf
- https://gitlab.nura.eco/nura/pmaports/-/work_items/4040
- https://github.com/LineageOS/android_device_motorola_sdm632-common/blob/lineage-23.0/gps/etc/gps.conf
- \<REPO>/devices/river/logs/2026-12-09-nura-dmesg.txt

### Notification / charging LED

Effort class: **dts-only**

**Hardware:** PMI632 LPG/RGB block (downstream tri-led at 0xd000, PWM/LPG at 0xb300). sdm632-river-base.dts deletes the `green` and `blue` children of &pmi632_rgb; the river common overlay relabels `red` as "charging".

Whether a physical LED is fitted could not be verified. Spec listings and forums mention no notification LED on the G7, but the downstream DT keeps the red channel.

**Mainline status:** Mainline and msm8953-mainline pmi632.dtsi have `pmi632_lpg: pwm` ("qcom,pmi632-lpg", status disabled), driven by leds-qcom-lpg (CONFIG_LEDS_QCOM_LPG=m in Nura). PMI632 LPG support went in with the Fairphone 3 RGB LED series (Luca Weiss, 2023). The river dts does not enable it.

**Missing for river:** If the LED exists: enable &pmi632_lpg with one led child (color red, function charging, reg for the red channel; downstream red uses PWM channel 0, led-sources <0>, which maps to LPG channel 1 in mainline numbering).

**Effort:** About 10 lines of DT, but only worth doing if the LED physically exists. Do the visual check first.

**Read-only check:**

```text
- Visual: plug in a charger with the phone powered off (Motorola charge-only mode) or under stock Android, and look for a red light near the earpiece.
- Under Nura: `ls /sys/class/leds` (no LPG LEDs expected).
```

**Test checklist:**

```text
- [ ] With the DT node: /sys/class/leds/red:charging appears.
- [ ] Brightness 0 to max works.
- [ ] Pattern or timer trigger blinks.
- [ ] The charging trigger follows the charger once the PMI632 charger driver exists (battery area).
```

**Upstream route:** River DT patch to linux-arm-msm (kernel; AI disclosure), or leave it to Val's river work in msm8953-mainline.

**Sources:** - https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/arch/arm64/boot/dts/qcom/sdm632-river-base.dts
- https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/arch/arm64/boot/dts/qcom/sdm632-river-common-overlay.dtsi
- https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/arch/arm64/boot/dts/qcom/pmi632.dtsi
- https://raw.githubusercontent.com/msm8953-mainline/linux/v7.1.3-r0/arch/arm64/boot/dts/qcom/pmi632.dtsi
- https://patchwork.kernel.org/project/linux-iio/patch/20230414-pmi632-v2-4-98bafa909c36@z3ntu.xyz/
- https://www.gsmarena.com/_moto_g7-9357.php

### NFC

Effort class: **not-feasible**

**Hardware:** The common river DT carries an NXP NQ controller: `nq@28` ("qcom,nq-nci") on i2c_5 (BLSP2 QUP1), IRQ GPIO17, VEN GPIO16, firmware GPIO62, clkreq PM8953 GPIO2, BB_CLK2, eSE power GPIO141. BoardConfig.mk has BOARD_NFC_CHIPSET := pn553.

LineageOS init.river.rc sets the nfc SKU only for `ro.boot.hardware.sku=XT1962-5`. Your phone reports sku XT1962-4, so NFC is not fitted.

**Mainline status:** The nxp-nci driver exists (Nura: CONFIG_NFC_NXP_NCI_I2C=m). Wiki status_nfc = "-"; Val reports NFC absent on her unit too.

**Missing for river:** Nothing for XT1962-4 (no hardware). An XT1962-5 owner would need only DT (i2c_5 plus an nxp,nxp-nci-i2c node).

**Effort:** No NFC hardware on XT1962-4.

**Read-only check:**

```text
Already known: Motorola fastboot `getvar sku` gives XT1962-4 (devices/river/device.md). Nothing to check under Nura.
```

**Test checklist:**

```text
- [ ] None. Record "NFC: not present on XT1962-4" in the test report.
```

**Upstream route:** Optional: add a note to the wiki river Variants table that only XT1962-5 has NFC (wiki edit by you).

**Sources:** - https://github.com/LineageOS/android_device_motorola_river/blob/lineage-23.0/rootdir/etc/init.river.rc
- https://github.com/LineageOS/android_device_motorola_river/blob/lineage-23.0/BoardConfig.mk
- https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/arch/arm64/boot/dts/qcom/sdm632-river-common-overlay.dtsi
- https://github.com/msm8953-mainline/linux/pull/239
- https://wiki.nura.eco/wiki/Motorola_Moto_G7_(motorola-river)

### 3.5 mm headset jack: detection only (sound belongs to the audio area)

Effort class: **driver-port**

**Hardware:** Jack and button detection is done by the Cirrus CS47L35 (madera) codec, not a SoC GPIO. Codec `cs47l35@0` on &spi_7 (BLSP2 QUP3, GPIOs 135-138), IRQ GPIO46, reset GPIO68.

`cirrus,accdet` acc@1: micd-detect-debounce 600 ms, micd-ranges for HEADSETHOOK 100, VOICE_ASSIST 150, VOLUME_UP 295, VOLUME_DOWN 1257 ohm; micd-clamp-mode 0x4; gpsw <1 0>.

**Mainline status:** - Mainline has the madera MFD and cs47l35 codec but no madera accessory detection: cs47l35.c has 0 jack/micd references, madera.c only mentions HPDET clamping, and there is no drivers/extcon/extcon-madera.c. arizona-jack.c covers only the older Arizona codecs.
- Downstream has drivers/extcon/extcon-madera.c.
- Val (PR #239): "I can get both cs47l35 and cs35l41 to attach", but routing is unsolved.

**Missing for river:** A port of madera accessory detection (headphone, headset and button detection) to mainline ASoC jack reporting. This depends on the audio area first bringing up CS47L35 over spi_7.

**Effort:** Sizeable: the extcon-madera port plus mainline-style jack integration. Only after the codec works.

**Read-only check:**

```text
- `cat /proc/asound/cards` (none today).
- `grep -i -B1 -A4 jack /proc/bus/input/devices` (none).
```

**Test checklist:**

```text
- [ ] Once audio works: `evtest` on the jack input shows SW_HEADPHONE_INSERT for a plain headphone and SW_HEADPHONE_INSERT + SW_MICROPHONE_INSERT for a headset.
- [ ] Hook, volume-up and volume-down button codes work.
- [ ] Removal is detected.
- [ ] Playback switches routes (PipeWire/UCM).
- [ ] No false detections at boot.
```

**Upstream route:** Linux sound list with the Cirrus maintainers (patches@opensource.cirrus.com), coordinated with the audio area. Kernel AI disclosure applies.

**Sources:** - https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/arch/arm64/boot/dts/qcom/sdm632-river-audio-overlay.dtsi
- https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/drivers/extcon/extcon-madera.c
- https://github.com/torvalds/linux/blob/master/sound/soc/codecs/cs47l35.c
- https://github.com/torvalds/linux/blob/master/sound/soc/codecs/madera.c
- https://github.com/torvalds/linux/blob/master/sound/soc/codecs/arizona-jack.c
- https://github.com/msm8953-mainline/linux/pull/239

### microSD card slot

Effort class: **config-only**

**Hardware:** sdhc_2 at 0x7864900: cd-gpios GPIO133 GPIO_ACTIVE_HIGH (matches the downstream river overlay override `cd-gpios = <&tlmm 133 0x0>`), vmmc L11 2.95 V, vqmmc L12 1.8-2.95 V. The eMMC is sdhc_1 (mmc1, RH64AB 58.2 GiB), so the SD card is mmc0.

**Mainline status:** Works:
- In the river dts at v7.1.3-r0.
- Your dmesg: "sdhci_msm 7864900.mmc: Got CD GPIO"; you measured the card detected.
- Wiki status_sdcard = Y.
- Nura config: MMC_SDHCI_MSM=y, VFAT_FS=y, EXFAT_FS=m.

**Missing for river:** Nothing known; only hot-plug, speed-mode and suspend behaviour are untested.

**Effort:** Done. Verification only.

**Read-only check:**

```text
- `cat /sys/class/mmc_host/mmc0/mmc0:*/type /sys/class/mmc_host/mmc0/mmc0:*/name`
- `lsblk -o NAME,SIZE,FSTYPE /dev/mmcblk0`
- `journalctl -b -k | grep mmc0`
```

**Test checklist:**

```text
- [ ] Hot insert and remove detected (dmesg) without reboot.
- [ ] Read speed: `dd if=/dev/mmcblk0 of=/dev/null bs=4M count=256 iflag=direct` (read-only).
- [ ] UHS mode if the card supports it (`cat /sys/kernel/debug/mmc0/ios`).
- [ ] exFAT and FAT32 mount read-only.
- [ ] Card survives one s2idle suspend/resume.
```

**Upstream route:** Wiki and test-report evidence only.

**Sources:** - https://raw.githubusercontent.com/msm8953-mainline/linux/v7.1.3-r0/arch/arm64/boot/dts/qcom/sdm632-motorola-river.dts
- https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/arch/arm64/boot/dts/qcom/sdm632-river-common-overlay.dtsi
- https://wiki.nura.eco/wiki/Motorola_Moto_G7_(motorola-river)
- \<REPO>/devices/river/logs/2026-12-09-nura-dmesg.txt

### USB-C OTG / host mode (USB storage, keyboards)

Effort class: **config-only**

**Hardware:** PMI632 Type-C port (`&pmi632_typec`, connector power-role "dual", data-role "dual", pd-disable, typec-power-opmode "default") linked to DWC3 usb3 through usb_dwc3_hs. VBUS source `&pmi632_vbus` 500-1000 mA. USB 2.0 only (hsusb_phy).

**Mainline status:** - Configured in the river dts at the tag; qcom_pmic_tcpm is loaded (your module list).
- You measured the role switch in device mode. Wiki status_otg = Y.
- Nura config: USB_DWC3_DUAL_ROLE=y, USB_ROLE_SWITCH=y, TYPEC_QCOM_PMIC=m, USB_STORAGE=m, USB_UAS=m.

**Missing for river:** Test only. Note the 1 A VBUS limit for bus-powered drives or hubs.

**Effort:** Done in the DT. Verify.

**Read-only check:**

```text
- `cat /sys/class/typec/port0/data_role /sys/class/typec/port0/power_role`
- `cat /sys/class/usb_role/*/role`
```

**Test checklist:**

```text
- [ ] SSH over Wi-Fi first: unplugging the PC cable drops USB networking.
- [ ] Plug an OTG adapter with a USB stick: data_role becomes [host], power_role [source], VBUS on.
- [ ] `lsusb` and `lsblk` show the stick; read test.
- [ ] Then a keyboard and a powered hub.
- [ ] Unplug: the role returns to device and USB networking to the PC comes back.
- [ ] Plug in reverse orientation (CC flip).
```

**Upstream route:** Wiki and test-report evidence only (OTG is not recorded for river in your docs).

**Sources:** - https://raw.githubusercontent.com/msm8953-mainline/linux/v7.1.3-r0/arch/arm64/boot/dts/qcom/sdm632-motorola-river.dts
- https://gitlab.nura.eco/nura/pmaports/-/blob/v26.12/device/community/linux-postmarketos-qcom-msm8953/config-postmarketos-qcom-msm8953.aarch64
- https://wiki.nura.eco/wiki/Motorola_Moto_G7_(motorola-river)
- \<REPO>/devices/river/logs/2026-12-09-nura-i2c-modules.txt

### IR blaster / receiver

Effort class: **not-feasible**

**Hardware:** None. The river DT overlays define no IR LED (unlike xiaomi-mido and ysl, which have irled commits in the msm8953-mainline history).

**Mainline status:** N/A. Wiki status_irtx = "-" and status_irrx = "-".

**Missing for river:** Nothing (no hardware).

**Effort:** No hardware.

**Read-only check:**

```text
None needed.
```

**Test checklist:**

```text
- [ ] None. Mark as not present in the test report.
```

**Upstream route:** None.

**Sources:** - https://wiki.nura.eco/wiki/Motorola_Moto_G7_(motorola-river)
- https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/arch/arm64/boot/dts/qcom/sdm632-river-common-overlay.dtsi

### Other: haptics (vibration motor), brief

Effort class: **dts+existing-driver-change**

**Hardware:** Downstream `aw869x_haptic@5B` ("awinic,aw869x_haptic") on i2c_2 at 0x5B: reset PMI632 GPIO8, IRQ PM8953 GPIO5, haptic-context GPIO9. Val's unit has an AW8691.

Alternatives in the same DT: TI DRV2624 at 0x5A (status disabled in the river overlay) and a TPS61280 boost at 0x75. The river base deletes the PMI632 vibrator@5700.

**Mainline status:** - Mainline and msm8953-mainline have aw86927.c (a different family) but no AW869x/AW8695 driver.
- Pending: Griffin Kroah-Hartman (Fairphone) "Input - aw8695: Add driver for AW8695 haptics" v4 (2026-11-19).
- Val's PR #239: "my variant has the AW8691, I've added it to the AW8695 driver but it tries to read the f0 thingy which is apparently absent on this model".
- Wiki status_haptics = N.

**Missing for river:** - The AW8695 driver landing, plus an AW8691 variant tweak (skip or handle the f0 read).
- i2c_2 enablement and the DT node.

**Effort:** Medium-small once the AW8695 driver is merged. Shares the i2c_2 prerequisite with SAR and the CS35L41 amplifier.

**Read-only check:**

```text
`grep -i -A4 -E 'haptic|vibra' /proc/bus/input/devices` (none today).
```

**Test checklist:**

```text
- [ ] After the driver: an input device with FF_RUMBLE appears.
- [ ] `fftest /dev/input/eventN` vibrates.
- [ ] feedbackd/Phosh haptic feedback on keyboard taps.
- [ ] No i2c_2 errors affecting other devices on the bus.
```

**Upstream route:** Test the AW8695 v4 series on river (linux-input) and report the AW8691 f0 behaviour with a Tested-by or a reply, with the kernel's AI disclosure. A variant patch would come afterwards.

**Sources:** - https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/arch/arm64/boot/dts/qcom/sdm632-river-common-overlay.dtsi
- https://patchwork.kernel.org/project/linux-input/patch/20261119-aw8695_haptic_fp4_driver-v4-2-9d107334bdb2@fairphone.com/
- https://github.com/torvalds/linux/tree/master/drivers/input/misc
- https://github.com/msm8953-mainline/linux/pull/239
- https://wiki.nura.eco/wiki/Motorola_Moto_G7_(motorola-river)

### Open questions

- OV12A10 I2C address on river: downstream puts both OV12A10 (main) and S5K4H7 (front) on CCI master 0, and Val's DT already uses cci_i2c0 0x10 for s5k4h7yx. The tissot OV12A10 node is also at 0x10. If river's OV12A10 is at 0x10 too, the two cannot both be described on that bus without a workaround. The address lives in libmmcamera_mot_ov12a10.so; your backups exclude vendor_*, so it could not be verified.
- Does the pending LC898217XC VCM driver also drive river's LC898217XH? The XC and XH register compatibility could not be verified.
- GT24P64B EEPROM: the at24 binding lists giantec,gt24p64a but not gt24p64b; a fallback compatible or a new binding entry may be needed.
- TrustZone-owned GPIOs: the mainline river dts reserves 0-3 and 96-99 (fingerprint SPI), but the downstream `qcom,tz_gpio` node lists 0-3 and 135-138, and 135-138 are spi_7, which carries the CS47L35 audio codec. Which set is really TZ-protected matters for the audio area. Also avoid any GPIO debugfs dumps until this is settled.
- Is there a physical red charging LED on river? Downstream keeps the PMI632 red channel, but spec listings and forums report no notification LED. A visual check is needed.
- Does river's modem firmware expose QMI dynamic SAR to ModemManager (`mmcli -m any --sar-status`)? This decides whether an SX9331 driver would ever have a consumer on Linux.
- Is memshare (needed for modem GPS) in mainline Linux or only in msm8953-mainline? Not verified; only its presence at the v7.1.3-r0 tag was confirmed.
- Do the s5k4h7yx (Luca Weiss, WIP) and s5k5e9 (Vitalii Skorkin) drivers have upstream submission plans? No linux-media postings were found on patchwork.
- Val's DT values to confirm by testing: s5k4h7yx link-frequencies 600 MHz is marked FIXME; s5k5e9 MCLK is 19.2 MHz versus downstream 24 MHz; the rotation values (90 and 270) are not literal copies of Android's mount angles (270 and 90), so check image orientation.
- libcamera's own policy on AI-assisted contributions was not checked; check it before planning any libcamera sensor-helper work.

### Cross-check (takes precedence)

14 claims confirmed, 9 refuted or unverifiable.

- **refuted** (River camera DT (PR #239 commit 4f8f847cb5c6)): Val's DT has s5k4h7yx@10 on cci_i2c0 (reset GPIO132 active-low, data-lanes <1 2 3 4>, link 600 MHz "// FIXME", rotation 90, orientation 0) and s5k5e9@2d on cci_i2c1 (MCLK2 19.2 MHz, reset GPIO129 active-high, 480 MHz, rotation 270, orientation 1), camss vdda-supply = pm8953_s3. The test checklist expects the GPIO50 VANA supply to turn off after the app closes.
  **Correction:** The node values are correct. The power-off test is wrong: the shared fixed regulator vreg_cam_front_wide_vana_2p8 (gpio = <&tlmm 50>, vin-supply = <&pm8953_l22>) is marked regulator-always-on, so GPIO50 VANA never turns off with this DT. Only L23 and L6 can drop. Expect a review request to remove always-on before any upstream river camera DT. The commit also defines pin group cam_sensor_main_default (gpio40/47/35) with no user. Sources: https://github.com/valpackett/linux/commit/4f8f847cb5c6.patch , https://github.com/msm8953-mainline/linux/pull/239

- **refuted** (Camera orientation): Val's rotation values (90 front, 270 aux) are not literal copies of Android's mount angles (270, 90), so orientation needs checking.
  **Correction:** The swap follows the standard convention. libcamera's Android layer computes orientation_ = (360 - *rotation) % 360 (src/android/camera_device.cpp line 362), so Android 270 maps to DT rotation 90 (front) and Android 90 maps to DT rotation 270 (aux). The main OV12A10 (Android MountAngle 90) should therefore get rotation = <270>, which is also what the tissot OV12A10 node uses. A visual check is still worth doing. Source: https://gitlab.freedesktop.org/camera/libcamera/-/raw/master/src/android/camera_device.cpp

- **refuted** (Aux S5K5E9 upstream route): Vitalii Skorkin "also appears as a co-developer on the LC898217XC series".
  **Correction:** Versions v1 through v5 of the LC898217XC series (2025-03-04 to 2026-04-11) carry only "Signed-off-by: Vasiliy Doylov <nekocwd@mainlining.org>". There is no Co-developed-by and no Skorkin anywhere. The researcher probably confused Vitalii with Vasiliy. Source: https://patchwork.kernel.org/api/1.3/patches/14521296/ (also 14335006, 14001331)

- **refuted** (Rear main OV12A10 driver): Hikmah Gumelar's tissot series v5 (2026-11-27) adds ovti,ov12a10 (drivers/media/i2c/ov12a10.c, 770 lines), the msm8953 CAMSS node (6/7) and the gcc csiphy-timer fix (1/7). Its state is changes-requested, and Zapolskiy asked for a 3-byte chip ID, one field per line and CCI interfaces. The test plan says "Capture each mode over 4 lanes, then full-resolution stills".
  **Correction:** The series, the files and the review comments are confirmed. The test plan is not possible with this driver: v5 has a single struct ov12a10_mode default_mode of 1280x720 (hts_def 1440). Probe rejects anything except 4 data lanes, exactly one link frequency of 216000000, and a 24 MHz xvclk. With v5 the river main camera would give 720p only, and 12 MP stills need new mode tables from the author. Patchwork state: the linux-arm-msm copy is "changes-requested", while the linux-media copy (15030011) is "new". v1 to v5 were all posted in 5 days (Nov 23-27). Bryan O'Donoghue reviewed only the commit message of 1/7. The fix is in neither the tag nor mainline gcc-msm8953.c, and Val reports the front and aux cameras work without it. Sources: https://patchwork.kernel.org/api/1.3/patches/15030004/ , https://patchwork.kernel.org/api/1.3/covers/14177462/ , https://patchwork.kernel.org/api/1.3/patches/15030011/comments/ , https://patchwork.kernel.org/api/1.3/patches/15030007/comments/

- **refuted** (Rear main OV12A10 I2C address): River's OV12A10 address could not be verified. If it is 0x10 (as on tissot), it collides with s5k4h7yx@10 on the same cci_i2c0.
  **Correction:** Strong evidence says the address is 0x36. I parsed the sensor slave-info struct of libmmcamera_mot_ov12a10.so in memory, read-only from TheMuppets lineage-23.0. Right after the 32-byte name it has slave_addr 0x006c (8-bit, so 7-bit 0x36), then a second u16 0x0020, then the ID register 0x300b with value 0x1241. That ID is consistent with the 3-byte 0x561241 Zapolskiy asked for. The same parse of libmmcamera_s5k4h7.so gives 0x0020 (7-bit 0x10, ID 0x487b) and of libmmcamera_mot_s5k5e9.so gives 0x005a (7-bit 0x2d, ID 0x559b), both matching Val's working DT. So the main camera most likely sits at cci_i2c0 0x36, with no clash; the 0x20 field may be a fallback SID address. Confirm with a chip-ID read at bring-up. Source: https://raw.githubusercontent.com/TheMuppets/proprietary_vendor_motorola_river/lineage-23.0/proprietary/vendor/lib/libmmcamera_mot_ov12a10.so

- **unverifiable** (Main camera VCM (LC898217XH)): The actuator's address could not be verified, and whether the pending LC898217XC driver handles the XH could not be verified. Effort: unknown.
  **Correction:** New evidence makes compatibility likely; it is still unproven. The .data of libactuator_lc898217xh.so holds maker "onsemi", name "lc898217xh" and i2c_addr 0xe4 (7-bit 0x72), and register 0x84 appears in its params. The XC driver writes its DAC at LC898217XC_DAC_ADDR CCI_REG16(0x84). As a calibration check, libactuator_dw9763.so gives 0x18 (7-bit 0x0c, the usual DW9763 address). The XC binding example is camera-lens@74 ("onnn,lc898217xc", OnePlus 6). The effort class is probably "DT plus a compatible", not unknown. The XC series is stale: v5 was 2026-04-11, Sakari Ailus reviewed it on 2026-04-21, and no v6 has appeared. Sources: https://raw.githubusercontent.com/TheMuppets/proprietary_vendor_motorola_river/lineage-23.0/proprietary/vendor/lib/libactuator_lc898217xh.so , https://patchwork.kernel.org/api/1.3/patches/14521296/ , https://patchwork.kernel.org/api/1.3/patches/14521298/

- **refuted** (Camera userspace (libcamera)): simple.cpp has { "qcom-camss", {}, true }, and there are no sensor property or helper entries for s5k4h7yx/s5k5e9/ov12a10. libcamera's AI policy was not checked; sensor-helper patches are a later upstream route.
  **Correction:** The code facts are confirmed: simple.cpp line 267, and neither camera_sensor_properties.cpp nor camera_sensor_helper.cpp has any s5k* or ov12a10 entry. The policy is now checked. Documentation/contributing.rst says "libcamera does not accept contributions made with generative AI", explicitly including "code, documentation, commit messages, bug reports or any other material used in human-to-human communication, in full or in part" and "AI agents to interact with the project's infrastructure". So libcamera is not a route for this project, and even bug reports there must be entirely the user's own work. Source: https://gitlab.freedesktop.org/camera/libcamera/-/raw/master/Documentation/contributing.rst

- **refuted** (GPS / memshare): Whether memshare is in mainline was not verified. 'memshare not loaded' is a possible GPS blocker.
  **Correction:** Both points are now resolved. Memshare is NOT in mainline: torvalds drivers/soc/qcom has no memshare.c, and mainline msm8953.dtsi has no memshare or gps_mem node. It exists only in msm8953-mainline (memshare.c, memshare_qmi_msg.c, and node memshare_gps: gps@0 using gps@93000000). It is already loaded on the phone: devices/river/logs/2026-12-09-nura-i2c-modules.txt line 56 shows 'qcom_memshare 20480 0', and dmesg line 16 shows gps@93000000 reserved. So the remaining GPS unknowns are engine lock, XTRA and the SIM PIN. Sources: https://github.com/torvalds/linux/tree/master/drivers/soc/qcom , https://raw.githubusercontent.com/torvalds/linux/master/arch/arm64/boot/dts/qcom/msm8953.dtsi , \<REPO>/devices/river/logs/2026-12-09-nura-i2c-modules.txt

- **unverifiable** (Alternate main sensor S5K3L6): libmmcamera_mot_s5k3l6.so is shipped but not listed in camera_config.xml, so it is probably not used on river.
  **Correction:** The vendor tree ships the lib plus a full libchromatix_mot_s5k3l6_* set, which points to a dual-sourced main sensor. Parsing the lib gives slave 0x5a (7-bit 0x2d) and chip ID 0x30c6. camera_config.xml lists only mot_ov12a10, so river's stock config never probes it. Whether some river units have an S5K3L6 cannot be verified. Read the main sensor's chip ID at first bring-up. Source: https://raw.githubusercontent.com/LineageOS/android_device_motorola_river/lineage-23.0/proprietary-files.txt

**Suggested priority:** 1) Before Dec 13, no code needed: run the read-only checks, do the outdoor GPS test (memshare is already loaded; check the SIM PIN, engine lock and XTRA), and write the #5102 report yourself. Mark camera, flash, haptics and fingerprint as not working and NFC/IR as not present on the shipped v26.12 image.
2) Torch/flash: backport Konrad's 3-patch series 1229749 locally, set CONFIG_LEDS_QCOM_FLASH=m, and add an &pmi632_flash child for river (625 mA flash / 100 mA torch, from downstream). This is the cheapest visible daily-use feature. Reply with a Tested-by from SDM632 hardware and the kernel's AI disclosure.
3) Haptics, which matter for daily use (vibration for calls and notifications): first find out whether your unit has an AW8691, AW8695 or DRV2624. That needs i2c_2 enabled, which SAR and the CS35L41 also need. Test AW8695 v4 and/or AW8697 v3, then report the AW8691 f0 behaviour on the list.
4) Front and depth cameras, local build only: cherry-pick b02a266ffad9, 34f57e7c8127, 4f8f847cb5c6 and b4f0fceaa9c9 onto v7.1.3-r0. Do not apply all of PR #239, because its branch carries hundreds of old base commits. This gives a working selfie camera. Nothing here is yours to upstream; ask Luca Weiss and Vitalii Skorkin whether they plan to post to linux-media, and give a Tested-by later.
5) Main OV12A10: test the tissot series (v5 or later) on river at cci_i2c0 0x36, CSIPHY1, 4 lanes, rotation <270>, with fixed regulators on GPIO47 and GPIO35. v5 gives 720p only. A second-device Tested-by is a useful upstream contribution; 12 MP modes are the author's work.
6) VCM: try the LC898217XC v5 driver with an LC898217XH at 0x72 (vendor lib: same register 0x84), plus GT24P64B EEPROM through the at24 fallback, after main-camera images work.
7) Notification LED: do the visual check first, then about 10 lines of LPG DT.
8) Low priority: SX9331 SAR (new IIO driver plus a ModemManager bridge), jack detection (after audio), FM radio.
9) Do not pursue: fingerprint (TrustZone-owned), NFC and IR (no hardware).
Policy gates: Nura, msm8953-mainline and libcamera accept no AI-assisted work (libcamera's ban includes bug reports); the kernel requires disclosure.

**Missed by the first reader:**

- libcamera bans generative-AI contributions outright, including bug reports and any agent use of its lists or forges (Documentation/contributing.rst). The libcamera sensor-helper/properties route has to be dropped or done entirely by hand: https://gitlab.freedesktop.org/camera/libcamera/-/raw/master/Documentation/contributing.rst
- The OV12A10 v5 driver supports exactly one 1280x720 mode at 216 MHz over 4 lanes with a 24 MHz xvclk, so river's main camera would be 720p until the author adds modes. The downstream kernel has no sensor register tables to borrow; they live in the proprietary userspace lib: https://patchwork.kernel.org/api/1.3/patches/15030004/
- OV12A10 address evidence: the vendor libmmcamera_mot_ov12a10.so gives slave 0x6c (7-bit 0x36) and ID register 0x300b = 0x1241. The same parse matches Val's working addresses for s5k4h7 (0x10) and s5k5e9 (0x2d), so no 0x10 clash is expected: https://raw.githubusercontent.com/TheMuppets/proprietary_vendor_motorola_river/lineage-23.0/proprietary/vendor/lib/libmmcamera_mot_ov12a10.so
- LC898217XH evidence: the vendor libactuator_lc898217xh.so gives I2C 0xe4 (7-bit 0x72) and register 0x84, the same DAC register as the LC898217XC driver. The XC series has stalled since its April 2026 v5 and Sakari's review.
- Val's shared GPIO50 VANA regulator is regulator-always-on, so it wastes power and the planned power-off test will fail. It would also need changing before any upstream river camera DT.
- d07c7775ca17 (CCI v2 timing) is only in v7.4-rc1, not in the 7.1.3 Nura kernel, and it depends on follow-up patches that enforce a 37.5 MHz CCI clock. Do not cherry-pick it alone.
- Nura has '# CONFIG_V4L2_FLASH_LED_CLASS is not set' (needed for the sensor flash-leds link) and '# CONFIG_MFD_MADERA is not set' (needed for the codec and jack).
- Nura issue #4043 (xiaomi-daisy) uses PMI8950 (msm8953-xiaomi-common.dtsi includes pmi8950.dtsi), so Konrad's PMI632 series will not fix it. Do not cite it as the same problem.
- A second pending AW869x-family haptics driver exists: AW8697 v3 by Armandas Kvietkus (2026-10-13). Your unit's haptic chip (AW8691, AW8695 or DRV2624) has not been identified yet: https://patchwork.kernel.org/api/1.3/patches/14885600/
- Two S5K5E8 drivers are pending (Hikmah Gumelar's tissot v5, and Tuan Kiet Huynh's v4 from 2026-12-01; tissot's S5K5E8 is also at CCI 0x2d). linux-media reviewers may ask whether S5K5E9 can share a driver. Register compatibility could not be verified.
- River's vendor blobs include libchromatix_ov12a10_ocean_*, which suggests the Moto G7 Power (ocean, also in msm8953-mainline, whose dts has no camera nodes) uses the same OV12A10. River OV12A10 testing may help ocean too. Ocean's hardware itself could not be verified.
- Memshare is msm8953-mainline-only (not in torvalds), so modem GPS on river depends on an out-of-tree driver. qcom_memshare is already loaded on the phone, which rules out the 'memshare not loaded' blocker.
- Wiki status_camera = P describes Val's branch, not the v26.12 kernel. The test report should describe the shipped image.
- docs/roadmap.md says to 'Apply PR #239'. The PR branch lists hundreds of older base commits (2020-2025), so cherry-pick the 4 river camera commits instead. Also update the roadmap: OV12A10 'No driver yet' should become 'v5 on the list, 720p only', and VCM 'Missing' should become 'LC898217XH, XC driver pending, likely compatible'.
- FM radio: GSMArena lists FM radio for the Moto G7, and the downstream sdm632-common enables FM audio features. Mainline drivers/media/radio has no Qualcomm/WCN FM driver. Low priority and needs a wired headset as the antenna.
- A possible dual-sourced main sensor: river's vendor tree ships an S5K3L6 lib plus a full chromatix set (CCI 0x2d, ID 0x30c6). Read the main sensor's chip ID at first bring-up.
- The aux camera is a 5 MP depth/bokeh unit (1.98 mm, f/2.2, fixed focus), not a wide-angle lens. It has low daily value despite being the easiest to bring up.
