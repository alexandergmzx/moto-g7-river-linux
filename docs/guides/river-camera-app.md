# A camera app for river

The Moto G7 (river) has three working cameras under Linux. This page covers the camera app
that is already installed, how to check each camera, and one other app to try if the first
one does not suit you.

**State on 2026-12-24: the installed Camera app works** on riverX12: preview, photos and video, operated by a script in
a dark room. Colours and sharpness are not judged yet. Results: [below](#first-run-2026-12-24).

## The cameras

| Camera | Sensor | Picture size today | Good to know |
| --- | --- | --- | --- |
| Main (back) | OV12A10 | 1280×720 | The driver has only this mode so far, not the full 12 megapixels. No autofocus, so it can look soft |
| Front | S5K4H7 | 3264×2448 | 8 megapixels |
| Depth (back) | S5K5E9 | 2592×1944 | 5 megapixels; a helper camera, but it takes ordinary pictures too |

- They need a kernel with the camera drivers: river29, the lab's daily kernel. On Nura's own
  kernel (`7.1.3-msm8953`) no camera appears. Check with `uname -r`.
- Your user must be in the group `video` (already done on the lab's phone; see the
  [fixes](../../devices/river/fixes/README.md)). Elsewhere: `sudo adduser user video`, then
  restart the phone.
- The sensors are mounted sideways. An app has to turn the picture; `cam` does not.
- The picture needs a moment to adjust to the light. The first frames can be plain grey.

## The installed app: Snapshot

Snapshot is GNOME's camera app and comes with the Phosh image. **In the app grid it is called
"Camera".** It takes photos and videos and reads QR codes.

| | |
| --- | --- |
| Package | `snapshot` 51.0-r0 in the v26.12 image |
| Source | [gitlab.gnome.org/GNOME/snapshot](https://gitlab.gnome.org/GNOME/snapshot) |
| How it reaches the cameras | Through PipeWire, the system's media service, and a permission prompt |
| Where photos go | `~/Pictures/Camera`, named "Photo from" plus date and time |

## First run, 2026-12-24

| Camera | Name in the app | Photo | Frame rate in `cam` | Video |
| --- | --- | --- | --- | --- |
| Front | Built-in Front Camera | 1920×1080, marked upright | 23 on average at 1920×1080, 11 at full size | not tried |
| Depth | **first** "Built-in Back Camera" | 1920×1080, marked upright | 30 at 1920×1080 | about 10 frames per second: jerky |
| Main | **second** "Built-in Back Camera" | **only 1024×576**, marked upright | 30 at 1272×720 and 1024×576 | 1024×576, about 23 frames per second: usable |

The camera permission was already given. In a dark room the preview is plain grey at first and takes a while to brighten.
The two back cameras lay on the desk, so their pictures were black: a check in daylight is still needed.

## The main camera at its full size, 2026-12-31

The driver had one small mode of 1280×720, so the app could not do better than 1024×576. The settings of the stock system for the same sensor, 4096×3072 and 2048×1536, went into a changed driver. It was loaded on riverX18 for one start only and is not installed.

| Size | Raw from the sensor | Finished in colour |
| --- | --- | --- |
| 1280×720, as before | 30 a second | 30 a second |
| 1920×1080 | made from a larger one | 30 a second |
| 2048×1536 | 30 a second | 30 a second at 2040×1536 |
| 4096×3072 | 30 a second | 7.5 a second at 4088×3072 |

The phone lay on its back camera, so there is no photo to judge yet: with the torch on, the small light that came in had the same colour balance at all sizes, which speaks for the right colour order. The other two cameras kept working. The Camera app opened the front camera; the main one in the app, focus and daylight are open.

## Check each camera in Snapshot

About five minutes, in good light.

1. Open **Camera** and allow access if it asks.
2. Point the phone at something with text on it, wait about three seconds, and press the
   shutter once.
3. Open the **Select Camera** button beside the shutter and choose the next camera. With three
   cameras it should open a list. Two of them are back cameras and their names may look alike;
   cover one lens with a finger to see which is which.
4. Repeat until each camera has taken one photo.
5. Open each photo from the app's gallery button and fill in this table:

| Camera | Preview moves | Photo saved | Right way up | Colours and sharpness |
| --- | --- | --- | --- | --- |
| Main | | | | |
| Front | | | | |
| Depth | | | | |

To look at the files on a PC, with the phone on the USB cable:

    mkdir -p captures/river/app-check
    scp 'user@172.16.42.1:Pictures/Camera/*' captures/river/app-check/
    file captures/river/app-check/*

A good file is not empty, and `file` names an image type and a size in pixels. In the repo,
`captures/` stays on your PC; look at photos for private details before sharing any.

## If a camera is missing: test without the app

This shows whether the problem is the camera or the app. Close Snapshot first, so that two
programs do not compete for a camera. On the phone, as your normal user and not with `sudo`:

    cam -l

It should list three: `camera@36` is main, `s5k4h7yx` is front, `s5k5e9` is depth. **The
numbers can change between starts**, so read them each time. If `cam` is missing, it is in the
package `libcamera-tools`.

Take 60 frames, so the light settles. Each frame overwrites the one before, so the file you get
is the last one. Replace `1` with the number from the list:

    mkdir -p /tmp/cam
    cam -c 1 -s width=1272,height=720,pixelformat=RGB888 -C60 -F/tmp/cam/main.ppm

| Camera | Size to ask for |
| --- | --- |
| Main | `width=1272,height=720` |
| Front | `width=3256,height=2448` |
| Depth | `width=2584,height=1944` |

There is no space after `-C` and `-F`. The pictures come out sideways, which is normal here.
Change the file name for each camera. The files take about 3 MB (main), 24 MB (front) and 15 MB
(depth); delete them when you are done. Messages such as "Unable to get rectangle" for the front camera are
known and harmless.

| `cam` | Snapshot | What it means |
| --- | --- | --- |
| Works | Works | Done |
| Works | No camera, or black | The app's path is the problem. Run `systemctl --user restart pipewire wireplumber`, open the app again, then consider the alternative below |
| Lists nothing | No camera | Wrong kernel, or the drivers did not start. Another app will not help |

## One alternative: Plasma Camera

Plasma Camera is made by KDE for Linux phones. It talks to the cameras directly, the same way
`cam` does, without PipeWire for the picture. So it can work where Snapshot does not. It also
turns the picture using the sensor's mounting angle.

| | |
| --- | --- |
| Package | `plasma-camera` **26.08.3-r0**, built 2026-11-16 |
| Where from | Alpine Linux v3.25, `community`: a source the v26.12 image already uses, so nothing to add |
| Source code | [invent.kde.org/plasma-mobile/plasma-camera](https://invent.kde.org/plasma-mobile/plasma-camera), GPL-3.0-or-later and BSD-3-Clause |
| Size of the app | 126 KiB to download, 346 KiB installed |
| **Size with everything it needs** | **about 74 MB to download, about 238 MB installed, 46 packages** |
| Where photos go | `~/Pictures` as `image_0001.jpg`, and so on; the settings also offer a `DCIM` folder |

**What it pulls in:** mostly Qt 6 (`qt6-qtbase`, `qt6-qtdeclarative`, `qt6-qtwayland`,
`qt6-qtmultimedia`, `qt6-qtsensors`, `qt6-qtsvg`) and KDE's building blocks (`kirigami`,
`kirigami-addons`, `breeze-icons`, `ki18n`, `kconfig` and others), plus their translations. It
does not bring in the Plasma desktop. The totals were worked out on a PC on 2026-12-18 from
the published package lists and the packages in the v26.12 image. Your phone may differ a
little, and step 2 below shows the real list.

### Install

Installing writes to the phone. Have the cable in and the battery at 3.80 V or more
(`scripts/river-battery-check.sh` from the PC), and Wi-Fi on.

1. Refresh the package lists:

       sudo apk update

2. See what would happen, without installing anything:

       sudo apk add --simulate plasma-camera

   Expect about 46 new packages. **Stop if it wants to remove something, or to change
   `linux-postmarketos-qcom-msm8953`** (the kernel package).

3. Install it:

       sudo apk add plasma-camera

It is also called "Camera" in the app grid, so you will see two with different icons. From a
terminal it is `plasma-camera`. Close Snapshot before opening it, then do the same check as
above; the button with the circular arrow changes camera. Keep the phone upright: the
[developer's notes](https://planet.kde.org/devin-lin-espidev-2025-07-07-a-libcamera-port-of-plasma-camera)
say that the preview can be turned wrongly when the screen rotates.

### Remove

    sudo apk del plasma-camera

This also removes the packages that came with it and that nothing else needs. Add `--simulate`
to see the list first. Your photos stay. Snapshot is a separate package and is not touched.

### Not verified

- That it starts, shows a picture or saves a photo on this phone.
- How it looks and how fast it is on Phosh and this phone's graphics chip.
- Video. The developer's 2025 notes say phones could not keep up with recording.
- The install and remove commands: they are standard `apk`, but were not run for this app.

## Why not the others

Looked up on 2026-12-18 in the same Alpine v3.25 list:

| App | Why not first |
| --- | --- |
| COSMIC Camera (`cosmic-ext-camera` 1.11.0) | Much smaller (3 packages, about 12 MB), but its [picture processing asks for Vulkan](https://github.com/cosmic-ext-orbit/cosmic-ext-camera/blob/v1.11.0/src/gpu/mod.rs). This phone's Adreno 506 has no Vulkan driver in Mesa, which has ["no plans to port to a5xx"](https://docs.mesa3d.org/drivers/freedreno.html). Not tried |
| Megapixels (`megapixels` 2.1.0) | Needs a settings file for each phone, and its [list](https://gitlab.com/megapixels-org/libmegapixels/-/tree/master/config) has none for river |
| Millipixels (`millipixels` 0.24.0) | Made for the Librem 5 |

## What no app can fix yet

Autofocus, the main camera's full 12 megapixels and a flash tied to the shutter are missing
below the app, in the drivers. The current state is in [device.md](../../devices/river/device.md).
