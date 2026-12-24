# SPDX-License-Identifier: MIT
"""Made-up IIO files of an accelerometer, for test_level.py and level_window.py."""
import io
import os
import random
import time


def set_raw(dev, *raw):
    for axis, value in zip("xyz", raw):
        new = dev / f"{axis}.new"
        new.write_text(f"{value}\n")
        new.rename(dev / f"in_accel_{axis}_raw")


def make_sensor(base, raw=(0, 0, -16400), matrix="1, 0, 0; 0, -1, 0; 0, 0, -1", matrix_file="mount_matrix"):
    """Two devices, as on the phone: the accelerometer is not the first one."""
    other = base / "iio:device1"
    dev = base / "iio:device10"
    for folder, name in ((other, "lsm6dsm_gyro"), (dev, "lsm6dsm_accel")):
        folder.mkdir(exist_ok=True)
        (folder / "name").write_text(name + "\n")
    (dev / "in_accel_scale").write_text("0.000598205\n")
    (dev / matrix_file).write_text(matrix + "\n")
    set_raw(dev, *raw)
    return dev


class Chip:
    """Stands in for open() in iio_accel. A raw value takes 3.5 sample times, as in the kernel's driver, and has noise.

    fail(path) gives the number of the error that opening this file ends with, or None."""

    def __init__(self, rate, noise=0, fail=lambda path: None):
        self.rate, self.noise, self.fail = rate, noise, fail
        self._random = random.Random(1)

    def open(self, path):
        error = self.fail(path)
        if error:
            raise OSError(error, os.strerror(error), path)
        if not path.endswith("_raw"):
            return open(path)
        time.sleep(3.5 / self.rate)
        with open(path) as f:
            return io.StringIO(str(int(f.read()) + round(self._random.gauss(0, self.noise))))
