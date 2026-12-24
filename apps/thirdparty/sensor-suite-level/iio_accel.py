# SPDX-License-Identifier: MIT
"""The phone's accelerometer, read from the kernel's IIO files in a thread of its own.

Which way the bubble goes
-------------------------
At rest an accelerometer measures the push of the table, 1 g upwards. Seen in the phone's own axes (x to the right
edge, y to the top edge, z out of the screen) the part of that push along x is positive when the right edge is the
higher one, and the part along y is positive when the top edge is the higher one. A bubble goes to the higher side, so
it follows (x, y) of the push: right for +x, up for +y.

River's mount matrix (1,0,0; 0,-1,0; 0,0,-1) was chosen for iio-sensor-proxy, which wants x and y the other way round:
the pull of gravity. Measured on the phone:
  upright, top edge up       chip y +16614, after the matrix y -16614  -> top edge is high, bubble must go up
  turned left, right edge up chip x -16188, after the matrix x -16188  -> right edge is high, bubble must go right
(devices/river/logs/2026-12-11-river18-imu.txt, run 3; 2026-12-18-unplugged-and-handson.txt, rotation.) Both values are
negative where the bubble needs a positive one, hence BUBBLE_SIGN = -1. A kernel whose matrix follows the kernel's
own description (x and y of the push) needs +1. The sign of z does not matter.
"""
import math
import os
import threading

from gi.repository import GLib

BUBBLE_SIGN = -1            # the only place that decides the direction
IIO_BASE = "/sys/bus/iio/devices"
NAME = "lsm6dsm_accel"
MATRIX_FILES = ("mount_matrix", "in_accel_mount_matrix", "in_mount_matrix")
INTERVAL = 0.1              # seconds from one reading to the next, if the sensor is fast enough
GAP = 0.02                  # always left free between two readings, for iio-sensor-proxy
RETRY = 2.0                 # seconds between two looks for a missing sensor
MAX_FAILURES = 3            # failed readings in a row before the window says so


def tilt(x, y, z):
    """Acceleration after the mount matrix -> (roll, pitch) in degrees; + is: right edge high, top edge high."""
    x, y = BUBBLE_SIGN * x, BUBBLE_SIGN * y
    return math.degrees(math.atan2(x, math.hypot(y, z))), math.degrees(math.atan2(y, math.hypot(x, z)))


class Accelerometer:
    """One IIO device folder. Every method raises OSError or ValueError if the files are missing or odd."""

    def __init__(self, path):
        self.path = path
        self.scale = float(self._text("in_accel_scale"))
        name = next((n for n in MATRIX_FILES if os.path.exists(os.path.join(path, n))), None)
        if name is None:
            raise ValueError("no mount matrix")     # without it the bubble could go the wrong way
        self.matrix = [[float(v) for v in row.split(",")] for row in self._text(name).split(";")]
        if [len(row) for row in self.matrix] != [3, 3, 3]:
            raise ValueError("odd mount matrix")

    @classmethod
    def find(cls, base=None):
        base = base or IIO_BASE
        try:
            entries = sorted(os.listdir(base))
        except FileNotFoundError:
            return None
        failed = None
        for entry in entries:
            path = os.path.join(base, entry)
            try:
                with open(os.path.join(path, "name")) as f:
                    found = f.read().strip() == NAME
            except FileNotFoundError:
                continue
            except OSError as e:
                failed = e
                continue
            if found:
                return cls(path)
        if failed:
            raise failed        # perhaps ours, around the phone's sleep: not the same as "missing"
        return None

    def _text(self, name):
        with open(os.path.join(self.path, name)) as f:
            return f.read().strip()

    def read(self):
        """(x, y, z) in m/s^2 after the mount matrix. Each axis waits 3 to 4 sensor periods in the kernel."""
        raw = [int(self._text(f"in_accel_{axis}_raw")) * self.scale for axis in "xyz"]
        if math.hypot(*raw) < 1.0:
            raise ValueError("the sensor reads zero")   # not a level phone
        return tuple(sum(m * r for m, r in zip(row, raw)) for row in self.matrix)


class AccelReader:
    """Calls on_sample(x, y, z) and on_fault("missing" or "broken") on the main loop, until close().

    Reads only between start() and pause(). After a fault it goes on trying."""

    def __init__(self, on_sample, on_fault):
        self._on_sample, self._on_fault = on_sample, on_fault
        self._wanted, self._closed = threading.Event(), threading.Event()
        threading.Thread(target=self._work, name="accelerometer", daemon=True).start()

    def start(self): self._wanted.set()

    def pause(self): self._wanted.clear()

    def close(self):
        self._closed.set()
        self._wanted.set()

    def _post(self, function, *args):
        def deliver():
            if self._wanted.is_set() and not self._closed.is_set():
                function(*args)
            return False
        GLib.idle_add(deliver)

    def _work(self):
        sensor, failures = None, 0
        while True:
            self._wanted.wait()
            if self._closed.is_set():
                return
            begin = GLib.get_monotonic_time()
            try:
                sensor = sensor or Accelerometer.find()
                if sensor is None:
                    self._post(self._on_fault, "missing")
                    self._closed.wait(RETRY)
                    continue
                sample = sensor.read()
            except (OSError, ValueError) as e:
                sensor, failures = None, failures + 1
                if failures == MAX_FAILURES:
                    print(f"accelerometer: {e}", flush=True)
                if failures >= MAX_FAILURES:
                    self._post(self._on_fault, "broken")
                self._closed.wait(RETRY if failures >= MAX_FAILURES else INTERVAL)
                continue
            failures = 0
            self._post(self._on_sample, *sample)
            took = (GLib.get_monotonic_time() - begin) / 1e6
            self._closed.wait(max(GAP, INTERVAL - took))
