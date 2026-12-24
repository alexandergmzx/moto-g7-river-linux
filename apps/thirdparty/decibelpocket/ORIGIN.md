# Where this comes from

DecibelPocket, a sound level meter for Ubuntu Touch, by plomakin, commit `c809661347fdc8e6e6fb0a097201ca7c67a9fe28`,
MIT (`LICENSE`): <https://github.com/plomakin/decibelpocket>

`dsp.py` and `meter.py` (in `src/` there), `README.md`, `LICENSE`, the desktop file and the icon were added to this
repository unchanged in a commit of their own; every later commit here is a change made for River. `README.md` describes
the original app, not this one. Left out: the Lomiri window (QML), the recorder and its database, CSV export, the capture
code for libpulse-simple, the Click package files and the tests.

Re:sonus Meter (AGPL-3.0) was looked at first. It needs Rust 1.88 and about 210 crates, some of them generated with
clang against PipeWire, and its window opens 940 px wide: on the phone its row of buttons would have to be scrolled
sideways. No code was found in it to close the microphone while its window is hidden.

## What was changed for River (2026-12-24)

- `sound-meter` (new) is a GTK 4 and libadwaita window for the phone. It does not need py3-cairo.
- `microphone.py` (new) reads the microphone with `parec`, only while the window is in front. It says when the microphone
  is taken, silent, muted or missing, and tries again by itself.
- `meter.py`: fast and slow at the same time; the first half second after opening is not counted; the recorder, the
  loudness zones and the fixed "120 dB at full scale" are gone. `dsp.py` is unchanged.
- Levels are "relative" (0 is the loudest the microphone can record) until a calibration is saved. It is kept in
  `~/.config/river-sound-meter/settings.json` and used only for the same microphone at the same volume.
- New app ID, `local.river.SoundMeter`, for the desktop file and the icon.
