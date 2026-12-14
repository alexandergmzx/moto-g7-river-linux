# Approval sheet: river9 (first sound)

Rule: [README.md](README.md) and the lab's safety rules. This sheet covers only what is listed here.

## 1. The kernel

| | |
| --- | --- |
| Release | `7.1.3-river9-g05910d14dcb7` |
| Boot image | `artifacts/river/river9/ramboot-7.1.3-river9-g05910d14dcb7.img`, SHA-256 `3caf577222d60c50e3fdeba03739dc0e0430960a328e7c8813ad2aea5a68c3bb` |
| Module archive | `artifacts/river/river9/modules-7.1.3-river9-g05910d14dcb7.tar` (sum in `artifacts/SHA256SUMS`) |
| Branch | `river-test9` (river-test6 + 4 commits: NGD disable_stream backport, Madera SLIMbus glue, river sound card, codec on spi_7) |
| Command line | blacklists every new module plus the ADSP loader, so nothing new loads at boot |

## 2. What is new, and the review

The CS47L35 codec on `spi_7` (reset GPIO 68, IRQ GPIO 46 with pull-up, supplies from L6 and a
placeholder regulator, never S4), the Madera SLIMbus stream glue, and a river sound card with
MultiMedia1 playback and MultiMedia2 capture over SLIMBUS_0. No speaker amplifier in this kernel.
Reviews: code "safe to try with plan"; session sheet corrected for every blocker
([river9-session.md](../../../docs/guides/river9-session.md),
[review record](../../../docs/research/river-block0-2026-12-10.md)).

## 3. Allowed actions (only these, in the order of the session sheet)

1. Copy the module archive to `/tmp`, check its SHA-256, unpack it to
   `/usr/lib/modules/7.1.3-river9-g05910d14dcb7/` (new folder), delete the archive.
2. Copy the two test tones (`artifacts/river/river9/sine997_-20dBFS_48k_s16_{5s,2s}.wav`) to `/tmp`.
3. Boot river9 by the hands-free route (`reboot bootloader`, `fastboot boot` of the force-fastboot
   lk2nd, `fastboot boot` of the image above, after checking its SHA-256).
4. Stop the user's PipeWire, WirePlumber and feedbackd user services for this boot (`systemctl --user stop ...`).
5. `modprobe` by name, in the sheet's order: `irq_madera`, `pinctrl_madera`, `madera_spi`;
   `slimbus`, `slim-qcom-ngd-ctrl`; `qcom_q6v5_pas`; `snd_soc_madera_slimbus`, `snd_soc_cs47l35`,
   `snd_soc_river_madera`. Hold the codec awake (`echo on > .../spi0.0/power/control`) right after `madera_spi`.
6. `amixer` settings exactly as in the session sheet (steps 3.10, 4.1, 4.4 and the ladder L2/L3),
   with these ceilings, never exceeded: `HPOUT1 Digital Volume` at most 120 (raw; 128 = 0 dB);
   `HPOUT1L/R Input 1 Volume` at most 32; nothing above raw 128 on any output.
7. `aplay` of the two test tones to the river9 card; `arecord` captures to `/tmp`; copying the
   captures and logs back to the desktop.
8. Reads: dmesg, `/proc/interrupts`, `/proc/asound`, codec registers through the regmap debugfs
   file `spi0.0-cs47l35_16bit/registers` (read only), battery voltage, uptime.
9. Reboot to Nura's own kernel at the end, or at any stop.

## 4. Not covered (a fresh yes each time)

- **Anything you must do with your ears**: the earbud step (4.5) happens only when you say so, and
  the earbuds are never inserted.
- **M4, the earpiece** (step 6.2): needs your explicit yes in any case.
- Optional step 6.1 (codec autosuspend test).
- Any `alsactl store`, any change to installed files, any other module, suspend in this boot.

## 5. Stop conditions (stop, reboot to Nura's kernel if possible, report)

- An unexpected reset or hang.
- A climbing idle count on GPIO 46, the NGD or BAM interrupts, or "nobody cared".
- Any `dev_crit`, "Unknown device ID", BOOT_DONE timeout, FLL lock timeout at a later step than M2.
- A failed pass criterion of M1, M2 or M3 (the ladder L1-L3 is allowed once, then stop).
- A clipped or distorted PC recording, or a start/stop peak above the tone's peak.
- Battery below 3.6 V at rest.

## 6. Way back

Any reboot returns to Nura's kernel (RAM boot; nothing installed is changed). Undo the module
folder: `sudo rm -r /usr/lib/modules/7.1.3-river9-g05910d14dcb7`.

## 7. Approval

Approved by Alexander on 2026-12-11 in chat: "yes, I just procrastinated this because I am
looking for a male to male 3.5mm cable, but it looks good, you can start".
Note: the line-in cable was not at hand at approval; steps that need a PC recording wait for it.
