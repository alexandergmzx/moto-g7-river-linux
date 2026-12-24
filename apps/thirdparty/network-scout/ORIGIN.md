# Where this comes from

Network Scout, by shatyrko: <https://github.com/shatyrko/network-scout>, commit
`cc1274e9b06d1cbaed8794124cf70505db36f0c8` (2026-10-13), MIT.

This folder has the changed files only. The originals (`network-scout`, `LICENSE`, `dev.alecsh.NetworkScout.desktop` and
`.svg`) are in the project's repository at that commit. The archive used here has the SHA-256
`a750c7dea2fa33ff753749b59b288c9f1078990333cfe5add77904299121b9bf`. Left out: `README.md`, which describes the full desktop app, the
screenshots and the install scripts.

## What was changed for River (2026-12-24)

Removed from the program, not only hidden:

- the firewall page, the Bluetooth page, open ports of this computer, the router login, and everything that asked for
  admin rights;
- sleep, restart and shut down over SSH, Wake-on-LAN, SSH and Telnet;
- the wide table, folders, rules, monitoring, sounds, web calls, export, colour themes, custom scan ranges, saved
  device data. The app now saves nothing.

New or different:

- A phone window: a list with name, address and maker. A tap on a device opens the tools for it.
  `network-scout --tools [ADDRESS]` opens only the tools. The tools' options stand below each other and fit 360 px.
- A scan starts only with the button. It covers the network the phone is on, Wi-Fi first, never mobile data or a VPN,
  and at most the /24 around the phone's own address (it was up to 4096 addresses). At most 16 probes at a time.
- Devices that ignore ping are found in the neighbour table, without knocking on ports. The app waits until the kernel
  has checked old entries, so a device that left is not listed.
- The port scan refuses addresses outside that same range.
- `ip` output is read as text, because BusyBox `ip` has no JSON. DNS lookup uses BusyBox `nslookup` instead of
  `resolvectl`; the CAA type is gone, BusyBox does not know it.
- Traceroute is done by the app with ping sockets, so `tracepath` is not needed and no root.
- Ping shows a lost packet as lost. It times TCP connections only if the device never answered the first ping.
- Without a network the tools and the scan say so. Before, every port looked open and ping showed answers of 0.0 ms,
  because the error of a connection that could not start was not read. DNS lookup and whois also say when a server
  could not be asked.
- Traceroute says when the phone finds neither the address nor a router. The kernel reports that as if the phone itself were
  a router on the way.
- Without `py3-cairo` ping shows its numbers and no graph.
- A device description (UPnP) is read only from the device that announced it.
- New app ID, `local.river.NetworkScout`, for the desktop file and the icon.

## What it needs

Needed: `python3`, `py3-gobject3`, `gtk4.0`, `libadwaita`, BusyBox, and `net.ipv4.ping_group_range` open for the user.
Optional: `py3-cairo` (the ping graph), `hwdata-net` (maker names, 8 MB installed), `avahi-tools` with
the Avahi service (Bonjour names), Samba's `nmblookup` (Windows names), `nmcli` (the network's name).
