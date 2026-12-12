# river26 as the daily kernel (decision G3, 2026-12-11)

Alexander chose option 2 on 2026-12-11: "I don't want a long test, so maybe 2 is better as I
won't use the phone as a daily driver soon". river26 becomes lk2nd's default boot entry; Nura's
own kernel stays on `/boot`, untouched, as a second entry. These are writes to `/boot` and to
installed system files: **each command below needs its own yes** (lab safety rules), none is covered
by a sheet.

## Files (all in `artifacts/`, sums in `artifacts/SHA256SUMS`)

| File | Goes to | What |
| --- | --- | --- |
| `river/river26/boot/vmlinuz` | `/boot/river26/vmlinuz` | river26 Image.gz |
| `river/river26/boot/initramfs` | `/boot/river26/initramfs` | Nura's initramfs + river26's module addon (byte-identical to the ramdisk of the tested RAM image) |
| `river/river26/boot/sdm632-motorola-river.dtb` | `/boot/river26/sdm632-motorola-river.dtb` | river26 dtb (kernel + dtb byte-identical to the tested RAM image) |
| `river/river26/boot/extlinux.conf` | `/boot/extlinux/extlinux.conf` | `default river26`; label river26 with the tested cmdline (incl. `panic=10 modprobe.blacklist=qcom_stats`); label postmarketOS byte-identical to today's |
| `devices/river/fixes/ucm-drafts/mics-v2/.../HiFi.conf` | `/usr/share/alsa/ucm2/Motorola/river/HiFi.conf` | the mic profile tested under river26 (`04baac49…`) |
| `river/nura/ramboot-nura-7.1.3-msm8953.img` | stays on the PC | recovery: Nura's own kernel, dtb and initramfs as a RAM image |

The river26 module folder is already on the phone (`/usr/lib/modules/7.1.3-river26-g66ebb339eb28/`,
installed under the river26 sheet).

## Commands (each needs a yes)

0. Recovery drill, nothing written: reboot to the bootloader, lk2nd from RAM (force-fastboot
   build), `fastboot boot artifacts/river/nura/ramboot-nura-7.1.3-msm8953.img`; pass: SSH up on
   `7.1.3-msm8953`. Proves the way back works before `/boot` changes.
1. Copy the five files to `/tmp/b` on the phone and check their sums there.
2. `sudo install -d -m755 /boot/river26 && sudo install -m644 /tmp/b/vmlinuz /tmp/b/initramfs /tmp/b/sdm632-motorola-river.dtb /boot/river26/ && sync`
3. `sudo cp -p /boot/extlinux/extlinux.conf /boot/extlinux/extlinux.conf.nura && sync`
4. `sudo install -m644 /tmp/b/extlinux.conf /boot/extlinux/extlinux.conf && sync`
5. `sudo install -m644 /tmp/b/HiFi.conf /usr/share/alsa/ucm2/Motorola/river/HiFi.conf`
6. `sudo systemctl reboot`; pass: SSH up on `7.1.3-river26-g66ebb339eb28`, card bound, FLL1
   message once, PipeWire lists the three mics and Headphones, amplifier off, fixes present.

## Way back

- From a running river26 or Nura: `sudo cp /boot/extlinux/extlinux.conf.nura /boot/extlinux/extlinux.conf && sync`
  (Nura's kernel is default again; `/boot/river26/` can stay or be removed).
- If river26 does not come up after step 6 (no SSH within 3 minutes): hold **Volume Down only**
  while powering on (both volume keys = EDL) to reach lk2nd's fastboot, then from the PC
  `fastboot boot artifacts/river/nura/ramboot-nura-7.1.3-msm8953.img`, SSH in, and restore
  `extlinux.conf.nura` as above.
- Profile: put back the headphone-only `HiFi.conf` from `devices/river/fixes/ucm/` (`c4a02b7f…`).

## Notes

- A Nura kernel package upgrade regenerates `extlinux.conf` (boot-deploy) and would make Nura's
  kernel the default again; kernel upgrades stay off anyway (touch module rule).
- Not tested before: suspend with the amplifier loaded (hardware review F5). If sleep misbehaves,
  use the way back.
- Approved by Alexander on 2026-12-11 in chat: "yes, I approve commands 0 to 6, run them".

## Outcome (2026-12-12)

0. Recovery drill: Nura's own kernel started from `ramboot-nura-7.1.3-msm8953.img` through lk2nd
   from RAM; SSH up on `7.1.3-msm8953`, no failed units.
1-5. All five files sum-checked on the phone; installed; `extlinux.conf.nura` kept
   (`6998e866…`); new `extlinux.conf` `420b288a…`; `HiFi.conf` `04baac49…`. `/boot` 24 % used.
6. Reboot: river26 up from `/boot` in 39 s, `7.1.3-river26-g66ebb339eb28`, no failed units,
   tested cmdline; codec, amplifier and card by themselves, FLL1 message once, no "Missing
   MCLK2", no MICVDD dummy, `devices_deferred` empty; amplifier Off, all AIF1TX inputs None.
   PipeWire: sink Headphones; source "Bottom microphone" (default), profiles for Top and Back
   microphones. `river-apply-fixes.sh --check`: fixes 1-3 present; fix 4 reported "refused" because
   its touch module was built for Nura's kernel. river26 does not need it: its own `himax_hx83112b`
   (river-custom) is loaded and "Himax Touchscreen" is registered (input3).
