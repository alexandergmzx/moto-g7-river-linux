# River audio plan: first sound soon, then daily use

Status 2026-12-12: done are first sound (M1-M3, river9, 2026-12-11), headphones, three mics (M6, river25), a capped loudspeaker (M7, river26) and the UCM profile installed (M8, no earpiece in it). The earpiece plays (M4, river27) but is not in the profile. M5: everything loads at boot in the daily river29; suspend with the amp is untested. Open: jack detection (M9), calls (M10). Not started: protection firmware (M11). Details in [device.md](../../devices/river/device.md) and the dated logs.

Plan written 2026-12-10. This plan merges three draft plans and two independent reviews. Line references are to `src/linux-msm8953` (branch river-custom) unless marked DS (Motorola's downstream `android_kernel_motorola_sdm632`, lineage-23.0) or LOS (LineageOS `android_device_motorola_river`). DS and LOS references come from the research notes and the plan authors' reading. They were not re-fetched for this merge. Anything marked *unverified* is a guess.

All kernel C, dts and UCM written in the lab for this plan is **LOCAL TEST** material. It stays in the lab unless Alexander decides otherwise (see "What may go upstream").

## Where we are (starting point, 2026-12-10)

Tested on the phone today:
- `spi_7` works from Linux ([log](../../devices/river/logs/2026-12-10-river5-spi7-bus.txt)).
- The SLIMbus controller (NGD) exchanges capabilities with the ADSP, and the seven APR audio services register.
- The CS47L35 answers on SLIMbus with logical address 0x8a ([log](../../devices/river/logs/2026-12-10-river6-slimbus.txt)). It enumerated with no Linux driver touching its reset or supplies, so the board already powers its core (DCVDD).

Already in mainline:
- The full CS47L35 codec driver, including its two SLIMbus DAIs `cs47l35-slim1` and `cs47l35-slim2` (cs47l35.c:1423-1458). They currently use `madera_simple_dai_ops`, which do not set up a SLIMbus stream.
- q6afe SLIMBUS ports with `set_channel_map` (q6afe-dai.c:408, :449, :736).
- A 145-line machine driver that already does the SLIMbus channel-map handshake with q6afe: `sound/soc/qcom/apq8096.c`.

Missing:
- **The Madera SLIMbus stream code ("glue")**: the only real hole for first sound. It is new code, modelled on wcd9335.c's stream handling (wcd9335.c:1715-1792, :1957-2019).
- A river machine driver.
- The NGD `disable_stream` fix. It is in master (099460e42aa8) but not in 7.1.3: locally only `enable_stream` is set (qcom-ngd-ctrl.c:1627), though stream.c:422-423 already calls `disable_stream`.
- Later: a jack driver, SLIMbus voice routing, and UCM.

## Approach in one paragraph

Build one test kernel, **river9** (branch river-test9 from river-test6; river-test8 is already taken), booted from RAM through lk2nd like river6. Every new driver goes in as a module that is blacklisted on the command line. In one phone session you load them one at a time, each with your yes:

1. codec control over SPI;
2. the SLIMbus controller and the ADSP;
3. the sound card;
4. a test tone from the codec's own tone generator;
5. real playback over SLIMbus to the headphone jack.

The first headphone output goes into the PC's line-in and is checked by a small desktop script before anyone wears anything. The earpiece comes next. The loudspeaker (CS35L41 amp, without Motorola's protection firmware) comes last among the outputs, with written limits.

## Milestones

| # | Milestone | Goal | Test on the phone | Pass criterion | Effort |
|---|---|---|---|---|---|
| M0 | Desktop prep | river9 written, built, reviewed | None (optional read-only reads) | Build clean; dtb checked; review says safe to try | 3-4 evenings |
| M1 | Codec control over spi_7 | Madera driver probes the CS47L35 | `modprobe madera_spi`, then hold the codec awake | "CS47L35 silicon revision N"; GPIO 46 interrupt count stays flat | 10 min (same boot as M2-M3) |
| M2 | Sound card plus tone generator | Card exists; codec clocks and output stage work without SLIMbus data | Tone into HPOUT1 at -64 dB total, measured on PC line-in | Card in `aplay -l`; tone seen by the PC script; no FLL lock timeout | 20-30 min |
| M3 | **First sound**: playback over SLIMbus | `aplay` goes ADSP to SLIMbus to codec to headphones | Sine at -20 dBFS, line-in first, then earbuds | Clean sine; second play works; no slim/AFE errors | 20 min; 1-2 desktop rounds if it fails |
| M4 | Earpiece | Quiet tone from the earpiece (codec SPKOUT) | 2 s bursts, phone on the desk | Audible at or below raw volume 104, no thermal warning | 15 min (can join the M3 session) |
| M5 | Survive normal use | No hand-ordered modprobes; stop/start, suspend, codec resets handled | Normal boot, 20 play/stop cycles, suspend/resume, 10 min playback | Sound every time with codec autosuspend back on | 1-2 evenings + 30 min |
| M6 | Microphones | Capture from IN1L, IN2L, IN2R, headset IN1BR | `arecord` per mic | Each mic responds to its own taps; mapping recorded | 1 evening + 30 min |
| M7 | Loudspeaker (CS35L41) | Capped, clean speaker output, amp DSP bypassed | 7a probe only; 7b 2 s bursts at written limits | No `dev_crit` from the amp; ceiling recorded | 1-2 evenings + 1 session |
| M8 | UCM2 and PulseAudio | Usable from Phosh with ceilings enforced | Phosh sound settings, output switching, recording | UI 100 % stays at or below the ceilings; 10 min without xruns | 2-3 evenings |
| M9 | Jack detection and buttons | Automatic headphone switching, headset mic, buttons | Plug/unplug 20 times, buttons | 20/20 correct, no IRQ storm | 1-2 weeks |
| M10 | Voice calls | Two-way call audio | Calls with the SIM | 5 min both ways per output | about 1 week |
| M11 | (optional) Speaker protection firmware | Lift the speaker cap safely | Firmware boots, same level as the M7 ceiling | Firmware runs | unknown |

M1 to M3 (and optionally M4) are a single phone session on one river9 boot.

---

## M0: Desktop prep (no phone)

### Work

1. **Branch.** river-test9 from river-test6. It already has the BAM/NGD nodes, `slim1fa,6360` and the address-query stub.
2. **Config.**
   - `MFD_MADERA=m`, `MFD_MADERA_SPI=m`, `MFD_CS47L35=y`, `SLIMBUS=m`, `SLIM_QCOM_NGD_CTRL=m`.
   - The new card module selects `SND_SOC_CS47L35`, because that option has no prompt (sound/soc/codecs/Kconfig:1118-1120).
   - Leave `SND_SOC_CS35L41_I2C` out until M7.
3. **Backport the NGD `disable_stream` fix** (master 099460e42aa8): about +78 lines in qcom-ngd-ctrl.c and +12 in include/linux/slimbus.h. Fetch only that patch.
4. **Check master** for a fix to the runtime-PM reference that `qcom_slim_ngd_xfer_msg_sync` keeps on success. Locally it takes a reference and returns 0 without dropping it (qcom-ngd-ctrl.c:917-945). Note the answer; the fix itself belongs in M5.
5. **Madera SLIMbus glue** (LOCAL TEST, new file `sound/soc/codecs/madera-slimbus.c`):
   - A `slim_driver` bound to `slim1fa,6360`; binding gets the logical address.
   - The SPI codec node gets a phandle to the SLIMbus device. It is looked up lazily with `bus_find_device_by_of_node(&slimbus_bus, np)` (`slimbus_bus` is exported, core.c:103-110), not downstream's global pointer.
   - New DAI ops for slim1 and slim2:
     - `set_channel_map` and `get_channel_map`;
     - `hw_params`, which first calls `madera_simple_dai_ops.hw_params`, because `madera_hw_params_rate` is `static` (madera.c:2979), then builds a `slim_stream_config` and calls `slim_stream_allocate`;
     - `trigger`, with prepare+enable on start and disable+unprepare on stop (the wcd9335.c pattern).
   - Port and channel numbers come from DS madera-slimbus.c:53-69, :336-415, and are rewritten for the new API:
     - slim1: RX ports 0-1 on channels 144-145, TX ports 8-11 on channels 128-131;
     - slim2: RX ports 4-5, TX ports 12-13.
   - About 25 lines change in cs47l35.c/madera.h, so the two SLIM DAIs (cs47l35.c:1439, :1458) use the new ops.
6. **Machine driver** (LOCAL TEST, `sound/soc/qcom/river-madera.c`):
   - It starts from apq8096.c.
   - It adds Motorola's codec clock setup (DS msm8952-slimbus.c:3313-3394):
     - FLL1 reference is SLIMCLK at 1,536,000 Hz, giving SYSCLK 98.304 MHz (`MADERA_FLL_SRC_SLIMCLK`, madera.h:31);
     - SYSCLK and DSPCLK come from FLL1;
     - one write of `SLIMBUS_FRAMER_REF_GEAR` (0x5E3) = 0x6.
   - The back-end `hw_params` copies the codec channel map to q6afe (channels 144/145), as DS msm8952-slimbus.c:2207-2220 does.
   - The fixup is 48 kHz, 2 channels, S16.
   - Front end MultiMedia1 (q6asm); back ends SLIMBUS_0_RX and, for diagnostics, SLIMBUS_0_TX.
7. **LOCAL TEST dts**:
   - The codec on `&spi_7` (see M1).
   - A new sound node with its own compatible. Do **not** enable msm8953.dtsi's generic `sound_card`, `lpass_codec` or `wcd_codec`: their pins collide with codec reset 68, amp IRQ 63 and amp reset 94.
8. **Desktop check script** (local, about 80 lines of Python, run with `-I`): finds the main frequency and level per channel in a WAV, and cross-correlates a played file against a recording.
9. **Session sheet**: the exact command list for M1-M4, with each yes-point marked.
10. **Build** with `river-ramboot-image.sh`:
    - Command-line blacklist: `qcom_stats, qcom_q6v5_pas, slim_qcom_ngd_ctrl, madera, madera_spi, snd_soc_cs47l35`, the glue, the card module, and `slim_laddr_test` (keep the stub available, not autoloaded).
    - Keep `panic=10`.
    - Copy the image to `artifacts/river/` and record its SHA-256.
11. **Independent review** of the code and the session sheet, as was done for river6.

Optional, in the M1 boot before any modprobe, read-only:
- `sudo cat /sys/kernel/debug/regulator/regulator_summary | grep -E 's4|l6'`;
- `qrtr-lookup`, to see whether the ADSP offers the servreg (PDR) service, which decides the M5 boot-order fix.

### Ported vs new

| Piece | Lines | Origin |
|---|---|---|
| disable_stream backport | about 90 | ported |
| Glue | 300-450 | about 40 from the laddr stub; logic from DS; the rest new |
| Codec hooks | 25-50 | new |
| Machine driver | 200-250 | about 110 from apq8096.c, about 50 from DS clocking; the rest new |
| Kconfig/Makefile | about 20 | new |
| LOCAL TEST dts | about 85 | new |

Total about 600-900 lines, about 350-500 genuinely new. The lower figures from the first draft were judged optimistic.

### Risks

- The backport may need small changes on 7.1.3.
- The q6 modules (q6afe, q6asm, q6routing) must exist in the fork's msm8953 dts and config. Check this on the desktop: *unverified*.

### Alexander

- Read the plan.
- Have a 3.5 mm cable from the phone jack to the PC line-in ready (a TRS plug is fine while micbias is off).
- Approve creating branch river-test9 in the kernel clone.
- Later, approve copying the module folder to the phone. It is a new folder under `/usr/lib/modules/`, undone with one `rm -r`.

---

## M1: Codec control over spi_7

### Work (LOCAL TEST dts, 0 lines of C)

The node is `audio-codec@0` under `&spi_7`:
- `compatible = "cirrus,cs47l35"`; `spi-max-frequency` 1 MHz first, 26 MHz in a later boot (Motorola uses 26 MHz).
- `reset-gpios = <&tlmm 68 GPIO_ACTIVE_HIGH>`; interrupt `<&tlmm 46 IRQ_TYPE_LEVEL_LOW>`.
- `interrupt-controller`, `gpio-controller`.
- TLMM pin states: GPIO 46 as an input with pull-up, 2 mA; GPIO 68 as GPIO, 2 mA, with no output-high in the state.
- Supplies:
  - AVDD, DBVDD1/2 and CPVDD1/2 = `pm8953_l6`;
  - DCVDD and SPKVDD = a `regulator-fixed` placeholder with no voltage and no GPIO.
- **No reference to `pm8953_s4`.** S4 also feeds L4-L7, L16 and L19.
- No clocks, and no PM8953 GPIO6 change.
- Keep `i2c_7` disabled.

### Phone test (one river9 boot, each command its own yes)

1. Stop feedbackd, and stop the PulseAudio daemon for the session (pkill; check with `fuser /dev/snd/*` that nothing holds the card). PulseAudio is the sound server and WirePlumber's audio part is off. Do not disable PulseAudio autospawn permanently, because Phosh relies on it. Never run `alsactl store`.
2. Baseline: `grep -E 'msmgpio|slim|bam' /proc/interrupts`.
3. `sudo modprobe madera_spi`. The codec component module stays blacklisted for now.
4. **Right away** hold the codec awake: `echo on | sudo tee /sys/bus/spi/devices/spi<N>.0/power/control`. The codec autosuspends after 100 ms (madera-core.c:734-735), and each runtime resume hard-resets it through GPIO 68 (madera-core.c:289-311), which knocks it off SLIMbus. Holding it awake before the NGD and ADSP load keeps that variable out of M2-M3.
5. Reads: `dmesg | grep -iE 'cs47l35|madera'`, `/proc/interrupts` twice, 10 s apart.

Do not use a regmap debugfs read to wake the codec. regmap-debugfs.c has no runtime-PM calls, so it returns cached data or fails.

### Pass

- "CS47L35 silicon revision N".
- No "Unknown device ID" and no BOOT_DONE timeout.
- The GPIO 46 count is flat at idle, with no "nobody cared".

### Risks

- An interrupt storm on GPIO 46 if the pull-up is wrong.
- The probe writes the patch table, CLOCK_32K and the IRQ masks. These are volatile.
- The probe's hard reset takes the codec off SLIMbus. That is harmless, because the NGD and ADSP are not loaded yet.

### Alexander

A yes for the boot, the module folder copy, stopping the services, the modprobe and the sysfs write. Watch the screen.

---

## M2: Sound card plus tone generator (no SLIMbus data yet)

### Work

Already built in M0.

### Phone test (same boot, one yes each)

1. `modprobe slimbus dyndbg=+p`, then `slim-qcom-ngd-ctrl`, then `qcom_q6v5_pas` (the river6 order: the NGD must be loaded before the ADSP starts), then the glue. Expect "Rcvd master capability" and a logical address in the log.
2. `modprobe snd_soc_cs47l35`, then the card module. Read `aplay -l` and `amixer -c N controls`.
3. Connect the phone's jack to the PC line-in and start recording on the PC. Nobody wears anything.
4. One yes for the whole amixer block, with exact values shown before the run:
   - 'HPOUT1L Input 1 Volume' and 'HPOUT1R Input 1 Volume' at their minimum (-32 dB, madera.c:1615);
   - 'HPOUT1 Digital Volume' 64 (-32 dB; the scale is -64 dB + 0.5 dB per step, madera.c:1606);
   - 'HPOUT1 Digital Switch' on;
   - then 'HPOUT1L Input 1' and 'HPOUT1R Input 1' = 'Tone Generator 1'.
5. Stop by setting the inputs back to None. Run the desktop script on the recording.

### Pass

- The card is listed.
- The PC script finds the tone in both channels. Record the frequency it reports; the generator's fixed frequency is *unverified*.
- No "FLL1: Timed out waiting for lock" in dmesg.

### Risks

- The tone generator gives a full-scale square wave. The -64 dB total and the line-in cable cover that.
- The tone needs SYSCLK (cs47l35.c:1115), which here comes from FLL1 on SLIMCLK. If the SLIMbus clock is paused while no channel is active, the FLL will not lock (*unverified*). That only costs this test: go on to M3, where a stream keeps the clock running.
- No jack driver is needed: `out_clamp` defaults to true (madera.c:474-475), and `madera_hp_ev` only forces the output off when the clamp is false (madera.c:2441-2443).

### Alexander

Yeses as listed; plug in the cable; watch the PC recording.

---

## M3: First sound, playback over SLIMbus

### Phone test (same boot)

1. One amixer yes:
   - 'SLIMBUS_0_RX Audio Mixer MultiMedia1' on;
   - 'HPOUT1L Input 1' = SLIMRX1, 'HPOUT1R Input 1' = SLIMRX2, input volumes 0 dB (raw 32);
   - 'HPOUT1 Digital Volume' 48 (-40 dB).
2. One yes: `aplay -D hw:N,0` of a 997 Hz stereo sine at -20 dBFS, 48 kHz S16, 5 s, recorded on the PC.
3. Step 'HPOUT1 Digital Volume' up 48, 60, 72, 84, 96, 108, 120, about +6 dB per step, each recorded on the PC. Never set any raw output volume above 128 (0 dB); the control goes up to +31.5 dB.
4. Only after the PC shows clean, rising levels: earbuds resting loosely, not inserted, at 48. Never wear them while loading modules, changing routes or starting and stopping streams.
5. Play a second and a third time. This checks that `disable_stream` and unprepare work.
6. Reads:
   - `dmesg`;
   - `/proc/asound/cardN/pcm0p/sub0/status` during playback;
   - NGD and BAM interrupt counts;
   - codec registers 0x5F5 and 0x5F7 (SLIMbus RX enable and port status) through regmap debugfs, single registers, while the codec is held awake.

### Pass

- The PC sees the sine in both channels, level rising about 6 dB per step, no clipping at 120, no thump bigger than the tone at start or stop.
- `aplay` exits 0 with no "TX timed out", slim or AFE errors.
- The PCM status shows RUNNING with a moving `hw_ptr`.
- Replays work.

### If PCM is silent but M2's tone worked (diagnostic ladder, each step its own yes)

1. Read the SLIMBUS_RATES registers 0x5E5-0x5EC. Neither mainline nor Motorola writes them, so their defaults may not suit 48 kHz (*unverified*).
2. Tone into capture: 'SLIMTX1 Input 1' = 'Tone Generator 1', `arecord` from SLIMBUS_0_TX, then check it with the desktop script. A capture stream keeps the bus clock running, and SLIMTX needs SLIMBUSCLK (cs47l35.c:1050-1055).
3. Loopback: 'SLIMTX1 Input 1' = SLIMRX1, with `aplay` and `arecord` at the same time; check the correlation on the desktop. This tells "data never arrives" from "it arrives but the output path is wrong".

Then reboot and do one or two desktop rounds.

### Optional last step (design evidence for M5)

Set the codec's power/control back to `auto`, wait 1 s, then set it to `on` again. Record whether the NGD logs the device going down and up, and whether a new address query (the stub) gets a valid address. Do not suspend the phone in this boot: the address-query stub keeps the bus powered until reboot.

### Risks

- Port numbering under mainline's stream code should match downstream, because the NGD sends the same user-level CONNECT messages (qcom-ngd-ctrl.c:821-844). *Unverified* on the phone.
- The ADSP's AFE may refuse SLIMBUS_0_RX without calibration, or with q6afe's default SLIMbus device id. It works on db820c; *unverified* on msm8953.
- If the ADSP crashes, remoteproc recovery may kick in. If in doubt, reboot. Never stop or restart the ADSP by hand without its own yes: it also sends events to the modem and Wi-Fi.

### Alexander

Yeses; listening; deciding whether to stay for diagnostics or reboot.

---

## M4: Earpiece (codec SPKOUT, class-D)

### Precondition

M1 proved the GPIO 46 interrupt works. The codec's speaker thermal warning and shutdown depend on it (madera.c:277-327).

### Work

Mixer only:
- 'SPKOUT Input 1' = SLIMRX1, 'Speaker Digital Switch' on (as in the LOS handset path, mixer_paths.xml:784-789).
- Optional: 'Noise Gate Switch' (cs47l35.c:367) to cut hiss.

This applies if the unit is a production/DVT1B board. On an EVT board the earpiece is on EPOUT instead. The board revision is open (see unknowns); with the wrong output you only get silence.

### Phone test

- Phone on the desk, listening at about 10 cm.
- 2 s bursts of a -20 dBFS 997 Hz sine at 'Speaker Digital Volume' 48, 60, 72, 84, 96, 104.
- After each burst: `dmesg | grep -iE 'thermal|madera'` and the GPIO 46 count.

### Pass

Audible at or below 104 (-12 dB), with no distortion or thermal warning. If it is silent at 104, stop and check the routing; do not go louder.

### Risks

SPKOUT can deliver far more power than an earpiece takes. The 104 ceiling and the short bursts keep the average power tiny.

### Alexander

Listening; a yes per amixer block.

---

## M5: Survive normal use

### Work

1. **Boot order.** The NGD must see the ADSP start (qcom-ngd-ctrl.c:1468-1488).
   - Short term: a modprobe.d line `softdep qcom_q6v5_pas pre: slim_qcom_ngd_ctrl`. This is a phone file and needs a yes.
   - Long term: an msm8953 pd-mapper entry, if `qrtr-lookup` shows servreg on the ADSP. qcom_pd_mapper.c has none for msm8953 today.
2. **Codec resets.** Use the M3 evidence:
   - either the glue holds a runtime-PM reference on the Madera device while a stream is open;
   - or it handles `device_status` (include/linux/slimbus.h:89-90) and queries the address again after the codec re-enumerates.

   Then drop the power/control hack.
3. **NGD leak.** Fix the NGD runtime-PM reference leak, or take master's fix if one exists, so the controller can sleep.
4. **32 kHz MCLK2.**
   - A PM8953 GPIO6 pinctrl state with function `dtest3` (supported, pinctrl-spmi-gpio.c:137, :224) and `clocks = <&sleep_clk>`, `clock-names = "mclk2"`.
   - A DAPM supply in the machine driver that runs FLL1 from MCLK2 when idle and from SLIMCLK while streaming, as downstream does (DS msm8952-slimbus.c:3221-3262).
   - Prove it by FLL lock before relying on it. That dtest3 carries the 32 kHz clock is an inference.

### Size

60-120 lines of C, about 15 dts lines, one modprobe.d file.

### Phone test

Normal boot without the debug order. Then:
- 20 play/stop cycles;
- suspend, resume, play;
- 10 min of playback without xruns;
- optional and separately approved: one ADSP restart with the phone idle.

### Pass

Sound every time; codec autosuspend back on; no FLL lock timeouts; NGD interrupts quiet when idle.

### Risks

- The PMIC GPIO6 change is a register write. It is volatile, but whether it survives a warm reboot is *unverified*. If the FLL does not lock, stop: no further PMIC guessing.
- An ADSP restart affects the modem and Wi-Fi.

---

## M6: Microphones

### Work

- dts: `cirrus,inmode` with only IN1BR single-ended; micbias 2600 mV; micbias routing as DS sdm632-river-audio-overlay.dtsi:368-373.
- Machine driver: a SLIMBUS_0_TX back end (the glue's TX side already exists).
- Route IN1L straight to SLIMTX1 first. Stock goes through ISRC2DEC (LOS mixer_paths.xml:748-760); add that later only if needed.

### Size

20-40 lines of C, about 30 dts lines.

### Phone test

`arecord` 5 s from each input (IN1L, IN2L, IN2R, headset IN1BR): once in silence, once while tapping near each mic opening. Compare RMS on the desktop.

### Pass

Each input rises clearly when its own mic is tapped. The mapping is recorded, because a "rev 05" comment hints at variants.

### Risk

Very low; there is no output involved.

---

## M7: Loudspeaker (CS35L41), last of the outputs

### 7a, probe only (no audio, no boost)

- dts on `&i2c_2` at 0x40:
  - reset `<&tlmm 94>`, IRQ `<&tlmm 63 IRQ_TYPE_LEVEL_LOW>` with pull-ups;
  - `cirrus,gpio2-src-select = <4>`, `cirrus,asp-sdout-hiz = <1>`;
  - boost peak 4500 mA, inductor 1000 nH, capacitor 15 uF, **copied exactly** from DS audio-overlay:129-153;
  - VA and VP as placeholder regulators.
- No firmware files.
- Test: `modprobe snd-soc-cs35l41-i2c`, read dmesg, watch GPIO 63 for 60 s.
- Pass: ID and revision printed; no OTP or boost errors; GPIO 63 quiet; no trouble on the other i2c_2 devices (haptics 0x5B, SAR 0x28, TPS61280 0x75).
- No i2c bus scans.

### 7b, sound with written limits

The machine driver gets a codec-to-codec link from `cs47l35-aif1` to `cs35l41-pcm`:
- I2S with the codec as clock master;
- 48 kHz, 2 channels, S16, SCLK 1.536 MHz;
- name prefix 'SPK'.

This is ported from DS msm8952-dai-links.c:302-367 and :530-547 (about 80-100 lines of C, 40 dts lines).

Route: SLIMRX1 into LHPF1, set as a high-pass at about 400 Hz ('LHPF1 Mode', cs47l35.c:309), then into 'AIF1TX1 Input 1'. Stock routes SLIMRX1 straight in (LOS mixer_paths.xml:763-770). The high-pass keeps bass and cone excursion away from an unprotected speaker.

Starting limits (one yes for the set):
- 'SPK PCM Source' = ASP (the default, cs35l41-lib.c:39), never DSP;
- 'SPK Analog PCM Volume' 0 (0.5 dB; 0.5 dB + 1 dB per step, cs35l41.c:171);
- 'SPK Digital PCM Volume' at -30 dB;
- 'AIF1TX1 Input 1 Volume' 0 dB;
- 2 s bursts of a 997 Hz sine at -20 dBFS.

Mainline's controls are 'Analog PCM Volume' and 'Digital PCM Volume' (cs35l41.c:330-332), with the card's prefix. 'SPK AMP PCM Gain' is Motorola's name. Whether stock's value 18 is the same register is *unverified*.

Step-up rule:
1. Raise the digital volume +6 dB per step, up to 0 dB.
2. Then raise the analog gain, never above 8 (at least 10 dB under stock).
3. Then music for at most 2 minutes.

Feel the back near the speaker after each step. **Any `dev_crit` line from the amp ends the session.** These cover amp short, over-temperature, boost over- and under-voltage, and the LBST error (cs35l41.c:427-461).

Pass: a clean tone, no amp errors, no GPIO 63 storm, no warmth. The ceiling reached is recorded for UCM.

Risk: there is no speaker-protection firmware (stock always uses it, LOS mixer_paths.xml:767). The real VA/VP rails and the speaker's rating are unknown.

Alexander: present at the desk for the whole session; approves the limits and each step.

---

## M8: UCM2 and PulseAudio

### Work

- The rest of the card: front ends MultiMedia1/2; a SLIMBUS_5_RX back end on `cs47l35-slim2` for headphones through ISRC2 as stock does (LOS mixer_paths.xml:809-819, DS dai-links.c:369-510).
- A UCM2 profile, HiFi verb, with these devices and ceilings:
  - Speaker: the M7 ceiling, LHPF kept on;
  - Earpiece: 104;
  - Headphones: 120;
  - Mic1, Mic2, Headset Mic.
- Use PlaybackVolume and PlaybackMixerElem so that 100 % in the UI equals the ceiling.
- Test from an `ALSA_CONFIG_UCM2` directory first, then install. Installing on the phone is a file change and needs a yes.
- Let PulseAudio and feedbackd run again only after the ceilings exist. PulseAudio is the sound server; WirePlumber's audio part is off. Do not disable PulseAudio autospawn, because Phosh relies on it.

### Size

About 100 lines of C, 200-300 lines of UCM.

### Phone test

- `alsaucm -c <card> list _verbs`;
- Phosh sound settings at 50 % and 100 %, with `amixer` confirming the ceilings;
- recording in an app;
- 10 min with no xruns;
- suspend and resume once.

### Pass

All outputs and inputs work from Phosh, and no control goes past its ceiling.

### Alexander

The UCM meant for submission is written by Alexander (see below). The lab's test version is local only.

---

## M9: Headset jack detection and buttons

### Work

- Needs MCLK2 from M5.
- Port Cirrus's out-of-tree `madera-jack.c` (CirrusLogic/linux-drivers, branch v6.6-madera-peart). Two plans cite 2,514 lines; it was not fetched for this merge.
- Machine-driver jack with KEY_PLAYPAUSE, KEY_VOICECOMMAND, KEY_VOLUMEUP and KEY_VOLUMEDOWN (sdm845.c:253-287 pattern).
- River's values from DS audio-overlay:236-261: JD1, micd-clamp-mode 0x4, micd-configs `<0 1 2 0 0>`, four button ranges.
- UCM gets JackControl.

### Size

About 2,500 lines ported (keep Cirrus's authorship), 100-200 lines of adaptation, about 30 dts lines.

### Test

`evtest`; plug and unplug 20 times; each button. Measure on the PC line-in that a plug-in never jumps above the headphone ceiling.

### Risks

- The meanings of the bias and gpsw values are *unverified* without the datasheet.
- HPDET can turn the clamp off if it misreads the impedance.
- If Cirrus says they will upstream it themselves, wait instead of porting.

---

## M10: Voice calls (needs the SIM)

### Work

- q6voice-dai's mixers list MI2S ports only (q6voice-dai.c:191-247), so SLIMBUS_0_RX/TX entries must be added there.
- q6routing has no voice entries at all.
- The generic port setter `q6voice_set_port` exists (q6voice.c:252-259).
- Add the voice front-end link in the machine driver and a UCM VoiceCall verb (earpiece ceiling 104).
- Check that Nura's q6voiced and callaudiod work with the new card.

### Size

40-80 lines of C, about 80 lines of UCM.

### Test

A call to a known number: both directions on earpiece, speaker and headset, plus mute.

### Risks

- No ACDB calibration, so echo on speakerphone is likely.
- ADSP voice gains add to the codec volume, so start the earpiece low.
- q6voice is fork-only code: any change for msm8953-mainline must be written by Alexander.

---

## M11 (optional, later): Speaker protection firmware

- Use the `cs35l41-dsp1-spk-prot` files from the phone's own vendor partition, read-only.
- The calibration may live in Android-side storage, possibly persist. Read it **from the existing backups only; never write persist**.
- Work out how mainline wm_adsp names the files on a device-tree system.
- The firmware licence keeps it local.
- Test at the M7 ceiling first, and raise the cap only after it runs.
- Effort is unknown.

---

## Hardware-safety limits (apply to every milestone)

**Boots and partitions**
- RAM boot only through lk2nd with `panic=10`. Nothing is flashed, and no partition is written. Persist is read from backups only.
- Each boot, module-folder copy, modprobe, amixer block, sysfs write and installed file is shown as an exact command and gets its own yes.
- River rules: never `set_active`; hold only Volume Down to reach lk2nd.

**Supplies**
- Never put `pm8953_s4` in a codec node, and never add a voltage to S4: it feeds L4-L7, L16 and L19.
- DCVDD and SPKVDD use a placeholder regulator. The madera driver only enables DCVDD and never sets a voltage.

**Pins and buses**
- Keep the generic msm8953 sound card, lpass_codec and wcd_codec disabled (pins 68, 63, 94 collide).
- Never touch GPIO 0-3 or 96-99. No GPIO or pinctrl debugfs dumps.
- No scans on the shared `i2c_2`. `i2c_7` stays disabled.

**Interrupts and the ADSP**
- Check `/proc/interrupts` before and after each step for GPIO 46, GPIO 63, the NGD (SPI 163) and BAM (SPI 180). A climbing idle count or "nobody cared" means stop.
- Load the NGD before the ADSP. No manual ADSP stop or restart without its own yes.

**Hearing**
- The first run of any headphone path goes into the PC line-in.
- Earbuds only after the PC measurement, starting at -40 dB, never above raw 120.
- Never wear them during module loads, route changes, or stream start or stop.
- No raw output volume above 128 in tests.

**Earpiece**
- GPIO 46 IRQ proven first; start at 48; ceiling 104; 2 s bursts; phone on the desk.

**Speaker**
- Probe-only step first; ASP source; LHPF high-pass at about 400 Hz; analog gain at most 8.
- Boost values copied exactly; stop on any `dev_crit`.

**Userspace**
- PulseAudio (stopped for the session, autospawn left on because Phosh relies on it) and feedbackd stay stopped until the UCM ceilings exist. WirePlumber's audio part is off. No `alsactl store`.

**Power**
- The address-query stub keeps the bus powered until reboot: no sleep-current measurements and no suspend in those boots.

**After each session**
- Reboot into the installed default kernel (river29 since 2026-12-12; Nura's own kernel is the third lk2nd entry).
- Redact the logs with `scripts/redact.sh` into `devices/river/logs/`, update `device.md`, and commit.

---

## What may go upstream, and who must write it

| Piece | Destination | Who writes it |
|---|---|---|
| Madera SLIMbus glue, cs47l35 hooks, binding phandle property | linux-sound (Mark Brown; Cirrus via patches@opensource.cirrus.com) | AI-assisted code allowed only with disclosure and Alexander's own Signed-off-by, after he understands every line. Commit messages and mails are Alexander's. **First** Alexander asks Cirrus, in his own words, whether they have Madera SLIMbus or jack code and what property name they want. Do not post before an answer or 2-3 weeks of silence. |
| River machine driver plus compatible (qcom,sm8250.yaml family) | qcom ASoC (Srinivas Kandagatla) | Same as above (disclosure, Alexander signs off). |
| NGD runtime-PM leak fix, msm8953 pd-mapper entry (if valid) | linux-arm-msm / SLIMbus | Same as above; only after checking master. |
| NGD disable_stream | Already in master (099460e42aa8) | Nothing to write. msm8953-mainline gets it on rebase, or Alexander asks barni2000 for a cherry-pick in his own words. |
| msm8953.dtsi SLIMbus BAM/NGD nodes, river codec/amp/card/pin nodes, q6voice SLIMbus ports | msm8953-mainline/linux | **Alexander alone, no AI.** He writes them from the verified value tables in the research notes and the logs. The LOCAL TEST dts is reference only. The mainline river board dts is coordinated with Val Packett. |
| Generic C into the fork | msm8953-mainline | Only as FROMLIST picks after list posting; ask barni2000 first. |
| UCM2 profile | msm8953-mainline/alsa-ucm-conf or alsa-ucm-conf | **Alexander alone** (treat it as no-AI; alsa-ucm-conf's own policy is unchecked). |
| Kernel config symbols, softdep file, UCM package bump | Nura pmaports | **Alexander alone, no AI**, including MR text and wiki. |
| Madera jack port | linux-sound | Best done by Cirrus. If Alexander ports it, keep Cirrus authorship and disclose AI help. |
| Speaker firmware and calibration | Nowhere | Stays local (licence). |

AI assistance in this repo covers research, LOCAL TEST code, tests and notes only. No drafting of commit messages, mails, MR, issue or wiki text for Nura or msm8953-mainline.

Not usable as a source for anything submitted: Motorola's madera-slimbus.c (facts only), and any AI-co-authored SLIMbus patches from other forks.

---

## Open unknowns

1. Does the SLIMbus clock run, and reach the FLL as SLIMCLK, with no active channel? This affects only the M2 tone.
2. Are the port and channel numbers right under mainline's stream code (slim1 RX 0-1 / 144-145, TX 8-11 / 128-131; slim2 RX 4-5, TX 12-13)? Does the codec really need no port register writes, since Motorola's glue writes none?
3. Do the SLIMBUS_RATES registers 0x5E5-0x5EC need setting for 48 kHz?
4. Does the msm8953 ADSP start the SLIMBUS_0 AFE ports without ACDB, with q6afe's default device id?
5. After a Madera hard reset, does the codec come back with the same logical address, and does the NGD notice? (M3 optional step.)
6. Does the disable_stream backport apply cleanly? Does master fix the NGD sync-transfer reference leak?
7. Does the ADSP offer servreg, which would make a pd-mapper entry for msm8953 the proper boot-order fix?
8. Does PM8953 GPIO6 `dtest3` carry the 32.768 kHz clock? Does the PMIC GPIO state survive a warm reboot?
9. Which board revision is this XT1962-4: production/DVT1B (earpiece on SPKOUT) or EVT (EPOUT)? The read is `fastboot getvar all` in Motorola's fastboot. It needs a reboot there, and the output must be redacted (it carries the serial). Answered 2026-12-12 (river27): the earpiece plays on SPKOUT (cap 104), the production/DVT1B layout.
10. What really feeds DCVDD, and what is S4's voltage under mainline?
11. CS35L41: what are the real VA/VP rails, is stock 'SPK AMP PCM Gain' the same register as 'Analog PCM Volume', and what is the speaker's power rating?
12. Mic-to-input mapping on this unit. Answered 2026-12-12 (moderate confidence): bottom = IN1L, top = IN2L, back = IN2R.
13. madera-jack.c size and adaptation effort; the meaning of micd-configs bias 2 and gpsw.
14. Do q6voiced and callaudiod work with a SLIMbus voice back end, and how bad is the echo without calibration?
15. Are the q6afe, q6asm and q6routing nodes and config present in the fork's msm8953 build? (Desktop check in M0.)
16. Policies: alsa-ucm-conf on AI help; whether Cirrus or Mark Brown have rules beyond the kernel-wide disclosure rule.
17. How much do the held power votes (address-query leak, power/control=on) cost in sleep current before M5?

## Decisions for Alexander

- **How should the first headphone output be checked?** Options: (a) Phone jack cabled into the PC's line-in, checked by a desktop script before anyone listens; (b) Earbuds resting on the desk at -40 dB, no cable; (c) Earpiece first, no headphones Recommendation: (a), if you have a 3.5 mm cable and a PC line-in or USB sound card. It is the only output that can be measured before anyone listens, and it rules out a full-scale surprise. If not, (b) with the same volume steps, never worn during loads or route changes. Outcome: (a), PC line-in, 2026-12-11.
- **Do you approve the river9 shape: one RAM-boot kernel, every new driver a blacklisted module loaded one at a time, the codec held awake by a sysfs write right after it loads, and DCVDD/SPKVDD on a placeholder regulator (never S4)?** Options: (a) Yes, the single river9 session covers M1-M3 (and optionally M4); (b) Separate kernels per step Recommendation: (a). It is the river6 method that already worked: stop at the first failure, with each risky step tied to a command you approve. (b) costs about three sessions for the same evidence. Outcome: (a), approved and run 2026-12-11 ([sheet](../../devices/river/approvals/river9.md)).
- **Is a capped loudspeaker without Motorola's protection firmware acceptable, first for testing and later for daily use?** Options: (a) No speaker until the protection firmware runs (M11); (b) Capped: ASP source, ~400 Hz high-pass, analog gain at most 8, ceiling in UCM; (c) Stock gains without protection Recommendation: (b), never (c). The cap makes it quieter than stock. Whether that loudness is enough for daily use is your call after M7. M11 can lift the cap later. Outcome: (b), capped, in daily use since 2026-12-12.
- **Will you email Cirrus (patches@opensource.cirrus.com) now, in your own words, to ask whether they have Madera SLIMbus or madera-jack code queued, and which property name they want for the codec-to-SLIMbus link?** Options: (a) Send now and keep testing locally meanwhile; (b) Wait until local first sound works; (c) Skip Recommendation: (a). It costs nothing, the answer may save the jack port or reshape the glue, and nothing should be posted upstream before an answer or 2-3 weeks of silence. It cannot be AI-drafted. Outcome: not recorded; still open.
- **Who writes the dts and UCM that may be submitted?** Options: (a) AI-assisted LOCAL TEST versions now, and you rewrite them later; (b) You write them from the start, from the verified value tables, and they are reviewed against the sources Recommendation: Throwaway LOCAL TEST nodes for river9 (speed), then (b) once the layout settles (from M5/M8 on). msm8953-mainline and pmaports take no AI-assisted work, so writing them once saves a second round of testing. Outcome: not recorded; still open.
- **Do you want the optional reads in the next session?** Options: (a) Read-only in Linux at the start of the river9 boot: regulator_summary (S4/L6) and qrtr-lookup (servreg); (b) Also the board revision via fastboot getvar all in Motorola's fastboot (an extra reboot; output must be redacted); (c) Neither Recommendation: (a) now. It costs a minute and settles the S4 question and the boot-order fix. (b) only before M4 if the earpiece is silent on SPKOUT. Outcome: not recorded; still open (the earpiece played on SPKOUT, so (b) is no longer needed).

## How this plan was made

Three independent plans (fastest to first sound, safety first, upstream-shaped), scored in two reviews (correctness against the kernel tree and downstream sources; risk and practicality for this lab), merged from the top-scoring one with the others' best ideas and every factual correction the reviews found. Local planning notes, not text for submission.

