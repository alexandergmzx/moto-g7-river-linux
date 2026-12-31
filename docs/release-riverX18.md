# River X18 alpha

State of 2026-12-27. Newer: the [River X18 beta](release-riverX18-beta.md), where the phone charges to about 92 %. The kernel kit is still this one.

The third release of the Moto G7 work, and the first called **alpha**: the phone now does the basic work of a phone under Linux, on one phone, with limits you should know
before you try it. It is named after its kernel, riverX18, installed on the phone since 2026-12-26.

Like the [X12 preview](release-riverX12.md), it is source, tools, hardware results and a kernel kit for the Moto G7 (`river`), **not an installable system**.

**What it is for:**

- **Robots with their own local AI.** The goal is a robot that sees, listens and decides on the phone itself. The cameras, microphones and motion sensors work today; running AI models on the phone is the next thing to try.
- **Cheap old phones that stay useful.** The software stops long before the hardware does.
- **Anyone who wants to learn, fix or build on it.** The full source patch, configuration and test records are public.

On the way: [Mobian](research/river-mobian-port.md#first-start-2026-12-24), which already starts on the lab's phone from a microSD card, and a move to the latest kernel.

This first alpha is a kernel for developers to build on, not an installer yet. Make a [backup](guides/backups.md) and start it from RAM first.

## New since X12

- **Calls with sound**, in and out, on the earpiece and the headset ([record](../devices/river/approvals/riverX18-outdoor.md)).
- **WhatsApp calls** in both directions on the loudspeaker, over Wi-Fi, in Firefox ([record](../devices/river/approvals/river-apps.md#whatsapp-calls-and-a-4-pole-headset-2026-12-27)).
- **SMS, LTE data and GPS** checked on this kernel outdoors ([record](../devices/river/approvals/riverX18-outdoor.md#outcome)).
- **The phone charges by itself from a PC's USB port**, 300 mA, up to about 75 % ([record](../devices/river/approvals/riverX18-charging.md#outcome)). This is the lab's own setup, **not part of the
  kernel kit**: see below.
- **Proximity, a headphone plug that is noticed, and stronger vibration** ([record](../devices/river/approvals/riverX15-daily.md#outcome)).
- **Apps for the phone:** FM radio with station names, a level, a sound meter, a pedometer, Wi-Fi and network views, call buttons ([list](guides/phone-apps.md)).
- A low-battery guard that switches the phone off in time.

## What works

| Area | State on riverX18 |
| --- | --- |
| Calls, SMS, LTE data | Work, with fixes 1 to 3 of the [fix list](../devices/river/fixes/README.md) |
| Sound | Headphones, loudspeaker, earpiece, three microphones |
| Wi-Fi, USB networking, Bluetooth | Work |
| Screen, touch, graphics | Work. Touch is for the BOE replacement panel with a Himax chip; other panels are untested |
| Cameras | All three stream; photos from an app are limited |
| GPS | A position after 2 to 3.5 minutes, 18 to 25 seconds at a second start |
| Sensors | Motion, light, proximity. The compass is not calibrated |
| Battery | Voltage, current, temperature, percentage |
| FM radio | Works with a headset as antenna, with station names |

Details and dates: [device status](../devices/river/device.md#what-works).

## What does not work, or not yet

- **Charging above about 75 %, and wall chargers.** The way to 95 % is [being tested](../devices/river/approvals/riverX18-95.md).
- **A headset's microphone and button.** The microphone was heard in one call and not in a recording; the button was not seen.
- The main camera sometimes does not answer at a start, and then all three are missing until the next one.
- Restarts into fastboot sometimes [hang](../devices/river/worklist.md#shutdown-hang) for about 37 seconds; the phone recovers by itself.
- Fingerprint reader.

Not tested: whether a call or an SMS wakes the phone from sleep.

## Read this before you try it

- **The kernel kit does not charge the phone.** Its charger driver leaves the charger alone unless told otherwise. The controller and the guard that charge the lab's phone have limits for one phone and one battery:
  do not copy them to another phone as they are. Charge in Motorola's fastboot ([guide](guides/river-fastboot-topup.md)).
- **The kit is not a ready boot image.** It needs an initramfs and a boot configuration of your own ([guide](guides/custom-kernel.md)). Start it from RAM first.
- One phone was tested: XT1962-4 with a replaced screen, active slot a. The modem fix is written for slot a.
- Do not raise the speaker limits in the kernel.
- Never use the charger code of draft PR #239 on this phone: it would set about 4.82 V.
- Flashing can make a phone unusable. Never write the modem, calibration or boot-chain partitions.

Licenses are unchanged ([annotations](../REUSE.toml)). For work that goes to another project, read its rules first ([upstream notes](upstream/README.md)).
