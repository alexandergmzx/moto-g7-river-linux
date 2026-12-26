#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Do the other tests notice? One protection at a time is taken out of a copy of the phone's files; the named test must then fail,
and where time plays a part (test_units.py, test_kit.py) with the words that belong to this protection: a test that fails on a busy PC does not count."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from rig import KIT

HERE = Path(__file__).resolve().parent
BROKEN = [      # file, text, instead, test, words of its failure (one of them)
    ("river-charge.conf", "BindsTo=river-charge-guard.service\n", "Wants=river-charge-guard.service\n", "test_units.Units.test_whole_trial_and_remove", 'TRIAL FAILED: charging still on 8 s after the guard was killed'),
    ("river-charge-guard.service", "ConditionPathExists=!/var/lib/river-charging/off\n", "", "test_units.Units.test_off_holds_over_a_restart", "('inactive', 'active', 1) != ('inactive', 'inactive', 1)"),
    ("river-charge.conf", "After=river-charge-driver.service river-charge-guard.service\n", "", "test_units.Units.test_shutdown_order_and_the_next_start", 'self.assertLess(text.index("charging off verified")'),
    ("river-charge-driver.service", "ExecStopPost=/usr/local/sbin/river-charge-driver unload\n", "", "test_units.Units.test_shutdown_order_and_the_next_start", 'ValueError: substring not found'),
    ("river-charge-guard.service", "WatchdogSec=30\n", "", "test_units.Units.test_hangs", 'self.r.chip.regs[0x1042] == 0, 7)'),
    ("river-charge-driver", '[ ! -e "$CTRL/fault" ] || stays_out', '[ 1 = 1 ] || stays_out', "test_units.Units.test_driver_refuses_once", 'AssertionError: 4 != 1'),
    ("river-charge-driver", '[ ! -e "$OWN/off" ] || stays_out', '[ 1 = 1 ] || stays_out', "test_driver.Driver.test_reasons_not_to_load"),
    ("river-charge-driver", '[ ! -e "$CTRL/session" ] || stays_out', '[ 1 = 1 ] || stays_out', "test_units.Units.test_start_after_a_crash_while_charging", "(1, 'active') != (0, 'active')"),
    ("river-charge-driver", 'timeout 30 rmmod qcom_smbx\n\t\toff_within 5', 'off_within 5', "test_driver.Driver.test_way_out"),
    ("river-charge-driver", "\tif ! is_off; then\n\t\tif out", "\tif false; then\n\t\tif out", "test_driver.Driver.test_charge_enable_on_at_the_start"),
    ("river-charge-guard", 'self.twice("board", hot[worst] > BOARD_MAX)', "False", "test_units.Units.test_warm_board_pauses", 'self.assertTrue(self.r.wait(lambda: self.r.chip.regs[0x1042] == 0))'),
    ("river-charge-guard", "        on_disk = fault(why)\n        zero()\n", "        on_disk = False\n        zero()\n", "test_units.Units.test_guard_finds_a_fault", "/var/lib/river-charge/fault'"),
    ("river-charging", '"$BIN/river-charge" stop || ok=1\n\ttimeout 200 "$SYSTEMCTL" stop $CHAIN || ok=1', "true", "test_units.Units.test_off_holds_over_a_restart", "('active', 'active', 1) != ('inactive', 'inactive', 1)", "not off after the 0"),
    ("river-charging", "timeout 120 \"$SYSTEMCTL\" stop $TRIAL ", "true ", "test_units.Units.test_off_during_a_trial", 'THE TRIAL STILL RUNS'),
    ("river-charging", 'others_off() { [ -e "$CTRL/stopped" ] || others_file; }', "others_off() { false; }", "test_units.Units.test_a_trial_that_cannot_be_ended_switches_nothing_on", 'self.assertEqual(p.wait(timeout=60), 1)'),
    ("river-charge-guard", "self.count.s >= CHARGE_S or ", "", "test_guard.Rules.test_time_limit"),
    ("river-charge-guard", " or self.count.mah >= CHARGE_MAH", "", "test_guard.Rules.test_mah_limit"),
    ("river-charge-guard", "        if risen:\n", "        if False:\n", "test_guard.Rules.test_warmer_than_at_the_start"),
    ("river-charge-guard", "not BATTERY_MIN <= temp <= BATTERY_MAX", "temp > BATTERY_MAX", "test_guard.Rules.test_cold"),
    ("river-charge-guard", "not BATTERY_MIN <= temp <= BATTERY_MAX", "temp < BATTERY_MIN", "test_guard.Rules.test_warm"),
    ("river-charge-guard", "bool(OWN_STOP.fullmatch(last_end))", "True", "test_guard.Rules.test_nothing_but_the_own_stop_begins_a_new_count"),
    ("river-charge-guard", " and at > self.seen_on + 0.5", "", "test_guard.Rules.test_nothing_but_the_own_stop_begins_a_new_count"),
    ("river-charge-guard", "                    self.count.new()\n", "", "test_guard.Rules.test_a_series_of_full_charges_is_no_fault"),
    ("river-charge-guard", "            self.s += LOST_S\n", "", "test_guard.Rules.test_killed_in_the_middle"),
    ("river-charge-guard", "                s = min(s, LOST_S)\n", "                pass\n", "test_guard.Rules.test_a_night_asleep_is_not_a_charge"),
    ("river-charge-guard", " if known else MAX_UA", "", "test_guard.Rules.test_real_time_not_looks"),
    ("river-charge-guard", "            self.count.blind = True\n", "", "test_guard.Rules.test_unreadable_stretch_counts_in_full"),
    ("river-charge-guard", "now() - self.written >= WRITE_S", "True", "test_guard.Rules.test_at_most_one_write_a_minute"),
    ("river-charge-guard", "            self.s, self.mah, self.temp = CHARGE_S, CHARGE_MAH, BATTERY_MIN\n", "            self.new()\n", "test_guard.Rules.test_spoilt_count_is_a_full_one"),
    ("river-charge-guard", " and BATTERY_MIN - 50 <= self.temp <= BATTERY_MAX + 50", "", "test_guard.Rules.test_spoilt_count_is_a_full_one"),
    ("river-charge-guard", "time.clock_gettime(time.CLOCK_BOOTTIME)", "time.clock_gettime(time.CLOCK_MONOTONIC)", "test_guard.Rules.test_the_clock_goes_on_while_the_phone_sleeps"),
    ("river-charge-guard", 'if self.count.ended and not (KEEP / "fault").exists()', "if self.count.ended", "test_guard.Rules.test_after_a_limit_only_a_cleared_fault_begins_anew"),
    ("river-charge-guard", 'if what == "limit" and on_disk', 'if what == "limit"', "test_guard.Rules.test_limit_whose_fault_did_not_reach_the_disk"),
    ("river-charge-guard", 'if what == "limit" and on_disk', "if on_disk", "test_guard.Rules.test_another_fault_cleared_does_not_begin_anew"),
    ("river-charge-guard", "            os.replace(new, COUNT)\n", "", "test_units.Units.test_count_with_the_real_controller", '(self.tally() or {"s": 0})["s"]) >= 2'),
    ("river-charging", '[ "$1" = test ] || "$BIN/river-charge" stop', '"$BIN/river-charge" stop', "test_units.Units.test_test_off", "(0, 'test\\n', True) != (0, 'test\\n', False)"),
    ("river-charging", 'if [ "$1" = off ] || ! others_file; then', "if true; then", "test_units.Units.test_test_off", "'test\\n' != 'off\\n'"),
    ("river-charge-check.service", "ExecStart=/usr/local/sbin/river-charge-driver check\n", "ExecStart=/usr/bin/true\n", "test_units.Units.test_way_back_on_riverx12", "([], 1) != (['off by module'], 0)"),
    ("river-charge-driver", '"$X12") off_ko=', '"none") off_ko=', "test_driver.Driver.test_check_on_other_kernels"),
    ("river-charge-driver", "until parts; do", "until true; do", "test_driver.Driver.test_late_parts"),
    ("river-charge-driver", '[ "${SERVICE_RESULT:-}" = timeout ]', "true", "test_units.Units.test_stop_while_loading_is_no_fault", "'loading the driver was cut short; charging off, driver out' not found"),
    ("river-charge-driver", "KO_SUM=$KO_X15_SUM ", "", "test_driver.Driver.test_the_way_back_riverX15"),
    ("river-charge-driver", "OFF_FILE=river_pmi632_off-x15.ko; fi", "OFF_FILE=river_pmi632_off.ko; fi", "test_driver.Driver.test_the_way_back_riverX15"),
    ("river-charge.conf", "ConditionKernelVersion=|7.1.3-riverX15-gdfd7223a42f1\n", "", "test_units.Units.test_the_same_units_charge_on_riverX15", "river-charge.service: active' not found", "river-charge.service: active"),
    ("river-charging", 'rm -f "${BIN%/*}/trial.sh"; ', "", "test_units.Units.test_whole_trial_and_remove", "AssertionError: Lists differ", "True is not false"),
    ("river-charging", "[ $ok -eq 0 ] ||", "true ||", "test_units.Units.test_off_when_the_driver_does_not_listen", 'AssertionError: 0 != 1'),
]

BROKEN_PC = [   # the same for charging.sh, with test_kit.py in its closed namespace
    ("sha256sum -c -s SUMS", "sha256sum -c --quiet SUMS", "Kit.test_the_way_through", "copying failed"),
    ('|| again "NOT RUN:', '|| end 1 "NOT RUN:', "Kit.test_on_again_by_themselves", "'NOT PASSED, charging is off: NOT RUN: no charge started' not found"),
    ('|| again "nothing is wrong', '|| end 1 "nothing is wrong', "Kit.test_restart_fails", "([], 1) != (['test-off'], 0)"),
    ("grep -qx test /var/lib/river-charging/off && ", "", "Kit.test_restart_fails", 'test ! -e /var/lib/river-charge/stopped'),
    ('again() { word=test-off; ', "again() { ", "Kit.test_on_again_by_themselves", "(['off'], 'off', 0) != (['test-off'], 'test', 0)"),
    ("if [[ $word != off ]] && ! grep", "if false && ! grep", "Kit.test_off_after_not_run", "(['test-off'], 'test') != (['test-off', 'off'], 'off')"),
    ('bad "the phone did not come back', 'end 4 "the phone did not come back', "Kit.test_the_phone_comes_back_late", 'AssertionError: 4 != 1'),
    ('log "the switch gave no answer: once more"; sleep 5; continue;', "true;", "Kit.test_off_needs_the_switchs_answer", 'AssertionError: 0 != 2'),
    ('''trap 'bad "$cmd was interrupted on the PC"' INT TERM HUP PIPE''', "true", "Kit.test_interrupted_on_the_pc", 'AssertionError: -15 != 1'),
]

PART, PARTS = (int(n) for n in os.environ.get("X15C_PART", "0/1").split("/"))      # to run it in pieces side by side


class Broken(unittest.TestCase):
    def test_each(self):
        for name, old, new, test, *words in BROKEN[PART::PARTS]:
            with self.subTest(file=name, without=old[:60]):
                t = Path(tempfile.mkdtemp(prefix="x15c-broken-"))
                self.addCleanup(shutil.rmtree, t, ignore_errors=True)
                shutil.copytree(KIT / "phone", t / "phone")
                text = (t / "phone" / name).read_text()
                self.assertEqual(text.count(old), 1)
                (t / "phone" / name).write_text(text.replace(old, new))
                p = subprocess.run([sys.executable, "-B", "-m", "unittest", test], cwd=HERE, env={**os.environ, "X15C_PHONE": str(t / "phone")},
                                   capture_output=True, text=True, timeout=300)
                self.assertNotEqual(p.returncode, 0, f"{test} did not notice")
                self.assertIn("FAILED (", p.stderr, p.stderr[-800:])
                self.assertTrue(words or "test_units" not in test)
                self.assertTrue(not words or any(w in p.stderr for w in words), f"{test} failed for another reason: {p.stderr[-3000:]}")

    def test_each_on_the_pc(self):
        for old, new, test, words in BROKEN_PC[PART::PARTS]:
            with self.subTest(without=old):
                self.assertEqual((KIT / "charging.sh").read_text().count(old), 1)
                p = subprocess.run([sys.executable, "-B", "test_kit.py", test], cwd=HERE, env={**os.environ, "X15C_BREAK": json.dumps([old, new])},
                                   capture_output=True, text=True, timeout=300)
                self.assertNotEqual(p.returncode, 0, f"{test} did not notice")
                self.assertIn("FAILED (failures=", p.stderr, p.stderr[-800:])
                self.assertIn(words, p.stderr, f"{test} failed for another reason")


if __name__ == "__main__":
    unittest.main()
