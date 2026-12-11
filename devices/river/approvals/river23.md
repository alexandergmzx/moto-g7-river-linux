# Approval sheet: river23, part A (loudspeaker amplifier: probe only, no sound)

Rule: [README.md](README.md) and the lab's safety rules. This sheet covers only what is listed here.

## 1. The kernel

| | |
| --- | --- |
| Release | `7.1.3-river23-g61ddbf8b8efc` |
| Boot image | `artifacts/river/river23/ramboot-7.1.3-river23-g61ddbf8b8efc.img`, SHA-256 `c671bcefc99970837cd84fa2bd8b179b415ed2f520badceb6e466b7017345250` |
| Module archive | `artifacts/river/river23/modules-7.1.3-river23-g61ddbf8b8efc.tar`, SHA-256 `43d94c3ace251e0afa68fda7b17ee5806691e47c61939afa85d4f98bad94b9d4` |
| Branch | `river-test23` = river21b + 2 commits ([patches](../../../src/patches/river-test23/)) |
| Command line | `modprobe.blacklist=qcom_stats,snd_soc_cs35l41_i2c`: the amplifier driver never loads by itself |

## 2. What is new, and the review

River21b plus the loudspeaker amplifier, a Cirrus CS35L41 on `i2c_2` at 0x40 (reset GPIO 94,
interrupt GPIO 63), fed by the codec's AIF1, all values from Motorola's device tree (boost
inductor, capacitor and 4.5 A peak current exactly as stock).
- **No protection firmware:** the amp's DSP is bypassed and the firmware-loading routes are cut
  in the kernel, so no firmware file is ever requested.
- **Written caps in the kernel:** amp digital volume at most 0 dB (817), amp analog gain at most
  8.5 dB (8; stock uses 18 with the firmware), AIF1 feed at most 0 dB. Userspace cannot set more.
- On this kernel the sound card only appears after the amp driver loads (its link names the amp).
Reviews: code "safe to try with plan", safety "safe to try with plan" (part A unattended is fine:
probe only resets the chip and writes configuration; the boost stays off until audio is routed).
**The first sound needs a person watching: that is part B, a separate sheet.**

## 3. Allowed actions (only these)

1. Copy the module archive to `/tmp`, check its SHA-256 against `artifacts/SHA256SUMS`, unpack it
   to `/usr/lib/modules/7.1.3-river23-g61ddbf8b8efc/` (a new folder; refused if it exists), delete the archive.
2. Boot river23 by the hands-free route (image SHA-256 checked).
3. Boot reads: cmdline; `lsmod` (no cs35l41); dmesg (codec, SLIMbus, laddr 0x8a);
   `devices_deferred` (only the sound node, waiting for the amp, expected); no card yet; touch,
   Wi-Fi, gauge, cameras; whether `/lib/firmware/cirrus` holds any cs35l41 file (record only);
   `/proc/interrupts`.
4. Stop the PipeWire and WirePlumber services **and sockets** and feedbackd for this boot; `fuser`
   on `/dev/snd`.
5. `modprobe snd_soc_cs35l41_i2c`, once (the only new load).
6. Reads: dmesg (the chip ID and revision, the card's "speaker caps" line); `devices_deferred`;
   `amixer cget` of 'SPK Digital PCM Volume' (max 817), 'SPK Analog PCM Volume' (max 8),
   'AIF1TX1 Input 1 Volume' (max 32), 'HPOUT1 Digital Volume' (max 120), 'SPK PCM Source',
   'SPK DSP1 Preload Switch', 'AIF1TX1 Input 1' (None); the amp's regmap debugfs registers 0x2014,
   0x3800, 0x3804, 0x3808 (read only); `/proc/interrupts` twice 60 s apart.
   (No out-of-range write test: `amixer` clamps to the reported maximum, so the max read proves
   the cap.) Then set 'SPK Analog PCM Volume' 0 and 'SPK Digital PCM Volume' 577 and read them back,
   so the state saved at shutdown is quiet.
7. Reboot to Nura's own kernel; then `scripts/river-apply-fixes.sh --check`.

## 4. Pass criteria

The chip ID and revision print; no OTP, boost or short error; no `dev_crit`; the amp's interrupt
count does not change; the card binds with all caps reported; touch, Wi-Fi, gauge as before.

## 5. Not covered (a fresh yes each time)

Any routing to the amplifier and any sound from it (part B); any volume above the quiet values in
step 6; installing anything; anything not listed above.

## 6. Stop conditions (stop, reboot to Nura's kernel if possible, report)

A probe failure; any cs35l41 `dev_crit` or error ("Amp short", "Over temperature", "VBST",
"LBST", "OTP"); the amp's interrupt count rising; an `i2c_2` error; the card not binding or a cap
missing; touch broken; Oops, BUG, WARN, SError (known `pclk0` warning excepted); battery below 3.6 V.

## 7. Way back

Any reboot returns to Nura's kernel. Undo the module folder: `sudo rm -r /usr/lib/modules/7.1.3-river23-g61ddbf8b8efc`.

## 8. Approval

Approved by Alexander on 2026-12-11 in chat: "yes, I approve river22 and river23 part A, run them".
