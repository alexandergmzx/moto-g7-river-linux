# Everyday apps on river

Which app does what on Phosh, and what state it is in. The rule: use an app that exists, adapt one if needed, and
write only the part nobody has made. Install record and undo: [river-apps.md](../../devices/river/approvals/river-apps.md).

## State

| Need | App | Source | State on 2026-12-24 |
| --- | --- | --- | --- |
| Camera | Snapshot | Nura | installed, not tried ([checks](river-camera-app.md)) |
| Recorder | GNOME Sound Recorder | Alpine | to install |
| Notes, only on the phone | Gnote | Alpine | to install |
| Terminal | Ptyxis, with the PC's Terminator colours | Alpine | to install |
| Video | Clapper (VLC later) | Alpine | to install |
| Tuner | Lingot | Alpine | to install |
| Translator | Dialect | Alpine | to install |
| Song finder | SongRec | Alpine | to install |
| Torch | Phosh quick settings | Nura | works |
| FM radio | [robwatts-fm-radio](https://github.com/RobLymm/robwatts-fm-radio), GPL-2.0-only | adapt | not started |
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

## Good to know

- Phosh hides apps that do not say they fit a phone. They need an entry in `mobi.phosh.shell force-adaptive`.
- The recorder does not keep the phone awake. For a long recording, switch on Phosh's stay-awake tile first.
- Notes are inside the home folder, so the private root filesystem backups contain them.
