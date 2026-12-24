# Mobian's apps on river, in pictures

Mobian from the microSD card with kernel riverX15, 2026-12-24. The apps were started and used from the PC over USB, with touches and
typing sent to the phone, which lay flat on the desk. The status bar is cut off, and network names, addresses and times are covered.
How the image is built: [river-mobian-port.md](../research/river-mobian-port.md). The same apps on the installed system:
[phone-apps.md](phone-apps.md).

## What needs work

- **Camera: "No Camera Found" at first.** The image lacked `libspa-0.2-libcamera`, which connects the cameras to the apps. With it, all
  three cameras are listed. The package is now on the card and in the build kit.
- **Camera video is not usable yet:** a recording of 7 seconds at 1920x1080 from the front camera has 11 frames. The cause was not
  looked for.
- **Back cameras:** both start, but were covered by the desk, so their picture is not judged.
- **Microphone:** two recordings in a quiet room are at about -79 dB on average, and no voice was tried. It is open whether that is only the quiet room.
- **FM radio:** the sound at the jack rises by about 30 dB and moves like speech or music. Nobody listened to it.
- **Internet:** the phone was not online, so maps, weather, translation, song search and web pages are not tested.
- **Modem:** found, in the state "failed" because there is no SIM.

Video playback is good: a 720p clip at 30 frames per second, played for 9 seconds with GStreamer's own window, showed 253 frames and
dropped 2. This was not measured inside Clapper or Showtime. No crash was seen.

## Everyday

| App grid | Calculator | Gnote | Text Editor |
| --- | --- | --- | --- |
| <img src="../media/river/mobian-home.png" width="180" alt="App grid"> | <img src="../media/river/mobian-calculator.png" width="180" alt="Calculator"> | <img src="../media/river/mobian-notes.png" width="180" alt="Gnote"> | <img src="../media/river/mobian-text-editor.png" width="180" alt="Text Editor"> |
| The new image is no longer empty | Typed sum, right result | New note typed; saved by itself within 3 seconds and still there after a restart of the app | Text typed |

| Endeavour | Clocks, stopwatch | Clocks, timer | Calendar |
| --- | --- | --- | --- |
| <img src="../media/river/mobian-tasks.png" width="180" alt="Endeavour"> | <img src="../media/river/mobian-clock-stopwatch.png" width="180" alt="Clocks, stopwatch"> | <img src="../media/river/mobian-clock-timer.png" width="180" alt="Clocks, timer"> | <img src="../media/river/mobian-calendar.png" width="180" alt="Calendar"> |
| Two tasks added | Runs | Page opens; no timer run | Right day; no event added |

| Ptyxis | Console |
| --- | --- |
| <img src="../media/river/mobian-terminal.png" width="180" alt="Ptyxis"> | <img src="../media/river/mobian-console.png" width="180" alt="Console"> |
| Commands run, with the PC colours | Opens |

## Camera, sound and video

| Camera | Camera, video | Sound Recorder | Lollypop |
| --- | --- | --- | --- |
| <img src="../media/river/mobian-camera.png" width="180" alt="Camera"> | <img src="../media/river/mobian-camera-video.png" width="180" alt="Camera, video"> | <img src="../media/river/mobian-sound-recorder.png" width="180" alt="Sound Recorder"> | <img src="../media/river/mobian-music.png" width="180" alt="Lollypop"> |
| Live picture from the front camera, after the missing package was added | Records, but far too slowly (see below) | Two recordings saved; very quiet (see below) | Plays; both test tones measured at the earphone jack |

| Clapper | Showtime | FM Radio | Lingot |
| --- | --- | --- | --- |
| <img src="../media/river/mobian-clapper.png" width="180" alt="Clapper"> | <img src="../media/river/mobian-showtime.png" width="180" alt="Showtime"> | <img src="../media/river/mobian-fm-radio.png" width="180" alt="FM Radio"> | <img src="../media/river/mobian-tuner.png" width="180" alt="Lingot"> |
| 720p test clip | 720p test clip | Tunes and sends sound to the jack; ends cleanly | Live spectrum; no instrument tried |

## Measuring

| Spirit Level | Sound Level | WiFi Analyzer | Network Scout |
| --- | --- | --- | --- |
| <img src="../media/river/mobian-spirit-level.png" width="180" alt="Spirit Level"> | <img src="../media/river/mobian-sound-level.png" width="180" alt="Sound Level"> | <img src="../media/river/mobian-wifi-analyzer.png" width="180" alt="WiFi Analyzer"> | <img src="../media/river/mobian-network-tools.png" width="180" alt="Network Scout"> |
| Live angle | Live, relative values | 19 networks found; names and addresses covered in the picture | Tools page opens; not used |

| Walk Mode | Pace Beads | Usage |
| --- | --- | --- |
| <img src="../media/river/mobian-walk-mode.png" width="180" alt="Walk Mode"> | <img src="../media/river/mobian-pace-beads.png" width="180" alt="Pace Beads"> | <img src="../media/river/mobian-usage.png" width="180" alt="Usage"> |
| Opens; no walk | Opens; no walk | Live values; its small graph is drawn wrongly at the start |

## Files

| Files | Image Viewer | Papers | File Roller |
| --- | --- | --- | --- |
| <img src="../media/river/mobian-files.png" width="180" alt="Files"> | <img src="../media/river/mobian-image-viewer.png" width="180" alt="Image Viewer"> | <img src="../media/river/mobian-pdf-viewer.png" width="180" alt="Papers"> | <img src="../media/river/mobian-archive.png" width="180" alt="File Roller"> |
| Browses, with thumbnails | Opens a picture | Opens a PDF | Opens an archive; the columns are wider than the screen |

| Firefox |
| --- |
| <img src="../media/river/mobian-firefox.png" width="180" alt="Firefox"> |
| Opens a page stored on the phone; no internet |

## Phone and settings

| Calls | Chats | Contacts | Settings |
| --- | --- | --- | --- |
| <img src="../media/river/mobian-calls.png" width="180" alt="Calls"> | <img src="../media/river/mobian-chats.png" width="180" alt="Chats"> | <img src="../media/river/mobian-contacts.png" width="180" alt="Contacts"> | <img src="../media/river/mobian-settings.png" width="180" alt="Settings"> |
| Dial pad opens; no SIM, no call | Opens; no message | First-start page; nothing set up | Opens |

| Mobile Settings |
| --- |
| <img src="../media/river/mobian-mobile-settings.png" width="180" alt="Mobile Settings"> |
| Opens |

## Opened without internet

| Weather | Maps | Dialect | Mousai |
| --- | --- | --- | --- |
| <img src="../media/river/mobian-weather.png" width="180" alt="Weather"> | <img src="../media/river/mobian-maps.png" width="180" alt="Maps"> | <img src="../media/river/mobian-translator.png" width="180" alt="Dialect"> | <img src="../media/river/mobian-song-finder.png" width="180" alt="Mousai"> |
| First-start page | Window only, no map | Window only, no translation | Window only, no song |
