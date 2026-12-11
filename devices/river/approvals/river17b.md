# Approval sheet: river17b (main camera, first frame)

Rule: [README.md](README.md) and the lab's safety rules. This sheet covers only what is listed here.

## 1. The kernel

| | |
| --- | --- |
| Release | `7.1.3-river17b-g44c382528e33` |
| Boot image | `artifacts/river/river17b/ramboot-7.1.3-river17b-g44c382528e33.img`, SHA-256 `f6f8262ee81b161afe226abe2ec11d45bf177568b0f3d6f690f49074312ac34f` |
| Module archive | `artifacts/river/river17b/modules-7.1.3-river17b-g44c382528e33.tar`, SHA-256 `292b9e12135d06154a585ede2c8eef76c704d735a8ab91da89af149310568bf3` |
| Branch | `river-test17b` = river13 + 3 commits ([patches](../../../src/patches/river-test17b/)) |
| Command line | `modprobe.blacklist=qcom_stats,ov12a10,s5k4h7yx,s5k5e9` |

## 2. What is new, and the review

The main camera OV12A10 (driver: Hikmah Gumelar's tissot v5 series, 720p only) on CCI0 address
0x36 and CSIPHY1, supply switches GPIO 47 and 35, reset GPIO 40. Two changes since the first
river17 build:

1. The front camera's node is removed from this dtb, so the main camera is CAMSS's only sensor.
   River16 showed CAMSS links nothing until every sensor in the device tree has bound.
2. A self-deadlock in the driver's set-format call is fixed (it took a lock the media core
   already holds); without it, the first format command would hang.

Review: "safe to try with plan". Use river13 for the front camera; this kernel has none.

## 3. Allowed actions (only these)

1. Copy the module archive to `/tmp`, check its SHA-256 against `artifacts/SHA256SUMS`, unpack it
   to `/usr/lib/modules/7.1.3-river17b-g44c382528e33/` (a new folder; refused if it exists),
   delete the archive.
2. Boot this kernel by the hands-free route (`reboot bootloader`, `fastboot boot` of the
   force-fastboot lk2nd, `fastboot boot` of the image above after checking its SHA-256).
3. `modprobe ov12a10` once; read its probe lines.
4. If it binds: `media-ctl` (print, the three links csiphy1 → csid0 → ispif0 → vfe0_rdi0, the
   1280x720 SRGGB10 formats on those pads) and `v4l2-ctl` (set format, one capture of one frame
   after skipping 4, to `/tmp/main.raw`), each wrapped in `timeout 10` (the capture in `timeout 20`).
   If the frame is black: one recapture with `analogue_gain=1024`; and one capture with
   `test_pattern=2` (colour bars) to check the data path apart from the lens.
5. `modprobe -r ov12a10` at the end.
- Reads: `dmesg`, `/proc/interrupts`, `/sys` and `/proc` files, the regulator summary in debugfs
  (read only), `uptime`, battery voltage; copying logs and the frames back to the desktop.
- On the desktop: `scripts/raw10-to-png.py` on the frames. Frames show whatever the camera faces:
  they stay out of git, in the scratch folder.
- Reboot to Nura's own kernel at the end, or at any stop; then `scripts/river-apply-fixes.sh --check`.

## 4. Pass criteria

- ov12a10 binds with no "failed to identify", CSI-2, clock, regulator or reset error; CAMSS
  finishes setup (a `/dev/v4l-subdev` node and a video4linux name "ov12a10 N-0036").
- `media-ctl -p` shows ov12a10 linked to msm_csiphy1; the sensor-pad format call returns.
- One frame of 1,152,000 bytes whose content is not constant; no CSID, CSIPHY, ISPIF or VFE error.
- Afterwards the camera supplies (GPIO 47 and 35 switches, L22, L2) are off with use count 0.

## 5. Not covered (a fresh yes each time)

The front or depth camera; any other register, address or resolution; the flash LED; more
than the captures listed; anything not listed above.

## 6. Stop conditions (stop, reboot to Nura's kernel if possible, report)

- "failed to identify" (record `ret` and `id`: `-6` with id 0 means nothing answered at 0x36,
  possibly a second-source sensor; an ID with a different high byte points at the register).
- CCI timeouts, any probe error, an error repeated more than about 10 times, an IOMMU fault.
- Any `media-ctl` or `v4l2-ctl` command that does not return within its timeout, or a task in D state.
- An unexpected reset or hang; any Oops, BUG, SError, external abort; display or touch broken.
- Supplies still on after the stream stops: `modprobe -r ov12a10`, then reboot.
- Battery below 3.6 V at rest.

## 7. Way back

Any reboot returns to Nura's kernel (RAM boot). Undo the module folder:
`sudo rm -r /usr/lib/modules/7.1.3-river17b-g44c382528e33`.

## 8. Approval

Approved by Alexander on 2026-12-11 in chat: "yes, I approve" (river9b, river17b and river18 were offered together).
