#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Walks through the spirit level's window with a made-up sensor. Run by test_level.py on a hidden display.
Usage: level_window.py FOLDER SENSOR_FOLDER WIDTHxHEIGHT [no-cairo] (screenshots go to FOLDER).
With no-cairo the caller has hidden py3-cairo: only the window that says so is looked at."""
import errno
import json
import os
from pathlib import Path
import sys
import time
import traceback

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "apps/thirdparty/sensor-suite-level"), str(HERE)]
import iio_accel  # noqa: E402
import spirit_level as app  # noqa: E402
from level_sensor import Chip, make_sensor, set_raw  # noqa: E402
import gi  # noqa: E402
gi.require_version("Graphene", "1.0")
from gi.repository import GLib, Graphene, Gtk  # noqa: E402

OUT, IIO = Path(sys.argv[1]), Path(sys.argv[2])
SIZE = tuple(int(v) for v in sys.argv[3].split("x"))
SETTINGS = Path(os.environ["HOME"], ".config/local.river.SpiritLevel/settings.json")
iio_accel.IIO_BASE, iio_accel.RETRY = str(IIO), 0.2
draws = [0]


def shot(win, name):
    w, h = win.get_width(), win.get_height()
    snap = Gtk.Snapshot()
    Gtk.WidgetPaintable.new(win).snapshot(snap, w, h)
    win.get_native().get_renderer().render_texture(
        snap.to_node(), Graphene.Rect().init(0, 0, w, h)).save_to_png(str(OUT / f"{name}.png"))


def page(win):
    return win._pages.get_visible_child_name()


def walk(win):
    """Each yield is a wait in milliseconds."""
    yield 700
    assert page(win) == "message" and "No motion sensor" in win._message.get_title(), win._message.get_title()
    assert not win._cal_btn.get_sensitive()
    shot(win, "1-no-sensor")
    # the right and the top edge are high: chip x negative, chip y positive (see iio_accel.py)
    dev = make_sensor(IIO, raw=(-1430, 860, -16300))
    yield 1200
    assert page(win) == "level" and win._cal_btn.get_sensitive()
    natural = win.get_content().measure(Gtk.Orientation.HORIZONTAL, -1)[0]
    assert natural <= 360, f"needs {natural} px"
    assert (win.get_width(), win.get_height()) == SIZE, (win.get_width(), win.get_height())
    roll, pitch = win._level._roll, win._level._pitch
    assert 4.9 < roll < 5.1 and 2.9 < pitch < 3.1, (roll, pitch)
    assert win._angle_label.get_text() == "5.8°", win._angle_label.get_text()
    shot(win, "2-tilted")
    # a still phone is not drawn again, a moved one is
    for widget in (win._level, win._level_hk, win._level_quer):
        def count(_area, cr, w, h, draw=widget._draw):
            draws[0] += 1
            draw(_area, cr, w, h)
        widget.set_draw_func(count)
    yield 300
    before = draws[0]
    for i in range(8):
        set_raw(dev, -1430 + i % 3, 860 - i % 3, -16300)
        yield 100
    assert draws[0] == before, f"{draws[0] - before} drawings while still"
    set_raw(dev, -100, 60, -16400)
    yield 900
    assert before < draws[0] <= before + 27, draws[0] - before
    assert win._detail_label.get_text() == "level", win._detail_label.get_text()
    shot(win, "3-level")
    # own zero point: the readings disturbed by the tap do not count
    set_raw(dev, 0, 700, -16380)
    yield 500
    win._cal_btn.emit("clicked")
    yield 400
    shot(win, "4-calibrate")
    dialog = win.get_visible_dialog()
    assert not dialog.has_response("reset")
    dialog.emit("response", "start")
    dialog.force_close()
    yield 400
    assert win._waiting_cal and win._cal_revealer.get_reveal_child()
    set_raw(dev, 900, 700, -16380)
    win._on_tap(None, 1, 0, 0)
    yield 100
    set_raw(dev, 0, 700, -16380)
    yield 1900
    saved = json.loads(SETTINGS.read_text())
    assert abs(saved["cal_roll"]) < 0.01 and 2.4 < saved["cal_pitch"] < 2.5, saved
    assert win._angle_label.get_text() == "0.0°" and win._own_zero.get_visible()
    shot(win, "5-calibrated")
    win.get_visible_dialog().force_close()
    yield 300
    # it is still there after a new start, and Reset takes it away
    again = app.SpiritLevelWindow(settings=app.load_settings(), application=win.get_application())
    assert again._level.get_cal() == (saved["cal_roll"], saved["cal_pitch"])
    again.present()
    again.close()
    win._cal_btn.emit("clicked")
    yield 400
    shot(win, "6-reset")
    dialog = win.get_visible_dialog()
    assert dialog.has_response("reset")
    dialog.emit("response", "reset")
    dialog.force_close()
    yield 700
    saved = json.loads(SETTINGS.read_text())
    assert saved["cal_roll"] == saved["cal_pitch"] == 0.0 and not win._own_zero.get_visible()
    assert win._angle_label.get_text() == "2.4°", win._angle_label.get_text()
    # out of sight: no timer, no readings; back again: the new angle at once
    win._run(False)
    assert win._anim_timer is None
    set_raw(dev, 0, 0, -16380)
    yield 400
    assert win._angle_label.get_text() == "2.4°"
    win._run(True)
    yield 300
    assert win._angle_label.get_text() == "0.0°", win._angle_label.get_text()
    # the zero point at every rate, with noise, a tap that moves the phone and two failed readings
    chip = Chip(416, noise=25)
    iio_accel.open = chip.open
    for before, after, low, high in ((416, 416, 1, 2), (104, 104, 1, 2.5), (12.5, 12.5, 6, 13), (12.5, 416, 1, 4)):
        chip.rate = before
        yield 1000
        win._enter_cal_mode()
        set_raw(dev, 900, 700, -16380)
        win._on_tap(None, 1, 0, 0)
        begin = time.monotonic()
        yield 100
        set_raw(dev, 0, 700, -16380)
        chip.rate = after
        errors = [errno.EIO, errno.EBUSY]
        chip.fail = lambda path: errors.pop() if errors and path.endswith("_raw") else None
        while win._cal_readings is not None and time.monotonic() < begin + 20:
            yield 20
        took = time.monotonic() - begin
        roll, pitch = win._level.get_cal()
        print(f"zero point at {before} then {after} Hz: {took:.1f} s, off by {roll:.3f} and {pitch - 2.447:.3f}")
        assert not errors and low < took < high, took
        assert abs(roll) < 0.1 and abs(pitch - 2.447) < 0.1, (roll, pitch)
        yield 300
        win.get_visible_dialog().force_close()
        yield 300
    chip.noise = 0
    # the sensor stops answering: no old angle stays on the screen
    (dev / "in_accel_z_raw").unlink()
    yield 900
    assert page(win) == "message" and "does not answer" in win._message.get_title()
    shot(win, "7-broken")
    set_raw(dev, 0, 0, -16380)
    yield 700
    assert page(win) == "level"
    # starting the app again shows the same window
    win.get_application().activate()
    assert len(win.get_application().get_windows()) == 1
    win.close()
    yield 1500
    raise AssertionError("the app did not quit")


def no_cairo(win):
    yield 700
    status = win.get_content().get_content()
    assert "py3-cairo is missing" in status.get_title(), status.get_title()
    natural = win.get_content().measure(Gtk.Orientation.HORIZONTAL, -1)[0]
    assert natural <= 360, f"needs {natural} px"
    shot(win, "no-cairo")
    win.get_application().activate()
    assert len(win.get_application().get_windows()) == 1
    win.close()
    yield 1500
    raise AssertionError("the app did not quit")


a = app.SpiritLevelApp()
failure = []
started = []


def begin(_app):
    if started:
        return
    started.append(True)
    win = a.get_active_window() or a.get_windows()[0]
    win.set_default_size(*SIZE)
    steps = (no_cairo if "no-cairo" in sys.argv else walk)(win)

    def step():
        try:
            GLib.timeout_add(next(steps), step)
        except Exception:  # noqa: BLE001
            failure.append(traceback.format_exc())
            a.quit()
        return False
    step()


a.connect_after("activate", begin)
a.run(None)
print("".join(failure) or "window: ok")
sys.exit(bool(failure))
