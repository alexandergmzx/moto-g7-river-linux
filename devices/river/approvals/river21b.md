# Approval sheet: river21b (everything that passed, in one kernel, loading by itself)

Rule: [README.md](README.md) and the lab's safety rules. This sheet covers only what is listed here.

## 1. The kernel

| | |
| --- | --- |
| Release | `7.1.3-river21b-ge81dce618190` |
| Boot image | `artifacts/river/river21b/ramboot-7.1.3-river21b-ge81dce618190.img`, SHA-256 `fa36bde4bdb154ca4a4ce97598fde380ee3e27db3a77ac94cdc989de3c21adb5` |
| Module archive | `artifacts/river/river21b/modules-7.1.3-river21b-ge81dce618190.tar`, SHA-256 `01ce504aac131a19eff0ea6ef2f96b98c2fe862691b7ff6418f13909e2284f7b` |
| Branch | `river-test21b` = river-custom + 32 commits ([patches](../../../src/patches/river-test21b/)) |
| Command line | the phone's own + `panic=10 modprobe.blacklist=qcom_stats`: **nothing new is blacklisted** |

## 2. What is new, and the review

The first kernel with everything that passed today, loading at boot without manual steps:
touch and battery gauge (river-custom), audio (river9b), the three cameras together (main from
river17c, front and depth from river20, the clock fix), the rotation sensor with its mount
matrix (river19b). New code: (1) three ordering changes so audio comes up by itself in a working
order (the ADSP loader waits for the SLIMbus controller; the codec is held awake and the SLIMbus
device waits for it; the card waits for the bus address); (2) a **kernel volume cap**: the card
makes `HPOUT1 Digital Volume` report 0..120 and clips the boot value 128 to 120, so PipeWire,
Phosh or alsactl cannot exceed the ceiling.

Review ([notes](../../../docs/research/river-daily-prep-2026-12-11.md)): "safe to try with plan".
Every property of each passing device tree is present unchanged; config as river9b plus the
camera and IMU modules. The review's points are built into sections 3-6: the boot order is new
(the hand order is the fallback); the SLIMbus controller waits once, 1 s, for the ADSP (no retry);
the card now appears with PipeWire running, made safe by the cap. River21b = river21 + the cap
commit with its return check fixed (same dtb and config).

## 3. Allowed actions (only these)

1. Copy the module archive to `/tmp`, check its SHA-256 against `artifacts/SHA256SUMS`, unpack it
   to `/usr/lib/modules/7.1.3-river21b-ge81dce618190/` (a new folder; refused if it exists), delete the archive.
2. Boot this kernel by the hands-free route (`reboot bootloader`, `fastboot boot` of the
   force-fastboot lk2nd, `fastboot boot` of the image above after checking its SHA-256).
3. **Boot checks** (reads): the dmesg order ("CS47L35 silicon revision", "SLIM controller
   Registered", "laddr 0x8a", card rivercs47l35); `/sys/kernel/debug/devices_deferred`;
   `spi0.0/power/control`; `amixer cget` of `HPOUT1 Digital Volume` (range and value) and the
   HPOUT1 routing; `lsmod`; the three camera sensors bound and `media-ctl -p` links; the IMU's IIO
   devices and `mount_matrix`; touch, gauge, Wi-Fi, remoteprocs; `/proc/interrupts` twice 60 s apart.
4. **Audio:** stop the PipeWire, WirePlumber and feedbackd user services for this boot; routing and
   level exactly as river9b (`HPOUT1 Digital Volume` 96, never above 96 here); river9b's steps 6
   (four 2 s tones in one call) and 8 (20 starts) with PC line-in recordings and
   `scripts/tone-segments.py`; `aplay` under `timeout -k`.
5. **Cameras:** one capture each from the main camera (river17c's steps, 1280x720 pRAA on the
   csiphy1 path) and the front camera (river20's steps, 3264x2448 pgAA on the csiphy2 path,
   unlinking the previous path first), `media-ctl`/`v4l2-ctl` under `timeout`.
6. **Rotation sensor:** five raw reads and the `mount_matrix`.
7. Reads throughout: `dmesg`, `/proc`, `/sys`, debugfs read-only (clocks, regulators, genpd,
   devices_deferred), battery; copying logs and frames back (frames stay out of git).
8. Reboot to Nura's own kernel at the end, or at any stop; then `scripts/river-apply-fixes.sh --check`.

## 4. Pass criteria

- Boot: audio, cameras and IMU up with no manual `modprobe`; `devices_deferred` empty;
  `spi0.0/power/control` = on; `HPOUT1 Digital Volume` reports a maximum of 120 and a value of at
  most 120; routing None until set; no interrupt count climbing while idle; touch, Wi-Fi, gauge as
  on river-custom.
- Audio: as river9b steps 6 and 8 (rc 0, no `-11`, the expected tone count and level, no click).
- Cameras: each capture returns 0 with the expected size and a non-constant frame; no camera error.
- IMU: mount_matrix `1, 0, 0; 0, -1, 0; 0, 0, -1`; 1 g in total.

## 5. Not covered (a fresh yes each time)

Installing the UCM files or any other file; adding the user to a group; PipeWire playback through
Phosh; suspend in this boot; the speaker, earpiece and microphones; a volume above 96; the depth
camera; anything not listed above.

## 6. Stop conditions (stop, reboot to Nura's kernel if possible, report)

- "QMI wait timeout" or no "SLIM controller Registered" (no audio this boot; an ADSP restart would
  need its own yes); audio devices left in `devices_deferred`; a card that does not appear.
  Fallback after a stop: river9b's hand order on river9b, not retried on this kernel.
- `HPOUT1 Digital Volume` reporting a maximum above 120 or a value above 120.
- Any `-11`, aplay hang (rc 124/137), click, failed tone criterion.
- A camera capture timeout, STREAMON error, D-state task lasting over 5 s, an IOMMU fault.
- An ADSP crash or state change; an unexpected reset or hang; any Oops, BUG, WARN, SError (the
  known `pclk0` boot warning excepted); touch or Wi-Fi broken.
- Battery below 3.6 V at rest.

## 7. Way back

Any reboot returns to Nura's kernel (RAM boot). Undo the module folder:
`sudo rm -r /usr/lib/modules/7.1.3-river21b-ge81dce618190`.

## 8. Approval

Approved by Alexander on 2026-12-11 in chat: "yes, I approve river21b, run it".

## 9. Run 1 and a proposed amendment (not approved yet)

Run 1 (2026-12-11) stopped after the boot checks: everything came up by itself, but the
routing was not None at boot, because `alsa-restore.service` restored the mixer state saved at
the end of earlier sessions (volume 48). Log: [2026-12-11-river21b-combined.txt](../logs/2026-12-11-river21b-combined.txt).
Proposed for run 2, only with a fresh yes: the boot criterion reads "HPOUT1 Digital Volume reports
max 120 and a value of at most 120; routing as restored or None"; then steps 4-8 unchanged.

Run 2 with the amended boot criterion approved by Alexander on 2026-12-11 in chat: "yes, rerun river21b with the reworded check".
