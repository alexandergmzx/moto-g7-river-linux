# Everyday apps on Phosh

Approval: approved by Alexander on 2026-12-24, with the plan below, the package list by name, and "You can install
anything you want on the phone".

Guide and state of each app: [phone-apps.md](../../../docs/guides/phone-apps.md).

## What changes on the phone

| What | Undo |
| --- | --- |
| The packages in [packages.list](../apps/packages.list), with the dependencies in [packages.expected](../apps/packages.expected): 35 packages installed, about 12.6 MB downloaded and 37.6 MB on disk (sizes calculated on the PC) | `scripts/river-packages.sh remove` |
| `hwdata-net` and `py3-cairo` (with `py3-cairo-pyc` if apk chooses it), for the adapted apps | `sudo apk del hwdata-net py3-cairo` |
| FM radio app: its folder in `~/.local/share/river-apps/radio`, the driver helper with `river-fm-driver.socket` (enabled), a menu entry; the file list is `/usr/local/share/river-apps/radio.sums` | `scripts/river-apps.sh remove radio` |
| Five adapted apps: `wifi`, `scout`, `level`, `sound`, `pedometer`, each in `~/.local/share/river-apps/`, with menu entries; user services of the pedometer; udev rules `62-river-accel-rate` and `63-river-accel-walk` (motion sensor at 416 Hz instead of 12.5) | `scripts/river-apps.sh remove APP` |
| Kernel package held at 7.1.3-r2 in `/etc/apk/world` | `sudo apk add linux-postmarketos-qcom-msm8953` (better kept) |
| Copy of riverX12's boot menu, `/boot/extlinux/extlinux.conf.riverX12` | delete the copy (better kept) |
| Phosh: Gnote, Ptyxis and Lingot in the app grid; tiles for screenshot and night light (stay awake was there already). Ptyxis: colours, font, scrollback, paste keys | copy [phone-settings.py](../apps/phone-settings.py) to the phone and run it as the user with `undo`; the old values are in `~/.local/state/river-apps/settings-before.json` |

## Stop conditions

`scripts/river-packages.sh` stops before the install if the phone is in use by another run, does not run riverX12,
or is below the battery rule for writes; if the newest root filesystem backup is more than 3 days old; if the
kernel is not held; or if apk would upgrade, remove or replace anything, or install a package that is not on the
expected list. After the install, the boot menu must be unchanged. If it is not: no restart, and step 6 of
[upgrading-river.md](../../../docs/guides/upgrading-river.md#upgrade-drill-15-minutes).

## Results

**2026-12-24: installed.** Backup `2026-12-24-rootfs` taken first, with a verified second copy.
35 new packages, exactly the calculated list; nothing upgraded or removed. The boot menu has the same sum as before
(`f97b9c8b…`), `/etc/apk/world` differs by the nine names and the kernel hold, no failed unit, no restart. Settings
applied. The apps have not been opened yet: that needs a lit screen and daylight.

Two stops on the way, both before any change: the script did not know apk's numbered "Downloading" lines, and it took
test copies of the charging kit in another folder for a real run. Both are fixed and in its tests.

### FM radio trial

**2026-12-24, on riverX12, over the cable, nobody at the phone. The app works; the sound is too weak, with the lab tool too: open.**
Two packages were added first (`hwdata-net`, `py3-cairo`); nothing was upgraded or removed.

| Check | Result |
| --- | --- |
| The app opens, the helper loads the driver, 97.7 MHz plays | yes; sound about 2 s after the sound unit starts |
| Stop | volume, sound profile, routing and microphone as before; the driver stays loaded until the app closes, as designed |
| App killed while playing | all as before in about 6 s, driver unloaded |
| Driver helper killed while playing | playing goes on; after the app closed, the sound settings were as before and the driver stayed loaded until the next start and close of the app cleared it |
| App and sound killed together | all as before in about 6 s |
| Wi-Fi while playing | -45 to -48 dBm at 5 GHz, no drop seen |
| Level at the PC's line-in | **-60 dBFS, only 1.6 dB above silence.** The riverX12 acceptance recording of the same station had -43 dBFS |

What is known about the level:

- The volume (60 %), the line-in gain and the tuner's signal (49 %, 52 % then) are practically the same as in that recording.
- The loss between the phone's digital signal and the line-in, roughly 30 dB, fits earlier tone measurements. So the
  signal is already weak inside the phone: about -34 dBFS.
- 107.3 and 91.3 MHz are as weak as 97.7, so it is not one quiet programme.
- **It is not the app.** The lab tool (`scripts/fm-radio listen 97.7 --profile river`), later the same day under the same
  conditions, was as weak: every sound band within about 1 dB of the app, in the phone and at the line-in.
- Likely, not proven: poor reception. The receiver had no RDS lock and no station name with either tool, and the driver keeps
  its soft mute on, which lowers the sound when reception is poor. The plugged-in cable is the antenna, so its position counts.
  Next: move the cable or plug in earphones, and measure again.

The trial script's own result line said FAIL. Its check after Stop wrongly expected the driver to be unloaded while the app was
still open. Its first run ended early because it looked for the start message in the wrong place.

### All installed apps opened, 2026-12-24

On riverX12, over the cable, taps by a temporary virtual touchscreen. Every app opened, fitted the screen and stayed open.
State of each: [phone-apps.md](../../../docs/guides/phone-apps.md). Main results:

- Camera: works with all three cameras ([table](../../../docs/guides/river-camera-app.md#first-run-2026-12-24)).
- Sound Recorder: a recording of the quiet room, about -62 dBFS, not silent. Deleted afterwards, like the test photos.
- Video: no app played with the default settings; [fixed later that day](#video-fix-2026-12-24) ([why](../../../docs/guides/phone-apps.md#video-playback)).
- Motion chip in a 120 s sleep: **not tested.** The kernel offers no way to read the chip's registers, so counting
  steps while asleep stays open. Walk mode does not depend on it.
- The USB network stalled for up to about 20 s during a 15 MB copy. The phone did not restart, and its log shows no fault.

### Five adapted apps, 2026-12-24

Installed on riverX12 with `scripts/river-apps.sh`: no packages, boot menu and `/etc/apk/world` unchanged, no failed unit, no
restart. All open and fit the screen.

| App | Checked on the phone |
| --- | --- |
| Wi-Fi analyzer | the five strongest access points read the same as in `iw`, to the decibel |
| Network Scout | a scan of the local network found 12 devices in under 25 s |
| Level | 18.1° shown, 18.2° calculated from the raw sensor; the bubble goes to the high side as measured earlier |
| Sound Level | quiet room about -81 dB, relative; microphone closed on lock, open again on unlock, closed at the end; about 44 % of one core |
| Pedometer | Start blocks sleep, closing the window does not end the walk, Stop frees sleep; about 5 % of one core while counting, 0 % idle |

The motion sensor's higher rate costs no measurable processor time. Open: a real walk, the level's zero point, calibrating the
sound meter, screen rotation with the new rate.

### Video fix, 2026-12-24

`scripts/river-apps.sh install video` on riverX12, after a rehearsal on the PC. Results: [phone-apps.md](../../../docs/guides/phone-apps.md#video-playback).
Started the way a tap on the icon does, both players had the new settings. Boot menu and `/etc/apk/world` unchanged, no restart.
After a later restart the settings were still active and both players played a 720p clip.
The first series of measurements did not count: the lock screen was in front, and the player's own frame counter reads 30 per second
even then. The repeated series checked the lock and counted painted frames.

### Call buttons and WhatsApp Web, 2026-12-27

`scripts/river-apps.sh install calls` and `install whatsapp` on riverX18, and the audio profile with the call routes, after a full
backup of the root filesystem. Automatic charging was off during the installs and is on again. Two restarts.

**Why:** every output of River is a card profile of its own, and callaudiod only changes ports, so its speaker button changed nothing.
Calls do not pass PulseAudio, so its mute and its volume on the loudspeaker did not reach them.

| Checked on the phone, without a call and without sound | Result |
| --- | --- |
| A call starts and ends | earpiece and bottom microphone; afterwards the output from before |
| Speaker button | loudspeaker and top microphone, amplifier at the usual limits; off: back to the earpiece |
| Mute | the recording is exactly zero, also after a change of output; the room is heard again after unmuting |
| Volume | slider at three quarters: gain 32 to 25 (-7 dB); the routing stays; back to 32 |
| Repeated | 5 rounds before and 1 after the second restart, nothing wrong |
| WhatsApp Web | the sign-in page of a computer opens; top microphone while it is open on the loudspeaker |
| An internet call in Firefox with itself | connected with Opus, 774 packets, none lost, echo cancelling on |

A review before the install found that a UCM `PlaybackVolume` on `AIF1TX1 Input 1 Volume` would write the volume into the routing selector of
the same name (alsa-lib merges the two). The helper therefore writes the gain with `amixer cset`.

Open: a real phone call with the buttons, plugging headphones in during a call.

### WhatsApp calls and a 4-pole headset, 2026-12-27

One person with River and a second phone, over Wi-Fi, no SIM. By ear, one direction at a time.

| Check | Result |
| --- | --- |
| Call from River | connects |
| Call to River, WhatsApp open | rings, answered on River |
| Loudspeaker, River's microphone | clear at the other end |
| Loudspeaker, River's sound | clear, no echo at the other end |
| Headset, both ears | left and right correct; the call's sound clear |
| Headset microphone, in the call | **heard**: the voice clear, and taps on the headset's microphone heard at the other end |
| Headset microphone, recorded before the call | nothing: only noise at -81 dBFS, with and without a voice; the codec saw nothing connected at the microphone contact (`0x402`) |
| Headset button | 3 presses, none seen |

The two microphone results disagree. Either the contact was open during the recording and closed in the call, or WhatsApp was back on one of
River's own microphones, which also picked up the taps; the snapshot right after the switch shows no WhatsApp recording stream. Next: a
recording with taps, then a call with the microphone in use logged. The button stays unseen.

### Speed, radio, recordings and one WhatsApp call (2026-12-30)

By hand, on riverX18. The order of the speed pairs was drawn by the PC and hidden until the end.

| Check | Result |
| --- | --- |
| Settings drawn by the graphics chip against the processor, 3 pairs | the graphics chip smoother in 3 of 3; it came second each time, by chance. No graphics hang |
| Radio on the loudspeaker at the phone's own volume, slider at 100 % | loud enough and clean |
| The same with Boost | loud enough and clean |
| A sentence recorded at arm's length, level as before | about -47 dBFS |
| The same at 251 % (+24 dB), set for the bottom microphone since then | about -28 dBFS, loud enough and clear by ear; only the first thousandth of a second touched the limit |
| WhatsApp call to River with the phone-view add-on, on the loudspeaker | notification, ringing, answered; no echo and a clear voice at the other end |

On the loudspeaker WhatsApp uses the top microphone, which stays at its normal level: the louder setting acts on recordings, not on this call.
The setting outlasts a restart (back: `pactl set-source-volume alsa_input.platform-sound.HiFi__Mic__source 100%`).

### WhatsApp call with the screen dark (2026-12-30)

River on battery and Wi-Fi, WhatsApp open, the screen dark for 20 min and nobody touching it. Only times and names of programs were recorded.

| Check | Result |
| --- | --- |
| Call from the second phone | notification and ringing at once |
| The screen | **stayed dark**; it was lit by hand with Power, 35 s after the first ring |
| Answered on River | connects, clear on both sides |
| A message each way | both arrived |

So a call comes through with the screen dark. What was missing, light and vibration, is in the next section.

### WhatsApp always on (2026-12-30)

A [service of the user](../../../apps/river-whatsapp/river-whatsapp.service) keeps WhatsApp open, so that calls ring and messages arrive; the [script](../../../apps/river-whatsapp/always) says when it opens and closes.
The icon **WhatsApp always on** switches it on or off, and the choice outlasts a restart. A [helper](../../../apps/river-whatsapp/ring) lights the dark screen and vibrates while a call rings.
How others do it: kiosks keep Firefox open with a systemd user service, which is the pattern used here; Greenline on Ubuntu Touch is a real background service, but without calls.

| Check on riverX18, WhatsApp opened by the service with the screen dark | Result |
| --- | --- |
| Call from the second phone, nobody at River | rings; the screen lights up after 4 s and River vibrates |
| Not answered | after 60 s ringing and vibration end, and the screen goes dark again by itself |
| Firefox ended hard | WhatsApp open again after 35 s, the screen stays dark |
| Only the page's process ended, Firefox still open | noticed, WhatsApp opened anew after 1 min 51 s |
| Wi-Fi off for 40 s | the page connects again by itself, at the latest after 48 s |
| Restart of River | WhatsApp opens by itself 30 s after the start |
| Microphone | the top one is chosen only for WhatsApp's calls, so other recordings stay loud |
| Low battery, with made-up readings for this service only | closed after the second look below 3.80 V at rest, in the dark, with a notice, and nothing keeps River awake any more; stays closed at 3.85 V, opens again at 3.85 V while charging |
| Permission for the microphone | WhatsApp's page has it without a question ([file](../../../apps/river-whatsapp/permissions)); tried with a test page in an empty profile, where another site was still asked. **Corrected on 2026-12-30:** "Allow" pressed once is kept by Firefox as "always ask", which wins over that file, and River's profile had such an entry: it asked in a real call. The starter now removes it. On River, with a copy of that entry and WhatsApp's own address: the old starter asks, the new one opens the microphone |

Without charging it comes back at 3.90 V; 3.80 V is about 38 %. Tested on the PC only: opening anew once a day or after a Firefox update, waiting for a network, a pause after three quick crashes. Open: an answered call with the microphone chosen during the call; whether River then really goes to sleep off the cable; the cost of a whole day.
From four single readings, 38 to 51 mA with the screen dark, a day would cost about 40 % of the battery. A page that hangs but keeps its process is not noticed before the daily new start.

Undo: tap the icon, or `systemctl --user disable --now river-whatsapp.service`; the files go with `scripts/river-apps.sh remove whatsapp`.

### The headset's microphone again (2026-12-30)

| Check | Result |
| --- | --- |
| The headset by itself, with a multimeter | microphone contact against ground 1174 ohm, 730 ohm the other way round; 29 ohm with the button pressed: good |
| Headset in River, the codec's reading of the microphone contact | nothing connected (`0x402`), also with the codec's ground switch closed |
| Recording from the headset's microphone | no voice, only noise at -82 dBFS |
| Button | 3 presses, none seen |
| Both ears | left and right correct |

| A 3-pole cable in place of the headset, which joins the contact to ground | a steady short (`0x7`) for as long as it was in: the line from the contact to the sound chip works, and the chip reads it |
| The headset again: pulled and pushed slowly, turned, pressed to each side | "open" at rest; a short while it goes in and at some of the pressing; never a microphone |

So a wired headset's microphone and button do not work yet; the phone's own microphone is used. The chip sees the cable's short, but not
the headset's button, although that is nearly a short too (29 ohm).

The same day, two tests to decide it:

| Test | Result |
| --- | --- |
| This headset on a laptop with one combined socket, two runs | voice clearly in the recording, and exactly three silences for three presses: microphone and button work |
| River, readings 50 times a second without a filter, plug in and not moved: the chip shorts the line itself for 5 s | reads a short (`0x7`), then "open" again (`0x402`): the measurement works with this plug in |
| The same, the button held for 10 s, twice | "open" all the time, no change |

River saw an open microphone circuit with this plug fully seated. The later [impedance tests and Android research](../../../docs/research/river-headset.md) confirmed the reading after cleaning and while holding the button. The cause remains open pending the same-headset Android comparison.

### The page's graphics (2026-12-27)

The page's 3D graphics (WebGL) froze the whole window; they are now off in this profile. The page is drawn at 1.4 so that its right edge is not cut off.

### A WhatsApp call as a phone call, 2026-12-30

A call opens a [screen of its own](../../../apps/river-whatsapp/call-screen) above everything, also above the lock screen: the caller's name, Answer and
Decline, then a clock, Hang up and "Show WhatsApp". The add-on "phone view" (version 1.2) finds the call in WhatsApp's page and presses WhatsApp's own
button there, only after a touch on this screen and only for the call that is shown. Nothing extra runs between calls.

Firefox gives the microphone only to the window in front, and WhatsApp declines a call that gets none for ten seconds. So Answer opens the lock screen
and brings WhatsApp to the front, behind the call screen, before it presses. After the call the lock screen is back. On a phone that asks for its PIN,
a call opens nothing else. If WhatsApp changes its page, the light, the vibration and WhatsApp's own window remain.

| Check on riverX18, with a made-up page in a separate Firefox profile, screen dark | Result |
| --- | --- |
| Rings while locked | the screen lights, vibrates and shows the call |
| Answer while locked | microphone on about 1 to 2 s after the press |
| Hang up | the call ends, dark again |
| Nobody answers; Firefox ends during a call | dark again |

On the PC: 25 checks of the add-on in Firefox ESR 153.9, also as an update from version 1.1, and 11 of the screen. A second reader found eight faults
before the install, all corrected. In a first real call the screen lit and River vibrated two
seconds after the ringtone began; the call was lost to the question for the microphone, corrected since.

A second and a third real call: Answer, Hang up and Decline work, no question, and the other side is heard well on River. **River's own
microphone was not heard at the other end.** Our helper `ring` had caused it: choosing the top microphone cuts the recording off, the helper took
the gap for the end of the call and changed back, about once a second. Now the call screen chooses the microphone before it presses Answer, and
`ring` changes back only after five seconds without recording and sound. Checked on River with the microphone open and a sound too faint to hear:

| Check | Looks without a microphone |
| --- | --- |
| Old helper | 159 of 169 |
| New, chosen before the recording, as when answering | 0 of 177, no change during it |
| New, call begun on River: one change at its start | 6 of 177, none after 6 s |
| Whole made-up call with the call screen | 1 of 150 |

**In the next real call River was heard at the other end.** The microphone was chosen once, before the recording, and stayed open for all 33 seconds until Hang up.

Added package: `wtype`. Phosh's own call page was not used: it belongs to GNOME Calls, which needs it for calls through the SIM.

#### Answer did nothing while the lock screen was up, 2026-12-31

In a real call River rang and lit up, but Answer did not pick up: WhatsApp did not come to the front in six tries, and Firefox gives the microphone only to the window in front. The cause: Phosh starts with its lock screen up and reports "not locked" for it, and also after a lock with the Power button. The call screen unlocked only when the phone said it was locked. So after every start Answer failed until somebody had unlocked the phone by hand.

Mended in the [call screen](../../../apps/river-whatsapp/call-screen): it always asks for the unlock. Where a PIN is required, "not locked" is no longer believed, so the phone locks again after the call and the way to WhatsApp's window stays closed meanwhile. Repeated without a call first: right after a start neither keys nor the window command brought WhatsApp to the front, the unlock did at once.

**Result:** 2 of 2 real calls picked up, 1 to 2 seconds after the touch: one right after a start, one with the screen dark and locked after WhatsApp had been closed and had opened again by itself. Alexander confirmed that it works. Undo on River: `~/.cache/wa-old/call-screen.1230`.

### WhatsApp on a phone's screen, 2026-12-27

WhatsApp Web shows the chats and one chat side by side, so each gets half of the screen. The add-on
[phone view](../../../apps/river-whatsapp/phone-view/view.js) shows one at a time: the chats, or a chat with a Back button, 1.4 times larger. The window
of a call sits under the header. The keyboard stays closed until the message box is tapped. The panes are found by WhatsApp's own names, never by its
generated class names; if one is missing, the add-on switches itself off and the normal page is back. It is loaded in this Firefox profile only.

**State:** installed on 2026-12-27 and checked on the real page: the chats, a chat, Back, the keyboard on a tap, settings, calls, status, channels and
communities. The real page showed three faults, fixed in version 1.1: the keyboard came up with every chat, the arrow lay on the contact's picture, and
the pages of the side bar stayed hidden. The [test](../../../tests/river-apps/test_phone_view.mjs) now imitates these parts of the page: 16 checks pass in
Firefox ESR 153.8 on the PC, the phone's version.

- The very first start after the install showed WhatsApp's wide page; from the second start on the add-on was there.
- With WhatsApp open, it uses about 1.2 GB with the files it keeps in memory; about 1.2 GB of the phone's 3.5 GB stay available.
- Settings opens with the keyboard, because WhatsApp selects its search field.
- Not tried yet: a call with the add-on, a video, sending a photo.

**Ideas from:** [Karere](https://github.com/tobagin/karere), [PocketChat](https://github.com/xlr8abhi/whatsapp-web-mobile) and
[whatsapp-web-ios](https://github.com/Etelis/whatsapp-web-ios).

**Other apps, compared from their sources and reports; none tried on the phone:**

| | Firefox with the add-on | ZapZap 7.5.3 | Karere 4.7.1 |
| --- | --- | --- | --- |
| Calls | work on River | on PCs, with an open report of [crackling](https://github.com/rafatosta/zapzap/issues/914) | [on a PC](https://github.com/tobagin/karere/issues/165); no report from a phone found |
| Phone screen | one pane, works on River | [poor on Phosh](https://github.com/rafatosta/zapzap/issues/487), one report from before version 7 | [works on Phosh](https://github.com/tobagin/karere/issues/162), one report |
| Memory | about 1.2 GB on River | [1.2 to 2 GB on PCs](https://github.com/rafatosta/zapzap/issues/858), more in one case | [about 1.8 to 2.5 GB on a PC](https://github.com/tobagin/karere/pull/213) |
| More storage | almost none | about 1.5 GB with its runtime | about 1.6 GB with its runtime |

Choice: Firefox with the add-on. Karere is the one to try if it disappoints.

### A WhatsApp video call, 2026-12-31

Seen by Alexander in a video call with a second phone, River on riverX18, WhatsApp's web page in our Firefox profile.

| Direction | Result |
| --- | --- |
| River's camera, on the second phone | seen |
| The second phone's camera, on River | **no picture, black** |
| The second phone's shared screen, on River | **no picture, black** |
| Sound | normal in both directions |

**The cause, found the same day without a call.** The parts of WhatsApp's page that check, decode and draw received video ran on River in a test page, in an empty Firefox profile:

1. Firefox opens River's hardware video decoder (V4L2, H.264). It starts, but gives no picture.
2. The page tries its own small H.264 video first, gets nothing back ("no_output") and gives up on that way.
3. It takes WebGL next. It only looks whether the name `WebGLRenderingContext` exists, and Firefox keeps the name when WebGL is switched off. So the drawing never starts and the picture stays black.

For River's own camera the page really tries to open WebGL and then goes another way; that is why the sending worked.

| Test on River, in a window | Pictures drawn |
| --- | --- |
| As it was, two runs | none |
| Hardware decoder off | 90 of 90 |
| Hardware decoder off, eight busy programs beside it | 90 of 90 |
| Hardware decoder off, 1280 x 720, four busy programs beside it | 90 of 90 |

So the profile now has `media.hardware-video-decoding.enabled` off ([user.js](../../../apps/river-whatsapp/user.js)); the processor decodes, as in the video players. **Seen by Alexander in a real call the same day: the second phone's camera shows on River.**

**The second phone's shared screen.** River stalled when it was shared in that call. A test program that empties the battery kept all eight cores busy at that time. Repeated the same day without it, with test videos of that size and WhatsApp's own drawing code:

| Picture, H.264 | Drawn | Late, usually | Late, at most |
| --- | --- | --- | --- |
| 720 x 1600, 30 a second | 150 of 150 | 0.04 s | 0.1 s |
| 1080 x 2400, 15 a second | 150 of 150 | 0.07 s | 0.15 s |
| 1080 x 2400, 15 a second, River's own camera beside it | 150 of 150 | 0.6 s | 0.8 s |
| 1080 x 2400, 30 a second | 150 of 150 | 0.4 s | 1.1 s |

AV1 is about as good at the small size and slower at the large one. So River can show a shared screen; not seen in a call yet. Ordinary web videos play in the normal Firefox (H.264 and VP9, 720p, 155 and 188 of 240 pictures shown), so the fault of the hardware decoder does not show there.

**Sharing River's own screen:** the service for it was not offered at all. River starts Phosh without the login screen, so nothing tells the desktop portal that this is Phosh, and it does not read Phosh's settings. Two [small files](../fixes/portal/) in the user's home set that and choose the one screen, at most 15 pictures a second. The portal now offers it, and it works in most starts: with something moving on the screen, 9 of 11 starts gave about 13 pictures in 3 seconds (2026-12-31), the limit of 15 a second included. The other 2 froze after one picture. The first tests here said that it always freezes; they were wrong, because the test video played in a window that was not in front, and a screen that does not change sends nothing new.

The freeze is most likely a fault of the portal (`xdg-desktop-portal-wlr` 0.9.0): when the stream pauses for a moment at the start, it sends the picture it has only just asked for, unfinished and with the time 0, and the receiver waits. The fix in its [pull request 407](https://github.com/emersion/xdg-desktop-portal-wlr/pull/407) is not released. Built and run on River without installing it: 13 of 13 starts worked, and no picture had the time 0. With 2 freezes in 11 before, that would happen by chance about once in 14 tries, so it is good evidence and not yet proof. The old portal also crashed three times that day while sharing was being ended. **Installed on 2026-12-31** for the user only, in `~/.local/libexec`, with the drop-in `60-river-fixed.conf`; the package's file is untouched. With it Firefox shared the screen in 7 of 7 tries, and the portal did not crash. Undo: delete both files and log in again.

Firefox itself shares the whole screen, 1080 × 2270, in 6 of 6 tries with the installed portal: 45 to 70 pictures in 3.5 seconds on a moving screen (2026-12-31). Sharing in a call is not tried. Open. Undo: delete `~/.config/systemd/user/xdg-desktop-portal.service.d/50-river-desktop.conf` and `~/.config/xdg-desktop-portal-wlr/config`, then start the phone again.

**Which camera:** Firefox gives the front camera when nobody asks for one, 1280 x 720. It also gives the front one when a page asks for the back; choosing a camera by its name was not tried.

**The question for the camera goes the way of the one for the microphone.** WhatsApp's page, and no other, now has [both](../../../apps/river-whatsapp/permissions) without a question, and the starter clears an old "always ask" for both. Tried on the PC in an empty Firefox profile with a made-up camera:
allowed at once with the new file, waiting at the question with the old one. Installed on River on 2026-12-31, together with the line for the decoder: three files copied by hand and checked, because the installer refuses a battery below 3.80 V and this one was at 3.77 V, on the PC cable. With the installed settings the test page drew 90 of 90 pictures at 1280 x 720, and WhatsApp started with them.

### river-battery on riverX18, 2026-12-30

Installed [battery.py](../fixes/x19/battery.py) as `/usr/local/bin/river-battery` under the standing app authorization. SHA-256 `9b6c20e0c52354b96af5eeb16e55de7da966ab930b03543df94ea143e25beed7`. The 2026-12-30 rootfs and 2026-12-21 partition backups passed checksum verification. PC USB online, above 4.19 V and about 26 °C. No existing file replaced.

Checked `river-battery status` and two live rows of `river-battery record` as the normal user. The command reads the gauge, USB class and controller status. Missing properties appear as null. No service, automatic start or charging writes. Undo with `sudo rm /usr/local/bin/river-battery`.
