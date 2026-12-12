# river29 as the daily kernel (2026-12-12)

Alexander asked on 2026-12-12: "yes, install river29 as the daily kernel". river29 becomes
lk2nd's default boot entry. river26 stays as the second entry and Nura's own kernel as the
third, both untouched. These are writes to `/boot`, so **the commands below need his yes**
(lab safety rules); no sheet covers them.

## Why river29

river29 = river26 (mics, loudspeaker amp, MCLK2) + earpiece cap, vibration driver, compass,
light/proximity chip, board thermistors. Its RAM boot (sheet `river29.md`, log
`logs/2026-12-12-river29.txt`) brought everything up by itself, with no failed units and no
real errors. The run stopped early on one rule: `hkdm` (Nura's hotkey daemon) holds the
vibration input node as a reader. That is harmless, and it is accepted here: hkdm only reads
key events and never sends force-feedback. The 10-minute recheck was skipped, so the first
hours as the daily kernel are its long test; river26 is one menu entry away.

Known gaps (not blockers): feedbackd does not drive the vibration motor (driver name);
iio-sensor-proxy shows no proximity sensor (so no "always near" screen blanking either); the
earpiece is not in the audio profile yet.

## Files (all in `artifacts/`, sums in `artifacts/SHA256SUMS`)

| File | Goes to | What |
| --- | --- | --- |
| `river/river29/boot/vmlinuz` | `/boot/river29/vmlinuz` | river29 Image.gz (`4ce040c0…`) |
| `river/river29/boot/initramfs` | `/boot/river29/initramfs` | ramdisk of the tested RAM image, byte for byte (`8a9b126f…`) |
| `river/river29/boot/sdm632-motorola-river.dtb` | `/boot/river29/sdm632-motorola-river.dtb` | river29 dtb (`631b0f89…`); kernel + dtb = the tested image's kernel, byte for byte |
| `river/river29/boot/extlinux.conf` | `/boot/extlinux/extlinux.conf` | `default river29`; labels river29 (the tested cmdline), river26 and postmarketOS (both byte-identical to today's) (`d9960f2d…`) |

The river29 module folder is already on the phone (`/usr/lib/modules/7.1.3-river29-g8437cb0261ec/`,
from the RAM boot). `/boot` has 328 MB free; river29 needs about 28 MB. The audio profile is unchanged.

## Commands (need a yes)

1. Copy the four files to `/tmp/b29` on the phone and check their sums there.
2. `sudo install -d -m755 /boot/river29 && sudo install -m644 /tmp/b29/vmlinuz /tmp/b29/initramfs /tmp/b29/sdm632-motorola-river.dtb /boot/river29/ && sync`
3. `sudo cp -p /boot/extlinux/extlinux.conf /boot/extlinux/extlinux.conf.river26 && sync`
4. `sudo install -m644 /tmp/b29/extlinux.conf /boot/extlinux/extlinux.conf && sync`
5. `sudo systemctl reboot`. Pass: SSH up on `7.1.3-river29-g8437cb0261ec` with the tested
   cmdline, no failed units, card components include `river-epcap:104`, amplifier Off,
   PulseAudio lists Speaker, Headphones and the three mics, touch registered, the compass,
   light sensor and thermistors present, no new errors in dmesg.

## Way back

- From a running system: `sudo cp /boot/extlinux/extlinux.conf.river26 /boot/extlinux/extlinux.conf && sync`
  (river26 default again) or `extlinux.conf.nura` (Nura's kernel).
- If river29 does not come up (no SSH within 3 minutes): hold **Volume Down only** while
  powering on (both volume keys = EDL) to reach lk2nd's fastboot, then from the PC
  `fastboot boot artifacts/river/river26/ramboot-7.1.3-river26-g66ebb339eb28.img` (or Nura's
  `artifacts/river/nura/ramboot-nura-7.1.3-msm8953.img`), SSH in, and restore as above.
