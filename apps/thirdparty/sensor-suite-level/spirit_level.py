#!/usr/bin/env python3
import sys

sys.dont_write_bytecode = True      # leave nothing behind in the app folder


import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Gtk, Adw, GLib, Gio

from i18n import _
from app_config import APP_ID, load_settings, save_settings, apply_theme
from iio_accel import AccelReader, tilt

try:
    gi.require_foreign("cairo")
except ImportError as error:
    print(f"spirit level: the package py3-cairo is missing ({error})", file=sys.stderr)
    LevelWidget = None      # nothing can be drawn: MissingWindow says so
else:
    from widgets import LevelWidget, LinearLevelWidget, VerticalLevelWidget

TICK_MS     = 100       # the bubble moves at most this often
CAL_SKIP    = 3         # readings left out after the tap, which moves the phone
CAL_SAMPLES = 8         # readings averaged for the zero point


class SettingsWindow(Adw.PreferencesWindow):

    def __init__(self, parent, settings, lang, on_change):
        super().__init__(transient_for=parent, modal=True)
        self.set_title(_("s_ttl", lang))
        self._settings  = settings
        self._on_change = on_change

        page = Adw.PreferencesPage()
        self.add(page)

        grp = Adw.PreferencesGroup(title=_("s_appear", lang))
        page.add(grp)

        theme_row = Adw.ComboRow(title=_("s_theme", lang))
        theme_row.set_model(Gtk.StringList.new([
            _("s_t_auto", lang), _("s_t_lt", lang), _("s_t_dk", lang)]))
        theme_row.set_selected({"auto": 0, "light": 1, "dark": 2}.get(
            settings.get("theme", "auto"), 0))
        theme_row.connect("notify::selected", self._on_theme)
        grp.add(theme_row)

        lang_row = Adw.ComboRow(title=_("s_lang", lang))
        lang_row.set_model(Gtk.StringList.new(["Deutsch", "English"]))
        lang_row.set_selected(0 if lang == "de" else 1)
        lang_row.connect("notify::selected", self._on_lang)
        grp.add(lang_row)

    def _on_theme(self, row, _):
        theme = ["auto", "light", "dark"][row.get_selected()]
        self._settings["theme"] = theme
        save_settings(self._settings)
        apply_theme(theme)

    def _on_lang(self, row, _):
        self._settings["lang"] = ["de", "en"][row.get_selected()]
        save_settings(self._settings)
        self._on_change()


class MissingWindow(Adw.ApplicationWindow):
    """Shown instead of the level when py3-cairo is not installed."""

    def __init__(self, settings, **kwargs):
        super().__init__(**kwargs)
        lang = settings.get("lang", "en")
        apply_theme(settings.get("theme", "auto"))
        self.set_title(_("title", lang))
        self.set_default_size(360, 640)
        view = Adw.ToolbarView(content=Adw.StatusPage(title=_("pkg_ttl", lang), description=_("pkg_body", lang)))
        view.add_top_bar(Adw.HeaderBar())
        self.set_content(view)


class SpiritLevelWindow(Adw.ApplicationWindow):

    def __init__(self, settings, **kwargs):
        super().__init__(**kwargs)
        self._settings     = settings
        self._lang         = settings.get("lang", "en")
        self._anim_timer   = None
        self._fresh        = False      # the next reading is shown at once, without easing
        self._waiting_cal  = False
        self._cal_readings = None       # list while the zero point is measured

        apply_theme(settings.get("theme", "auto"))
        self.set_title(_("title", self._lang))
        self.set_default_size(360, 640)

        toolbar_view = Adw.ToolbarView()
        self.set_content(toolbar_view)

        header = Adw.HeaderBar()
        header.set_centering_policy(Adw.CenteringPolicy.STRICT)
        toolbar_view.add_top_bar(header)

        self._cal_btn = Gtk.Button(label="Calibrate", sensitive=False)
        self._cal_btn.connect("clicked", self._on_calibrate_clicked)
        header.pack_start(self._cal_btn)

        settings_btn = Gtk.Button(icon_name="preferences-system-symbolic",
                                  tooltip_text="Settings")
        settings_btn.connect("clicked", self._open_settings)
        header.pack_end(settings_btn)

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        outer.set_margin_top(8)
        outer.set_margin_bottom(14)
        outer.set_margin_start(10)
        outer.set_margin_end(10)

        self._message = Adw.StatusPage(title=_("wait_ttl", self._lang))
        self._pages = Gtk.Stack()
        self._pages.add_named(self._message, "message")
        self._pages.add_named(outer, "level")
        toolbar_view.set_content(self._pages)

        self._cal_hint = Gtk.Label()
        self._cal_hint.add_css_class("heading")
        self._cal_hint.set_justify(Gtk.Justification.CENTER)
        self._cal_hint.set_wrap(True)
        self._cal_revealer = Gtk.Revealer()
        self._cal_revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        self._cal_revealer.set_transition_duration(180)
        self._cal_revealer.set_child(self._cal_hint)
        outer.append(self._cal_revealer)

        self._level_hk = LinearLevelWidget()
        outer.append(self._level_hk)

        mid = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        mid.set_vexpand(True)
        outer.append(mid)

        self._level = LevelWidget()
        mid.append(self._level)

        self._level_quer = VerticalLevelWidget()
        mid.append(self._level_quer)

        self._angle_label = Gtk.Label(label="0.0°")
        self._angle_label.add_css_class("title-1")
        self._angle_label.set_margin_top(4)
        outer.append(self._angle_label)

        self._detail_label = Gtk.Label(label=_("level", self._lang))
        self._detail_label.add_css_class("title-3")
        self._detail_label.add_css_class("dim-label")
        outer.append(self._detail_label)

        axis_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=20)
        axis_box.set_halign(Gtk.Align.CENTER)
        outer.append(axis_box)

        self._hk_label = Gtk.Label(label="↔ 0.0°")
        self._hk_label.add_css_class("caption")
        self._hk_label.add_css_class("dim-label")
        axis_box.append(self._hk_label)

        self._quer_label = Gtk.Label(label="↕ 0.0°")
        self._quer_label.add_css_class("caption")
        self._quer_label.add_css_class("dim-label")
        axis_box.append(self._quer_label)

        self._own_zero = Gtk.Label(label=_("cal_own", self._lang), wrap=True)
        self._own_zero.add_css_class("caption")
        outer.append(self._own_zero)
        self._set_zero(settings.get("cal_roll", 0.0), settings.get("cal_pitch", 0.0))

        tap = Gtk.GestureClick()
        tap.connect("released", self._on_tap)
        outer.add_controller(tap)

        self._reader = AccelReader(self._on_accel, self._on_fault)
        self._was_active = False
        self.connect("notify::is-active", self._on_active)
        self._run(True)

    def _on_active(self, *_args):
        """No readings and no timer while another window or the lock screen is in front."""
        self._was_active = self._was_active or self.is_active()
        if self._was_active:
            self._run(self.is_active())

    def _run(self, on):
        if on and not self._anim_timer:
            self._fresh = True
            self._anim_timer = GLib.timeout_add(TICK_MS, self._anim_tick)
            self._reader.start()
        elif not on and self._anim_timer:
            GLib.source_remove(self._anim_timer)
            self._anim_timer = None
            self._reader.pause()
            self._stop_calibration()

    def _on_fault(self, kind):
        lang = self._lang
        key = "no" if kind == "missing" else "bad"
        self._message.set_title(_(f"{key}_ttl", lang))
        self._message.set_description(_(f"{key}_body", lang))
        self._pages.set_visible_child_name("message")
        self._cal_btn.set_sensitive(False)
        self._stop_calibration()
        self._fresh = True

    def _on_accel(self, x, y, z):
        roll, pitch = tilt(x, y, z)
        if self._cal_readings is not None:
            self._cal_readings.append((roll, pitch))
            if len(self._cal_readings) == CAL_SKIP + CAL_SAMPLES:
                self._do_calibrate()
        self._level.set_raw_tilt(roll, pitch)
        self._level_hk.set_raw_angle(roll)
        self._level_quer.set_raw_angle(pitch)
        if self._fresh:
            self._fresh = False
            self._show(1.0)
            self._cal_btn.set_sensitive(True)
            self._pages.set_visible_child_name("level")

    def _anim_tick(self) -> bool:
        if not self._fresh:
            self._show()
        return True

    def _show(self, *share):
        self._level.smooth_tick(*share)
        self._level_hk.smooth_tick(*share)
        self._level_quer.smooth_tick(*share)

        angle = self._level.total_tilt
        lang = self._lang
        self._angle_label.set_text(f"{angle:.1f}°")
        self._hk_label.set_text(f"↔ {self._level_hk.tilt:.1f}°")
        self._quer_label.set_text(f"↕ {self._level_quer.tilt:.1f}°")
        if angle < 1.0:   self._detail_label.set_text(_("level",  lang))
        elif angle < 3.0: self._detail_label.set_text(_("slight", lang))
        else:             self._detail_label.set_text(_("tilted", lang))

    def _on_calibrate_clicked(self, _btn):
        dialog = Adw.AlertDialog(
            heading="Calibrate Spirit Level",
            body="Place the device in the reference position, then tap the screen to set the zero point.",
        )
        dialog.add_response("cancel", "Cancel")
        if any(self._level.get_cal()):
            dialog.add_response("reset", "Reset")
        dialog.add_response("start", "Start")
        dialog.set_response_appearance("start", Adw.ResponseAppearance.SUGGESTED)
        dialog.set_default_response("start")
        dialog.set_close_response("cancel")
        dialog.connect("response", self._on_calibrate_response)
        dialog.present(self)

    def _on_calibrate_response(self, _dialog, response):
        if response == "start" and not self._fresh:
            self._enter_cal_mode()
        elif response == "reset":
            self._stop_calibration()
            self._save_zero(0.0, 0.0)

    def _enter_cal_mode(self):
        self._waiting_cal = True
        self._cal_hint.set_text(_("cal_tap", self._lang))
        self._cal_revealer.set_reveal_child(True)

    def _on_tap(self, gesture, n_press, x, y):
        if not self._waiting_cal:
            return
        self._waiting_cal = False
        self._cal_hint.set_text(_("cal_hold", self._lang))
        self._cal_readings = []

    def _stop_calibration(self):
        self._waiting_cal = False
        self._cal_readings = None
        self._cal_revealer.set_reveal_child(False)

    def _set_zero(self, roll, pitch):
        self._level.set_cal(roll, pitch)
        self._level_hk.set_cal(roll)
        self._level_quer.set_cal(pitch)
        self._own_zero.set_visible(bool(roll or pitch))

    def _save_zero(self, roll, pitch):
        self._set_zero(roll, pitch)
        self._fresh = True
        self._settings["cal_roll"]  = roll
        self._settings["cal_pitch"] = pitch
        save_settings(self._settings)

    def _do_calibrate(self):
        used = self._cal_readings[CAL_SKIP:]
        self._stop_calibration()
        self._save_zero(*(sum(axis) / len(used) for axis in zip(*used)))
        dialog = Adw.AlertDialog(
            heading="Calibration Complete",
            body="The zero point has been set successfully.",
        )
        dialog.add_response("ok", "OK")
        dialog.set_default_response("ok")
        dialog.present(self)

    def _open_settings(self, _btn):
        SettingsWindow(
            parent=self,
            settings=self._settings,
            lang=self._lang,
            on_change=self._on_settings_change,
        ).present()

    def _on_settings_change(self):
        new_lang = self._settings.get("lang", "en")
        if new_lang != self._lang:
            self._lang = new_lang
            self.set_title(_("title", new_lang))

    def do_close_request(self):
        self._run(False)
        self._reader.close()
        return False


class SpiritLevelApp(Adw.Application):

    def __init__(self):
        super().__init__(application_id=APP_ID,
                         flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.connect("activate", self._on_activate)

    def _on_activate(self, app):
        window = SpiritLevelWindow if LevelWidget else MissingWindow
        (app.get_active_window() or window(settings=load_settings(), application=app)).present()


if __name__ == "__main__":
    sys.exit(SpiritLevelApp().run(sys.argv))
