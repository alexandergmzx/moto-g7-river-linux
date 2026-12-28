# River: what to correct, charging and daily use (2026-12-28)

Research and a plan only. Nothing was changed on the phone, and nothing here is an approval. For Alexander, and for the desktop session that writes and installs the code.

How sure each statement is: **(River)** read on the phone or in its log tonight, **(code)** read in this repository, **(source)** read at the link, **(search)** only from a search summary, page not read,
**(conclusion)** worked out from these, not tested.

## Overview

| | Problem | Cause | Next step | Who |
| --- | --- | --- | --- | --- |
| 1 | Interface sluggish | Newer apps are drawn by the processor; failed screen updates are a second suspect | `gl` for two or three daily apps | laptop, own yes |
| 2 | Keyboard covers the terminal | Not every time: in the test both terminals made room | find out when it happens; a shorter keyboard as a comfort | laptop, own yes |
| 3 | False charging faults | A quick swap looks like a chip fault; old starting temperature | port-swap fix into the 92 % kit | desktop |
| 4 | Fault after 3 h or 900 mAh | Limit too small for a charge from about 23 % | 92 % kit; new limits for `limit 75` | desktop, own yes |
| 5 | Off without a warning | The guard is faster than the system's warning | notice from the guard | desktop |
| 6 | No wall charging | Refused on purpose | the look, already approved | laptop |
| 7 | Graphics chip hangs, Phosh crashed | SuperTuxKart hangs the chip; phoc then crashed on a thumbnail of an app whose picture was lost in the hang (part 7) | the missing check in phoc; one ring in place of four | desktop |
| 8 | Percentage too high after long use | The gauge divides by 3047 mAh, the battery holds less | measure, then a smaller capacity in the driver | desktop |

## 1. Sluggish interface

**Seen**
- `/etc/profile.d/adreno-a506-quirks.sh` sets `GSK_RENDERER=cairo`; Phosh's session has it too (River). GTK 4 apps are then drawn by the processor.
- Its comment says why: to prepare for the removal of the old GL renderer (River). Not because `gl` failed on this phone.
- The [video players](../guides/phone-apps.md) were measured with both: Clapper at 720p about 24 against 30 frames per second, 276 % against 106 % of one core. Only these two use `gl` today (code, River).
- `connector DSI-1: Atomic commit failed: Resource busy`, 2,706 times from phoc in one start of the phone (River). Most fell in the hours with SuperTuxKart, but 159 in one hour long before it.
  Each one is a screen update that was refused; whether it is visible is not known.
  Two other devices with Qualcomm's display driver report the same line: a [handheld](https://github.com/korri-os/korri/issues/314), also in normal use without a freeze (source), and a [Xiaomi Mi 5s Plus](https://github.com/LuNanzhi/xiaomi-natrium-arch) (search).
  The likely reason: the display driver is still busy with the last picture when the next one comes (search). No fix found.
- Not the cause while the phone was idle: 2.4 GB memory free, swap unused, about 33 °C, no throttling, processor and graphics chip allowed their full speed (River). Not looked at under load.

**Measured on 2026-12-28 (River):** the same fast scrolling text in Console, 6 s each, in turn `cairo`, `gl`, `cairo`, `gl`. Both rounds agree.

| | `cairo`, as now | `gl` |
| --- | --- | --- |
| Pictures drawn per second | 30.0 and 30.0 | 49.6 and 49.4 |
| Console, processor time of one core | 72 % and 72 % | 49 % and 50 % |
| phoc, the same | 26 % and 26 % | 12 % and 12 % |
| Refused screen updates | 0 and 0 | 4 and 5 |
| Graphics hangs | 0 | 0 |

So `cairo` is a main cause in this app. Other apps are further down, and two runs of about 10 s with `gl` without a hang say little about a day.

**Firefox is a different case (River, 2026-12-28).** Firefox ESR 153.8, an empty test profile, a page of 250 cards with shadows and moving pictures, scrolled by a script for 6 s, in turn:

| | Its own choice | `gfx.webrender.all` on |
| --- | --- | --- |
| Draws with | WebRender | WebRender |
| Pictures per second | 16.2 and 17.5 | 16.6 and 15.9 |
| Firefox, processor time of one core | 203 % and 199 % | 192 % and 196 % |
| Longest gap | 228 and 233 ms | 275 and 232 ms |
| Refused screen updates | 7 and 1 | 2 and 5 |
| Graphics hangs | 0 | 0 |

- Firefox reports "WebRender" and not "WebRender (Software)", so it already draws with the graphics chip. Forcing it changes nothing, and `GSK_RENDERER` is not used by Firefox for pages.
- It is slow all the same, with two cores busy. Where that time goes is **not measured**: page scripts, layout, or preparing the pictures. The page was made to be heavy; it is not YouTube.
- Alexander: videos on YouTube run well in Firefox, YouTube's own pages are very sluggish. That fits: the video is a small part, the page is not (conclusion).

**YouTube in Firefox: the page is the cost, and River gets the heavy one (River, 2026-12-28).** Empty test profile, no account, search results for one word, scrolled by a script for 6 s. Firefox was first left alone until it was quiet (about 70 s; the first start of a new profile keeps it busy).

| | `www.youtube.com` (what River gets) | `m.youtube.com` (mobile page) |
| --- | --- | --- |
| Loading | 7 and 7 s | 2 and 3 s |
| Elements on the page | 3501 and 3356 | 1808 and 1822 |
| Pictures per second | 13.6 and 14.6 | 20.2 and 19.6 |
| 95 % of the gaps within | 275 and 219 ms | 85 and 78 ms |
| Longest gap | 541 and 557 ms | 122 and 84 ms |
| Firefox, processor time of one core | 250 % and 255 % | 108 % and 92 % |

- Order: www, mobile, www, mobile. In all: 6 refused screen updates, no graphics hang. A short read-only look ran on River during the second round; both rounds agree all the same.
- Firefox's profiler on the www page: the page's own process takes 51 % of the time (scripts 49 % of that, layout 14 %, drawing 12 %, memory cleaning 11 %), the drawing thread 17 %, the main process 15 %.
- The ad blocker is not the cause. In a brand-new profile it took 22 % while it prepared its lists; once quiet, 2 %, and scrolling was no faster (10.6 before, 10.3 pictures per second after).
- River's Firefox calls itself "X11; Linux x86_64; Mobile", and YouTube answers with the desktop page. The mobile page came only with the name of Firefox for Android, set by `general.useragent.override` in the test profile.
- **Correction:** the Android name for youtube.com only, not for every site. How to limit it to one site (an add-on, or Firefox's own list of site exceptions) is **not tested**. **But the video did not play there:** one try, muted, started by a script: 0 pictures in 16 s. The same video on the desktop page: 854x480, 30.6 pictures per second, 1.0 dropped, Firefox 154 % of a core. Whether a real tap or a sign-in helps is not known, so this is **not ready to be set**. Sign-in and Alexander's own profile: not tested.

**VacuumTube: YouTube's TV pages as an app (River, 2026-12-28).** Alexander ordered it from apk. Version 2.1.1, Alpine edge/testing, with Electron 43.9.1.

- **How it is installed:** a plain `apk add` from edge would have upgraded 139 packages and removed 3, with Python 3.14 going to 3.15 (dry run). So the same Alpine packages (183, 677 MB) are in their own folder, `~/.local/share/vacuumtube/root`, started through `bwrap`. River's own package list is unchanged (same checksum before and after). It does not get updates by itself.
- **Moving through a row of videos:** 47 and 48 pictures per second without the graphics chip, app 116 to 128 % of a core. As the app comes: 56 and 58, app 87 and 89 %, but not on the same rows, so only roughly comparable. All as a guest, by key presses, not by touch.
- **Fault, at every start with the graphics chip:** about 7 s after the start the picture stands still for about 26 s. The app's graphics process uses a full core until Chromium stops it and starts a new one. No `gpu lockup` in the kernel log. Seen in all runs with the chip. Not avoided by any of 11 other sets of options tried (raster, compositing, WebGL, canvas, video, ANGLE, shader cache). With `--disable-gpu` it does not happen; the icon starts it that way (this last form was not started again afterwards; the tests passed the option by hand). The cause is not known; Mesa in that folder is 26.3.3, River's own is 26.3.1.
- **Videos do not play as a guest:** four tries, three different videos. YouTube's player reports an unknown error; the video server answers, no picture is decoded, and the app says it can play H.264, VP9 and AV1. Not caused by the missing sound connection (tried with it, muted). Whether it works **signed in** is not tested, and neither is a video with the graphics chip on.

**Other apps, `cairo` against `gl` (River, 2026-12-28)**

| | `cairo`, two runs | `gl`, two runs |
| --- | --- | --- |
| Sound Level, processor time of one core | 34 % and 32 % | 32 % and 32 % |
| Software, first picture | 1.5 and 1.5 s | 1.6 and 1.6 s |
| Software, processor time in the first 10.5 s | 13.6 and 13.7 s | 16.3 and 13.7 s |
| Software, search: pictures per second / processor time | 54.4 / 9.2 s and 54.3 / 8.5 s | 53.2 / 9.7 s and 52.9 / 9.4 s |

- **No gain from `gl` in either app.** No graphics hang, one refused screen update in nine runs.
- Software is slow for another reason: more than one core is busy for its first 10 s and it stands still for 1.5 to 5.7 s at a time. The log shows it asking for package details again and again. What exactly takes the time was not measured. The very first start took 8.1 s to the first picture.
- Lingot (the tuner, 1.1.1) is a GTK 3 program: `GSK_RENDERER` does not touch it. Measured alone, two starts of 8 s each, in a quiet room, microphone on: 93 % and 92 % of a core, phoc 18 %, at most 18.5 pictures per second (counted once, over all its surfaces). Nearly all of it is its one main thread, which is close to its limit; listening and calculating take only a small part. So the drawing on the processor is what holds it back (conclusion).
  - Why (its source, `src/lingot-gui-spectrum.c`, GPL 2 or later): for every picture it draws the grid and the numbers again and strokes the filled curve a second time. The needle and the spectrum are both redrawn 30 times a second.
  - Tried with a test program and made-up data, spectrum alone over the full window, two rounds each. Processor, drawn the way Lingot does: 8.3 to 8.8 pictures per second, 92 to 96 % of a core. Processor, grid kept and curve drawn once: 22.4 and 23.7, 85 and 90 %. **Graphics chip (`GtkGLArea`, OpenGL 3.1): 30.0 and 30.0, the most the test asked for, 46 and 47 %**, no hang. The test is in Python, so a program in C should need less. The chip's curve has rougher edges and straight lines in place of curves.
  - **Built with Alexander's yes: "Lingot GPU"**, next to the normal Lingot, in `~/.local/share/lingot-gpu` on River (program, changed source with `build.sh`, README), icon `lingot-gpu.desktop`, settings of its own. Lingot 1.1.1, compiled on River in a closed folder with Alpine 3.25 packages (`buildroot`, 819 MB, only for building); River's own packages unchanged. The spectrum is a `GtkGLArea` with a shader, the dial is kept, labels are laid out only when their text changes. Without OpenGL it is written to draw the old way (not tried).
  - Measured in turn, two starts of 5 s each and one more to count pictures, quiet room: Lingot 87 and 89 % of a core, phoc 20 %, 19.5 pictures per second; Lingot GPU 31 and 29 %, phoc 7 %, 30.5. 6 refused screen updates over the six starts, no hang. The picture looks like the original.
  - **Not tested:** a played note (needle moving, the red and blue lines), the strobe disc, turning the phone, closing it by hand, a start from the icon, long use.
- **Scrolling a list by finger strokes from a script, two rounds each (River, 2026-12-28):**

  | | `cairo` | `gl` |
  | --- | --- | --- |
  | Settings, pictures per second | 11.7 and 12.7 | 12.0 and 23.7 |
  | Settings, processor time of one core | 92 % and 90 % | 75 % and 60 % |
  | Files in `/etc`, pictures per second | 17.2 and 17.1 | **11.6 and 11.9** |
  | Files, processor time of one core | 84 % and 85 % | 47 % and 46 % |

  No hang, up to 2 refused screen updates per run. Files gets slower with `gl` although the processor has time left, so there the graphics chip is the likely limit (conclusion). Contacts, Calendar and the phone's settings gave no valid result: the strokes did not scroll them.
- So `gl` is worth it where it was measured to be faster (Console), not for every app and **not as a setting for the whole system**.
- **Next, a cheap one:** `FD_MESA_DEBUG=sysmem`, which lets the chip draw without its small tile memory. It stopped hangs on the same chip in [a kiosk](https://c-net.org/projects/lenovo-thinksmart-view-as-a-linux-kiosk/) and on [a Fairphone 3](https://github.com/emerge-elixir/emerge/issues/82) (source); neither says what it costs. Not tried on River.
- Mesa and kernel changes for this chip: [a page of their own](river-graphics-2026-12-28.md).

**What others report**
- GTK's old `gl` was faster than its successor `ngl` on this chip: over 30 against about 10 frames per second ([GTK 6576](https://gitlab.gnome.org/GNOME/gtk/-/issues/6576), search).
- From GTK 4.18 on the old one is gone and `gl` means that successor ([GNOME forum](https://discourse.gnome.org/t/what-s-new-in-gtk-winter-2025-edition/26633), search). River has GTK 4.24.2, so the measurement above was made with the successor (conclusion): the old numbers no longer decide it.

**Correction, one step at a time**
1. Done: Console with `gl`, table above.
2. **Next:** two or three daily apps that redraw a lot (Console, Ptyxis; Software and Sound Level gain nothing), in the way Clapper has it (`/usr/local/share/dbus-1/services`). A day of use, then a look for `gpu lockup` in the log.
3. Separately: animations off (`org.gnome.desktop.interface enable-animations`, now `true`).
4. Count the refused screen updates during a minute of ordinary use, to see whether they match what is felt.

Not for the whole system at once: SuperTuxKart shows that this chip can hang, and more apps on it means more exposure.
**Limit:** the top bar, app overview and lock screen are Phosh itself, a GTK 3 program that this setting does not reach (conclusion). **Alexander, 2026-12-28:** the top bar and the overview are very quick, the rest is slow. That fits `cairo` as the main cause, because it slows only the GTK 4 apps. Measured in Console, see the table. Steps 3 and 4 only if step 2 is not enough.

## 2. Terminal and keyboard

**Seen (River):** keyboard Stevia 0.59, terminals Console 51 and Ptyxis 50.1, screen 1080x2270. `mobi.phosh.osk scaling` is `['auto-portrait', 'auto-landscape']`. Console's `font-scale` is 1.0.

**Source:** ["auto" keeps the keyboard's physical height the same](https://www.mankier.com/1/phosh-osk-stevia) at every resolution. The manual and the settings file on River name no other height setting. The third value, `bottom-dead-zone`, only adds empty space. An empty list is allowed (River), its effect is not described. The terminal layout can carry a row of shortcuts.

**Alexander, 2026-12-28:** the keyboard covers the terminal.

**Tested the same night, screen on and unlocked, upright, one try each (River):** both terminals made room, and the prompt stayed in sight, also in the pictures.

| Lines | Keyboard down | Keyboard up |
| --- | --- | --- |
| Console | 52 | 39 |
| Ptyxis | 54 | 41 |

So it is not a fault every time. It takes about a quarter of the lines. What was different when it covered the terminal is open: sideways, another program in the terminal, or River under load.
- With the screen off and locked neither terminal shrank (52 and 54 lines): there the keyboard cannot finish sliding up ("Animation did not finish in time").
- How it is meant (source): phoc shrinks a maximised window as soon as the keyboard [reserves its height](https://sources.debian.org/data/main/p/phoc/0.59.0-1/src/layer-shell.c). An [older version of the keyboard](https://sources.debian.org/data/main/p/phosh-osk-stub/0.46.0-1/src/pos-input-surface.c) does that only at the end of sliding up. 0.59 was not read.
- **When it happens again:** a screenshot, and `stty size` in the terminal with the keyboard up. About 39 lines: the terminal made room, and the program in it draws wrongly. About 52: it did not make room.

**Correction, one at a time, each undone with `gsettings reset`:**
1. `gsettings set mobi.phosh.osk scaling "['auto-landscape']"`: may make it shorter in portrait. Not tested.
2. `gsettings set org.gnome.Console font-scale 0.8`: more lines in the same space. The surest of the three.
3. While reading only: fold the keyboard with its button.

If the prompt is hidden: try the same in the other terminal. Only one of them wrong points to the app, both to Phosh or the keyboard.

## 3. False charging faults

**Quick swap of the port, "the chip does not charge, state 7".** [`round_on()`](../../devices/river/fixes/charge/river-charge.py) makes state 5 or 7 with the cable in a fault. After a swap within about a second the cable is in again when it looks (code).
- **Correction:** keep the count of `usb-plugin` from `/proc/interrupts` when a charge starts. State 5 or 7 with a changed count: an interruption, measured again. Same count, or not readable: a fault, as today.
- Tonight the count read 2 after one unplug and one plug-in (River), so it sees both.
- **PC test:** swap with a changed count, the same state with an unchanged count, an unreadable file, six swaps in 30 min (must still wait for a replug).
- **Phone test:** one quick swap during a charge. The desktop has a draft: compare first.

**"+6 °C" after an interrupted charge.** [`Count`](../../devices/river/fixes/charging-daily/river-charge-guard) keeps the first temperature until the controller's own stop, also over a restart (code).
Mended in the [92 % kit](../../devices/river/approvals/riverX18-92.md), not installed. Nothing new to write.
It can matter tonight: the stored starting temperature is 31.2 °C (River), so this fault would need 37.3 °C. Unlikely while charging at 27 °C.

## 4. The stop after 3 h or 900 mAh

`CHARGE_S` and `CHARGE_MAH` in the guard; reaching either is a fault, and charging stays off (code).

| From 23 % to 75 % | 23 mAh per point (measured cell) | 30 mAh per point (new cell) |
| --- | --- | --- |
| Needs | 1200 mAh, 4.1 h | 1560 mAh, 5.3 h |
| Reached after 3 h at 292 mA (876 mAh) | 61 % | 52 % |

So every charge from the point where the guard switches the phone off ends as a fault (conclusion).
- The 92 % kit allows 24 h and 3000 mAh, but only at `limit 92`; `limit 75` keeps 3 h and 900 mAh.
- **Proposal for `limit 75`:** 6 h and 1700 mAh, still a fault beyond. Voltage, current and temperature limits stay. This loosens a protection: **its own yes.**
- The controller's own limits, 12 h and 2700 mAh, stay behind it (code).

## 5. Low battery without a warning

**Tonight (River), estimated voltage at rest by the [guard](../../scripts/river-lowbatt.sh), limit 3.75 V:**

| Minutes before the switch-off | Estimate | Load | Result |
| --- | --- | --- | --- |
| 121 | 4.135 V | 0.25 A | ok |
| 91 | 3.957 V | 0.74 A | ok |
| 61 | 3.823 V | 0.79 A | ok |
| 31 | 3.744 V, then 3.754 V | 0.95 A, 0.86 A | second look above the limit: nothing |
| 0 | 3.655 V, then 3.649 V | 0.69 A, 0.65 A | off |

Started again without a cable, it switched off once more after two minutes, as designed.

**Why no warning:** UPower warns at 20 % (`PercentageLow=20.0`, River); 3.75 V is about 22 %. The guard always comes first. The percentage was also too high under load: about 43 % before the power-off, as the desktop session reports.
The system's notice comes from [GNOME's power service](https://raw.githubusercontent.com/GNOME/gnome-settings-daemon/master/plugins/power/gsd-power-manager.c) and [plays a sound](https://raw.githubusercontent.com/GNOME/gnome-settings-daemon/master/plugins/power/gsd-power-manager.c) (source); it runs on River.

Raising UPower's 20 % is not enough on its own, because it goes by the same wrong percentage (conclusion).

**Correction, in the guard:**
1. Below about 3.85 V estimated, without a cable: a notice, "Battery low, River switches off soon", without a sound. Again only after a charge.
2. Below that level a look every 5 min instead of 30. At 0.9 A half an hour is about 15 % of the battery.
3. "River switches off now", then 30 s, then off. A cable put in meanwhile cancels it.
4. The 3.75 V limit and the two looks stay.

The guard runs as root, the notice belongs to the user's session: `runuser` to that user, with the session's bus address, then `notify-send` (installed, River). A failed or slow notice must never delay the power-off, so it gets a time limit of its own. The service allows 18 s in all today (`TimeoutStartSec`), so step 3 needs more.

**PC test:** no session, a hanging `notify-send`, cable in during the 30 s, asleep. **Phone test:** the limit raised for the test, as in the [short trial](river-lowbatt-short-trial.md).

The guard must go on using the voltage, not the percentage: see part 8.

## 6. Wall charging

Builds on [the wall charger research](river-turbopower.md); limits and numbers are there.

**Why it is refused (code):** `pc()` wants a computer that is awake, `port()` refuses a detected wall charger. A port that only gives power, such as a sleeping PC, fails at the first.

**What the drivers do**

| | Mainline [`qcom_smbx.c`](https://raw.githubusercontent.com/torvalds/linux/master/drivers/power/supply/qcom_smbx.c) (source) | Motorola's [`smb5-lib.c`](https://raw.githubusercontent.com/LineageOS/android_kernel_motorola_sdm632/lineage-23.0/drivers/power/supply/qcom/smb5-lib.c), [`qpnp-smb5.c`](https://raw.githubusercontent.com/LineageOS/android_kernel_motorola_sdm632/lineage-23.0/drivers/power/supply/qcom/qpnp-smb5.c) (source) |
| --- | --- | --- |
| Type | registers `0x307` and `0x308` | the same detection |
| PC port | 500 mA | 100 mA until a computer has set the phone up, then what it allows |
| Wall charger | 1500 mA | 1500 or 1800 mA |
| Not clear ("float") | **treated as a wall charger, 1500 mA** | 100 mA first; the USB side then checks for a computer. None: by the Type-C offer, at least 1500 mA, or 500 mA if set so |
| Weak charger | automatic input limiting (AICL) on | AICL on; after repeated voltage drops it raises the threshold in 200 mV steps, then falls back to 100 mA |
| Quick Charge | off at the start | on, but steered by software |
| Unplugged | plug-in interrupt | plug-in interrupt, then the status bit is read; the weak-charger limits are set back |

**Work upstream**
- PMI632 is not in the mainline file that was read. SMB5 support is at [version 4, 20 August 2026](https://patchew.org/linux/20260820-submit-qcom-smbx-send-v1-v4-0-818dabb2771e@snyders.xyz/) (source, cover letter only): for PM7250B and PM8150B. It turns Quick Charge off "so firmware state cannot raise VBUS"
  and uses hardware AICL, repeated every 12 s. No sign of a merge, and no version 5 found.
- A [PMI632 charger and gauge driver for the Fairphone 3](https://github.com/msm8953-mainline/linux/pull/242) was proposed for River's kernel family and closed without a merge (source). Reviewers prefer the series above for the charger, and this one's gauge.
  Another user runs both on a Xiaomi Mi A3 with the same chip. Worth comparing with River's driver, for reading only: it was written largely with AI help.

**What follows for River (conclusion)**
- An unclear charger must not get 1.5 A. River stays at 500 mA from the port and 300 mA into the battery, and at first accepts only a clear wall charger (`0x1308` = `08`).
- At 500 mA AICL is not needed for a 3 A charger. For weak ones it is: at handover it is off on River (`0x1380` = `c8`, [register notes](river-charger-registers-2026-12-18.md)). So first this charger only.
- "Unplugged" does not need a computer: the controller already goes by `0x1310` bit 4.
- A powered port without a computer (sleeping PC) stays refused in the first version. It may give only 100 mA.
- **Without a PC these remain:** the driver's end 20 s after the last confirmation, the chip's own timer after about 137 s, the guard, and all battery and temperature limits. The PC's permission falls away; a look at the charger every 5 s replaces it.
- **The trap:** without the driver Quick Charge is on (`0x1362` = `0c`, up to 9 V allowed). So never unload the driver at a wall charger, and do not start River at one. A daily version must solve this first: every end that unloads the driver, a fault included, happens with the charger still in.

**Order**
1. [The look](../../devices/river/approvals/riverX18-wall-look.md): approved, not run. It wants more than 4.10 V, and River is near 3.8 V now, and its automatic charge ends at about 4.08 V. **So it cannot run right after tonight's charge**; how River gets above 4.10 V has to be settled first.
2. [300 mA for up to 30 min](../../devices/river/approvals/riverX18-wall300.md): a draft, its own yes.
3. The daily controller accepts this kind of charger: a change by the desktop, its own yes, after the trap is solved.

More than 300 mA is not part of this. For the desktop's later work on weak chargers, Motorola's numbers: five drops of the input within 3 s, then the input off for 20 ms, the threshold up by 200 mV, at most to about 4.8 V, then 100 mA. Its second protection, against current flowing back, is not switched on for this chip in the part that was read.

Forbidden as before: writing `0x1090` to `0x10a3`, `0x1651` bit 7, `0x4809`.

## 7. Graphics chip and the crash of Phosh

**The hangs**
- 17 times `gpu lockup rb 2` within half an hour; 15 times the log names SuperTuxKart as the cause (River). Alexander: the game ran well at times.
- The kernel recovered each time, and phoc built its drawing anew ("GPU reset (innocent)"). phoc 0.59's [recovery code](https://sources.debian.org/data/main/p/phoc/0.59.0-1/src/render.c) reconnects every screen (source).
- A similar hang is reported for the [Xiaomi Mi A1](https://gitlab.com/postmarketOS/pmaports/-/issues/2098) with the same chip (search). No fix found.

**The crash**
- phoc 0.59.0, SIGSEGV 26 s after the first hang, 1 s after the screen was set up anew ("Modesetting"), which fits the turning that the desktop session describes (River).
- The call trace goes from `libwayland-server` through `libffi` into phoc: **it crashed while handling a request from a program, not while drawing** (River, conclusion).
  So the hang may be part of the cause or a coincidence. phoc survived the 16 later hangs.
- A look-alike that is probably a different fault: [umbriel](https://github.com/noctalia-dev/umbriel/issues/1027) crashes after a graphics reset too, but while drawing (source).
- phoc's own notes say for 0.55 "(Hopefully) handle GPU resets better", and nothing on it since, up to 0.59 (source).

**Found at the desktop, 2026-12-28,** with the debug symbols of `phoc-0.59.0-r0` (same build ID as River's program):

| Address | Function | Place |
| --- | --- | --- |
| `0x5d574` | `wlr_render_pass_add_texture` | wlroots 0.20, `render/pass.c:23` |
| `0x48390` | `view_render_to_buffer_iterator` | phoc, `src/render.c:540` |
| `0x8a030` | `surface_for_each_surface` | wlroots, `types/wlr_compositor.c:1159` |
| `0x47040` | `phoc_renderer_render_view_to_buffer`, called by `thumbnail_frame_handle_copy` | `src/render.c:594`, `src/phosh-private.c:460` |

- **The request was a thumbnail of an open app, for the overview.** So it did crash while drawing, but on a request, not for the screen.
- phoc's two normal ways of drawing a surface leave it out if it has no texture (`if (!texture) return;`). The one for thumbnails does not check ([source](https://sources.debian.org/data/main/p/phoc/0.59.0-1/src/render.c)).
- After a hang phoc makes a new renderer and destroys the old one, and the textures with it. An app that has not drawn anew since then has none (conclusion). Its thumbnail is then the crash; turning the screen only made Phosh ask for one.
  That explains why 16 other hangs passed without a crash, and why it takes a hang first.
- **Shown in this dump:** the register that holds the texture was zero at the crash, so it was missing (measured).
- **Shown on the PC, 2026-12-28:** without the check phoc's own test program crashes with the same calls; with it the thumbnail stays empty and all 77 tests pass.
- **Tried on River, 2026-12-28,** with the check added, as a trial until the next restart: the screen turned by command 16 times, with Settings, with the keyboard, with Firefox and with both, and the overview opened after each. No black picture, no hang, the same phoc throughout.
  No graphics hang happened, so the crash itself was not provoked on River. The black screen with Firefox and the keyboard did not come back either; its cause stays open.
- The first start of the trial failed: Phosh's session was started while the old one was still ending. With a wait of a few seconds it worked.
**For now:** if the game freezes, close it, and do not turn the phone before that.

## 8. The percentage

**How it works on River** ([prototype notes](river-prototypes-2026-12-10.md)): a starting value from the voltage at rest, minus the counted charge, divided by 3047 mAh. That number is a default from the chip's memory, not a measured one ([gauge notes](river-gauge-scale.md)).

**Why it reads too high after long use (conclusion).** The best run gave 23 mAh per point instead of 30: about 2300 mAh. Then every point shown is really about 1.3.
Example: shown from 92 % down to 43 %, 49 points, would really be 64 points, so 28 % left. That is near the 22 % found later at rest. Tonight's starting percentage is not known, so this is a check of size, not a proof.
**Second measurement, the first whole charge (2026-12-28):** 582 mAh from 4.034 to 4.275 V at rest, 70 to 92 % by the table: **26.5 mAh per point** (25.5 to 27.7 for 5 mV of error at each end), about 2650 mAh for a whole battery.
It lies between the 23 of the discharge and the 30 of a new battery, so it does not settle which of the two is off. The rest was only half an hour long; the voltage may still have been falling, which would make the number larger.
**Why it jumped to 8 % after the start:** probably a starting value taken minutes after a heavy load, with the voltage still low. At rest later: about 22 %.

**What Qualcomm does** (source, [`qpnp-qg.c`](https://raw.githubusercontent.com/LineageOS/android_kernel_motorola_sdm632/lineage-23.0/drivers/power/supply/qcom/qpnp-qg.c), [`qg-soc.c`](https://raw.githubusercontent.com/LineageOS/android_kernel_motorola_sdm632/lineage-23.0/drivers/power/supply/qcom/qg-soc.c))
- The kernel hands voltage, current and the measured resistance to a program outside the kernel, and gets the percentage back. The correction under load is in that program, which is closed. **It cannot be copied from the kernel source.**
- What the kernel does itself can be copied as an idea: it moves the shown value one step at a time, at least 20 s apart (4 s in the cold); without a cable it never goes up; it shows 0 at once when the chip reports the battery empty; and it learns the true capacity over whole charges.

**Correction, in this order**
1. Measure the capacity: one discharge between two rests of 2 h, or the count of the first whole charge to 92 %. The gauge notes leave open whether the cell or the gauge is off; for the percentage, both need the same smaller number.
2. That number as a setting of River's gauge driver, instead of 3047 mAh. The chip's memory stays unwritten.
3. After a start, no new starting value from a battery that was just under load: take it over only after some time at a low current.
4. Without a cable never upwards, and one step at a time.

**PC test:** play back the recorded runs; the percentage must meet the voltage at rest at both ends within 5 points. **Phone test:** one evening of use, then 2 h of rest.
Until then the voltage is the truth: 3.75 V at rest is about 22 %.

## Order of work

1. On this laptop, small and undone at once, each with its own yes: part 2, then part 1 step 2.
2. At the desktop: the port-swap fix into the 92 % kit, then the kit's phone tests; the limits for `limit 75`; the notice of the guard. After that the percentage (part 8) and the crash addresses (part 7).
3. The wall charger: settle the 4.10 V question, then the look from this laptop, because the charger is here.

## Needs Alexander's yes

- [ ] Keyboard and terminal settings (part 2)
- [x] `gl` for Console and Ptyxis: Alexander's yes, done on River 2026-12-28. One file each in `~/.local/share/dbus-1/services` (`org.gnome.Console.service`, `org.gnome.Ptyxis.service`), user folder only. Each opened once with the chip, no hang. Only a start from the icon is covered, not `kgx` or `ptyxis` typed in a shell; programs started inside these terminals inherit `gl`. After a day of use: look for `gpu lockup` in the log. Undo: delete the two files, restart.
- [ ] Animations off (part 1)
- [ ] YouTube's mobile page in Firefox, for youtube.com only, once videos play there (part 1)
- [ ] 6 h and 1700 mAh at `limit 75` (part 4)
- [ ] Wording and level of the low-battery notice (part 5)
- [ ] The 92 % kit on the phone; a wall charge; the daily controller at a wall charger

## Open

- When the terminal does not make room for the keyboard.
- Why screen updates are refused as "busy".
- The true capacity of the battery.

**Pages that could not be read:** the issue pages of GTK, Mesa, UPower and postmarketOS, and the code of the SMB5 series (only its cover letter).
