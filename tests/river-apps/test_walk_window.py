#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The Walk Mode window on a hidden display (weston, headless), with a made-up bridge: no window here, no sound.

Usage: test_walk_window.py [FOLDER for screenshots]. Needs what test_radio_window.py needs; skipped without it.
"""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
# a bus that starts nothing by itself: no portals, no keyring
BUS = """<!DOCTYPE busconfig PUBLIC "-//freedesktop//DTD D-Bus Bus Configuration 1.0//EN"
 "http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd">
<busconfig><type>session</type><listen>unix:tmpdir=/tmp</listen><auth>EXTERNAL</auth><policy context="default">
<allow send_destination="*" eavesdrop="true"/><allow eavesdrop="true"/><allow own="*"/></policy></busconfig>"""


def outside():
    gi_dir = ROOT / "build/river-apps/gi/root/usr/lib/x86_64-linux-gnu/girepository-1.0"
    env = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "WAYLAND_DISPLAY", "PULSE_SERVER")}
    if gi_dir.is_dir():
        env["GI_TYPELIB_PATH"] = str(gi_dir)
    probe = "import gi; gi.require_version('Gtk','4.0'); gi.require_version('Adw','1')"
    missing = [t for t in ("weston", "dbus-run-session") if not shutil.which(t)]
    if missing or subprocess.run([sys.executable, "-c", probe], env=env, capture_output=True).returncode:
        print("walk window: SKIPPED, needs", ", ".join(missing) or "the GTK 4 typelibs")
        return 0
    with tempfile.TemporaryDirectory() as t:
        out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(t)
        out.mkdir(parents=True, exist_ok=True)
        for d in ("run", "data", "config"):
            Path(t, d).mkdir(mode=0o700)
        env |= {"XDG_RUNTIME_DIR": f"{t}/run", "XDG_DATA_HOME": f"{t}/data", "XDG_CONFIG_HOME": f"{t}/config",
                "GSK_RENDERER": "cairo", "GDK_BACKEND": "wayland", "GSETTINGS_BACKEND": "memory", "GTK_A11Y": "none"}
        Path(t, "bus.conf").write_text(BUS)
        weston = subprocess.Popen(["weston", "--backend=headless", "--socket=hidden", "--width=540", "--height=1200",
                                   "--idle-time=0", "--no-config"], env=env, stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL)
        try:
            end = time.monotonic() + 10
            while not Path(t, "run/hidden").exists() and time.monotonic() < end:
                time.sleep(0.05)
            for width in ("360", "540"):
                p = subprocess.run(["dbus-run-session", f"--config-file={t}/bus.conf", "--", sys.executable, __file__,
                                    "--inside", str(out), width],
                                   env=env | {"WAYLAND_DISPLAY": "hidden"}, timeout=60)
                if p.returncode:
                    return p.returncode
        finally:
            weston.terminate()
            weston.wait()
    return 0


def inside(out, width):
    from importlib.machinery import SourceFileLoader
    from importlib.util import module_from_spec, spec_from_loader
    loader = SourceFileLoader("walk_mode", str(ROOT / "apps/pace-beads-bridge/walk-mode"))
    m = module_from_spec(spec_from_loader("walk_mode", loader))
    loader.exec_module(m)
    from gi.repository import Adw, Gio, GLib, Graphene, Gtk

    calls, fake = [], {"state": (False, 0, 0, ""), "error": "", "today": (4210, "running", True)}
    XML = """<node><interface name="local.river.Walk"><method name="Start"/><method name="Stop"/><method name="GetState">
    <arg type="b" direction="out"/><arg type="u" direction="out"/><arg type="u" direction="out"/><arg type="s" direction="out"/>
    </method></interface><interface name="io.github.x_vlad_x.PaceBeads.Recorder"><method name="GetState">
    <arg type="t" direction="out"/><arg type="s" direction="out"/><arg type="b" direction="out"/></method></interface></node>"""

    def on_call(_b, _s, path, _i, method, _args, call):
        calls.append(method)
        if method == "Start" and fake["error"]:
            return call.return_dbus_error("local.river.Walk.Error", fake["error"])
        if method in ("Start", "Stop"):
            fake["state"] = (method == "Start", *fake["state"][1:3], "")
            return call.return_value(None)
        return call.return_value(GLib.Variant("(tsb)", fake["today"]) if "PaceBeads" in path
                                 else GLib.Variant("(buus)", fake["state"]))

    def serve(own):
        bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        names = {}
        for n, (name, path, _i) in enumerate((m.WALK, m.RECORDER)):
            if n not in own:
                continue
            bus.register_object(path, Gio.DBusNodeInfo.new_for_xml(XML).interfaces[n], on_call, None, None)
            names[n] = Gio.bus_own_name_on_connection(bus, name, 0, None, None)
        return names

    def shot(win, name):
        w, h = win.get_width(), win.get_height()
        snap = Gtk.Snapshot()
        Gtk.WidgetPaintable.new(win).snapshot(snap, w, h)
        win.get_native().get_renderer().render_texture(
            snap.to_node(), Graphene.Rect().init(0, 0, w, h)).save_to_png(str(out / f"walk-{width}-{name}.png"))

    def walk(win):
        yield 600
        # no bridge, no Pace Beads: a calm window, and nothing was started by opening it
        assert not win.banner.get_revealed() and not win.today.get_visible() and not calls
        natural = win.get_content().measure(Gtk.Orientation.HORIZONTAL, -1)[0]
        assert natural <= 360, f"needs {natural} px"
        shot(win, "1-start")
        names = serve((0, 1))
        yield 300
        win.button.emit("clicked")
        yield 500
        assert "Start" in calls and win.walking and win.button.get_label() == "Stop"
        fake["state"] = (True, 12345, 6540, "")
        yield 2300
        assert win.steps.get_label() == "12,345" and "109 min" in win.unit.get_label()
        assert "4,210" in win.today.get_label()
        assert win.get_width() == width, win.get_width()
        shot(win, "2-walking")
        win.button.emit("clicked")
        yield 500
        assert "Stop" in calls and not win.walking and win.steps.get_label() == "12,345"
        fake["state"] = (False, 40, 1900, "Stopped after 30 minutes without steps")
        yield 2300
        assert win.banner.get_revealed() and "30 minutes" in win.banner.get_title()
        fake["error"] = "The motion sensor is too slow: 1.2 readings per second instead of 18"
        win.button.emit("clicked")
        yield 700
        assert not win.walking and win.banner.get_title() == fake["error"], win.banner.get_title()
        shot(win, "3-problem")
        fake["error"] = ""
        win.button.emit("clicked")
        yield 700
        assert win.walking and not win.banner.get_revealed(), win.banner.get_title()
        # the bridge dies during a walk
        Gio.bus_unown_name(names[0])
        yield 2500
        assert not win.walking and "unexpectedly" in win.banner.get_title(), win.banner.get_title()
        # and comes back with what it knows
        fake["state"] = (False, 840, 610, "Walk mode ended unexpectedly")
        Gio.bus_own_name_on_connection(Gio.bus_get_sync(Gio.BusType.SESSION), m.WALK[0], 0, None, None)
        yield 2500
        assert win.steps.get_label() == "840" and "unexpectedly" in win.banner.get_title(), win.steps.get_label()
        win.close()
        yield 1000
        raise AssertionError("the window did not close")

    failure = []
    app = Adw.Application(application_id=m.APP_ID)

    def begin(_app):
        win = m.Window(app)
        win.set_default_size(width, 1135 if width == 540 else 600)
        win.present()
        steps = walk(win)

        def step():
            try:
                GLib.timeout_add(next(steps), step)
            except Exception:  # noqa: BLE001
                import traceback
                failure.append(traceback.format_exc())
                app.quit()
            return False
        step()
    app.connect("activate", begin)
    app.run(None)
    print("".join(failure) or f"walk window, {width} px: ok")
    return bool(failure)


if __name__ == "__main__":
    sys.exit(inside(Path(sys.argv[2]), int(sys.argv[3])) if sys.argv[1:2] == ["--inside"] else outside())
