# Where this comes from

FM Radio for the Xperia Z2 on Phosh, by RobLymm: <https://github.com/RobLymm/robwatts-fm-radio>, commit
`0012866fa454c36d9e3b9b0fd1ed9c41fcd9e4fc` (2026-09-17), GPL-2.0-only.

`sirius-fm`, `README.md`, `LICENSE`, the desktop file and the icon were added to this repository unchanged in a commit of
their own; every later commit here is a change made for River. Left out, because River does not need them: the
tuner service `sirius-fmd` and its unit, the mono helper in C, and `install.sh`.

## What was changed for River (2026-12-24)

- `fm_tuner.py` (new) answers the tuner service's commands from a kernel V4L2 receiver, with the lab's
  `scripts/fm-radio`. The window calls it instead of the service's socket.
- The sound goes through `scripts/river-radio-audio.sh` in a systemd user unit. The Xperia's mixer routes, the mono
  mode and the Bluetooth output are gone.
- Added: seek with cancel, radio text, a stop after 30 minutes, 0.2 MHz steps. The band is scanned only on request.
- The receiver is off unless the radio plays, seeks or scans, so the phone can sleep with the app open.
- Added (2026-12-30): a Boost switch in the output list, for weak stations on the speaker. It is off each time the
  app starts, does nothing on the headphones, and makes the hiss louder too.
- New app ID, `local.river.FmRadio`, for the desktop file and the icon.
