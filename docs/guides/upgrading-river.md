# Upgrading packages on river without losing the fixes

River's Nura system carries four local fixes ([fixes/README.md](../../devices/river/fixes/README.md)).
Three are files that packages do not own. Fix 4 (touch) is not: it replaces files that the
kernel package owns or that boot-deploy rewrites. This guide is the routine for `apk upgrade`.
Upgrading is a write on the phone: Alexander runs it. The daily kernel (riverX18) has its own
folder in `/boot`, which no package touches, but the boot menu that selects it is rewritten by
packages: follow the [drill](#upgrade-drill-15-minutes).

## What can undo fix 4 (checked 2026-12-10)

| File | Owner | Rewritten when |
| --- | --- | --- |
| `/boot/dtbs/qcom/sdm632-motorola-river.dtb` | `linux-postmarketos-qcom-msm8953` (7.1.3-r2) | Any kernel package upgrade overwrites it with the stock dtb |
| `/boot/sdm632-motorola-river.dtb` | boot-deploy (no package) | Copied from the file above whenever mkinitfs runs: kernel, firmware, udev, deviceinfo or mkinitfs upgrades |
| `/lib/modules/7.1.3-msm8953/updates/himax_hx83112b.ko` | none | Never removed, but useless after a kernel upgrade: it only loads into 7.1.3-msm8953 |

So a kernel upgrade breaks touch twice over (stock dtb, module for the old kernel), and the
other triggers can bring back the stock dtb only if the file in `/boot/dtbs/qcom/` is stock.
Since 2026-12-10 both dtb copies are patched, so for fix 4 only the kernel package is a risk.

## What can undo the boot menu

`/boot/extlinux/extlinux.conf` starts riverX18 by its `default riverX18` line. boot-deploy writes
that file anew, with Nura's kernel only, at the end of every mkinitfs run: the same triggers as
above (packages with files in `/lib/firmware`, `/usr/lib/udev`, `/usr/lib/systemd/boot`,
`/usr/share/deviceinfo`, `/usr/share/kernel`, `/usr/share/mkinitfs*` or `/usr/share/plymouth`),
and an upgrade of `postmarketos-mkinitfs` itself.
Nothing says so on the screen; the next reboot simply starts Nura's kernel.

## The check

    scripts/river-apply-fixes.sh --upgrade-check

Run it on the desktop, with the phone connected and awake. It only reads. After the four fixes
it prints these lines and ends with `Upgrade check: OK` or `Upgrade check: STOP` (exit code 3):

| Line | OK when |
| --- | --- |
| boot menu default | the default is riverX18, and the menu has that entry |
| boot menu content | the file has the sum recorded for riverX18 in `artifacts/SHA256SUMS` |
| kernel package held | 7.1.3-r2 is installed, and `/etc/apk/world` holds it at that version |
| pending upgrades | apk could list them, and no kernel package is among them |

A package marked "rewrites the boot menu" triggers mkinitfs: expect to need step 6 of the drill.
`--check` prints the same lines, but its exit code stays 0. While riverX18 runs, fix 4 always
reads "refused": that fix is for Nura's kernel.

## Upgrade drill (15 minutes)

"Phone" is an SSH session on the phone, "desktop" is this repo. Start on riverX18, on USB power.
**Do not reboot between steps 5 and 7.** If a step stops, leave the phone on and look first.

1. Desktop: check the charge:

       scripts/river-battery-check.sh write

2. Phone: refresh the package list, and hold the kernel (first time only; it adds the version
   to `/etc/apk/world`). apk may act without asking, so simulate first, and run the last
   line only if the simulation installs, upgrades and removes nothing:

       sudo apk update
       sudo apk add --simulate 'linux-postmarketos-qcom-msm8953=7.1.3-r2'
       sudo apk add 'linux-postmarketos-qcom-msm8953=7.1.3-r2'

3. Desktop: `scripts/river-apply-fixes.sh --upgrade-check`. Go on only with `Upgrade check: OK`.
   If the kernel is among the pending upgrades, the drill ends here, even when it is held: see
   [When the kernel upgrade is wanted](#when-the-kernel-upgrade-is-wanted).
4. Phone: keep a copy of the good menu, then read what the upgrade would do. Stop if a
   `linux-postmarketos` package appears:

       sudo cp -p /boot/extlinux/extlinux.conf /boot/extlinux/extlinux.conf.riverX18 && sync
       sudo apk upgrade --simulate

   Never write to `extlinux.conf.riverX15`: it holds riverX15's menu, the way back from riverX18
   ([record](../../devices/river/approvals/riverX18-daily.md)). Its sum starts with `08b12a88`. The same holds for `extlinux.conf.riverX12`.

5. Phone: upgrade, once:

       sudo apk upgrade

6. Desktop, before any reboot: `scripts/river-apply-fixes.sh --upgrade-check`. If a boot menu
   line says STOP, put the copy back on the phone, and run the check again until it says OK:

       sudo cp /boot/extlinux/extlinux.conf.riverX18 /boot/extlinux/extlinux.conf && sync

   If fix 1, 2 or 3 is missing, `scripts/river-apply-fixes.sh` with no option shows the exact
   commands and asks y/N.
7. Phone: `sudo systemctl reboot`. Then `uname -r` must say `7.1.3-riverX18`. Run the
   check once more and confirm touch, Wi-Fi and mobile data.
8. Add the upgraded packages and the result to the timeline in
   [device.md](../../devices/river/device.md).

If the phone starts Nura's kernel (`uname -r` says `7.1.3-msm8953`), nothing is lost: put the copy
back as in step 6 and reboot. If it does not start at all, hold **Volume Down only** at power-on
for lk2nd's fastboot and follow the undo in the
[riverX18 record](../../devices/river/approvals/riverX18-daily.md#way-back).

Undo the hold, when a kernel upgrade is wanted: `sudo apk add linux-postmarketos-qcom-msm8953`
(no version).

## When the kernel upgrade is wanted

Only once the touch driver is in the kernel (Luca Weiss's series upstream and in
msm8953-mainline) or the module has been rebuilt for the new version
([building-the-touch-module.md](building-the-touch-module.md)). Order: build the module for the
new kernel first, upgrade, re-apply fix 4 (new module plus patched dtb in both places), check,
reboot. The new kernel package also rewrites the boot menu, so step 6 of the drill applies. The
check keeps saying STOP until the versions in `scripts/river-apply-fixes.sh` are updated. Keep
lk2nd fastboot (Volume Down only) as the way back.

## 2026-12-10 snapshot

15 upgrades pending, none of them the kernel, firmware, udev, deviceinfo, mkinitfs or
boot-deploy: libffi, libportal, libportal-gtk4, libseccomp, Python 3.14.11 (4 packages),
stevia (4), sudo-rs 0.2.16, wpa_supplicant 2.12.2 (2). Safe for the fixes; not installed yet.
