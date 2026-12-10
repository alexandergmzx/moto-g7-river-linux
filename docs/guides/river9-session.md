# River9 session sheet: first sound (audio plan M1-M3, optional M4)

Written 2026-12-10 with the river9 build; corrected the same day after an
independent review of the sheet (alsa-utils presence checked, exit status capture, absolute
paths and the hashed module archive, the hearing rule for earbuds, the loopback criterion,
the GPIO 46 gate). Plan: [audio-plan.md](audio-plan.md).
Desktop commands run from the repo root; phone commands over `ssh user@172.16.42.1` (with the usual key options).

```text
RIVER9 SESSION SHEET (audio plan M1-M3, optional M4). Release 7.1.3-river9-g05910d14dcb7. Image artifacts/river/river9/ramboot-7.1.3-river9-g05910d14dcb7.img, sha256 3caf577222d60c50e3fdeba03739dc0e0430960a328e7c8813ad2aea5a68c3bb.

[YES] = run only after Alexander's yes for that one command or block. Everything else is a read. Phone commands run in `ssh user@172.16.42.1` (add your usual key option). Stop conditions for every step:
- an unexpected reset;
- a climbing idle count on GPIO 46 or IRQ 163 (NGD) / 180 (BAM), or "nobody cared";
- any dev_crit;
- battery under 3.6 V at rest.
On any stop: reboot.

0. DESKTOP PREP (done 2026-12-10)
 0.1 Boot image, module archive (owner root), kernel, dtb, config and both test tones are in
     artifacts/river/river9/ with sums in artifacts/SHA256SUMS. scripts/wavcheck.py is the desktop check.
 0.2 alsa-utils (aplay, arecord, amixer), pipewire and wireplumber are installed on the phone
     (checked read-only 2026-12-10).
 0.3 Have ready: the 3.5 mm cable from phone jack to PC line-in; a recorder at 48 kHz stereo
     (e.g. `arecord -D <pc line-in> -f S16_LE -r 48000 -c 2 <file>.wav`); line-in gain fixed for
     the whole session. Nobody wears anything.

1. BOOT
 1.1 [YES] scp artifacts/river/river9/modules-7.1.3-river9-g05910d14dcb7.tar user@172.16.42.1:/tmp/ ; then on the phone:
     check its sha256 against artifacts/SHA256SUMS, `sudo tar -C /usr/lib/modules --no-same-owner -xf /tmp/modules-7.1.3-river9-g05910d14dcb7.tar`,
     rm the tar (new folder; undo: sudo rm -r /usr/lib/modules/7.1.3-river9-g05910d14dcb7)
 1.2 [YES] scp artifacts/river/river9/sine997_-20dBFS_48k_s16_5s.wav artifacts/river/river9/sine997_-20dBFS_48k_s16_2s.wav user@172.16.42.1:/tmp/ (tmpfs only)
 1.3 [YES] on the phone: sudo reboot bootloader. [YES] fastboot boot artifacts/river/lk2nd-forcefastboot/lk2nd-23.1-forcefastboot-msm8953.img. Read: fastboot getvar lk2nd:version must answer 23.1…. Release all keys. [YES] fastboot boot artifacts/river/river9/ramboot-7.1.3-river9-g05910d14dcb7.img
 1.4 Reads:
  - uname -r = 7.1.3-river9-g05910d14dcb7.
  - cat /proc/cmdline shows the 15-module blacklist and panic=10.
  - cat /sys/class/power_supply/*/voltage_now (≥3.6 V).
  - lsmod | grep -E 'madera|cs47|slim|q6v5_pas' must be EMPTY.
  - ls /sys/bus/spi/devices shows spi0.0.
  - dmesg | grep -iE 'spi|cs47|madera' shows no codec probe.
 1.5 Optional reads (plan): sudo cat /sys/kernel/debug/regulator/regulator_summary | grep -E 's4|l6'; qrtr-lookup (only after step 3.3).
 1.6 Read: systemctl --user list-units --all | grep -Ei 'pipewire|wireplumber|feedbackd' (unit names unverified).
 1.7 [YES] systemctl --user stop pipewire-pulse.socket pipewire.socket pipewire-pulse.service pipewire.service wireplumber.service feedbackd.service (use the exact names from 1.6). Never run alsactl store.
 1.8 Baseline read: grep -E 'msmgpio|slim|bam' /proc/interrupts > /tmp/irq0.txt; cat /tmp/irq0.txt

2. M1: CODEC CONTROL OVER spi_7
 2.1 [YES] sudo modprobe irq_madera && sudo modprobe pinctrl_madera (drivers only; no hardware effect until the codec device exists; they have no alias, so they must be loaded by name).
 2.2 [YES] sudo modprobe madera_spi (loads madera too; hard-resets the codec through GPIO 68, enables L6 and the placeholder, and requests the GPIO 46 IRQ).
 2.3 [YES, right after 2.2] echo on | sudo tee /sys/bus/spi/devices/spi0.0/power/control. This holds the codec awake; autosuspend is 100 ms and each resume hard-resets it.
 2.4 Reads: dmesg | grep -iE 'cs47l35|madera'; grep -E 'msmgpio|slim|bam' /proc/interrupts; sleep 10; the same grep again.
 PASS M1:
  - "cs47l35 … CS47L35 silicon revision N" (madera-core.c prints "%s silicon revision %d").
  - No "Unknown device ID", no BOOT_DONE timeout.
  - The GPIO 46 count is the same in both reads; no "nobody cared".
 "Missing MCLK2" and "using dummy regulator" for MICVDD are expected warnings.

3. M2: SLIMbus, ADSP, card, tone generator
 3.1 [YES] sudo modprobe slimbus dyndbg=+p
 3.2 [YES] sudo modprobe slim-qcom-ngd-ctrl dyndbg=+p
 3.3 [YES] sudo modprobe qcom_q6v5_pas (starts the ADSP). Pass: "SLIM SAT: Rcvd master capability"; none of "SLIM QMI power request failed", "capability exchange timed-out" or "capability TX failed". Interrupt read as in 1.8.
 3.4 [YES] sudo modprobe snd_soc_madera_slimbus (the glue; queries the address). Pass: "madera slim: status UP, laddr 0x8a (valid 1)", or the dyndbg line "setting slimbus l-addr". This holds an NGD power reference until reboot: no suspend in this boot.
 3.5 Read: lsmod | grep -E 'q6afe_dai|q6asm_dai|q6routing' (the q6 modules load themselves once APR is up).
 3.6 [YES] sudo modprobe snd_soc_cs47l35
 3.7 [YES] sudo modprobe snd_soc_river_madera. Card init writes 0x5E3=6, starts FLL1 from SLIMCLK, and sets SYSCLK and DSPCLK.
 3.8 Reads:
  - cat /proc/asound/cards (expect id rivercs47l35), then C=<that index>.
  - aplay -l; arecord -l (PCM 0 = MultiMedia1 playback, PCM 1 = MultiMedia2 capture).
  - amixer -c $C controls | wc -l.
  - amixer -c $C cget name='HPOUT1 Demux' (must be HPOUT).
  - dmesg | grep -iE 'FLL1|madera|cs47l35|river|asoc'.
  - sudo grep -E '^(0101|0171|05e3|1881):' /sys/kernel/debug/regmap/spi0.0-cs47l35_16bit/registers. Bit 0x0100 of 0x1881 = FLL1 locked. Note: this file reads every readable 16-bit codec register once; read-only, over SPI.
 PASS card: the card is listed; no "FLL1: Timed out waiting for lock". If the lock timed out, record it and go to step 4 anyway (the M2 tone needs SYSCLK; the plan expects M3 to keep the bus clock running).
 3.9 Cable phone jack → PC line-in. PC: record 5 s with nothing routed → baseline.wav.
 3.10 [YES, one block; values shown] (ceilings: Input Volume raw 32 = 0 dB, range 0..48; Digital Volume raw 128 = 0 dB, range 0..191, never above 128):
  amixer -c $C cset name='HPOUT1L Input 1 Volume' 0   # -32 dB (minimum)
  amixer -c $C cset name='HPOUT1R Input 1 Volume' 0
  amixer -c $C cset name='HPOUT1 Digital Volume' 64,64   # -32 dB (-64 dB + 0.5 dB per step)
  amixer -c $C cset name='HPOUT1 Digital Switch' on,on
  then, with the PC recording (tone.wav):
  amixer -c $C cset name='HPOUT1L Input 1' 'Tone Generator 1'
  amixer -c $C cset name='HPOUT1R Input 1' 'Tone Generator 1'
  wait 5 s, then:
  amixer -c $C cset name='HPOUT1L Input 1' None
  amixer -c $C cset name='HPOUT1R Input 1' None
  Total level: -64 dB of a full-scale square.
 3.11 PC: python3 -I scripts/wavcheck.py baseline.wav; python3 -I scripts/wavcheck.py tone.wav --window 1
 PASS M2: in both channels the tone windows are at least 10 dB above baseline RMS, with a steady dominant frequency. Record the frequency (the generator's frequency is unverified). dmesg shows no FLL timeout. Interrupt read as in 1.8.

4. M3: FIRST SOUND OVER SLIMbus (line-in first)
 4.1 [YES, one block]:
  amixer -c $C cset name='SLIMBUS_0_RX Audio Mixer MultiMedia1' on
  amixer -c $C cset name='HPOUT1 Digital Volume' 48,48   # -40 dB
  amixer -c $C cset name='HPOUT1L Input 1 Volume' 32   # 0 dB (ceiling 32)
  amixer -c $C cset name='HPOUT1R Input 1 Volume' 32
  amixer -c $C cset name='HPOUT1L Input 1' SLIMRX1
  amixer -c $C cset name='HPOUT1R Input 1' SLIMRX2
 4.2 [YES] PC recording (m3-48.wav), then: aplay -D hw:$C,0 /tmp/sine997_-20dBFS_48k_s16_5s.wav & P=$!; sleep 2; cat /proc/asound/card$C/pcm0p/sub0/status; sudo grep -E '^05f[567]:' /sys/kernel/debug/regmap/spi0.0-cs47l35_16bit/registers; grep -E ' 46 ' /proc/interrupts; wait $P; echo rc=$?
     (the msmgpio 46 count is read during the stream too: see 6.2)
 4.3 PC: python3 -I scripts/wavcheck.py m3-48.wav --window 0.5 --expect-freq 997 --min-dbfs <baseline RMS + 10> --ref sine997_-20dBFS_48k_s16_5s.wav
 4.4 Steps (each step is its own [YES]): amixer -c $C cset name='HPOUT1 Digital Volume' V,V followed by the aplay from 4.2 and a PC recording m3-V.wav, for V = 60, 72, 84, 96, 108, 120 (about +6 dB per step; ceiling 120 for headphones; never above 128). Stop at the first step that clips or distorts.
 4.5 Earbuds: only after the PC shows clean levels rising about 6 dB per step and no start or stop
     peak above the tone's peak in 4.4. [YES] set V back to 48,48. The earbuds stay resting loosely
     near the ear and are NEVER inserted, for the whole play including its start and stop (the plan's
     hearing rule: never worn while a stream starts or stops). [YES] aplay as in 4.2.
 4.6 [YES] the aplay from 4.2 twice more (checks disable_stream and unprepare). Reads: dmesg | tail -50; grep -E 'msmgpio|slim|bam' /proc/interrupts.
 PASS M3:
  - wavcheck passes in both channels at 997 Hz; RMS rises about 6 dB per step; no clipping at 120; at the 0.5 s windows, no start or stop peak above the tone's peak.
  - aplay exits 0 each time; no "TX timed out", "slim_stream_*" or q6afe/AFE errors.
  - status shows state RUNNING with a moving hw_ptr.
  - The replays work.

5. DIAGNOSTIC LADDER (only if M2's tone worked but PCM is silent; each step its own [YES])
 L1 Read:
  - sudo grep -E '^(05e3|05e5|05e6|05e7|05e9|05ea|05eb|05f5|05f6|05f7|1881):' /sys/kernel/debug/regmap/spi0.0-cs47l35_16bit/registers
  - cat /sys/kernel/debug/asoc/components
  - dmesg | grep -iE 'slim|afe|q6'
  Correction to the plan: SLIMbus Rates 4 and 8 (0x5E8, 0x5EC) are not in cs47l35-tables.c:231-237. The rates registers are 0x5E5-0x5E7 and 0x5E9-0x5EB.
 L2 Tone into capture.
  [YES] block:
   amixer -c $C cset name='SLIMTX1 Input 1' 'Tone Generator 1'
   amixer -c $C cset name='SLIMTX2 Input 1' 'Tone Generator 1'
   amixer -c $C cset name='MultiMedia2 Mixer SLIMBUS_0_TX' on
  [YES] arecord -D hw:$C,1 -f S16_LE -r 48000 -c 2 -d 5 /tmp/r9-txtone.wav
  Then copy back (a read) and run python3 -I scripts/wavcheck.py r9-txtone.wav --window 1.
  A tone here means codec-to-ADSP works, so the fault is on RX.
 L3 Loopback.
  [YES]:
   amixer -c $C cset name='SLIMTX1 Input 1' SLIMRX1
   amixer -c $C cset name='SLIMTX2 Input 1' SLIMRX2
  [YES] arecord -D hw:$C,1 -f S16_LE -r 48000 -c 2 -d 7 /tmp/r9-loop.wav & sleep 1; aplay -D hw:$C,0 /tmp/sine997_-20dBFS_48k_s16_5s.wav; wait
  Then python3 -I scripts/wavcheck.py r9-loop.wav --expect-freq 997. A clear 997 Hz tone in the loopback
  capture means the RX data arrives at the codec and the output path is wrong; nothing means the RX
  data never arrives. (Cross-correlation is no pass criterion for a pure sine: its delay and sign are
  arbitrary for a periodic tone.)
 Then reboot, and one or two desktop rounds.

6. OPTIONAL
 6.1 M3 last step (plan): [YES] echo auto | sudo tee /sys/bus/spi/devices/spi0.0/power/control; sleep 1; [YES] echo on | …; dmesg | tail. New finding: while the card is bound, FLL1 holds its own runtime-PM reference (madera_enable_fll calls pm_runtime_get_sync, madera.c:3934ff), so expect NO codec suspend here. Record that as the result. Do not unload the card for this without a separate decision.
 6.2 M4 earpiece. GPIO 46 (the codec IRQ, which also carries its thermal warning) is only proven
     not to storm (M1); it has not been shown to fire. If its count rose during the M3 streams, note
     it as "seen firing". If not, M4 runs WITHOUT a proven thermal warning, and only with
     Alexander's explicit yes for that, at the same 2 s bursts and the ceiling 104. Phone on the desk, 10 cm.
  [YES] block:
   amixer -c $C cset name='HPOUT1L Input 1' None
   amixer -c $C cset name='HPOUT1R Input 1' None
   amixer -c $C cset name='SPKOUT Input 1 Volume' 32
   amixer -c $C cset name='Speaker Digital Volume' 48
   amixer -c $C cset name='Speaker Digital Switch' on
   amixer -c $C cset name='SPKOUT Input 1' SLIMRX1
  Then per step a [YES]: amixer -c $C cset name='Speaker Digital Volume' V; aplay -D hw:$C,0 /tmp/sine997_-20dBFS_48k_s16_2s.wav; dmesg | grep -iE 'thermal|madera'; grep msmgpio /proc/interrupts
  V = 48, 60, 72, 84, 96, 104. CEILING 104. If it is silent at 104, stop (EPOUT board, or a routing fault). SPKVDD is only the placeholder: the real rail is unknown.
  PASS M4: audible at or below 104 with no thermal warning.

7. END
 [YES] sudo reboot. The phone returns to Nura's kernel.
 Then:
  - copy logs with scripts/redact.sh into devices/river/logs/2026-12-XX-river9-audio.txt;
  - update device.md and commit;
  - scripts/river-apply-fixes.sh --check.
 Never do in this boot: suspend, sleep-current measurements, a manual ADSP stop or restart, alsactl store, any raw output volume above 128.
```
