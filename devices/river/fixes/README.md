# Fixes applied on the running Nura system (river)

All are files on Nura's root and /boot filesystems. No partition is flashed or raw-written.
`scripts/river-apply-fixes.sh --check` reports which are present and whether a package upgrade is safe ([guide](../../../docs/guides/upgrading-river.md)); without `--check` it
re-applies missing ones, asking before each.

## 1. Wi-Fi: WCNSS NV file (2026-12-09)

Symptom: `Failed to load nv file qcom/msm8953/motorola/river/WCNSS_qcom_wlan_nv.bin: -2`,
then `dog.c:1569:Watchdog startup timeout`; no `wlan0`.
Cause: `firmware-qcom-msm8953` ships the NV file for ali, ocean and potter, not river;
`msm-firmware-loader` does not look in `vendor/etc/wifi/` where Motorola keeps it.

    sudo install -Dm644 /run/msm-firmware-loader/mnt/vendor_a/etc/wifi/WCNSS_qcom_wlan_nv.bin \
         /lib/firmware/qcom/msm8953/motorola/river/WCNSS_qcom_wlan_nv.bin

The base file (not the Argentina/Brazil/India variants). SHA-256 `2af39225…7703b89`.
Undo: delete the file.

## 2. Modem: rmtfs slot (2026-12-09)

Symptom: modem crash loop `fs_device_efs_rmts.c:175:Invalid shared ram address from Apps`;
`rmtfs` logs `failed to open '/dev/disk/by-partlabel/fsg'`.
Cause: Motorola A/B phones have `fsg_a` / `fsg_b`, no `fsg`; rmtfs 1.3 only tries the
suffixed name when given `-S <slot>`. Same diagnosis by the port's author in
msm8953-mainline/linux PR #239.

    sudo install -Dm644 rmtfs-slot.conf /etc/systemd/system/rmtfs.service.d/slot.conf
    sudo systemctl daemon-reload && sudo systemctl restart rmtfs

`-r` (read-only) is kept: the modem cannot write `modemst1`/`modemst2`.
Slot `a` is hard-coded; river must stay on slot a (see device.md).
Undo: delete the drop-in, daemon-reload, restart rmtfs.

Result: modem `running`, ModemManager lists it, IMEI equals the bootloader's value.

## 3. Modem: Motorola per-phone files for tqftpserv (2026-12-09)

Symptom: modem up but `mmcli -m any -e` fails with `Invalid transition`; `qmicli
--dms-get-operating-mode` says `shutting-down`; tqftpserv logs `unable to open
/readwrite/mot_rfs/imei_sv`, `/readwrite/datablock/id_00`, `/readwrite/ticf.bin`.
Cause: Motorola modems read per-phone files (IMEI-SV, datablocks) from
`persist/rfs/msm/mpss/` over tqftpserv. tqftpserv 1.3 serves them from `/var/lib/tqftpserv`
and ships a one-shot unit that fills it, but the unit is disabled on Nura v26.12. Nura's
`moto-modem-rfs-setup` (soc-qcom-msm8953) is OpenRC-only and targets the old `/tmp/tqftpserv`.

Preferred fix (the shipped unit; mounts `persist` read-only, copies once, then writes
`/var/lib/tqftpserv/readwrite_ready`):

    sudo systemctl enable tqftpserv-populate-readwrite.service

Applied on 2026-12-09 by hand instead (same effect, `persist` stays read-only):

    sudo mkdir -p /var/lib/tqftpserv
    sudo cp -a /run/msm-firmware-loader/mnt/persist/rfs/msm/mpss/. /var/lib/tqftpserv/

These files are unique to this phone; they are not stored in the repository (the partition
backup has them). Undo: empty `/var/lib/tqftpserv` (and disable the unit).

Result (after reboot + SIM PIN): operating mode `online`, registered on TELCEL (334020),
LTE, home, packet service attached.

## Mobile data: works (no fix needed)

    nmcli c add type gsm ifname '*' con-name telcel apn internet.itelcel.com

With a line that has a data plan: LTE, 20/20 ping, HTTPS, 5 MB at 1.65 MB/s over
`qmapmux0.0` (ipa2-lite + rmnet QMAP). With a line without a data plan the bearer still
connects and gets addresses and DNS, then traffic stops and `rmnet_ipa0` shows
4-byte `00 00 00 00` frames once a second: that is the operator blocking the line, not a
driver bug. After swapping the SIM, reboot (the modem stays "searching" otherwise).

## 4. Touch: Himax HX83112A on the BOE panel (2026-12-09)

Symptom: no touch input; `novatek-nvt-ts 0-0001: Error reading from 0x78: -6`.
Cause: this screen is the BOE 6.24" panel (`motorola,river-624-boe`, lk2nd panel
`qcom,mdss_dsi_mot_boe_624_1080p_vid_v0`); its touch controller is a Himax HX83112A at I2C
0x48 (Motorola ships `himax-boe-hx83112a-…-river.bin`). The mainline river dts only
describes the Novatek NT36672A of the Tianma panel, and the mainline `himax_hx83112b`
driver only accepts product ID 0x83112b.

Tests, in order (all on this phone):
1. dts node `himax,hx83112b` at 0x48 → `Unknown product id: 83112a` (chip confirmed).
2. `himax,hx83100a` (no ID check, other event register) → interrupts on touch, but
   `Wrong event checksum` (wrong read path).
3. Patched driver with an `hx83112a` entry using the hx83112b read path → 1,246 positions
   in 45 s, X 16..1075, Y 586..2253, no checksum errors.

Installed since 2026-12-10: **Luca Weiss's upstream series** (v1, patches 1/3 and 2/3) in
place of the local patch, and a device tree without `l10` always-on. It passed the whole test
checklist on this phone ([log](../logs/2026-12-10-hx83112a-luca-v1.txt)); it is what
mainline will carry, so the local variant is kept only for reference.

Fix 4 is used only when Nura's own kernel (third boot entry) runs. The daily river29 and
river26 (and riverX12, daily since 2026-12-20) use their in-tree `himax_hx83112b`, and `--check` reports fix 4 as refused there.

Files:
- `touch/himax_hx83112b.c`, `touch/Kbuild`: the driver with Luca's series applied (his patch
  2/3; the ID-table hunk backported by hand to 7.1.3) and the module build file. The series
  as posted: `src/patches/hx83112a-v1/` (git-ignored).
- `touch/himax_hx83112b.local.c`, `touch/0001-himax-add-hx83112a.patch`: the earlier local
  13-line variant (same read path, no init sequence). Not installed.
- `../../../artifacts/river/himax_hx83112b-7.1.3-msm8953.ko` (git-ignored, sum in
  `artifacts/SHA256SUMS`, `2de9ee34…`): Luca's version, built with clang 23.1.6 against tag
  v7.1.3-r0 and the running `/proc/config.gz` (pahole must be installed or `struct module`
  differs). Unsigned: loading it taints the kernel. The local variant is kept as
  `himax_hx83112b-local-7.1.3-msm8953.ko` (`f19f44ed…`).
- `../../../artifacts/river/sdm632-motorola-river.orig.dtb` (git-ignored): the stock Nura v26.12 device tree.
- `../../../artifacts/river/sdm632-motorola-river.himax-hx83112a.dtb` (git-ignored, `8f7e06e1…`;
  built from `dt/river-himax-hx83112a.dts`): Novatek node disabled, `touchscreen@48`
  (`himax,hx83112a`, irq GPIO 65, reset GPIO 64 active-low, size 1080 x 2270), no supply and
  `l10` not forced on (touch works with `l10` unused). The earlier tree with `l10` always-on
  is `dt/river-himax-hx83112a-l10on.dts` / `…-l10on.dtb` (`9a0847d1…`).

Installed on the phone:

    /boot/sdm632-motorola-river.dtb               ← himax-hx83112a.dtb (original kept as .dtb.orig)
    /boot/dtbs/qcom/sdm632-motorola-river.dtb     ← the same (original kept as .dtb.orig); boot-deploy
                                                    copies this one to /boot on firmware, udev,
                                                    deviceinfo or kernel upgrades (added 2026-12-10)
    /lib/modules/7.1.3-msm8953/updates/himax_hx83112b.ko  (then depmod -a)

Caveats: the touch part of this chip only answers while the panel is on (it is a combined
display/touch IC); the driver is not a panel follower, so a probe while the screen is off
fails with -ENXIO, without a kernel message, and is not retried (reload the module with the
screen on, or bind again: `echo 0-0048 > /sys/bus/i2c/drivers/Himax-hx83112b-TS/bind`). At
boot the module loads with the panel on (5 of 5 cold boots). A kernel package upgrade
replaces `/boot` and needs the module rebuilt.
Undo: delete the module in `updates/`, `depmod -a`, copy `.dtb.orig` back over the dtb.

Upstream: the driver side is Luca Weiss's series (a `Tested-by` from river is Alexander's to
send); still open are a BOE touch node for the river dts and lk2nd's BOE mapping (it points at
`syna,rmi4-i2c`).

## Local settings and test files (2026-12-10)

Not fixes: conveniences for a test phone, and files of the test kernel. Not covered by
`river-apply-fixes.sh`. Each line gives the undo.

| What | Change | Undo |
| --- | --- | --- |
| No screen lock after blanking | `gsettings set org.gnome.desktop.screensaver lock-enabled false` (as `user`, with `DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/10000/bus`) | `gsettings reset org.gnome.desktop.screensaver lock-enabled` |
| Lock screen opens with a swipe | `gsettings set mobi.phosh.shell.lockscreen require-unlock false` | `gsettings reset mobi.phosh.shell.lockscreen require-unlock` |
| No PIN at boot | `/etc/phrog/greetd-config.toml`: the `[initial_session]` block enabled (`command = "systemd-cat phosh-session"`, `user = "user"`); now `9b36d03a…`, original kept as `greetd-config.toml.orig` (`a699fd6e…`) | `sudo cp /etc/phrog/greetd-config.toml.orig /etc/phrog/greetd-config.toml` |
| Test kernels' modules | Removed 2026-12-12 ([approvals/river29-quickwins.md](../approvals/river29-quickwins.md), step 8): only `7.1.3-msm8953`, `7.1.3-river26-g66ebb339eb28` and `7.1.3-river29-g8437cb0261ec` remain (the two boot entries need theirs). A RAM-booted test kernel needs its own folder again: copy it from `artifacts/river/river<N>/modules-…tar` (sum in `artifacts/SHA256SUMS`) into a new folder first | — |
| Camera tools (2026-12-11) | `sudo apk add v4l-utils libcamera-tools` (pulls in `v4l-utils-libs`, `gtest`) | `sudo apk del v4l-utils libcamera-tools` |
| Headphone audio profile (UCM2, 2026-12-11) | `/usr/share/alsa/ucm2/Motorola/river/HiFi.conf` (`c4a02b7f…`), `Motorola/river/river-cs47l35.conf` (`4e906829…`), symlink `conf.d/river/river-cs47l35.conf`; from [ucm/](ucm/). Used only on a test kernel with the rivercs47l35 card (river21b); hardware volume only with the kernel cap (component `river-hpcap:120`). Superseded 2026-12-12: `HiFi.conf` is now the mics-spk profile (row "Audio profile" below) | `sudo rm -r /usr/share/alsa/ucm2/Motorola/river /usr/share/alsa/ucm2/conf.d/river` (removes the whole profile, including the one the daily kernel uses) |
| User in group `video` (2026-12-11) | `sudo adduser user video`, for the camera software ISP's buffers (`/dev/udmabuf` is `root:video 0660`); takes effect at the next login | `sudo deluser user video` |
| **Daily kernel riverX18** (2026-12-26) | `/boot/riverX18/`, `/boot/extlinux/extlinux.conf` (riverX18, riverX15, Nura), `/usr/lib/modules/7.1.3-riverX18`; riverX15's menu is kept as `extlinux.conf.riverX15`. Sums: `artifacts/river/riverX18/` ([record](../approvals/riverX18-daily.md)) | `build/riverX18-daily/install.sh undo`; by hand `sudo cp /boot/extlinux/extlinux.conf.riverX15 /boot/extlinux/extlinux.conf && sync`, restart |
| Daily kernel riverX15 (2026-12-24) | `/boot/riverX15/`, `/boot/extlinux/extlinux.conf` (riverX15, riverX12, Nura), `/usr/lib/modules/7.1.3-riverX15-gdfd7223a42f1`, the near level rule below; riverX12's menu is kept as `extlinux.conf.riverX12`. Sums: `artifacts/river/riverX15/` ([record](../approvals/riverX15-daily.md)) | `build/riverX15-daily/install.sh undo`; by hand `sudo cp /boot/extlinux/extlinux.conf.riverX12 /boot/extlinux/extlinux.conf && sync`, restart |
| Daily kernel river29 (2026-12-12) | `/boot/river29/{vmlinuz,initramfs,sdm632-motorola-river.dtb}`, `/boot/extlinux/extlinux.conf` (default river29; river26 and Nura labels unchanged), backup `/boot/extlinux/extlinux.conf.river26`; module folder `/usr/lib/modules/7.1.3-river29-g8437cb0261ec`. Files and sums: `artifacts/river/river29/boot/`; plan [approvals/river29-daily.md](../approvals/river29-daily.md) | `sudo cp /boot/extlinux/extlinux.conf.river26 /boot/extlinux/extlinux.conf && sync` (river26) or `.nura`; if it does not boot: Volume Down at power-on, `fastboot boot artifacts/river/river26/ramboot-7.1.3-river26-g66ebb339eb28.img`, then the same |
| Daily kernel river26 (2026-12-12, now second entry) | `/boot/river26/{vmlinuz,initramfs,sdm632-motorola-river.dtb}`, `/boot/extlinux/extlinux.conf` (default river26; Nura's label unchanged), backup `/boot/extlinux/extlinux.conf.nura`; module folder `/usr/lib/modules/7.1.3-river26-g66ebb339eb28`. Files and sums: `artifacts/river/river26/boot/`; plan [approvals/river26-daily.md](../approvals/river26-daily.md) | `sudo cp /boot/extlinux/extlinux.conf.nura /boot/extlinux/extlinux.conf && sync`; if it does not boot: Volume Down at power-on, `fastboot boot artifacts/river/nura/ramboot-nura-7.1.3-msm8953.img`, then the same |
| Audio profile (UCM2, 2026-12-12) | `/usr/share/alsa/ucm2/Motorola/river/HiFi.conf` (`3b973fd5…`, from [ucm-drafts/mics-spk-ep/](ucm-drafts/mics-spk-ep/)): Headphones, Speaker, Earpiece (river29), Bottom/Top/Back microphones; needs river26 or later. Replaced on 2026-12-27, next row | the mics-spk file (`a5476205…`, no Earpiece), then `pulseaudio --kill` |
| Audio profile with the call routes (2026-12-27) | the same file, `b1e50473…`, from [ucm-drafts/calls/](ucm-drafts/calls/): the profile above plus the two routes that connect calls on kernels with call sound; levels unchanged | in that folder `sudo mv HiFi.conf.before-calls HiFi.conf`, then restart |
| Call buttons (2026-12-27) | `~/.local/share/river-apps/calls` and `~/.local/share/dbus-1/services/org.mobian_project.CallAudio.service`, which comes before callaudiod's ([source](../../../apps/river-call-audio/), [record](../approvals/river-apps.md#call-buttons-and-whatsapp-web-2026-12-27)) | `scripts/river-apps.sh remove calls` |
| WhatsApp Web (2026-12-27) | `~/.local/share/river-apps/whatsapp`, a menu entry; its account link is in `~/.local/share/river-whatsapp` ([source](../../../apps/river-whatsapp/)) | `scripts/river-apps.sh remove whatsapp`; unlink it in WhatsApp on the main phone |
| Phosh vibration (udev, 2026-12-12) | `/etc/udev/rules.d/73-river-vibra.rules` (`9f25893c…`, from `artifacts/river/river29/test-files/`): input `aw8691` gets `FEEDBACKD_TYPE=vibra` and `uaccess`, so feedbackd drives the motor (it may buzz by itself) | `sudo rm /etc/udev/rules.d/73-river-vibra.rules`, `sudo udevadm control --reload`, change-trigger the event node, `pkill -x feedbackd` |
| Stronger taps on the phone's keyboard (2026-12-26) | `~/.config/feedbackd/themes/river-1.json` ([`f8a2c77b…`](vibration/river-1.json)) and `gsettings set org.sigxcpu.feedbackd theme river-1`: 20 ms at full strength for keys and buttons; the standard theme asks for 7 ms at 0.2. `river-2.json` and `river-3.json` beside it are unused trial strengths | `gsettings set org.sigxcpu.feedbackd theme default`, then delete the three files |
| Proximity near level (udev, 2026-12-12) | `/etc/udev/rules.d/61-river-proximity.rules` ([`ed13d5ef…`](proximity/61-river-proximity.rules) since 2026-12-24): `PROXIMITY_NEAR_LEVEL` 500 from riverX14 on and 150 before, on the tmd3702 iio device, so iio-sensor-proxy offers proximity | `sudo rm /etc/udev/rules.d/61-river-proximity.rules`, reload, trigger, `sudo systemctl restart iio-sensor-proxy` |
| Everyday apps (2026-12-24) | 35 Alpine packages, kernel package held at 7.1.3-r2 in `/etc/apk/world`, `/boot/extlinux/extlinux.conf.riverX12` (copy of the menu), Phosh and Ptyxis settings ([record](../approvals/river-apps.md)) | `scripts/river-packages.sh remove`; settings: [phone-settings.py](../apps/phone-settings.py) `undo` on the phone. Keep the hold and the copy |
| FM radio app (2026-12-24) | `~/.local/share/river-apps/radio`, the socket unit `river-fm-driver.socket` with its root helper, a menu entry; packages `hwdata-net`, `py3-cairo` ([record](../approvals/river-apps.md#fm-radio-trial)) | `scripts/river-apps.sh remove radio`; `sudo apk del hwdata-net py3-cairo` |
| Five adapted apps (2026-12-24) | `wifi`, `scout`, `level`, `sound`, `pedometer` in `~/.local/share/river-apps/`, two user services, `/etc/udev/rules.d/62-river-accel-rate.rules` and `63-river-accel-walk.rules` ([record](../approvals/river-apps.md#five-adapted-apps-2026-12-24)) | `scripts/river-apps.sh remove APP` |
| Video playback (2026-12-24) | Link `/usr/local/lib/libgstclapper.so`, `/usr/local/lib/environment.d/50-river-video.conf`, two service files in `/usr/local/share/dbus-1/services/` ([source](video/), [why](../../../docs/guides/phone-apps.md#video-playback)) | `scripts/river-apps.sh remove video` |

The boot PIN is the login screen (the `phrog` greeter under `greetd`), not the lock screen:
the two `gsettings` keys do not affect it. Without a login the GNOME keyring stays locked, so
an app that uses it may ask for the PIN once. `greetd-config.toml` belongs to the package
`greetd-phrog`; an upgrade keeps the edited file and writes the new one as `.apk-new`.
Anyone holding the phone now gets in without the PIN: fine for a test phone without a SIM,
to be undone before daily use.

## River29 touchscreen recovery (2026-12-16)

After a restart the Himax module was loaded but the HX83112A was unbound.
A manual bind failed with the display off. Waking the panel and repeating
the bind restored touch, confirmed by Alexander. The precise original
probe failure is unknown.

The installed [service](touch/river-touch-recover.service) runs the
[recovery script](touch/river-touch-recover) on the exact river29 release.
It checks for an unbound HX83112A while the display is enabled for up to
four minutes after startup, with at most three bind attempts. The service
passed the already-bound check on River. Automatic recovery after a real
failed boot probe still needs verification.

To undo from a root shell on River, run

```sh
systemctl disable --now river-touch-recover.service
rm /etc/systemd/system/river-touch-recover.service /usr/local/sbin/river-touch-recover
systemctl daemon-reload
```

## Temporary: stay awake on the PC cable (2026-12-21)

On the PC cable the phone suspends after 15 minutes idle: the Type-C supply reads offline, so
UPower reports "on battery" and gnome-settings-daemon's battery rule applies. Asleep, the phone is
out of reach over USB and Wi-Fi.

**The first version ran the battery flat.** It was a sleep blocker with no release, plus
`sleep-inactive-battery-type` = `nothing`. When the PC was switched off, its port stopped feeding the
phone, and the phone stayed awake on battery until it lost power. Both were removed on 2026-12-23;
the setting is back at `suspend`.

Now [river-usb-awake.sh](awake/river-usb-awake.sh) holds a sleep blocker only while the charger
chip reports USB power (`0x1310` bit 4, read every 30 s; never the USB voltage ADC) and the battery
is at 3.70 V or more. Otherwise it lets the blocker go, and after 15 minutes with the screen off and
no sound playing it suspends the phone itself.
Nothing is installed: it is copied to `/tmp` and runs as a transient unit, so a restart removes it.
It is not needed once a charger supply reports line power.

```sh
# start, as root
systemd-run --unit=river-usb-awake -p Restart=always -p RestartSec=5 sh /tmp/river-usb-awake.sh
# stop, then suspend the phone by hand or wake it once: nothing else may do it
systemctl stop river-usb-awake
```

Host test: `tests/river-awake/test_usb_awake.py`. First run on the phone (riverX12, 2026-12-23): it took the
blocker with the cable in, released it at the next read after the cable came out, and took it again when the
cable was back. Not yet seen on the phone: its own suspend after 15 minutes without USB power.

## Automatic charging (2026-12-31)

From a PC that is awake since 2026-12-24 (300 mA), to about 92 % since 2026-12-28, from wall chargers at up to 2 A since 2026-12-31. How to use it: [guide](../../../docs/guides/charging.md). Limits, tests, way back: [record](../approvals/riverX18-wall.md).
On riverX15 the same programs charge at 300 mA to about 75 %, with its own driver. On other kernels nothing charges; one check at the start reads charge enable back as off.

| File here, as installed | On the phone |
| --- | --- |
| [river-charge.py](charging/river-charge.py): the controller; [river-charge-off.sh](charging/river-charge-off.sh) | `/usr/local/sbin/river-charge`, `river-charge-off` |
| [river-charge-guard](charging/river-charge-guard): the second pair of eyes; [river-charge-driver](charging/river-charge-driver): loads the driver; [river-charging](charging/river-charging): the switch | `/usr/local/sbin/` |
| The five `.service` files in [charging/](charging/) | `/etc/systemd/system/` |
| `river-charge.conf`, `river-charge-sleep.conf` there | `river-charge.service.d/10-kernels.conf`, `river-charge-sleep.service.d/10-kernels.conf` in the same place |
| The driver with current steps ([source as patches](../../../patches/charger/README.md)) and three switch-off modules; built, not in git | `/usr/local/lib/river-charge/` |

    sudo river-charging status      # what it does now, faults
    sudo river-charging off         # holds over restarts, until: on
    sudo river-charging remove      # undo: charging off, everything taken away

Installed with `build/riverX18-wall/charging.sh`. `tests/river-x18-wall/prepare.py` makes these files from the set before and holds every change against it.
[charge/](charge/) and [charging-daily/](charging-daily/) are the first version, of 2026-12-24 (300 mA, about 75 %). Older tests and records use them; they are not what is installed.

Before another kernel is started after a hard reset: cable out ([way back](../approvals/riverX15-charging.md#way-back)).
Do not run `scripts/river-battery-check.sh` during a charge: it reads the USB voltage, which can interrupt the charger's input.

## Low-battery guard (2026-12-24)

[river-lowbatt](../../../scripts/river-lowbatt.sh) with the units in [lowbatt/](lowbatt/) and one line in `/etc/river-lowbatt.conf`, `LOWBATT_UV=3750000`
([record](../approvals/river-lowbatt.md)). Every 30 minutes, also from sleep: below 3.75 V at rest and without a cable the phone switches off.

    sudo river-lowbatt status
    sudo river-lowbatt hold WHY     # for a test; until: release, or a restart

**Silent notices (2026-12-28).** No sound and no buzz:

- Below about 3.79 V (0.04 V above the limit) without a cable: one notice, again only after a cable was in. [river-lowbatt-soon.timer](lowbatt/river-lowbatt-soon.timer) looks every 5 minutes while the phone is awake; it does not wake it.
- At the limit with the screen on: "switching off in 30 seconds"; a cable stops it. With the screen off it switches off at once, as before.
- UPower's own levels are lowered to 5/3/2 % in `/etc/UPower/UPower.conf.d/20-river.conf`, so that its notice with sound stays out of the way.
- UPower takes no action by percentage ([30-river-action.conf](lowbatt/30-river-action.conf), 2026-12-30). Before, 2 % would have sent the phone to sleep, also on a wrong reading. Undo: delete the file in `/etc/UPower/UPower.conf.d/`, restart `upower`.

Undo the notices only: `build/lowbatt-notice/notice.sh undo` puts the guard of 2026-12-24 back.

Undo the guard: [stop and undo](../approvals/river-lowbatt.md#stop-and-undo).

## Mended phoc (2026-12-28)

phoc 0.59.0 crashed when the screen turned after an app's picture was gone; one check was missing ([cause and tests](../../../docs/research/river-corrections-2026-12-28.md#7-graphics-chip-and-the-crash-of-phosh)).
The mended program lies next to the system's, no package file is changed:

| On the phone | What |
| --- | --- |
| `/usr/local/lib/river-phoc/phoc` | the mended program (built, not in git) |
| `~/.phoshdebug` | starts it in place of the system's, only for the same version of phoc |
| `/etc/river-phoc.on` | switches it on |

    build/phoc-kit/phoc.sh status   # from the PC
    build/phoc-kit/phoc.sh undo     # back to the system's phoc; restarts the screen

## Settings and the graphics wait (2026-12-30)

Settings scrolled at 15 to 18 pictures a second, drawn by the processor; the graphics chip draws 28 (three rounds each). Files is the other way round, 40 to 43 against 21, so the general default stays.
Settings also did not start over D-Bus, because the Phosh session sets no desktop name. Both ways in were tried on the phone after the change.

| On the phone | What |
| --- | --- |
| `/usr/local/share/dbus-1/services/` [org.gnome.Settings.service](speed/org.gnome.Settings.service) | Settings from the menu, on the graphics chip and with a desktop name |
| `/usr/local/bin/` [gnome-control-center](speed/gnome-control-center) | the same for its single pages, such as Wi-Fi |
| `/usr/local/share/applications/` `org.gnome.Settings.desktop`, `mobi.phosh.MobileSettings.desktop` | copies of the packages' files without the line `OnlyShowIn=`. With it both were missing in the menu, for the same reason (2026-12-31). After an update of the two packages, make the copies again |
| [river-gpu-wait.service](speed/river-gpu-wait.service) | 3 s instead of 0.5 s before the kernel counts the graphics chip as hung |

Undo: delete the first three; `sudo systemctl disable --now river-gpu-wait`, which also sets 0.5 s again.

## Battery percentage that follows the voltage (2026-12-30)

The kernel's gauge driver only counted charge, from a start value that could be wrong and with a capacity the old battery no longer has: up to 13 points too high in five replayed runs. The changed
driver ([gauge.diff](gauge/gauge.diff), on top of riverX18's `qcom_qg.c`) counts with 2500 mAh and pulls the number towards what the voltage says, with 0.35 ohm for the load: within 10 minutes when it
is too high, 60 when too low. In the same replays it stayed within about 3 points. The values were chosen on those runs, so use is the real test: on 2026-12-31, after 2 hours of rest without a cable, it showed 78 % where the voltage
said 79 (allowed were 7 less to 3 more). That is one check, high up. Lower down, in the cold and near empty it is not checked yet.

| On the phone | What |
| --- | --- |
| `/usr/local/lib/river-gauge/` | the module (built, not in git, [checksum](gauge/qcom_qg.ko.sha256)) |
| `/usr/local/sbin/river-gauge`, `river-gauge.service` | [load it](gauge/river-gauge.sh) at the start; the kernel's own driver if it fails twice, or after five starts without an orderly shutdown |
| `/etc/modprobe.d/river-gauge.conf` and `qcom_qg` in `modprobe.blacklist=` of the riverX18 entry in `/boot/extlinux/extlinux.conf` | hold the kernel's own driver back. The second is needed because the initramfs loads it first |

Which one runs: `cat /run/river-gauge/driver` (`new` or `old`).

Undo: `sudo sh river-gauge-setup.sh undo` ([script](gauge/river-gauge-setup.sh)), **then** `sudo mv /boot/extlinux/extlinux.conf.before-gauge /boot/extlinux/extlinux.conf`, both before the next start:
with only the first, the phone would have no gauge, no low-battery switch-off and no charging.

## A hub stays when River starts with it (2026-12-31)

River lost a USB-C hub that was already plugged in at the start. The cause is `usb-signaller` 0.4.3, the program of Nura that chooses the USB mode: at every start it applies its default, "developer mode", and for that writes `device` into the USB controller's role without looking whether a hub is there. The log shows it: `Applying default mode` and `Switching from host to device role` at second 14.18, the hub gone at 14.21.

Repair: [one settings file](usb-role/usb-signaller.toml), `/etc/usb-signaller/usb-signaller.toml`, without a default. 2 of 2 starts with the hub kept it. The T-Beam's program now also starts when the board was there first ([nerve-at-start](../../../companion/river/nerve-at-start.service)).

- **Undo:** `sudo rm /etc/usb-signaller/usb-signaller.toml`, then restart.
- **Not tried yet:** a start with the hub, then the hub out and a PC in. Its USB network may not come up then; `sudo systemctl start unudhcpd@usb0.service` or a restart without the hub should bring it. Wi-Fi is not affected.
- Unmount a drive on the hub before a restart: the program still switches the hub off when River goes down.

## No location service (2026-12-31)

`geoclue` is locked: `systemctl mask geoclue`, its agent is off (`~/.config/autostart/geoclue-demo-agent.desktop` with `Hidden=true`), and `org.gnome.system.location enabled` is false. It asked an internet server for the position in bursts around every sleep, for a night light that is switched off.
The package stays, because GNOME's settings service needs its library. **It stays off in every later installation until Alexander says otherwise.** Maps, Weather and Clocks do not find the position by themselves any more; the GPS through ModemManager is not affected. Undo: `systemctl unmask geoclue`, delete that file, set the value to true.

## A camera that did not answer at the start (2026-12-31)

[river-camera-retry](camera/river-camera-retry) in `/usr/local/sbin`, started once 20 s after the start by [its service](camera/river-camera-retry.service). Installed; all three cameras were there, so it had nothing to do yet. Undo: `systemctl disable river-camera-retry`, delete both files.

## Why River was started, written down (2027-01-01)

[river-off-charge-log.service](off-charge/river-off-charge-log.service) reads four registers once at every start and adds one line to `/var/lib/river-off-charge/log`: the reason for the start, and whether River would have stayed dark to charge. It keeps the last 200 lines and changes nothing else. It is step 4 of [dark and charging when switched off](../../../docs/research/river-off-charging.md).

Installed with [river-off-charge-setup.sh](off-charge/river-off-charge-setup.sh) (`install`, `status`, `undo`; as root, from the folder with the three files). One restart: the line was written 14.6 s after the kernel's start, the service took 0.4 s, no service failed. Undo: `sudo sh river-off-charge-setup.sh undo`.
