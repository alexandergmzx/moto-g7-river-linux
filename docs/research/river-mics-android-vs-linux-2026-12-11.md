# River microphones: Android ground truth against Linux (2026-12-11)

Inputs: the Android harvest `backups/river/2026-12-12-android-harvest-2` (register-write
traces of the three mic recordings m01-m03, idle and capture register dumps, the stock device
tree), the stock vendor files, the river22/river24 kernels and logs, the CS47L35 data sheet
(DS1085F3). Two rounds of independent reading, each conclusion re-checked in a second review.

## What Android does

- All three mics work. Primary = bottom = IN1L (mux A) with MICBIAS2A; secondary = top = IN2L
  with MICBIAS2A and the general-purpose switch (0x2c8=1); tertiary = back = IN2R with MICBIAS2B.
- Capture writes: 0x200=4 then 5 (mic charge pump on), 0x219=816d, 0x21e=0023 or 0032, the input
  enable, then the decimator route ISRC2DEC1/2/4 (0xb40/b48/b58, 0xef5) into SLIMTX1 (0x7c0).
- FLL1 runs from the 32 kHz MCLK2 when idle and is switched to the SLIMbus clock at every stream
  start (playback too), and back afterwards.
- PM8953 GPIO6 is set to "dtest3" (0xc540=2c, 0xc546=80): it feeds the codec's MCLK2 pin
  (stock device tree: `madera_mclk_default`, third entry of the codec's pinctrl-0).

## Ruled out (each refuted in review against traces and source)

- Bias powered before the clock settles: Android does the same.
- Runtime suspend and a stale register cache: FLL1 holds a runtime-PM reference all session.
- The 96 kHz input rate and ISRC2 route, the FLL1 loop gain: digital differences only; Linux's
  FLL1 is locked during capture (river9) and the digital path is bit-exact.
- Mics on other pins: Android records the bottom mic on the same pin Linux samples.
- Supplies and codec GPIOs: no rail differs during capture; no codec GPIO drives a mic switch.

## The lead

The data sheet (4.16.6, 4.19.2): the 32 kHz clock "must be configured and enabled when using
CP2"; Charge Pump 2 supplies LDO2, i.e. MICVDD, the mic bias generators and the analog input
circuits. Linux selects MCLK2 as the 32 kHz source (0x100=0x41, same as Android) but nothing
drives the pin ("Missing MCLK2, requires 32kHz clock" at every boot). Playback is unaffected
(Charge Pump 1). Unproven on hardware: whether dtest3 carries the clock under Linux (no Android
kernel node configures it; presumably the boot chain does).

Caveat on earlier evidence: river22's "bias registers match stock" came from the regmap cache
(debugfs serves non-volatile registers from it); only 0x301 and the IRQ status registers were
real chip reads.

## Next

river25 (`devices/river/approvals/river25.md`): GPIO6 set as on stock, the codec given its MCLK2,
an unattended capture sweep with bias on / other bias / no bias controls.
