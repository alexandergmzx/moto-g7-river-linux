#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""apps/river-whatsapp/always against made-up programs, 50 times as fast: when WhatsApp is opened, closed and left alone. PC only, silent."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
import unittest

SRC = Path(os.environ.get("ALWAYS", Path(__file__).resolve().parents[2] / "apps/river-whatsapp/always"))
TOOLS = {"netstat": '[ -e $d/line ] && echo "tcp 0 0 127.0.0.1:4000 127.0.0.1:5222 ESTABLISHED 77/firefox-esr"',
         "pgrep": 'case "$*" in *forkserver) echo 78; exit ;; *Isolated*) [ -e $d/page ]; exit ;; esac; [ -e $d/open ] || exit 1; cat $d/pid 2>/dev/null || echo 77', "pkill": 'echo closed >>$d/log; rm -f $d/open', "notify-send": 'shift 6; echo "notice: $*" >>$d/log',
         "pactl": '[ -e $d/pulse ] || exit 1; [ "$1" = info ] || cat $d/recording', "nmcli": 'cat $d/net',
         "systemctl": 'echo "systemctl $*" >>$d/log; case "$*" in *is-enabled*) [ -e $d/enabled ] ;; esac'}


class T(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.d = d = Path(t.name)
        for x in ("bin", "light/panel", "gauge"): (d / x).mkdir(parents=True)
        for n, text in TOOLS.items():
            (d / "bin" / n).write_text(f"#!/bin/sh\nd={d}\n{text}\n"); (d / "bin" / n).chmod(0o755)
        shutil.copy(SRC, d / "always"); (d / "whatsapp").write_text(f"#!/bin/sh\necho opened >>{d}/log; [ -e {d}/crash ] || touch {d}/open {d}/page {d}/line\n"); (d / "whatsapp").chmod(0o755)
        self.set(net="connected", pulse="", recording="", log=""); self.light(False); self.battery(4000)

    def set(self, **files):
        for n, text in files.items(): (self.d / n).write_text(text)

    def light(self, on): (self.d / "light/panel/bl_power").write_text("0\n" if on else "4\n")

    def battery(self, mv, ma=0):
        (self.d / "gauge/voltage_now").write_text(f"{mv * 1000 + ma * 350}\n"); (self.d / "gauge/current_now").write_text(f"{ma * 1000}\n")

    def env(self):
        return {**os.environ, "PATH": f"{self.d}/bin:{os.environ['PATH']}", "ALWAYS_GAUGE": str(self.d / "gauge"), "ALWAYS_BACKLIGHT": str(self.d / "light"), "ALWAYS_SECOND": "0"}

    def run_it(self, day=86400):
        text = SRC.read_text(); self.assertEqual(len(re.findall(r"sleep \$\(\((\d+) \* S\)\)", text)), 5)
        fast = re.sub(r"sleep \$\(\((\d+) \* S\)\)", lambda m: f"sleep {int(m[1]) / 50}", text)    # 60 s become 1.2 s
        (self.d / "always").write_text(fast.replace("86400", str(day)))
        p = subprocess.Popen(["sh", str(self.d / "always"), "run"], env={**self.env(), "ALWAYS_SECOND": "1"}, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.addCleanup(lambda: (p.kill(), p.wait(), p.stdout.close())); self.p = p; return p

    def log(self): return (self.d / "log").read_text()

    def test_opens_at_the_start_even_lit_but_again_only_in_the_dark(self):
        self.light(True); self.run_it(); time.sleep(1); self.assertEqual(self.log(), "opened\n")
        time.sleep(1.5); (self.d / "open").unlink(); time.sleep(3); self.assertEqual(self.log(), "opened\n")
        self.light(False); time.sleep(1); self.assertEqual(self.log(), "opened\n" * 2)

    def test_opened_by_hand_is_left_alone(self):
        self.set(open=""); self.run_it(); time.sleep(3); self.assertEqual(self.log(), "")

    def test_waits_for_network_and_sound(self):
        for net, pulse in (("connecting", True), ("connected (site only)", True), ("disconnected", True), ("connected", False)):
            self.set(net=net); (self.d / "pulse").touch() if pulse else (self.d / "pulse").unlink()
            if not hasattr(self, "p"): self.run_it()
            time.sleep(.8); self.assertEqual(self.log(), "", net)
        (self.d / "pulse").touch(); time.sleep(.8); self.assertEqual(self.log(), "opened\n")

    def test_low_battery(self):
        self.set(open=""); self.battery(3790); self.light(True); self.run_it(); time.sleep(4); self.assertEqual(self.log(), "")       # in use
        self.set(recording="7 WhatsApp\n"); self.light(False); time.sleep(2.5); self.assertEqual(self.log(), "")                     # in a call
        self.set(recording=""); time.sleep(2.5); self.assertEqual(self.log().splitlines()[0], "closed"); self.assertIn("notice: WhatsApp closed: battery low", self.log())
        self.battery(3850); time.sleep(1); self.assertNotIn("opened", self.log())                 # not enough yet
        self.battery(3850, 250); time.sleep(1); self.assertIn("opened", self.log())               # being charged

    def test_low_battery_comes_back_at_a_higher_voltage(self):
        self.set(open=""); self.battery(3790); self.run_it(); time.sleep(3.5); self.battery(3910); time.sleep(1); self.assertIn("opened", self.log())

    def test_low_battery_but_it_charges_or_no_answer_from_the_sound(self):
        self.set(open=""); self.battery(3790, 250); self.run_it(); time.sleep(4); self.battery(3790); (self.d / "pulse").unlink(); time.sleep(4); self.assertEqual(self.log(), "")

    def test_anew_after_a_day(self):
        self.set(open=""); self.run_it(day=3); time.sleep(6); self.assertIn("closed\nopened\n", self.log()); self.assertNotIn("notice", self.log())

    def test_anew_after_an_update(self):
        shutil.copy(os.path.realpath("/bin/sh"), self.d / "fox"); q = subprocess.Popen([self.d / "fox", "-c", "read x"], stdin=subprocess.PIPE); self.addCleanup(q.stdin.close); self.addCleanup(q.wait); self.addCleanup(q.kill)
        self.set(open="", pid=str(q.pid)); self.run_it(); time.sleep(2); self.assertEqual(self.log(), "")
        (self.d / "fox").unlink(); time.sleep(3); self.assertIn("closed\nopened\n", self.log())

    def test_dead_page(self):
        self.run_it(); time.sleep(2.5); (self.d / "page").unlink(); time.sleep(.2); self.light(True); time.sleep(4); self.assertEqual(self.log(), "opened\n")      # in use
        self.light(False); time.sleep(2.5); self.assertEqual(self.log(), "opened\nclosed\nopened\n")

    def test_line_down(self):
        self.run_it(); time.sleep(2.5); (self.d / "line").unlink(); self.set(net="disconnected"); time.sleep(7); self.assertEqual(self.log(), "opened\n")      # no network: not its fault
        self.set(net="connected"); time.sleep(4); self.assertEqual(self.log(), "opened\n"); time.sleep(4); self.assertEqual(self.log(), "opened\nclosed\nopened\n")

    def test_page_and_line_never_seen(self):
        self.set(open=""); self.run_it(); time.sleep(10); self.assertEqual(self.log(), "")

    def test_one_low_reading_and_a_load(self):
        self.set(open=""); self.battery(3790); self.run_it(); time.sleep(.6); self.battery(3850, -800); time.sleep(4); self.assertEqual(self.log(), "")

    def test_does_not_open_at_a_low_battery_or_without_a_reading(self):
        self.battery(3790, 300); self.run_it(); time.sleep(1); self.battery(9000); time.sleep(1); (self.d / "gauge/voltage_now").unlink(); time.sleep(1); self.assertEqual(self.log(), "")

    def test_crashes_are_not_repeated_for_ever(self):
        self.set(crash=""); self.run_it(); time.sleep(9); self.assertEqual(self.log(), "opened\n" * 3)       # then 10 min pause: here 12 s

    def test_switch(self):
        for on in (False, True):
            (self.d / "enabled").touch() if on else None; self.set(log="")
            subprocess.run(["sh", str(self.d / "always"), "switch"], env=self.env(), check=True)
            self.assertIn(f"systemctl --user {'disable' if on else 'enable'} --now river-whatsapp.service", self.log()); self.assertIn("always on: " + ("OFF" if on else "ON"), self.log())


if __name__ == "__main__":
    unittest.main()
