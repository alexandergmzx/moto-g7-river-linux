# Fixes applied on the running Nura system (river)

All are files on Nura's own root filesystem; no partition is written.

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
`persist/rfs/msm/mpss/` over tqftpserv. Nura's `moto-modem-rfs-setup` (in
soc-qcom-msm8953-modem) is OpenRC-only and targets `/tmp/tqftpserv`; tqftpserv 1.3 under
systemd uses `/var/lib/tqftpserv`.

    sudo mkdir -p /var/lib/tqftpserv
    sudo cp -a /run/msm-firmware-loader/mnt/persist/rfs/msm/mpss/. /var/lib/tqftpserv/

A copy: `persist` stays mounted read-only and is never written. The modem writes into the
copy. These files are unique to this phone; they are not stored in the repository (the
partition backup has them). Undo: empty `/var/lib/tqftpserv`.

Result (after reboot + SIM PIN): operating mode `online`, registered on TELCEL (334020),
LTE, home, packet service attached.

## Open: mobile data stalls

`nmcli c add type gsm ifname '*' con-name telcel apn internet.itelcel.com`; the bearer
connects (IPv4 + IPv6, DNS), a few packets pass, then nothing; `rmnet_ipa0` counts TX
drops. Modem stays registered. Points at the IPA data path in the kernel, not at the SIM.
