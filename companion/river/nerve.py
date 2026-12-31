#!/usr/bin/python3
# SPDX-License-Identifier: MIT
"""River's side of the nerve: the T-Beam on its USB port (../tbeam).

  nerve run [--port P] [--log DIR]   owns the port, gives the signs of life, writes a dated log
  nerve status                       what the T-Beam says now
  nerve on | off                     the guarded output
  nerve record [FROM [COUNT]]        entries of the T-Beam's own flight record, as CSV

"run" does everything in one loop on purpose: if this program hangs, the signs of life stop, and the
T-Beam switches its output off after 0.3 s. Nothing in the loop may wait for anybody: the log is written
by a thread of its own, and an asker who does not listen is dropped. The other commands talk to it
through a socket.
"""
import argparse
import binascii
import glob
import json
import os
import queue
import re
import select
import socket
import sys
import termios
import threading
import time
import tty

BEAT = 0.1
PAGE = 500                   # entries of the record per request: the answer fits into the socket at once
KEEP_DAYS = 30
SOCKET = os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "nerve.sock")
PORT = "/dev/river-nerve"
LOGS = os.path.expanduser("~/.local/share/nerve")
RECORD = ("seq kind flags boot time up_ms lat lon alt_dm press_pa temp_c100 hum_c100 vbus_mv batt_mv sys_mv "
          "stops stop_ms sats reset beats").split()
KINDS = {1: "start", 2: "tick", 3: "stop", 4: "silent", 5: "alive", 6: "on", 7: "off"}


def make(body):
    raw = body.encode()
    return b"$%s*%04X\n" % (raw, binascii.crc_hqx(raw, 0xFFFF))


class Lines:
    """Turns bytes into (kind, text): "msg" for a whole message, "log" for log text, "bad"."""

    def __init__(self):
        self.rest = b""

    def feed(self, data):
        *lines, self.rest = (self.rest + data).split(b"\n")
        if len(self.rest) > 4096:
            self.rest = b""
            yield "bad", ""
        for line in lines:
            line = line.strip(b"\r")
            m = re.fullmatch(rb"\$([^$*]+)\*([0-9A-F]{4})", line)
            if m and binascii.crc_hqx(m[1], 0xFFFF) == int(m[2], 16):
                yield "msg", m[1].decode("ascii", "replace")
            elif line.startswith(b"#"):
                yield "log", line[1:].decode("utf-8", "replace")
            elif line:
                yield "bad", line.decode("utf-8", "replace")


def fields(body):
    name, *rest = body.split(",")
    return name, dict(p.split("=", 1) for p in rest if "=" in p)


class Log:
    """One file per day, written by a thread: slow or full storage must not cost a sign of life."""

    def __init__(self, path):
        self.path, self.lost = path, 0
        self.q = queue.Queue(5000)
        threading.Thread(target=self.work, daemon=True).start()

    def __call__(self, text):
        try:
            self.q.put_nowait((time.time(), text))
        except queue.Full:
            self.lost += 1

    def work(self):
        day = f = None
        while True:
            t, text = self.q.get()
            try:
                today = time.strftime("%Y-%m-%d", time.gmtime(t))
                if today != day:
                    os.makedirs(self.path, mode=0o700, exist_ok=True)
                    f = os.open(os.path.join(self.path, today + ".log"), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
                    day = today
                    for old in sorted(glob.glob(os.path.join(self.path, "20??-??-??.log")))[:-KEEP_DAYS]:
                        os.unlink(old)
                os.write(f, ("%.2f %s\n" % (t, text)).encode())
            except OSError:
                self.lost += 1
                day = None


class Nerve:
    def __init__(self, port, logs, role=None):
        self.port, self.role = port, role
        self.tty = None
        self.lines = Lines()
        self.state = {}          # the last S, A, G, HELLO and P
        self.seen = 0            # when the T-Beam last said something
        self.n = self.bad = self.late = self.lost = 0
        self.worst = 0.0         # longest time between two signs of life
        self.write_log = Log(logs)
        self.logged = {}         # S, A and G go into the log every 10 s, and at once when it matters
        self.jobs = []           # [client, name, answer lines, deadline]

    # --- the port ---
    def open(self):
        fd = os.open(self.port, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
        try:
            import fcntl
            fcntl.ioctl(fd, termios.TIOCEXCL)
            tty.setraw(fd)
            # DTR and RTS stay as the kernel sets them, both on: DTR off with RTS on restarts the board.
        except (OSError, termios.error) as e:   # the second is not one of the first
            os.close(fd)
            raise OSError(*e.args) from e
        self.tty = fd
        self.state, self.seen = {}, 0
        self.lines = Lines()
        self.write_log("port open")
        self.send("HELLO")

    def close(self, why):
        if self.tty is not None:
            os.close(self.tty)
            self.tty = None
            self.lost += 1
            self.write_log("port lost: %s" % why)
        for job in self.jobs[:]:
            self.finish(job, "the T-Beam is gone")

    def send(self, body):
        try:
            return os.write(self.tty, make(body)) > 0
        except BlockingIOError:
            return False         # full: the T-Beam does not listen
        except OSError as e:
            self.close(e.strerror)
            return False

    def read(self):
        try:
            data = os.read(self.tty, 65536)
        except BlockingIOError:
            return
        except OSError as e:
            return self.close(e.strerror)
        if not data:
            return self.close("end")
        for kind, text in self.lines.feed(data):
            if kind == "msg":
                self.message(text)
            else:
                self.bad += kind == "bad"
                self.write_log(("# " if kind == "log" else "? ") + text)

    def message(self, body):
        self.seen = time.monotonic()
        name, f = fields(body)
        if name in ("S", "A", "G", "HELLO", "P"):
            self.state[name] = f
        if name == "HELLO" and self.role and f.get("role") != self.role:
            return self.close("this is not River's T-Beam, but: " + body[:60])
        if name in ("S", "A", "G"):
            key = [f.get(k) for k in ("alive", "out", "stops", "fix")]
            old = self.logged.get(name)
            if not old or old[0] != key or self.seen - old[1] >= 9.5:
                self.logged[name] = key, self.seen
                self.write_log(body)
        elif name not in ("R", "REND"):
            self.write_log(body)
        for job in self.jobs[:]:
            if job[1] == "REC":
                if name == "R":
                    job[2].append(body)
                    job[3] = time.monotonic() + 5
                elif name == "REND" or body.startswith("NAK,REC"):
                    self.finish(job, None if name == "REND" else body)
            elif body.startswith(("ACK,%s" % job[1], "NAK,%s" % job[1])):
                self.finish(job, None if name == "ACK" else body)

    # --- the socket ---
    def finish(self, job, error):
        self.jobs.remove(job)
        try:
            job[0].settimeout(0.05)
            job[0].sendall(json.dumps({"error": error, "lines": job[2]}).encode())
        except OSError:
            pass
        job[0].close()

    def report(self):
        return {"port": self.tty is not None, "said_s": round(time.monotonic() - self.seen, 1) if self.seen else None,
                "sent": self.n, "late": self.late, "worst_ms": round(self.worst * 1000), "bad": self.bad,
                "lost": self.lost, "unlogged": self.write_log.lost, **self.state}

    def client(self, server):
        c, _ = server.accept()
        c.settimeout(0.05)       # a slow asker must not cost a sign of life
        try:
            ask = json.loads(c.recv(4096))
            what, first, count = str(ask["do"]), int(ask.get("from", 0)), int(ask.get("count", 0))
        except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError):
            return c.close()
        job = [c, what, [], time.monotonic() + 3]
        self.jobs.append(job)
        if what == "status":
            job[2].append(self.report())
            self.finish(job, None)
        elif self.tty is None:
            self.finish(job, "no T-Beam on the USB port")
        elif what in ("ON", "OFF"):
            self.send(what)
        elif what == "REC":
            if sum(j[1] == "REC" for j in self.jobs) > 1:
                self.finish(job, "busy with another reading of the record")
            elif first < 1 or not 1 <= count <= PAGE:
                self.finish(job, "from 1, and 1 to %d entries" % PAGE)
            else:
                self.send("REC,%d,%d" % (first, count))
        else:
            self.finish(job, "what?")

    def run(self, path=SOCKET, until=lambda: False):
        probe = socket.socket(socket.AF_UNIX)
        try:
            probe.connect(path)
            sys.exit("nerve runs already")
        except OSError:
            pass
        finally:
            probe.close()
        if os.path.exists(path):
            os.unlink(path)
        server = socket.socket(socket.AF_UNIX)
        old = os.umask(0o177)
        server.bind(path)
        os.umask(old)
        server.listen(4)
        due = last = time.monotonic()
        retry = 0
        try:
            while not until():
                now = time.monotonic()
                if self.tty is None and now >= retry:
                    retry = now + 1
                    try:
                        self.open()
                        due = last = now
                    except OSError:
                        pass
                if now >= due:
                    if self.tty is not None:
                        self.worst = max(self.worst, now - last)
                        self.late += now - last > 0.25
                        self.n += self.send("HB,%d,%d" % (self.n + 1, time.time()))
                    last = now
                    due = max(due + BEAT, now)   # after a stall go on from here, no burst
                for job in self.jobs[:]:
                    if now > job[3]:
                        self.finish(job, "no answer")
                wait = [server] + ([self.tty] if self.tty is not None else [])
                ready, _, _ = select.select(wait, [], [], max(0, due - time.monotonic()))
                if self.tty in ready:
                    self.read()
                if server in ready:
                    self.client(server)
        finally:
            server.close()
            if os.path.exists(path):
                os.unlink(path)


def ask(what, **more):
    for _ in range(3):
        s = socket.socket(socket.AF_UNIX)
        s.settimeout(20)
        try:
            s.connect(SOCKET)
        except OSError:
            sys.exit("nerve does not run")
        try:
            s.sendall(json.dumps({"do": what, **more}).encode())
            got = b""
            while d := s.recv(65536):
                got += d
            r = json.loads(got)
            break
        except (OSError, ValueError):   # dropped: this side was too slow
            pass
        finally:
            s.close()
    else:
        sys.exit("no answer from nerve: not done, or not known")
    if r["error"]:
        sys.exit(r["error"])
    return r["lines"]


def show(r):
    if not r["port"]:
        return "No T-Beam on the USB port."
    if r["said_s"] is None or r["said_s"] > 3:
        return "The T-Beam is on the USB port, but says nothing%s." % (" since %.0f s" % r["said_s"] if r["said_s"] else "")
    s, a, g = r.get("S", {}), r.get("A", {}), r.get("G", {})
    out = ["T-Beam: %s, output %s, stops by silence: %s" % (
        "hears River" if s.get("alive") == "1" else "does not hear River", "ON" if s.get("out") == "1" else "off",
        s.get("stops", "?"))]
    if a.get("air") == "1":
        out.append("Air: %s C, %s %%, %.1f hPa" % (a["t"], a["h"], int(a["p"]) / 100))
    out.append("GPS: %s satellites%s" % (g.get("sats", "?"), ", %s m above the sea" % g["alt"] if g.get("fix") == "1"
                                       else ", no position yet"))
    out.append("Record: %s entries, radio packets sent: %s" % (a.get("rec", "?"), a.get("sent", "?")))
    out.append("Signs of life: %d, longest gap %d ms, damaged lines %d" % (r["sent"], r["worst_ms"], r["bad"]))
    return "\n".join(out)


def main():
    p = argparse.ArgumentParser(description="The T-Beam as River's nerve")
    sub = p.add_subparsers(dest="do", required=True)
    r = sub.add_parser("run")
    r.add_argument("--port", default=PORT)
    r.add_argument("--log", default=LOGS)
    r.add_argument("--role", default="river", choices=("river", "ground"), help="which T-Beam this is")
    st = sub.add_parser("status")
    st.add_argument("--json", action="store_true")
    sub.add_parser("on")
    sub.add_parser("off")
    rec = sub.add_parser("record")
    rec.add_argument("first", type=int, nargs="?")
    rec.add_argument("count", type=int, nargs="?", default=1000)
    a = p.parse_args()
    if a.do == "run":
        return Nerve(a.port, a.log, a.role).run()
    if a.do == "status":
        r = ask("status")[0]
        return print(json.dumps(r) if a.json else show(r))
    if a.do in ("on", "off"):
        ask(a.do.upper())
        return print("output", a.do)
    last = int(ask("status")[0].get("A", {}).get("rec", 0))
    if not last or a.count < 1:
        sys.exit("the T-Beam has not said yet how long its record is" if a.count > 0 else "how many?")
    first = max(1, last - a.count + 1 if a.first is None else a.first)   # without FROM: the newest ones
    end = min(last, first + a.count - 1)
    print(",".join(RECORD))
    for at in range(first, end + 1, PAGE):
        for x in ask("REC", **{"from": at, "count": min(PAGE, end - at + 1)}):
            v = x.split(",")[1:]
            v[1] = KINDS.get(int(v[1]), v[1])
            print(",".join(v))


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, BrokenPipeError):
        pass
