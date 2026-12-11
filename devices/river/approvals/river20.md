# Approval sheet: river20 (front and depth camera frames)

Rule: [README.md](README.md) and the lab's safety rules. This sheet covers only what is listed here.

## 1. The kernel

| | |
| --- | --- |
| Release | `7.1.3-river20-g052e7e822545` |
| Boot image | `artifacts/river/river20/ramboot-7.1.3-river20-g052e7e822545.img`, SHA-256 `e92efa504dc5e148b497c432330b504659d81c7175f02d92fb23a7b009bd6139` |
| Module archive | `artifacts/river/river20/modules-7.1.3-river20-g052e7e822545.tar`, SHA-256 `5456e2ca5657c5ae2440bfa18cebb49b4d90b038416cea3ad6ed1aee796ebd69` |
| Branch | `river-test20` = river16 + Hikmah Gumelar's tissot v5 patch 1/7 ([patches](../../../src/patches/river-test20/)) |
| Command line | `modprobe.blacklist=qcom_stats,ov12a10,s5k4h7yx,s5k5e9` |

## 2. What is new, and the review

River16's device tree unchanged (dtb byte-identical): front S5K4H7 on CCI0 0x10 and CSIPHY2,
depth S5K5E9 on CCI1 0x2d and CSIPHY0; CAMSS links them once both drivers are bound. New: the
PHY-timer clock fix that made the main camera stream (river17c). Both sensors here need a 200 MHz
PHY timer (from GPLL0/4, which always worked), not the fixed 100 MHz entry.

Review (one reviewer per driver, each re-checked by a second review): both "safe to try with plan".
- No set-format deadlock in either driver (the main camera's bug pattern is absent).
- Front: one mode, 3264x2448 SGRBG10. The driver advertises a 600 MHz link but its register table
  gives 350 MHz; the receiver's settle count may be one tick short, so it may deliver no frame.
  That fails safely (a capture timeout). Not to be "fixed" here: 350 MHz would pull other camera
  clocks onto the GPLL0/2 source.
- Depth: one mode, 2592x1944 SGRBG10, 2 lanes; default gain 32x is set to 2x before streaming.
- No hang detector in this kernel: every media command is wrapped in `timeout` and D-state tasks
  are checked by hand.

## 3. Allowed actions (only these)

1. Copy the module archive to `/tmp`, check its SHA-256 against `artifacts/SHA256SUMS`, unpack it
   to `/usr/lib/modules/7.1.3-river20-g052e7e822545/` (a new folder; refused if it exists), delete the archive.
2. Boot this kernel by the hands-free route (`reboot bootloader`, `fastboot boot` of the
   force-fastboot lk2nd, `fastboot boot` of the image above after checking its SHA-256).
3. `modprobe s5k4h7yx`, `modprobe s5k5e9` (both needed before CAMSS links the sensors).
4. **Front frame:** `media-ctl` links csiphy2 -> csid0 -> ispif0 -> vfe0_rdi0, formats
   SGRBG10_1X10/3264x2448 on those pads; `v4l2-ctl` on msm_vfe0_video0: format pgAA 3264x2448
   (bytes per line 4080, image 9,987,840), one capture after skipping 4 to `/tmp/front.raw`.
   If the frame is dark: one recapture with `analogue_gain=128`.
5. **Depth frame** (only if step 4 ended cleanly, frame or not): disable the link csiphy2 -> csid0
   (`[0]`), link csiphy0 -> csid0, formats SGRBG10_1X10/2592x1944 on the path; `analogue_gain=64`
   on the sensor; msm_vfe0_video0 pgAA 2592x1944 (bytes per line 3240, image 6,298,560), one capture
   to `/tmp/depth.raw`. One recapture at gain 32 (all clipped) or 256 (black) at most.
6. Every `media-ctl`/`v4l2-ctl` under `timeout 10` (captures `timeout 20`).
7. `modprobe -r s5k4h7yx s5k5e9` at the end.
- Reads: `dmesg`, `/proc/interrupts`, `/sys`, `fuser` on the media nodes, `ps` for D-state
  tasks, debugfs (read only) `clk/clk_summary` and the `clk_rate`/`clk_parent`/`clk_enable_count`
  files of the camera clocks, `regulator/regulator_summary`, `pm_genpd/pm_genpd_summary`; battery.
- On the desktop: `scripts/raw10-to-png.py` on the frames (kept out of git).
- Reboot to Nura's own kernel at the end, or at any stop; then `scripts/river-apply-fixes.sh --check`.

## 4. Pass criteria (per camera)

- Both drivers bound (1-0010, 2-002d), no identify, CCI, regulator or reset error; media-ctl shows
  each sensor linked to its CSIPHY; every link and format command returns 0 in time.
- The capture returns 0 in time; the file has exactly the expected size and is not constant.
- No kernel message during the capture: no CSID/CSIPHY/ISPIF/VFE error, "stuck at 'off'", EBUSY,
  IOMMU fault, WARN or Oops; no D-state task.
- Afterwards: the CSIPHY timer of that camera reads parent `gpll0` at about 200 MHz; no camera clock
  on `gpll0_early_div`; the camera supplies (GPIO 50 switch, L22, L23) off with 0 users.
- Not required: colour order, orientation, exposure quality.

## 5. Not covered (a fresh yes each time)

Any change of link frequency, lanes or path other than the ones above; the main camera; the flash
LED; more captures than listed; anything not listed above.

## 6. Stop conditions (stop, reboot to Nura's kernel if possible, report)

- A capture timeout or STREAMON error (front: probably the link frequency; record it, no retry with
  other settings). The depth step may still run only if the front stop left no error, no D-state
  task and the supplies off; otherwise reboot first and report.
- A command that does not return in its timeout, a D-state task, an error repeated more than
  about 10 times, an IOMMU fault, a WARN or Oops (the known `pclk0` boot warning excepted), an
  unexpected reset; another process holding the media nodes.
- Battery below 3.6 V at rest.

## 7. Way back

Any reboot returns to Nura's kernel (RAM boot). Undo the module folder:
`sudo rm -r /usr/lib/modules/7.1.3-river20-g052e7e822545`.

## 8. Approval

Approved by Alexander on 2026-12-11 in chat: "yes, I approve river19b and river20, run them" (river19b Part B waits until he says he is at the desk).
