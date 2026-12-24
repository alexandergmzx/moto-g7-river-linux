# Everyday apps on Phosh

Approval: approved by Alexander on 2026-12-24, with the plan below, the package list by name, and "You can install
anything you want on the phone".

Guide and state of each app: [phone-apps.md](../../../docs/guides/phone-apps.md).

## What changes on the phone

| What | Undo |
| --- | --- |
| The packages in [packages.list](../apps/packages.list), with the dependencies in [packages.expected](../apps/packages.expected): 36 packages, about 12.6 MB to download and 37.6 MB installed (calculated on the PC) | `scripts/river-packages.sh remove` |
| Kernel package held at 7.1.3-r2 in `/etc/apk/world` | `sudo apk add linux-postmarketos-qcom-msm8953` (better kept) |
| Copy of riverX12's boot menu, `/boot/extlinux/extlinux.conf.riverX12` | delete the copy (better kept) |
| Phosh: Gnote, Ptyxis and Lingot in the app grid; three more tiles | the values saved before the change |
| Ptyxis: colours, font, scrollback, paste keys | `dconf reset -f /org/gnome/Ptyxis/` and delete the palette file |

## Stop conditions

`scripts/river-packages.sh` stops before the install if the phone is in use by another run, does not run riverX12,
or is below the battery rule for writes; if the newest root filesystem backup is more than 3 days old; if the
kernel is not held; or if apk would upgrade, remove or replace anything, or install a package that is not on the
expected list. After the install, the boot menu must be unchanged. If it is not: no restart, and step 6 of
[upgrading-river.md](../../../docs/guides/upgrading-river.md#upgrade-drill-15-minutes).

## Results

Nothing installed yet.
