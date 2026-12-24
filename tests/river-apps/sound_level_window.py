#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Walks through the sound level window with a made-up microphone. Run by test_sound_level.py on a hidden display.
Usage: sound_level_window.py FOLDER (screenshots go there)."""
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
import json
import os
from pathlib import Path
import sys
import time

sys.dont_write_bytecode = True
APP = Path(__file__).resolve().parents[2] / "apps/thirdparty/decibelpocket"
loader = SourceFileLoader("sound_meter", str(APP / "sound-meter"))
app = module_from_spec(spec_from_loader("sound_meter", loader))
loader.exec_module(app)
from gi.repository import Adw, GLib, Graphene, Gtk  # noqa: E402

OUT, FAKE = Path(sys.argv[1]), Path(os.environ["FAKE_SOUND"])
app.AWAY = 1
app.microphone.STALL = app.microphone.SILENT = app.microphone.RETRY = 0.6
app.microphone.CHECK = 0.5


def sound(text):
    (FAKE / "sound").write_text(text)


def source(**changes):
    (FAKE / "source").write_text(json.dumps({"index": 5, "mute": "no", "volume": 32768} | changes))


def recording():
    """The number of parec programs that are running."""
    return sum(Path("/proc", p.name[4:]).exists() for p in FAKE.glob("pid.*"))


def shot(win, name):
    w, h = win.get_width(), win.get_height()
    snap = Gtk.Snapshot()
    Gtk.WidgetPaintable.new(win).snapshot(snap, w, h)
    win.get_native().get_renderer().render_texture(snap.to_node(), Graphene.Rect().init(0, 0, w, h)).save_to_png(
        str(OUT / f"{name}.png"))


def number(label):
    return float(label.get_label())


def walk(win):
    """Each yield is a wait in milliseconds."""
    yield 2500
    natural = win.get_content().measure(Gtk.Orientation.HORIZONTAL, -1)[0]
    assert natural <= 360, f"needs {natural} px"
    assert abs(number(win.level) + 30) < 0.2, win.level.get_label()
    assert win.unit.get_label() == "dB, relative" and "Not calibrated" in win.note.get_label()
    sound("-50")
    yield 2500
    assert abs(number(win.level) + 50) < 0.3
    win.slow_button.set_active(True)
    assert -50 < number(win.level) < -35, "slow is still falling"
    assert number(win.numbers["min"]) < number(win.numbers["avg"]) < number(win.numbers["max"])
    # a minute of made-up history, for the picture
    now = time.monotonic()
    with win.mic.lock:
        old = [(now - 60 + i / 2, -45 + 8 * (i // 9 % 3) + i % 4, -42 + 5 * (i // 9 % 3), 1e4) for i in range(104)
               if not 50 < i < 60]
        new = [p for p in win.mic.history if p[0] > now - 8]
        win.mic.history.clear()
        win.mic.history.extend(old + new)
    win.refresh()
    yield 300
    shot(win, "1-relative")
    # calibration
    win.calibrate()
    yield 2600
    d = win.dialog
    assert d.save.get_sensitive(), d.here_label.get_label()
    d.other.set_value(62)
    yield 200
    shot(win, "2-calibrate")
    here = number(d.here_label)
    d.on_save()
    yield 700
    assert win.unit.get_label() == "approximate dB(A)", win.unit.get_label()
    offset = json.loads(app.SETTINGS.read_text())["offset"]
    assert abs(offset - (62 - here)) < 2 and abs(number(win.level) - (-50 + offset)) < 1, (offset, win.level.get_label())
    shot(win, "3-calibrated")
    source(volume=65536)
    yield 1200
    assert win.unit.get_label() == "dB, relative" and "another" in win.note.get_label(), win.note.get_label()
    assert number(win.numbers["max"]) < -45, "levels at another volume cannot be compared"
    shot(win, "4-other-volume")
    source()
    # trouble with the microphone, and back
    for what, words in (("zeros", "silent"), ("stall", "FM radio"), ("refuse", "resource busy")):
        sound(what)
        yield 2000
        assert win.banner.get_revealed() and words in win.banner.get_title(), (what, win.banner.get_title())
        assert win.level.get_label() == "–"
        if what == "stall":
            shot(win, "5-taken")
        sound("-20")
        yield 2300
        assert not win.banner.get_revealed() and abs(number(win.level) + 20 - offset) < 1, (what, win.level.get_label())
    assert number(win.numbers["min"]) > -52 + offset, "silence of a missing microphone must not count"
    source(mute="yes")
    yield 1300
    assert "muted" in win.banner.get_title() and recording() == 0
    (FAKE / "source").write_text("")
    yield 1300
    assert "No microphone" in win.banner.get_title() and recording() == 0
    source(index=9)
    yield 2300
    assert not win.banner.get_revealed() and recording() == 1
    sound("0")
    yield 600
    assert "Too loud" in win.note.get_label()
    # out of sight: the microphone is closed, and opened again
    win.set_visible(False)
    yield 300
    assert recording() == 0 and win.mic is None
    win.set_visible(True)
    yield 1500
    assert recording() == 1 and win.mic
    win.is_active = lambda: False
    win.look()
    yield 500
    assert recording() == 1, "a short look elsewhere"
    yield 1800     # timers of whole seconds run late
    assert recording() == 0 and "Paused" in win.banner.get_title()
    shot(win, "6-paused")
    win.is_active = lambda: True
    win.look()
    yield 1200
    assert recording() == 1 and not win.banner.get_revealed()
    win.reset()
    assert win.numbers["max"].get_label() == "–"
    win.set_calibration(None)
    assert not app.SETTINGS.exists()
    Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
    yield 2000
    shot(win, "7-dark")
    win.set_default_size(360, 650)
    sound("stall")
    yield 1500
    assert win.get_width() == 360, win.get_width()
    shot(win, "8-narrow")
    win.close()
    yield 1500
    raise AssertionError("the app did not quit")


a = app.App()
failure = []


def begin(_app):
    win = a.props.active_window
    win.set_default_size(540, 1135)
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


source()
sound("-30")
a.connect_after("activate", begin)
a.run(None)
if not failure and recording():
    failure.append("the microphone is still open")
print("".join(failure) or "window: ok")
sys.exit(bool(failure))
