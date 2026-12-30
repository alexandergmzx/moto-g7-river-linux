#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The recorder of the USB port, with a folder as the phone. PC only; "dd" and the systemd programs are stand-ins."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os
import re
import subprocess
import tempfile
import time
import unittest

SCRIPT = Path(os.environ.get("PORTLOG", Path(__file__).resolve().parents[2] / "build/riverX18-sleeppc/portlog.sh"))
if not SCRIPT.exists():
    print("skipped: no build/riverX18-sleeppc")
    raise SystemExit(0)
SHELLS = (["dash"], ["busybox", "sh"])
REGS = {0x1307: 0x11, 0x1308: 0x01, 0x1310: 0x10, 0x1006: 0x05, 0x1042: 0x00}
HEAD = "# boot_s udc suspended 1307 1308 1310 1006 1042 uV uA plugs"


class Phone:
    def __init__(self, folder):
        self.root = Path(folder)
        self.bin, self.calls = self.root / "bin", self.root / "calls"
        self.bin.mkdir()
        self.calls.touch()
        self.put("proc/uptime", "500.12 900.00\n")
        self.put("sys/class/udc/7000000.usb/state", "configured\n")
        self.put("sys/class/udc/7000000.usb/device/gadget.0/suspended", "1\n")
        self.put("sys/class/power_supply/qcom-qg/voltage_now", "3912000\n")
        self.put("sys/class/power_supply/qcom-qg/current_now", "-151000\n")
        # copied from the phone, numbers changed
        self.put("proc/interrupts", "           CPU0       CPU1\n109:  7  0 pmic_arb 34799638 Edge      usb-other\n"
                                    "110:         40          2 pmic_arb 34832406 Edge      usb-plugin\n")
        # like the register file: 9 bytes a line, only what is asked for exists
        self.map = self.put("sys/kernel/debug/regmap/0-02/registers", "")
        with self.map.open("r+b") as f:
            for reg, value in REGS.items():
                f.seek(reg * 9)
                f.write(f"{reg:04x}: {value:02x}\n".encode())
        self.tool("dd", f'echo "dd $*" >> {self.calls}; exec /usr/bin/dd "$@"')
        for name in ("systemd-run", "systemd-inhibit", "systemctl"):
            self.tool(name, f'echo "{name} $*" >> {self.calls}')

    def put(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def tool(self, name, body):
        (self.bin / name).write_text(f"#!/bin/sh\n{body}\n")
        (self.bin / name).chmod(0o755)

    def run(self, shell, *args, last=1, **env):
        env = {**os.environ, "PATH": f"{self.bin}:{os.environ['PATH']}", "RIVER_ROOT": str(self.root),
               "EVERY_S": "1", "LAST_S": str(last), **env}
        # BusyBox prefers its own programs to PATH: functions win over both
        text = SCRIPT.read_text()
        assert text.count("set -u\n") == 1
        mocks = 'timeout() { shift; "$@"; }\n' + "".join(f'{n}() {{ "{self.bin}/{n}" "$@"; }}\n' for n in ("dd", "sleep") if (self.bin / n).exists())
        copy = self.root / "portlog.sh"
        copy.write_text(text.replace("set -u\n", "set -u\n" + mocks))
        return subprocess.run([*shell, str(copy), *args], env=env, capture_output=True, text=True, timeout=30)

    def lines(self):
        return (self.root / "var/lib/river-portlog.txt").read_text().splitlines()


class PortlogTests(unittest.TestCase):
    def each(self):
        for shell in SHELLS:
            with tempfile.TemporaryDirectory() as folder:
                yield shell, Phone(folder)

    def test_line_and_only_those_registers(self):
        for shell, phone in self.each():
            before = phone.map.read_bytes()
            p = phone.run(shell, "record", last=2)
            self.assertEqual((p.returncode, p.stderr), (0, ""))
            line = "500 configured 1 11 01 10 05 00 3912000 -151000 42"
            self.assertEqual(phone.lines(), [HEAD, line, line, "# end after 2 lines"])
            asked = re.findall(r"^dd if=\S+/registers bs=9 skip=(\d+) count=1$", phone.calls.read_text(), re.M)
            self.assertEqual(len(asked), len(phone.calls.read_text().splitlines()))
            self.assertEqual({int(n) for n in asked}, set(REGS))
            self.assertEqual(phone.map.read_bytes(), before)

    def test_a_second_run_keeps_the_first(self):
        for shell, phone in self.each():
            phone.run(shell, "record")
            phone.run(shell, "record")
            self.assertEqual([n for n, l in enumerate(phone.lines()) if l == HEAD], [0, 3])

    def test_unreadable_values_are_dashes(self):
        for shell, phone in self.each():
            phone.map.write_bytes(b"junk")
            (phone.root / "sys/class/udc/7000000.usb/device/gadget.0/suspended").unlink()
            (phone.root / "sys/class/udc/7000000.usb/state").write_text("not attached\n")
            (phone.root / "sys/class/power_supply/qcom-qg/voltage_now").unlink()
            (phone.root / "proc/interrupts").unlink()
            phone.run(shell, "record")
            self.assertEqual(phone.lines()[1], "500 not_attached - - - - - - - -151000 -")

    def test_wrong_register_line_is_a_dash(self):
        for shell, phone in self.each():
            with phone.map.open("r+b") as f:
                f.seek(0x1310 * 9)
                f.write(b"1311: 10\n")
            phone.run(shell, "record")
            self.assertEqual(phone.lines()[1].split()[5], "-")

    def test_ends_by_the_clock(self):
        # the clock jumps, as after a sleep that happened all the same
        for shell, phone in self.each():
            phone.tool("sleep", f"echo '1500.00 1.00' > {phone.root}/proc/uptime")
            phone.run(shell, "record", last=900)
            self.assertEqual(phone.lines()[-1], "# end after 1 lines")

    def test_ends_by_the_rounds_and_never_after_15_minutes(self):
        for shell, phone in self.each():
            phone.tool("sleep", "exit 0")
            phone.tool("dd", "exit 0")
            for last in ("896", "99999", "junk"):
                phone.run(shell, "record", last=last, EVERY_S="100")
                self.assertEqual(phone.lines()[-1], "# end after 9 lines")

    def test_every_two_seconds(self):
        self.assertIn("EVERY_S=${EVERY_S:-2}\nLAST_S=${LAST_S:-895}\n", SCRIPT.read_text())
        with tempfile.TemporaryDirectory() as folder:
            phone = Phone(folder)
            phone.tool("dd", "sleep 0.15")      # slow reads do not stretch the round
            start = time.monotonic()
            phone.run(["dash"], "record", last=3)
            self.assertLess(time.monotonic() - start, 3.6)

    def test_start_has_a_limit_and_a_blocker_that_ends_with_it(self):
        for shell, phone in self.each():
            self.assertEqual(phone.run(shell, "start").returncode, 0)
            call = phone.calls.read_text()
            self.assertRegex(call, r"^systemd-run --collect --unit=river-portlog -p RuntimeMaxSec=900 -p TimeoutStopSec=5 "
                                   r"systemd-inhibit --what=sleep --mode=block .* sh \S+/portlog\S* record\n$")

    def test_no_adc_and_no_write(self):
        code = "\n".join(l for l in SCRIPT.read_text().splitlines() if not l.lstrip().startswith("#"))
        for word in ("iio", "adc", "usb_type", "modprobe", "insmod", "qcom_smbx"):
            self.assertNotIn(word, code.lower())
        self.assertEqual(set(re.findall(r'>>? *"?([^\s"&;)]+)', code)), {"$OUT", "/dev/null"})
        self.assertNotIn("of=", code)

    def test_usage(self):
        for shell, phone in self.each():
            self.assertEqual(phone.run(shell).returncode, 2)
            self.assertFalse((phone.root / "var").exists())


BROKEN = [
    ("s += $i; print s", "s = $i; print s", "line_and_only_those_registers"),
    ('bs=9 skip', 'bs=18 skip', "line_and_only_those_registers"),
    ('"$1: "[0-9a-f][0-9a-f])', '*": "[0-9a-f][0-9a-f])', "wrong_register_line_is_a_dash"),
    ('[ "$LAST_S" -le 895 ] 2>/dev/null || LAST_S=895\n', "", "ends_by_the_rounds_and_never_after_15_minutes"),
    ('[ $((t - first)) -lt "$LAST_S" ] || break', "true", "ends_by_the_clock"),
    (" -p RuntimeMaxSec=900", "", "start_has_a_limit_and_a_blocker_that_ends_with_it"),
    ("--what=sleep ", "--what=idle ", "start_has_a_limit_and_a_blocker_that_ends_with_it"),
    ("$(reg 1307)", "$(reg 1307)$(reg 1311)", "line_and_only_those_registers"),
]


def one(piece):
    old, new, test = piece
    text = Path(__file__).resolve().parents[2].joinpath("build/riverX18-sleeppc/portlog.sh").read_text()
    if text.count(old) != 1:
        return f"{text.count(old)} times: {old!r}"
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / "portlog.sh"
        copy.write_text(text.replace(old, new))
        p = subprocess.run(["python3", "-B", __file__, f"PortlogTests.test_{test}"], capture_output=True, text=True,
                           timeout=60, env={**os.environ, "PORTLOG": str(copy)})
    return "" if "FAILED (" in p.stderr or "TimeoutExpired" in p.stderr else f"{test} did not notice {old!r}\n{p.stderr[-400:]}"


@unittest.skipIf("PORTLOG" in os.environ, "a broken copy")
class Broken(unittest.TestCase):
    def test_each(self):
        with ThreadPoolExecutor(7) as pool:
            self.assertEqual([r for r in pool.map(one, BROKEN) if r], [])


if __name__ == "__main__":
    unittest.main()
