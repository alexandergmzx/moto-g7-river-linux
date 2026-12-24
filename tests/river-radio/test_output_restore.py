#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""river-radio-audio.sh and river-radio-post.sh leave the sound output as they found it.

Both run under dash and BusyBox sh against the made-up sound card in fake-sound, from copies
whose fixed paths point at a temporary folder. No sound, no phone, no FM receiver.
"""
from pathlib import Path
import json
import os
import signal
import subprocess
import tempfile
import time
import unittest

HERE = Path(__file__).resolve().parent
SCRIPTS = Path(os.environ.get("RADIO_SCRIPTS", HERE.parents[1] / "scripts"))
SHELLS = (["dash"], ["busybox", "sh"])
HP, SPK = "HiFi (Headphones, Mic)", "HiFi (Mic, Speaker)"
HP2, SPK2, EAR = "HiFi (Headphones, Mic2)", "HiFi (Mic2, Speaker)", "HiFi (Earpiece, Mic2)"
SET = "pactl set-card-profile alsa_card.platform-sound "


class Radio:
    def __init__(self, base, shell, profile, app=False, **state):
        self.t, self.shell, self.out = Path(base), shell, self.dir(base, "radio")
        bin_ = self.dir(base, "bin")
        for name in ("pactl", "amixer", "sudo", "arecord", "paplay"):
            (bin_ / name).symlink_to(HERE / "fake-sound")
        gauge = self.dir(base, "gauge")
        (gauge / "voltage_now").write_text("4000000\n")
        (gauge / "current_now").write_text("0\n")
        self.save(dict(profile=profile, default=None, suspended=False, volume={}, mute={}, **state)
                  | {"mixer": {"MultiMedia2 Mixer SLIMBUS_0_TX": "on",
                               "MultiMedia2 Mixer INTERNAL_FM_TX": "off"}})
        (self.t / "calls").touch()
        (self.t / "pcm").write_text("closed\n")
        for name in ("river-radio-audio.sh", "river-radio-post.sh"):
            s = (SCRIPTS / name).read_text()
            for a, b in (("/tmp/radio", self.out), ("/run/river-radio.sock", self.t / "sock"),
                         ("/usr/bin/amixer", "amixer"), ("/sys/class/power_supply/qcom-qg", gauge),
                         ("/proc/asound/card0/pcm1c/sub0/status", self.t / "pcm"),
                         ("\tsleep 2\n", "\tsleep 0.1\n"), ("sleep 1\n", "sleep 0.1\n")):
                s = s.replace(a, str(b))
            (self.t / name).write_text(s)
        self.env = {"PATH": f"{bin_}:{os.environ['PATH']}", "T": str(self.t), "RIVER_PIN": "0000",
                    "XDG_RUNTIME_DIR": str(self.t)}
        if app:   # as the unit of the radio app: no PIN, its own runtime folder
            del self.env["RIVER_PIN"]
            self.env["RUNTIME_DIRECTORY"] = str(self.dir(base, "river-fm"))

    @staticmethod
    def dir(base, name):
        d = Path(base) / name
        d.mkdir()
        return d

    def save(self, state):
        (self.t / "state.json").write_text(json.dumps(state))

    @property
    def state(self):
        return json.loads((self.t / "state.json").read_text())

    def start(self, output, owner=None):
        env = self.env | {"FM_OUT": output, "FM_V4L2_PID": str(owner or os.getpid())}
        self.log = open(self.t / "out", "w+")
        self.p = subprocess.Popen([*self.shell, self.t / "river-radio-audio.sh"], env=env,
                                  stdout=self.log, stderr=self.log, start_new_session=True)

    def wait(self, text):
        end = time.monotonic() + 20
        while time.monotonic() < end and self.p.poll() is None:
            if text in (self.t / "out").read_text():
                return
            time.sleep(0.02)
        raise AssertionError(f"no '{text}': " + (self.t / "out").read_text())

    def stop(self, sig=signal.SIGTERM):
        if sig == signal.SIGKILL:
            os.killpg(self.p.pid, sig)
        else:
            self.p.send_signal(sig)
        return self.done()

    def done(self):
        rc = self.p.wait(timeout=30)
        self.log.close()
        return rc

    def post(self):
        # the post script is for the legacy run, whose folder is fixed; here it is the owner's
        for d in self.t.glob("fm-audio.*"):
            f = d / "profile-before"
            if f.exists():
                f.rename(self.out / "profile-before")
        subprocess.run([*self.shell, self.t / "river-radio-post.sh"], env=self.env, check=True)

    def calls(self, start=SET):
        return [c.removeprefix(start) for c in (self.t / "calls").read_text().splitlines()
                if c.startswith(start)]


class OutputRestore(unittest.TestCase):
    def each(self, *profiles, **state):
        # one profile: under both shells; several: the shells take turns, to keep this short
        cases = zip(profiles * 2 if len(profiles) == 1 else profiles, SHELLS * 2)
        for profile, shell in cases:
            with tempfile.TemporaryDirectory() as d:
                yield profile, Radio(d, shell, profile, **state)

    def clean(self, r):
        self.assertFalse(r.state["suspended"])
        self.assertEqual(r.state["mixer"], {"MultiMedia2 Mixer SLIMBUS_0_TX": "on",
                                            "MultiMedia2 Mixer INTERNAL_FM_TX": "off"})

    def test_headphones_already_selected_never_switches(self):
        for profile, r in self.each(HP, HP2):
            r.start("headphones")
            r.wait("live: ")
            r.stop()
            self.assertEqual(r.calls(), [])
            self.assertEqual(r.state["profile"], profile)
            self.clean(r)

    def test_headphones_selected_first_then_given_back(self):
        for profile, r in self.each(SPK, SPK2, EAR):
            r.start("headphones")
            r.wait("live: ")
            self.assertEqual(r.state["profile"], HP)
            self.assertIn("HiFi__Headphones__sink at 60 %", (r.t / "out").read_text())
            r.stop()
            self.assertEqual(r.calls(), [HP, profile])
            self.clean(r)

    def test_speaker_gives_back_what_was_selected(self):
        for profile, r in self.each(HP, HP2, SPK):
            r.start("speaker")
            r.wait("live: ")
            self.assertEqual(r.state["profile"], SPK)
            r.stop()
            self.assertEqual(r.state["profile"], profile)
            self.clean(r)

    def test_bluetooth_card_is_not_mistaken_for_the_sound_card(self):
        for profile, r in self.each(HP, bluetooth=True):
            r.start("speaker")
            r.wait("live: ")
            r.stop()
            self.assertEqual(r.calls(), [SPK, HP])

    def test_post_after_a_killed_run(self):
        for profile, r in self.each(HP, SPK, SPK2):
            r.start("speaker" if profile == HP else "headphones")
            r.wait("live: ")
            r.stop(signal.SIGKILL)
            self.assertNotEqual(r.state["profile"], profile)
            r.post()
            self.assertEqual(r.state["profile"], profile)
            self.assertFalse((r.out / "profile-before").exists())
            self.assertIn("sudo systemctl stop river-radio", r.calls(""))
            self.clean(r)

    def test_post_without_a_saved_profile_changes_none(self):
        for profile, r in self.each(HP, SPK):
            r.post()
            self.assertEqual(r.calls(), [])
            self.assertEqual(r.state["profile"], profile)

    def test_stopped_right_after_the_switch(self):
        for profile, r in self.each(SPK):
            r.start("headphones")
            end = time.monotonic() + 10
            while not r.calls() and time.monotonic() < end:
                time.sleep(0.01)
            r.stop()
            self.assertEqual(r.calls(), [HP, SPK])

    def test_no_headphones_profile_stops_untouched(self):
        for profile, r in self.each(SPK, profiles=[SPK]):
            r.start("headphones")
            self.assertEqual(r.done(), 3)
            self.assertIn("no Headphones profile", (r.t / "out").read_text())
            self.assertEqual(r.calls(), [])

    def test_failed_switch_goes_back(self):
        for profile, r in self.each(SPK, refuse=HP):
            r.start("headphones")
            self.assertEqual(r.done(), 3)
            self.assertEqual(r.calls(), [HP, SPK])

    def test_failed_restore_is_said(self):
        for profile, r in self.each(SPK, refuse=SPK):
            r.start("headphones")
            r.wait("live: ")
            r.stop()
            self.assertIn(f"WARNING: sound output not restored, it was {SPK}", (r.t / "out").read_text())
            self.clean(r)

    def test_low_battery_after_the_switch_goes_back(self):
        for profile, r in self.each(SPK):
            (r.t / "gauge/voltage_now").write_text("3600000\n")
            r.start("headphones")
            self.assertEqual(r.done(), 3)
            self.assertIn("V_est below", (r.t / "out").read_text())
            self.assertEqual(r.state["profile"], SPK)

    # --- the radio app: no PIN, no sudo, everything put back after a hard kill ---

    def app_post(self, r):
        subprocess.run([*r.shell, r.t / "river-radio-post.sh"], check=True,
                       env=r.env | {"FM_V4L2_PID": str(os.getpid())})

    def everything(self, r, profile):
        self.clean(r)
        self.assertEqual(r.state["profile"], profile)
        for sink, volume in r.state["volume"].items():
            self.assertEqual(volume, [52429, 52429], sink)
        self.assertFalse([c for c in r.calls("") if c.startswith("sudo")], "the app has no sudo")

    def test_app_normal_stop_then_post_changes_nothing_more(self):
        for profile, r in self.each(HP, SPK, SPK2, EAR, app=True):
            r.start("speaker" if profile == HP else "headphones")
            r.wait("live: ")
            r.stop()
            self.everything(r, profile)
            before = r.calls("")
            self.app_post(r)
            self.assertEqual(r.calls(""), before)

    def test_app_killed_hard_while_playing(self):
        for profile, r in self.each(HP, SPK, SPK2, EAR, app=True):
            r.start("speaker" if profile == HP else "headphones")
            r.wait("live: ")
            r.stop(signal.SIGKILL)
            self.assertTrue(r.state["suspended"])
            self.app_post(r)
            self.everything(r, profile)

    def test_app_killed_hard_at_every_change(self):
        """Kill right after the n-th change to the sound card, for every n."""
        for shell in SHELLS:
            for n in range(1, 8):
                with self.subTest(shell=shell[0], n=n), tempfile.TemporaryDirectory() as d:
                    r = Radio(d, shell, SPK, app=True)
                    r.start("headphones")
                    end = time.monotonic() + 20
                    while time.monotonic() < end and r.p.poll() is None and len(r.calls("")) < n:
                        if "live: " in (r.t / "out").read_text():
                            break
                        time.sleep(0.002)
                    r.stop(signal.SIGKILL)
                    self.app_post(r)
                    self.everything(r, SPK)

    def test_app_step_refused_once_is_put_back_by_post(self):
        for step in ("pactl suspend-source", "pactl set-sink-volume", "pactl set-card-profile",
                     "amixer cset name=MultiMedia2 Mixer INTERNAL_FM_TX", "amixer cset name=MultiMedia2 Mixer SLIMBUS_0_TX"):
            for profile, r in self.each(SPK, app=True):
                with self.subTest(step=step):
                    r.start("headphones")
                    r.wait("live: ")
                    (r.t / "refuse-once").write_text(step)
                    r.stop()
                    self.assertFalse((r.t / "refuse-once").exists())
                    self.assertIn("WARNING: ", (r.t / "out").read_text())
                    self.assertTrue((r.t / "river-fm/dirty").exists())
                    self.app_post(r)
                    self.everything(r, profile)
                    self.assertFalse((r.t / "river-fm/dirty").exists())

    def test_app_owner_gone(self):
        for profile, r in self.each(SPK, app=True):
            owner = subprocess.Popen(["sleep", "60"])
            r.start("headphones", owner.pid)
            r.wait("live: ")
            owner.kill()
            owner.wait()
            self.assertEqual(r.done(), 0)
            self.everything(r, profile)

    def test_capture_in_use_stops_before_routing(self):
        for profile, r in self.each(SPK, app=True):
            (r.t / "pcm").write_text("state: RUNNING\nowner_pid   : 1\n")
            r.start("headphones")
            self.assertEqual(r.done(), 3)
            self.assertIn("held by another program", (r.t / "out").read_text())
            self.assertFalse(r.calls("amixer"))
            self.everything(r, profile)

    def test_legacy_run_still_needs_the_pin(self):
        for profile, r in self.each(HP):
            env = {k: v for k, v in r.env.items() if k != "RIVER_PIN"}
            p = subprocess.run([*r.shell, r.t / "river-radio-audio.sh"], env=env, capture_output=True)
            self.assertEqual(p.returncode, 2)


if __name__ == "__main__":
    unittest.main()
