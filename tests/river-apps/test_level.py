#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The spirit level: reader, direction and zero point with made-up sensor files; its window on a hidden display.

Usage: test_level.py [FOLDER]. With a folder the window's screenshots are kept there. No sound, no window on this
desktop. The window part is skipped when weston, dbus-run-session, pycairo or the GTK 4 typelibs are missing.
"""
import errno
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
APP = HERE.parents[1] / "apps/thirdparty/sensor-suite-level"
GI = HERE.parents[1] / "build/river-apps/gi/root/usr/lib/x86_64-linux-gnu/girepository-1.0"
sys.path[:0] = [str(APP), str(HERE)]
try:
    from gi.repository import GLib
except ImportError:
    print("spirit level: SKIPPED, needs PyGObject")
    sys.exit(0)
import iio_accel  # noqa: E402
from level_sensor import Chip, make_sensor, set_raw  # noqa: E402

# a private message bus that starts no services of this desktop
BUS = """<!DOCTYPE busconfig PUBLIC "-//freedesktop//DTD D-Bus Bus Configuration 1.0//EN"
 "http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd">
<busconfig><type>session</type><listen>unix:tmpdir=/tmp</listen><policy context="default">
<allow send_destination="*" eavesdrop="true"/><allow eavesdrop="true"/><allow own="*"/></policy></busconfig>
"""
SHOTS = Path(sys.argv.pop(1)).resolve() if len(sys.argv) > 1 and not sys.argv[1].startswith("-") else None


class Direction(unittest.TestCase):
    """Raw values measured on the phone: devices/river/logs, 2026-12-11 (river18) and 2026-12-18 (rotation)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dev = make_sensor(Path(self.tmp.name))

    def tilt(self, *raw):
        set_raw(self.dev, *raw)
        return iio_accel.tilt(*iio_accel.Accelerometer.find(self.tmp.name).read())

    def test_measured_poses(self):
        roll, pitch = self.tilt(-287, 16614, -65)
        self.assertGreater(pitch, 85, "upright: the bubble is at the top edge")
        roll, pitch = self.tilt(-16188, -64, -2863)
        self.assertGreater(roll, 75, "turned left, right edge up: the bubble is at the right edge")
        roll, pitch = self.tilt(15426, 1705, -2388)
        self.assertLess(roll, -75, "turned right, left edge up: the bubble is at the left edge")

    def test_flat(self):
        roll, pitch = self.tilt(-13, 673, -16572)
        self.assertAlmostEqual(roll, 0.04, delta=0.02)
        self.assertAlmostEqual(pitch, 2.33, delta=0.02)
        x, y, z = iio_accel.Accelerometer.find(self.tmp.name).read()
        self.assertAlmostEqual(z, 9.91, delta=0.02)

    def test_sign_turns_both_axes(self):
        before = self.tilt(1000, 2000, -16000)
        iio_accel.BUBBLE_SIGN = -iio_accel.BUBBLE_SIGN
        try:
            after = self.tilt(1000, 2000, -16000)
        finally:
            iio_accel.BUBBLE_SIGN = -iio_accel.BUBBLE_SIGN
        self.assertEqual(before, tuple(-v for v in after))

    def test_matrix_files(self):
        for name in iio_accel.MATRIX_FILES:
            with tempfile.TemporaryDirectory() as t:
                make_sensor(Path(t), matrix_file=name, matrix="0, 1, 0; 1, 0, 0; 0, 0, 1", raw=(1000, 2000, 16000))
                x, y, z = iio_accel.Accelerometer.find(t).read()
                self.assertAlmostEqual(x / y, 2.0)

    def test_odd_files_are_errors(self):
        for change in ({"matrix": "1, 0; 0, 1"}, {"matrix": ""}, {"matrix_file": "other"}, {"raw": (0, 0, 0)}):
            with self.subTest(change), tempfile.TemporaryDirectory() as t, self.assertRaises(ValueError):
                make_sensor(Path(t), **change)
                iio_accel.Accelerometer.find(t).read()

    def test_no_sensor(self):
        self.assertIsNone(iio_accel.Accelerometer.find("/nonexistent"))
        (self.dev / "name").write_text("lsm6dsm_gyro\n")
        self.assertIsNone(iio_accel.Accelerometer.find(self.tmp.name))


class Reader(unittest.TestCase):
    def test_thread(self):
        with tempfile.TemporaryDirectory() as t:
            iio_accel.IIO_BASE, iio_accel.RETRY, iio_accel.INTERVAL = t, 0.05, 0.02
            samples, faults, threads = [], [], set()

            def on_sample(*xyz):
                samples.append(xyz)
                threads.add(threading.current_thread())

            reader = iio_accel.AccelReader(on_sample, faults.append)

            def until(what, seconds=3):
                end = time.monotonic() + seconds
                while not what() and time.monotonic() < end:
                    GLib.MainContext.default().iteration(False)
                    time.sleep(0.002)
                return bool(what())

            self.assertFalse(until(lambda: samples or faults, 0.1), "nothing before start")
            reader.start()
            self.assertTrue(until(lambda: "missing" in faults))
            dev = make_sensor(Path(t))
            self.assertTrue(until(lambda: len(samples) > 3))
            self.assertEqual(threads, {threading.main_thread()}, "delivered on the main loop")
            (dev / "in_accel_y_raw").unlink()
            self.assertTrue(until(lambda: "broken" in faults))
            set_raw(dev, 1, 2, -16000)
            n = len(samples)
            self.assertTrue(until(lambda: len(samples) > n), "goes on after a fault")
            reader.pause()
            until(lambda: False, 0.1)
            n = len(samples)
            self.assertFalse(until(lambda: len(samples) > n, 0.15), "nothing while paused")
            reader.close()
            end = time.monotonic() + 2
            while time.monotonic() < end and any(x.name == "accelerometer" for x in threading.enumerate()):
                time.sleep(0.01)
            self.assertFalse(any(x.name == "accelerometer" for x in threading.enumerate()), "the thread ends")


class Readings(unittest.TestCase):
    """The reader with a sensor that takes its time or fails."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        make_sensor(Path(tmp.name), raw=(-1430, 860, -16300))
        self.chip = Chip(416)
        patch = mock.patch.multiple(iio_accel, create=True, IIO_BASE=tmp.name, INTERVAL=0.1, GAP=0.02, RETRY=0.3,
                                    open=self.chip.open)
        patch.start()
        self.addCleanup(patch.stop)
        self.samples, self.faults = [], []
        reader = iio_accel.AccelReader(lambda *xyz: self.samples.append(xyz), self.faults.append)
        self.addCleanup(self.end, reader)
        reader.start()

    def end(self, reader):
        reader.close()
        for thread in threading.enumerate():
            if thread.name == "accelerometer":
                thread.join(3)

    def run_for(self, seconds, each=lambda: None):
        """The number of readings in this time."""
        before, end = len(self.samples), time.monotonic() + seconds
        while time.monotonic() < end:
            each()
            GLib.MainContext.default().iteration(False)
            time.sleep(0.002)
        return len(self.samples) - before

    def check(self):
        self.assertEqual(self.faults, [])
        for sample in self.samples:
            roll, pitch = iio_accel.tilt(*sample)
            self.assertAlmostEqual(roll, 5.0, delta=0.1)
            self.assertAlmostEqual(pitch, 3.0, delta=0.1)

    def test_rates_changed_while_reading(self):
        for rate, seconds, low, high in ((416, 2, 15, 21), (104, 2, 12, 20), (12.5, 4, 3, 6), (416, 2, 14, 21)):
            self.chip.rate = rate
            count = self.run_for(seconds)
            self.assertTrue(low <= count <= high, f"{rate} Hz: {count} readings in {seconds} s")
        self.check()

    def test_rate_changed_all_the_time(self):
        def change():
            self.chip.rate = 416 if self.chip.rate == 104 else 104
        self.assertGreater(self.run_for(2, change), 10)
        self.check()

    def test_short_failure_is_not_shown(self):
        for error in (errno.EIO, errno.EBUSY, errno.ENODEV):
            for file in ("_raw", "name", "in_accel_scale"):
                with self.subTest(errno.errorcode[error], file=file):
                    self.assertGreater(self.run_for(0.3), 0)
                    # one reading fails, and then one look for the sensor
                    left = ["_raw", file]

                    def fail(path):
                        if left and path.endswith(left[0]) and "device10" in path:
                            left.pop(0)
                            return error
                    self.chip.fail = fail
                    self.assertGreater(self.run_for(0.8), 2)
                    self.assertEqual(left, [])
                    self.check()

    def test_long_failure_ends_by_itself(self):
        for error in (errno.EIO, errno.EBUSY, errno.ENODEV):
            with self.subTest(errno.errorcode[error]), mock.patch("builtins.print"):
                self.run_for(0.3)
                self.faults.clear()
                self.chip.fail = lambda path: error
                self.run_for(1.2)
                self.assertEqual(set(self.faults), {"broken"})
                self.chip.fail = lambda path: None
                self.run_for(0.4)
                self.faults.clear()
                self.assertGreater(self.run_for(0.5), 2)
                self.check()


class Files(unittest.TestCase):
    def test_no_demo_and_notice(self):
        self.assertNotIn("demo", (APP / "spirit_level.py").read_text().lower())
        self.assertIn("Copyright (c) 2026 exe", (APP / "LICENSE").read_text())

    def test_rule(self):
        lines = [x for x in (APP / "62-river-accel-rate.rules").read_text().splitlines() if x and x[0] != "#"]
        self.assertEqual(len(lines), 3)
        self.assertIn('ATTR{name}=="lsm6dsm_accel", ATTR{sampling_frequency}="104"', lines[1])


class Window(unittest.TestCase):
    def test_window(self):
        env = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "WAYLAND_DISPLAY", "PULSE_SERVER")}
        if GI.is_dir():
            env["GI_TYPELIB_PATH"] = str(GI)
        probe = "import gi; gi.require_version('Gtk','4.0'); gi.require_version('Adw','1'); gi.require_foreign('cairo')"
        missing = [t for t in ("weston", "dbus-run-session") if not shutil.which(t)]
        if missing or subprocess.run([sys.executable, "-c", probe], env=env, capture_output=True).returncode:
            print("spirit level window: SKIPPED, needs", ", ".join(missing) or "pycairo and the GTK 4 typelibs")
            return
        for size in ("540x1135", "360x640") if SHOTS else ("540x1135",):    # the walk measures the width as well
            with self.subTest(size), tempfile.TemporaryDirectory() as t:
                self.walk(t, size, env)
        with self.subTest("without py3-cairo"), tempfile.TemporaryDirectory() as t:
            Path(t, "cairo.py").write_text("raise ImportError('left out by the test')\n")
            self.walk(t, "360x640", env | {"PYTHONPATH": t}, "no-cairo")

    def walk(self, t, size, env, *what):
        out = SHOTS.joinpath(size, *what) if SHOTS else Path(t, "shots")
        out.mkdir(parents=True, exist_ok=True)
        for d in ("run", "home", "iio"):
            Path(t, d).mkdir(mode=0o700)
        Path(t, "bus.conf").write_text(BUS)
        env = env | {"XDG_RUNTIME_DIR": f"{t}/run", "HOME": f"{t}/home", "XDG_CONFIG_HOME": f"{t}/home/.config",
                     "XDG_DATA_HOME": f"{t}/home/.local/share", "XDG_CACHE_HOME": f"{t}/home/.cache",
                     "GSK_RENDERER": "cairo", "GDK_BACKEND": "wayland", "GSETTINGS_BACKEND": "memory",
                     "GTK_A11Y": "none"}
        weston = subprocess.Popen(["weston", "--backend=headless", "--socket=hidden", "--width=540", "--height=1200",
                                   "--idle-time=0", "--no-config"], env=env, stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL)
        try:
            end = time.monotonic() + 10
            while not Path(t, "run/hidden").exists() and time.monotonic() < end:
                time.sleep(0.05)
            p = subprocess.run(["dbus-run-session", f"--config-file={t}/bus.conf", "--", sys.executable, HERE / "level_window.py", out, f"{t}/iio", size, *what],
                               env=env | {"WAYLAND_DISPLAY": "hidden"}, timeout=90, capture_output=True, text=True)
        finally:
            weston.terminate()
            weston.wait()
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        for word in ("CRITICAL", "Traceback"):
            self.assertNotIn(word, p.stderr)


if __name__ == "__main__":
    unittest.main()
