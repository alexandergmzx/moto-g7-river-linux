# River daily-phone prep (2026-12-11): combined kernel, sound in Phosh, camera app

Desktop work only; nothing here ran on the phone. Three jobs, each re-checked by an independent
reviewer (all three "safe to try with plan", no blockers). Raw results:
`<SCRATCH>/prep-results.json`.

## river21 / river21b: one kernel with everything that passed

- **Base:** `river-custom` c3ef646d9d66 (touch, battery gauge, flash LED, battery thermistor);
  every passing branch forks from it. `river-daily` (touch follower, gauge follow_current, haptics
  reset) is not included: never booted.
- **Contents:** audio (river9b's 8 commits), the three camera drivers and their dts (front and
  depth from river16, main from 4ce1c278db4c; the front-camera removal is *not* carried), the
  ov12a10 deadlock fix, the tissot clock fix, the IMU chain with the river19b mount matrix.
  The dts conflicts were resolved by hand; the reviewer's phandle-resolving compare shows every
  property of each passing dtb unchanged in river21, only status switches differ.
- **Boot without manual steps (new code, about 100 lines):**
  - `qcom_q6v5_pas`: `MODULE_SOFTDEP("pre: slim-qcom-ngd-ctrl")`, so the NGD's SSR notifier
    exists before the ADSP boots.
  - Madera SLIMbus glue: holds the codec awake (`pm_runtime_forbid`, the old manual `echo on`)
    and defers the SLIMbus device until its codec is ready, so the logical address always
    follows the codec's last reset; the card defers until the address is valid.
  - `pinctrl_madera`: a platform alias so udev loads it.
- **river21b** adds the volume cap below, with its return check fixed (`snd_soc_limit_volume`
  returns `put()`'s 1 when it clips the boot value 128 to 120; only `< 0` is an error).
- **Review majors, for the sheet:** (1) the card now autoloads with PipeWire running: river21b's
  kernel cap makes that safe (the control reports 0..120); (2) the NGD waits once, 1 s, for the
  ADSP's QMI service, with no retry: "QMI wait timeout" = no audio that boot, a stop condition,
  recovery a reboot; (3) the boot order differs from the hand order that passed (the codec reset
  can come after the ADSP is up): untested, fallback is river9b's hand order.
- **Other open points:** a softdep race window (kmod treats a COMING module as loaded; in
  practice 0.3 s margin); suspend with the codec held awake untested; ADSP SLIMbus streams plus
  the bit-banged IMU, and three sensors probing at once on one GPIO 50 rail, are new
  combinations; one failed sensor hides all three cameras (CAMSS links only when all bound).

## Sound in Phosh: UCM2 draft and a kernel volume cap

- Files in `devices/river/fixes/ucm/usr/share/alsa/ucm2/`: `conf.d/river/river-cs47l35.conf`
  (symlink; ucm.conf tries `conf.d/${CardDriver}/${CardLongName}.conf`),
  `Motorola/river/river-cs47l35.conf` (Syntax 4, verb HiFi), `Motorola/river/HiFi.conf`
  (headphones only: routing as river9b, PCM hw:N,0, 48 kHz). Parsed with `alsaucm` on the
  desktop (verbs, devices, values; the guard both ways).
- **Why a kernel cap:** UCM cannot narrow a control's range, and PipeWire maps 100 % to the top
  of the range the control reports. Unpatched, `HPOUT1 Digital Volume` goes to raw 191
  (+31.5 dB). The cap (`snd_soc_limit_volume(card, "HPOUT1 Digital Volume", 120)` in the card's
  late_probe) makes the control report 0..120, clips the boot value, and rejects raw writes
  above 120. `amixer`/UCM writes above 120 are clamped by alsa-lib to 120 (not an error).
  The UCM file hands the hardware volume to PipeWire only when the card announces
  `river-hpcap:120` in its components; otherwise PipeWire uses software gain and the hardware
  stays at 96.
- **Test needs (each a fresh yes: installed files):** install the three files, restart
  PipeWire/WirePlumber fully, check that PipeWire picked the UCM profile (`api.alsa.use-ucm`,
  profile HiFi) before any playback, stop otherwise.
- Not yet: speaker (stays off), earpiece (ceiling 104), microphones, jack detection.

## Camera app

- libcamera 0.8 supports `qcom-camss` in its simple pipeline with the software ISP
  (`simple.cpp:267`), which takes 10-bit packed Bayer (all three sensors). GPU debayer is
  built in Alpine's package.
- Apps: `cam` (installed) first; GNOME Snapshot (probably installed with Phosh) through
  PipeWire's libcamera plugin and the camera portal; Megapixels would be a new package.
- **Risks:** libcamera always sets the sensor format, so any kernel without the ov12a10 deadlock
  fix hangs the app (river21 has it); PipeWire must be restarted after sensors appear; as root
  the software ISP takes the 32 MiB CMA heap first: run as the user (udmabuf); 8 MP preview in
  software is heavy; the front sensor's timing values are marked FIXME (auto-exposure may be odd).
- Test plan: read-only checks on Nura first (versions, `id`, `/dev/dma_heap` and `/dev/udmabuf`
  permissions, `cam -l` = 0), then under a sheet `cam -l`, properties, 30 frames, one RGB888 frame
  per camera at a reduced size, as the user, everything under `timeout`.

### Read-only checks on Nura (2026-12-11, SSH, Nura's kernel)

- libcamera 0.8.0-r2 (Alpine v3.25 community); `snapshot`, `pipewire-spa-libcamera`,
  `libcamera-ipa` installed (IPA modules: mali-c55, rkisp1, softisp); Megapixels not installed;
  libcamera links EGL/GLES (GPU debayer available). `cam -l` lists no camera (as expected here).
- **`user` is not in group `video`** (groups: wheel, netdev, plugdev, feedbackd, user).
  `/dev/udmabuf` is `root:video 0660`; `/dev/dma_heap/default_cma_region` and `reserved` are
  `root:root 0600`. As the user, the software ISP therefore has no buffer source (camera nodes
  themselves may still open through logind's uaccess ACLs on the active seat); as root it would
  take the 32 MiB CMA region. Fix to decide (an installed-system change, needs a yes):
  `sudo adduser user video` (undo `sudo deluser user video`), then log out and in.
