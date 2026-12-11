# Approval sheet: river17c (main camera, first frame, clock fix)

Rule: [README.md](README.md) and the lab's safety rules. This sheet covers only what is listed here.

## 1. The kernel

| | |
| --- | --- |
| Release | `7.1.3-river17c-g33042168a090` |
| Boot image | `artifacts/river/river17c/ramboot-7.1.3-river17c-g33042168a090.img`, SHA-256 `9dd1f44fafe7f6a3df3135ce2228b6703888c232d0991ce1e1f8d4eeeec08963` |
| Module archive | `artifacts/river/river17c/modules-7.1.3-river17c-g33042168a090.tar`, SHA-256 `ed9c772334ad27f71ae8c04a93094936a008aff629739566acc4982a7da2c8aa` |
| Branch | `river-test17c` = river13 + 4 commits ([patches](../../../src/patches/river-test17c/)) |
| Command line | `modprobe.blacklist=qcom_stats,ov12a10,s5k4h7yx,s5k5e9` |

## 2. What is new, and the review

The main camera OV12A10 (driver: Hikmah Gumelar's tissot v5 series, 720p only) on CCI0 address
0x36 and CSIPHY1, supply switches GPIO 47 and 35, reset GPIO 40. River17b (2026-12-11) bound
and linked the sensor but failed at stream start: `gcc_camss_csi1phytimer_clk status stuck at
'off'`, EBUSY ([log](../logs/2026-12-11-river17b-main-camera.txt)). River17c adds one commit to
river17b: **Hikmah Gumelar's tissot v5 patch 1/7** (`clk: qcom: gcc-msm8953: fix
csi_phytimer_clk_src 100MHz parent`), which feeds the camera PHY timer's 100 MHz from GPLL0/8
instead of a source that does not run on this chip. Its author tested it on the Mi A1 with the
same sensor, which had the same "stuck at off" error. Cause analysis (three independent analyses, each
cross-checked): [notes](../../../docs/research/river-fix-round-2-2026-12-11.md#river17c).
The two river17b changes it keeps:

1. The front camera's node is removed from this dtb, so the main camera is CAMSS's only sensor.
   River16 showed CAMSS links nothing until every sensor in the device tree has bound.
2. A self-deadlock in the driver's set-format call is fixed (it took a lock the media core
   already holds); without it, the first format command would hang.

Same sensor and steps as river17b. Review of river17c: "safe to try with plan" (one line, the
built kernel holds it, dtb identical to river17b; two sheet wordings fixed as asked). Use river13 for the front camera; this kernel has none.

## 3. Allowed actions (only these)

1. Copy the module archive to `/tmp`, check its SHA-256 against `artifacts/SHA256SUMS`, unpack it
   to `/usr/lib/modules/7.1.3-river17c-g33042168a090/` (a new folder; refused if it exists),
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
  (read only), the clock files `/sys/kernel/debug/clk/csi1phytimer_clk_src/{clk_parent,clk_rate}`,
  `/sys/kernel/debug/clk/gcc_camss_csi1phytimer_clk/clk_enable_count` and
  `/sys/kernel/debug/clk/clk_summary`, `/sys/kernel/debug/pm_genpd/pm_genpd_summary` (read only; never a clock or domain write knob), `uptime`, battery voltage; copying logs and the frames back to the desktop.
- On the desktop: `scripts/raw10-to-png.py` on the frames. Frames show whatever the camera faces:
  they stay out of git, in the scratch folder.
- Reboot to Nura's own kernel at the end, or at any stop; then `scripts/river-apply-fixes.sh --check`.

## 4. Pass criteria

- ov12a10 binds with no "failed to identify", CSI-2, clock, regulator or reset error; CAMSS
  finishes setup (a `/dev/v4l-subdev` node and a video4linux name "ov12a10 N-0036").
- `media-ctl -p` shows ov12a10 linked to msm_csiphy1; the sensor-pad format call returns.
- No "stuck at 'off'" warning and no EBUSY at stream start; after the capture (CAMSS sets the
  rate only at stream start; the setting stays after stop) `csi1phytimer_clk_src` reads parent
  `gpll0` (river17b: `gpll0_early_div`) at 99,999,975-100,000,000 Hz.
- One frame of 1,152,000 bytes whose content is not constant; no CSID, CSIPHY, ISPIF or VFE error.
- Afterwards the camera supplies (GPIO 47 and 35 switches, L22, L2) are off with use count 0.

## 5. Not covered (a fresh yes each time)

The front or depth camera; any other register, address or resolution; the flash LED; more
than the captures listed; anything not listed above.

## 6. Stop conditions (stop, reboot to Nura's kernel if possible, report)

- "failed to identify" (record `ret` and `id`: `-6` with id 0 means nothing answered at 0x36,
  possibly a second-source sensor; an ID with a different high byte points at the register).
- A "stuck at 'off'" warning or any other kernel WARN, or EBUSY at stream start.
- CCI timeouts, any probe error, an error repeated more than about 10 times, an IOMMU fault.
- Any `media-ctl` or `v4l2-ctl` command that does not return within its timeout, or a task in D state.
- An unexpected reset or hang; any Oops, BUG, SError, external abort; display or touch broken.
- Supplies still on after the stream stops: `modprobe -r ov12a10`, then reboot.
- Battery below 3.6 V at rest.

## 7. Way back

Any reboot returns to Nura's kernel (RAM boot). Undo the module folder:
`sudo rm -r /usr/lib/modules/7.1.3-river17c-g33042168a090`.

## 8. Approval

Approved by Alexander on 2026-12-11 in chat: "yes, I approve river17c, run both".
