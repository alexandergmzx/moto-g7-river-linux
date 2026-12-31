# Moto G7 River wired headset investigation

**Paused on 2026-12-30.** Alexander plans to test the same headset under Android next week. Wait for that result before further hardware tests, cleaning or repair. No Android boot or flash was performed for this comparison.

The XT1962-4 supports four-pole headsets. Stereo and plug detection work on Nura. With this plug seated, the CS47L35 reports an open microphone circuit even with the button held. The mic and button share that circuit. The measurements cannot locate the fault or exclude a Linux initialization difference.

## Android evidence

The last recorded stock build was QPUS30.52-16-2-13. The [Motorola River audio overlay](https://github.com/MotorolaMobilityLLC/kernel-msm/blob/MMI-QPUS30.52-16-2-12/arch/arm64/boot/dts/qcom/sdm632-river-audio-overlay.dtsi#L236-L261) is from the neighboring -12 release. The second Android harvest of 2026-12-12 confirms the configuration on this unit.

- The saved `u0/kernel/fdt.dtb` gives MICD configuration `<0 1 2 0 0>`, clamp mode 4, GPSW `<1 0>` and IN1BR on MICBIAS1B. The upper button thresholds are 100 Ω for KEY_MEDIA, 150 Ω for KEY_VOICECOMMAND, 295 Ω for KEY_VOLUMEUP and 1257 Ω for KEY_VOLUMEDOWN.
- Under `u0/input`, the Headset device at `madera/extcon` advertises these keys and headphone, microphone, line-out and physical insertion switches. The boot interrupt snapshot lists MICDET and both JACKDET edges.
- The audio policy dump includes `AUDIO_DEVICE_IN_WIRED_HEADSET`. The vendor image's `/etc/mixer_paths.xml` selects IN1R mux B, digital volume 128, analog volume 16 and ISRC2DEC4 to SLIMTX1. Actual operation with this accessory on Android remains unverified.

The [downstream Madera driver](https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/lineage-23.0/drivers/extcon/extcon-madera.c) maps bias 2 to MICBIAS1B on CS47L35 and controls detection through registers. No separate firmware request was found in that accessory driver. Codec patches, sequencing, clocks, switches and routing remain possible software differences. Key mapping alone cannot explain an unchanged raw impedance.

## Physical checks

- The [December 27 call](../../devices/river/approvals/river-apps.md#whatsapp-calls-and-a-4-pole-headset-2026-12-27) did not establish which mic was active. Dedicated recordings were near the noise floor at −81 to −82 dBFS.
- The [December 30 meter and laptop tests](../../devices/river/approvals/river-apps.md#the-headsets-microphone-again-2026-12-30) gave 1174 Ω and 730 Ω with opposite meter polarities and 29 Ω pressed. The laptop recorded speech and three interruptions for three presses.
- River detected a sustained short with a three-pole cable and a temporary short during insertion. Its internal clamp also produced a short. Neither proves continuity to the four-pole sleeve when seated. See the [CTIA pinout](https://source.android.com/docs/core/interaction/accessories/headset/plug-headset-spec).
- Six local photos in `build/headset-mic/photos/` show wear and possible residue. The deeper contacts are obscured. Corrosion and spring damage remain unconfirmed. Alexander confirmed full insertion and cleaned the socket.

## Silent X18 measurements

Discard the first prototype's ADC readings. It used downstream enum value 4. The [CS47L35 datasheet, Table 4-77](https://statics.cirrus.com/pubs/proDatasheet/CS47L35_F3.pdf#page=155) specifies mode 4 for headphone detection on MICDET, mode 0 for discrete mic detection and mode 7 for mic ADC. The corrected diagnostic checked MICD_VALID and disabled MICD before reading ADCVAL. Interpret discrete levels only in mode 0.

| Check | Corrected result |
| --- | --- |
| Jack | 0x0029, plug present, clamp released |
| Pump, bias, output switch, GPSW | 0x0005, 0x816d, 0x0032, 0x0001 |
| MICDET1, normal input | Discrete 0x0402, valid with presence clear. ADC 65 three times, difference 0 |
| MICDET2, alternate input | Discrete 0x0007. ADC 0, difference 0 |
| After cleaning | Same readings, including all three MICDET1 samples |
| Button | Four runs spanning the press and a fifth after confirmation it was held. All 15 MICDET1 samples read 65, including those last three |

Register readback confirms the supply settings. Actual voltage at the plug was not measured. The temporary diagnostic unloaded with all checked settings restored. No audio was recorded or played during the impedance tests. Local logs under `build/river-power-audio/` include `probe2.log`, `probe3.log`, `after-cleaning.*`, `button-clean.*` and `button-held.*`.

## Linux work

The installed X18 driver reports Headphone Jack. PulseAudio showed headphone availability unknown. The local candidate under `devices/river/fixes/x19/` adds Headset Mic Jack, requires stable mic detection before KEY_MEDIA, disarms on plug changes and releases the detector after about two seconds without a mic. It shares GPSW with the top mic through DAPM and restores prior pin connections. The candidate ALSA profile preserves call routing and gates headset capture on the new control. Application shortcuts remain unchanged.

Desktop tests passed 84 setup and cleanup cases, busy detector refusal, 20 open/short insertions, 30 button cycles, rapid replacement and removal. All 11 mixer commands matched live controls. The candidate driver and profile remain uninstalled. Real key events, automatic routing, headset recording, suspend and FM coexistence are unverified.

## Android comparison next week

1. Use this phone and headset, preferably on stock Motorola Android. Record build, insertion indication, stereo, mic and button results separately.
2. Separate the headset mic from the phone. Speak close to each in turn, compare with the headset unplugged and check the active input route if possible. Hearing speech alone is inconclusive.
3. Check the center button with a media app and Android input events if available. Record presses and releases. An absent app response alone cannot establish an electrical failure.
4. If Android works, compare its live bias, clamp, GPSW, MICD, clocks and interrupts with Linux. Check capture routing separately from button detection. If both systems fail, try a second known-good CTIA headset or straight-through TRRS extension before replacing the socket. Success with another plug points toward fit. If both fail, investigate the socket, ground and mic path.
