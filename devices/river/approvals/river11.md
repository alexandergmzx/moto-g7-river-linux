# Approval sheet: river11

Rule: [README.md](README.md) and the lab's safety rules. This sheet covers only what is listed here.

## 1. The kernel

| | |
| --- | --- |
| Release | `7.1.3-river11-g68c946143d9f` |
| Boot image | `artifacts/river/river11/ramboot-7.1.3-river11-g68c946143d9f.img`, SHA-256 `15810d9d85b65929297b4b729788ec2156718cbdf2a33c77160bb96f53f34480` |
| Module archive | `artifacts/river/river11/modules-7.1.3-river11-g68c946143d9f.tar`, SHA-256 `65b436120266655487a56eaaa6e6155a5c51dc7524c29f4337a0727328808e5c` |

## 2. What is new, and the review

Daily kernel: touch as a panel follower, fuel gauge following the current (`qcom_qg.follow_current=1` on the command line), haptics reset released (PMI632 GPIO 8 high). Each piece passed on its own kernel on 2026-12-10 (river7, river3/river8, river4). Reviews: [block-0 notes](../../../docs/research/river-block0-2026-12-10.md),
[block-0b notes](../../../docs/research/river-block0b-2026-12-11.md), roadmap status log.

## 3. Allowed actions (only these)

1. Copy the module archive to `/tmp`, check its SHA-256 against `artifacts/SHA256SUMS`, unpack it
   to `/usr/lib/modules/7.1.3-river11-g68c946143d9f/` (a new folder; refused if it exists), delete the archive.
2. Boot this kernel by the hands-free route (`reboot bootloader`, `fastboot boot` of the
   force-fastboot lk2nd, `fastboot boot` of the image above after checking its SHA-256).
3. Leave it running on battery or USB for a soak of up to 24 h; reads every 30 min (battery percentage, voltage, current, charge counter, suspend counters, touch interrupt count).
- Reads: `dmesg`, `/proc/interrupts`, `/sys` and `/proc` files, `uptime`, battery voltage,
  `systemctl --failed`; copying logs back to the desktop (through `scripts/redact.sh`).
- Reboot to Nura's own kernel at the end, or at any stop; then `scripts/river-apply-fixes.sh --check`.

## 4. Pass criteria

Boots; touch bound; gauge capacity moves with use; no errors in 24 h; suspend/resume works if it happens.

## 5. Not covered (a fresh yes each time)

Nothing to load by hand: everything loads at boot as in Nura. Anything not listed above; any package install or installed file change.

## 6. Stop conditions (stop, reboot to Nura's kernel if possible, report)

- An unexpected reset or hang (a reset at boot is itself the result for river15: record it).
- Any Oops, BUG, SError, external abort, or an interrupt count climbing with nothing happening.
- A failed pass criterion: stop there, no retries with other settings.
- Battery below 3.6 V at rest.

## 7. Way back

Any reboot returns to Nura's kernel (RAM boot). Undo the module folder:
`sudo rm -r /usr/lib/modules/7.1.3-river11-g68c946143d9f`.

## 8. Approval

Not approved: Alexander declined this sheet on 2026-12-11 when approving river12, 13, 15 and 16.
