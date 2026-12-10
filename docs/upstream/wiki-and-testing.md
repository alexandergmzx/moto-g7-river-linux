# v26.12 test report and the Nura wiki

The most time-sensitive item: Nura v26.12 testing ends **2026-12-13**. Checked
2026-12-10 (UTC).

**AI policy:** issue comments fall under Nura's AI policy; the wiki rules add "avoiding:
AI/LLMs assisted writing"
([wiki rules](https://wiki.nura.eco/wiki/Help:Wiki_editor%27s_guide/Wiki_rules_and_style_guide)).
Alexander writes the report and any wiki edit himself. Below are the facts to draw on, with
where each comes from, not text to post.

## Test report in pmaports issue 5102

| Fact | Source |
| --- | --- |
| [Issue 5102](https://gitlab.nura.eco/nura/pmaports/-/work_items/5102) "Testing v26.12": testing 2026-12-07 to 2026-12-13; `device-qcom-msm8953` not yet ticked. | issue, fetched 2026-12-10 |
| Testers fill [the template](https://wiki.nura.eco/wiki/Kernel_upgrade_testing#Stable_release_testing) (Device, UI, installation method, image, init system, then checkboxes for hardware, sound, connectivity, camera, extra notes, verdict). Bugs: open an issue tagging the device maintainer and mention it in 5102. Help: the [testing chat](https://wiki.nura.eco/wiki/Matrix_and_IRC). | issue text |
| Prebuilt-image testers should upgrade all packages and reboot after a kernel upgrade before testing. | issue text |
| Commenting needs a gitlab.nura.eco account (admin approval, about a day): register now. | [GitLab docs](https://docs.nura.eco/policies-and-processes/development/gitlab.html) |

### Where the evidence is (river, 2026-12-09)

An index for Alexander, sorted by topic, not by the template. He fills the template from his
own notes and tests; no wording from this file is copied into the issue. D =
[device.md](../../devices/river/device.md), F = [fixes/README.md](../../devices/river/fixes/README.md),
L = `devices/river/logs/`.

| Topic | Where | Raw observation |
| --- | --- | --- |
| Image and install path | D Timeline; D Images | `userdata` refused by Motorola fastboot ("flash permission denied"), accepted by lk2nd fastboot |
| Image changes | D Timeline | Flashed rootfs: made from the official image (SSH by key and other local settings) |
| Packages | not recorded | No `apk upgrade` recorded before the 2026-12-09 results; see the note below |
| Touch | D Touchscreen; F section 4; L `2026-12-09-nura-dmesg.txt` line 371 | `novatek-nvt-ts 0-0001: Error reading from 0x78: -6`; panel is a replacement BOE with Himax HX83112A at 0x48 |
| Wi-Fi | F section 1; L `2026-12-09-nura-dmesg.txt` lines 539 to 540 | `Failed to load nv file qcom/msm8953/motorola/river/WCNSS_qcom_wlan_nv.bin: -2` |
| Modem | F sections 2 and 3; L `2026-12-09-nura-modem-fixed.txt` line 610 | `rmtfs ... failed to open '/dev/disk/by-partlabel/fsg'`; phone has `fsg_a`/`fsg_b` |
| Mobile data | F "Mobile data"; D Timeline; D Network | ping 20/20, 5 MB at 1.65 MB/s on the second SIM; first SIM had no data plan |
| SMS, calls | D Timeline; D What works | RP cause 21 on the first line; sent and received on the second; call to *264 active, no audio; incoming call not tested |
| 2G/3G/4G | D Network | Measured values in that section |
| Sensors, audio, haptics | D What works | Marked broken (known) |
| Not yet tested | D What works (no row or empty cell) | GPS, OTG, cameras, Bluetooth pairing, incoming call, brightness control, volume keys under Nura |

### Added 2026-12-10: Nura v26.12's own kernel (7.1.3-msm8953)

These are about the release itself (with the local fixes 1-4 where noted).

| Topic | Where | Raw observation |
| --- | --- | --- |
| Charging | L `2026-12-10-charging-and-sleep.txt` | Does not charge while Nura runs: PMI632 charger register 0x1006 = 0x47 (DISABLE), enable bit 0x1042 = 0, from 19 s of uptime on; USB only powers the phone. Motorola's fastboot charges ("Battery OK (Charging)") |
| Battery level | D What works | No percentage: the kernel has no fuel-gauge or charger driver. Voltage readable from the PMI632 ADC (`vbat_sns`) |
| Suspend | L `2026-12-10-hx83112a-luca-v1.txt` (suspend section) | s2idle works: 146 s asleep, Power key wakes; waking needs two presses (the screen blinks and goes dark after the first); with USB plugged it wakes again within a second |
| Display messages around suspend | same log | `panel-boe-624-v0 1a94000.dsi.0: sending DCS SET_DISPLAY_OFF failed: -110` once while suspending and once after resume |
| microSD | D What works | UHS SDR104, 74 MB/s read (512 MB, `dd` direct) |
| Bluetooth | worklist "Verified on the phone" | Controller up (`hci0`, powered); no device paired |
| Touch with Luca Weiss's series | L `2026-12-10-hx83112a-luca-v1.txt` | Full checklist passed on the replacement BOE panel; this is a kernel series, not part of v26.12 |
| Torch / flash | D What works | No flash LED driver in v26.12's kernel |
| Package upgrade | L `2026-12-10-platform-readonly.txt` | Still not done: 15 upgrades pending on 2026-12-10, none of them kernel, firmware or boot packages (see [upgrading-river.md](../guides/upgrading-river.md)) |

### Only on self-built test kernels (not v26.12; useful for the extra notes, if at all)

Kernel v7.1.3-r0 plus pending series, booted from RAM: fuel gauge (percentage, current,
temperature) and torch work; sleep current measured at 30.6 mA; the SoC never reaches its
RPM low-power modes. Logs: `2026-12-10-river1-testkernel.txt`,
`2026-12-10-river3-sleep-current.txt`.

**Package upgrade.** Issue 5102 asks prebuilt-image testers to upgrade all packages first.
The results above come from the image as installed on 2026-12-09; no `apk upgrade` is
recorded. Upgrading the kernel package replaces `/boot` (the patched dtb) and invalidates the
touch module ([building-the-touch-module.md](../guides/building-the-touch-module.md)). So
either report without upgrading and say so, or plan the module rebuild before upgrading.

Bugs worth an issue each (tag the device maintainer; check for duplicates first): river
Wi-Fi NV file, rmtfs slot, tqftpserv per-phone files. These are the issues described in
[pmaports.md](pmaports.md) and [rmtfs-tqftpserv.md](rmtfs-tqftpserv.md); one combined
modem issue is also reasonable. Touch on the BOE panel is a kernel/lk2nd matter, not a
pmaports bug.

Checklist before posting:

- [ ] No serial, IMEI, phone number, ICCID or Wi-Fi name in anything pasted (logs through
      `scripts/redact.sh`).
- [ ] Clear which results need local fixes and which are stock.
- [ ] Note the replacement screen, so others do not assume all river units have the BOE panel.

## Wiki

| Fact | Source |
| --- | --- |
| [River page](https://wiki.nura.eco/wiki/Motorola_Moto_G7_(motorola-river)): maintainer ValPackett (last content edit 2026-03-10). Infobox: touch Y, Wi-Fi Y, mobile data Y, SMS Y, calls P, audio N, haptics N, accel/magnet/light/proximity N. | page source (`action=raw`) |
| The Y marks for touch and Wi-Fi probably reflect Val's Tianma-N phone: v26.12 ships neither the river NV file nor BOE touch support. Do not downgrade them unilaterally. | check pass |
| [MSM8953 SoC page](https://wiki.nura.eco/wiki/Qualcomm_Snapdragon_450/625/626/632_(MSM8953)): its Motorola modem note (around line 232) still points to a patched tqftpserv fork and `/tmp`. | page source |
| Account: username, password, email, real name, captcha. Discussion: nura/wiki issues on gitlab.nura.eco and `#wiki:nura.eco`. Device owners use `{{Owns device}}` on their user page. Large changes can be drafted under the user's own page first. | [editor's guide](https://wiki.nura.eco/wiki/Help:Wiki_editor%27s_guide); Template:Device owners |

Route: after the fixes land (or are at least agreed), talk to ValPackett about the river
status: a panel/touch variant table (Tianma-N NT36672A; Tianma-H probably HX83112A or
HX83112B; BOE HX83112A), which fields depend on the panel, and the modem notes. Then fix the
outdated note on the SoC page.

Checklist:

- [ ] Wiki account ready; `{{Owns device}}` for river on the user page.
- [ ] ValPackett contacted before editing her page.
- [ ] Every claim backed by a test on this phone or a merged change; link merged MRs/PRs.

## Open questions

- Does ValPackett already have river fixes in progress?
- Which panels do other river owners have? (lk2nd prints the panel name.)
