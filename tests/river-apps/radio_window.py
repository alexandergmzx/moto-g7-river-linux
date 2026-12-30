#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Walks through the radio app's window with a made-up tuner and made-up sound. Run by test_radio_window.py on a
hidden display. Usage: radio_window.py FOLDER (screenshots go there)."""
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time

sys.dont_write_bytecode = True
APP = Path(__file__).resolve().parents[2] / "apps/thirdparty/robwatts-fm-radio"
sys.path.insert(0, str(APP))
loader = SourceFileLoader("river_radio", str(APP / "sirius-fm"))
app = module_from_spec(spec_from_loader("river_radio", loader))
loader.exec_module(app)
from gi.repository import GLib, Graphene, Gtk  # noqa: E402

OUT = Path(sys.argv[1])
calls, units = [], []
tuner = {"mhz": 97.7, "on": False}
seek_cancelled = threading.Event()
fault = {}


def request(cmd, stream=None, **kw):
    kw = {k: v() if callable(v) else v for k, v in kw.items()}
    calls.append((cmd, *kw.values()))
    if fault.get(cmd):
        raise app.fm_tuner.DaemonError(fault[cmd])
    if cmd == "tune":
        time.sleep(0.05)
        tuner.update(mhz=kw["mhz"], on=True)
    if cmd == "power" and kw["on"] is not None:
        tuner["on"] = kw["on"]
    if cmd == "rds":
        return {"ok": True, "ps": "XHXX FM", "text": "A made-up song title that is long enough to need a second line"}
    if cmd == "seek":
        seek_cancelled.clear()
        if seek_cancelled.wait(1.5):
            return {"ok": True, "cancelled": True}
        tuner["mhz"] = 107.3
        return {"ok": True, "on": True, "mhz": 107.3, "rssi": -70, "found": True}
    if cmd == "cancel":
        seek_cancelled.set()
    if cmd == "scan":
        for i in range(3):
            time.sleep(0.1)
            stream({"progress": i / 3})
        return {"ok": True, "stations": [{"mhz": 100.1, "rssi": -80, "name": "Found"}], "cancelled": False}
    return {"ok": True, "on": tuner["on"], "mhz": tuner["mhz"], "rssi": -72, "scanning": False}


class FakeTuner:
    radio = object()
    request = staticmethod(request)

    @staticmethod
    def quit():
        calls.append(("quit",))


def start_unit(kind, boost=False):
    calls.append(("unit", kind, "boost") if boost else ("unit", kind))
    units.append(subprocess.Popen(["sh", "-c", f"exit {fault['unit']}"] if "unit" in fault else ["sleep", "100"]))
    return units[-1]


def stop_unit(player=None):
    assert player is (units[-1] if units else None), "the last player must be waited for"
    for u in units:
        try:
            u.terminate()
        except OSError:
            pass
    time.sleep(0.1)


real_start_unit, real_stop_unit = app.start_unit, app.stop_unit
app.TUNER, app.request, app.start_unit, app.stop_unit = FakeTuner, request, start_unit, stop_unit
app.keep_awake = lambda: None
app.why_stopped = lambda: "V_est below 3.75 V: stop"
app.list_outputs = lambda: [
    {"key": k, "kind": k, "title": k.title(), "subtitle": "", "usable": True} for k in ("headphones", "speaker")]


def shot(win, name):
    paintable = Gtk.WidgetPaintable.new(win)
    w, h = win.get_width(), win.get_height()
    snap = Gtk.Snapshot()
    paintable.snapshot(snap, w, h)
    node = snap.to_node()
    win.get_native().get_renderer().render_texture(node, Graphene.Rect().init(0, 0, w, h)).save_to_png(
        str(OUT / f"{name}.png"))


def since(mark):
    return [c for c in calls[mark:] if c[0] not in ("status", "rds")]


def walk(win):
    """Each yield is a wait in milliseconds."""
    yield 700
    assert not since(0), ("nothing may touch the receiver before play", since(0))
    shot(win, "1-start")
    natural = win.get_content().measure(Gtk.Orientation.HORIZONTAL, -1)[0]
    assert natural <= 360, f"needs {natural} px"
    n = len(calls)
    win.tune(win.mhz + app.STEP)
    yield 200
    assert not since(n) and win.mhz == 97.9, "tuning while silent only changes the number"
    win.tune(97.7)
    n = len(calls)
    win.play_button.emit("clicked")
    yield 700
    assert since(n) == [("tune", 97.7), ("audio", True), ("unit", "headphones")], since(n)
    assert win.player and win.timer_box.get_visible() and "XHXX" in win.name_label.get_label()
    shot(win, "2-playing")
    stop = win.stop_at
    win.play_longer()
    assert win.stop_at - stop == 1800
    for _ in range(9):
        win.play_longer()
    assert win.stop_at - win.started_at == 7200, "at most two hours"
    # another output while playing
    # boost does nothing on the headphones
    n = len(calls)
    assert not win.boost and not win.boost_switch.get_active() and not win.boost_row.get_sensitive()
    win.boost_switch.set_active(True)
    yield 400
    assert since(n) == [] and win.player_kind == "headphones", since(n)
    win.boost_switch.set_active(False)
    n = len(calls)
    win.state["output"] = "speaker"
    win.output_changed()
    win.output_changed()
    yield 600
    assert since(n) == [("unit", "speaker")], since(n)
    assert win.player_kind == "speaker" and win.wanted
    # boost on the speaker, on and off again: the sound starts anew
    assert win.boost_row.get_sensitive()
    for on, unit in ((True, ("unit", "speaker", "boost")), (False, ("unit", "speaker"))):
        n = len(calls)
        win.boost_switch.set_active(on)
        win.output_changed()
        yield 600
        assert since(n) == [unit] and win.wanted and win.player, since(n)
    win.output_popover.popup()
    yield 400
    natural = win.output_popover.get_child().measure(Gtk.Orientation.HORIZONTAL, -1)[1]
    assert natural <= 340, f"the output list wants {natural} px"
    win.output_popover.popdown()
    # seek, and a cancelled one; the window goes on working meanwhile
    win.seek(True)
    yield 300
    assert win.cancel_button.get_visible()
    shot(win, "3-seeking")
    yield 1700
    assert win.mhz == 107.3 and not win.seeking and not win.cancel_button.get_visible()
    win.seek(True)
    yield 200
    win.cancel_seek()
    yield 300
    assert not win.seeking and win.mhz == 107.3 and win.player
    # the timer
    win.stop_at = time.monotonic() - 1
    n = len(calls)
    yield 1700
    assert not win.wanted and win.player is None and not win.timer_box.get_visible()
    assert ("power", False) in since(n), since(n)
    # stop and play again quickly ends up playing
    win.play_button.emit("clicked")
    yield 600
    win.play_button.emit("clicked")
    win.play_button.emit("clicked")
    yield 1200
    assert win.wanted and win.player and win.player.poll() is None, (win.wanted, win.player)
    win.play_button.emit("clicked")
    yield 500
    assert not win.wanted and win.player is None
    # the same from outside; asking twice changes nothing
    for name, playing in (("play", True), ("play", True), ("stop", False), ("stop", False)):
        a.activate_action(name, None)
        yield 600
        assert win.wanted == playing == bool(win.player), (name, win.wanted, win.player)
    # the sound fails to start
    fault["unit"] = 3
    win.play_button.emit("clicked")
    yield 900
    assert not win.wanted and win.banner.get_revealed() and "V_est" in win.banner.get_title(), win.banner.get_title()
    assert "start" in win.play_button.get_icon_name()
    fault.clear()
    # the tuner fails
    fault["tune"] = "The FM driver did not load"
    win.play_button.emit("clicked")
    yield 400
    assert not win.wanted and "driver" in win.banner.get_title() and "start" in win.play_button.get_icon_name()
    fault.clear()
    fault["audio"] = "no answer"
    win.play_button.emit("clicked")
    yield 600
    assert not win.wanted and win.player is None and "start" in win.play_button.get_icon_name()
    fault.clear()
    # a seek or a scan that fails leaves the receiver off
    for cmd, start in (("seek", lambda: win.seek(True)), ("scan", win.start_scan)):
        fault[cmd] = "input/output error"
        n = len(calls)
        start()
        yield 400
        assert ("power", False) in since(n) and "error" in win.banner.get_title(), (cmd, since(n))
        fault.clear()
    # a scan adds to the list
    n = len(calls)
    win.start_scan()
    yield 700
    assert [s["mhz"] for s in sorted(win.state["stations"], key=lambda s: s["mhz"])] == [91.3, 97.7, 100.1, 107.3]
    assert ("power", False) in since(n)
    win.stations_popover.popup()
    yield 400
    # closing while playing
    win.stations_popover.popdown()
    win.play_button.emit("clicked")
    yield 600
    assert win.player
    win.close()
    yield 1500
    raise AssertionError("the app did not quit")


def stop_right_after_start():
    """The unit appears only after the first stop has found nothing."""
    with tempfile.TemporaryDirectory() as t:
        unit = Path(t, "unit")
        Path(t, "systemctl").write_text(f"#!/bin/sh\necho x >> {t}/stops; [ -e {unit} ] && rm {unit}\n")
        Path(t, "systemctl").chmod(0o755)
        path, os.environ["PATH"] = os.environ["PATH"], f"{t}:{os.environ['PATH']}"
        try:
            player = subprocess.Popen(["sh", "-c", f"sleep 0.5; : > {unit}; while [ -e {unit} ]; do sleep 0.05; done"])
            real_stop_unit(player)
        finally:
            os.environ["PATH"] = path
        assert player.poll() == 0 and not unit.exists() and len(Path(t, "stops").read_text()) > 2


def boost_reaches_the_script():
    seen, popen = [], app.subprocess.Popen
    app.subprocess.Popen = seen.append
    try:
        for args in (("speaker",), ("speaker", True), ("headphones", True)):
            real_start_unit(*args)
    finally:
        app.subprocess.Popen = popen
    assert [[a for a in c if "FM_BOOST" in a] for c in seen] == [
        ["--setenv=FM_BOOST=0"], ["--setenv=FM_BOOST=1"], ["--setenv=FM_BOOST=0"]], seen


boost_reaches_the_script()
stop_right_after_start()
a = app.App()
failure = []


def begin(_app):
    win = a.props.active_window
    win.set_default_size(*SIZE)
    steps = walk(win)

    def step():
        try:
            GLib.timeout_add(next(steps), step)
        except Exception:  # noqa: BLE001
            import traceback
            failure.append(traceback.format_exc())
            a.quit()
        return False
    step()


SIZE = (540, 1135)
a.connect_after("activate", begin)
a.run(None)
for u in units:
    if u.poll() is None:
        u.terminate()
if not failure and calls[-1] != ("quit",):
    failure.append(f"the receiver was not closed: {calls[-3:]}")
print("".join(failure) or "window: ok")
sys.exit(bool(failure))
