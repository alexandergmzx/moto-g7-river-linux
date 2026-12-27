# Everyday apps on river

Which app does what on Phosh, and what state it is in. The rule: use an app that exists, adapt one if needed, and
write only the part nobody has made. Install record and undo: [river-apps.md](../../devices/river/approvals/river-apps.md).

The apps in Mobian, with pictures: [mobian-apps.md](mobian-apps.md).

## State

| Need | App | Source | State on 2026-12-24 |
| --- | --- | --- | --- |
| Camera | Snapshot | Nura | works: preview, photos and video with all three cameras; picture quality not judged yet ([checks](river-camera-app.md)) |
| Recorder | GNOME Sound Recorder | Alpine | works: a short recording from the bottom microphone |
| Notes, only on the phone | Gnote | Alpine | opens and fits the screen; writing not tried |
| Terminal | Ptyxis, with the PC's Terminator colours | Alpine | opens with the right colours; typing not tried |
| Video | Clapper (VLC later) | Alpine | works up to 1080p at 30 frames per second, like the preinstalled Video Player, with a [small fix](#video-playback) |
| Tuner | Lingot | Alpine | opens, shows the microphone spectrum; not tried with an instrument |
| Translator | Dialect | Alpine | opens and fits the screen; no translation tried |
| Song finder | SongRec | Alpine | opens; sees the microphone but starts on "my speakers": switch to "Recognize from microphone"; no song tried |
| Torch | Phosh quick settings | Nura | works |
| FM radio | [robwatts-fm-radio](https://github.com/RobLymm/robwatts-fm-radio), GPL-2.0-only | adapted: [apps/thirdparty](../../apps/thirdparty/robwatts-fm-radio/ORIGIN.md) | installed; plays and cleans up after a crash; sound about 20 dB too weak, with the lab tool too, probably reception ([trial](../../devices/river/approvals/river-apps.md#fm-radio-trial)) |
| Wi-Fi analyzer | [WiFi Analyzer](https://github.com/yeager/wifi-analyzer), GPL-3.0-or-later | adapted: [apps/thirdparty](../../apps/thirdparty/wifi-analyzer/ORIGIN.md) | works; readings agree with `iw` |
| Level | [Sensor-Suite](https://github.com/misc-de/Sensor-Suite), MIT | adapted: [apps/thirdparty](../../apps/thirdparty/sensor-suite-level/ORIGIN.md) | works; the angle agrees with the raw sensor; zero point not set |
| Compass, GPS status | [GPS Test for Linux](https://github.com/Toxblh/GPSTestLinux), GPL-3.0-or-later | adapt | waits for a heading test away from the desk |
| Sound meter | the engine of [DecibelPocket](https://github.com/plomakin/decibelpocket), MIT, with a small new window | adapted: [apps/thirdparty](../../apps/thirdparty/decibelpocket/ORIGIN.md) | works, relative values; lets go of the microphone when the phone locks |
| Network analyzer | [Network Scout](https://github.com/shatyrko/network-scout), MIT | adapted: [apps/thirdparty](../../apps/thirdparty/network-scout/ORIGIN.md) | works: device scan done, tools page opens; tools not tried one by one |
| Pedometer | [Pace Beads](https://github.com/x-vlad-x/pace-beads), GPL-3.0-only, unchanged, and a [bridge to the motion sensor](../../apps/pace-beads-bridge/ORIGIN.md) with a step detector from [Chronograph](https://github.com/Wunderfitz/harbour-chronograph), GPL-3.0-or-later | adapted | walk mode starts, stops and blocks sleep only in between; not walked with yet |
| Internet calls | WhatsApp Web in a Firefox profile of its own | [apps/river-whatsapp](../../apps/river-whatsapp/whatsapp) | installed; calls work both ways on the loudspeaker, incoming calls ring. The add-on [phone view](../../apps/river-whatsapp/phone-view/view.js) shows the chats or one chat at a time, with a Back button. After the install, close WhatsApp once and open it again: the first start may show the wide page |
| Phone call buttons | [river-call-audio](../../apps/river-call-audio/river-call-audio) in place of callaudiod | own | installed; output, microphone, volume and mute checked without a call |

## Installing the Alpine packages

From the PC, with the phone on USB. The script stops by itself if another run uses the phone.

    scripts/river-rootfs-backup.sh --run      # if the newest backup is more than 3 days old
    scripts/river-packages.sh prepare         # package list, kernel hold, copy of the boot menu
    scripts/river-packages.sh simulate
    scripts/river-packages.sh install

To add a package, put its name in `devices/river/apps/packages.list`, run `simulate`, read what it stops on, and
add the reviewed names to `packages.expected`.

## Installing an adapted app

    scripts/river-apps.sh install radio       # or wifi, scout, level, sound, pedometer; status, remove

It copies the app into the user's `~/.local/share`. Three apps also need a file that belongs to root: the radio a
small helper that loads the FM driver while the app is connected, the level and the pedometer a rule for a faster
motion sensor. `remove` deletes only what was installed, and refuses while the app is open.

`scripts/river-apps.sh tree APP FOLDER HOME` puts the same files in a folder instead, without a phone. The Mobian image
[uses it](../research/river-mobian-port.md#everyday-apps-2026-12-24).

What an app saved stays after `remove`; delete it by hand for a full undo:

| App | Saved in |
| --- | --- |
| radio | `~/.local/share/river-radio` (stations) |
| wifi | `~/.local/share/wifi-analyzer` (the last 100 scans, with network names and addresses) |
| level | `~/.config/local.river.SpiritLevel` (zero point) |
| sound | `~/.config/river-sound-meter` (calibration) |
| pedometer | what Pace Beads and the bridge keep: see its [ORIGIN.md](../../apps/pace-beads-bridge/ORIGIN.md) |
| whatsapp | `~/.local/share/river-whatsapp` (the link to the account, messages) |

To see the radio window on the PC, without a radio and on a hidden display:
`tests/river-apps/test_radio_window.py FOLDER` puts screenshots there. If the GTK 4 typelibs are not installed, unpack
them without installing: `apt-get download gir1.2-gtk-4.0 gir1.2-adw-1` in `build/river-apps/gi/deb`, then
`dpkg-deb -x` each file into `build/river-apps/gi/root`.

## Video playback

    scripts/river-apps.sh install video       # status, remove

Without it no player works on riverX12. There were three separate faults (2026-12-24):

- **Clapper: "Configured videosink glsinkbin0 is not working".** Not a graphics fault. Clapper's picture modules need
  `libgstclapper.so`, which Alpine keeps in GStreamer's plugin folder. musl, Alpine's C library, does not search there and does
  not recognise the copy that is already loaded by its full path. One link in `/usr/local/lib` solves it. The error and the
  cure were also seen with the same package in an Alpine folder on the PC, so other musl systems should have it too.
- **The hardware decoder freezes playback.** GStreamer prefers it. With H.264 and HEVC it never reports the end of the file.
  `/usr/local/lib/environment.d/50-river-video.conf` turns the hardware decoders off for all GStreamer apps of the user.
- **GTK's software drawing drops frames.** The phone's default for this graphics chip is `GSK_RENDERER=cairo`
  (`/etc/profile.d/adreno-a506-quirks.sh`). Both players now start with `gl`, through D-Bus service files in
  `/usr/local/share/dbus-1/services`. A player started by hand in a terminal still uses the default.

Measured with silent H.264 clips at 30 frames per second, screen on and unlocked, processor time in % of one of the eight cores:

| Player | Clip | Default drawing | With `gl` |
| --- | --- | --- | --- |
| Clapper | 720p | about 24 frames painted per second, 276 % | about 30, 106 % |
| Clapper | 1080p | not measured | about 30, 151 % |
| Video Player | 720p | about 22, 179 % | about 30, 116 % |
| Video Player | 1080p | not measured | about 30, 170 % |

Sound (AAC, to a silent output) and jumping inside a 1080p video work in both.

Open: a real film with sound by ear, and the battery cost. The hardware decoder played a VP9 clip in Clapper at about 30 frames per
second for only 24 % of one core and reported its end in a decode test, so it could come back for VP8 and VP9 after a longer
test with jumps.

## Good to know

- Sound Level shows relative values until it is calibrated once beside a trusted meter. It cannot measure while the
  radio plays: the radio needs the microphone's channel.
- The level needs the rotation locked in portrait. Set its zero point once on a surface that is known to be level.
- Network Scout scans only when its button is pressed, and at most the 254 addresses around the phone's own. Use it only
  on networks where you may do so.
- Walk mode keeps the phone awake while it counts. It ends by itself after 30 minutes without steps.
  Then the phone goes to sleep again if the screen is off and no sound plays.
- Phosh hides apps that do not say they fit a phone. They need an entry in `mobi.phosh.shell force-adaptive`.
- The recorder does not keep the phone awake. For a long recording, switch on Phosh's stay-awake tile first.
- Notes are inside the home folder, so the private root filesystem backups contain them.
