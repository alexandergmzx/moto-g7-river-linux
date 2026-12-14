# Approval sheet: river12

Rule: [README.md](README.md) and the lab's safety rules. This sheet covers only what is listed here.

## 1. The kernel

| | |
| --- | --- |
| Release | `7.1.3-river12-g1195dad63f45` |
| Boot image | `artifacts/river/river12/ramboot-7.1.3-river12-g1195dad63f45.img`, SHA-256 `45cad171dc6b7cd5459e1b6be2376fbf71f3051697668f1b7d68d0585a8c532a` |
| Module archive | `artifacts/river/river12/modules-7.1.3-river12-g1195dad63f45.tar`, SHA-256 `8306450de0fd7881c0133de405d55d3d202017dbbdce6f324461bfd1ff6e2eca` |

## 2. What is new, and the review

Camera platform only: CAMSS and CCI enabled, no sensors (wiring from Val Packett's commit). Review: nothing powered or sent on the camera buses at probe. Reviews: [block-0 notes](../../../docs/research/river-block0-2026-12-10.md),
[block-0b notes](../../../docs/research/river-block0b-2026-12-11.md), roadmap status log.

## 3. Allowed actions (only these)

1. Copy the module archive to `/tmp`, check its SHA-256 against `artifacts/SHA256SUMS`, unpack it
   to `/usr/lib/modules/7.1.3-river12-g1195dad63f45/` (a new folder; refused if it exists), delete the archive.
2. Boot this kernel by the hands-free route (`reboot bootloader`, `fastboot boot` of the
   force-fastboot lk2nd, `fastboot boot` of the image above after checking its SHA-256).
3. No module loads by hand (camss and cci load at boot from the module folder).
- Reads: `dmesg`, `/proc/interrupts`, `/sys` and `/proc` files, `uptime`, battery voltage,
  `systemctl --failed`; copying logs back to the desktop (through `scripts/redact.sh`).
- Reboot to Nura's own kernel at the end, or at any stop; then `scripts/river-apply-fixes.sh --check`.

## 4. Pass criteria

`qcom_camss` and `i2c_qcom_cci` loaded; exactly two Qualcomm-CCI adapters; `/sys/class/video4linux/*/name` lists msm_csiphy0-2, msm_csid0-2, msm_ispif, msm_vfe nodes; display, touch, Wi-Fi unaffected; no CCI reset timeout.

## 5. Not covered (a fresh yes each time)

None. Anything not listed above; any package install or installed file change.

## 6. Stop conditions (stop, reboot to Nura's kernel if possible, report)

- An unexpected reset or hang (a reset at boot is itself the result for river15: record it).
- Any Oops, BUG, SError, external abort, or an interrupt count climbing with nothing happening.
- A failed pass criterion: stop there, no retries with other settings.
- Battery below 3.6 V at rest.

## 7. Way back

Any reboot returns to Nura's kernel (RAM boot). Undo the module folder:
`sudo rm -r /usr/lib/modules/7.1.3-river12-g1195dad63f45`.

## 8. Approval

Approved by Alexander on 2026-12-11 in chat: "give me the command to install. I approve all
except the river11" (river11, 12, 13, 15 and 16 were offered).
