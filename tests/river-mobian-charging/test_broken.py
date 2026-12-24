#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Do the other tests notice? One protection at a time is taken out of a copy; the named test must then fail, with the words that belong to it."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
KIT = REPO / "build/mobian-charging"
BROKEN = [      # text in mobian-charging.sh, instead, test, words of its failure
    ('[[ ! -e $n/stop ]] ||', "true ||", "test_gates", "timed out"),
    ('mopts=(-o "UserKnownHostsFile=$M/known_hosts" "${opts[@]}")', 'mopts=("${opts[@]}")', "test_the_way_through", "another charging run is working"),
    ("/run/river-own /var/lib/river-charge/fault; do", "/run/river-own; do", "test_start_refuses", "timed out"),
    ("low=3850000 high=4040000", "true", "test_start_refuses", "timed out"),
    ('failed "the Mobian image did not load"', 'end 1 "the Mobian image did not load"', "test_start_fails_and_the_phone_comes_home", "Nura is back' not found"),
    ("stuck >= 3 && sent < 3", "stuck >= 3 && sent < 0", "test_stops_in_fastboot_on_the_way_home", "NURA IS NOT BACK"),
    ("	beside\n	ready 3850000", "	ready 3850000", "test_nobody_watches", "watches"),
    ("		grep -v \\\"[.]bin\\$\\\" /tmp/river-modules.sha256 | sha256sum -c --status\n", "", "test_prepare_fails", "0 != 1"),
    ('(( $(value "$d/before.txt" current_now) < -30000 )) || break', "break", "test_try_refuses", "0 != 3"),
    ("ready 3850000 4040000", "ready", "test_try_refuses", "at rest"),
    ('elif [[ $(who) == nura ]]; then bad "the phone has gone back to Nura by itself"; fi', "fi", "test_try_fails", "gone back to Nura"),
    ('nura) echo "$cmd" > "$out/off-next"; ', "nura) ", "test_restart_fails_on_nura", "(True, False, False) != (True, True, False)"),
    ('grep -q \'^charger at the start: 1042: 00 \' "$1" && return', "return", "test_restart_fails_on_nura", "Nura did not find charge enable off"),
    ('|| again "NOT RUN:', '|| end 1 "NOT RUN:', "test_no_charge_no_restart", "charging is off: NOT RUN"),
    ('[[ $why != "not in this order"* ]] || bad', "true || bad", "test_second_half_fails", "('test', 0, False, False, [20]) != ('off', 0"),
    ("test ! -d /sys/module/qcom_smbx && grep -q orderly /var/lib/river-charge/fault'\" || bad", "true'\" || bad", "test_second_half_fails", "there should be a fault and no driver"),
    ("	# One more way out than on Nura: the restart ends in another system, whose first step is to switch charging off\n	LIM=20 SU mobian \"systemctl reboot\"", "	true", "test_off_not_verified", "timed out"),
    ('''ends_off() { trap 'bad "$cmd was interrupted on the PC"' INT TERM HUP PIPE; }''', "ends_off() { true; }", "test_interrupted_on_the_pc", "was interrupted on the PC"),
    ("df -m --output", "df -Pm --output", "test_the_way_through", "FINAL prepare: REFUSED: the root is not the card"),
    ("grep -qx 1 /proc/sys/kernel/panic_on_oops", "grep -q . /proc/sys/kernel/panic_on_oops", "test_try_refuses", "0 != 3"),
    ('[[ $1 != crash ]] || yes_to "Forced crash" ||', "true ||", "test_gates", "FINAL crash: REFUSED: Mobian does not answer"),
    ("[[ $(who) == mobian ]] || end 3", "true || end 3", "test_home_without_mobian", "0 != 3"),
    ("exec 8>&- 9>&-", "true", "test_the_way_through", "another charging run is working"),
]
PART, PARTS = (int(n) for n in os.environ.get("MOBC_PART", "0/1").split("/"))      # to run it in pieces side by side


class Broken(unittest.TestCase):
    def test_kit(self):
        for old, new, test, words in BROKEN[PART::PARTS]:
            with self.subTest(without=old[:60]):
                try:
                    p = subprocess.run([sys.executable, "-B", HERE / "test_kit.py", f"Kit.{test}"], env={**os.environ, "MOBC_BREAK": json.dumps([old, new])}, capture_output=True, text=True, timeout=50)
                    code, said = p.returncode, p.stderr
                except subprocess.TimeoutExpired:
                    code, said = 1, "timed out"
                self.assertNotEqual(code, 0, "nobody noticed")
                self.assertIn(words, said)

    @unittest.skipIf(PART, "once is enough")
    def test_image(self):
        """image.sh check on images with one thing changed. Reads artifacts/, writes in a temporary folder."""
        good = (KIT / "out/river-mobian-X15.img").read_bytes()
        for old, new, words in ((b",qcom_smbx", b",qcom_smbz", "command line"), (b"oops=panic", b"oops=xanic", "command line"), (good[2048 + 5000:2048 + 5032], bytes(32), "kernel or device tree"),
                                (good[-60000:-59968], bytes(32), "")):
            t = Path(tempfile.mkdtemp(prefix="mobc-image-"))
            self.addCleanup(shutil.rmtree, t, ignore_errors=True)
            self.assertEqual(good.count(old), 1)
            (t / "x.img").write_bytes(good.replace(old, new))
            p = subprocess.run(["bash", KIT / "image.sh", "check"], env={**os.environ, "IMG": str(t / "x.img"), "TMPDIR": str(t)}, capture_output=True, text=True)
            self.assertNotEqual(p.returncode, 0)
            self.assertIn("STOP: " + words, p.stdout, p.stderr)


if __name__ == "__main__":
    unittest.main()
