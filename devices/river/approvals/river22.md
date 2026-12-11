# Approval sheet: river22 (microphones)

Rule: [README.md](README.md) and the lab's safety rules. This sheet covers only what is listed here.

## 1. The kernel

| | |
| --- | --- |
| Release | `7.1.3-river22-g9a6f2bdea648` |
| Boot image | `artifacts/river/river22/ramboot-7.1.3-river22-g9a6f2bdea648.img`, SHA-256 `08adc9f0556c97d2f7936325b0291aa18607fbb150d7c2492a5e451388c789c7` |
| Module archive | `artifacts/river/river22/modules-7.1.3-river22-g9a6f2bdea648.tar`, SHA-256 `d324774ef7bebdef9c41552d01d351b7b32c0d5e87c6c8e724c02f2d47c780af` |
| Branch | `river-test22` = river21b + 4 commits ([patches](../../../src/patches/river-test22/)) |
| Command line | as river21b: only `qcom_stats` blacklisted; everything autoloads |
| Test files | `artifacts/river/river22/test-files/r22-mics.sh` (capture only) and `r22-analyse.py` (desktop); UCM draft `devices/river/fixes/ucm-drafts/mics/` |

## 2. What is new, and the review

River21b plus the microphones' power and settings, all from Motorola's own device tree:
- **Mic supply (MICVDD):** the codec's own charge pump and regulator, 2.8 V (the river21b boot
  said "MICVDD not found, using dummy", so the mics had no bias).
- **Mic bias:** MICBIAS1 and 2 at 2.6 V with soft start, wired per mic as Motorola does:
  IN1L (mic 1, probably the bottom), IN2L (mic 2), IN2R (mic 3), IN1BR (headset mic).
- **Input gain caps in the kernel:** analog PGA at most +18 dB, digital at most 0 dB.
- The codec's general-purpose switch closes while mic 2 records, as on stock.
Nothing is played and no output path changes.

Reviews (code/dts and hardware safety): "safe to try with plan" and "safe to try"; no person
needs to watch. Fixed in the steps below: (1) the UCM parse check uses a full copy of the phone's
UCM tree with the new files on top; (2) bias is proven by the codec's registers and the tap test,
not by the gain step (a PGA raises any input's noise, biased or not).
Which hole belongs to which input is inferred from LineageOS's mixer file names: the tap test
decides it.

## 3. Allowed actions

**Part A, unattended:**
1. Copy the module archive to `/tmp`, check its SHA-256 against `artifacts/SHA256SUMS`, unpack it
   to `/usr/lib/modules/7.1.3-river22-g9a6f2bdea648/` (a new folder; refused if it exists), delete the archive.
2. Boot river22 by the hands-free route (image SHA-256 checked).
3. Boot reads: dmesg ("CS47L35 silicon revision", two "LOCAL TEST: MICBIAS1/2 2600 mV" lines,
   laddr 0x8a, card rivercs47l35, **no** "MICVDD not found"); MICVDD in
   `regulator_summary` (2800 mV); `devices_deferred`; `lsmod` (arizona_micsupp); `amixer cget`
   max values of the IN volumes (18 / 128) and HPOUT1 (120); the card components; GPIO 46 count
   twice 60 s apart.
4. Stop the PipeWire and WirePlumber services **and sockets** and feedbackd for this boot; check
   with `fuser` that nothing holds `/dev/snd`.
5. Copy `r22-mics.sh` to `/tmp` (sum checked); `timeout 120 sh /tmp/r22-mics.sh floor` (six 5 s
   recordings: IN1L, IN2L, IN2R at PGA 0 and 12; codec register reads during each); copy
   `/tmp/r22` back; `r22-analyse.py` on the desktop.
6. UCM parse check, read only: copy the phone's `/usr/share/alsa/ucm2` to `/tmp/ucm22`, lay the
   two draft files over it, then `ALSA_CONFIG_UCM2=/tmp/ucm22 alsaucm -c hw:0 list _verbs` and
   `list _devices/HiFi`; `amixer -c0 sget 'IN1L Digital'`.

**Part B, only when Alexander says he is at the desk** (batched, prepared first):
7. `timeout 60 sh /tmp/r22-mics.sh pair IN1L IN2L 20` while he taps 3 times each on the bottom
   hole, the top edge, the back near the camera (2 s pauses); then `pair IN2R IN1L 20`, same taps;
   then `pair IN1L IN2L 10` while he speaks at 20-30 cm. Copy back and analyse.
8. Only if he has a TRRS headset: he unplugs the PC cable and plugs the headset;
   `timeout 40 sh /tmp/r22-mics.sh headset 10` while he speaks into it; then he re-plugs the PC cable.

9. Reboot to Nura's own kernel at the end, or at any stop; then `scripts/river-apply-fixes.sh --check`.

## 4. Pass criteria

- Part A: everything in step 3 as stated; every `arecord` rc 0; L (mic) not all-zero and R (no
  input) all-zero; no clipping; during each capture MICBIAS registers 0x218/0x219 = 0x816d or
  0x816c as expected, the child-bias enables as listed in the review, input status 0x301 showing
  the input on; idle afterwards 0x816c and 0x2c8 = 0; no FLL, SLIMbus, AFE errors. The UCM tree
  lists HiFi and devices Headphones, Mic, Mic2, Headset.
- Part B: each input at least 6 dB louder for its own hole (the mapping is recorded); speech clear;
  headset (if done) clearly above the phone mic.

## 5. Not covered (a fresh yes each time)

Installing the UCM profile; capture through PipeWire or Phosh; any playback; the speaker or
earpiece; a PGA above 12 in these tests; anything not listed above.

## 6. Stop conditions (stop, reboot to Nura's kernel if possible, report)

- Any `arecord` rc not 0 or a timeout; "MICVDD not found" or MICVDD not 2800 mV; MICBIAS registers
  not as expected.
- FLL lock timeout after card load, SLIMbus/AFE/ADSP error, Oops, BUG, WARN, SError (known `pclk0`
  boot warning excepted); GPIO 46 count climbing at idle; an unexpected reset.
- Battery below 3.6 V at rest.

## 7. Way back

Any reboot returns to Nura's kernel. Undo the module folder: `sudo rm -r /usr/lib/modules/7.1.3-river22-g9a6f2bdea648`.

## 8. Approval

Approved by Alexander on 2026-12-11 in chat: "yes, I approve river22 and river23 part A, run them" (river22 part B only when he says he is at the desk).

## 9. Correction during run 1 (same actions)

`r22-mics.sh` used the control names 'IN1L Mux'/'IN1R Mux'; this kernel calls them
'IN1L Analog Mux'/'IN1R Analog Mux' (values A/B), so the script stopped at its first setting
before routing or recording anything. `r22-mics-v2.sh` (sum in `artifacts/SHA256SUMS`) differs
only in those two names. The script also needs root for its register reads, so it runs as
`sudo timeout 120 sh /tmp/r22-mics-v2.sh floor`. A PulseAudio daemon auto-started by libpulse
after PipeWire's sockets were stopped holds only the mixer control device (no PCM); left running.
`r22-mics-v3.sh` (sum in `artifacts/SHA256SUMS`) also renames the loop variable inside `route()`,
which overwrote the mic name used for the file name (all floor files were saved as
"floor-None-…", so only IN2R's survived); same actions. Rerun with v3, then river23 part A,
approved by Alexander on 2026-12-11 in chat: "yes, rerun with v3, then river23 part A".

## 10. Unattended mic sweep (same limits: capture only, no playback)

After the tap test (no mic on IN1L:A, IN2L, IN2R), Alexander asked for a method that needs him
less; plan approved 2026-12-11: `r22-sweep.sh` (sum in `artifacts/SHA256SUMS`; v3 plus input
mux positions and a `sweep` mode) records every input position (IN1L A/B, IN1R A/B, IN2L, IN2R)
paired with every bias partner (IN1L:A = MICBIAS2A, IN2L = 2A + GP switch, IN2R = 2B,
IN1R:B = 1B), 5 s each, PGA 12, while music plays in the room. Run as
`sudo timeout 300 sh /tmp/r22-sweep.sh sweep`.
