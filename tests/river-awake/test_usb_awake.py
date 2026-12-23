#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""river-usb-awake.sh on the PC: a made-up register file and screen state; no phone."""
import os
import shutil
import signal
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "devices/river/fixes/awake/river-usb-awake.sh"
SHELLS = [s for s in (["dash"], ["busybox", "ash"]) if shutil.which(s[0])]


class UsbAwake(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.t)
        for d in ("sys/kernel/debug/regmap/0-02", "sys/class/drm/card0-DSI-1", "bin",
                  "sys/class/power_supply/qcom-qg", "proc/asound/card0/pcm0p/sub0"):
            (self.t / d).mkdir(parents=True)
        self.calls = self.t / "calls"
        self.calls.touch()
        # the stand-in blocker notes when it starts and when it is ended
        (self.t / "bin/systemd-inhibit").write_text(
            f'#!/bin/sh\necho "hold $*" >> {self.calls}\ntrap "echo gone >> {self.calls}; exit" TERM\n'
            "while :; do sleep 0.02; done\n")
        (self.t / "bin/systemctl").write_text(f'#!/bin/sh\necho "systemctl $*" >> {self.calls}\n[ ! -e {self.t}/refuse ]\n')
        for f in (self.t / "bin").iterdir():
            f.chmod(0o755)
        self.screen("disabled"); self.battery(3950000); self.sound("closed")

    def reg(self, text):        # the 9-byte line of register 0x1310, at its real offset
        f = self.t / "sys/kernel/debug/regmap/0-02/registers"
        f.write_bytes(b"\0" * (9 * 0x1310) + text.encode())

    def screen(self, state):
        (self.t / "sys/class/drm/card0-DSI-1/enabled").write_text(state + "\n")

    def battery(self, uv):
        (self.t / "sys/class/power_supply/qcom-qg/voltage_now").write_text(f"{uv}\n")

    def sound(self, text):
        (self.t / "proc/asound/card0/pcm0p/sub0/status").write_text(text + "\n")

    def start(self, shell):
        env = {**os.environ, "PATH": f"{self.t / 'bin'}:{os.environ['PATH']}", "RIVER_ROOT": str(self.t),
               "EVERY_S": "0.05", "OFF_ROUNDS": "12"}
        p = subprocess.Popen([*shell, str(SCRIPT)], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        self.addCleanup(lambda: (p.poll() is None and p.kill(), p.wait(), p.stderr.close()))
        return p

    def until(self, word, count=1, limit=5):
        end = time.time() + limit
        while time.time() < end:
            if self.calls.read_text().count(word) >= count:
                return True
            time.sleep(0.02)
        return False

    def count(self, word):
        return self.calls.read_text().count(word)

    def test_all(self):
        for shell in SHELLS:
            with self.subTest(shell=shell):
                self.calls.write_text("")
                self.screen("disabled"); self.reg("1310: 10\n")
                p = self.start(shell)
                self.assertTrue(self.until("hold --what=sleep --mode=block"))
                time.sleep(1.2)     # more than 12 rounds: one blocker, no suspend while USB is in
                self.assertEqual((self.count("hold"), self.count("suspend")), (1, 0))
                # cable out with the screen on: the blocker goes, no suspend however long
                self.screen("enabled"); self.reg("1310: 00\n")
                self.assertTrue(self.until("gone"))
                time.sleep(1.2)
                self.assertEqual(self.count("suspend"), 0)
                # sound with the screen off: still no suspend
                self.sound("state: RUNNING"); self.screen("disabled"); time.sleep(1.2)
                self.assertEqual(self.count("suspend"), 0)
                self.screen("enabled"); time.sleep(0.2); self.sound("closed")
                # screen off: not at once, then a suspend; the count starts again after it
                self.screen("disabled"); time.sleep(0.25)
                self.assertEqual(self.count("suspend"), 0)
                self.assertTrue(self.until("systemctl suspend", 2))
                # a register that cannot be read counts as no USB
                for n, bad in enumerate(("1310: XX\n", "1311: 10\n", ""), start=2):
                    self.reg("1310: 1c\n")
                    self.assertTrue(self.until("hold", n))
                    before = self.count("suspend")
                    self.reg(bad)
                    self.assertTrue(self.until("gone", n), bad)
                    self.assertTrue(self.until("suspend", before + 1), bad)
                # a low or unreadable battery lets go although the cable is in
                for n, (uv, why) in enumerate(((3699999, "low"), ("", "unreadable")), start=5):
                    self.reg("1310: 10\n"); self.battery(3700000)
                    self.assertTrue(self.until("hold", n))
                    self.battery(uv)
                    self.assertTrue(self.until("gone", n), why)
                self.battery(3950000)
                self.assertTrue(self.until("hold", 7))
                # a refused suspend is tried again every round
                (self.t / "refuse").touch(); self.reg("1310: 00\n")
                self.assertTrue(self.until("gone", 7))
                before = self.count("suspend")
                self.assertTrue(self.until("suspend", before + 4, 1.5))
                (self.t / "refuse").unlink()
                # stopping the unit lets the blocker go
                self.reg("1310: 10\n")
                self.assertTrue(self.until("hold", 8))
                p.send_signal(signal.SIGTERM)
                self.assertEqual(p.wait(5), 0)
                self.assertTrue(self.until("gone", 8))
                self.assertEqual(p.stderr.read(), b"")


if __name__ == "__main__":
    unittest.main()
