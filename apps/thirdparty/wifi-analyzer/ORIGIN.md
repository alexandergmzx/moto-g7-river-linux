# Where this comes from

WiFi Analyzer by Daniel Nylander: <https://github.com/yeager/wifi-analyzer>, version 0.1.38, commit
`dbc203db6088e3050e0b52ed6753f347bdfee167`, GPL-3.0-or-later.

`app.py`, `accessibility.py`, `export_helper.py`, `LICENSE`, `copyright` (from its `debian` folder), the desktop file and
the icon were added to this repository unchanged in a commit of their own; every later commit here is a change made for
River. Left out: the translations, the packaging files, the pictures, the manual page and the unused `undo_redo.py`.

## What was changed for River (2026-12-24)

- The signal in dBm comes from `iw dev wlan0 scan dump`, as the radio measured it. It needs no root. For an access point
  that is not in that list it is computed from NetworkManager's percentage and marked "≈". The old formula was wrong by
  up to 10 dB: 100 % is -40 dBm and 0 % is -100 dBm, so the slope is 0.6 dB per percent.
- It scans when it starts. "Monitor" scans every 10 seconds instead of 60, and only while the window is in use. If
  NetworkManager refuses a scan, the last list stays and the status line says so.
- An access point that disappears during a scan is left out; it no longer makes the whole scan fail.
- The page scrolls as a whole and fits 360 pixels. Long names and details wrap. A tap on a network opens its signal
  history every time, and that window has a close button.
- The channel chart has larger text, names that do not cover each other, and leaves out empty parts of the 5 GHz band.
  Each network has the same colour in the chart and in the list. The zoom with a mouse wheel is gone.
- Names in the chart are drawn with Pango, so every script shows. Control characters in a name become "�", and a name of
  only zero bytes counts as hidden.
- After a tap on the chart a line above the list says "Only channel 1, tap the chart to show all". The filter ends by
  itself when a scan finds no network on that channel.
- "Monitor" saves at most one scan a minute in the history. A scan started by hand is always saved.
- Works with libadwaita 1.5: ordinary buttons choose the band. The 6 GHz button is gone, River's radio has no such band.
- A channel is recommended only if all of its 20 MHz are allowed. Plain `MCS` in `iw` means Wi-Fi 4, not an old standard.
- The connection details come from `nmcli`, because busybox `ip` and a missing `resolvectl` left them empty.
- Errors are shown in the list. The notifications and the welcome window are gone.
- New app ID, `local.river.WifiAnalyzer`, for the desktop file and the icon.

The app contacts no server. It keeps the last 100 saved scans, with network names and addresses, in
`~/.local/share/wifi-analyzer/history.json`, readable only by the user. "Clear local history" in the menu deletes them;
removing the app does not. The links in the About window open the browser when tapped.
