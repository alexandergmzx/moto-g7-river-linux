# Where this comes from

Walk mode for River: it counts steps with the phone's accelerometer and hands them to Pace Beads. Three parts:

| Part | From | Licence |
| --- | --- | --- |
| `step_detector.py`, `LICENSE` | a port to Python of `src/StepDetector.cpp` and `src/StepDetector.h`, with their copyright lines, and the unchanged licence text, from Chronograph by Sebastian J. Wolf and other contributors, <https://github.com/Wunderfitz/harbour-chronograph>, commit `01ea7a33a2d9396b1e9e2e42d84686ecb3979aff` | GPL-3.0-or-later |
| `river-walk-bridge`, `walk-mode` and the small files beside them | written for River | GPL-3.0-or-later |

Pace Beads itself is by x-vlad-x: <https://github.com/x-vlad-x/pace-beads>, commit
`184074a7c0aa392a10ed02ee849b08435360c9bc`, GPL-3.0-only. It is used unchanged and is not in this folder:
`build-pace-beads` (MIT) builds it from the pinned source. The bridge follows the calls in its
`crates/pace-recorder/src/sensorfw.rs`; no code was taken from it.

The two C++ files are not needed at run time and are not in this folder. They are in Chronograph's repository at that
commit, and in the local copy of it, `src/phone-apps/harbour-chronograph.tgz` (not in git).

Left out of Chronograph: everything else (its Sailfish window, maps, history). Left out of Pace Beads: the German and
Russian texts.

## The build of Pace Beads

`pace-beads-packages.txt` lists the Alpine packages of the good build; the script stops when Alpine's index has others.
The programs of that build (SHA-256):

- `pace-beads`: `f993e389a77f349f562e3c155ff3dcf41054006ea3c587c89b8551fe895baaa3`
- `pace-beads-recorder`: `ceeb43093b5d27c38c7a7627456103e594df171818a60f8687daf9868c9ad4bc`

They name the files that were built, not what every build must give: whether another folder or PC gives the same bytes
was not checked.

## What the parts do

- `river-walk-bridge` answers on the user's session bus as `com.nokia.SensorService`, as far as Pace Beads needs it. It
  starts when Pace Beads or the Walk Mode window asks for it. Between Start and Stop it reads the accelerometer about
  30 times a second and keeps the phone awake with a logind sleep blocker. A stop, a crash or a kill releases both. It
  also stops by itself after 30 minutes without steps, when the sensor gives fewer than 18 readings a second in three
  checks of 5 seconds in a row, or when it gives none for 15 seconds.
- When a walk ends without Stop, the bridge asks for sleep every 30 seconds, because the desktop may not ask again. It
  does so only while the kernel says that the panel is off, no sound plays and no other program blocks sleep. If the
  screen was lit meanwhile, it must stay dark for 15 minutes first. The asking ends when the phone has slept, a new walk
  starts, or after 20 refusals. After a crash its unit starts it again: it then shows
  "Walk mode ended unexpectedly" with the steps so far, and asks for sleep in the same way.
- `walk-mode` is the window with Start and Stop, the steps of this walk and the day's total from Pace Beads. It works
  without Pace Beads too, but then nothing is kept.
- `63-river-accel-walk.rules` sets the accelerometer to 416 Hz. Walk mode does not work without it. The level's rule asks
  for 104 Hz; this one comes later and wins.
- `pace-beads-recorder-river.conf` points Pace Beads' recorder at the bridge.

## What was changed in the port

Names follow Python's style, `reset()` is left out (a new object does the same) and the median uses `sorted()`. The
arithmetic is the same: `tests/river-apps/test_pedometer.py` compiles the C++ file from that copy and compares every sample.
