# Approval sheet: river26 (combined kernel with working mics, and the mic audio profile)

Rule: [README.md](README.md) and the lab's safety rules. This sheet covers only what is listed here.
It is a RAM boot and a test of the profile from a copy in `/tmp`: nothing is installed in the
system, and the kernel is not made the daily one (that is decision G3, asked separately).

## 1. The kernel

| | |
| --- | --- |
| Release | `7.1.3-river26-g66ebb339eb28` |
| Boot image | `artifacts/river/river26/ramboot-7.1.3-river26-g66ebb339eb28.img`, SHA-256 `6c2530790d2bf65f85f6294f5f17e5f4a4a73e906c1109b578250c7c3e354a59` |
| Module archive | `artifacts/river/river26/modules-7.1.3-river26-g66ebb339eb28.tar`, SHA-256 `39a7510b0a9fd02ed4969ecff3ba67172d7ec9912f37f121fd2327221a656e8d` |
| Branch | `river-test26` = river21b + 7 commits ([patches](../../../src/patches/river-test26/)): river22's four mic commits (fixed bias routes, input gain caps), river23's two amplifier commits (written caps), river25's MCLK2 commit. No test switches |
| Command line | only `qcom_stats` blacklisted: **the amplifier driver and the sound card load by themselves at boot**, with PipeWire running (new) |
| Profile under test | `devices/river/fixes/ucm-drafts/mics-v2/`: `HiFi.conf` SHA-256 `04baac49a5ddfb805d0aacdd86537e3998f711212b0939a3fc139c5db03b9075` (headphones unchanged; Mic = bottom, Mic2 = top, Mic3 = back; PGA 12; the amplifier feeds pinned to None) |
| Test files | `artifacts/river/river26/test-files/r26-test.sh` (reads and capture only), `r22-analyse.py` (desktop) |

## 2. What is new, and the reviews

river26 is everything that passed so far in one kernel: headphones (river21b), cameras and IMU
(river21b), mics with their bias wired as on stock (river22) and the 32 kHz clock (river25), and
the amplifier probe with its caps (river23).

Reviews: kernel code "safe to try with plan", hardware safety "safe to try with plan", UCM
"safe to try with plan"; every must-fix checked by a second review. Handled:
- **The amplifier on a codec-to-codec link:** any source routed into AIF1TX would power the
  speaker without a stream, and the card now binds at boot, where alsa-restore applies the saved
  mixer state. The saved state was read on 2026-12-12 (read only): every AIF1TX input None, SPK
  577/0, IN1R mux A. It is read again before the boot (step 1), the profile pins the AIF1TX
  inputs to None, and the amplifier's DAPM state is read at idle and during each capture.
- **MICBIAS1B** (headset contact, shorted by the 3-pole plug to the PC) comes on only if IN1R
  mux B is routed: checked off at idle and during the captures; never routed by the profile.
- **"FLL1: Timed out waiting for lock"**: every river kernel logs it once when the card binds
  (no SLIMbus clock before the first stream). Accepted **exactly once, within the card bind**;
  any second one, a later one, or a capture that fails is a stop. The **whole** dmesg is checked
  after the boot and after the captures (river25's lesson).
- The mic supply's driver loads before the codec (`MODULE_SOFTDEP` in cs47l35); a "MICVDD not
  found, using dummy" line would be a fail.
- Two settings are new under Linux: the selected mic on both channels (dual mono), and capture
  through the profile. PGA stays at the tested 12.

## 3. Allowed actions (only these)

1. Read only, on Nura's kernel: the AIF1TX, SPK, IN1R mux and SLIMTX entries of
   `/var/lib/alsa/asound.state`. Pass: AIF1TX all None, SPK Digital <= 577, SPK Analog 0, IN1R
   mux A, SLIMTX None. Otherwise no boot.
2. Copy the module archive to `/tmp`, check its SHA-256 against `artifacts/SHA256SUMS`, unpack it
   to `/usr/lib/modules/7.1.3-river26-g66ebb339eb28/` (a new folder; refused if it exists),
   delete the archive.
3. Boot river26 by the hands-free route (image SHA-256 checked).
4. Boot reads (whole dmesg): codec revision, no "Missing MCLK2", no "MICVDD not found", the
   amplifier's chip ID and "speaker caps: digital 817, analog 8, AIF1TX inputs 32", card bound,
   `devices_deferred` empty, FLL1 lock timeout at most once at card bind; battery voltage;
   `/proc/interrupts` (GPIO 46, TLMM 63) twice 60 s apart. Then `sudo bash r26-test.sh state`
   (copied to `/tmp`, sum checked): amplifier, biases, AIF1TX widgets off; AIF1TX inputs None.
5. Stop PipeWire, WirePlumber (services and sockets), feedbackd, and the self-started
   PulseAudio for this boot (as river25); a holder of the control device only is allowed.
6. Copy the profile: the phone's `/usr/share/alsa/ucm2` to `/tmp/ucm26`, the draft's `HiFi.conf`
   over it (sum checked). `sudo bash /tmp/r26-test.sh ucm /tmp/ucm26`: for Mic, Mic2, Mic3,
   alsaucm enables the device from the copy, 10 s capture on hw:0,1, state reads before, during
   and after, alsaucm disables it.
7. Copy `/tmp/r26` back; `r22-analyse.py` on the desktop. Whole dmesg again.
8. Reboot to Nura's own kernel; `scripts/river-apply-fixes.sh --check`.

## 4. Pass criteria

- Step 4 as listed. Idle: 'SPK Main AMP' and every MICBIAS off.
- Step 6, each mic: alsaucm rc 0 both times; arecord rc 0; during capture the mic's own bias on
  (Mic, Mic2: MICBIAS2A; Mic2 also GPSW; Mic3: MICBIAS2B), MICBIAS1B off, 'SPK Main AMP' off,
  AIF1TX inputs None; after disable everything off again. The recording: both channels
  identical (dual mono) and at least 15 dB above river22's floor (-87 dBFS RMS at PGA 12), as in
  river25 (-61 to -67 dBFS). Room sound or music welcome but not required.

## 5. Not covered (a fresh yes each time)

Installing the profile or anything else in the system; making river26 the daily kernel (G3);
any playback, speaker or earpiece; PGA above 12; MICBIAS1B; any PMIC read or write; anything not
listed above.

## 6. Stop conditions (stop, reboot to Nura's kernel if possible, report)

Step 1 not as listed (no boot); the card not binding or a cap missing; "MICVDD not found";
"Missing MCLK2"; a second or late FLL1 lock timeout; 'SPK Main AMP' or MICBIAS1B on at any
read; an AIF1TX input other than None; a cs35l41 `dev_crit` or error; SLIMbus, AFE or ADSP
errors; any arecord or alsaucm failure; Oops, BUG, WARN, SError (known `pclk0` warning
excepted); GPIO 46 or TLMM 63 counts climbing at idle; an unexpected reset; battery below 3.7 V.

## 7. Way back

Any reboot returns to Nura's kernel. Undo the module folder:
`sudo rm -r /usr/lib/modules/7.1.3-river26-g66ebb339eb28`. `/tmp` is cleared at reboot.

## 8. Approval

Approved by Alexander on 2026-12-11 in chat: "yes, I approve river26, run it".

## 9. Outcome

Run 2026-12-12 ([log](../logs/2026-12-12-river26.txt)). Step 1 passed; river26
booted with the card and amplifier loading by themselves; the FLL1 message once at card bind;
no other error. Through the copied profile each mic switched on exactly its own bias (Mic2 also
the GP switch), MICBIAS1B never, and everything off after disable; the amplifier read Off in all
70 direct samples; both channels bit-identical. Levels: Mic -70.5, Mic2 -72.4, Mic3 -67.8 dBFS
RMS (the music was quieter than in river25; Mic still shows its bass line). **One pass criterion
missed by 0.4 dB:** Mic2 is 14.6 dB above river22's floor, not 15. Not a stop condition; the
level depends on the room. Back on Nura's kernel; fixes present.
