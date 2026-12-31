#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""esp-debug without a board: which one it takes, and what it says when it cannot."""
import os, subprocess, tempfile, unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parents[2] / "apps/esp-debug/esp-debug"


class Choice(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.sys = Path(self.dir.name)

    def plug(self, name, serial, tty, product="1001"):
        d = self.sys / name
        (d / f"{name}:1.0/tty/{tty}").mkdir(parents=True)
        for f, v in (("idVendor", "303a"), ("idProduct", product), ("serial", serial)):
            (d / f).write_text(v + "\n")

    def run_tool(self, *args):
        return subprocess.run(["sh", TOOL, *args], env={**os.environ, "ESP_SYS": str(self.sys)}, capture_output=True, text=True, timeout=20)

    def test_none(self):
        self.assertEqual(self.run_tool("list").stdout, "no board\n")
        r = self.run_tool("check")
        self.assertEqual((r.returncode, "no board found" in r.stderr), (1, True))

    def test_two_need_a_name(self):
        self.plug("1-1", "AA:01", "ttyACM0")
        self.plug("1-2", "AA:02", "ttyACM1")
        self.plug("1-3", "AA:03", "ttyACM2", product="4001")      # another Espressif device, not the debug port
        self.assertEqual(self.run_tool("list").stdout, "AA:01  /dev/ttyACM0\nAA:02  /dev/ttyACM1\n")
        for args in (["check"], ["run"], ["monitor"], ["check", "-b", "AA:0"]):
            r = self.run_tool(*args)
            self.assertEqual(r.returncode, 1, args)
            self.assertRegex(r.stderr, "more than one board|no board ends with", args)
        self.assertIn("no board ends with 09", self.run_tool("check", "-b", "09").stderr)

    def test_wrong_use(self):
        self.plug("1-1", "AA:01", "ttyACM0")
        for args in ([], ["fly"], ["run", "-z"], ["run", "a", "b"]):
            self.assertEqual(self.run_tool(*args).returncode, 2, args)
        self.assertIn("cannot read", self.run_tool("run", "/no/such.elf").stderr)
        self.assertIn("-r needs", self.run_tool("run", "-r").stderr)


if __name__ == "__main__":
    unittest.main()
