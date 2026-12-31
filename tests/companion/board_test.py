#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The real T-Beam on a USB port of this computer, in River's place. Hands-free.
  board_test.py PORT kill|freeze|hang-usb|hang-cpu [N]   the output is on, then River falls silent or the T-Beam hangs
  board_test.py PORT opens [N]                           opening and closing the port must not restart the T-Beam
  board_test.py PORT damage | record                     damaged lines are refused; the flight record is whole
Prints one line per try and a last line PASS or FAIL. Positions are never printed."""
import importlib.util
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
PROGRAM = os.path.join(HERE, "../../companion/river/nerve.py")
spec = importlib.util.spec_from_file_location("nerve", PROGRAM)
nerve = importlib.util.module_from_spec(spec)
spec.loader.exec_module(nerve)
LIMIT = 500


class Host:
    """A plain host: sends signs of life from a thread, collects messages."""

    def __init__(self, port, beats=True):
        self.n = nerve.Nerve(port, tempfile.mkdtemp(prefix="nerve-"))
        end = time.monotonic() + 10
        while True:
            try:
                self.n.open()
                break
            except OSError:
                if time.monotonic() > end:
                    raise
                time.sleep(.1)
        self.got, self.on, self.count, self.gone = [], beats, 0, False
        self.n.message = lambda body: self.got.append((time.monotonic(), body))
        self.stop = False
        self.t = threading.Thread(target=self.loop, daemon=True)
        self.t.start()

    def loop(self):
        due = time.monotonic()
        while not self.stop:
            if self.n.tty is None:
                self.gone = True
                return
            if self.on and time.monotonic() >= due:
                due = time.monotonic() + .1
                self.count += 1
                self.n.send("HB,%d,%d" % (self.count, time.time()))
            if self.n.tty is not None:
                self.n.read()
            time.sleep(.005)

    def close(self):
        self.stop = True
        self.t.join()
        self.n.close("done")

    def wait(self, pattern, seconds, since=0):
        end = time.monotonic() + seconds
        while True:
            for t, b in self.got[:]:
                if t >= since and re.search(pattern, b):
                    return b
            if time.monotonic() > end:
                return None
            time.sleep(.01)

    def ask(self, what, pattern, seconds=2):
        t = time.monotonic()
        self.n.send(what)
        return self.wait(pattern, seconds, t)


def value(body, name):
    m = re.search(r"(?:^|,)%s=(-?[\d.]+)" % name, body or "")
    return float(m[1]) if m else -1


def state(port):
    h = Host(port, beats=False)
    try:
        hello = h.ask("HELLO", "^HELLO")
        s = h.wait("^S,", 3, time.monotonic())
    finally:
        h.close()
    return hello, s


def program(port, how, n):
    """River's own program is killed, or frozen, with the output on"""
    ok, d = 0, tempfile.mkdtemp(prefix="nerve-")
    env = dict(os.environ, XDG_RUNTIME_DIR=d)

    def cli(*a):
        return subprocess.run([sys.executable, PROGRAM, *a], env=env, capture_output=True, text=True)

    def now():
        r = json.loads(cli("status", "--json").stdout or "{}")
        return ",".join("%s=%s" % kv for kv in r.get("S", {}).items()), r.get("HELLO", {}).get("boot", "-1")

    boot, p = value(state(port)[0], "boot"), None
    for i in range(n):
        if p is None:
            p = subprocess.Popen([sys.executable, PROGRAM, "run", "--port", port, "--log", d + "/log"], env=env)
        time.sleep(1.7)
        on = cli("on")
        time.sleep(1.3)
        was, _ = now()
        p.send_signal(signal.SIGKILL if how == "kill" else signal.SIGSTOP)
        time.sleep(.8)
        if how == "kill":
            p.wait()
            p = None
            hello, s = state(port)
            after = value(hello, "boot")
        else:
            p.send_signal(signal.SIGCONT)
            time.sleep(1.3)
            s, b = now()
            after = float(b)
        ms = value(s, "stop_ms")
        good = (on.returncode == 0 and value(was, "out") == 1 and value(s, "out") == 0 and value(s, "stops") == value(was, "stops") + 1
                and 0 < ms < LIMIT and after == boot)
        ok += good
        print("%s %2d: output %d, off after %d ms, stops %d -> %d%s %s" % (
            how, i + 1, value(was, "out"), ms, value(was, "stops"), value(s, "stops"), "" if after == boot else ", RESTARTED",
            "ok" if good else "WRONG " + on.stderr.strip()), flush=True)
    if p:
        p.terminate()
        p.wait()
    return ok == n


def hang(port, what, n):
    """River goes on giving signs of life, but the T-Beam's own program hangs"""
    ok = 0
    for i in range(n):
        h = Host(port)
        try:
            h.wait("^S,.*alive=1", 5)
            time.sleep(1.3)
            on = h.ask("ON", "^(ACK|NAK),ON")
            out = h.wait("^S,.*out=1", 2.5, time.monotonic())
            t = time.monotonic()
            h.n.send("HANG," + what)
            stop = h.wait("^STOP", 2, t) if what == "usb" else None
            end = time.monotonic() + 8
            while not h.gone and time.monotonic() < end and not h.wait("^HELLO", 0, t):
                time.sleep(.05)
        finally:
            h.close()
        time.sleep(1)
        hello, s = state(port)
        ms = int(stop.split(",")[2]) if stop else -1
        if what == "cpu":
            ms = value(hello, "fell")            # the halted processor watched the pin and kept the time
        proof = 0 < ms < LIMIT and (what == "usb" or value(hello, "wasout") == 1)
        good = on == "ACK,ON" and out and value(s, "out") == 0 and value(hello, "reset") in (4, 5, 6, 7) and proof
        ok += bool(good)
        print("hang-%s %2d: %s, %s, restarted by itself (reason %d) %d ms after the last sign, output now %d %s" % (
            what, i + 1, on, "off after %d ms" % ms, value(hello, "reset"), value(hello, "gap"),
            value(s, "out"), "ok" if good else "WRONG"), flush=True)
    return ok == n


def opens(port, n):
    first = state(port)[0]
    for _ in range(n):
        fd = os.open(port, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
        time.sleep(.05)
        os.close(fd)
        time.sleep(.05)
    last, s = state(port)
    print("opened %d times: start number %d -> %d, running for %.0f s" % (
        n, value(first, "boot"), value(last, "boot"), value(s, "up") / 1000))
    return value(first, "boot") == value(last, "boot") > 0


def damage(port):
    h = Host(port)
    h.wait("^S,.*alive=1", 5)
    time.sleep(1.3)
    bad = value(h.wait("^S,", 3, time.monotonic()), "bad")
    good, t, n = nerve.make("ON"), time.monotonic(), 0
    for i in range(8, (len(good) - 1) * 8):      # not the "$" itself: without it the line is no message at all
        b = bytearray(good)
        b[i // 8] ^= 1 << i % 8
        if b[i // 8] in b"\r\n$":
            continue
        os.write(h.n.tty, bytes(b))
        n += 1
        time.sleep(.01)
    time.sleep(1.2)
    s = h.wait("^S,", 3, time.monotonic())
    took = [b for x, b in h.got if x > t and b.startswith(("ACK", "NAK"))]
    print("%d damaged lines: %d refused, %d obeyed, output %d" % (n, value(s, "bad") - bad, len(took), value(s, "out")))
    right = h.ask("ON", "^(ACK|NAK),ON")
    h.ask("OFF", "^ACK,OFF")
    h.close()
    print("the undamaged one: %s" % right)
    return value(s, "bad") - bad == n and not took and right == "ACK,ON"


def record(port):
    h = Host(port)
    hello = h.ask("HELLO", "^HELLO")
    first, last = int(value(hello, "first")), int(value(hello, "last"))
    first = max(first, last - 20000)
    gaps = value(h.wait("^S,.*alive=1", 3, time.monotonic()), "gaps")
    t = time.monotonic()
    h.n.send("REC,%d,%d" % (first, last - first + 1))
    end = h.wait("^REND", 60, t)
    took = time.monotonic() - t
    more = value(h.wait("^S,.*alive=1", 3, time.monotonic()), "gaps") - gaps
    h.close()
    rows = [b.split(",")[1:] for _, b in h.got if b.startswith("R,")]
    seqs, kinds = [int(r[0]) for r in rows], {}
    for r in rows:
        k = nerve.KINDS.get(int(r[1]), r[1])
        kinds[k] = kinds.get(k, 0) + 1
    missing = last - first + 1 - len(set(seqs))
    ticks = [(int(r[3]), int(r[5])) for r in rows if r[1] == "2"]
    steps = [b[1] - a[1] for a, b in zip(ticks, ticks[1:]) if a[0] == b[0]]
    print("entries %d to %d: %d read in %.1f s, %d missing, %s; %s" % (first, last, len(rows), took, missing, kinds, end))
    if steps:
        print("time between ticks: %d to %d ms; silences during the reading: %d; damaged lines at this end: %d" % (
            min(steps), max(steps), more, h.n.bad))
    return bool(rows) and missing == 0 and seqs == sorted(seqs) and more == 0


if __name__ == "__main__":
    port, what = os.path.realpath(sys.argv[1]), sys.argv[2]
    n = int(sys.argv[3]) if len(sys.argv) > 3 else 20
    r = {"kill": lambda: program(port, "kill", n), "freeze": lambda: program(port, "freeze", n), "hang-usb": lambda: hang(port, "usb", n),
         "hang-cpu": lambda: hang(port, "cpu", n), "opens": lambda: opens(port, n), "damage": lambda: damage(port),
         "record": lambda: record(port)}[what]()
    print("PASS" if r else "FAIL")
    sys.exit(not r)
