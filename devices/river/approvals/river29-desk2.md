# River29 second desk sitting (Sitting 6)

Five checks at the desk with Alexander, prepared on 2026-12-18 under the
[standing development authorization](README.md): wired network, a keyboard and a mouse
through the USB-C hub (and, if the wired network works, a saved Ethernet profile for daily
use), the volume keys in Phosh, music moving between the loudspeaker and the headphone
output, the microSD card taken out and put back while the phone runs, and his Bluetooth
keyboard paired and kept. Each check needs a cable change or a hand at the phone, so each has
its own Ready.

## What runs

Installed river29 (`7.1.3-river29-g8437cb0261ec`), no new kernel and no change on the phone
outside `/tmp/handson` and the runtime items listed per check (all undone when the round
ends), except the two things kept on purpose: the "Hub Ethernet" profile (check 1) and the
Bluetooth keyboard's pairing (check 5). Conductor: `build/handson/pc/sitting6.py` (checks in
`checks_desk2.py`); phone rounds `desk2-hub.sh`, `desk2-vol.sh`, `desk2-sound.sh`,
`desk2-sd.sh`, `desk2-btkbd.sh`, `desk2-btback.sh` with `desk2_helper.py`; analysers
`analyse_desk2_*.py`. Every round has a rehearsal mode (`DRY=1`) with no physical
step, whose analyser must say "no action seen".

## 1. Wired network, keyboard and mouse through the hub

New compared with the [OTG record](river29-otg-host.md): the hub's network port carries a
network cable from the router, and a wired USB keyboard and a wired USB mouse may take turns
in its one USB port (the window asks about each). The phone powers
the hub from its battery, as in that record; the power-delivery port stays empty (taking
power while host is a later, separate step).

- Limits as in the OTG record: battery guard running and V_est at least 3.85 V at the start,
  PC cable out, control over Wi-Fi SSH, at most 5 minutes with the hub in (the round stops
  itself 270 s after the first cue). The "pull the hub" cue comes at most 225 s after the
  first cue, so the 30 s allowed for pulling it end by 255 s: the waits after the network
  part (keyboard up to 30 s, mouse swap up to 30 s, mouse use up to 15 s) go on as soon as
  their event is seen, are cut to the time left, and a turn with too little time left is
  skipped and marked. Worst case with every network wait at its limit (adapter 60 s, link
  15 s, DHCP 40 s, ping about 10 s, download 40 s: about 170 s), the keyboard turn still fits
  and the mouse turn is skipped; in a normal run (hub in and network done within about 40 s)
  both fit and the hub is out after about 1.5-2 minutes.
- Wired profile: an in-memory NetworkManager profile (`save no`) made before the hub goes in,
  matching only interfaces named `en*` or `eth*` (never the USB gadget `usb0` or `wlan0`):
  DHCP, route metric 2000 (above Wi-Fi's), IPv6 off, no DNS from the wired side. The PC's SSH
  therefore stays on Wi-Fi; ping and the download bind to the wired interface. The adapter's
  interface answers ARP only for its own address (`arp_ignore=1`, `arp_announce=2`, set on
  that interface alone and gone with it), so the router never maps the phone's Wi-Fi address
  to the wired port.
- Measured: driver (`r8152`, `ax88179_178a`, `cdc_ether` or `cdc_ncm`, modules in river29),
  link, DHCP address, 5 pings to the gateway through the wired port, a 4 MB download through
  it from a public speed-test address, the route to the PC every second, battery current.
- Keyboard (only if Alexander has one): a USB keyboard needs no setup on Nura (plugged in, it
  works), so this part only shows that it does: he types `river` and Enter. Only input devices on a
  USB host bus with letter keys are opened, and they are grabbed, so Phosh never receives the
  typing; no other input device is read.
- Mouse (Alexander, 2026-12-18: "yes, add the usb mouse turn too"; only if he has one): with
  a keyboard, at a cue he pulls the keyboard out of the hub and plugs the mouse in; without
  one, the mouse is in the hub from the start. At the next cue he moves it and clicks the
  left button once. Only an input device that appears after the mouse reader starts, sits
  under the hub's USB device (the one the network adapter hangs from), has relative X/Y
  movement and a left button and no letter keys, is opened; it is grabbed, so a click never
  reaches Phosh. Movement events and left presses are counted; other buttons are only
  counted; no key codes are stored and no other device is opened or logged. Its result is a
  separate line (PASS, NOT PASSED or skipped), like the keyboard's, outside the Ethernet
  verdict.
- Extra stop conditions: the route to the PC leaves `wlan0`, or the wired profile becomes
  active on anything but the USB adapter (the profile is taken down at once, then the usual
  3-buzz stop).
- Restore: the wired profile and any other new Ethernet profile are deleted; the Ethernet
  profile list and the routes (`usb0` aside) are compared with the start. Deleting a profile
  that NetworkManager made by itself would put that adapter in its no-auto-default list (it
  then waits for a profile before using DHCP on it); the round records it if it happens. That
  list only stops NetworkManager from making its own default profile: the kept profile below
  still connects the adapter.
- Kept on purpose: the "Hub Ethernet" profile. Alexander asked on 2026-12-18 for Ethernet set
  up for daily use ("you are also setting up the ethernet part right?") and was told a
  permanent profile would be saved after a passed test. So, only if the wired test passed
  (link up, a DHCP address, at least 3 of 5 gateway pings and at least 1 MB downloaded through
  the wire), no stop condition came, the hub is out with the PC's 5 V back, and it is not a
  rehearsal, the clean-up saves a NetworkManager profile "Hub Ethernet" to disk: Ethernet,
  connect automatically, priority 0, IPv4 and IPv6 automatic, route metric left to
  NetworkManager's default, and matching only interfaces named `en*` or `eth*` (never the USB
  gadget `usb0`). It is made after the test profile is deleted and the hub is out, so it is
  not activated now (the round checks that it has no device two seconds later, else deletes
  it); its UUID is in the marks and its settings in `kept-profile.txt`. If a profile of that
  name exists already, it is left as it is. The analyser reports it on its own line
  (created, already there, or not created and why).
- While "Hub Ethernet" is active (hub with a network cable plugged in), its default route
  (metric about 100) wins over Wi-Fi's (600), like a laptop's cable, and the wired port also
  gets a route to the local network, so the phone may answer the PC over the cable instead of
  Wi-Fi. Any later Wi-Fi-controlled test with the hub must account for that. This round
  does: (1) a "Hub Ethernet" that exists at the start has its autoconnect switched off in
  memory only (`nmcli connection modify --temporary`) for the round, so the test profile
  (metric 2000) is the only profile that can take the adapter; the clean-up reloads it from
  its file and checks that autoconnect is back on; (2) even without that, the test profile's
  autoconnect priority 50 outranks its 0, and the round refuses if it has 50 or more; (3) a
  new stop condition: "Hub Ethernet" active during the round (taken down at once, 3 buzzes);
  (4) the route to the PC is still checked every second. A newly made profile does not exist
  during the test at all: it is made only after the test profile is gone and the hub is out.
- To undo it later: Phosh's network settings (forget the wired profile), or
  `nmcli connection delete "Hub Ethernet"`.

### Retry of check 1 (Sitting 8, `build/handson/pc/sitting8.py`)

Why the Sitting 6 run did not pass: the round read the gateway from nmcli's DHCP4 option
list with a pattern that also matched `requested_routers = 1`, so it pinged `1` (0.0.0.1),
not the gateway. The download, bound to the wired port, failed with "Host is unreachable"
after 3.3 s, the time the kernel takes to give up on ARP: the gateway's ARP on the wired
port got no answer that reached the kernel. The capture also showed no prefix route on the
wired port (only its default route, metric 22000: most likely 2000 plus NetworkManager's
20000 penalty while its connectivity check fails; the retry records the port's connectivity
state). The wired address differed from the Wi-Fi one, so a shared DHCP lease is ruled out.
`rtl8153b-2.fw` is an optional patch: `r8152` goes on without it.

Same procedure, limits, stop conditions and kept-profile rule as above; the keyboard and
mouse turns stay optional (answer no to skip them). Changes:
- The gateway comes from the wired port's default route.
- Diagnostics (in the results folder only; marks and analysis carry labels, not addresses):
  addresses, all routes, `ip route get` of the gateway through the wired port and of the PC,
  neighbour tables, interface counters, `rp_filter`/`arp_*` values, NetworkManager's view and
  journal, `ip monitor` of routes, addresses and neighbours, and a 3 s raw ARP probe of the
  gateway (an `AF_PACKET` socket on the wired port, counting the frames it receives by type).
- From the start of the wired part: `rp_filter=2` on the wired port (gone with it), and
  `arp_ignore=1`, `arp_announce=2` on `wlan0` for the round (with two ports on one subnet,
  `wlan0` would otherwise answer ARP for the wired address; it still answers for its own,
  so the PC's SSH is unchanged), written back and checked in the clean-up.
- Only if the first gateway ping fails: the wired port's prefix route if missing (metric
  2000, above Wi-Fi's 600; the route to the PC is checked at once and the route taken back if
  it moved), a second raw probe in promiscuous mode (scoped to that socket), promiscuous mode
  on the port if only that probe got the gateway's answer, a neighbour flush on the port, and
  a second ping. A pass that needed the prefix route or promiscuous mode is marked "with
  workaround" and does not create "Hub Ethernet".

## 2. Volume keys in Phosh

PC cable in. The screen is turned on if it was dark; the default sink starts at 50 %. At the
cues he presses Volume Up 3 times, then Volume Down 3 times. Key events of `gpio-keys` and
`pm8941_resin` only (no grab) and the sink volume at 2 Hz are recorded. Pass: three presses of
each key reach the kernel and the volume rises, then falls. Restore: volume, mute, profile,
default sink and panel state. The sheet warns: never both volume keys together, never hold
one while the phone restarts.

## 3. Music: loudspeaker and headphone output

PC cable in, 3.5 mm cable to the PC line-in. One synthesised music-like stream (no recording)
plays to the default sink while the card profile is switched under it, as Phosh's sound
settings do: Headphones (6 s), Speaker (12 s), Headphones (8 s). Peak -14 dBFS, headphone
sink 80 % (raw HPOUT1 at most 120), speaker sink 100 % inside the kernel caps; -14 dBFS at the
caps was clean on 2026-12-12. The PC records its line-in; Alexander only says whether he heard
the speaker. Pass: music at the line-in in both headphone phases and not in the speaker phase,
the stream followed both switches, he heard the speaker. Restore: speaker and headphone sink
volumes, profile, default sink.

## 4. microSD out and back in

PC cable in. The card holds the Debian test root and is never mounted on Nura; the round
refuses if the card or a partition is mounted or used as swap. The card is found by its
type, not its number. Raw 16 MiB read before (hash), tray out and card off at a cue, card
back and tray in at the next, raw 16 MiB read after; both reads only, never a mount or a
write. A udev rule in `/run` keeps udisks off the card for the round, so nothing mounts it
when it comes back. The SIM shares the tray and stays on it; the modem's state and SIM path
(no identifiers) are recorded before and after. Pass: the kernel drops the card, sees it again,
and the second read matches the first.

## 5. Bluetooth keyboard, paired and kept

Alexander asked on 2026-12-18: "I would love to also setup an otg usb keyboard and a bluetooth
one too". Unlike the Bluetooth audio check of Sitting 3 (`bluetooth.sh`), which removed
its pairing, this check leaves the keyboard **paired and trusted on purpose**: the point is a
keyboard he can use every day. PC cable in; two parts, each with its own Ready.

- Before the check the window asks for the keyboard's name as his other phone or PC shows it
  (or "unknown"), and tells him to unpair it there or switch Bluetooth off there.
- Part 1 (`desk2-btkbd.sh`): at the first cue he switches the keyboard on in pairing mode. One
  `bluetoothctl` with an agent (KeyboardDisplay) scans for up to 60 s. Only one device is
  picked: a unique name match (a keyboard, or a device that does not yet say what it is), or,
  without a name or after 15 s, a unique new keyboard-type device that is not paired. Devices
  that say they are something else, and every device paired before the round, are never
  paired, trusted or removed (a keyboard he paired before is only trusted if needed and
  connected). A passkey or PIN that BlueZ asks him to type is shown in the window and spoken
  by the PC; a PIN the phone must enter is a random 6-digit number; confirmations are answered
  yes, but only from the round's own `pair` to the end of its `connect`. Any request before or
  after that (another device trying to pair) is answered no. Each request is answered once,
  although `bluetoothctl` redraws an open prompt after every other line. A "Failed to pair"
  ends an attempt at once; up to 4 attempts, the last one ending about 170 s after the cue.
  Then trust, connect, and a wait for an input device whose `uniq` is the keyboard's address. He types `river` and Enter: only that keyboard's input device is opened, and it is
  grabbed, so Phosh never gets the typing; the reader stores only press counts and whether
  `river` and Enter matched, never key codes. Alexander's keyboard also has a touchpad
  ("the keyboard also has a touch mouse", 2026-12-18): if a pointer input device with the
  keyboard's address appears, at a cue he moves a finger across it, then taps once (or presses
  its left button), up to 10 s, on as soon as both are seen. Only the input devices with the
  keyboard's address are read, and the touchpad is grabbed too, so a tap never clicks on the
  phone's screen. Counted from the cue: position events (relative or absolute) and a click (a
  left button press and release) or a tap (a touch of at most 0.4 s with little movement);
  no codes are stored. Its result is a separate line (PASS, NOT PASSED or not present), not
  part of the pairing verdict. The passkey and PIN handling is unchanged.
- Part 2 (`desk2-btback.sh`, read-only): he switches the keyboard off, then on; the phone
  should see it drop and come back by itself (connected, input device present) within 30 s.
- Kept: the pairing, the trust, the connection, and the keyboard's address in
  `/tmp/handson/.btkbd-addr` (root, 0600, RAM) for part 2. If the adapter had to be switched
  on, it stays on when the keyboard is kept (the keyboard needs it), else it goes back off.
- Undone: discovery off, `bluetoothctl` closed (the agent goes with it). If pairing fails, only
  an entry that this round paired, bonded or trusted halfway is removed; an entry that had any
  of these before the round is left as it was. A real part 1 first deletes an old
  `/tmp/handson/.btkbd-addr`, so part 2 only checks the keyboard of the same run. The earlier
  pairings are compared before and after (pairing and trust).
- The marks hold neither the keyboard's address nor its name. The round folder does
  (`btctl.txt`, `devices-*.tsv`, `.addr`, `info-connected.txt`): result folders are git-ignored,
  and any log taken from them goes through `scripts/redact.sh` first.
- The pairing and trust are stored by BlueZ under `/var/lib/bluetooth` and survive a reboot;
  whether Bluetooth itself is on after a reboot depends on BlueZ's `AutoEnable` and the saved
  rfkill state (the probe records `main.conf`).
- To undo the setup later: Phosh's Bluetooth settings (forget the device), or
  `bluetoothctl remove` with its address.
- Pass (part 1): paired, trusted and connected at the end, a keyboard input device with its
  address, `river` and Enter matched, earlier pairings unchanged, discovery off. Pass (part 2):
  it dropped at "off" and came back by itself within 30 s of "on".

## Not in this sitting

Suspend while unplugged with sound playing, a cold boot, the bad-dtb drill and the compass
(magnet-free place needed) are separate later steps.

## Way back

Every change above lives in RAM (`/run`, NetworkManager's in-memory profile, PulseAudio
state, the input grab), except two things stored on purpose: the "Hub Ethernet" profile of
check 1 (NetworkManager, only after a passed wired test) and the Bluetooth keyboard's pairing
and trust in check 5 (BlueZ). A round that dies leaves at most runtime items (the in-memory
profile, the udev rules in `/run`, a changed sink volume, an existing "Hub Ethernet" with
autoconnect off in memory); a reboot clears them, the sink volume aside.
The hub round's stop loop repeats 3 buzzes until the phone's 5 V output is off.

## Rehearsal

Hands-free rehearsals (`DRY=1`) of the rounds on river29 passed on 2026-12-18. They found
three bugs, fixed before the real rounds: the PC's SSH over Wi-Fi now retries a dropped
connection; the SD round now handles a card the desktop has automounted; and a `grep -f` that
BusyBox's `grep` does not handle like GNU's was replaced.

## Outcome

Sitting 6, 2026-12-18, river29
([log](../logs/2026-12-18-unplugged-and-handson.txt), "Sitting 6").

1. **Hub: keyboard PASS, mouse PASS, Ethernet not passed.** The adapter bound to `r8152`
   (RTL8153B), link up at 1000 full duplex, and the test profile got a DHCP address and a
   gateway. The download bound to the wired port failed after 3.3 s with "host unreachable"
   (`EHOSTUNREACH`, which usually means no ARP answer from the gateway); the cause is under
   investigation. The "0 of 5 gateway pings" says nothing about the gateway: the round read
   the gateway from the DHCP options with a pattern that also matched `requested_routers = 1`,
   so it pinged `0.0.0.1` (pattern fixed after the sitting). The route to the PC
   stayed on Wi-Fi throughout. The USB keyboard typed `river` and Enter; the USB mouse gave
   879 movement events and a left click. With Ethernet, keyboard and mouse the hub drew up to
   about 920 mA from the battery (median 586 mA), near the 1 A limit. PC 5 V back with the
   regulator off and roles sink/device 20.4 s after the pull cue; test profile deleted,
   Ethernet profiles and routes as before.
2. **Volume keys PASS.** Three Volume Up presses raised the volume from 50 % to 68 % in three
   steps, three Volume Down presses brought it back; the volume moved about 0.5 s after a
   press. Volume, profile and sink restored.
3. **Music PASS.** The stream followed both switches; at the line-in the music was there in
   both headphone phases and absent in the speaker phase; Alexander heard the speaker.
4. **microSD PASS.** The card left at the cue, was absent about 24 s and came back as UHS-I
   SDR104; the 16 MiB read after matched the read before. The desktop had automounted the
   card before the round; the round unmounted it and left it unmounted.
5. **Bluetooth keyboard: paired, trusted and kept; typing and touchpad PASS.** Part 1 found
   the keyboard by name after 11 s, paired on the first attempt, trusted and connected it,
   but no input device for it appeared within 20 s (verdict "not passed"; the round's normal
   fetch failed on a root-only file, so its captures were fetched by hand). Part 2 (off, then
   on): the input device came after the off/on, and it reconnected by itself in 13 s (PASS).
   A retry of typing and touchpad on the kept keyboard: `river` and Enter seen (PASS);
   touchpad 173 movement events and a click (PASS; a tap and a click both arrive as
   `BTN_LEFT`). The keyboard's input device went away for 3.7 s at the start of the retry
   and came back by itself.
   Earlier pairings unchanged, discovery off.

Kept items now in place: the Bluetooth keyboard's pairing and trust (BlueZ, survives a
reboot). **The "Hub Ethernet" profile was not created**, because the wired test did not pass
(the round recorded "gateway ping 0 of 5", see check 1); it waited for the Ethernet retry.

The retry the same day (wired network only, gateway read from the route table, wired
diagnosis on): **Ethernet works.** Gateway ping 5 of 5, a 4 MB download through the wired port
in 0.42 s (about 74 Mbit/s), NetworkManager connectivity "full", the route to the PC on Wi-Fi
throughout, hub draw median 557 mA (peak 894 mA). The first run's failure came from the round
itself: it pinged `0.0.0.1`; with the address routing penalised its download also failed. The
kept **"Hub Ethernet" profile was created** after the pass (saved to disk, not active, autoconnect
when the hub with a cable is plugged in), and every test change was restored.
