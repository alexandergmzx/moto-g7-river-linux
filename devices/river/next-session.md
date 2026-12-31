# River next session (2026-12-31)

Short list for the next days. The full list is the [worklist](worklist.md), the results are in the [records](approvals/README.md),
the plan behind it the [feature roadmap](../../docs/feature-roadmap.md). Replace this file's contents each time.

The installed default is **riverX18** ([record](approvals/riverX18-daily.md#outcome)), riverX15 the second entry. lk2nd shows no menu: the default starts.
It charges by itself to about 92 %, from wall chargers at up to 2 A and from an awake PC at 300 mA ([guide](../../docs/guides/charging.md)). Rules: [records](approvals/README.md).

## Charging: installed, a few looks left

Installed since 2026-12-31, up to 2 A ([record](approvals/riverX18-wall.md#outcome-2026-12-31)). In passing: another charger, the phone in use while it charges, a start of the phone at the charger. Then [faster charging from a PC](worklist.md), and a try at 3 A with its own yes.

## Then, in this order

1. The other phone's shared screen in a WhatsApp video call, tried with a test video of that size; videos in the normal Firefox ([record](approvals/river-apps.md#a-whatsapp-video-call-2026-12-31)).
2. **Waking for a WhatsApp call or message over Wi-Fi** ([steps](../../docs/research/river-wake-on-call.md#whatsapp-the-same-wish-another-way)). By hand at the end: one message and one call from a second phone.
3. Switched off with the cable in: read after five power-offs whether the phone names the cable as the reason ([step 1](../../docs/research/river-off-charging.md#the-way-for-river)). Nothing is installed.
4. [Debugging an ESP32](../../docs/guides/esp32-debugging.md) from River. By hand: the hub with the board plugged in.
5. The [camera service](fixes/camera/river-camera-retry), one `fftest` run, 10 minutes of sound, sound after a sleep.
6. **One whole discharge between two rests of 2 hours**, for the [percentage](fixes/README.md#battery-percentage-that-follows-the-voltage-2026-12-30). By hand: the cable out, once.

## Later, in this order

| # | What | By hand |
| --- | --- | --- |
| 1 | Dark charging when switched off, after the measurement and with its own approval | one look |
| 2 | Laggy apps, the black screen, the quick swap of the USB port | none |
| 3 | Waking for a call and an SMS: a test kernel first | none |
| 4 | One outing: calls and SMS while asleep, GPS under open sky, radio, compass, daylight photos | 45 min, with the SIM |
| 5 | Upgrade drill, then a real kernel package | none |
| 6 | The [headset's microphone](../../docs/research/river-headset.md), with another 4-pole headset or under Android | the headset |

In passing, no appointment: a video in a WhatsApp chat, a word on how a day with River feels.

## Needs its own approval

- 4.37 V as a daily setting ([one charge](approvals/riverX18-100.md) is approved).
- The fix for a quick swap of the USB port, after its research and tests.
- Anything louder on the loudspeaker ([steps](../../docs/research/river-loudspeaker-protection.md#steps)).

## Messages to other projects, written by Alexander

17 lines of the lists are of this kind; the facts are in [docs/upstream](../../docs/upstream/README.md).
Kernel lists: results for the touch, gauge, charger, flash, camera and vibration series. Nura: the test report, the Wi-Fi file, `rmtfs` and `tqftpserv`, the wiki page. msm8953-mainline and lk2nd: the touch and sensor nodes.
