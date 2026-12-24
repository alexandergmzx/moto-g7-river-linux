# Everyday apps on river

Which app does what on Phosh, and what state it is in. The rule: use an app that exists, adapt one if needed, and
write only the part nobody has made. Install record and undo: [river-apps.md](../../devices/river/approvals/river-apps.md).

## State

| Need | App | Source | State on 2026-12-24 |
| --- | --- | --- | --- |
| Camera | Snapshot | Nura | installed, not tried ([checks](river-camera-app.md)) |
| Recorder | GNOME Sound Recorder | Alpine | installed, not opened yet |
| Notes, only on the phone | Gnote | Alpine | installed, not opened yet |
| Terminal | Ptyxis, with the PC's Terminator colours | Alpine | installed, not opened yet |
| Video | Clapper (VLC later) | Alpine | installed, not opened yet |
| Tuner | Lingot | Alpine | installed, not opened yet |
| Translator | Dialect | Alpine | installed, not opened yet |
| Song finder | SongRec | Alpine | installed, not opened yet |
| Torch | Phosh quick settings | Nura | works |
| FM radio | [robwatts-fm-radio](https://github.com/RobLymm/robwatts-fm-radio), GPL-2.0-only | adapted: [apps/thirdparty](../../apps/thirdparty/robwatts-fm-radio/ORIGIN.md) | tested on the PC, not on the phone |
| Wi-Fi analyzer | [WiFi Analyzer](https://github.com/yeager/wifi-analyzer), GPL-3.0-or-later | adapt | not started |
| Level | [Sensor-Suite](https://github.com/misc-de/Sensor-Suite), MIT | adapt | not started |
| Compass, GPS status | [GPS Test for Linux](https://github.com/Toxblh/GPSTestLinux), GPL-3.0-or-later | adapt | waits for a heading test away from the desk |
| Sound meter | [Re:sonus Meter](https://github.com/resonus-cz/resonus-meter), AGPL-3.0-only | adapt | not started |
| Network analyzer | [Network Scout](https://github.com/shatyrko/network-scout), MIT | adapt | not started |
| Pedometer | [Pace Beads](https://github.com/x-vlad-x/pace-beads), GPL-3.0-only, and a bridge to the motion sensor | use, bridge to write | not started |
| Internet calls | WhatsApp Web in Firefox | installed browser | not tried |

## Installing the Alpine packages

From the PC, with the phone on USB. The script stops by itself if another run uses the phone.

    scripts/river-rootfs-backup.sh --run      # if the newest backup is more than 3 days old
    scripts/river-packages.sh prepare         # package list, kernel hold, copy of the boot menu
    scripts/river-packages.sh simulate
    scripts/river-packages.sh install

To add a package, put its name in `devices/river/apps/packages.list`, run `simulate`, read what it stops on, and
add the reviewed names to `packages.expected`.

## Installing an adapted app

    scripts/river-apps.sh install radio       # status, remove

It copies the app into the user's `~/.local/share` and, for the radio, a small root helper with its socket: the
helper loads the FM driver while the app is connected and unloads it afterwards. `remove` deletes only what was
installed.

To see the radio window on the PC, without a radio and on a hidden display:
`tests/river-apps/test_radio_window.py FOLDER` puts screenshots there. If the GTK 4 typelibs are not installed, unpack
them without installing: `apt-get download gir1.2-gtk-4.0 gir1.2-adw-1` in `build/river-apps/gi/deb`, then
`dpkg-deb -x` each file into `build/river-apps/gi/root`.

## Good to know

- Phosh hides apps that do not say they fit a phone. They need an entry in `mobi.phosh.shell force-adaptive`.
- The recorder does not keep the phone awake. For a long recording, switch on Phosh's stay-awake tile first.
- Notes are inside the home folder, so the private root filesystem backups contain them.
