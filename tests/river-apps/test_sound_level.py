#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The sound level meter (apps/thirdparty/decibelpocket): made-up signals through the engine, the reader of the
microphone with a made-up parec and pactl, and the window on a hidden display.

No microphone, no sound, no window on this desktop. The window part needs weston, dbus-run-session and the GTK 4
typelibs (as test_radio_window.py) and is skipped without them.
Usage: test_sound_level.py [FOLDER]    FOLDER: where to put the screenshots
"""
from array import array
import math
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest

HERE = Path(__file__).resolve().parent
APP = HERE.parents[1] / "apps/thirdparty/decibelpocket"
GI = HERE.parents[1] / "build/river-apps/gi/root/usr/lib/x86_64-linux-gnu/girepository-1.0"
sys.dont_write_bytecode = True
sys.path.insert(0, str(APP))
import dsp  # noqa: E402
import microphone  # noqa: E402
from meter import LevelMeter  # noqa: E402

RATE, BLOCK = microphone.RATE, microphone.BLOCK
SHOTS = None


def sine(freq, db, seconds, offset=0):
    """A sine; 0 dB is one that just reaches full scale."""
    top = 32767 * 10 ** (db / 20)
    return array("h", (round(offset + top * math.sin(2 * math.pi * freq * i / RATE)) for i in range(int(RATE * seconds))))


def feed(meter, samples):
    return [r for i in range(0, len(samples), BLOCK) if (r := meter.process(samples[i:i + BLOCK]))]


class Levels(unittest.TestCase):
    def test_one_kilohertz(self):
        for db in (-3, -20, -40, -60, -75):
            m = LevelMeter(RATE)
            last = feed(m, sine(1000, db, 2, offset=0 if db < -40 else 200))[-1]
            for value in (last["FAST"], last["SLOW"], m.stats["FAST"].leq_db(), m.stats["SLOW"].lmax):
                self.assertAlmostEqual(value, db, delta=0.5)

    def test_a_weighting(self):
        # The exact curve of IEC 61672-1, annex E, and the class 2 limits of the 2013 edition (table 3)
        def exact(f):
            a = lambda f: (12194.217**2 * f**4 / ((f**2 + 20.598997**2) * (f**2 + 12194.217**2)          # noqa: E731
                           * math.sqrt((f**2 + 107.65265**2) * (f**2 + 737.86223**2))))
            return 20 * math.log10(a(f) / a(1000))
        for freq, table, below, above in ((100, -19.1, 1.5, 1.5), (1000, 0, 1, 1), (10000, -2.5, 99, 5)):
            self.assertAlmostEqual(exact(freq), table, delta=0.06)
            got = feed(LevelMeter(RATE), sine(freq, -10, 1))[-1]["FAST"] + 10
            self.assertTrue(table - below <= got <= table + above, (freq, got))
            self.assertAlmostEqual(got, table, delta=0.5)      # what this filter does in fact

    def test_fast_and_slow(self):
        m = LevelMeter(RATE)
        feed(m, sine(1000, -20, 3))
        after = feed(m, array("h", bytes(2 * RATE)))
        # the level falls by 34.7 dB a second with fast and by 4.3 dB a second with slow
        self.assertAlmostEqual(after[2]["FAST"], -20 - 0.3 * 34.74, delta=0.5)
        self.assertAlmostEqual(after[9]["SLOW"], -20 - 4.34, delta=0.3)

    def test_average_is_of_the_energy(self):
        m = LevelMeter(RATE)
        feed(m, sine(1000, -20, 2.5) + sine(1000, -40, 2))
        self.assertAlmostEqual(m.stats["FAST"].leq_db(), -20 - 10 * math.log10(2 / 1.01), delta=0.1)

    def test_the_click_at_the_start_does_not_count(self):
        m = LevelMeter(RATE)
        samples = sine(1000, -50, 2)
        samples[0:200] = array("h", [20000] * 200)
        feed(m, samples)
        self.assertLess(m.stats["FAST"].lmax, -49)

    def test_processor_use(self):
        minute = sine(1000, -30, 1) * 60
        m = LevelMeter(RATE)
        t = time.process_time()
        feed(m, minute)
        used = time.process_time() - t
        print(f"processor time for one minute of sound: {used:.2f} s")
        self.assertLess(used, 6)


class Fakes(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = Path(t.name)
        for d in ("bin", "fake", "run", "config"):
            (self.dir / d).mkdir(mode=0o700)
        for name in ("parec", "pactl"):
            (self.dir / "bin" / name).write_text(
                f"#!/bin/sh\nFAKE_NAME={name} exec '{sys.executable}' '{HERE / 'sound_level_fakes.py'}' \"$@\"\n")
            (self.dir / "bin" / name).chmod(0o755)
        self.env = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "WAYLAND_DISPLAY")} | {
            "PATH": f"{self.dir}/bin:{os.environ['PATH']}", "FAKE_SOUND": str(self.dir / "fake"),
            "XDG_RUNTIME_DIR": str(self.dir / "run"), "XDG_CONFIG_HOME": str(self.dir / "config"),
            "PULSE_SERVER": "unix:/nonexistent"}
        (self.dir / "fake/source").write_text('{"index": 5, "mute": "no", "volume": 32768}')
        (self.dir / "fake/sound").write_text("-30")

    def parec(self):
        return [int(p.name[4:]) for p in (self.dir / "fake").glob("pid.*") if Path("/proc", p.name[4:]).exists()]

    def wait(self, what, seconds=5):
        end = time.monotonic() + seconds
        while not what() and time.monotonic() < end:
            time.sleep(0.02)
        self.assertTrue(what())

    def test_microphone_is_released(self):
        code = (f"import sys; sys.dont_write_bytecode = True; sys.path.insert(0, {str(APP)!r}); import microphone, time\n"
                "m = microphone.Microphone(); m.start()\n"
                "sys.stdin.readline(); m.stop(); m.join(2); print(m.is_alive(), flush=True); time.sleep(9)")
        for how in ("stop", signal.SIGTERM, signal.SIGKILL, "stalled"):
            with self.subTest(how=how):
                p = subprocess.Popen([sys.executable, "-c", code], env=self.env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
                try:
                    self.wait(self.parec)
                    if how == "stop":
                        p.stdin.write("\n")
                        p.stdin.flush()
                        self.assertEqual(p.stdout.readline(), "False\n")
                    elif how == "stalled":       # then no broken pipe would end parec
                        (self.dir / "fake/sound").write_text("stall")
                        time.sleep(0.3)
                        p.kill()
                    else:
                        p.send_signal(how)
                    self.wait(lambda: not self.parec(), 1)
                finally:
                    p.kill()
                    p.communicate()

    def test_window(self):
        env = self.env | {"GSK_RENDERER": "cairo", "GDK_BACKEND": "wayland", "GSETTINGS_BACKEND": "memory", "GTK_A11Y": "none"}
        if GI.is_dir():
            env["GI_TYPELIB_PATH"] = str(GI)
        probe = "import gi; gi.require_version('Gtk','4.0'); gi.require_version('Adw','1')"
        missing = [t for t in ("weston", "dbus-run-session") if not shutil.which(t)]
        if missing or subprocess.run([sys.executable, "-c", probe], env=env, capture_output=True).returncode:
            print("sound level window: SKIPPED, needs", ", ".join(missing) or "the GTK 4 typelibs")
            return
        out = Path(SHOTS or self.dir)
        out.mkdir(parents=True, exist_ok=True)
        bus = self.dir / "bus.conf"        # a bus of its own that starts no service
        bus.write_text('<busconfig><type>session</type><listen>unix:tmpdir=/tmp</listen><policy context="default">'
                       '<allow send_destination="*" eavesdrop="true"/><allow eavesdrop="true"/><allow own="*"/></policy></busconfig>')
        weston = subprocess.Popen(["weston", "--backend=headless", "--socket=hidden", "--width=540", "--height=1200",
                                   "--idle-time=0", "--no-config"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            self.wait((self.dir / "run/hidden").exists, 10)
            p = subprocess.run(["dbus-run-session", f"--config-file={bus}", "--", sys.executable, HERE / "sound_level_window.py", out],
                               env=env | {"WAYLAND_DISPLAY": "hidden"}, timeout=90)
        finally:
            weston.terminate()
            weston.wait()
        self.assertEqual(p.returncode, 0)


if __name__ == "__main__":
    if len(sys.argv) > 1 and not sys.argv[1].startswith("-"):
        SHOTS = str(Path(sys.argv.pop(1)).resolve())
    unittest.main()
