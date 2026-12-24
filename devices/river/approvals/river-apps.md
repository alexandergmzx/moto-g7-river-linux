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
- Video: no app plays with the default settings ([why](../../../docs/guides/phone-apps.md#video-playback)).
- Motion chip in a 120 s sleep: **not tested.** The kernel offers no way to read the chip's registers, so counting
  steps while asleep stays open. Walk mode does not depend on it.
- The USB network stalled for up to about 20 s during a 15 MB copy. The phone did not restart, and its log shows no fault.
