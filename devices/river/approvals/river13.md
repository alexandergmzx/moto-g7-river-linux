# Approval sheet: river13

Rule: [README.md](README.md) and the lab's safety rules. This sheet covers only what is listed here.

## 1. The kernel

| | |
| --- | --- |
| Release | `7.1.3-river13-g513bf05ad1e3` |
| Boot image | `artifacts/river/river13/ramboot-7.1.3-river13-g513bf05ad1e3.img`, SHA-256 `dd13b3964f10a00f1079b92d9521a275e23b4444d2dae89580aeab5061419ce4` |
| Module archive | `artifacts/river/river13/modules-7.1.3-river13-g513bf05ad1e3.tar`, SHA-256 `8bdba2a5c34513a02160e6fd2bedf8bb72308f91af7fa51366fd61d6eecbe522` |

## 2. What is new, and the review

Front camera S5K4H7 on top of river12 (driver: Luca Weiss's WIP from PR #239; wiring from Val Packett's commit, VANA switch not always-on). The sensor driver is blacklisted at boot. Reviews: [block-0 notes](../../../docs/research/river-block0-2026-12-10.md),
[block-0b notes](../../../docs/research/river-block0b-2026-12-11.md), roadmap status log.

## 3. Allowed actions (only these)

1. Copy the module archive to `/tmp`, check its SHA-256 against `artifacts/SHA256SUMS`, unpack it
   to `/usr/lib/modules/7.1.3-river13-g513bf05ad1e3/` (a new folder; refused if it exists), delete the archive.
2. Boot this kernel by the hands-free route (`reboot bootloader`, `fastboot boot` of the
   force-fastboot lk2nd, `fastboot boot` of the image above after checking its SHA-256).
3. `modprobe s5k4h7yx` once; read its probe lines (chip ID). Without the camera tools (decision pending: `v4l-utils`, `libcamera-tools`) no frame capture: probe and ID only.
4. `modprobe -r s5k4h7yx` afterwards.
- Reads: `dmesg`, `/proc/interrupts`, `/sys` and `/proc` files, `uptime`, battery voltage,
  `systemctl --failed`; copying logs back to the desktop (through `scripts/redact.sh`).
- Reboot to Nura's own kernel at the end, or at any stop; then `scripts/river-apply-fixes.sh --check`.

## 4. Pass criteria

The driver reads the chip ID and binds; CAMSS links the sensor (a `/dev/v4l-subdev` node for it); no CSID/CSIPHY error flood; after unloading, the sensor is powered off (GPIO 50 low).

## 5. Not covered (a fresh yes each time)

Any frame capture (needs the camera tools first, a package install: a fresh yes). Anything not listed above; any package install or installed file change.

## 6. Stop conditions (stop, reboot to Nura's kernel if possible, report)

- An unexpected reset or hang (a reset at boot is itself the result for river15: record it).
- Any Oops, BUG, SError, external abort, or an interrupt count climbing with nothing happening.
- A failed pass criterion: stop there, no retries with other settings.
- Battery below 3.6 V at rest.

## 7. Way back

Any reboot returns to Nura's kernel (RAM boot). Undo the module folder:
`sudo rm -r /usr/lib/modules/7.1.3-river13-g513bf05ad1e3`.

## 8. Approval

Approved by Alexander on 2026-12-11 in chat: "give me the command to install. I approve all
except the river11" (river11, 12, 13, 15 and 16 were offered).
