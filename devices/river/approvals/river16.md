# Approval sheet: river16

Rule: [README.md](README.md) and the lab's safety rules. This sheet covers only what is listed here.

## 1. The kernel

| | |
| --- | --- |
| Release | `7.1.3-river16-g78affa7cfdfc` |
| Boot image | `artifacts/river/river16/ramboot-7.1.3-river16-g78affa7cfdfc.img`, SHA-256 `a19f5bba0ffec229f8bae91749a2e67d895660812807dde1b33cdde2ee0c1d4d` |
| Module archive | `artifacts/river/river16/modules-7.1.3-river16-g78affa7cfdfc.tar`, SHA-256 `919cd29f9192ed5af20ab257728e233679f5fdcf0e342514cf605b9231d24487` |

## 2. What is new, and the review

Depth camera S5K5E9 on top of river13 (driver: Vitalii Skorkin's from PR #239; MCLK 19.2 MHz as the driver's PLL tables expect; shares the GPIO 50 VANA switch with the front camera). Both sensor drivers are blacklisted at boot. Reviews: [block-0 notes](../../../docs/research/river-block0-2026-12-10.md),
[block-0b notes](../../../docs/research/river-block0b-2026-12-11.md), roadmap status log.

## 3. Allowed actions (only these)

1. Copy the module archive to `/tmp`, check its SHA-256 against `artifacts/SHA256SUMS`, unpack it
   to `/usr/lib/modules/7.1.3-river16-g78affa7cfdfc/` (a new folder; refused if it exists), delete the archive.
2. Boot this kernel by the hands-free route (`reboot bootloader`, `fastboot boot` of the
   force-fastboot lk2nd, `fastboot boot` of the image above after checking its SHA-256).
3. `modprobe s5k5e9`, read its probe lines (chip ID 0x559b); `modprobe -r s5k5e9`.
4. `modprobe s5k4h7yx`, check the front camera still probes; `modprobe -r s5k4h7yx`.
- Reads: `dmesg`, `/proc/interrupts`, `/sys` and `/proc` files, `uptime`, battery voltage,
  `systemctl --failed`; copying logs back to the desktop (through `scripts/redact.sh`).
- Reboot to Nura's own kernel at the end, or at any stop; then `scripts/river-apply-fixes.sh --check`.

## 4. Pass criteria

Both sensors read their chip IDs and bind; no error flood; both powered off after unloading.

## 5. Not covered (a fresh yes each time)

Any frame capture (needs the camera tools first). Anything not listed above; any package install or installed file change.

## 6. Stop conditions (stop, reboot to Nura's kernel if possible, report)

- An unexpected reset or hang (a reset at boot is itself the result for river15: record it).
- Any Oops, BUG, SError, external abort, or an interrupt count climbing with nothing happening.
- A failed pass criterion: stop there, no retries with other settings.
- Battery below 3.6 V at rest.

## 7. Way back

Any reboot returns to Nura's kernel (RAM boot). Undo the module folder:
`sudo rm -r /usr/lib/modules/7.1.3-river16-g78affa7cfdfc`.

## 8. Approval

Approved by Alexander on 2026-12-11 in chat: "give me the command to install. I approve all
except the river11" (river11, 12, 13, 15 and 16 were offered).
