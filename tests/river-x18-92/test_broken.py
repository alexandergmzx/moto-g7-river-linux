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
    ("river-charge-guard", "self.s >= limits.s or ", "", "test_guard.Rules.test_time_limit"),
    ("river-charge-guard", " or self.mah >= limits.mah", "", "test_guard.Rules.test_mah_limit"),
    ("river-charge-guard", "        if risen:\n", "        if False:\n", "test_guard.Rules.test_warmer_than_at_the_start"),
    ("river-charge-guard", "not BATTERY_MIN <= temp <= BATTERY_MAX", "temp > BATTERY_MAX", "test_guard.Rules.test_cold"),
    ("river-charge-guard", "not BATTERY_MIN <= temp <= BATTERY_MAX", "temp < BATTERY_MIN", "test_guard.Rules.test_warm"),
    ("river-charge-guard", "bool(OWN_STOP.fullmatch(last_end))", "True", "test_guard.Rules.test_nothing_but_the_own_stop_begins_a_new_count"),
    ("river-charge-guard", " and at > self.seen_on + 0.5", "", "test_guard.Rules.test_nothing_but_the_own_stop_begins_a_new_count"),
    ("river-charge-guard", "has ended the charge by itself: {self.count}\")\n                    self.count.new()\n", "has ended the charge by itself: {self.count}\")\n", "test_guard.Rules.test_a_series_of_full_charges_is_no_fault"),
    ("river-charge-guard", "            self.s += LOST_S\n", "", "test_guard.Rules.test_killed_in_the_middle"),
    ("river-charge-guard", "                s = min(s, LOST_S)\n", "                pass\n", "test_guard.Rules.test_a_night_asleep_is_not_a_charge"),
    ("river-charge-guard", " if known else MAX_UA", "", "test_guard.Rules.test_real_time_not_looks"),
    ("river-charge-guard", "            self.count.blind = True\n", "", "test_guard.Rules.test_unreadable_stretch_counts_in_full"),
    ("river-charge-guard", "now() - self.written >= WRITE_S", "True", "test_guard.Rules.test_at_most_one_write_a_minute"),
    ("river-charge-guard", "            self.s = self.mah = self.high_s = self.high_mah = FULL\n            self.temp, self.off_at, self.setting, self.rest, self.ended = BATTERY_MIN, None, None, None, False\n", "            self.new()\n", "test_guard.Rules.test_spoilt_count_is_a_full_one"),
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
    # the 92 % setting
    ("river-charge-guard", " or self.high_s >= limits.high_s", "", "test_guard.Rules.test_92_the_last_part_has_its_own_limits"),
    ("river-charge-guard", " or self.high_mah >= limits.high_mah", "", "test_guard.Rules.test_92_the_last_part_has_its_own_limits"),
    ("river-charge-guard", "if high or self.last[3] or not known:", "if False:", "test_guard.Rules.test_92_the_last_part_has_its_own_limits"),
    ("river-charge-guard", "high and hot[worst] > BOARD_HIGH", "False", "test_guard.Rules.test_92_cooler_in_the_last_part"),
    ("river-charge-guard", "high and temp > BATTERY_HIGH", "False", "test_guard.Rules.test_92_cooler_in_the_last_part"),
    ("river-charge-guard", "uv > limits.uv", "False", "test_guard.Rules.test_92_voltage"),
    ("river-charge-guard", "uv > limits.uv", "uv > 4_370_000", "test_guard.Rules.test_faults"),
    ("river-charge-guard", "if temp * 100 - low >= FAST * 100:", "if False:", "test_guard.Rules.test_92_fast_warming"),
    ("river-charge-guard", "> JUMP * 100:", "> 1e9:", "test_guard.Rules.test_92_jump"),
    ("river-charge-guard", "        if apart:\n", "        if False:\n", "test_guard.Rules.test_92_sensors_apart"),
    ("river-charge-guard", "elif high and t - self.still[name][1] >= STUCK_S:", "elif False:", "test_guard.Rules.test_92_a_sensor_that_stands_still"),
    ("river-charge-guard", '"fault" if name in self.stood else "pause"', '"pause"', "test_guard.Rules.test_92_a_sensor_that_stands_still"),
    ("river-charge-guard", "if setting == HIGH_SETTING and not high_is_wanted():", "if False:", "test_guard.Rules.test_92_only_where_it_was_asked_for"),
    ("river-charge-guard", "if self.count.setting not in (None, setting) and not self.count.ended:", "if False:", "test_guard.Rules.test_92_another_setting_is_another_charge"),
    ("river-charge-guard", "if self.count.setting not in (None, setting) and not self.count.ended:", "if self.count.setting not in (None, setting):", "test_guard.Rules.test_92_another_setting_is_another_charge"),
    ("river-charge-guard", "t - self.last[0] <= GAP_S and ua < 0", "ua < 0", "test_guard.Rules.test_what_the_battery_gives_is_taken_off"),
    ("river-charge-guard", "rest <= self.rest - (EARLY_USED_UV if self.early else USED_UV) and", "True and", "test_guard.Rules.test_a_used_battery_begins_anew"),
    ("river-charge-guard", "(EARLY_USED_UV if self.early else USED_UV)", "USED_UV", "test_guard.Rules.test_asleep_soon_after_the_cable_is_out"),
    ("river-charge-guard", "or abs(ua) > REAL_UA", "", "test_guard.Rules.test_absurd_readings_take_nothing_off"),
    ("river-charge-guard", "if not REAL_UV[0] <= uv <= REAL_UV[1] or", "if", "test_guard.Rules.test_absurd_readings_take_nothing_off"),
    ("river-charge-guard", "if high and t - self.battery[1] >= STUCK_S and", "if False and", "test_guard.Rules.test_92_the_battery_sensor"),
    ("river-charge-guard", ">= STUCK_S and self.battery[3] - self.battery[2] >= STUCK_MOVE", ">= STUCK_S", "test_guard.Rules.test_92_the_battery_sensor"),
    ("river-charge-guard", "if self.low >= LOW_N or", "if not high or", "test_guard.Rules.test_92_a_sensor_that_stands_still"),
    ("river-charge-guard", "not -2 <= wall() - (self.off_at or 0) < COOLED_S and not self.kept()", "not self.kept()", "test_guard.Rules.test_a_used_battery_begins_anew"),
    ("river-charge-guard", "< COOLED_S and not self.kept()", "< COOLED_S", "test_guard.Rules.test_a_count_at_its_limit_stays"),
    ("river-charge-guard", "if not -REST_UA <= ua <= 0 or off", "if off", "test_guard.Rules.test_a_big_load_is_no_used_battery"),
    ("river-charging", 'nothing_against() { [ ! -e "$OWN/off" ] && [ ! -e "$CTRL/stopped" ]', "nothing_against() { true", "test_units.Units.test_the_limit_switches_nothing_on", "not switched on by this"),
    ("river-charge-guard", "            if setting not in SETS:\n", "            if setting not in SETS and False:\n", "test_guard.Rules.test_faults"),
    ("river-charge-guard", "if self.temp is None or off is not None and", "if self.temp is None or False and", "test_guard.Rules.test_a_start_after_cooling_has_its_own_temperature"),
    ("river-charge-guard", "not -2 <= wall() - off < COOLED_S", "True", "test_guard.Rules.test_a_start_after_cooling_has_its_own_temperature"),
    ("river-charge-driver", '[ "$fv" = $WANT_FV ] ||', "true ||", "test_driver.Driver.test_another_voltage_than_asked_for"),
    ("river-charge-driver", '[ "$KERNEL" = 7.1.3-riverX18 ] && [ "$(cat "$OWN/limit"', '[ "$(cat "$OWN/limit"', "test_driver.Driver.test_everything_else_is_75_percent"),
    ("river-charge-driver", "KO_SUM=$FLOAT_SUM ", "KO_SUM=$(sha256sum < $KO | cut -c1-64) ", "test_driver.Driver.test_the_other_driver_is_the_recorded_one"),
    ("river-charging", 'if [ -n "$again" ] && nothing_against; then', "if true; then", "test_units.Units.test_the_switch_between_92_and_75", "('active'"),
    ("river-charging", "[ $ok -eq 0 ] ||", "true ||", "test_units.Units.test_off_when_the_driver_does_not_listen", 'AssertionError: 0 != 1'),
]

BROKEN_CONTROLLER = [   # the same for the controller, with test_92.py
    ("if r.uv > self.set.over else 0", "if False else 0", "Charge.test_over_voltage"),
    ("sum(self.down) >= FULL_ROUNDS", "False", "Charge.test_whole_charge"),
    ("sum(self.down) >= FULL_ROUNDS", "sum(self.down) >= 1", "Charge.test_a_dip_is_not_the_end"),
    ("r.chip == 4 and r.uv", "r.uv", "Charge.test_low_current_below_the_voltage_is_not_full", "r.uv >= FULL_UV", "True"),
    ("if r.fv not in SETS:", "if r.fv not in SETS and SETS.setdefault(r.fv, SETS[0x49]) is None:", "Charge.test_the_setting"),
    ("if r.fv != self.fv:", "if False:", "Charge.test_the_setting"),
    ("(WARM_HIGH if r.uv >= HIGH_UV else WARM)", "WARM", "Warmth.test_warm_near_the_top_waits_and_goes_on"),
    ("(WARM_HIGH if r.uv >= HIGH_UV else WARM)", "WARM_HIGH", "Warmth.test_below_the_last_part_as_before"),
    ("(2 if self.set.ceiling is None else 1)", "1", "Charge.test_over_voltage"),
    ("maxlen=FULL_OF", "maxlen=FULL_ROUNDS", "Charge.test_dips_near_the_end_do_not_leave_it_to_the_chip"),
    ("COOL[min(self.warm, len(COOL) - 1)]", "1", "Warmth.test_the_guards_pause_is_time_to_cool"),
    ("or r.temp > self.temp_from + RISE", "", "Warmth.test_warmer_than_at_the_start_is_a_pause"),
    ("                self.blocked = why\n", "                pass\n", "Charge.test_too_long_is_a_weak_port"),
    ("if self.rest >= HIGH_REST_UV and", "if False and", "Warmth.test_warm_near_the_top_waits_and_goes_on"),
    ('if d["last_pause"] == GUARD_PAUSE:', "if False:", "Warmth.test_the_guards_pause_is_time_to_cool"),
    ("limits.again if self.full else limits.resume", "limits.resume", "Charge.test_when_it_begins_again"),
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

    def test_each_in_the_controller(self):
        for old, new, test, *more in BROKEN_CONTROLLER[PART::PARTS]:
            with self.subTest(without=old, instead=new):
                t = Path(tempfile.mkdtemp(prefix="x15c-broken-"))
                self.addCleanup(shutil.rmtree, t, ignore_errors=True)
                text = (KIT / "charge/river-charge.py").read_text()
                for a, b in ((old, new), *([more] if more else [])):
                    self.assertEqual(text.count(a), 1, a)
                    text = text.replace(a, b)
                (t / "river-charge.py").write_text(text)
                p = subprocess.run([sys.executable, "-B", "test_92.py", test], cwd=HERE, env={**os.environ, "RIVER_CHARGE": str(t)},
                                   capture_output=True, text=True, timeout=300)
                self.assertNotEqual(p.returncode, 0, f"{test} did not notice")
                self.assertRegex(p.stderr, r"FAILED \(failures=", p.stderr[-1500:])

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
