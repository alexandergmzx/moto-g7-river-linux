#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The tuner link of the radio app (fm_tuner.py) against a made-up receiver and driver socket.

A seek of the made-up receiver really blocks in a system call, so that ending it by a signal is
tested as it happens on the phone. No radio, no phone.
"""
import ctypes
import errno
import os
from pathlib import Path
import signal
import socket
import sys
import tempfile
import threading
import time
import unittest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "apps/thirdparty/robwatts-fm-radio"))
sys.dont_write_bytecode = True
import fm_tuner  # noqa: E402

fm = fm_tuner.fm
STATIONS = [91.3, 97.7, 107.3]


class Receiver:
    """Stands in for the driver behind fm.call, libc.ioctl and read_text_control."""

    def __init__(self):
        self.mhz, self.seek_ms, self.empty, self.names = 97.7, 0, False, {97.7: "XHXX", 91.3: "Jazz"}
        self.muted, self.tuned, self.gone, self.libc = True, [], False, ctypes.CDLL(None, use_errno=True)
        self.in_call = 0

    def call(self, fd, op, *fields):
        self.in_call += 1
        assert self.in_call == 1, "two commands at once"
        try:
            return self.answer(op, fields)
        finally:
            self.in_call -= 1

    def answer(self, op, fields):
        if self.gone:
            raise OSError(errno.ENODEV, "gone")
        reply = [0] * 26
        if op == fm.QUERY:
            reply[21] = 0x50000 | 0x400 | 0x100
        elif op == fm.TUNER:
            reply[9], reply[10], reply[11], reply[12] = 1, 1 | 8, 87500 * 16, 107900 * 16
            reply[15] = 32767
        elif op == fm.GET_FREQ:
            reply[2] = round(self.mhz * 16000)
        elif op == fm.SET_FREQ:
            self.mhz = round(fields[2] / 16000, 1)
            self.tuned.append(self.mhz)
        elif op == fm.SET_CTRL:
            self.muted = bool(fields[1])
        return reply

    def ioctl(self, fd, request, buf):
        self.in_call += 1
        assert self.in_call == 1, "two commands at once"
        try:
            up = ctypes.cast(buf, ctypes.POINTER(ctypes.c_uint32))[2]
            if self.seek_ms and self.libc.poll(None, 0, self.seek_ms) < 0:
                ctypes.set_errno(errno.EINTR)
                return -1
            others = [m for m in STATIONS if m != self.mhz]
            if self.empty or not others:
                ctypes.set_errno(errno.ENODATA)
                return -1
            higher, lower = [m for m in others if m > self.mhz], [m for m in others if m < self.mhz]
            self.mhz = (min(higher) if higher else min(others)) if up else (max(lower) if lower else max(others))
            return 0
        finally:
            self.in_call -= 1

    def text(self, fd, control):
        if control == fm.RDS_TEXT_CONTROLS["PS"]:
            return self.names.get(self.mhz, "")
        return "Now playing" if self.mhz in self.names else ""


class TunerTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.t = Path(tmp.name)
        self.rx = Receiver()
        for target, name, new in ((fm, "call", self.rx.call), (fm_tuner, "libc", self.rx),
                                  (fm, "read_text_control", self.rx.text)):
            self.addCleanup(setattr, target, name, getattr(target, name))
            setattr(target, name, new)
        # a pipe-like node: readable without data gives BlockingIOError, as the driver does
        self.node = self.t / "radio0"
        os.mkfifo(self.node)
        self.tuner = fm_tuner.Tuner(str(self.node), str(self.t / "driver.sock"))
        self.addCleanup(self.tuner.close)

    def later(self, *a, **kw):
        out = {}

        def run():
            try:
                out["result"] = self.tuner.request(*a, **kw)
            except Exception as e:  # noqa: BLE001
                out["error"] = e
        t = threading.Thread(target=run)
        t.start()
        t.out = out
        return t

    def test_grid(self):
        for asked, got in ((97.7, 97.7), (97.8, 97.7), (97.79, 97.7), (80, 87.5), (120, 107.9), (87.6, 87.5)):
            self.assertAlmostEqual(fm_tuner.on_grid(asked), got, places=3)
        self.assertEqual(fm_tuner.on_grid(97.7 + fm_tuner.STEP), 97.9)
        self.assertEqual(fm_tuner.on_grid(97.7 - fm_tuner.STEP), 97.5)

    def test_status_does_not_open_the_receiver(self):
        self.assertFalse(self.tuner.request("status")["on"])
        self.assertIsNone(self.tuner.radio)

    def test_tune_status_power(self):
        s = self.tuner.request("tune", mhz=107.3)
        self.assertEqual((s["mhz"], s["on"], s["rssi"], self.rx.mhz), (107.3, True, -80, 107.3))
        self.assertEqual(self.tuner.request("status")["mhz"], 107.3)
        self.tuner.request("power", on=False)
        self.assertFalse(self.tuner.request("status")["on"])
        self.assertIsNone(self.tuner.node)

    def test_audio_unmutes(self):
        self.tuner.request("audio", on=True)
        self.assertFalse(self.rx.muted)

    def test_seek(self):
        self.tuner.request("tune", mhz=97.7)
        self.assertEqual(self.tuner.request("seek", up=True)["mhz"], 107.3)
        self.assertEqual(self.tuner.request("seek", up=True)["mhz"], 91.3)
        self.assertEqual(self.tuner.request("seek", up=False)["mhz"], 107.3)
        self.rx.empty = True
        self.assertFalse(self.tuner.request("seek", up=True)["found"])

    def test_status_answers_at_once_during_a_seek_and_cancel_ends_it(self):
        self.tuner.request("tune", mhz=97.7)
        self.rx.seek_ms = 20000
        t = self.later("seek", up=True)
        time.sleep(0.3)
        begin = time.monotonic()
        s = self.tuner.request("status")
        self.assertTrue(s["scanning"])
        self.assertLess(time.monotonic() - begin, 0.1)
        self.tuner.request("cancel")
        t.join(2)
        self.assertLess(time.monotonic() - begin, 2)
        self.assertTrue(t.out["result"]["cancelled"])
        self.assertEqual(self.rx.mhz, 97.7)
        self.assertFalse(self.tuner.request("status")["scanning"])

    def test_tune_ends_a_seek(self):
        self.rx.seek_ms = 20000
        t = self.later("seek", up=True)
        time.sleep(0.2)
        self.assertEqual(self.tuner.request("tune", mhz=91.3)["mhz"], 91.3)
        t.join(2)
        self.assertTrue(t.out["result"]["cancelled"])

    def test_quick_taps_end_at_the_newest(self):
        self.tuner.request("tune", mhz=97.7)
        want = {"mhz": 97.7}
        self.tuner.lock.acquire()       # something slow is running
        taps = []
        for mhz in (97.9, 98.1, 98.3):
            want["mhz"] = mhz
            taps.append(self.later("tune", mhz=lambda: want["mhz"]))
        time.sleep(0.1)
        self.tuner.lock.release()
        for t in taps:
            t.join(2)
        self.assertEqual(self.rx.mhz, 98.3)
        self.assertEqual({t.out["result"]["mhz"] for t in taps}, {98.3})

    def test_power_off_that_is_no_longer_wanted(self):
        self.tuner.request("tune", mhz=97.7)
        self.tuner.request("power", on=lambda: None)
        self.assertTrue(self.tuner.request("status")["on"])
        self.tuner.request("power", on=lambda: False)
        self.assertFalse(self.tuner.request("status")["on"])

    def test_cancel_at_any_moment(self):
        self.tuner.request("tune", mhz=97.7)
        self.rx.seek_ms = 5000
        for delay in (0, 0.0005, 0.001, 0.002, 0.005, 0.02):
            t = self.later("seek", up=True)
            time.sleep(delay)
            begin = time.monotonic()
            self.tuner.request("cancel")
            if t.is_alive():            # the cancel came before the seek had begun
                self.tuner.request("cancel")
            t.join(0.5)
            while t.is_alive():
                self.tuner.request("cancel")
                t.join(0.5)
            self.assertLess(time.monotonic() - begin, 4)

    def test_scan(self):
        steps = []
        out = self.tuner.request("scan", stream=lambda o: steps.append(o["progress"]), names=0.1)
        self.assertEqual([s["mhz"] for s in out["stations"]], STATIONS)
        self.assertEqual([s["name"] for s in out["stations"]], ["Jazz", "XHXX", ""])
        self.assertEqual(steps, sorted(steps))
        self.assertFalse(out["cancelled"])

    def test_scan_of_an_empty_band_ends(self):
        self.rx.empty = True
        self.assertEqual(self.tuner.request("scan", names=0)["stations"], [])

    def test_scan_gives_way(self):
        self.rx.seek_ms = 300
        t = self.later("scan", names=5)
        time.sleep(0.5)
        begin = time.monotonic()
        self.tuner.request("tune", mhz=107.3)
        self.assertLess(time.monotonic() - begin, 1)
        t.join(1)
        self.assertTrue(t.out["result"]["cancelled"])
        self.assertEqual(self.rx.mhz, 107.3)

    def test_rds(self):
        self.assertEqual(self.tuner.request("rds")["ps"], "")
        self.tuner.request("tune", mhz=97.7)
        self.assertEqual(self.tuner.request("rds", seconds=1), {"ok": True, "ps": "XHXX", "text": "Now playing"})

    def test_receiver_gone_then_back(self):
        self.tuner.request("tune", mhz=97.7)
        self.rx.gone = True
        with self.assertRaises(fm_tuner.DaemonError):
            self.tuner.request("tune", mhz=91.3)
        self.assertFalse(self.tuner.request("status")["on"])
        self.rx.gone = False
        self.tuner.request("tune", mhz=91.3)

    def test_no_receiver(self):
        t = fm_tuner.Tuner(str(self.t / "nothing"), str(self.t / "nosock"))
        with self.assertRaisesRegex(fm_tuner.DaemonError, "does not answer"):
            t.request("tune", mhz=97.7)

    def driver(self, *answers):
        """A driver socket that gives one answer per connection; None closes at once."""
        server = socket.socket(socket.AF_UNIX)
        server.bind(str(self.t / "driver.sock"))
        server.listen()
        self.addCleanup(server.close)
        self.open = []

        def serve():
            for a in answers:
                c, _ = server.accept()
                if a:
                    c.sendall(a.encode() + b"\n")
                    self.open.append(c)
                else:
                    c.close()
        threading.Thread(target=serve, daemon=True).start()

    def test_driver_loaded_while_connected(self):
        self.driver("ready")
        self.tuner.request("tune", mhz=97.7)
        self.tuner.request("power", on=False)
        self.tuner.request("tune", mhz=97.7)        # the same connection
        self.open[0].settimeout(0.1)
        with self.assertRaises(TimeoutError):
            self.open[0].recv(1)
        self.tuner.quit()
        self.assertEqual(self.open[0].recv(1), b"")

    def test_driver_still_unloading(self):
        self.driver(None, None, "ready")
        self.tuner.request("tune", mhz=97.7)

    def test_driver_fails(self):
        self.driver("modprobe failed")
        with self.assertRaisesRegex(fm_tuner.DaemonError, "modprobe failed"):
            self.tuner.request("tune", mhz=97.7)


if __name__ == "__main__":
    signal.alarm(90)
    fm_tuner.prepare_signals()
    unittest.main()
