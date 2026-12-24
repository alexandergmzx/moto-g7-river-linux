# Everyday apps on Phosh

Approval: approved by Alexander on 2026-12-24, with the plan below, the package list by name, and "You can install
anything you want on the phone".

Guide and state of each app: [phone-apps.md](../../../docs/guides/phone-apps.md).

## What changes on the phone

| What | Undo |
| --- | --- |
| The packages in [packages.list](../apps/packages.list), with the dependencies in [packages.expected](../apps/packages.expected): 35 packages installed, about 12.6 MB downloaded and 37.6 MB on disk (sizes calculated on the PC) | `scripts/river-packages.sh remove` |
| Kernel package held at 7.1.3-r2 in `/etc/apk/world` | `sudo apk add linux-postmarketos-qcom-msm8953` (better kept) |
| Copy of riverX12's boot menu, `/boot/extlinux/extlinux.conf.riverX12` | delete the copy (better kept) |
| Phosh: Gnote, Ptyxis and Lingot in the app grid; tiles for screenshot and night light (stay awake was there already). Ptyxis: colours, font, scrollback, paste keys | copy [phone-settings.py](../apps/phone-settings.py) to the phone and run it as the user with `undo`; the old values are in `~/.local/state/river-apps/settings-before.json` |

## Stop conditions

`scripts/river-packages.sh` stops before the install if the phone is in use by another run, does not run riverX12,
or is below the battery rule for writes; if the newest root filesystem backup is more than 3 days old; if the
kernel is not held; or if apk would upgrade, remove or replace anything, or install a package that is not on the
expected list. After the install, the boot menu must be unchanged. If it is not: no restart, and step 6 of
[upgrading-river.md](../../../docs/guides/upgrading-river.md#upgrade-drill-15-minutes).

## Results

**2026-12-24: installed.** Backup `2026-12-24-rootfs` taken first, with a verified second copy.
35 new packages, exactly the calculated list; nothing upgraded or removed. The boot menu has the same sum as before
(`f97b9c8b…`), `/etc/apk/world` differs by the nine names and the kernel hold, no failed unit, no restart. Settings
applied. The apps have not been opened yet: that needs a lit screen and daylight.

Two stops on the way, both before any change: the script did not know apk's numbered "Downloading" lines, and it took
test copies of the charging kit in another folder for a real run. Both are fixed and in its tests.
