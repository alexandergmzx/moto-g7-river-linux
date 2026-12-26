# River: running the loudspeaker as Motorola did (2026-12-26)

Written from sources, backups and earlier recordings. **Step 2 passed on the phone the same day** ([record](../../devices/river/approvals/riverX17.md#outcome)). **Sound through the firmware passed too**, on riverX18, limit unchanged ([record](../../devices/river/approvals/riverX18-sound.md#outcome)). **(source)** = read in code or data
sheet, **(assumed)** = not measured on river, the rest comes from the recordings of 2026-12-11 and 2026-12-12.

**Answer: yes, it can be done properly, by running the protection firmware inside the amplifier and raising the gain only after
that.** Other devices do it with the same Linux driver. We hold Motorola's own firmware for this phone. This 2018 firmware
runs under Linux on river, shown in silence only.

## Why the speaker is quiet today

| | Motorola's system | Nura on river |
| --- | --- | --- |
| Analog gain | 17.5 dB | **8.5 dB**, fixed upper limit in the kernel |
| Protection firmware in the amplifier (CS35L41) | runs, watches the coil's heat and the cone's movement | not loaded |
| Second Cirrus stage in the audio processor | on | does not exist under Linux; its share of the loudness is unknown |

The firmware does not load because our own sound card driver removes the two routes to it (`river_amp_dsp_routes` in
`river-madera.c`) (source). Without it, Cirrus's own laptop driver allows only 4.5 dB, and 17.5 dB with it (source), so more gain
without the firmware (test kernel riverX11) is **not** the way. Full voltage without protection could put several watts into a speaker of about
one watt (assumed; the real rating is unknown), and no sensor on the board sees the coil.

## Who does it already

| Device | Gain | What it shows |
| --- | --- | --- |
| Steam Deck LCD ([alsa-ucm-conf](https://github.com/alsa-project/alsa-ucm-conf/tree/master/ucm2/AMD/acp5x)) | 17.5 dB | Same driver, firmware loaded, sound taken from the amplifier's DSP |
| Xiaomi Pad 5 Pro ([pmaports !4087](https://gitlab.com/postmarketOS/pmaports/-/merge_requests/4087)) | 18.5 dB | The same on a phone-class device, marked as tested |
| Laptops ([kernel driver](https://github.com/torvalds/linux/blob/master/sound/hda/codecs/side-codecs/cs35l41_hda.c)) | 4.5 or 17.5 dB | Cirrus's own rule: high gain only with firmware |

They show that the driver works. They do not show that river's speaker would be protected.

## What we have

- **The firmware pair**, `cs35l41-dsp1-spk-prot.wmfw` (SHA-256 `901b340f…`) and `.bin` (`c2042a4b…`), from the vendor backup of
  2026-12-11. Motorola's boot log shows the same pair on this chip revision (B0), algorithm `cd` v17.0.1. Not the `-na` file, and not the
  general file from linux-firmware: its tuning is for another speaker. No permission to redistribute was found, so the files
  stay out of git and out of any published image.
- **The factory calibration of this speaker**, read back in Android ([ground truth](android-ground-truth-2026-12-11.md)). The
  phone's `persist` partition is not needed for it.
- **The order of commands** Motorola used, from the register recordings.

## What Linux does differently

| Point | Motorola | Mainline driver | riverX17 |
| --- | --- | --- | --- |
| RESUME to the firmware | also on the first playback, after the amplifier is on | not on the first playback, later before the amplifier is on (source) | as Motorola |
| Output | muted until RESUME is answered | not muted | as Motorola; silent if there is no answer |
| Amplifier DSP input 6 (`4c54`) | `21` | `29` | `21` |
| I2C bus | about 400 kHz, shared with the vibration motor | 100 kHz | 400 kHz only if nothing else changes |
| Rest | never hibernates | hibernates after 3 s once the firmware has run | hibernation off in the kernel |
| Firmware crash while playing | not known | not noticed: the watchdog is not connected (source) | mute and log |

## Steps

Steps 1 to 6 keep today's 8.5 dB and start from RAM; nothing is installed.

1. Test kernel **riverX17**: riverX15 plus the changes above, behind an option that is off by default.
2. **Silent:** load the pair and the calibration, play only zeros, 20 starts and stops, one reload, player killed. Pass: right
   versions, `.bin` really loaded, firmware state 2, heartbeat counting, no error, calibration accepted (status 2). A temperature may
   not be believable while muted, because the firmware probably measures it with a small tone through the coil.
3. **Test tones** by the old path and through the firmware, recorded. The 997 Hz tone came out 1.5 dB short in the riverX11 rehearsal
   with the screen down; that comes first if it returns.
4. **Does it protect?** A slightly wrong calibration value must move the reported temperature. A drop in level may not come, and an
   out-of-range value is probably replaced by a default. No reaction at all means no proof, and the gain stays.
5. **Listening** to the same recording and music by both paths.
6. A longer run: music, sleep, notifications, sound server killed.
7. **Louder: needs its own approval**, a new kernel and someone at the phone: 10.5, 12.5, 14.5, 17.5 dB, one step at a time.

Before step 7 the kernel itself must refuse the high gain unless all of this holds, during the whole playback and not only at its
start: right firmware running, calibration accepted, sound taken from the DSP, protection switched on (`CSPL_ENABLE`), and none of the
bypass or tuning controls touched, which any program with mixer access could write today. The battery needs a higher floor too:
with 0.38 ohm, 4 W at the speaker would pull 3.75 V down to about 3.0 V (calculated).

## Without a new kernel

- **Microphone.** Recordings are quiet before they reach the speaker: speech at arm's length came out at about -48 dBFS, the room at -74.
  `IN1L Volume` can go from 12 to 18 (the kernel's limit) and `SLIMTX1/2 Input 1 Volume` from 32 to 44 (+12 dB). The noise rises
  equally. To check: a loud voice close by, the phone's own speaker at full volume, and calls on their own.
- **Compressor in the codec** (`DRC1`) for the speaker. It adds no peak voltage but does add heat, and it has no protection behind
  it. Setting A (`00 18 0a e4 00 10 04 10 00 00`) lifts quiet sound by 12 dB and lowers full-level tones by about 6 dB. Setting B
  (`00 18 0a e4 00 10 02 a5 00 00`) keeps full level but gives about 8 times the power at -12 dBFS, so it waits for the firmware. A only for
  a limited time at first. Both calculated from the [CS47L35 data sheet](https://statics.cirrus.com/pubs/proDatasheet/CS47L35_F3.pdf), not heard.

## Correction to an earlier note

"The firmware never limited anything" is doubtful: in Android at full volume the logged cone movement rose to exactly 0.2000 and never
passed it, while the counter of over-excursions stayed 0. That can be a limiter or only the end of the log's scale.
