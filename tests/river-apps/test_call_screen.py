#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""apps/river-whatsapp/call-screen with a stand-in for GTK: what a touch sends, and what is done with lock, light and vibration. PC only."""
import contextlib
import importlib.machinery
import importlib.util
import io
import os
from pathlib import Path
import sys
import unittest
from unittest import mock

APP = Path(__file__).resolve().parents[2] / "apps/river-whatsapp/call-screen"
CALL = {"call": "ringing", "id": "one", "name": "SECRET NAME", "by": "name", "video": False}


class Widget:
    """takes every call; keeps what is asked for here"""
    def __init__(self, **k):
        self.visible, self.text, self.on, self.act = k.get("visible", True), k.get("label", ""), True, None

    def connect(self, _, act): self.act = act
    def set_visible(self, x): self.visible = x
    def get_visible(self): return self.visible
    def present(self): self.visible = True
    def set_sensitive(self, x): self.on = x
    def set_text(self, x): self.text = x
    set_label = set_text

    def touch(self):
        if self.visible and self.on:
            self.act(self)

    def __getattr__(self, _): return lambda *a, **k: None


def load():
    gi = mock.MagicMock()
    gi.repository.Gtk.Window = lambda: Widget(visible=False)
    gi.repository.Gtk.Button = gi.repository.Gtk.Label = gi.repository.Gtk.Box = Widget
    loader = importlib.machinery.SourceFileLoader("call_screen", str(APP))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader("call_screen", loader))
    with mock.patch.dict(sys.modules, {"gi": gi, "gi.repository": gi.repository}), mock.patch.dict(os.environ, {"LD_PRELOAD": "/usr/lib/libgtk4-layer-shell.so.0"}):
        loader.exec_module(module)
    return module


class T(unittest.TestCase):
    def setUp(self):
        self.now, self.sent, self.done = 100.0, [], []
        self.lock, self.pin, self.is_dark, self.touches = True, "false", True, 5
        m = self.m = load()
        m.time = mock.Mock(monotonic=lambda: self.now)
        m.send = self.sent.append
        m.ring.out, m.ring.dark, m.ring.hands, m.ring.screen, m.ring.buzz = self.out, lambda: self.is_dark, lambda: self.touches, self.light, self.buzz
        m.ring.kids[:] = []
        m.ring.top = lambda note: self.done.append("top microphone")
        m.GLib.timeout_add = lambda ms, f: f() if ms < 100 else None
        self.log = io.StringIO()
        c = contextlib.redirect_stderr(self.log); c.__enter__(); self.addCleanup(c.__exit__, None, None, None)
        self.s = m.Screen()

    def out(self, *c):
        if c[:2] == ("loginctl", "show-user"): return "c1\n"
        if c[:2] == ("loginctl", "show-session"): return "yes\n" if self.lock else "no\n"
        if c[0] == "gsettings": return self.pin + "\n"
        self.done.append(" ".join(c))
        if c[1:2] == ("unlock-session",): self.lock = False
        if c[1:2] == ("lock-session",): self.lock = True
        return ""

    def light(self, off):
        self.is_dark = off; self.done.append("dark" if off else "lit")

    def buzz(self):
        p = mock.Mock(); p.terminate = lambda: self.done.append("still")
        self.m.ring.kids.append(p); self.done.append("vibrates")
        return p

    def ringing(self):
        self.s.heard(CALL); self.now += 2

    def test_answer_then_hang_up(self):
        self.ringing()
        self.assertEqual((self.s.window.visible, self.s.name.text, self.done, self.sent), (True, "SECRET NAME", ["lit", "vibrates"], []))
        self.touches += 1; self.s.yes.touch(); self.s.yes.touch()
        self.assertEqual(self.sent, [{"press": "accept", "id": "one"}])
        self.assertEqual(self.done[2:], ["still", "top microphone", "loginctl unlock-session c1", "wlrctl toplevel focus app_id:local.river.WhatsApp"])
        self.s.heard({"behind": "one"})
        self.assertIn("wtype -k Escape", self.done)
        self.s.heard({**CALL, "call": "active"}); self.now += .3; self.s.no.touch(); self.assertEqual(len(self.sent), 1)     # a second touch meant for Answer
        self.now += 64.7; self.s.tick()
        self.assertEqual((self.s.clock.text.split(":"), self.s.no.text, self.s.yes.visible, self.s.open.visible), (["1", "05"], "Hang up", False, True))
        self.s.no.touch(); self.assertEqual(self.sent[-1], {"press": "end", "id": "one"})
        self.s.heard({"call": "none"})
        self.assertFalse(self.s.window.visible); self.assertTrue(self.lock); self.assertFalse(self.is_dark)
        self.assertNotIn("SECRET", self.log.getvalue())

    def test_nobody_answers(self):
        self.ringing(); self.s.heard({"call": "none"})
        self.assertEqual((self.s.window.visible, self.sent, self.done), (False, [], ["lit", "vibrates", "still", "dark", "loginctl lock-session c1"]))
        self.assertEqual(self.m.ring.kids, [])

    def test_right_after_a_start(self):
        """the lock screen is up, and the session says it is not locked"""
        self.lock = False
        for pin in ("false", "true"):
            with self.subTest(require_pin=pin):
                self.pin, self.done = pin, []
                self.s.heard({**CALL, "id": pin}); self.now += 2
                self.s.yes.touch()
                self.assertIn("loginctl unlock-session c1", self.done)
                self.s.heard({**CALL, "id": pin, "call": "active"})
                self.assertEqual(self.s.open.visible, pin == "false")      # no way into a phone that wants its PIN
                self.done = []
                self.s.heard({"call": "none"})
                self.assertEqual("loginctl lock-session c1" in self.done, pin == "true")
                self.lock = False

    def test_decline_does_not_unlock(self):
        self.ringing(); self.s.no.touch()
        self.assertEqual(self.sent, [{"press": "decline", "id": "one"}]); self.assertTrue(self.lock)

    def test_a_hand_on_the_glass_already(self):
        self.s.heard(CALL); self.now += .3; self.s.yes.touch(); self.s.no.touch(); self.assertEqual(self.sent, [])

    def test_escape_only_while_answering_this_call(self):
        self.ringing(); self.s.heard({"behind": "one"}); self.s.yes.touch(); self.s.heard({"behind": "other"})
        self.assertNotIn("wtype -k Escape", self.done)

    def test_the_press_did_not_work(self):
        for failure in ({"failed": "accept", "id": "one"}, None):
            with self.subTest(failure=failure):
                self.setUp(); self.ringing(); self.s.yes.touch()
                if failure: self.s.heard(failure)
                else: self.now += 13; self.s.tick()
                self.assertFalse(self.s.window.visible); self.assertFalse(self.lock)
                self.s.heard({"call": "none"}); self.assertFalse(self.lock)      # WhatsApp was wanted: it stays

    def test_with_a_pin(self):
        self.pin = "true"; self.ringing(); self.s.yes.touch(); self.s.heard({**CALL, "call": "active"})
        self.assertFalse(self.s.open.visible)
        self.s.heard({"call": "none"}); self.assertTrue(self.lock)

    def test_with_a_pin_nothing_opens_the_phone(self):
        self.pin = "true"
        with self.subTest("the press did not work"):
            self.ringing(); self.s.yes.touch(); self.assertFalse(self.lock); self.s.heard({"failed": "front", "id": "one"}); self.assertTrue(self.lock)
        with self.subTest("locked during the call"):
            self.setUp(); self.pin, self.lock = "true", False
            self.ringing(); self.s.yes.touch(); self.s.heard({**CALL, "call": "active"}); self.now += 2; self.lock = True
            self.s.open.touch(); self.assertTrue(self.lock)
        with self.subTest("a second call"):
            self.setUp(); self.pin = "true"
            self.ringing(); self.s.yes.touch(); self.s.heard({**CALL, "call": "active"}); self.s.heard({**CALL, "id": "two"}); self.now += 2
            self.s.yes.touch(); self.s.heard({**CALL, "id": "two", "call": "active"}); self.assertFalse(self.s.open.visible)
            self.s.heard({"call": "none"}); self.assertTrue(self.lock)

    def test_the_name_and_the_caller_change(self):
        self.s.heard({**CALL, "name": ""}); self.assertEqual(self.s.name.text, "Unknown")
        self.s.heard(CALL); self.assertEqual(self.s.name.text, "SECRET NAME"); self.assertEqual(self.done.count("vibrates"), 1)
        self.now += 2; self.s.heard({**CALL, "id": "two", "name": "B"}); self.s.yes.touch(); self.assertEqual(self.sent, [])
        self.now += 2; self.s.yes.touch(); self.assertEqual(self.sent, [{"press": "accept", "id": "two"}])
        self.s.heard({"call": "none"}); self.assertEqual(self.m.ring.kids, [])

    def test_a_call_answered_in_whatsapp_or_made_there(self):
        self.s.heard({**CALL, "call": "active"}); self.assertFalse(self.s.window.visible); self.assertEqual(self.done, [])

    def test_rings_too_long_then_the_next_call(self):
        self.ringing(); self.now += 80; self.s.tick(); self.assertFalse(self.s.window.visible)
        self.s.heard({"call": "none"}); self.s.heard({**CALL, "id": "two"}); self.now += 2; self.assertTrue(self.s.window.visible)
        self.s.yes.touch(); self.assertEqual(self.sent, [{"press": "accept", "id": "two"}])


if __name__ == "__main__":
    unittest.main()
