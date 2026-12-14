# A new phone: capture stock Android before installing Linux

The first step for any phone in this lab, before unlocking or flashing anything: while stock
Android still runs, record what works and how the vendor's software drives the hardware.
It costs a few hours then; on river it cost a wipe of Nura, a stock re-flash and a restore
(2026-12-11), because it was skipped.

## Why

- **A hardware baseline.** River's microphones were never tested under Android. On Linux they
  recorded nothing, and days went into software checks before the question "do they work at
  all?" could be answered. A repaired phone (river's screen had been replaced) may
  have faults that no driver will fix.
- **The answer key for every driver.** The vendor's kernel and modules show the exact register
  values, mixer settings, clocks, rails and pin roles each feature uses. Linux bring-up then
  copies known-good values instead of guessing (river's notes list 374 "guess",
  "unverified" or "unknown" items, most of which this capture answers).
- **It is cheapest before the unlock.** Unlocking wipes `userdata` anyway; afterwards any return
  to Android means another wipe and restore.

## The order

1. **Arrival checks** (while the phone can still be exchanged): model and storage, the whole touch
   screen including edges, calls, SMS, mobile data, Wi-Fi, Bluetooth, GPS, every camera,
   speaker, earpiece, **each microphone** (a recording per mic), headset, vibration, sensors
   (a sensor app: rotate, cover proximity, change light), USB-C both ways (charging and data
   from a PC, a flash drive through an adapter), the keys and LEDs. Write down what works.
2. **Save what is on the phone, read only.** Stock `boot`, `dtbo`, `vbmeta`, `vendor`, `system`,
   `oem`, `persist` images and the full firmware package of the exact installed build (check
   its kernel version string and module-signing key against the phone: on river the backed-up
   slot-b boot image was an older build whose kernel would not load the installed modules).
3. **Root without installing anything permanent, if possible,** then run the harvest kit:
   [android-harvest.md](android-harvest.md) (unattended collector, prompted hands-on steps,
   blocklist of dangerous reads). On river, `fastboot boot` of a Magisk-patched image crashed
   into recovery; writing it to `boot_a` worked (the flash replaces it later anyway). Root
   usually needs the unlock: then do steps 1 and 2 before unlocking, and step 3 right after
   the unlock, before flashing anything else.
4. **Only then** unlock (if not yet done) and install the Linux distribution.

## What river's trip showed

- Motorola's audio, touch and vibration drivers are signed modules on `vendor_a`, readable from
  Linux later; but live register values, traces of what the drivers write during each use,
  and "does this part work" need Android running.
- Keep the phone offline on Android (no Wi-Fi, SIM out at first, automatic system updates off)
  so no update writes the other slot.
- Records: [devices/river/device.md](../../devices/river/device.md) (timeline 2026-12-11/12),
  plans `devices/river-android/` and `devices/river-return/`.
