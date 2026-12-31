# Changelog

## River X18 beta (2026-12-31)

What works, what works partly and what is missing: [beta page](docs/release-riverX18-beta.md).

- **Charges by itself from a wall charger** (2026-12-31): up to 2 A at a USB-C charger that offers 3 A, 300 mA at another plain one; a PC stays at 300 mA. Tried with one charger and unplugged by hand at 90 %; its own stop when full was not seen there yet.
  [Record](devices/river/approvals/riverX18-wall.md#outcome-2026-12-31)
- **First charge from a wall charger under Linux** (2026-12-31): up to 2 A into the battery, 878 mAh in 40 minutes, against about 3 hours from a PC. One session with a test driver.
  [Record](devices/river/approvals/riverX18-dell-fast.md#outcome-2026-12-31)
- **Answer works while the lock screen is up** (2026-12-31): right after a start of the phone it had done nothing. 2 of 2 real calls picked up since.
  [Record](devices/river/approvals/river-apps.md#answer-did-nothing-while-the-lock-screen-was-up-2026-12-31)
- **The phone's own screen can be shared** (2026-12-31): from Firefox in 7 of 7 tries, with a repaired service in the background. Not tried in a call.
  [Record](devices/river/approvals/river-apps.md#a-whatsapp-video-call-2026-12-31)
- **WhatsApp video calls show the other side** (2026-12-31): the picture had been black, because the phone's hardware video decoder gives none; now the processor decodes. Seen in a call. A shared screen of 1080 x 2400 is drawn completely in a test. The camera is used without a question, like the microphone.
  [Record](devices/river/approvals/river-apps.md#a-whatsapp-video-call-2026-12-31)
- **One command to debug an ESP32-S3** (2026-12-31): `esp-debug` shows the source line, steps, stops on both cores and lists the tasks by name. All 14 checks pass with a real board, on the PC and on the phone.
  [Guide](docs/guides/esp32-debugging.md)
- **The location service is off** (2026-12-31): it asked an internet server for the position in bursts, for a night light that is switched off. [How](devices/river/fixes/README.md#no-location-service-2026-12-31)
- **A battery percentage that follows the voltage** (2026-12-30): the old one only counted charge and ended up to 13 points too high in replayed runs. In its first check in use it was one point off; over whole days it is still being checked.
  [How it works](devices/river/fixes/README.md#battery-percentage-that-follows-the-voltage-2026-12-30)
- **A low-battery guard that judges the battery better under load** (2026-12-30): it should no longer switch the phone off early in heavy use. A whole discharge with it is open.
  [Record](devices/river/approvals/river-lowbatt.md#outcome)
- **Settings scrolls smoothly** (2026-12-30): drawn by the graphics chip, about 28 pictures a second in place of 15 to 18, and smoother by eye in 3 of 3 hidden comparisons.
  [How it is installed](devices/river/fixes/README.md#settings-and-the-graphics-wait-2026-12-30)
- **Louder radio and recordings** (2026-12-30): the radio plays at the phone's own volume, with a boost for weak stations, and recordings are 24 dB louder.
  [Record](devices/river/approvals/river-apps.md#speed-radio-recordings-and-one-whatsapp-call-2026-12-30)
- **A board that watches the phone** (2026-12-31): a T-Beam S3 on the USB-C hub measures the air, keeps a record, reports by radio, and switches its output off 0.3 seconds after the phone falls silent. Nothing hangs on that output yet. [Page](companion/README.md).
- **Settings is in the menu again** (2026-12-31): it and Mobile Settings had been hidden. [How](devices/river/fixes/README.md#settings-and-the-graphics-wait-2026-12-30).
- **USB serial works, and debugging over it** (2026-12-30): an ESP32-S3 board through the USB-C hub, both directions, stopped at breakpoints and run on with OpenOCD and GDB. [Timeline](devices/river/device.md).
- **WhatsApp calls look like phone calls** (2026-12-30): a call opens a screen with Answer and Decline, also above the lock screen. In real calls Answer, Hang up and Decline work, and both sides hear each other. [Record](devices/river/approvals/river-apps.md#a-whatsapp-call-as-a-phone-call-2026-12-30).
- **WhatsApp always on** (2026-12-30): it opens by itself, opens again after a crash, and a call lights the dark screen and vibrates. An icon switches it off. WhatsApp no longer asks for the microphone. [Record](devices/river/approvals/river-apps.md#whatsapp-always-on-2026-12-30)
- **A WhatsApp call with the phone-view add-on** (2026-12-30): it rings, is clear and has no echo. [Record](devices/river/approvals/river-apps.md#speed-radio-recordings-and-one-whatsapp-call-2026-12-30)
- **The phone charges by itself to about 92 %** (2026-12-28), in place of about 75 %, from a PC USB port; `river-charging limit 75` goes back. Charging was off after a restart and after a
  hard restart during a charge, and the first whole charge ended by itself: 4.275 V at rest, at most 26.7 °C. [Record](devices/river/approvals/riverX18-92.md#outcome-2026-12-28)
- **A crash when the screen turns, mended** (2026-12-28): the program that draws the screen has the missing check; the screen was turned 16 times without a crash, with apps, Firefox and the keyboard. The repair is proven on the PC; the crash itself was not provoked on the phone.
  [How it is installed](devices/river/fixes/README.md#mended-phoc-2026-12-28)
- **Silent low-battery notices** (2026-12-28): one when the battery gets low, one 30 seconds before the phone switches off; plugging in stops it.
  [How it works](devices/river/fixes/README.md#low-battery-guard-2026-12-24)
- **A charge to 92 % under Linux** (2026-12-27): the charger held 4.356 V by itself and the phone ended the charge when the current had fallen, at most 26.8 °C. The daily stop was still about 75 % that day.
  [Record](devices/river/approvals/riverX18-95.md#outcome-2026-12-27)

## River X18 alpha (2026-12-27)

What works and what is missing: [release page](docs/release-riverX18.md).

- **Call buttons that act on the call** (2026-12-27): Speaker, Mute and the volume keys now reach the sound of a phone call, and the output from before comes back afterwards.
  Checked on the phone without a call; a real call is next. [Record](devices/river/approvals/river-apps.md#call-buttons-and-whatsapp-web-2026-12-27)
- **WhatsApp calls work both ways on the loudspeaker, without echo, and incoming calls ring** (2026-12-27). A headset's two ears work in a call too.
  [Record](devices/river/approvals/river-apps.md#whatsapp-calls-and-a-4-pole-headset-2026-12-27)
- **WhatsApp made for a phone's screen** (2026-12-27): an add-on for its Firefox profile shows the chats or one chat at a time, larger and with a Back button. The
  keyboard comes only when the message box is tapped. Installed and checked on the real page. [Record](devices/river/approvals/river-apps.md#whatsapp-on-a-phones-screen-2026-12-27)
- **A charger driver with a selectable voltage** (2026-12-27): made for one charge to about 95 %, and rehearsed on the phone without charging. The daily stop stays at about 75 %.
  [Record](devices/river/approvals/riverX18-95.md)
- **WhatsApp Web as an app of its own** (2026-12-27): it opens as on a computer and keeps the phone awake while open. Firefox on the phone carried an internet call with itself
  without losing a packet. [Record](devices/river/approvals/river-apps.md#call-buttons-and-whatsapp-web-2026-12-27)
- **Phone calls with sound** (2026-12-26): on riverX18, calls in and out, heard in both directions on the earpiece and the headset.
  [Record](devices/river/approvals/riverX18-outdoor.md)
- **SMS, mobile data, GPS and FM radio outdoors on riverX18** (2026-12-26): SMS both ways, LTE data at up to 1.87 MB/s, a GPS position after 2 to 3.5 minutes and after
  18 to 25 seconds at a second start, and FM radio with the station's name on the screen. [Record](devices/river/approvals/riverX18-outdoor.md#outcome)
- **riverX18 stops charging by itself** (2026-12-26): at 4.19 V, 4.084 V at rest, and it stayed off. It charges from a laptop too.
  [Record](devices/river/approvals/riverX18-charging.md#outcome)
- **riverX18 charges by itself** (2026-12-26): the automatic charging of riverX15, for both kernels now, with the same limits: 300 mA from a PC USB port, stop at about 75 %.
  Charging was off after a restart and after a hard restart during a charge. [Record](devices/river/approvals/riverX18-charging.md#outcome)
- **riverX18 is the daily kernel** (2026-12-26): riverX15 plus the sound path for calls. Every check passed from RAM and from the disk; riverX15 stays as the way back.
  [Record](devices/river/approvals/riverX18-daily.md#outcome)
- **Sound through the loudspeaker's protection firmware** (2026-12-26): clean at the usual limit and no rattle in a hidden comparison. The firmware is off in daily use, and the
  volume limit is unchanged. [Record](devices/river/approvals/riverX18-sound.md#outcome)
- **Charging checked by hand** (2026-12-26): holding Power for about 11 seconds during a charge resets the phone and leaves charging off. A sleeping
  phone wakes when the cable goes in and charges. [Record](devices/river/approvals/riverX15-charging.md#outcome)
- **Taps on the phone's keyboard are felt** (2026-12-26), with a stronger vibration theme.
  [Files and undo](devices/river/fixes/README.md#local-settings-and-test-files-2026-12-10)
- **The loudspeaker's protection firmware runs under Linux** (2026-12-26): test kernel riverX17 from RAM, in silence. Not shown yet that it
  protects; the volume limit is unchanged. [Record](devices/river/approvals/riverX17.md#outcome), [notes](docs/research/river-loudspeaker-protection.md)
- **Mobian charges by itself too** (2026-12-24): the same driver, limits and guard run on the microSD card. A killed controller, a killed
  guard, a restart and a forced crash during a charge all ended with charging off. [Record](devices/river/approvals/mobian-charging.md#outcome)
- **The phone charges by itself under Linux** (2026-12-24): automatic charging is installed on riverX15. 300 mA from a PC USB port,
  stop at about 75 %, with a guard of its own that watches temperature, current, voltage and time. Charging was off after a restart
  and after a hard restart during a charge. Wall chargers are not supported yet. [Record](devices/river/approvals/riverX15-charging.md#outcome)
- **Low-battery guard installed** (2026-12-24): the phone switches itself off below 3.75 V at rest, about 22 %, when no cable is in.
  It checks every 30 minutes, also from sleep. [Record](devices/river/approvals/river-lowbatt.md#outcome)
- **riverX15 is the daily kernel** (2026-12-24): riverX12 plus proximity that sees a hand, headphone plug detection, a stronger
  vibration and the battery display fix. Every check passed from RAM and from the disk; riverX12 stays as the way back. The charger
  driver came with it; automatic charging was switched on later the same day. [Record](devices/river/approvals/riverX15-daily.md#outcome)
- **First automatic charge under Linux** (2026-12-24): the charge control started a charge by itself, stopped it by itself at about
  75 % and kept it off. riverX13 from RAM, 300 mA from a PC port. The first try had started a second charge while the battery
  settled; it now starts again only below about 70 %. Charging also stayed off after a restart with the cable left in.
  Not installed; the daily kernel still does not charge. [Record](devices/river/approvals/riverX13-controller-charge.md)
- **First long charge under Linux** (2026-12-23): riverX13 from RAM charged the battery for 58 minutes at about
  292 mA, from 3.814 V to 3.889 V at rest, with no stop. The daily kernel still does not charge.
  [Record](devices/river/approvals/riverX13.md#outcome-of-run-3-2026-12-23)
- **The charger chip stops by itself** (2026-12-23): with its timer left alone, it cut the battery current 8.4 to
  8.6 s after the warning stage, in two of two runs, before any software stop.
  [Record](devices/river/approvals/river29-watchdog-cutoff.md#runs-of-2026-12-23)
- **Automatic charge control, first version** (2026-12-23): not installed. On the phone, without charging, it
  recognised the PC port and switched off after a kill and after a hang ([record](devices/river/approvals/riverX13-controller.md)). It charges
  from a PC port below about 75 %, stops at about 76 to 78 % for now, and stays off after a fault.
  [Design](docs/research/river-charge-controller-design.md)
- **Charging was off after a crash and after a restart** (2026-12-23), one run each, with the cable pulled right after the reset.
  With the cable left in: tested on 2026-12-24, above. [Record](devices/river/approvals/river29-charge-reset.md#outcome-of-2026-12-23)
- **The charger driver stops by itself** (2026-12-23) when the cable is pulled, above a voltage limit and above a temperature
  limit; the two limits were lowered for the test. [Record](devices/river/approvals/river29-charge-stops.md#outcome-of-2026-12-23)
- **The low-battery guard no longer reads the USB voltage** (2026-12-23), which can restart the charger's input. Host-tested, not
  installed. [Trial plan](docs/research/river-lowbatt-phone-trial.md)
- **The stay-awake script follows USB power on the phone** (2026-12-23): it let the phone sleep again when the cable
  came out and took hold when it came back. Its own suspend after 15 minutes is not tested on the phone yet.
  [Fixes](devices/river/fixes/README.md#temporary-stay-awake-on-the-pc-cable-2026-12-21)
- **Top-up from nearly empty measured** (2026-12-23): about 3.5 hours in Motorola's fastboot took the battery from
  3.444 V to 3.847 V, about half. [Guide](docs/guides/river-fastboot-topup.md#what-to-expect)

## River X12 preview (2026-12-23)

What works and what is missing: [release page](docs/release-riverX12.md).

- **The battery percentage moves** (riverX12, 2026-12-20): it follows the current instead of staying at its
  boot value as on river29. The pages that still called it frozen are corrected (2026-12-23). It has not been
  compared over a full charge yet, so tests still go by voltage. Still missing: charging under Linux.
  [Battery rule](devices/river/approvals/README.md#battery-rule-since-2026-12-12)
- **One meaning per vibration cue** (2026-12-23): one buzz is the next step, two are finished, three are stop. The
  unplugged-run script now buzzes once when a run starts; before, it buzzed twice, the same as at the end.
  [Cues](devices/river/approvals/README.md#cues-in-hands-on-tests-since-2026-12-23)
- **Why the charging pulses stopped** (2026-12-21): the test's own readings. Each read of the USB input voltage
  can restart the charger's input for about 0.12 s: 278 of 278 restarts came right after such a read, none in
  20 minutes without. The test tools no longer read it and passed a rehearsal without charging.
  [Record](devices/river/approvals/river29-watchdog-cutoff.md#runs-a-and-b-2026-12-21)
- **riverX13, the first charging test kernel on riverX12's base** (2026-12-21): from RAM it matched riverX12 in
  every check, and its charger driver wrote nothing while unarmed. A first long charge at 300 mA is prepared,
  not run. [Record](devices/river/approvals/riverX13.md)
- **Battery run nearly empty** (2026-12-23): a temporary setting kept the phone awake while the PC, and with it
  the USB power, was off. Its replacement follows USB power; host-tested, not run on the phone yet.
  [Fixes](devices/river/fixes/README.md#temporary-stay-awake-on-the-pc-cable-2026-12-21)
- **riverX12 is the daily kernel** (2026-12-20), after its unplugged run (5 of 5 sleeps on battery) and a passed
  bad-boot drill. Five of five cold boots passed after the install. river29 stays in the boot menu as the fallback.
  [Record](devices/river/approvals/riverX12-daily.md#outcome)
- **riverX07 ran from RAM** (2026-12-19): 11 boots, 20 display cycles,
  timed sleeps, volume caps, the percentage and the FM driver passed. The FM sound check missed the
  script's limit; the recording is good by analysis. Not installed: riverX12 took its
  place. [Record](devices/river/approvals/riverX07.md#outcome)
- **Three test kernels ran from RAM** (2026-12-19).
  [riverX08](devices/river/approvals/riverX08.md#outcome): the proximity sensor's infrared emitter had
  no supply; with it on, the reading rises from 103 to 780 (cover test open).
  [riverX09](devices/river/approvals/riverX09.md#outcome): the kernel sees a plug in the headphone
  jack (moving the plug is open). [riverX10](devices/river/approvals/riverX10.md#outcome): short
  vibrations start about 8 dB stronger, long ones are unchanged (feel check open).
- **Long unplugged run on river29** (2026-12-19): 8.45 hours, 50 of 50 sleeps, about 1.7 % of the
  battery per hour. The gauge reads a steady 30 mA asleep, the battery voltage suggests about 48;
  the true value is open. [Record](devices/river/approvals/river29-long-unplugged-run.md#outcome)
- **riverX07 passed its endurance run** (2026-12-20): 10 hours from RAM on USB, 16 boots, 64 timed sleeps
  and 320 screen cycles, every check passed. A first run ended after 225 minutes when a restart hung.
  [Record](devices/river/approvals/riverX07.md#outcome)
- **riverX12: riverX07 plus a gauge fix** (2026-12-20): long sleeps on the cable no longer count as measured when
  the gauge chip was resting. Its full acceptance run from RAM passed, and 126 minutes of endurance
  with one restart hang. Touch and
  speaker by hand passed. Installed the same day, see above.
  [Record](devices/river/approvals/riverX12.md)
- **Charging step 1 done, with charging off** (2026-12-20): the charger chip's safety timer restarts when the kernel
  confirms in time, and letting it run out neither resets the phone nor changes a setting. Whether it cuts a charge is
  the next step. [Record](devices/river/approvals/river29-watchdog-bite.md)
- **Charging step 2 stopped itself twice** (2026-12-20). First try: half a second after charging switched on, the battery briefly gave
  202 mA while the charger started, and the module's safety stop ended the test at once, as designed. Second try,
  with a changed start rule: 380 to 453 mA into the battery, then a stop after 5 s when the charger restarted its
  input. Whether the timer cuts a charge is still open. [Record](devices/river/approvals/river29-watchdog-cutoff.md#outcome)
- **Louder speaker, riverX11** (2026-12-20): the kernel's safety gates passed. The sound check stopped at
  today's level with the phone lying screen down, so nothing louder has been played.
  [Record](devices/river/approvals/riverX11.md#outcome)
- **Rare hang while restarting into fastboot**: six times in about 245 restarts, on river29 too; the phone
  recovers by itself. The 16 restarts of riverX07's endurance run were clean, an endurance run of riverX12
  ended with one after 69 minutes. The cause is unknown. [Worklist](devices/river/worklist.md#shutdown-hang)
- **Screen rotation**: likely cause found, not proven. Phosh ignores the sensor while its lock screen
  is up, and the rotation lock is on.
- **Docs** (2026-12-19): status pages checked against the records; the next-session page is a
  short list again, and its older notes moved into their records. Releases now carry
  the name of their kernel; the published 0.1 preview keeps its name.
- **Bad-boot drill passed** (2026-12-20): with a broken default entry the phone stopped in lk2nd's fastboot by
  itself, and river29 started from RAM. [Record](devices/river/approvals/river-bad-boot-drill.md#outcome)
- **Test kernels built** (2026-12-18; X07 to X10 have run since, see above, X11 since 2026-12-20): [riverX08](devices/river/approvals/riverX08.md)
  looks for the cause of the dead proximity sensor; [riverX09](devices/river/approvals/riverX09.md)
  adds headphone plug detection; [riverX10](devices/river/approvals/riverX10.md) adds an
  optional stronger start for short vibrations; [riverX11](devices/river/approvals/riverX11.md)
  makes the speaker cap selectable, 8.5 dB by default. Each is river29 plus that one feature. The
  [riverX07](devices/river/approvals/riverX07.md) acceptance image was repacked: the first one
  lacked the sensor buses.
- **Root filesystem backup** over SSH, read-only, with a checked listing:
  `scripts/river-rootfs-backup.sh` ([guide](docs/guides/backups.md)). First real backup taken and checked 2026-12-19.
- **Charging step 3** is prepared and locked
  ([record](devices/river/approvals/river29-charge-reset.md)). **Charging step 4** has a kit
  ([record](devices/river/approvals/river29-charge-stops.md)) and **step 5** a
  [design](docs/research/river-charger-steps-4-5-design.md) and a driver-side
  [hardware dead-man](docs/research/river-charger-hardware-deadman.md). None has run on the phone.
- **Upgrade check**: `river-apply-fixes.sh --upgrade-check` reports the boot menu, the kernel
  hold and pending upgrades, and exits 3 when an upgrade is not safe. First run on the phone
  2026-12-19: it says STOP, only because the kernel package is not held.
- The FM radio scripts restore the sound output that was selected before. Host-tested only.
- **Desk preparation, not run on the phone** (2026-12-18): the low-battery guard
  `river-lowbatt` (script, systemd units, host tests); guides for the [fastboot top-up](docs/guides/river-fastboot-topup.md)
  and the [camera app](docs/guides/river-camera-app.md); and a host replay of the two
  riverX07 gauge fixes.
- **Sitting 6 at the desk** (2026-12-18, river29): a USB keyboard and
  mouse work through the hub, the volume keys work in Phosh, the microSD
  card can be removed and reinserted while running, and a Bluetooth
  keyboard (with its touchpad) is paired and kept. Ethernet through the
  hub works (4 MB in 0.42 s); a "Hub Ethernet" profile is kept.
  [Record](devices/river/approvals/river29-desk2.md)
- **USB OTG** works through a bus-powered USB-C hub (2026-12-18): host
  mode, 5 V out and a flash drive read on both plug sides, no
  over-current. Power delivery through the hub is untested. [OTG record](devices/river/approvals/river29-otg-host.md)
- **Hands-on checks on river29** (2026-12-18): Bluetooth audio to paired
  headphones works; the earpiece is clear at the ear; all three
  microphones record speech. The two-press Power wake was not reproduced
  (3 of 3 rounds). [Log](devices/river/logs/2026-12-18-unplugged-and-handson.txt)
- **Proximity does not respond** to a cover or a hand (2026-12-18), so its
  near level cannot be set yet. The accelerometer follows turns, but
  Phosh did not rotate the screen. The compass test was inconclusive near
  the lab's iron and magnets.
- **Gauge resume fix** (touch-gauge test image, RAM boot only): in a second
  unplugged run nine timed sleeps woke on time, the kernel booked about
  51 mA asleep (about 84 mA in the first run, difference unexplained), and
  the counter stayed within 2-6 % of a 1 s current log. Touch works after
  a suspend on the same image.
- **Watchdog short-bark** on a charger-disabled test image from RAM: the
  bark came 16.4 s after arming with USB present and every register was
  restored. [Record](devices/river/approvals/river29-watchdog-short.md)
- **Standing authorization** for routine River development (2026-12-15).
  [Approvals](devices/river/approvals/README.md)
- **Charger watchdog**: observer runs v1 to v3 saw no bark; the v4 retry
  counted one bark interrupt 129.372 s after a cable reconnect, with charge
  enable clear. Hardware bite and cutoff are not verified.
- **Supervised charging pulses**: two short pulses ran from a RAM-booted
  test build with Alexander at the phone. The manual stop and the timeout
  stop both cleared charge enable, and the saved registers were restored.
  A trace calibration followed. The daily kernel does not charge.
- **Touch recovery**: the `river-touch-recover` service rebinds the
  touchscreen when it stays unbound after a restart.
  [Installed fixes](devices/river/fixes/README.md)
- **Touch-gauge test kernel** (RAM boots only): touch as a panel follower
  and gauge current tracking; the gauge counter moves. RTC suspend checks
  on USB power passed. Cameras streamed and the sensors enumerated.
- **TF card**: erased with Alexander's authorization and repartitioned
  with a Debian test root that booted natively and returned to river29.
- **Battery guard** fixed: USB detection uses the USB reading alone, and
  on battery the guard powers off when its readings stop or the battery
  runs hot.
- **Scope**: Plasma Mobile evaluation dropped (Phosh stays) and Mobian
  paused. The fingerprint reader is added as the last milestone, desk
  research only. [Feature roadmap](docs/feature-roadmap.md)
- **Docs**: stale notes on the earpiece profile, proximity in
  iio-sensor-proxy and river29's touch driver corrected.
  [Device timeline](devices/river/device.md#timeline)

## Phone Lab 0.1 source preview

River's first Nura v26.12 boot brought up the display but had no working
touchscreen. The lab now boots river29 by default, with the original
Nura kernel available as a fallback. The separate X06 RAM-boot test
adds the FM receiver and suspend fixes described below.
[First boot and device timeline](devices/river/device.md#timeline)

### From the first boot to river29

| Area | What changed |
| --- | --- |
| Control and recovery | Added key-based USB SSH, fixed the HX83112A touchscreen, and established backups and a RAM-boot workflow for testing new kernels. [Installed fixes](devices/river/fixes/README.md), [RAM boot guide](docs/guides/custom-kernel.md) |
| Networking and modem | Restored Wi-Fi and modem configuration. Verified LTE data with an active data plan, two-way SMS, and call establishment. [Network results](devices/river/device.md#network-telcel-measured-2026-12-09-indoors-weak-reception-spot) |
| Audio | Brought up headphones, all three internal microphones, the loudspeaker and earpiece with capped gain and selectable profiles. Headphones remain the default. [Audio status](devices/river/device.md#what-works) |
| Cameras and sensors | Verified streams from all three cameras with libcamera. Brought up the accelerometer, gyro, compass, light and proximity chip, and five board thermistors. [Camera log](devices/river/logs/2026-12-12-river26-cameras-night.txt), [river29 log](devices/river/logs/2026-12-12-river29.txt) |
| Power and controls | Added battery voltage, current and temperature readings, working torch control, and vibration. The battery percentage still freezes at boot. [Device status](devices/river/device.md#what-works) |

### FM and suspend experiments through X06

- **X03** verified receive-only V4L2 tuning and seeking, recovery from lost
  and delayed replies, concurrent access, injected RDS, and audible
  97.7 MHz loudspeaker playback. [X03 desk log](devices/river/logs/2026-12-13-riverX03-desk.txt)
- **X04** fixed the Madera interrupt warning in the tested idle sleep
  cycles. Active FM refused suspend, and 97.7 MHz played after wake.
  [X04 suspend log](devices/river/logs/2026-12-13-riverX04-suspend.txt)
- **X05** bounded the shutdown acknowledgment wait. A blocked reader
  disconnected on unbind, and a fresh handle tuned after rebind.
  [X05 disconnect log](devices/river/logs/2026-12-13-riverX05-unbind.txt)
- **X06** corrected River's packed RDS word layout. The two-station test
  matched firmware payloads on 97.7 and 107.3 MHz. FM recovered from a
  full WCNSS restart after Wi-Fi was brought down first. Both final checks
  passed V4L2 compliance 48/48. [RDS log](devices/river/logs/2026-12-13-riverX06-rds.txt),
  [restart log](devices/river/logs/2026-12-13-riverX06-wcnss.txt)

- **December 14 client check** confirmed programme-service and RadioText
  updates. The queue-draining fix passed a local regression test and
  still needs a hardware retest. [Client log](devices/river/logs/2026-12-14-riverX06-rds-text.txt)

### What still needs work

- **Daily use** — charging under Linux, call audio, headset mic and jack
  detection, GPS validation, camera app integration, and Phosh rotation.
  Bluetooth controller detection alone does not establish pairing.
- **FM** — X06 has only been tested from RAM. Raw RDS integrity and
  correction bits remain unverified, so the driver keeps the conservative
  error flags. WCNSS recovery with active Wi-Fi and support on other
  radio models remain open.
- **Release scope** — this is a source preview. The optional River audio
  patch needs the local sound stack described in the patch guide.
  [Build prerequisites and preview limits](docs/release-preview.md)
