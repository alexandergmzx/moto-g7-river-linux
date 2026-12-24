# SPDX-License-Identifier: GPL-2.0-only
"""The tuner of the FM app on River: a kernel V4L2 receiver instead of the sirius-fmd service.

request() answers the same commands as that service did, so the window hardly had to change:
status, tune, seek, scan, rds, audio, cancel, power. It uses class Radio of the lab's fm-radio
client. Every command runs on the caller's thread and may take seconds, a seek up to 20 s, so call
it from a worker thread; only status always answers at once, from the last known values. An argument may
be a function: it is asked when the command's turn comes, so that quick taps end at the newest one.

The driver is loaded on demand. Root does that behind a socket (river-fm-driver.socket): it is
loaded while this process holds the connection, so it goes away after a crash too.
"""
import ctypes
from decimal import Decimal
import errno
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
import os
from pathlib import Path
import select
import signal
import socket
import struct
import threading
import time

HERE = Path(__file__).resolve().parent
DEVICE = os.environ.get("RIVER_FM_DEVICE", "/dev/radio0")
DRIVER_SOCKET = os.environ.get("RIVER_FM_DRIVER_SOCKET", "/run/river-fm-driver.sock")
LOW, HIGH, STEP = 87.5, 107.9, 0.2      # what the driver tunes to
DRIVER_WAIT = 25                        # s, for the module to load, or to finish unloading first


def load_client():
    path = next((p for p in (HERE / "fm-radio", HERE.parents[2] / "scripts/fm-radio") if p.exists()), None)
    loader = SourceFileLoader("fm_radio", str(path))
    module = module_from_spec(spec_from_loader("fm_radio", loader))
    loader.exec_module(module)
    return module


fm = load_client()
libc = ctypes.CDLL(None, use_errno=True)


class DaemonError(Exception):
    """Something to show to the user."""


class Cancelled(Exception):
    pass


def on_grid(mhz):
    """The nearest frequency that the driver can tune to."""
    n = round((min(max(mhz, LOW), HIGH) - LOW) / STEP)
    return round(LOW + n * STEP, 1)


class Tuner:
    def __init__(self, device=DEVICE, driver_socket=DRIVER_SOCKET):
        self.device, self.driver_socket = device, driver_socket
        self.lock = threading.Lock()        # one command at a time: the driver has one lock too
        self.guard = threading.Lock()       # protects the two below
        self.seeker = None                  # the thread inside a seek
        self.waiting = 0                    # commands that want the tuner more than a seek or scan does
        self.driver = None                  # the connection that keeps the driver loaded
        self.node = self.rds_node = self.radio = None
        self.last = {"ok": True, "on": False, "mhz": 0.0, "rssi": -120, "scanning": False}
        self.busy = False

    # --- the device ---------------------------------------------------------------------------

    def load_driver(self):
        if self.driver:
            if select.select([self.driver], [], [], 0)[0]:      # it never says more: the helper has ended
                self.driver.close()
                self.driver = None
            else:
                return
        if not os.path.exists(self.driver_socket):
            return      # without the socket: a driver that somebody loaded by hand
        end = time.monotonic() + DRIVER_WAIT
        while True:
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s.settimeout(DRIVER_WAIT)
            try:
                s.connect(self.driver_socket)
                answer = s.makefile("r").readline().strip()
            except OSError as e:
                answer = str(e)
            if answer == "ready":
                self.driver = s
                return
            s.close()
            # an empty answer: the helper of the last run is still unloading the driver
            if answer or time.monotonic() > end:
                raise DaemonError("The FM driver did not load" + (f": {answer}" if answer else ""))
            time.sleep(0.5)

    def open(self):
        if self.radio:
            return
        self.load_driver()
        try:
            self.node = open(self.device, "r+b", buffering=0)
            # seeking needs a blocking handle, reading RDS a non-blocking one
            self.rds_node = open(self.device, "rb", buffering=0)
            os.set_blocking(self.rds_node.fileno(), False)
            self.radio = fm.Radio(self.node.fileno())
        except (OSError, ValueError) as e:
            self.close()
            raise DaemonError(f"The FM receiver does not answer: {e}") from e

    def close(self):
        """The kernel switches the receiver off when nobody has it open."""
        for node in (self.node, self.rds_node):
            if node:
                node.close()
        self.node = self.rds_node = self.radio = None
        self.last = {**self.last, "on": False, "rssi": -120, "scanning": False}

    def read(self):
        fd = self.node.fileno()
        signal_level = fm.call(fd, fm.TUNER)[15]
        khz = fm.call(fd, fm.GET_FREQ, 0, fm.RADIO)[2] * self.radio.step / 1000
        self.last = {"ok": True, "on": True, "mhz": round(float(khz) / 1000, 1),
                     "rssi": round(-120 + signal_level * 80 / 65535), "scanning": self.busy}
        return self.last

    def seek_once(self, up):
        """One hardware seek. False: no other station. Cancelled: another command wants the tuner."""
        buf = ctypes.create_string_buffer(fm.SIZES[fm.SEEK])
        struct.pack_into("=IIII", buf, 0, 0, fm.RADIO, bool(up), 1)
        with self.guard:
            if self.waiting:
                raise Cancelled
            self.seeker = threading.get_ident()
        try:
            # not fcntl.ioctl: it may start again after the signal that is meant to end it
            rc = libc.ioctl(self.node.fileno(), ctypes.c_ulong(fm.request(fm.SEEK)), buf)
            error = ctypes.get_errno()
        finally:
            with self.guard:
                self.seeker = None
        if rc == 0:
            return True
        if error == errno.EINTR:
            raise Cancelled
        if error == errno.ENODATA:
            return False
        raise OSError(error, os.strerror(error))

    def interrupt(self):
        with self.guard:
            if self.seeker is not None:
                signal.pthread_kill(self.seeker, signal.SIGUSR1)

    def acquire(self):
        """Take the tuner; a running seek or scan ends for it."""
        with self.guard:
            self.waiting += 1
        try:
            # repeated: the first signal can come just before the seek really waits
            while not self.lock.acquire(timeout=0.25):
                self.interrupt()
        finally:
            with self.guard:
                self.waiting -= 1

    # --- commands -----------------------------------------------------------------------------

    def request(self, cmd, stream=None, **kw):
        if cmd == "status":
            return self.status()
        self.acquire()
        try:
            kw = {k: v() if callable(v) else v for k, v in kw.items()}
            return getattr(self, "do_" + cmd)(stream=stream, **kw)
        except Cancelled:
            return {**self.last, "scanning": False, "stations": [], "cancelled": True}
        except (OSError, ValueError) as e:
            if isinstance(e, OSError) and e.errno == errno.ENODEV:
                self.close()
            raise DaemonError(f"FM receiver: {e}") from e
        finally:
            self.busy = False
            self.lock.release()

    def status(self):
        if not self.lock.acquire(blocking=False):
            return {**self.last, "scanning": self.busy}
        try:
            return self.read() if self.radio else self.last
        except OSError as e:
            self.close()
            raise DaemonError(f"FM receiver: {e}") from e
        finally:
            self.lock.release()

    def do_tune(self, mhz, stream=None):
        self.open()
        self.radio.tune(Decimal(str(on_grid(mhz))))
        return self.read()

    def do_seek(self, up, stream=None):
        self.open()
        self.busy = True
        found = self.seek_once(up)
        self.busy = False
        return {**self.read(), "found": found}

    def do_scan(self, stream=None, names=2.0):
        """Seek upwards from the bottom of the band until the search wraps."""
        self.open()
        self.busy = True
        self.radio.tune(Decimal(str(LOW)))
        stations, at = [], LOW
        while True:
            found = self.seek_once(True)
            here = self.read()
            if not found or here["mhz"] <= at:
                break
            at = here["mhz"]
            stations.append({"mhz": at, "rssi": here["rssi"], "name": self.text(names).get("ps", "")})
            if stream:
                stream({"progress": (at - LOW) / (HIGH - LOW)})
        return {"ok": True, "stations": stations, "cancelled": False}

    def do_rds(self, seconds=3, stream=None):
        """Station name and radio text, as far as they have arrived."""
        if not self.radio:
            return {"ok": True, "ps": "", "text": ""}
        return {"ok": True, "ps": "", "text": "", **self.text(seconds)}

    def text(self, seconds):
        """Waits up to so many seconds for a name; gives way to any other command."""
        out, end = {}, time.monotonic() + seconds
        while True:
            try:    # reading switches RDS on, and empties the driver's queue of raw blocks
                while os.read(self.rds_node.fileno(), 192):
                    pass
            except BlockingIOError:
                pass
            for key, control in (("ps", "PS"), ("text", "RadioText")):
                try:
                    value = fm.read_text_control(self.rds_node.fileno(), fm.RDS_TEXT_CONTROLS[control])
                except OSError as e:
                    if e.errno not in (errno.EINVAL, errno.ENOTTY):
                        raise
                    value = ""
                if value:
                    out[key] = value
            if out.get("ps") or time.monotonic() >= end or self.waiting:
                return out
            time.sleep(0.2)

    def do_audio(self, on, stream=None):
        if on:
            self.open()
            try:
                fm.call(self.node.fileno(), fm.SET_CTRL, fm.MUTE, 0)
            except OSError as e:
                if e.errno not in (errno.EINVAL, errno.ENOTTY):
                    raise
        return {"ok": True}

    def do_cancel(self, stream=None):
        return {"ok": True}         # taking the tuner has ended the seek or scan

    def do_power(self, on, stream=None):
        """None: leave it as it is."""
        if on:
            self.open()
        elif on is not None:
            self.close()
        return {"ok": True}

    def quit(self):
        """Receiver off, driver unloaded. The end of the process does the same."""
        self.request("power", on=False)
        if self.driver:
            self.driver.close()
            self.driver = None


def prepare_signals():
    """Call once from the main thread: SIGUSR1 only interrupts a waiting seek."""
    signal.signal(signal.SIGUSR1, lambda *_: None)
    signal.siginterrupt(signal.SIGUSR1, True)
