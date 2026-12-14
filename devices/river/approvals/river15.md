# Approval sheet: river15

Rule: [README.md](README.md) and the lab's safety rules. This sheet covers only what is listed here.

## 1. The kernel

| | |
| --- | --- |
| Release | `7.1.3-river15-ga49892903fcf` |
| Boot image | `artifacts/river/river15/ramboot-7.1.3-river15-ga49892903fcf.img`, SHA-256 `b27005da6b266c05c38e1f467545c1bd5ca739485e45631ac412325662eb8126` |
| Module archive | `artifacts/river/river15/modules-7.1.3-river15-ga49892903fcf.tar`, SHA-256 `88592cb7114163fb1feb951b35c10bb2c12ad406c4dd5f1c8a68aa0a20b472ba` |

## 2. What is new, and the review

Pin-claim test: GPIO 20-23 (the presumed rotation-sensor SPI pins) claimed as plain inputs at boot, nothing driven, plus the TLMM hog fix 981aefd53b3c; pinmux debug output on, so a successful claim prints `request pin 20 (gpio20)` to `23`. Reviews: [block-0 notes](../../../docs/research/river-block0-2026-12-10.md),
[block-0b notes](../../../docs/research/river-block0b-2026-12-11.md), roadmap status log.

## 3. Allowed actions (only these)

1. Copy the module archive to `/tmp`, check its SHA-256 against `artifacts/SHA256SUMS`, unpack it
   to `/usr/lib/modules/7.1.3-river15-ga49892903fcf/` (a new folder; refused if it exists), delete the archive.
2. Boot this kernel by the hands-free route (`reboot bootloader`, `fastboot boot` of the
   force-fastboot lk2nd, `fastboot boot` of the image above after checking its SHA-256).
3. No module loads. Watch the boot.
- Reads: `dmesg`, `/proc/interrupts`, `/sys` and `/proc` files, `uptime`, battery voltage,
  `systemctl --failed`; copying logs back to the desktop (through `scripts/redact.sh`).
- Reboot to Nura's own kernel at the end, or at any stop; then `scripts/river-apply-fixes.sh --check`.

## 4. Pass criteria

No reset at boot; stable for 5 minutes; the four `request pin 2x` lines from `1000000.pinctrl`; none of "invalid function", "error claiming hogs", "failed to select default state"; panel, touch, Wi-Fi, eMMC, SD and USB SSH work. A reset at boot is a valid result (TrustZone owns the pins): record it, the phone returns to Nura's kernel by itself.

## 5. Not covered (a fresh yes each time)

None. Anything not listed above; any package install or installed file change.

## 6. Stop conditions (stop, reboot to Nura's kernel if possible, report)

- An unexpected reset or hang (a reset at boot is itself the result for river15: record it).
- Any Oops, BUG, SError, external abort, or an interrupt count climbing with nothing happening.
- A failed pass criterion: stop there, no retries with other settings.
- Battery below 3.6 V at rest.

## 7. Way back

Any reboot returns to Nura's kernel (RAM boot). Undo the module folder:
`sudo rm -r /usr/lib/modules/7.1.3-river15-ga49892903fcf`.

## 8. Approval

Approved by Alexander on 2026-12-11 in chat: "give me the command to install. I approve all
except the river11" (river11, 12, 13, 15 and 16 were offered).
