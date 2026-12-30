#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""apps/river-whatsapp/ring against made-up pactl, dbus-monitor and busctl: what counts as a WhatsApp call, and what is done. PC only, silent."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

RING = Path(os.environ.get("RING", Path(__file__).resolve().parents[2] / "apps/river-whatsapp/ring"))
TOOL = """#!%s -I
import json, os, sys, time
d = %r
name, a = os.path.basename(sys.argv[0]), sys.argv[1:]
rd = lambda f: open(d + "/" + f).read()
if name == "pactl" and a[0] == "subscribe" or name == "dbus-monitor":
    at = 0
    while os.path.exists(d + "/on"):
        t = rd("events" if name == "pactl" else "bus")
        if t[at:]: sys.stdout.write(t[at:]); sys.stdout.flush(); at = len(t)
        time.sleep(.05)
elif name == "pactl":
    if os.path.exists(d + "/broken"): sys.exit(1)
    if a[0] == "set-card-profile": open(d + "/card", "w").write(a[-1]); open(d + "/changes", "a").write(a[-1] + "\\n"); sys.exit()
    print("\tActive Profile: " + rd("card") if a[-1] == "cards" else rd(a[-1]))
elif name == "fbcli":
    import select, signal
    log = lambda t: open(d + "/calls", "a").write(t + "\\n")
    signal.signal(signal.SIGTERM, lambda *_: (log("vibration ends"), sys.exit(1)))
    log("vibration " + " ".join(a))
    select.select([0], [], [], 60); log("vibration ended by its input")
else:
    open(d + "/calls", "a").write(" ".join(a[4 if a[1] == "call" else 0:]) + "\\n")
    if "SetActive" in a: open(d + "/light/panel/bl_power", "w").write("0" if a[-1] == "false" else "4")
    if "Profile" in a: print(rd("profile"))
"""
NOTE = 'method call time=1 sender=:1.9 -> destination=:1.2 serial=5 path=/org/freedesktop/Notifications; interface=org.freedesktop.Notifications; member=Notify\n   string "%s"\n   uint32 0\n   string "SECRET NAME"\n'

IRQ = " 27:  0  0  0  0  0  0  0  0  msmgpio 85 Edge Volume Up\n 55:  %d  0  0  0  0  0  0  0  msmgpio 65 Edge hx83112a\nIPI0: 1 2 3 4 5 6 7 8 Rescheduling\n"

BOTTOM, TOP = "HiFi (Mic, Speaker)", "HiFi (Mic2, Speaker)"


class T(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        self.d = Path(t.name)
        for f, text in {"on": "", "events": "", "bus": "", "sink-inputs": "[]", "source-outputs": "[]", "calls": "", "profile": 's "full"', "light/panel/bl_power": "4", "irq": IRQ % 5, "card": BOTTOM}.items():
            (self.d / f).parent.mkdir(parents=True, exist_ok=True); (self.d / f).write_text(text)
        (self.d / "bin").mkdir()
        for n in ("pactl", "dbus-monitor", "busctl", "fbcli"):
            f = self.d / "bin" / n; f.write_text(TOOL % (sys.executable, str(self.d))); f.chmod(0o755)
        self.fox = self.start(["sleep", "60"], "local.river.WhatsApp")
        self.other = self.start(["sleep", "60"], "firefox")
        self.ring()

    def ring(self):
        self.p = subprocess.Popen([sys.executable, str(RING), str(self.fox.pid), str(self.d / "note")], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                  env={**os.environ, "PATH": f"{self.d}/bin:{os.environ['PATH']}", "RING_BACKLIGHT": str(self.d / "light"), "RING_INTERRUPTS": str(self.d / "irq")})
        self.addCleanup(self.end)
        time.sleep(.5)

    def start(self, cmd, name):
        p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(90)", name]); self.addCleanup(p.wait); self.addCleanup(p.kill)
        return p

    def end(self):
        (self.d / "on").unlink(missing_ok=True)
        if self.p.poll() is None: self.p.kill()
        self.p.wait(); self.p.stdout.close()

    def put(self, f, text):
        (self.d / (f + ".new")).write_text(text); os.replace(self.d / (f + ".new"), self.d / f)

    def sound(self, kind="sink-inputs", who=None, on=True, n=(5,)):
        self.put(kind, json.dumps([{"index": i, "corked": not on, "properties": {"application.process.id": str((who or self.fox).pid)}} for i in n]))
        self.event()

    def silence(self, kind="sink-inputs"):
        self.put(kind, "[]"); self.event()

    def event(self):
        with open(self.d / "events", "a") as f: f.write("Event 'change' on sink-input #5\n")

    def notice(self, who="Firefox"):
        with open(self.d / "bus", "a") as f: f.write(NOTE % who)

    def calls(self):
        return (self.d / "calls").read_text()

    def quiet(self):
        self.assertEqual(self.calls(), "")

    def light(self, v=None):
        f = self.d / "light/panel/bl_power"
        return f.write_text(v) if v else f.read_text()

    def test_answered(self):
        self.notice(); self.sound(); time.sleep(2); self.quiet()
        time.sleep(3)
        self.assertEqual(self.calls().splitlines()[0], "org.gnome.ScreenSaver SetActive b false")
        self.assertIn("vibration -A local.river.WhatsApp -E phone-incoming-call -P quiet -t 60 -w 60", self.calls())
        self.assertNotIn("vibration end", self.calls())
        self.sound("source-outputs"); time.sleep(1.5)
        self.assertIn("vibration ends", self.calls()); self.assertEqual(self.light(), "0")
        self.light("4"); self.event(); time.sleep(5)        # dark again during the call
        self.assertEqual(self.calls().count("SetActive"), 1)
        self.p.terminate(); self.assertNotIn("SECRET", self.p.stdout.read())

    def test_not_answered_goes_dark_again_then_a_second_call(self):
        self.notice(); self.sound(); time.sleep(5); self.assertEqual(self.light(), "0"); self.silence(); time.sleep(2)
        self.assertEqual(self.calls().count("vibration ends"), 1); self.assertEqual(self.light(), "4")
        time.sleep(3); self.notice(); self.sound(n=(6,)); time.sleep(5)
        self.assertEqual(self.calls().count("SetActive b false"), 2)

    def test_touched_and_declined_stays_lit(self):
        self.notice(); self.sound(); time.sleep(5); self.put("irq", IRQ % 6); self.silence(); time.sleep(2)
        self.assertIn("vibration ends", self.calls()); self.assertEqual(self.light(), "0")

    def test_long_sound_then_a_message(self):
        self.light("0"); self.sound(); time.sleep(5); self.light("4"); self.notice(); self.event(); time.sleep(6); self.quiet()

    def test_call_over_a_long_sound(self):
        self.sound(); time.sleep(5); self.quiet(); self.notice(); self.sound(n=(5, 6)); time.sleep(5)
        self.assertIn("SetActive b false", self.calls())
        self.sound(); time.sleep(2); self.assertIn("vibration ends", self.calls())      # the old sound goes on

    def test_notice_after_the_sound(self):
        self.sound(); time.sleep(2.5); self.notice(); time.sleep(2.5); self.assertIn("SetActive b false", self.calls())

    def test_pulseaudio_without_an_answer(self):
        self.notice(); self.sound(); time.sleep(1.5); (self.d / "broken").touch(); time.sleep(3); (self.d / "broken").unlink(); time.sleep(1.5)
        self.assertIn("SetActive b false", self.calls())
        (self.d / "broken").touch(); time.sleep(1.5); self.assertNotIn("vibration end", self.calls())

    def test_closed_while_it_rings(self):
        self.notice(); self.sound(); time.sleep(5); self.p.terminate(); self.p.wait(3); time.sleep(.5)
        self.assertIn("vibration ends", self.calls())

    def card(self, want):
        self.assertEqual((self.d / "card").read_text(), want)

    def test_microphone(self):
        self.sound("source-outputs", who=self.other); time.sleep(1); self.card(BOTTOM)      # somebody else records
        self.sound("source-outputs"); time.sleep(1); self.card(TOP); self.assertTrue((self.d / "note").exists())
        self.silence("source-outputs"); time.sleep(7); self.card(BOTTOM); self.assertFalse((self.d / "note").exists())

    def test_the_change_cuts_the_call_off_for_a_moment(self):
        for _ in range(3):          # recording and sound are gone and come back, as on River: one change, not one a second
            self.sound("source-outputs"); self.sound(); time.sleep(.7); self.silence("source-outputs"); self.silence(); time.sleep(1.5)
        self.assertEqual((self.d / "changes").read_text(), TOP + "\n")

    def test_muted_in_a_call(self):
        self.sound(); self.sound("source-outputs"); time.sleep(1); self.silence("source-outputs"); time.sleep(8); self.card(TOP)     # the other one still speaks
        self.silence(); time.sleep(7); self.card(BOTTOM)

    def test_chosen_by_the_call_screen_before_the_recording(self):
        self.sound(); time.sleep(.5); (self.d / "note").touch(); (self.d / "card").write_text(TOP); time.sleep(3); self.card(TOP)
        self.silence(); time.sleep(7); self.card(BOTTOM)

    def test_microphone_after_a_hard_end(self):
        self.sound("source-outputs"); time.sleep(1); self.p.kill(); self.p.wait(); self.p.stdout.close(); self.silence("source-outputs"); self.card(TOP)
        self.ring(); time.sleep(1.5); self.card(BOTTOM)

    def test_microphone_when_whatsapp_closes_in_a_call(self):
        self.sound("source-outputs"); time.sleep(1); self.fox.kill(); self.fox.wait(); self.put("source-outputs", "[]"); self.p.wait(9); self.card(BOTTOM)

    def test_headphones_and_a_chosen_top_microphone_stay(self):
        for c in ("HiFi (Headphones, Mic)", TOP):
            self.put("card", c); self.sound("source-outputs"); time.sleep(1); self.card(c); self.silence("source-outputs"); time.sleep(1); self.card(c)

    def test_message(self):
        self.notice(); self.sound(); time.sleep(2.6); self.silence(); time.sleep(3); self.quiet()

    def test_sound_without_a_notice(self):
        self.sound(); time.sleep(6); self.quiet()

    def test_old_notice(self):
        self.notice(); time.sleep(5); self.sound(); time.sleep(5); self.quiet()

    def test_other_firefox(self):
        self.notice(); self.sound(who=self.other); time.sleep(6); self.quiet()

    def test_other_program_notifies(self):
        self.notice("Chatty"); self.sound(); time.sleep(6); self.quiet()

    def test_lit_screen(self):
        (self.d / "light/panel/bl_power").write_text("0"); self.notice(); self.sound(); time.sleep(6); self.quiet()

    def test_paused(self):
        self.notice(); self.sound(on=False); time.sleep(6); self.quiet()

    def test_silent_phone(self):
        self.put("profile", 's "silent"'); self.notice(); self.sound(); time.sleep(5)
        self.assertIn("SetActive", self.calls()); self.assertNotIn("vibration", self.calls())

    def test_ends_with_firefox(self):
        self.fox.kill(); self.fox.wait(); self.p.wait(8)


if __name__ == "__main__":
    unittest.main()
