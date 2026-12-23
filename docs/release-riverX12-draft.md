# River X12 source preview (DRAFT, not released)

**Draft of 2026-12-19.** Nothing here is tagged or published. Releases are named after their
kernel: river01 to river32, then riverX01 to riverX64, then riverZ001 onwards. This one becomes **River X12** (tag `riverX12`) if
riverX12 passes its trial period; it is installed as the daily kernel since 2026-12-20. The date and the contents are Alexander's decision. Results come from one phone; "built" and "host-tested" mean that it has
**not** run on the phone.

Like [0.1](release-preview.md), this is source, test tools and hardware results for the Moto G7
(`river`), not an installable system. For an offline check run `tests/run.sh` from a Git checkout.

## Read this first

**Linux does not charge this phone.** USB only powers it while Linux runs. To charge, restart into
Motorola's fastboot ([guide](guides/river-fastboot-topup.md)); it fills the battery to about 80 %.
The battery percentage follows use, but it has not been compared over a full charge yet, and nothing installed switches the phone off when
the battery runs low. Judge the battery by its voltage.

## What works

Measured on river29, the daily kernel until 2026-12-20, unless noted. Details and dates: [device status](../devices/river/device.md#what-works).

| Area | State |
| --- | --- |
| Screen, touch, graphics | Work. Touch is for the BOE replacement panel with a Himax chip; other panels are untested |
| Wi-Fi, USB networking | Work; Wi-Fi needs a file from the phone's own vendor partition ([fix 1](../devices/river/fixes/README.md)) |
| LTE data, SMS | Worked on Nura's own kernel with fixes 2 and 3; not repeated on river29 |
| Sound | Headphones, loudspeaker, earpiece, three microphones, with volume limits in the kernel |
| Bluetooth | Headphones; a keyboard with touchpad that stays paired |
| USB hub | Flash drive (plug either way round), keyboard, mouse and Ethernet; the phone feeds the hub, up to about 920 mA measured |
| Cameras | All three stream in the test tool `cam`; the main one at 1280×720 only |
| Sensors | Motion, light and five board temperatures. The compass reads but is not calibrated |
| Controls | Volume keys, Power key, torch, timed flash, vibration, microSD removed and put back while running |
| Sleep | Timed sleeps and waking with one Power press |
| FM radio | Only on test kernels started from RAM ([guide](guides/fm-radio.md)) |

## What does not work

- **Charging under Linux.**
- Sound in calls; a headset microphone; noticing a headphone plug.
- Proximity: the sensor's infrared emitter has no supply in the daily kernel. With it on, a
  [test kernel](../devices/river/approvals/riverX08.md#outcome) gets a clear reading.
- Screen rotation in Phosh, although the motion sensor follows the turns. Likely cause: the lock screen
  and the rotation lock, not yet proven.
- About 2 in 100 restarts into fastboot [hang](../devices/river/worklist.md#shutdown-hang) for about 37
  seconds; the phone recovers by itself. The cause is unknown.
- A photo from a camera app has not been tried. Autofocus, 12 MP and flash with a photo are missing.
- GPS has not been tested.

## New since 0.1

**Seen on the phone**

- Bluetooth sound, and a Bluetooth keyboard kept for daily use. USB through a hub. Volume keys. Changing
  the microSD card while running. The earpiece at the ear ([desk record](../devices/river/approvals/river29-desk2.md),
  [hub record](../devices/river/approvals/river29-otg-host.md), [log](../devices/river/logs/2026-12-18-unplugged-and-handson.txt)).
- A [service](../devices/river/fixes/README.md#river29-touchscreen-recovery-2026-12-16) that connects the touchscreen
  again if it is missing after a restart. A real failed start has not happened since, so the rescue
  itself is unproven.
- Three supervised [charging pulses](../devices/river/approvals/river29-charging-pulses.md) of at most about 20 seconds,
  up to 360 mA, with two software stops. They ran on a test image. This is not a usable charger.
- The charger chip's own timer gives its [first warning](../devices/river/approvals/river29-watchdog-short.md)
  after 16.4 s at its shortest setting. Whether it then stops the charging is not known.
- Two unplugged runs ([first](../devices/river/approvals/touch-gauge-unplugged-run.md),
  [second](../devices/river/logs/2026-12-18-unplugged-and-handson.txt)) on a test kernel with a battery guard
  and a charge counter that moves. Asleep it used 84 mA in one run and 51 mA in the other; the
  difference is unexplained.
- A [run of 8.45 hours](../devices/river/approvals/river29-long-unplugged-run.md) on battery with the daily
  kernel: all 50 sleeps worked and the gauge read a steady 30 mA asleep. The battery voltage suggests
  more; the difference is open.

- Five test kernels started from RAM, hands-free part only, none installed:
  [riverX07](../devices/river/approvals/riverX07.md#outcome), with a percentage that follows the charge (its
  successor [riverX12](../devices/river/approvals/riverX12.md#outcome) adds a gauge fix and is the daily kernel); [proximity](../devices/river/approvals/riverX08.md#outcome);
  [plug detection](../devices/river/approvals/riverX09.md#outcome);
  [stronger short vibrations](../devices/river/approvals/riverX10.md#outcome), about 8 dB at the start.
- A root filesystem backup script and an upgrade check.

**Built or written, not run on the phone**

- The louder steps of the [louder speaker](../devices/river/approvals/riverX11.md) kernel; only its silent gates
  and one sound check at today's level ran.
- Charging steps 2 to 4 as records with limits and stop rules. Step 1, with charging off,
  [ran on 2026-12-20](../devices/river/approvals/river29-watchdog-bite.md#outcome): the charger's timer can be restarted,
  and letting it run out changed nothing.
- A low-battery guard, host-tested only.
- Guides: [fastboot top-up](guides/river-fastboot-topup.md), [camera app](guides/river-camera-app.md),
  [upgrades](guides/upgrading-river.md), [backups](guides/backups.md).

## Known limits

- **River29 cannot be rebuilt from this repository alone.** It holds the FM and suspend
  [patches](../patches/fm/README.md), the touch driver, the battery tables and the sound profile. The
  other kernel changes, the images and the modules are not included; tracked checksums name them.
- One phone was tested: XT1962-4 with a replaced screen and an ATL battery, active slot a. The modem fix
  is written for slot a.
- A package upgrade can rewrite the boot menu so that the next restart uses Nura's kernel. Follow
  the [upgrade guide](guides/upgrading-river.md).
- The speaker has no protection firmware. The kernel's limits replace it; do not raise them.
- Never use the charger code of draft PR #239 on this phone: it would set about 4.82 V.
- Flashing can make a phone unusable. Make a [backup](guides/backups.md) first, and never write the modem,
  calibration or boot-chain partitions.
- FM: the marks for damaged RDS data are unverified, and recovery with Wi-Fi on is open.

## Before this can be a release

- [x] riverX07 endurance run: passed, 10 hours ([record](../devices/river/approvals/riverX07.md#outcome)).
- [ ] Results of the checks by hand and of the short unplugged run, and this page corrected to match them.
- [x] riverX12 is the installed daily kernel.
- [ ] The tables above describe riverX12 instead of river29.
- [ ] Alexander decides: date, whether kernel sources or images are part of it.
- [ ] Changelog section for River X12; README points to the final page; the word "draft" removed.
- [ ] `tests/run.sh` and the publishing checks pass, then a separate yes for publishing.

Licenses are unchanged ([annotations](../REUSE.toml)). For work that goes to another project, read its
rules first ([upstream notes](upstream/README.md)).
