#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""river-camera-retry against a made-up /sys: only a camera without a driver is asked again, at most three times."""
import os, subprocess, tempfile, unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parents[2] / "devices/river/fixes/camera/river-camera-retry"
# Stands for the kernel: answers at the ANSWER-th time it is asked
BIND = """#!/bin/sh
read -r dev; echo "$dev" >>"$LOG"
[ "$(grep -c . "$LOG")" -lt "$ANSWER" ] || ln -s x "${1%/drivers/*}/devices/$dev/driver"
"""


class Retry(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.sys, self.log = Path(d.name), Path(d.name) / "log"
        self.bind = Path(d.name) / "bind.sh"
        self.bind.write_text(BIND)
        self.bind.chmod(0o755)
        for dev, name in (("0-0010", "s5k4h7yx"), ("0-0036", "ov12a10"), ("1-002d", "s5k5e9"), ("2-0040", "cs35l41")):
            p = self.sys / "bus/i2c/devices" / dev
            p.mkdir(parents=True)
            (p / "name").write_text(name + "\n")
            (self.sys / "bus/i2c/drivers" / name).mkdir(parents=True, exist_ok=True)
            if name != "cs35l41":
                (p / "driver").symlink_to("x")
                # a link that leads somewhere, as in /sys
        for p in (self.sys / "bus/i2c/devices").iterdir():
            (p / "x").mkdir()

    def run_tool(self, answer=1):
        r = subprocess.run(["sh", TOOL], env={**os.environ, "SYS": str(self.sys), "WAIT": "0", "BIND": str(self.bind), "LOG": str(self.log), "ANSWER": str(answer)}, capture_output=True, text=True, timeout=20)
        return r.returncode, r.stdout, self.log.read_text().split() if self.log.exists() else []

    def lose(self, dev):
        (self.sys / "bus/i2c/devices" / dev / "driver").unlink()

    def test_all_there(self):
        self.assertEqual(self.run_tool(), (0, "", []))      # the amplifier without a driver is not its business

    def test_answers_later(self):
        self.lose("0-0036")
        self.assertEqual(self.run_tool(2), (0, "ov12a10: answered at try 2 after the start\n", ["0-0036"] * 2))

    def test_gives_up(self):
        self.lose("0-0036")
        self.assertEqual(self.run_tool(9), (1, "ov12a10: no answer in 3 more tries\n", ["0-0036"] * 3))

    def test_no_module(self):
        self.lose("1-002d")
        (self.sys / "bus/i2c/drivers/s5k5e9").rmdir()
        self.assertEqual(self.run_tool(), (1, "s5k5e9: no driver loaded\n", []))


if __name__ == "__main__":
    unittest.main()
