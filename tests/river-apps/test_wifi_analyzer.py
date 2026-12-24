#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The WiFi analyzer with a made-up NetworkManager and made-up iw and nmcli, on a hidden display.

No real scan, no window on this desktop. Usage: test_wifi_analyzer.py [FOLDER for screenshots]
Needs weston, dbus-run-session and the GTK 4 and libadwaita typelibs (installed, or in build/river-apps/gi).
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest import mock

HERE = Path(__file__).resolve()
ROOT = HERE.parents[2]
sys.dont_write_bytecode = True


def outside():
    """Start a headless weston and run this file again inside it."""
    gi_dir = ROOT / "build/river-apps/gi/root/usr/lib/x86_64-linux-gnu/girepository-1.0"
    env = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "WAYLAND_DISPLAY", "PULSE_SERVER")}
    if gi_dir.is_dir():
        env["GI_TYPELIB_PATH"] = str(gi_dir)
    probe = "import gi, cairo; gi.require_version('Gtk','4.0'); gi.require_version('Adw','1')"
    missing = [t for t in ("weston", "dbus-run-session") if not shutil.which(t)]
    if missing or subprocess.run([sys.executable, "-c", probe], env=env, capture_output=True).returncode:
        print("wifi analyzer: SKIPPED, needs", ", ".join(missing) or "the GTK 4 typelibs and pycairo")
        return 0
    with tempfile.TemporaryDirectory() as t:
        out = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(t)
        out.mkdir(parents=True, exist_ok=True)
        for d in ("run", "data", "config"):
            Path(t, d).mkdir(mode=0o700)
        env |= {"XDG_RUNTIME_DIR": f"{t}/run", "XDG_DATA_HOME": f"{t}/data", "XDG_CONFIG_HOME": f"{t}/config",
                "GSK_RENDERER": "cairo", "GDK_BACKEND": "wayland", "GSETTINGS_BACKEND": "memory",
                "GTK_A11Y": "none",
                "RIVER_WIFI_SHOTS": str(out), "LC_ALL": "C.UTF-8"}
        # A bus of its own that starts no desktop service
        Path(t, "bus.conf").write_text(f"""<busconfig><type>session</type><listen>unix:dir={t}/run</listen>
            <policy context="default"><allow send_destination="*" eavesdrop="true"/><allow eavesdrop="true"/>
            <allow own="*"/></policy></busconfig>""")
        weston = subprocess.Popen(
            ["weston", "--backend=headless", "--socket=hidden", "--width=1200", "--height=1200", "--idle-time=0",
             "--no-config"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            end = time.monotonic() + 10
            while not Path(t, "run/hidden").exists() and time.monotonic() < end:
                time.sleep(0.05)
            return subprocess.run(["dbus-run-session", f"--config-file={t}/bus.conf", "--", sys.executable, HERE],
                                  env=env | {"WAYLAND_DISPLAY": "hidden"}, timeout=90).returncode
        finally:
            weston.terminate()
            weston.wait()


if "RIVER_WIFI_SHOTS" not in os.environ:
    sys.exit(outside())

OUT = Path(os.environ["RIVER_WIFI_SHOTS"])
sys.path.insert(0, str(ROOT / "apps/thirdparty/wifi-analyzer"))
import app  # noqa: E402
import cairo  # noqa: E402
from gi.repository import GLib, Graphene, Gtk  # noqa: E402

PSK, SAE = 0x100, 0x400
# name, address, MHz, percent, RSN flags, width
AIR = [
    ("Home", "02:00:00:00:00:01", 2437, 80, PSK, 20),
    ("Home", "02:00:00:00:00:02", 5180, 65, PSK | SAE, 80),
    ("A very long network name of 32 ch", "02:00:00:00:00:03", 2412, 55, PSK, 40),
    ("Neighbour", "02:00:00:00:00:04", 2437, 40, PSK, 20),
    ("Cafe", "02:00:00:00:00:05", 2462, 30, 0, 20),
    ("", "02:00:00:00:00:06", 2462, 20, PSK, 20),
    ("Printer", "02:00:00:00:00:07", 2427, 10, PSK, 20),
    ("Office", "02:00:00:00:00:08", 5745, 45, PSK, 40),
    ("Radar", "02:00:00:00:00:09", 5500, 25, PSK, 20),
    ("Meeting", "02:00:00:00:00:0a", 5220, 35, PSK, 20),
]
DUMP = """BSS 02:00:00:00:00:01(on wlan0) -- associated
\tlast seen: 12.345s [boottime]
\tfreq: 2437.0
\tsignal: -47.00 dBm
BSS 02:00:00:00:00:02(on wlan0)
\tfreq: 5180
\tsignal: -61.50 dBm
BSS 02:00:00:00:00:04(on wlan0)
\tfreq: 2412
\tsignal: -90.00 dBm
BSS 02:00:00:00:00:05(on wlan0)
\tfreq: 2462
\tsignal: 60/100
"""
NMCLI = """IP4.ADDRESS[1]:192.0.2.15/24
IP4.GATEWAY:192.0.2.1
IP4.DNS[1]:192.0.2.53
IP6.ADDRESS[1]:2001:db8::15/64
IP6.GATEWAY:
"""
state = {"last": 1000, "refuse": False, "device": True, "air": AIR, "gone": ()}
commands = []


def run(command, **_kw):
    commands.append(command)
    text = {"scan": DUMP, "link": "\ttx bitrate: 72.2 MBit/s MCS 7\n", "reg":
            "country 00: DFS-UNSET\n\t(2402 - 2472 @ 40), (N/A, 20), (N/A)\n\t(5170 - 5250 @ 80), (N/A, 20), (N/A)\n",
            "info": "\tchannel 6 (2437 MHz), width: 20 MHz\n"}
    if command[0] == "nmcli":
        return SimpleNamespace(stdout=NMCLI, returncode=0)
    kind = command[1] if command[1] == "reg" else command[3] if len(command) > 3 else ""
    return SimpleNamespace(stdout=text[kind], returncode=0)


class Bus:
    """The few NetworkManager calls the app makes."""
    def __init__(self, path):
        self.path = path

    @classmethod
    def new_for_bus_sync(cls, _bus, _flags, _info, _name, path, _iface, _cancel):
        return cls(path)

    def call_sync(self, method, args, *_rest):
        args = args.unpack() if args else ()
        if method == "GetDevices":
            return GLib.Variant("(ao)", (["/wifi"] if state["device"] else [],))
        if method == "RequestScan":
            if state["refuse"]:
                raise GLib.Error("Scanning not allowed")
            state["last"] += 5
            return GLib.Variant("()", ())
        if method == "GetAllAccessPoints":
            return GLib.Variant("(ao)", ([f"/ap/{i}" for i in range(len(state["air"]))],))
        if method.rsplit(".", 1)[-1] == "Get":
            value = {"DeviceType": GLib.Variant("u", 2), "Interface": GLib.Variant("s", "wlan0"),
                     "ActiveAccessPoint": GLib.Variant("o", "/ap/0"), "LastScan": GLib.Variant("x", state["last"])}
            return GLib.Variant("(v)", (value[args[1]],))
        number = int(self.path.rsplit("/", 1)[1])
        if number in state["gone"]:
            raise GLib.Error("No such object path")
        name, bssid, freq, percent, rsn, width = state["air"][number]
        return GLib.Variant("(a{sv})", ({
            "Ssid": GLib.Variant("ay", name.encode()), "HwAddress": GLib.Variant("s", bssid.upper()),
            "Frequency": GLib.Variant("u", freq), "Strength": GLib.Variant("y", percent),
            "RsnFlags": GLib.Variant("u", rsn), "Bandwidth": GLib.Variant("u", width)},))


class Numbers(unittest.TestCase):
    def test_percent(self):
        self.assertEqual([app.dbm_from_percent(p) for p in (0, 50, 75, 100, 150)], [-100, -70, -55, -40, -40])

    def test_scan_dump(self):
        self.assertEqual(app.parse_iw_scan_signals(DUMP), {
            ("02:00:00:00:00:01", 2437): -47, ("02:00:00:00:00:02", 5180): -62, ("02:00:00:00:00:04", 2412): -90})
        self.assertEqual(app.parse_iw_scan_signals(""), {})

    def test_missing_program(self):
        with mock.patch.object(app.subprocess, "run", side_effect=FileNotFoundError):
            self.assertEqual(app.command_output(["iw"]), "")

    def test_scan(self):
        nets = app.scan_networks_dbus()
        self.assertNotIn("error_message", nets[0], nets[0])
        nets = {n["bssid"][-2:]: n for n in nets}
        self.assertEqual((nets["01"]["dbm"], nets["01"]["dbm_source"]), (-47, "measured"))
        # iw has another channel for this one, so the percentage counts
        self.assertEqual((nets["04"]["dbm"], nets["04"]["dbm_source"]), (-76, "estimated"))
        self.assertEqual((nets["05"]["dbm"], nets["05"]["dbm_source"]), (-82, "estimated"))
        self.assertTrue(nets["01"]["connected"] and nets["01"]["fresh"])
        with mock.patch.dict(state, refuse=True):
            nets = app.scan_networks_dbus()
        self.assertEqual((len(nets), nets[0]["fresh"]), (len(AIR), False))
        with mock.patch.dict(state, device=False):
            self.assertEqual(app.scan_networks_dbus()[0]["error_code"], "no-device")

    def test_access_point_gone(self):
        with mock.patch.dict(state, gone=(2,)):
            nets = app.scan_networks_dbus()
        self.assertEqual([n["bssid"] for n in nets], [ap[1].upper() for ap in AIR if ap != AIR[2]])

    def test_strange_names(self):
        air = [(name, f"02:00:00:00:01:0{i}", 2437, 60 - 20 * i, PSK, 20)
               for i, name in enumerate(("a\0b\nc\x85", "\0\0\0"))]
        with mock.patch.dict(state, air=air):
            nets = app.scan_networks_dbus()
        self.assertEqual([n["ssid"] for n in nets], ["a\ufffdb\ufffdc\ufffd", "<Hidden>"])
        for net in nets:
            app.NetworkRow(net)
        drawn(nets)

    def test_other_scripts(self):
        # Without a font for them, all missing letters are the same box
        net = dict(app.scan_networks_dbus()[0])
        one, other = (drawn([net | {"ssid": name}]) for name in ("\u65e5\u672c", "\u6f22\u5b57"))
        self.assertFalse(one == other, "both names look the same")

    def test_names_apart(self):
        net, places = app.scan_networks_dbus()[0], []
        show = app.PangoCairo.show_layout_line

        def note(cr, text):
            places.append((*cr.get_current_point(), text.get_pixel_extents()[1].width))
            show(cr, text)
        with mock.patch.object(app.PangoCairo, "show_layout_line", note):
            drawn([net | {"ssid": f"Network {i}", "dbm": -50 - i} for i in range(6)])
        self.assertEqual(len(places), 3, "names without room are left out")
        for i, (x, y, size) in enumerate(places):
            for other_x, other_y, other_size in places[:i]:
                self.assertTrue(abs(y - other_y) >= 14 or x + size < other_x or other_x + other_size < x, places)

    def test_recommendation(self):
        nets = app.scan_networks_dbus()
        ranked = [channel for channel, _score in app.recommend_channels(nets, "2.4 GHz", [(2402, 2472, "")])]
        self.assertEqual(sorted(ranked), list(range(1, 12)), "12 and 13 reach past 2472 MHz")

    def test_connection_details(self):
        self.assertEqual(app.connection_diagnostics(), {
            "gateway": "192.0.2.1", "dns_servers": ["192.0.2.53"],
            "ip_addresses": ["192.0.2.15/24", "2001:db8::15/64"], "link_rates": ["72.2 MBit/s MCS 7"]})

    def test_segments(self):
        self.assertEqual(app.chart_segments("5 GHz", {36, 161}), [(32, 68), (145, 181)])
        self.assertEqual(app.chart_segments("5 GHz", set()), [(32, 68)])
        self.assertEqual(app.chart_segments("5 GHz", {144}), [(96, 148)])


def drawn(nets):
    """The channel chart's pixels."""
    chart = app.ChannelDrawingArea()
    chart.set_networks(nets)
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 500, 280)
    chart._draw(chart, cairo.Context(surface), 500, 280)
    surface.flush()
    return bytes(surface.get_data())


def saved():
    return len(json.loads(Path(app._history_path()).read_text()))


def shot(win, name):
    w, h = win.get_width(), win.get_height()
    snap = Gtk.Snapshot()
    Gtk.WidgetPaintable.new(win).snapshot(snap, w, h)
    win.get_renderer().render_texture(snap.to_node(), Graphene.Rect().init(0, 0, w, h)).save_to_png(
        str(OUT / f"{name}.png"))


def rows(win):
    found, row = [], win.listbox.get_first_child()
    while row:
        if isinstance(row, app.NetworkRow):
            found.append(row)
        row = row.get_next_sibling()
    return found


def expander(widget):
    while widget and not (isinstance(widget, Gtk.Expander) and widget.get_label() == "Filters and profile"):
        widget = widget.get_next_sibling()
    return widget


class Window(unittest.TestCase):
    def test_window(self):
        self.maxDiff = None
        a, failure = app.WifiAnalyzerApp(), []

        def begin(_app):
            steps = self.walk(a, a.props.active_window)

            def step():
                try:
                    GLib.timeout_add(next(steps), step)
                except StopIteration:
                    a.quit()
                except Exception:  # noqa: BLE001
                    import traceback
                    failure.append(traceback.format_exc())
                    a.quit()
                return False
            step()
        a.connect_after("activate", begin)
        a.run(None)
        self.assertEqual("".join(failure), "")

    def walk(self, a, win):
        """Each yield is a wait in milliseconds."""
        win.set_default_size(540, 1135)
        self.assertTrue(win._scanning, "it scans at the start")
        self.assertEqual(win.list_placeholder.get_label(), "Scanning...")
        yield 900
        self.assertEqual([r.net["bssid"][-2:] for r in rows(win)], ["01", "03", "04", "05", "06", "07"])
        self.assertIn("Found 10 networks", win.statusbar.get_label())
        self.assertTrue(win.refresh_button.get_sensitive())
        shot(win, "1-24ghz")
        # a tap on the chart filters by channel, a second one shows all again
        chart = win.channel_chart
        low, high, x0, x1 = chart._plot_segments(chart.get_width())[0]
        chart._on_click(None, 1, x0 + (11 - low) / (high - low) * (x1 - x0) + 4, 100)
        self.assertEqual([r.net["channel"] for r in rows(win)], [11, 11])
        yield 200
        self.assertTrue(win.channel_note.get_mapped())
        self.assertEqual(win.channel_note.get_label(), "Only channel 11, tap the chart to show all")
        shot(win, "1b-one-channel")
        chart._on_click(None, 1, 200, 100)
        self.assertEqual(len(rows(win)), 6)
        self.assertFalse(win.channel_note.get_visible())
        # also when another filter left the chart empty
        win._select_channel(11)
        win.signal_threshold.set_value(0)
        self.assertFalse(rows(win))
        chart._on_click(None, 1, 200, 100)
        win.signal_threshold.set_value(-100)
        self.assertEqual(len(rows(win)), 6)
        # the filter stays while the channel is in use and ends when it is not
        win._select_channel(11)
        win._scan()
        yield 600
        self.assertEqual([r.net["channel"] for r in rows(win)], [11, 11])
        with mock.patch.dict(state, gone=(4, 5)):
            win._scan()
            yield 600
        self.assertEqual([r.net["bssid"][-2:] for r in rows(win)], ["01", "03", "04", "07"])
        self.assertFalse(win.channel_note.get_visible())
        win._scan()
        yield 600
        win.band_buttons["5 GHz"].set_active(True)
        yield 300
        self.assertEqual([r.net["channel"] for r in rows(win)], [36, 149, 44, 100])
        shot(win, "2-5ghz")
        # history opens on every tap
        for _ in range(2):
            rows(win)[0].activate()
            yield 600
            self.assertIsNotNone(win.get_visible_dialog())
            shot(win, "3-history")
            win.get_visible_dialog().force_close()
            yield 500
        win._show_connection_diagnostics()
        yield 700
        self.assertIn("192.0.2.1", win.get_visible_dialog().get_body())
        shot(win, "4-connection")
        win.get_visible_dialog().force_close()
        yield 400
        # monitoring scans only while the window is in use
        with mock.patch.object(app, "MONITOR_SECONDS", 1), mock.patch.object(win, "_in_use", lambda: False):
            win.monitor_button.set_active(True)
            yield 500
            before, count = state["last"], saved()
            yield 1500
            self.assertEqual(state["last"], before)
            win._in_use = lambda: True
            yield 1500
            self.assertGreater(state["last"], before)
            # it saves once a minute, a scan by hand is always saved
            self.assertEqual(saved(), count)
            win._history_saved_at -= 60
            before = state["last"]
            yield 2800
            self.assertGreaterEqual(state["last"], before + 10)
            self.assertEqual(saved(), count + 1)
            win._scan()
            yield 600
            self.assertEqual(saved(), count + 2)
            win.monitor_button.set_active(False)
            yield 300
            before = state["last"]
            yield 1300
            self.assertEqual(state["last"], before)
        # narrow
        win.band_buttons["2.4 GHz"].set_active(True)
        expander(win.search_entry).set_expanded(True)
        need = win.get_content().measure(Gtk.Orientation.HORIZONTAL, -1)[0]
        self.assertLessEqual(need, 360)
        win.set_default_size(360, 760)
        yield 700
        self.assertEqual(win.get_width(), 360)
        shot(win, "5-narrow-filters")
        expander(win.search_entry).set_expanded(False)
        yield 500
        shot(win, "6-narrow")
        # a new scan leaves the page where it was
        scroll = win.search_entry.get_ancestor(Gtk.ScrolledWindow).get_vadjustment()
        scroll.set_value(250)
        yield 200
        place = scroll.get_value()
        self.assertGreater(place, 100)
        win._scan()
        yield 600
        self.assertEqual(scroll.get_value(), place)
        win.set_default_size(1135, 540)
        yield 500
        self.assertLessEqual(win.get_height(), 540)
        shot(win, "7-landscape")
        win.set_default_size(360, 760)
        # nothing found, no radio, a refused scan
        with mock.patch.dict(state, air=[]):
            win._scan()
            yield 600
            self.assertFalse(rows(win))
            self.assertTrue(win.list_placeholder.get_mapped())
            self.assertIn("Check that Wi-Fi is enabled", win.list_placeholder.get_label())
            shot(win, "8-nothing")
        with mock.patch.dict(state, device=False):
            win._scan()
            yield 600
            self.assertEqual(rows(win)[0].net["error_code"], "no-device")
            shot(win, "9-no-radio")
        with mock.patch.dict(state, refuse=True):
            win._scan()
            yield 600
            self.assertEqual(len(rows(win)), 6)
            self.assertIn("last list", win.statusbar.get_label())
        history = Path(app._history_path())
        self.assertEqual(history.stat().st_mode & 0o777, 0o600)
        self.assertGreaterEqual(len(json.loads(history.read_text())), 3)
        win._show_about()
        yield 400
        # only local programs were asked, never another machine
        self.assertEqual({c[0] for c in commands}, {"iw", "nmcli"})


with mock.patch.object(app.subprocess, "run", run), mock.patch.object(app.Gio, "DBusProxy", Bus):
    unittest.main(argv=[sys.argv[0]])
