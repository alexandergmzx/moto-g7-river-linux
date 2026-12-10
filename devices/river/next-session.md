# River: next session with Alexander (weekend, 12-13 December)

Short list for the next hands-on session; the plan behind it is the
[feature roadmap](../../docs/feature-roadmap.md), the full list the [worklist](worklist.md).
Replace this file's contents each time. Written 2026-12-11.

## State of the phone

- Runs Nura's own kernel (`7.1.3-msm8953`) with fixes 1-4 (`river-apply-fixes.sh --check`: all
  present). No partition was written on 2026-12-10.
- Test kernels' module folders in `/usr/lib/modules/` for river1 and river3-8 (undo in
  [fixes/README.md](fixes/README.md)). Settings: no screen lock, swipe unlock, automatic login.
- **The battery does not charge while Linux runs.** Before the session: `sudo reboot bootloader`,
  leave it in Motorola's fastboot until it shows "Battery OK" without "(Charging)", then
  `fastboot reboot`. The GPS walk needs the battery above 60 %.

## 1. Decisions first (5 minutes)

1. **The standing yes:** read the proposed rule in [approvals/README.md](approvals/README.md). If
   you agree, say so and it goes into the local rules file; from then on you approve one sheet per test
   kernel instead of each command.
2. **First headphone check:** do you have a 3.5 mm cable from the phone's jack to a PC line-in (or
   a USB sound card with line-in)? The first tones are measured on the PC before anyone listens.
3. **Cirrus:** will you email them, in your own words, about Madera SLIMbus and jack code
   ([audio-plan.md](../../docs/guides/audio-plan.md), decisions)? No effect on this session.
4. **Camera tools:** `v4l-utils` (`media-ctl`, `v4l2-ctl`) and `libcamera-tools` (`cam`) are not
   installed. The first camera frames (B2 on) need them: OK to run
   `sudo apk add v4l-utils libcamera-tools` on the phone (a package install, recorded in device.md)?

## 2. Audio: first sound (river9, about 40 minutes)

Follow [river9-session.md](../../docs/guides/river9-session.md) step by step. Your parts: plug
the cable into the PC's line-in and start the PC recordings when asked (about 10 minutes in all),
then listen with earbuds **resting near the ear, never inserted** once the PC shows clean
levels. Everything else is commands run after your yes (or under the river9 sheet if the
standing yes is in force).

Milestones: M1 codec answers over SPI; M2 sound card and the codec's own tone generator measured
on the PC; M3 playback over SLIMbus, measured, then heard. M4 (earpiece) only if time and the
interrupt question allows it (see the sheet). If M3 is silent, the sheet's diagnostic ladder runs
and the result goes to a desktop fix round.

## 3. Cameras: the platform (river12, about 10 minutes, no hands)

`7.1.3-river12-g1195dad63f45` = Nura's tree plus CAMSS and CCI switched on, **no sensors**
(`artifacts/river/river12/`, boot image `45cad171…`). Review: safe to try; nothing is powered or
sent on the camera buses at probe. Steps: copy its module folder (a new folder: the camera
drivers are modules and load only from it), boot hands-free, then reads only:

1. `lsmod | grep -E 'qcom_camss|i2c_qcom_cci'` lists both; `dmesg | grep -iE 'camss|cci|csid|csiphy|ispif|vfe'`
   shows no "CCI reset timeout" or probe error.
2. Exactly two "Qualcomm-CCI" adapters: `for a in /sys/bus/i2c/devices/i2c-*; do echo "$a $(cat $a/name)"; done`.
3. The pipeline: `cat /sys/class/video4linux/*/name` lists msm_csiphy0-2, msm_csid0-2, msm_ispif and
   msm_vfe0/1 nodes (`media-ctl` is not installed, see decision 4).
4. Display and touch still work; no new mdss/dsi errors. A suspend test only with its own yes.

No `i2cdetect` on the camera buses (the sensors are unpowered, and scans are against the rules);
no pinmux reads.

## 4. GPS outdoors (about 40 minutes, with the SIM)

Needs: the SIM back in the phone (PIN known), battery above 60 %, open sky, the phone on Nura's
own kernel. Readiness is checked ([log](logs/2026-12-10-gps-readiness.txt)). Steps:

1. `mmcli -m any --location-enable-gps-nmea --location-enable-gps-raw`, then poll
   `mmcli -m any --location-get` every 30 s for up to 15 minutes; note the time to first fix.
2. No fix after 15 minutes: `mmcli -m any --location-inject-assistance-data=<XTRA file>` (the
   servers are listed in the readiness log), or the engine-lock command from the worklist.
3. A fix: check it against a known point (within 50 m) and look at it in a maps app (geoclue).

## 5. Optional, if time is left

- **Vibration** (river10, 5 minutes, phone in hand): load the AW8691 driver by name, `fftest`
  short and long pulses. Steps in the [block-0 notes](../../docs/research/river-block0-2026-12-10.md),
  vibration section.
- **Daily kernel** (river11): boot it and leave it running on battery to soak (touch follower,
  moving battery percentage, haptics reset). No hands.

## Ready for later sessions (built and reviewed, no hands needed for the first three steps)

| Kernel | Tests | Needs you |
| --- | --- | --- |
| river13 (`7.1.3-river13-g513bf05ad1e3`) | Front camera S5K4H7: chip ID, then a raw frame (after decision 4: camera tools) | No; the frame is viewed with `scripts/raw10-to-png.py` |
| river14 (`7.1.3-river14-g01adf4e9b33e`) | Magnetometer MMC5603 on bit-banged GPIO 14/15, loaded by name | 2 minutes: move a magnet or a metal object near the phone |
| river15 (`7.1.3-river15-ga49892903fcf`) | Pin-claim test GPIO 20-23 (does TrustZone own the IMU pins?) | No; watch for a reset at boot if you are there |

Steps and reviews: [block-0b notes](../../docs/research/river-block0b-2026-12-11.md).
