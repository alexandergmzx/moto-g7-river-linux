# Where this comes from

Sensor Suite, by misc-de: <https://github.com/misc-de/Sensor-Suite>, commit
`fa67ba49c72b03e5c7869e4d5e016cd2371d5be8` (2026-09-19), MIT, "Copyright (c) 2026 exe" ([LICENSE](LICENSE)).

`spirit_level.py`, `app_config.py`, `i18n.py`, `widgets.py` and `LICENSE` were added to this repository unchanged in a
commit of their own; every later commit here is a change made for River. Left out: the compass, the G-force meter, the
GPS page, the window that joins them, `sensors.py` (it needs Sailfish's sensorfwd), the installer, the logo and the tests.

## What was changed for River (2026-12-24)

- `iio_accel.py` (new) reads the accelerometer from the kernel's IIO files in a thread of its own and applies the mount
  matrix. It goes on by itself when the files fail for a moment, as around the phone's sleep. It also explains which way
  the bubble goes; `BUBBLE_SIGN` is the one constant that turns it round.
- The made-up movement shown without a sensor is gone. The window says that the sensor is missing or does not answer,
  and looks again every 2 seconds.
- The bubble moves at most 10 times a second (it was 60) and is drawn again only after a change of 0.1 degrees. Nothing
  is read while another window or the lock screen is in front.
- The zero point is the average of 8 readings taken just after the tap, because the tap moves the phone. The calibration
  dialog has a Reset button, and a line in the window says when an own zero point is in use.
- A second start shows the open window instead of a second one.
- The strings and drawings of the other pages were removed. New app ID `local.river.SpiritLevel`, desktop file and icon.
- `62-river-accel-rate.rules` (new) sets the sensor to 104 Hz. Without it the app works, with about one reading a
  second, and setting the zero point takes about 10 seconds instead of one or two. The pedometer's rule sets 416 Hz and
  wins when both are installed; the level works the same with it.

## Good to know

- It needs `py3-cairo`. If it is missing, a window says so.
- The bubble follows the phone's own edges. If the screen has turned to landscape, the picture is turned too and the
  bubble goes the wrong way: lock the rotation in portrait first.
- The sensor has an offset of its own, up to a few degrees. Set the zero point once on a surface known to be level: put
  the phone down, note the angle, turn it half round on the same spot; the surface is level when both angles agree.
