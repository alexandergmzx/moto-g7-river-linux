# Upgrading packages on river without losing the fixes

River's Nura system carries four local fixes ([fixes/README.md](../../devices/river/fixes/README.md)).
Three are files that packages do not own. Fix 4 (touch) is not: it replaces files that the
kernel package owns or that boot-deploy rewrites. This guide is the routine for `apk upgrade`.
Upgrading is a write on the phone: Alexander runs it.

## What can undo fix 4 (checked 2026-12-10)

| File | Owner | Rewritten when |
| --- | --- | --- |
| `/boot/dtbs/qcom/sdm632-motorola-river.dtb` | `linux-postmarketos-qcom-msm8953` (7.1.3-r2) | Any kernel package upgrade overwrites it with the stock dtb |
| `/boot/sdm632-motorola-river.dtb` | boot-deploy (no package) | Copied from the file above whenever mkinitfs runs: kernel, firmware, udev, deviceinfo or mkinitfs upgrades |
| `/lib/modules/7.1.3-msm8953/updates/himax_hx83112b.ko` | none | Never removed, but useless after a kernel upgrade: it only loads into 7.1.3-msm8953 |

So a kernel upgrade breaks touch twice over (stock dtb, module for the old kernel), and the
other triggers can bring back the stock dtb only if the file in `/boot/dtbs/qcom/` is stock.
Since 2026-12-10 both dtb copies are patched, so only the kernel package is a risk.

## Routine

1. List what would change, on the phone:

       apk update
       apk version -l '<'

2. If `linux-postmarketos-qcom-msm8953` is in the list, hold it (first time only; it adds a
   version constraint to `/etc/apk/world`):

       sudo apk add 'linux-postmarketos-qcom-msm8953=7.1.3-r2'

   Undo the hold later with `sudo apk add linux-postmarketos-qcom-msm8953` (no version).

3. Upgrade the rest:

       sudo apk upgrade

4. Before rebooting, from the desktop, check the fixes (read-only):

       scripts/river-apply-fixes.sh --check

   If fix 4 shows a stock dtb, re-apply it before the reboot: `scripts/river-apply-fixes.sh`
   with no option shows the exact commands for each missing fix and asks y/N.

5. Reboot, then run `--check` again and confirm touch, Wi-Fi and mobile data.

## When the kernel upgrade is wanted

Only once the touch driver is in the kernel (Luca Weiss's series upstream and in
msm8953-mainline) or the module has been rebuilt for the new version
([building-the-touch-module.md](building-the-touch-module.md)). Order: build the module for the
new kernel first, upgrade, re-apply fix 4 (new module plus patched dtb in both places), check,
reboot. Keep lk2nd fastboot (Volume Down only) as the way back.

## 2026-12-10 snapshot

15 upgrades pending, none of them the kernel, firmware, udev, deviceinfo, mkinitfs or
boot-deploy: libffi, libportal, libportal-gtk4, libseccomp, Python 3.14.11 (4 packages),
stevia (4), sudo-rs 0.2.16, wpa_supplicant 2.12.2 (2). Safe for the fixes; not installed yet.
