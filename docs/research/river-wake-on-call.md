# Waking River for a call or an SMS

Research only. Nothing here was run on the phone. For local use: Nura, msm8953-mainline and phoc do not take this kind of work.
**Shown** = read in a source or a saved log. **Inferred** = follows from it. **Unknown** = must be measured.
Kernel lines are from `build/riverX20/linux`. ModemManager lines are from commit `2c0ecd7`.

**In short:** a sleeping River most likely misses calls today. A phone with the same chip was made to wake, with a small kernel change. River needs that change, and first a check that ModemManager keeps the modem during sleep.

## What happens today

- **Shown:** the modem reports calls and SMS through one shared interrupt, SPI 25 (`arch/arm64/boot/dts/qcom/msm8953.dtsi:2243-2251`). It is requested without any wake flag (`drivers/rpmsg/qcom_smd.c:1421-1423`).
- **Shown:** the kernel switches such interrupts off in sleep (`kernel/irq/pm.c:96-106`). There is no code that wakes the phone in `net/qrtr` either. Settings alone cannot fix this.
- **Inferred:** a call or SMS does not wake River. It was never tested; the [worklist](../../devices/river/worklist.md) has it open.
- **Shown:** ModemManager is set to its quick sleep mode (`--test-quick-suspend-resume`, in the backups of 2026-12-19 and 2026-12-30). This mode silences signal and registration reports, and keeps calls and SMS on (`src/main.c:80-101`, `src/mm-broadband-modem.c:13213-13250`).
- **Shown, and it does not fit:** on 2026-12-18 the modem vanished from the Calls app at 5 of 5 resumes, and came back about 21 s later (`build/handson/results/powerkey-*/user.txt`). The setting was already on the disk by then. There was no SIM in the phone.
- **Unknown:** why it vanished, and whether it also happens with a SIM. If it does, no kernel change can help: nobody listens for the call.
- **Shown:** after every resume Phosh lights the screen. Calls then rings by sound and vibration once ModemManager reports the call.

## How others do it

- **Fairphone 3, same chip, same kind of modem link:** a call and an SMS woke it from the same sleep state ([PR 153](https://github.com/msm8953-mainline/linux/pull/153)). The patch keeps the modem interrupt on in sleep, and wakes only for the call and SMS ports. Without that filter it woke every few seconds. One tester, 2024, not merged, no battery figures. His port numbers (39, 52) must not be copied.
- **A cleaner patch from October 2026** ([RFC](https://patchwork.kernel.org/project/netdevbpf/patch/20261027-qrtr-wakeup-v1-1-42b0a5816ff9@gmail.com/)): wake only for data packets to a normal program, off by default. Tested on a Moto G 5G Plus with calls and SMS. It applies to River's source with line offsets only.
- **OnePlus phones use the same method:** [OnePlus 6](https://github.com/masterxq/linux/pull/8) (one call), [OnePlus 15](https://github.com/denialwm/linux-perpetua/pull/250) (2 calls and 2 SMS, after retries), and a [udev rule](https://github.com/denialwm/phonewave/pull/93) that switches it on.
- All of these except the Fairphone use a newer modem link (GLINK), whose interrupt already stays on. River's older link (SMD) needs one extra flag.
- **PinePhone is no model:** its modem has a separate ring wire. River has none.

## The way for River

Every step waits until the owner says the phone is free. No step writes the boot chain, lk2nd or firmware.
Before each sleep test: WhatsApp always on is off, `river-charging off`, and `systemd-inhibit --list` shows no blocker. Suspend with `systemctl suspend` and an RTC alarm behind it. `rtcwake -m freeze` does not tell ModemManager. Afterwards `river-charging on`.

1. **Check ModemManager. No hands, no SIM, no new kernel.** Read `systemctl cat ModemManager` and the running command line. Do one timed sleep.
   Test: the modem number in `mmcli -L` stays the same. The journal shows `setting terse state ... all done`, `ready to sleep`, then `resume synchronization ... all done`. If the modem vanishes, the journal must say why; fix that first.
   Back: nothing was changed.
2. **Build a test kernel on the PC.** Base: commit `dfd7223a42f1` plus `build/riverX18/riverX18.patch`, with riverX18's settings and the next free riverX name. Changes:
   - `IRQF_NO_SUSPEND` in `qcom_smd.c`, for the modem link only (`qcom,smd-edge = 0`), not for Wi-Fi, sound and power.
   - The RFC patch in `net/qrtr`, off by default.
   - A module parameter with three rules: only log, wake for any program, wake only for voice (service 9) and SMS (service 5). Find the ports from the modem's own announcements and forget them when it restarts.
   - One log line per packet: service and port, never the content.

   Test: it builds, and all qrtr modules come from the same build. Back: delete the build.
3. **Start it from RAM**, as with [riverX16](../../devices/river/approvals/riverX16.md), with the modules in memory. Waking stays off.
   Test: modem, Wi-Fi, sound and touch as before; a 10 minute sleep ends only at the alarm. End the 25 minute restart timer before longer tests.
   Back: a restart starts riverX18.
4. **Prove the wake indoors, if a trigger exists.** Look for a modem request that works without a SIM and is answered late. First try it awake.
   Test: with waking on, the phone resumes before the alarm; with waking off, it sleeps to the alarm. Three rounds each. No trigger found: skip this step.
   Back: write `disabled` to the device's `power/wakeup`.
5. **Close the gaps in our own scripts, on the PC.** `scripts/river-lowbatt.sh:311-317` can suspend again after its own alarm, and reads only strong sleep blockers. The Calls app probably sets a weak one. Let the script also refuse when a weak blocker or a call exists. Check `river-usb-awake.sh` for the same gap. Agree this with whoever works on charging.
   Test: a PC test with a call at the moment of the alarm. Back: the old script.
6. **One outdoor run with the SIM**, prepared and rehearsed. Needed: laptop, cable, second phone. Order: SIM in with the phone off, start the test kernel, enter the PIN, wait for `registered`, unplug.
   - One quiet sleep of 10 minutes in "only log". It shows how often each rule would have woken the phone. Choose the rule from that.
   - Three calls and three SMS: soon after sleep began, after about 3 minutes, after 10 minutes.
   - Answer one call and check sound both ways. Leave one call unanswered.

   Test: the wake comes from the modem, not from the alarm or a key. It rings while the caller still waits. The SMS is in Chatty. After the unanswered call the phone sleeps again. Read all this from the journal later. Back: a restart starts riverX18.
7. **Long sleeps, unattended.** Use an evening when the cable is out anyway. Start at 3.85 V rest voltage or more. Keep the low-battery guard running; do not put it on hold.
   Test: at least one sleep of 60 to 90 minutes, then the modem still answers. Compare the current with waking on and off, same kernel, same evening. Without a SIM this does not show the real number of false wakes.
   Back: a restart starts riverX18.
8. **Install only after that**, with a fresh backup and the usual approval. The udev rule must act on `bind` of the driver `qcom_smd_qrtr`, for the `IPCRTR` device below `4080000.remoteproc`. The number in `remoteprocN` can change.
   Test: `power/wakeup` reads `enabled` after a start. The boot menu still names the right kernel. Charging still works: the charging services know only riverX18 and riverX15.
   Back: delete the rule, which switches waking off; start riverX18.

## WhatsApp: the same wish, another way

Wanted by Alexander, 2026-12-31: a WhatsApp call and a WhatsApp message wake a sleeping River too. They come over Wi-Fi, so the modem change above does not help them.

- **Today** River does not sleep while "WhatsApp always on" is on. That is why calls ring, and it costs about 54 mA with the screen dark, against 30 to 51 mA asleep on older kernels.
- **Shown:** the Wi-Fi driver can wake the phone. It offers "wake on any packet" (`drivers/net/wireless/ath/wcn36xx/main.c:179-182`) and its receive interrupt may wake the system (`dxe.c:569`). Nothing on River switches it on. Never tried here.
- **Unknown, and decisive:** in sleep Firefox stands still and sends no signs of life. If WhatsApp's server then closes the connection, nothing arrives that could wake River. A short wake every few minutes could keep it open.
- **Unknown:** how many other packets would wake it (the server's own signs of life, other traffic on the Wi-Fi). Too many, and sleeping saves nothing.

**Tried on 2026-12-31**, with the cable in and no WhatsApp yet:

- **It wakes.** With "wake on any packet" River slept with Wi-Fi connected and a packet ended the sleep, each time within about 2 s, because something always came.
- NetworkManager takes Wi-Fi down and up again after every sleep that it is told about: about 4 s, and it would cut WhatsApp's connection. When the kernel is asked directly (`echo freeze > /sys/power/state`), Wi-Fi simply stays connected. The programs that are normally told then are not: charging has to be paused by hand.
- The low-battery guard takes a wake by an alarm clock for its own and suspends River again after 2 s. A block inhibitor for sleep prevents it.
- GNOME's location service asked an internet server for the position 61 times around one sleep. It is locked now, at Alexander's request.
- **Far too many wakes:** 18 in a minute. One device on the Wi-Fi asks everybody for an address every 2 s, and now and then the router looks for devices.
- The driver tells the Wi-Fi chip to filter nothing during sleep (`smd.c`, `configured_mcst_bcst_filter_setting = 0`). A module for riverX18 with a parameter for it is built, not loaded yet. The chip answers questions for River's own address by itself, so it should stay reachable.

Steps, all without hands, with test messages and test calls only at the end:

1. River awake, screen dark, WhatsApp open: count the packets of that connection for an hour, sizes and times only, never the content. That shows how often the server speaks by itself.
2. Switch on "wake on any packet" (`iw phy phy0 wowlan enable any`), sleep, send one ping from the PC. *Pass:* River wakes within 2 s and Wi-Fi still works. Without the setting it sleeps on. Back: `iw phy phy0 wowlan disable`.
3. Sleep for 5, 15 and 60 minutes with WhatsApp open. *Pass:* the same connection is still there after each.
4. One message, then one call from a second phone to the sleeping River. *Pass:* the call lights the screen and rings while the caller still waits; the message arrives with its notice, and River sleeps again within a minute.
5. Compare the current of a long sleep like that with "always on" as it is. Only if it is clearly lower is it worth installing.

### First try with a message and a call, 2026-12-31

River on riverX18, no cable, WhatsApp open, with a changed Wi-Fi driver loaded for this start only and [river-doze](../../devices/river/fixes/doze/river-doze) running as a trial, not installed.

- **75 seconds alone:** asleep 18 s in 7 sleeps, WhatsApp's connection kept.
- **A message:** sent while River was dozing (asleep 23 s in 4 sleeps). It sounded and vibrated, the screen stayed dark, as it is meant for messages.
- **A call:** asleep 13 s in 4 sleeps, then the screen lit and it rang. Answer then failed for another reason, [since mended](../../devices/river/approvals/river-apps.md#answer-did-nothing-while-the-lock-screen-was-up-2026-12-31).
- **The filter works:** later the same day, with the driver told to drop messages to everybody and to groups during sleep, River slept 52 s in one piece, where it had woken 18 times a minute. WhatsApp's two connections stayed the same. The one wake was the alarm clock.
- **WhatsApp's rhythm,** counted for an hour with the screen dark, sizes and times only: 212 short exchanges, nearly all begun by River's page itself, every 20 to 30 s. The server begins one about every 5 minutes, usually 24 bytes.
- **Five minutes undisturbed, three times,** WhatsApp's connection the same each time:

| Version of river-doze | Asleep | Wakes |
| --- | --- | --- |
| first | 48 % | 22 |
| asks less after a false wake | 54 % | 22 |
| waits long only for more than 200 bytes | **80 %** | 28 |

- **Longer, undisturbed,** with the last version: 15 minutes, 77 % asleep, 92 wakes; **one hour, 82 % asleep, 357 wakes, WhatsApp's connection the same.** So the connection survives, which was the open question.
- **Three and a half hours** on battery, ended by the Power key on 2027-01-01: asleep 2972, 2962 and 2978 s in the three full hours, which is 82 to 83 %, with 355, 342 and 334 wakes. The key woke River and lit the screen at once. No message or call was sent in that time, and WhatsApp's connection was not compared.
- **What still wakes it:** other devices that call for printers and players. The router hands such calls to each device by itself, so the filter does not see them as calls to a group. They come in bursts.
- **Not shown:** that every message and call gets through (one of each was tried, with the first version), a whole night, and the gain in battery time, which is not measured.

## What is not known yet and how to measure it

| Question | How to measure | Hands |
| --- | --- | --- |
| Why the modem vanished at resume | Step 1, ModemManager's journal | no |
| The same with a SIM | `mmcli -L` before and after a sleep, step 6 | outdoors |
| Ports of voice and SMS, and whether they change | `qrtr-lookup` after two starts | no |
| Which interrupt line is the modem's (57 expected) | `/proc/interrupts`; all links have the same name | no |
| How often the modem sends during sleep | "Only log" rule, step 6 | outdoors |
| Whether the modem copes when its storage requests wait for hours | Modem state and `rmtfs` journal after a long sleep | cable out |
| Extra sleep current | Step 7; riverX18's own value was never measured | cable out |
| Whether River sleeps again after a wake nobody touched | Alarm wake, `river-usb-awake` stopped, read who asked for the next sleep | cable out |
| Time from the wake to the ring | Journal: resume line, `ringing-in`, start of sound | outdoors |

## Risks

- **Wake storm.** Each false wake also lights the screen. Add a limit: after a few modem wakes in 10 minutes, switch waking off until the next start and log it.
- **Modem crash in sleep.** Its crash interrupts do not wake the phone. Calls would then be lost in silence. Check the modem after every long sleep.
- **Small gap before sleep.** A call that arrives just before programs are frozen can still be missed (`kernel/power/process.c:135`). A last look at the call list, right before the suspend, makes the gap smaller but does not close it.
- **A strict filter has a price.** With only voice and SMS allowed, the modem's storage requests wait until the next wake.
- **Other programs.** With the wider rule, any local program that asks the modem for reports can keep waking the phone.
- **Mobile data drops at sleep.** NetworkManager disconnects it. This work is for calls and SMS, not for internet messages.
- **WhatsApp always on keeps River awake.** While it runs, this work brings little.
- **Thin evidence.** Only one phone with River's kind of modem link has done this, reported by one person.
