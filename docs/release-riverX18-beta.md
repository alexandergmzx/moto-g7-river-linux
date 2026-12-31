# River X18 beta

The Moto G7 as a phone under Linux (Nura, formerly postmarketOS, with the Phosh interface): one development phone, with the limits below. The kernel is the one of the [X18 alpha](release-riverX18.md); two of its drivers, for charging and for the battery percentage, are replaced by changed ones. New are also the apps around it and a repair in the program that draws the screen.
It is **not an installable system**: source, tools, the [alpha's kernel kit](https://github.com/alexandergmzx/moto-g7-river-linux/releases/tag/riverX18) and test records. The kit does not charge the phone and has the older battery percentage.

![The Moto G7 in its new black case, beside the brown old case it came in](media/river/phone-cases.png)

**What went in on 2026-12-30 and 31 has only hours of use behind it:** charging from a wall charger, the picture in WhatsApp video calls, the board beside the phone, the battery percentage, the changed low-battery guard, WhatsApp always on and its call screen, the volume of radio and recordings, Settings on the graphics chip.

## New since the alpha

- **Charges by itself from a wall charger, at up to 2 A**, and to about 92 % in place of 75 %. From a PC as before, at about 300 mA ([how](guides/charging.md)).
- **The battery percentage is pulled towards what the voltage says**, in place of only counting from a start value ([how](../devices/river/fixes/README.md#battery-percentage-that-follows-the-voltage-2026-12-30)). Replayed on the five recorded runs its values were chosen on, it stayed within about 3 points, before up to 13 too high. Then checked once in use: after 2 hours of rest it showed 78 %, the voltage said 79 %.
- **The low-battery guard was changed to judge the battery better under load**: checked on five recorded readings, not yet over a whole discharge ([record](../devices/river/approvals/river-lowbatt.md#outcome)).
- **Silent low-battery notices** ([how](../devices/river/fixes/README.md#low-battery-guard-2026-12-24)). Shown on the phone in a trial, not yet seen at a really low battery.
- **WhatsApp (its web page, in Firefox, in a window of its own) stays open by itself, and a call lights the dark screen and vibrates** ([record](../devices/river/approvals/river-apps.md#whatsapp-always-on-2026-12-30)). A call has a [screen of its own](../devices/river/approvals/river-apps.md#a-whatsapp-call-as-a-phone-call-2026-12-30) with Answer and Decline, also above the lock screen. Answered, declined and hung up in real calls, with both sides heard.
- **Settings scrolls at about 28 pictures a second**, before 15 to 18; in its long list of apps at 25 ([measured](../devices/river/fixes/README.md#settings-and-the-graphics-wait-2026-12-30)). Smoother by eye in 3 of 3 hidden comparisons ([record](../devices/river/approvals/river-apps.md#speed-radio-recordings-and-one-whatsapp-call-2026-12-30)).
- **A crash when the screen turned after a graphics hang, mended:** the missing check was found and proven on the PC ([cause and tests](research/river-corrections-2026-12-28.md#7-graphics-chip-and-the-crash-of-phosh)); 16 turns on the phone ran well, but the crash itself was not provoked there.
- **Louder radio and recordings:** the radio plays at the phone's own volume, with a Boost switch for the loudspeaker (about 12 dB, hiss included). Recordings with the bottom microphone are set 24 dB louder; calls are unchanged ([record](../devices/river/approvals/river-apps.md#speed-radio-recordings-and-one-whatsapp-call-2026-12-30)).
- **A board beside the phone that watches it** ([page](../companion/README.md)): a T-Beam S3 on the USB-C hub measures air pressure, temperature and humidity, keeps a record and reports by radio. If the phone goes silent, it switches its output off after 0.3 seconds, also when the phone sleeps. Nothing hangs on that output yet.
- **A serial board on the phone, and debugging it from the phone:** an ESP32-S3 through a USB-C hub, read and restarted, then stopped at breakpoints and run on with OpenOCD and GDB ([timeline](../devices/river/device.md#timeline)).

## Works, partly, not yet

| | State |
| --- | --- |
| **Works** | Calls with sound, SMS, LTE data, Wi-Fi, Bluetooth headphones and keyboard, touch, rotation, FM radio, sound recordings, WhatsApp calls over Wi-Fi, vibration, torch, light and proximity sensors, wired headphones (chosen by hand in the sound settings), microSD |
| | USB devices through a hub, at most 1 A for everything together: a serial board (ESP32-S3), and debugging it with OpenOCD and GDB on the phone; drive, keyboard, mouse and Ethernet. The phone feeds them from its battery and does not charge meanwhile. No driver for CH340 and PL2303 serial adapters |
| **Partly** | WhatsApp always open: except at a low battery, and the phone does not sleep meanwhile. With the screen dark that takes about 54 mA, so about 32 hours from 92 % to the switch-off (worked out from 2 hours) |
| | WhatsApp video calls: each side's camera was seen by the other, in two calls on one day. The other side's shared screen can be shown at full size, by a test, not seen in a call yet. Sharing the phone's own screen works in Firefox, 7 of 7 tries with a repaired service, not tried in a call ([record](../devices/river/approvals/river-apps.md#a-whatsapp-video-call-2026-12-31)) |
| | WhatsApp waking the phone from sleep: one message and one call came through in a first trial. Not installed: longer sleeps and the gain in battery time are not measured yet ([result](research/river-wake-on-call.md#first-try-with-a-message-and-a-call-2026-12-31)) |
| | Battery percentage: new, one point off in its one check at 79 %. Not checked at half charge or lower, in the cold or near empty |
| | Charging by itself: at a USB-C wall charger that offers 3 A, up to 2 A, from about half full to 90 % in 85 minutes, then unplugged by hand. New and tried with one charger; its own stop when full was seen at a PC, not at a wall charger yet ([record](../devices/river/approvals/riverX18-wall.md#outcome-2026-12-31)); 300 mA at another plain wall charger, not tried yet. From a PC slow, about 300 mA with the screen dark, far less with it on and bright, and only while the PC is awake |
| | Cameras: photos with all three, the main camera's only 1024 by 576 (its full 12 megapixels run with a new driver in a [first test](guides/river-camera-app.md#the-main-camera-at-its-full-size-2026-12-31), not installed), no autofocus, daylight not judged yet. At some starts the cameras are missing until the next start |
| | Speed: YouTube's desktop page and Software stay slow |
| | GPS: finds its position, not tested under open sky |
| | Compass: read, not calibrated |
| **Not yet** | Charging from a PC that sleeps or is off. More than 2 A. At a Quick Charge charger, or one the phone does not recognise for sure, the battery is not charged at all; the charger only feeds the phone |
| | A wired headset's microphone and button. Its sound works. The cause is open; the same headset is to be compared under Android ([record](../devices/river/approvals/river-apps.md#the-headsets-microphone-again-2026-12-30)) |
| **Not expected** | Fingerprint reader |
| **Not tested** | Waking from sleep for a normal call or an SMS. The Speaker, Mute and volume buttons in a normal call, and plugging headphones in during one. Automatic brightness, and a screen that goes dark at the ear. Run time over a day of use |

Photos from the Camera app, Bluetooth devices, USB drive, keyboard, mouse and Ethernet, turning the phone by hand, the torch, the light and proximity sensors and microSD were last tried on earlier kernels, not again on riverX18.

**This is not finished.** On 2026-12-31 the [worklist](../devices/river/worklist.md) alone had 57 open lines, some of them messages to other projects. [The next steps](../devices/river/next-session.md) have the order.

## Good to know

- Without a cable the phone switches itself off when the battery is low, to spare an old one: at about 22 % at rest, judged by the voltage and not by the percentage shown. With the screen on it warns 30 seconds before. Plug it in before starting it again.
- The icon "WhatsApp always on" decides. On: WhatsApp stays open, calls ring and the phone stays awake. Off: the phone may sleep, and calls ring only while you have WhatsApp open yourself.
- At about 38 %, once the screen is dark, WhatsApp closes with a silent notice and calls no longer ring. It opens again after some charging. (Tried with made-up battery readings only.)
- The charging setup has limits made for one phone and one battery. Do not copy it to another phone as it is.
- What the alpha page says under [Read this before you try it](release-riverX18.md#read-this-before-you-try-it) still holds.
