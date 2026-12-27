#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""apps/river-call-audio with a made-up sound card, then over a private D-Bus with made-up pactl and amixer."""
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
HELPER = HERE.parents[1] / "apps/river-call-audio/river-call-audio"
loader = SourceFileLoader("call_audio", str(HELPER))
m = module_from_spec(spec_from_loader("call_audio", loader))
loader.exec_module(m)
m.log = lambda text: None
MIC = {"Mic": "IN1L", "Mic2": "IN2L", "Mic3": "IN2R"}


class Card:
    def __init__(self, output="Speaker", mic="Mic", plug=False):
        self.now, self.plug, self.feeds, self.slider, self.gain = (output, mic), plug, [MIC[mic]] * 2, -20.0, 32
        self.fail, self.live = set(), []

    def profile(self):
        return self.now

    def set_profile(self, output, mic):
        if "profile" in self.fail:
            return False
        self.now, self.feeds = (output, mic), [MIC[mic]] * 2
        return True

    def volume(self):
        return self.slider if self.now[0] == "Speaker" else None

    def set_gain(self, gain):
        assert 0 <= gain <= 32
        self.gain = gain
        return True

    def plugged(self):
        return self.plug

    def sources(self):
        return list(self.feeds)

    def connect(self, source):
        if "mute" in self.fail:
            return False
        self.feeds = [source] * 2
        return True


class Logic(unittest.TestCase):
    def start(self, **kw):
        self.card, self.modem = Card(**kw), 0
        self.a = m.CallAudio(self.card, calls=lambda: self.modem)
        return self.card, self.a

    def test_starts_on_the_earpiece_and_goes_back(self):
        c, a = self.start(output="Speaker", mic="Mic3")
        self.assertTrue(a.do("SelectMode", True))
        self.assertEqual(c.now, ("Earpiece", "Mic"))
        self.assertEqual(a.state(), {"AudioMode": 1, "SpeakerState": 0, "MicState": 1})
        self.assertTrue(a.do("SelectMode", False))
        self.assertEqual((c.now, c.gain), (("Speaker", "Mic3"), 32))

    def test_starts_on_headphones_only_with_the_plug_in(self):
        for before in ("Speaker", "Headphones"):
            for plug, output in ((True, "Headphones"), (False, "Earpiece")):
                c, a = self.start(output=before, plug=plug)
                a.do("SelectMode", True)
                self.assertEqual(c.now[0], output)

    def test_unknown_plug_keeps_chosen_headphones(self):
        c, a = self.start(output="Headphones", plug=None)
        a.do("SelectMode", True)
        self.assertEqual(c.now[0], "Headphones")
        c, a = self.start(output="Speaker", plug=None)
        a.do("SelectMode", True)
        self.assertEqual(c.now[0], "Earpiece")

    def test_speaker_button_and_volume(self):
        c, a = self.start()
        a.do("SelectMode", True)
        self.assertTrue(a.do("EnableSpeaker", True))
        a.look()
        self.assertEqual((c.now, c.gain, a.state()["SpeakerState"]), (("Speaker", "Mic2"), 32, 1))   # full, wherever the slider is
        c.slider = -26.0; a.look()
        self.assertEqual(c.gain, 26)
        a.do("EnableSpeaker", True); a.look()               # pressed twice: nothing changes
        self.assertEqual(c.gain, 26)
        c.slider = -90.0; a.look()
        self.assertEqual(c.gain, 0)
        c.slider = -10.0; a.look()                          # above the place where it began: never above the full level
        self.assertEqual(c.gain, 32)
        c.slider = -11.0; a.look()                          # and the next step down is heard at once
        self.assertEqual(c.gain, 31)
        a.do("EnableSpeaker", False)
        self.assertEqual(c.now, ("Earpiece", "Mic"))
        a.do("EnableSpeaker", True)
        c.slider = -15.0; a.look(); c.slider = -20.0; a.look()
        self.assertEqual(c.gain, 27)
        a.do("SelectMode", False)
        self.assertEqual((c.now, c.gain), (("Speaker", "Mic"), 32))         # music has its own level back

    def test_gain_is_full_after_a_call_that_stays_on_the_speaker(self):
        c, a = self.start(output="Earpiece")
        a.do("SelectMode", True); c.set_profile("Speaker", "Mic"); a.look(); c.slider = -30.0; a.look()
        self.assertEqual(c.gain, 22)
        a.do("SelectMode", False)
        self.assertEqual((c.now, c.gain), (("Speaker", "Mic"), 32))

    def test_a_second_call_that_ends_changes_nothing(self):
        c, a = self.start()
        a.do("SelectMode", True); a.do("SelectMode", True); a.do("MuteMic", True)
        self.modem = 1
        self.assertTrue(a.do("SelectMode", False))
        self.assertEqual((c.now, c.feeds, a.state()["AudioMode"]), (("Earpiece", "Mic"), ["None"] * 2, 1))
        self.modem = 0
        a.do("SelectMode", False)
        self.assertEqual((c.now, c.feeds, a.state()["AudioMode"]), (("Speaker", "Mic"), ["IN1L"] * 2, 0))

    def test_calls_that_vanish(self):
        c, a = self.start()
        a.do("SelectMode", True); a.do("MuteMic", True)
        for self.modem in (0, 0, 0, 0):                     # over the internet: the modem never has one
            a.look_for_calls()
        self.assertTrue(a.call)
        for self.modem in (1, None, None, None, None, 0, 1, 0, 0):      # no answer never unmutes; one call may end late
            a.look_for_calls()
            self.assertEqual((a.call, c.feeds), (True, ["None"] * 2))
        a.look_for_calls()
        self.assertEqual((a.call, c.now, c.feeds), (False, ("Speaker", "Mic"), ["IN1L"] * 2))

    def test_mute_holds_through_every_change(self):
        c, a = self.start()
        a.do("SelectMode", True)
        self.assertTrue(a.do("MuteMic", True))
        self.assertEqual((c.feeds, a.state()["MicState"]), (["None"] * 2, 0))
        for step in (("EnableSpeaker", True), ("EnableSpeaker", False)):
            a.do(*step)
            self.assertEqual(c.feeds, ["None"] * 2)
        c.plug = True; a.look()
        self.assertEqual((c.now[0], c.feeds), ("Headphones", ["None"] * 2))
        c.set_profile("Speaker", "Mic"); a.look()           # the user, in the settings
        self.assertEqual(c.feeds, ["None"] * 2)
        a.do("MuteMic", False)
        self.assertEqual(c.feeds, ["IN1L"] * 2)
        a.do("MuteMic", True); a.do("SelectMode", False)
        self.assertEqual((c.feeds, a.state()["MicState"]), (["IN1L"] * 2, 1))

    def test_a_failed_mute_is_not_shown_as_muted(self):
        c, a = self.start()
        a.do("SelectMode", True)
        c.fail.add("mute")
        self.assertFalse(a.do("MuteMic", True))
        self.assertEqual(a.state()["MicState"], 1)

    def test_a_failed_output_is_not_shown_as_speaker(self):
        c, a = self.start(output="Earpiece")
        a.do("SelectMode", True)
        c.fail.add("profile")
        self.assertFalse(a.do("EnableSpeaker", True))
        self.assertEqual(a.state()["SpeakerState"], 0)

    def test_plug_during_a_call(self):
        c, a = self.start()
        a.do("SelectMode", True)
        c.plug = True; a.look()
        self.assertEqual(c.now[0], "Headphones")
        c.plug = False; a.look()
        self.assertEqual(c.now[0], "Earpiece")
        c.plug = True; a.look(); a.do("EnableSpeaker", True)
        c.plug = False; a.look()
        self.assertEqual(c.now[0], "Speaker")               # chosen with the button: pulling the plug leaves it

    def test_a_choice_in_the_settings_stays(self):
        c, a = self.start()
        a.do("SelectMode", True)
        c.set_profile("Headphones", "Mic")
        a.do("SelectMode", False)
        self.assertEqual(c.now, ("Headphones", "Mic"))

    def test_speaker_chosen_in_the_settings_can_be_turned_off(self):
        c, a = self.start(output="Earpiece")
        a.do("SelectMode", True)
        c.set_profile("Speaker", "Mic")
        a.do("EnableSpeaker", False)
        self.assertEqual(c.now[0], "Earpiece")

    def test_twenty_calls_leave_everything_as_it_was(self):
        c, a = self.start()
        for i in range(20):
            a.do("SelectMode", True); a.do("SelectMode", True)
            a.do("EnableSpeaker", True); a.do("MuteMic", bool(i % 2)); a.do("EnableSpeaker", bool(i % 3))
            a.do("SelectMode", False); a.do("SelectMode", False)
            self.assertEqual((c.now, c.gain, c.feeds), (("Speaker", "Mic"), 32, ["IN1L"] * 2))

    def test_started_again_while_muted(self):
        c = Card(output="Earpiece"); c.feeds = ["None"] * 2
        a = m.CallAudio(c)
        self.assertEqual(a.state()["MicState"], 0)
        a.do("SelectMode", False)
        self.assertEqual(c.feeds, ["IN1L"] * 2)


PACTL = r"""#!/bin/bash
cd "$FAKE"; echo "pactl $*" >>log
case "$*" in
"-f json list cards") printf '[{"name":"other","active_profile":"off"},{"name":"alsa_card.platform-sound","active_profile":"%s"}]' "$(cat profile)" ;;
"set-card-profile alsa_card.platform-sound "*) printf %s "${*:3}" >profile
  case "$3 $4" in *Mic2*) n=10 ;; *Mic3*) n=11 ;; *) n=8 ;; esac; echo $n >"SLIMTX1 Input 1"; echo $n >"SLIMTX2 Input 1" ;;
get-sink-volume*) grep -q Speaker profile || { echo "No such entity" >&2; exit 1; }
  v=$(cat level); echo "Volume: front-left: $v /  46% / -20.00 dB,   front-right: $v /  46% / -20.00 dB" ;;
*) echo "unknown: $*" >&2; exit 1 ;; esac
"""
AMIXER = r"""#!/bin/bash
cd "$FAKE"; echo "amixer $*" >>log
items=(None 1 2 3 4 5 6 7 IN1L IN1R IN2L IN2R)
case "$*" in
*"iface=CARD,name='Headphone Jack'") printf "numid=281,iface=CARD,name='Headphone Jack'\n  ; type=BOOLEAN,access=r-------,values=1\n  : values=%s\n" "$(cat plug)" ;;
"-c0 cget name='SLIMTX"*) c=${3#name=\'}; c=${c%\'}; echo "numid=407,iface=MIXER,name='$c'"
  echo "  ; type=ENUMERATED,access=rw------,values=1,items=148"
  for i in "${!items[@]}"; do echo "  ; Item #$i '${items[i]}'"; done; echo "  : values=$(cat "$c")" ;;
"-q -c0 cset name='AIF1TX1 Input 1 Volume' "*) echo "$5" >gain ;;
"-q -c0 cset name='SLIMTX"*) c=${4#name=\'}; c=${c%\'}
  for i in "${!items[@]}"; do [ "${items[i]}" != "$5" ] || { echo $i >"$c"; exit 0; }; done; exit 1 ;;
*) echo "unknown: $*" >&2; exit 1 ;; esac
"""
SESSION = r"""
set -e
call() { gdbus call --session --dest org.mobian_project.CallAudio --object-path /org/mobian_project/CallAudio --method "$@"; }
prop() { call org.freedesktop.DBus.Properties.Get org.mobian_project.CallAudio "$1"; }
"$HELPER" 2>"$FAKE/helper" &
gdbus wait --session --timeout 10 org.mobian_project.CallAudio
gdbus monitor --session --dest org.mobian_project.CallAudio >"$FAKE/signals" & sleep 0.5
I=org.mobian_project.CallAudio
call $I.SelectMode 1; cat "$FAKE/profile"; echo
call $I.EnableSpeaker true; cat "$FAKE/profile"; echo; sleep 0.7; cat "$FAKE/gain"; prop SpeakerState
echo 23000 >"$FAKE/level"; sleep 0.8; cat "$FAKE/gain"
call $I.MuteMic true; cat "$FAKE/SLIMTX1 Input 1" "$FAKE/SLIMTX2 Input 1"; prop MicState
echo on >"$FAKE/plug"; sleep 1.2; cat "$FAKE/profile"; echo; cat "$FAKE/SLIMTX2 Input 1"; prop SpeakerState
call $I.SelectMode 0; cat "$FAKE/profile"; echo; cat "$FAKE/gain" "$FAKE/SLIMTX1 Input 1"; prop MicState
call $I.SelectMode 7 2>&1 | grep -o 'Invalid mode 7'
sleep 0.3; "$HELPER" || echo "second helper: $?"
kill %1 %2
"""


@unittest.skipUnless(shutil.which("dbus-run-session") and shutil.which("gdbus"), "no D-Bus tools")
class Bus(unittest.TestCase):
    def test_over_dbus(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            for name, text in (("pactl", PACTL), ("amixer", AMIXER)):
                (t / name).write_text(text); (t / name).chmod(0o755)
            for name, text in (("profile", "HiFi (Mic, Speaker)"), ("level", "30000\n"), ("plug", "off\n"), ("gain", "5\n"),
                               ("SLIMTX1 Input 1", "8\n"), ("SLIMTX2 Input 1", "8\n"), ("log", "")):
                (t / name).write_text(text)
            env = {**os.environ, "FAKE": str(t), "HELPER": str(HELPER), "PATH": f"{t}:{os.environ['PATH']}"}
            p = subprocess.run(["dbus-run-session", "--", "bash", "-c", "export DBUS_SYSTEM_BUS_ADDRESS=$DBUS_SESSION_BUS_ADDRESS\n" + SESSION], env=env, capture_output=True, text=True,
                               timeout=50)
            self.assertEqual(p.stdout.split("\n"), """(true,)
HiFi (Earpiece, Mic)
(true,)
HiFi (Mic2, Speaker)
32
(<uint32 1>,)
25
(true,)
0
0
(<uint32 0>,)
HiFi (Headphones, Mic)
0
(<uint32 0>,)
(true,)
HiFi (Mic, Speaker)
32
8
(<uint32 1>,)
Invalid mode 7
second helper: 1
""".split("\n"), p.stderr + (t / "helper").read_text())
            signals = (t / "signals").read_text()
            for s in ("'AudioMode': <uint32 1>", "'SpeakerState': <uint32 1>", "'MicState': <uint32 0>", "'MicState': <uint32 1>"):
                self.assertIn(s, signals)
            self.assertNotIn("unknown", (t / "helper").read_text())


if __name__ == "__main__":
    unittest.main()
