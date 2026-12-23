#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The controller as a real process: signals, a kill, the systemd off script, the unit files. No phone."""
import hashlib
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest

from sim import FIXES, SCRIPT, Sim

HERE = Path(__file__).resolve().parent
OFF = FIXES / "river-charge-off.sh"
SHELLS = [s for s in (["dash"], ["busybox", "ash"]) if shutil.which(s[0])]
# main() itself, on the simulated phone, 5 s of phone time in 10 ms
RUNNER = """
import sys, time
sys.path.insert(0, sys.argv[1])
import sim
class P(sim.Sim):
    def __init__(self, root): super().__init__(root)
    def sleep(self, s): super().sleep(s); time.sleep(0.01)
sim.rc.Phone = P
sys.exit(sim.rc.main(["run"]))
"""


class Process(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp(prefix="river-charge-"))
        self.addCleanup(shutil.rmtree, self.t, ignore_errors=True)
        self.keep = self.t / "var/lib/river-charge"
        self.env = {**os.environ, "RIVER_ROOT": str(self.t)}
        self.env.pop("NOTIFY_SOCKET", None)

    def enable(self):
        with open(self.t / "sys/kernel/debug/regmap/0-02/registers", "rb") as f:
            f.seek(9 * 0x1042)
            return f.read(9).decode()

    def start(self):
        p = subprocess.Popen([sys.executable, "-B", "-c", RUNNER, str(HERE)], env=self.env,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.addCleanup(lambda: (p.poll() is None and p.kill(), p.wait(), p.stdout.close()))
        for line in p.stdout:
            if line.startswith("charging:"):
                time.sleep(0.1)
                self.assertEqual(self.enable(), "1042: 01\n")
                return p
        self.fail("it did not start to charge")

    def test_signals(self):
        for number in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
            with self.subTest(number=number):
                p = self.start()
                p.send_signal(number); p.send_signal(number)
                self.assertEqual(p.wait(10), 0)
                self.assertEqual(self.enable(), "1042: 00\n")
                self.assertFalse((self.keep / "session").exists() or (self.keep / "fault").exists())

    def test_kill_then_off_script_then_fault(self):
        for shell in SHELLS:
            with self.subTest(shell=shell):
                shutil.rmtree(self.keep, ignore_errors=True)
                p = self.start()
                p.kill(); p.wait()
                self.assertEqual(self.enable(), "1042: 01\n")   # what the off script is for
                self.assertTrue((self.keep / "session").exists())
                stop = threading.Event()

                def driver():
                    control = self.t / "sys/class/power_supply/pmi632-charger/device/river_confirm"
                    while not stop.is_set():
                        if control.read_text() == "0\n":
                            with open(self.t / "sys/kernel/debug/regmap/0-02/registers", "r+b") as f:
                                f.seek(9 * 0x1042); f.write(b"1042: 00\n")
                        time.sleep(0.01)
                thread = threading.Thread(target=driver); thread.start()
                r = subprocess.run([*shell, str(OFF)], env=self.env, capture_output=True, text=True)
                stop.set(); thread.join()
                self.assertEqual((r.returncode, r.stdout), (0, "charging off verified\n"))
                # the next start finds the marker
                p = subprocess.Popen([sys.executable, "-B", "-c", RUNNER, str(HERE)], env=self.env,
                                     stdout=subprocess.PIPE, text=True)
                time.sleep(1.5); p.terminate()
                self.assertNotIn("charging on", p.communicate(timeout=10)[0])
                self.assertIn("orderly", (self.keep / "fault").read_text())

    def test_off_script_says_when_it_cannot_tell(self):
        for shell in SHELLS:
            for state in (b"1042: 01\n", b"XXXXXXXXX", None):
                with self.subTest(shell=shell, state=state):
                    s = Sim(self.t)
                    regs = self.t / "sys/kernel/debug/regmap/0-02/registers"
                    if state is None:
                        regs.unlink()
                    else:
                        with open(regs, "r+b") as f:
                            f.seek(9 * 0x1042); f.write(state)
                    r = subprocess.run([*shell, str(OFF)], env=self.env, capture_output=True, text=True)
                    self.assertEqual(r.returncode, 1)
                    self.assertIn("PULL THE CABLE", r.stdout)
                    del s

    def test_commands(self):
        Sim(self.t)
        def run(*args):
            r = subprocess.run([sys.executable, "-B", str(SCRIPT), *args], env=self.env, capture_output=True, text=True)
            self.assertEqual(r.stderr, "")
            return r.returncode, r.stdout
        self.assertEqual(run("stop"), (0, "charging is off\n"))
        self.assertTrue((self.keep / "stopped").exists())
        self.assertEqual(run("start")[0], 0)
        self.assertFalse((self.keep / "stopped").exists())
        self.assertIn("not running", run("status")[1])
        self.assertIn("none blocks", run("faults")[1])
        (self.keep / "fault").write_text("made up\n")
        self.assertIn("blocks charging: made up", run("faults")[1])
        self.assertEqual(run("faults", "clear")[0], 0)
        self.assertFalse((self.keep / "fault").exists())
        self.assertEqual(run("sleep")[0], 0)
        self.assertTrue((self.t / "run/river-charge/sleeping").exists())
        self.assertEqual(run("wake")[0], 0)
        self.assertFalse((self.t / "run/river-charge/sleeping").exists())
        self.assertEqual(run("nonsense")[0], 2)


class Text(unittest.TestCase):
    def test_forbidden(self):
        """No USB input ADC, no other control, no module loading, no percentage."""
        for f in (x for x in FIXES.iterdir() if x.is_file()):
            if f.is_file():
                text = f.read_text()
                for word in ("in_voltage", "usbin", "insmod", "modprobe", '"capacity"', "input_current", "0x1651", "0x4809"):
                    self.assertNotIn(word, text, f.name)

    def test_checksums_in_the_design(self):
        text = (HERE.parents[1] / "docs/research/river-charge-controller-design.md").read_text()
        for f in (x for x in FIXES.iterdir() if x.is_file()):
            self.assertIn(f"| `{f.name}` | `{hashlib.sha256(f.read_bytes()).hexdigest()}` |", text)

    def test_unit_is_faster_than_the_driver(self):
        unit = (FIXES / "river-charge.service").read_text()
        self.assertIn("ExecStopPost=/usr/local/sbin/river-charge-off", unit)
        self.assertIn("WatchdogSec=12\n", unit)     # + the off script: less than the driver's 20 s


if __name__ == "__main__":
    unittest.main()
