#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Walk mode (apps/pace-beads-bridge) with made-up walks, a made-up sensor and a made-up logind. Silent, no window.

1. The Python step detector answers like Chronograph's C++ code for every sample (needs g++ and Chronograph's source,
   src/phone-apps/harbour-chronograph.tgz).
2. It counts generated walks and ignores standing, handling and bumps, at the rate River's sensor gives.
3. The bridge speaks Pace Beads' protocol: the client here does the same calls in the same order as sensorfw.rs.
   Needs dbus-run-session. Runs in real time, about 45 seconds.
4. Pace Beads' own recorder counts the same steps, if a PC build of it is in build/river-apps/pedometer.
5. build-pace-beads stops when Alpine offers other packages than the pinned ones. Downloads nothing.
"""
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
import io
import math
import os
from pathlib import Path
import random
import re
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import unittest

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
APP = HERE.parents[1] / "apps/pace-beads-bridge"
RECORDER = HERE.parents[1] / "build/river-apps/pedometer/target/debug/pace-beads-recorder"
CHRONOGRAPH = HERE.parents[1] / "src/phone-apps/harbour-chronograph.tgz"
sys.path.insert(0, str(APP))
from step_detector import StepDetector  # noqa: E402

SCALE = 0.000598205     # River's sensor, +-2 g


def gait(cadence, seconds, bumps, rng, start=2.0, weak=1.0):
    """The bumps of a walk as (time, m/s^2, width), and how many steps it has."""
    out, steps, t = [], 0, start
    while t < start + seconds:
        k = max(0.0, rng.gauss(1, 0.1)) * (weak if steps % 2 else 1)
        out += [(t + at, k * a, w) for at, a, w in bumps]
        steps += 1
        t += (1 + rng.gauss(0, 0.03)) / cadence
    return out, steps


POCKET = [(0.0, 4.5, 0.06), (0.18, -2.0, 0.07)]
HAND = [(0.0, 2.6, 0.07), (0.24, 1.0, 0.05)]       # carried in the hand: softer, with an echo


def samples(bumps, seconds, rng, noise=0.15, rate=33.0, sway=0.0, tilt=None):
    """Readings as the bridge gets them: uneven spacing, the axes a few milliseconds apart, rounded, cut off at 2 g."""
    out, t = [], 0.0
    bumps = sorted(bumps)
    pending = 0
    while t < seconds:
        raw = []
        for axis in range(3):
            at = t + axis * 0.0085
            while pending < len(bumps) and bumps[pending][0] < at - 1.5:
                pending += 1
            g = 9.81
            for when, a, w in bumps[pending:]:
                if when > at + 1.5:
                    break
                g += a * math.exp(-0.5 * ((at - when) / w) ** 2)
            pitch, roll = tilt(at) if tilt else (0.5, 0.3)
            unit = (math.sin(roll), math.cos(roll) * math.sin(pitch), math.cos(roll) * math.cos(pitch))[axis]
            value = g * unit + rng.gauss(0, noise)
            if axis == 0:
                value += sway * math.sin(2 * math.pi * 0.9 * at)
            raw.append(max(-32768, min(32767, round(value / SCALE))) * SCALE)
        out.append((int((t + 0.0125 + 5) * 1e6), *raw))
        t += max(0.024, rng.gauss(1 / rate, 0.002))
    return out


def count(data):
    d = StepDetector()
    return sum(d.add_sample(*s) for s in data)


def carried(rng):
    """Held in the hand while standing: the tilt wanders, the hand trembles."""
    p = [rng.uniform(0, 6) for _ in range(4)]
    return lambda t: (0.6 + 0.5 * math.sin(0.5 * t + p[0]) + 0.15 * math.sin(1.9 * t + p[1]),
                      0.4 * math.sin(0.7 * t + p[2]) + 0.1 * math.sin(2.3 * t + p[3]))


def table_bumps(rng, seconds):
    """Knocks on the table, each ringing for a moment."""
    out, t = [], 2.0
    while t < seconds:
        a = rng.uniform(1, 9)
        out += [(t, a, 0.012), (t + 0.05, -a / 2, 0.012), (t + 0.1, a / 4, 0.012)]
        t += rng.uniform(0.3, 4)
    return out


def walks():
    for cadence in (1.5, 1.7, 1.9, 2.0, 2.2):
        for name, bumps, noise, sway in (("pocket", POCKET, 0.35, 0.8), ("hand", HAND, 0.2, 0.4)):
            for seed in range(3):
                rng = random.Random(f"{name}{cadence}{seed}")
                b, taken = gait(cadence, 60, bumps, rng)
                yield f"{name}, {cadence}/s, {seed}", samples(b, 66, rng, noise, sway=sway), taken


class Detector(unittest.TestCase):
    def test_walks(self):
        worst = 0
        for name, data, taken in walks():
            with self.subTest(name):
                got = count(data)
                worst = max(worst, abs(got - taken) / taken)
                self.assertLessEqual(abs(got - taken), taken * 0.05, f"{got} of {taken}")
        print(f"30 generated walks: at most {worst:.1%} off")

    def test_not_walking(self):
        for seed in range(5):
            rng = random.Random(seed)
            for name, data in (("lying", samples([], 300, rng, 0.03)),
                               ("held, standing", samples([], 120, rng, 0.12, tilt=carried(rng))),
                               ("table bumps", samples(table_bumps(rng, 120), 124, rng, 0.03))):
                with self.subTest(name, seed=seed):
                    self.assertEqual(count(data), 0)

    def test_short_walk_is_not_counted(self):
        rng = random.Random(1)
        self.assertEqual(count(samples(gait(1.8, 2.2, POCKET, rng)[0], 10, rng)), 0)

    def test_slow_sensor_would_miscount(self):
        """Why the bridge refuses a slow sensor: 8 readings a second, as at 104 Hz, lose part of a brisk walk."""
        rng = random.Random(2)
        b, taken = gait(2.2, 60, HAND, rng)
        every = samples(b, 66, rng, 0.2)
        self.assertLess(count(every[::4]), taken * 0.9)
        self.assertGreater(count(every), taken * 0.95)

    def test_gap_adds_no_steps(self):
        """The bridge goes on after a stall or a slow stretch of the sensor: that must not invent steps."""
        for seed in range(6):
            rng = random.Random(200 + seed)
            b, _ = gait(1.8, 30, POCKET, rng)
            walk = samples(b, 32, rng, 0.35)
            standing = samples([], 30, rng, 0.12, tilt=carried(rng))
            b, taken = gait(1.8, 30, POCKET, rng)
            again = samples(b, 32, rng, 0.35)
            for gap in (0.5, 0.9, 1.5, 2.5, 4, 14):
                with self.subTest(seed=seed, gap=gap):
                    def after(data, step=1):
                        shift = walk[-1][0] + int(gap * 1e6) - data[0][0]
                        return count(walk + [(t + shift, *v) for t, *v in data[::step]]) - count(walk)
                    self.assertLessEqual(after(standing), 1)        # 1: the last step before the gap
                    self.assertLessEqual(after(standing, 5), 1)
                    self.assertLessEqual(after(again), taken * 1.05 + 1)
                    self.assertGreaterEqual(after(again), taken * 0.95 - 2)
                    self.assertLessEqual(after(again, 5), taken * 1.05 + 1)

    @unittest.skipUnless(shutil.which("g++"), "SKIPPED: needs g++")
    @unittest.skipUnless(CHRONOGRAPH.exists(), f"SKIPPED: needs Chronograph's source, {CHRONOGRAPH}")
    def test_same_as_chronograph(self):
        with tempfile.TemporaryDirectory() as t:
            with tarfile.open(CHRONOGRAPH) as tar:
                self.assertIn(tar.pax_headers["comment"], (APP / "ORIGIN.md").read_text(), "another commit")
                for name in ("StepDetector.cpp", "StepDetector.h"):
                    Path(t, name).write_bytes(tar.extractfile(f"harbour-chronograph-HEAD/src/{name}").read())
            subprocess.run(["g++", "-O2", "-ffp-contract=off", f"-I{t}", HERE / "step_detector_reference.cpp",
                            f"{t}/StepDetector.cpp", "-o", f"{t}/reference"], check=True)
            total = 0
            sets = [d for _, d, _ in walks()][::2]
            for seed in range(12):
                rng = random.Random(100 + seed)
                rate = (33, 26, 40)[seed % 3]
                # everything mixed: walks with a weak leg, changes of pace, knocks, a pause of the sensor
                b, at = [], 2.0
                while at < 170:
                    length = rng.uniform(5, 30)
                    b += gait(rng.uniform(0.8, 3), length, rng.choice((POCKET, HAND)), rng, at, rng.uniform(0.2, 1))[0]
                    at += length + rng.choice((0, 0, 3))
                b += table_bumps(rng, 170)
                d = samples(b, 175, rng, rng.uniform(0.05, 0.8), rate, 1.0, carried(rng))
                sets.append(d[:1500] + d[1500 + 40 * (seed % 2):] + [d[-1], d[10]])
            for data in sets:
                out = subprocess.run([f"{t}/reference"], input=b"".join(struct.pack("=Q3d", *s) for s in data),
                                     capture_output=True, check=True).stdout
                d = StepDetector()
                self.assertEqual(bytes(d.add_sample(*s) for s in data), out)
                total += len(data)
                self.assertGreater(sum(out), 0)
            print(f"same answer as the C++ code for {total} samples in {len(sets)} signals")


class Build(unittest.TestCase):
    """build-pace-beads with a made-up package index in its download folder."""
    def setUp(self):
        loader = SourceFileLoader("build", str(APP / "build-pace-beads"))
        self.build = module_from_spec(spec_from_loader("build", loader))
        loader.exec_module(self.build)
        self.pinned = [line.split() for line in self.build.PACKAGES.read_text().splitlines() if line[0] != "#"]
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.work = Path(folder.name)
        (self.work / "dl").mkdir()

    def choose(self, packages):
        others = " ".join(name for name, _, _ in packages if name != "musl-dev")
        for repo, listed in (("main", packages), ("community", [])):
            text = "\n\n".join(f"C:{c}\nP:{p}\nV:{v}" + (f"\nD:{others}" if p == "musl-dev" else "")
                               for p, v, c in listed).encode()
            with tarfile.open(self.work / f"dl/{repo}.tar.gz", "w:gz") as tar:
                info = tarfile.TarInfo("APKINDEX")
                info.size = len(text)
                tar.addfile(info, io.BytesIO(text))
        return self.build.choose(self.work)

    def test_pinned_packages(self):
        self.assertEqual(sorted(self.choose(self.pinned)), sorted(name for name, _, _ in self.pinned))
        self.assertFalse((self.work / "packages.txt").exists())

    def test_other_packages_stop_the_build(self):
        at = next(i for i, p in enumerate(self.pinned) if p[0] == "gtk4.0-dev")
        name, version, checksum = self.pinned[at]
        for what, new in (("version", [[name, "9.9-r0", checksum]]), ("checksum", [[name, version, "Q1other="]]),
                          ("one more", [self.pinned[at], ["zz-new", "1-r0", "Q1new="]])):
            with self.subTest(what):
                with self.assertRaisesRegex(SystemExit, re.escape(" ".join(new[-1]))):
                    self.choose(self.pinned[:at] + new + self.pinned[at + 1:])
                self.assertIn(" ".join(new[-1]), (self.work / "packages.txt").read_text())
        less = next(i for i, p in enumerate(self.pinned) if p[0] not in self.build.NEED)
        with self.assertRaisesRegex(SystemExit, "  - " + re.escape(self.pinned[less][0])):
            self.choose(self.pinned[:less] + self.pinned[less + 1:])


# ---- the bridge, inside dbus-run-session ----

def bus_part():
    import gi
    gi.require_version("Gio", "2.0")
    from gi.repository import Gio, GLib

    LOGIND = """<node><interface name="org.freedesktop.login1.Manager"><method name="Inhibit">
    <arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="s" direction="in"/>
    <arg type="h" direction="out"/></method>
    <method name="Suspend"><arg type="b" direction="in"/></method>
    <property name="BlockInhibited" type="s" access="read"/></interface></node>"""
    folder = Path(tempfile.mkdtemp(dir=os.environ["WALK_TEST"]))
    iio = folder / "iio"
    panel = folder / "drm/card0-DSI-1/enabled"
    pcm = folder / "asound/card0/pcm0p/sub0/status"
    for file in (panel, pcm):
        file.parent.mkdir(parents=True)

    class Logind:
        def __init__(self):
            self.locks, self.asked, self.refuse = [], [], False
            self.sleeps, self.refusals, self.other = [], 0, ""      # per Suspend: how many blockers were held
            ready = threading.Event()
            Gio.bus_own_name(Gio.BusType.SESSION, "org.freedesktop.login1", 0, self.on_bus, lambda *_: ready.set(), None)
            threading.Thread(target=GLib.MainLoop().run, daemon=True).start()
            assert ready.wait(5)

        def on_bus(self, bus, _name):
            info = Gio.DBusNodeInfo.new_for_xml(LOGIND).interfaces[0]
            bus.register_object("/org/freedesktop/login1", info, self.on_call,
                                lambda *_: GLib.Variant("s", "handle-power-key" + self.other), None)

        def on_call(self, _b, _s, _p, _i, method, args, call):
            if method == "Suspend":
                self.sleeps.append(self.held())
                if self.refusals:
                    self.refusals -= 1
                    return call.return_dbus_error("org.freedesktop.DBus.Error.AccessDenied", "not now")
                return call.return_value(None)
            self.asked.append(args.unpack())
            if self.refuse:
                return call.return_dbus_error("org.freedesktop.DBus.Error.AccessDenied", "not allowed")
            ours, theirs = os.pipe()
            fds = Gio.UnixFDList.new()
            fds.append(theirs)
            os.close(theirs)
            os.set_blocking(ours, False)
            self.locks.append(ours)
            call.return_value_with_unix_fd_list(GLib.Variant("(h)", (0,)), fds)

        def held(self):
            n = 0
            for fd in self.locks:
                try:
                    n += os.read(fd, 1) != b""
                except BlockingIOError:
                    n += 1
            return n

    class Sensor(threading.Thread):
        """River's accelerometer in a folder: walks at two steps a second while `walking` is set."""
        def __init__(self):
            super().__init__(daemon=True)
            for n, name in ((0, "pmic"), (4, "lsm6dsm_gyro"), (7, "lsm6dsm_accel")):
                d = iio / f"iio:device{n}"
                d.mkdir(parents=True)
                (d / "name").write_text(name + "\n")
            (d / "in_accel_scale").write_text(f"{SCALE}\n")
            self.fds = []
            for axis in "xyz":
                (d / f"in_accel_{axis}_raw").write_text("     0\n")
                self.fds.append(os.open(d / f"in_accel_{axis}_raw", os.O_WRONLY))
            self.walking = False
            self.broken = False         # answers with something that is no number
            self.phase, self.rng = 0.0, random.Random(5)
            self.start()

        def run(self):
            last = time.monotonic()
            while True:
                now = time.monotonic()
                self.phase = self.phase + 2 * (now - last) if self.walking else 0.0
                last = now
                bounce = 3 * math.sin(2 * math.pi * self.phase) if self.walking else 0
                for fd, unit in zip(self.fds, (0.3, 0.5, -0.81)):
                    value = round(((9.81 + bounce) * unit + self.rng.gauss(0, 0.1)) / SCALE)
                    os.pwrite(fd, b"  busy\n" if self.broken else b"%6d\n" % value, 0)
                time.sleep(0.008)

    class Client:
        """Does what Session::open and FrameDecoder in Pace Beads' sensorfw.rs do, in the same order."""
        def __init__(self):
            self.bus = Gio.bus_get_sync(Gio.BusType.SESSION)
            manager = ("/SensorManager", "local.SensorManager")
            assert self.call(*manager, "loadPlugin", GLib.Variant("(s)", ("stepcountersensor",)), "(b)") == (True,)
            self.id, = self.call(*manager, "requestSensor",
                                 GLib.Variant("(sx)", ("stepcountersensor", os.getpid())), "(i)")
            assert self.id >= 0
            self.socket = socket.socket(socket.AF_UNIX)
            self.socket.connect(os.environ["XDG_RUNTIME_DIR"] + "/river-walk/sensord.sock")
            self.socket.sendall(struct.pack("=i", self.id))
            self.socket.settimeout(5)
            assert len(self.socket.recv(1)) == 1
            self.socket.setblocking(False)
            self.sensor("setStandbyOverride", GLib.Variant("(ib)", (self.id, True)))
            self.sensor("start", GLib.Variant("(i)", (self.id,)))
            self.buffer, self.values, self.closed = b"", [], False

        def call(self, path, interface, method, args, reply=None):
            return self.bus.call_sync("com.nokia.SensorService", path, interface, method, args,
                                      GLib.VariantType(reply) if reply else None, 0, 5000, None).unpack()

        def sensor(self, method, args=None):
            return self.call("/SensorManager/stepcountersensor", "local.StepCounterSensor", method, args)

        def steps(self):
            (_time, value), = self.sensor("steps")
            return value

        def read(self):
            try:
                while data := self.socket.recv(1024):
                    self.buffer += data
                self.closed = True
            except BlockingIOError:
                pass
            except ConnectionError:
                self.closed = True
            while len(self.buffer) >= 4:
                n, = struct.unpack_from("=I", self.buffer)
                if len(self.buffer) < 4 + 16 * n:
                    break
                self.values += [struct.unpack_from("=QI", self.buffer, 4 + 16 * i)[1] for i in range(n)]
                self.buffer = self.buffer[4 + 16 * n:]
            return self.values

    def walk(method, reply=None):
        return Gio.bus_get_sync(Gio.BusType.SESSION).call_sync(
            "com.nokia.SensorService", "/local/river/Walk", "local.river.Walk", method, None,
            GLib.VariantType(reply) if reply else None, 0, 5000, None).unpack()

    def state():
        return walk("GetState", "(buus)")

    def until(what, condition, seconds=8):
        end = time.monotonic() + seconds
        while not condition():
            if time.monotonic() > end:
                raise AssertionError(f"no {what} after {seconds} s")
            time.sleep(0.03)

    LAUNCH = """
import sys; from pathlib import Path
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
sys.dont_write_bytecode = True; sys.path.insert(0, sys.argv[1])
loader = SourceFileLoader("bridge", sys.argv[1] + "/river-walk-bridge")
m = module_from_spec(spec_from_loader("bridge", loader)); loader.exec_module(m)
m.IIO = Path(sys.argv[2]); m.DRM = m.IIO.parent / "drm"; m.SOUND = m.IIO.parent / "asound"
for a in sys.argv[3:]:
    k, v = a.split("="); setattr(m, k, float(v))
sys.exit(m.main())"""

    logind, sensor = Logind(), Sensor()

    class TestBridge(unittest.TestCase):
        def bridge(self, *settings):
            p = subprocess.Popen([sys.executable, "-c", LAUNCH, str(APP), str(iio), *settings], stderr=subprocess.PIPE)
            self.addCleanup(lambda: (p.kill(), p.wait(), p.stderr.close()))

            def up():
                try:
                    return state()
                except GLib.Error:
                    return None
            until("bridge", up)
            return p

        def setUp(self):
            panel.write_text("enabled\n")
            pcm.write_text("closed\n")
            logind.sleeps, logind.refusals, logind.other = [], 0, ""

        def tearDown(self):
            sensor.walking = sensor.broken = False
            until("release", lambda: logind.held() == 0)

        def test_a_walk_and_a_kill(self):
            p = self.bridge()
            self.assertEqual(state(), (False, 0, 0, ""))
            c = Client()
            until("first value", c.read)
            self.assertEqual((c.read(), logind.held()), ([0], 0), "nothing is held before Start")
            sensor.walking = True
            time.sleep(1.5)
            self.assertEqual((c.read(), state()[1]), ([0], 0), "nothing is counted before Start")
            walk("Start")
            walk("Start")
            self.assertEqual((logind.held(), logind.asked[-1][0], logind.asked[-1][3]), (1, "sleep", "block"))
            until("steps", lambda: c.read()[-1] >= 10, 12)
            now = c.read()[-1]
            self.assertEqual(c.values, sorted(set(c.values)))
            self.assertIn(c.steps() - now, (0, 1))
            self.assertIn(state()[1] - now, (0, 1))
            seconds = state()[2]
            self.assertLessEqual(abs(state()[1] - 2 * seconds), 4)
            # one client leaves, another one comes in the middle and is told where the counter stands
            c.socket.close()
            late = Client()
            until("first value", late.read)
            self.assertGreaterEqual(late.values[0], now)
            until("more steps", lambda: late.read()[-1] > late.values[0] + 1)
            walk("Stop")
            self.assertEqual((logind.held(), state()[0]), (0, False))
            stood = c_total = late.steps()
            time.sleep(1.5)
            self.assertEqual(late.steps(), stood, "nothing is counted after Stop")
            # killed in the middle of the next walk
            walk("Start")
            self.assertEqual(logind.held(), 1)
            until("steps", lambda: late.read()[-1] >= c_total + 6, 12)
            p.send_signal(signal.SIGKILL)
            until("release", lambda: logind.held() == 0, 2)
            until("hang-up", lambda: late.read() and late.closed, 2)
            self.bridge()
            self.assertEqual(Client().steps(), late.values[-1], "the counter goes on after a kill")
            walking, steps, _seconds, problem = state()
            self.assertEqual((walking, problem), (False, "Walk mode ended unexpectedly"))
            self.assertEqual(steps, late.values[-1] - c_total, "the steps so far")

        def test_slow_sensor(self):
            self.bridge("CHECK_S=0.5", "MIN_RATE_HZ=1000")
            walk("Start")
            time.sleep(1.2)
            self.assertTrue(state()[0], "two slow checks do not end the walk")
            until("stop", lambda: not state()[0], 2)
            self.assertRegex(state()[3], r"too slow: \d+\.\d readings per second instead of 1000")
            self.assertEqual(logind.held(), 0)

        def test_sensor_hiccups(self):
            """Slow checks with a good one in between: the walk goes on and counts."""
            self.bridge("CHECK_S=0.5")
            sensor.walking = True
            walk("Start")
            for _ in range(3):
                sensor.broken = True
                time.sleep(0.9)
                sensor.broken = False
                time.sleep(1.2)
            self.assertEqual(state()[::3], (True, ""))
            before = state()[1]
            until("steps", lambda: state()[1] >= before + 6, 8)
            self.assertLessEqual(state()[1], 2 * (state()[2] + 1) + 1)
            walk("Stop")

        def test_silent_sensor(self):
            self.bridge("SILENT_S=1")
            walk("Start")
            sensor.broken = True
            until("stop", lambda: not state()[0], 3)
            self.assertIn("gives no readings", state()[3])
            self.assertEqual(logind.held(), 0)

        def forgotten(self, *settings):
            self.bridge("IDLE_STOP_S=0.4", "SLEEP_EVERY_S=0.2", *settings)
            walk("Start")
            until("stop", lambda: not state()[0], 3)

        def test_sleep_after_a_forgotten_walk(self):
            panel.write_text("disabled\n")
            logind.refusals = 2
            self.forgotten()
            until("suspend", lambda: len(logind.sleeps) == 3, 3)
            time.sleep(0.7)
            self.assertEqual(logind.sleeps, [0, 0, 0], "two refusals, one suspend, the blocker released before")

        def test_sleep_is_not_asked_for_ever(self):
            panel.write_text("disabled\n")
            logind.refusals = 100
            self.forgotten("SLEEP_TRIES=3")
            time.sleep(1.5)
            self.assertEqual(len(logind.sleeps), 3)

        def test_no_sleep_with_the_screen_on_or_unknown(self):
            for text in ("enabled\n", "", None):
                with self.subTest(text):
                    panel.unlink() if text is None else panel.write_text(text)
                    p = self.bridge("IDLE_STOP_S=0.4", "SLEEP_EVERY_S=0.2")
                    walk("Start")
                    until("stop", lambda: not state()[0], 3)
                    time.sleep(0.6)
                    p.kill()
                    p.wait()
            self.assertEqual(logind.sleeps, [])

        def test_screen_lit_for_a_moment(self):
            """A notification while music plays must not end the asking, nor a dark moment send the phone to sleep."""
            panel.write_text("disabled\n")
            pcm.write_text("state: RUNNING\nowner_pid   : 1\n")
            self.forgotten("DARK_CHECKS=5")
            panel.write_text("enabled\n")
            time.sleep(0.5)
            pcm.write_text("closed\n")
            panel.write_text("disabled\n")
            time.sleep(0.5)
            self.assertEqual(logind.sleeps, [], "dark for a moment only")
            until("suspend", lambda: logind.sleeps == [0], 3)

        def test_state_that_cannot_be_saved(self):
            self.bridge()
            block = Path(os.environ["XDG_RUNTIME_DIR"], "river-walk/walk.new")
            block.mkdir()
            try:
                with self.assertRaisesRegex(GLib.Error, "cannot save"):
                    walk("Start")
                self.assertFalse(state()[0])
                self.assertEqual(logind.held(), 0)
            finally:
                block.rmdir()
            walk("Start")
            self.assertTrue(state()[0])
            walk("Stop")
            until("release", lambda: logind.held() == 0)

        def test_no_sleep_after_stop(self):
            panel.write_text("disabled\n")
            self.bridge("SLEEP_EVERY_S=0.2")
            walk("Start")
            walk("Stop")
            time.sleep(0.8)
            self.assertEqual(logind.sleeps, [])

        def test_sleep_waits_for_sound_and_other_blockers(self):
            panel.write_text("disabled\n")
            pcm.write_text("state: RUNNING\nowner_pid   : 1\n")
            self.forgotten("SLEEP_TRIES=4")
            time.sleep(1.2)
            self.assertEqual(logind.sleeps, [])
            logind.other = ":sleep"
            pcm.write_text("closed\n")
            time.sleep(0.4)
            self.assertEqual(logind.sleeps, [], "another program's blocker is respected")
            logind.other = ""
            until("suspend", lambda: logind.sleeps == [0], 2)

        def test_new_walk_cancels_the_sleep(self):
            panel.write_text("disabled\n")
            self.bridge("IDLE_STOP_S=0.5", "SLEEP_EVERY_S=0.4")
            walk("Start")
            until("stop", lambda: not state()[0], 3)
            walk("Start")
            time.sleep(0.45)
            self.assertEqual((logind.sleeps, state()[0]), ([], True))

        def test_sleep_after_a_kill(self):
            panel.write_text("disabled\n")
            p = self.bridge()
            walk("Start")
            p.kill()
            p.wait()
            p = self.bridge("SLEEP_EVERY_S=0.3")
            self.assertEqual(state(), (False, 0, 0, "Walk mode ended unexpectedly"))
            until("suspend", lambda: logind.sleeps == [0], 2)
            p.kill()
            p.wait()
            self.bridge()
            self.assertEqual(state(), (False, 0, 0, ""), "reported once")
            self.assertIn("\nRestart=on-abnormal\n", (APP / "river-walk-bridge.service").read_text())

        def test_forgotten_walk(self):
            self.bridge("IDLE_STOP_S=0.6")
            walk("Start")
            until("stop", lambda: not state()[0], 3)
            self.assertIn("without steps", state()[3])
            self.assertEqual(logind.held(), 0)

        def test_no_blocker_no_sensor(self):
            self.bridge()
            logind.refuse = True
            with self.assertRaisesRegex(GLib.Error, "kept awake"):
                walk("Start")
            logind.refuse = False
            self.assertFalse(state()[0])
            name = iio / "iio:device7/name"
            name.write_text("other\n")
            self.addCleanup(name.write_text, "lsm6dsm_accel\n")
            with self.assertRaisesRegex(GLib.Error, "not found"):
                walk("Start")
            self.assertEqual(logind.held(), 0)

        def test_second_bridge_gives_up(self):
            self.bridge()
            p = subprocess.run([sys.executable, "-c", LAUNCH, str(APP), str(iio)], capture_output=True, timeout=5)
            self.assertEqual(p.returncode, 1)
            Client()        # the first one still answers

        @unittest.skipUnless(RECORDER.exists(), "SKIPPED: no PC build of Pace Beads' recorder")
        def test_real_recorder(self):
            self.bridge()
            env = dict(os.environ, XDG_DATA_HOME=str(folder / "data"), PACE_SENSOR_BUS="session",
                       PACE_SENSOR_SOCKET=os.environ["XDG_RUNTIME_DIR"] + "/river-walk/sensord.sock")
            r = subprocess.Popen([RECORDER], env=env, stderr=subprocess.DEVNULL)
            self.addCleanup(lambda: (r.kill(), r.wait()))

            def recorded():
                try:
                    return Gio.bus_get_sync(Gio.BusType.SESSION).call_sync(
                        "io.github.x_vlad_x.PaceBeads.Recorder", "/io/github/x_vlad_x/PaceBeads/Recorder",
                        "io.github.x_vlad_x.PaceBeads.Recorder", "GetState", None, None, 0, 5000, None).unpack()
                except GLib.Error:
                    return 0, "", False
            until("connection", lambda: recorded()[2])
            sensor.walking = True
            walk("Start")
            until("steps", lambda: recorded()[0] >= 9, 12)
            walk("Stop")
            until("same count", lambda: recorded()[0] == state()[1], 4)
            print(f"Pace Beads' recorder has the same {recorded()[0]} steps")

    result = unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromTestCase(TestBridge))
    sys.exit(not result.wasSuccessful())


class Bridge(unittest.TestCase):
    def test_on_a_private_bus(self):
        try:
            import gi  # noqa: F401
        except ImportError:
            self.skipTest("SKIPPED: needs PyGObject")
        if not shutil.which("dbus-run-session"):
            self.skipTest("SKIPPED: needs dbus-run-session")
        with tempfile.TemporaryDirectory() as t:
            run = Path(t, "run")
            run.mkdir(mode=0o700)
            env = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "WAYLAND_DISPLAY", "PULSE_SERVER")}
            env |= {"XDG_RUNTIME_DIR": str(run), "WALK_TEST": t}
            # the private bus also plays the system bus, so the made-up logind is the one that is asked
            p = subprocess.run(["dbus-run-session", "--", "sh", "-c",
                                'DBUS_SYSTEM_BUS_ADDRESS="$DBUS_SESSION_BUS_ADDRESS" exec "$@"', "sh",
                                sys.executable, __file__, "--bus"], env=env, timeout=120)
            self.assertEqual(p.returncode, 0)


if __name__ == "__main__":
    if sys.argv[1:] == ["--bus"]:
        bus_part()
    else:
        unittest.main()
