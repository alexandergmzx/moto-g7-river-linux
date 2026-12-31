#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The nerve on the PC: both sides' message code against each other, and River's program on a fake port."""
import calendar
import importlib.util
import json
import os
import pty
import random
import signal
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
NERVE = os.path.join(HERE, "../../companion/river/nerve.py")
spec = importlib.util.spec_from_file_location("nerve", NERVE)
nerve = importlib.util.module_from_spec(spec)
spec.loader.exec_module(nerve)
TMP = tempfile.mkdtemp(prefix="nerve-")


def setUpModule():
    subprocess.run(["gcc", "-Wall", "-Wextra", "-Werror", "-fsanitize=address,undefined", "-o", TMP + "/line",
                    HERE + "/line_test.c", HERE + "/../../companion/tbeam/main/line.c"], check=True)


def board(data):
    r = subprocess.run([TMP + "/line"], input=data, capture_output=True, check=True)
    return r.stdout, int(r.stderr)


def nmea(s):
    x = 0
    for c in s:
        x ^= ord(c)
    return "$%s*%02X" % (s, x)


class Messages(unittest.TestCase):
    def test_same_on_both_sides(self):
        data = b"".join(nerve.make(b) for b in ("HB,1,1767200000", "ON", "OFF", "REC,1,20"))
        self.assertEqual(board(data), (data, 0))
        self.assertEqual([k for k, _ in nerve.Lines().feed(data)], ["msg"] * 4)

    def test_every_flipped_bit_is_refused(self):
        good = nerve.make("ON")
        for i in range((len(good) - 1) * 8):
            b = bytearray(good)
            b[i // 8] ^= 1 << i % 8
            self.assertEqual(board(bytes(b))[0], b"", b)
            self.assertNotIn("msg", [k for k, _ in nerve.Lines().feed(bytes(b))])

    def test_good_line_after_rubbish(self):
        good = nerve.make("OFF")
        for junk in (b"x" * 1000, b"$" + b"y" * 1000 + b"\n", b"$ON*12", b"\x00\xff\n", b"$$$", b"*\n", b"$*0000\n"):
            self.assertEqual(board(junk + good)[0], good, junk)

    def test_random_bytes(self):
        r = random.Random(7)
        for _ in range(20):
            self.assertEqual(board(bytes(r.randrange(256) for _ in range(20000)))[0], b"")

    def test_longest(self):
        ok = nerve.make("R" * 230)
        self.assertEqual(board(ok)[0], ok)
        self.assertEqual(board(nerve.make("R" * 400) + ok), (ok, 1))


class Gps(unittest.TestCase):
    def ask(self, *lines):
        r = subprocess.run([TMP + "/line", "nmea"], input="\n".join(lines) + "\n", capture_output=True, text=True, check=True)
        return [x.split() for x in r.stdout.splitlines()]

    def test_angles(self):
        a, b, c, d = self.ask(nmea("GNGGA,1,0000.0600,N"), nmea("GNGGA,1,3015.5000,S"), nmea("GNGGA,1,17959.9999,W"),
                              nmea("GNGGA,1,,"))
        self.assertEqual([a[1], b[1], c[1], d[1]], ["10000", "-302583333", "-1799999983", "-"])

    def test_time(self):
        for t in ((2026, 12, 31, 23, 59, 59), (2027, 1, 1, 0, 0, 0), (2028, 2, 29, 12, 0, 0), (2028, 3, 1, 0, 0, 0)):
            y, mo, d, h, mi, s = t
            line = nmea("GNRMC,%02d%02d%02d.000,A,,,,,,,%02d%02d%02d" % (h, mi, s, d, mo, y % 100))
            self.assertEqual(self.ask(line)[0][2], str(calendar.timegm(t)), t)

    def test_checksum(self):
        good = nmea("GNRMC,1")
        self.assertEqual([x[0] for x in self.ask(good, good[:-2] + "00", good[:-3], good[1:6])], ["1", "0", "0", "0"])


class Program(unittest.TestCase):
    """nerve.py run, on a pseudo-terminal with this test as the T-Beam."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(dir=TMP)
        self.master, slave = pty.openpty()
        os.set_blocking(self.master, False)
        self.env = dict(os.environ, XDG_RUNTIME_DIR=self.dir)
        self.p = subprocess.Popen([sys.executable, NERVE, "run", "--port", os.ttyname(slave), "--log", self.dir + "/log"],
                                  env=self.env)
        os.close(slave)
        self.lines = nerve.Lines()

    def tearDown(self):
        self.p.send_signal(signal.SIGCONT)
        self.p.terminate()
        self.p.wait(5)

    def hear(self, seconds, answer=None):
        got, end = [], time.monotonic() + seconds
        while time.monotonic() < end:
            try:
                data = os.read(self.master, 4096)
            except OSError:
                data = b""
            for kind, text in self.lines.feed(data):
                got.append((time.monotonic(), kind, text))
                reply = answer and answer(text)
                if reply:
                    os.write(self.master, nerve.make(reply))
            time.sleep(0.005)
        return got

    def steady(self, got, most=0.25):
        beats = [t for t, _, x in got if x.startswith("HB,")]
        self.assertGreater(len(beats), 5)
        self.assertLess(max(b - a for a, b in zip(beats, beats[1:])), most)

    def raw(self, data, pause=0.0):
        import socket
        s = socket.socket(socket.AF_UNIX)
        s.connect(self.dir + "/nerve.sock")
        time.sleep(pause)
        if data:
            s.sendall(data)
        return s

    def cli(self, *a):
        return subprocess.Popen([sys.executable, NERVE, *a], env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    def test_beats(self):
        got = [t for t, k, x in self.hear(3) if x.startswith("HB,")]
        self.assertGreater(len(got), 20)
        self.assertLess(max(b - a for a, b in zip(got, got[1:])), 0.25)

    def test_frozen_means_silent(self):
        self.hear(1)
        self.p.send_signal(signal.SIGSTOP)
        self.hear(0.2)
        self.assertEqual(self.hear(1), [])
        self.p.send_signal(signal.SIGCONT)
        got = [t for t, k, x in self.hear(1)]
        self.assertLess(len(got), 14, "a burst after the freeze")

    def test_on_and_refusal(self):
        self.hear(1)
        c = self.cli("on")
        self.hear(1, lambda t: "ACK,ON" if t == "ON" else None)
        self.assertEqual(c.communicate(timeout=5)[0], "output on\n")
        c = self.cli("on")
        self.hear(1, lambda t: "NAK,ON,silent" if t == "ON" else None)
        self.assertIn("silent", c.communicate(timeout=5)[1])
        self.assertEqual(c.returncode, 1)

    def test_no_answer_is_an_error_and_beats_go_on(self):
        self.hear(1)
        c = self.cli("off")
        got = [x for _, _, x in self.hear(4)]
        self.assertIn("no answer", c.communicate(timeout=5)[1])
        self.assertGreater(sum(x.startswith("HB") for x in got), 30)

    def test_status_record_and_log(self):
        self.hear(1)
        os.write(self.master, nerve.make("S,alive=1,out=0,stops=2") + b"$S,out=1*0000\n" + nerve.make("A,air=0,rec=5"))
        self.hear(0.3)
        c = self.cli("status", "--json")
        self.hear(0.5)
        s = json.loads(c.communicate(timeout=5)[0])
        self.assertEqual((s["S"]["out"], s["bad"]), ("0", 1))
        c = self.cli("record")
        sent = []

        def rec(t):
            if t.startswith("REC,"):
                sent.append(t)
                os.write(self.master, nerve.make("R,5,3" + ",0" * 18))
                return "REND,1,6"
        self.hear(1.5, rec)
        out = c.communicate(timeout=5)[0].splitlines()
        self.assertEqual((sent[0], len(out), out[1][:7]), ("REC,1,5", 2, "5,stop,"))
        self.assertTrue(os.listdir(self.dir + "/log"))

    def test_asker_who_never_listens(self):
        self.hear(1)
        s = self.raw(b'{"do":"REC","from":1,"count":500}')

        def flood(t):
            if t.startswith("REC,"):
                for i in range(500):
                    line = nerve.make("R,%d,2" % (i + 1) + ",1234567890" * 18)
                    while line:
                        try:
                            line = line[os.write(self.master, line):]
                        except BlockingIOError:
                            time.sleep(.001)
                return "REND,500,501"
        self.steady(self.hear(3, flood))
        s.close()

    def test_strange_askers(self):
        self.hear(1)
        for data in (b"[1]", b"{}", b"x", b'{"do":"REC","from":"x"}', b'{"do":"REC","from":Infinity}', b'{"do":"REC","from":1,"count":-1}',
                     b'{"do":5}', b""):
            self.raw(data).close()
        self.steady(self.hear(1.5))
        self.assertIsNone(self.p.poll())

    def test_slow_asker_never_gets_a_false_success(self):
        self.hear(1)
        with self.assertRaises((BrokenPipeError, ConnectionResetError, AssertionError)):
            s = self.raw(b"", 0)
            self.hear(0.3)
            s.sendall(b'{"do":"OFF"}')
            self.assertNotEqual(s.recv(100), b"")

    def test_two_readings_at_once(self):
        self.hear(1)
        a = self.raw(b'{"do":"REC","from":1,"count":5}')
        self.hear(0.3)
        b = self.raw(b'{"do":"REC","from":1,"count":5}')
        got = self.hear(0.3)
        self.assertNotIn("REC,1,5", [x for _, _, x in got])
        os.write(self.master, nerve.make("REND,0,6"))
        self.hear(0.3)
        self.assertIn(b"busy", b.recv(1000))
        self.assertIn(b"null", a.recv(1000))

    def test_silent_board_is_not_called_alive(self):
        self.hear(1)
        os.write(self.master, nerve.make("S,alive=1,out=1,stops=0"))
        self.hear(3.5)
        c = self.cli("status")
        self.hear(0.5)
        self.assertIn("says nothing", c.communicate(timeout=5)[0])

    def test_wrong_board(self):
        self.hear(1)
        os.write(self.master, nerve.make("HELLO,role=ground,ver=1"))
        self.hear(0.3)
        c = self.cli("on")
        self.hear(0.3)
        self.assertEqual(c.communicate(timeout=5)[0], "")

    def test_second_one_refuses(self):
        self.hear(1)
        c = self.cli("run", "--port", "/dev/null", "--log", self.dir)
        self.assertIn("already", c.communicate(timeout=5)[1])


class Balance(unittest.TestCase):
    """The robot's maths against the Tumbller's own firmware, if that repository lies beside this one"""

    def test_same_as_the_original(self):
        old = os.path.join(HERE, "../../../Self_balancer/src/esp32s3")
        if not os.path.exists(old + "/KalmanFilter.cpp"):
            self.skipTest("no Self_balancer beside this repository")
        with open(TMP + "/Arduino.h", "w") as f:
            f.write("#include <cmath>\n#include <cstdint>\nusing namespace std;\n")
        safe = "-fsanitize=address,undefined"
        subprocess.run(["gcc", "-Wall", "-Wextra", "-Werror", safe, "-c", "-o", TMP + "/balance.o",
                        HERE + "/../../companion/tbeam/main/balance.c"], check=True)
        subprocess.run(["g++", "-DARDUINO=200", safe, "-I" + TMP, "-I" + old, "-o", TMP + "/balance", HERE + "/balance_test.cpp",
                        old + "/KalmanFilter.cpp", TMP + "/balance.o", "-lm"], check=True)
        r = subprocess.run([TMP + "/balance"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


class BadStorage(unittest.TestCase):
    def test_full_and_missing(self):
        for path in ("/dev/full/x", "/proc/nope"):
            log = nerve.Log(path)
            log("x")
            time.sleep(.2)
            self.assertEqual(log.lost, 1)

    def test_blocked(self):
        """A log file that takes nothing: the loop goes on, the lines wait or are counted as lost."""
        d = tempfile.mkdtemp(dir=TMP)
        os.mkfifo(d + "/" + time.strftime("%Y-%m-%d", time.gmtime()) + ".log")
        log = nerve.Log(d)
        t = time.monotonic()
        for _ in range(6000):
            log("x")
        self.assertLess(time.monotonic() - t, 1)
        self.assertGreater(log.lost, 900)


if __name__ == "__main__":
    unittest.main()
