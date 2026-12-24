#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Settings for the everyday apps on river, run on the phone as the user: phone-settings.py apply|undo|show

apply: Phosh shows Gnote, Ptyxis and Lingot in the app grid (they do not say that they fit a phone) and gets two
more quick settings; Ptyxis looks and scrolls like the PC's Terminator. Values already there are kept. The values
found the first time are saved in ~/.local/state/river-apps/settings-before.json, and undo puts them back.
"""
import json
from pathlib import Path
import sys
import uuid

import gi
gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

BEFORE = Path.home() / ".local/state/river-apps/settings-before.json"
PALETTE = Path.home() / ".local/share/org.gnome.Ptyxis/palettes/river-terminator.palette"
COLOURS = """2e3436 cc0000 4e9a06 c4a000 3465a4 75507b 06989a d3d7cf
555753 ef2929 8ae234 fce94f 729fcf ad7fa8 34e2e2 eeeeec""".split()
PALETTE_TEXT = """[Palette]
Name=River Terminator
Foreground=#84ff8c
Background=#4d4d4d
Cursor=#aaaaaa
CursorForeground=#000000
""" + "".join(f"Color{i}=#{c}\n" for i, c in enumerate(COLOURS))
ADD = (("mobi.phosh.shell", None, "force-adaptive",
        ["org.gnome.Gnote.desktop", "org.gnome.Ptyxis.desktop", "org.nongnu.lingot.desktop"]),
       ("mobi.phosh.shell.plugins", None, "quick-settings",
        ["screenshot-quick-setting", "night-light-quick-setting"]))
PTYXIS = "/org/gnome/Ptyxis/"


def settings(schema, path):
    return Gio.Settings.new_with_path(schema, path) if path else Gio.Settings.new(schema)


def wanted():
    """(schema, path, key, value as GVariant text)"""
    out = []
    for schema, path, key, more in ADD:
        have = list(settings(schema, path).get_strv(key))
        out.append((schema, path, key, GLib.Variant("as", have + [x for x in more if x not in have])))
    p = Gio.Settings.new("org.gnome.Ptyxis")
    profile = p.get_string("default-profile-uuid")
    if not profile:
        profile = uuid.uuid4().hex
        out += [("org.gnome.Ptyxis", None, "profile-uuids", GLib.Variant("as", [profile])),
                ("org.gnome.Ptyxis", None, "default-profile-uuid", GLib.Variant("s", profile))]
    where = f"{PTYXIS}Profiles/{profile}/"
    return out + [
        ("org.gnome.Ptyxis", None, "use-system-font", GLib.Variant("b", False)),
        ("org.gnome.Ptyxis", None, "font-name", GLib.Variant("s", "Monospace 12")),
        ("org.gnome.Ptyxis.Profile", where, "palette", GLib.Variant("s", "river-terminator")),
        ("org.gnome.Ptyxis.Profile", where, "limit-scrollback", GLib.Variant("b", False)),
        ("org.gnome.Ptyxis.Profile", where, "bold-is-bright", GLib.Variant("b", True)),
        # Terminator's key on the PC, and the one that the on-screen keyboard offers
        ("org.gnome.Ptyxis.Shortcuts", PTYXIS + "Shortcuts/", "paste-clipboard",
         GLib.Variant("s", "<ctrl><alt>v|<ctrl><shift>v")),
    ]


def apply():
    saved = json.loads(BEFORE.read_text()) if BEFORE.exists() else []
    known = {tuple(x[:3]) for x in saved}
    todo = wanted()
    for schema, path, key, value in todo:
        # None: not set by the user, so undo is a reset
        old = settings(schema, path).get_user_value(key)
        if (schema, path, key) not in known:
            saved.append([schema, path, key, old.print_(True) if old else None])
    BEFORE.parent.mkdir(parents=True, exist_ok=True)
    BEFORE.write_text(json.dumps(saved, indent=1))
    PALETTE.parent.mkdir(parents=True, exist_ok=True)
    PALETTE.write_text(PALETTE_TEXT)
    ok = True
    for schema, path, key, value in todo:
        s = settings(schema, path)
        ok &= s.set_value(key, value)
    Gio.Settings.sync()
    show()
    return ok


def undo():
    if not BEFORE.exists():
        print("nothing saved")
        return False
    for schema, path, key, old in json.loads(BEFORE.read_text()):
        s = settings(schema, path)
        if old is None:
            s.reset(key)
        else:
            s.set_value(key, GLib.Variant.parse(None, old, None, None))
    Gio.Settings.sync()
    PALETTE.unlink(missing_ok=True)
    BEFORE.unlink()
    return True


def show():
    for schema, path, key, _ in wanted():
        print(key, "=", settings(schema, path).get_value(key).print_(False))
    return True


if len(sys.argv) != 2 or sys.argv[1] not in ("apply", "undo", "show"):
    sys.exit(__doc__)
sys.exit(not {"apply": apply, "undo": undo, "show": show}[sys.argv[1]]())
