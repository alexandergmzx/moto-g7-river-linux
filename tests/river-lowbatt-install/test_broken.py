#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Do the other tests notice? One protection at a time is taken out of one file; the named test must then fail, with the words that belong to it.
In pieces: LBI_PART=0/8 python3 test_broken.py"""
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

HERE = Path(__file__).resolve().parent
PHONE, PC = "lowbatt-phone.sh", "lowbatt-install.sh"
BROKEN = [      # file, text, instead, test, words of its failure
    (PHONE, '[ "$r" -ge 3800000 ] ||', "true ||", "test_phone.Install.test_refusals", "needs 3.80 V"),
    (PHONE, "echo $((v - i * 3 / 10))", "echo $v", "test_phone.Install.test_refusals", "needs 3.80 V"),
    (PHONE, '[ ! -e "$CTRL/fault" ] || { echo', "true || { echo", "test_phone.Install.test_refusals", "fault stands"),
    (PHONE, "sha256sum -c -s SUMS", "true", "test_phone.Install.test_refusals", "not as recorded"),
    (PHONE, "sha256sum -c -s SUMS", "sha256sum -c --quiet SUMS", "test_phone.Install.test_in_and_out", "REFUSED: a copied file"),
    (PHONE, "systemctl daemon-reload && hooked ||", "systemctl daemon-reload ||", "test_phone.Install.test_a_step_fails", "does not take the lines"),
    (PHONE, '|| { undo "no first check', '|| { say "no first check', "test_phone.Install.test_a_step_fails", "FAILED: "),
    (PHONE, 'chmod "$m" "$t.new"', "true", "test_phone.Install.test_in_and_out", "does not read back"),
    (PHONE, "\tsystemctl disable river-lowbatt.timer 2>/dev/null\n", "", "test_phone.Install.test_in_and_out", "timers.target.wants"),
    (PHONE, "\trmdir \"$SUSPEND\" 2>/dev/null\n", "", "test_phone.Install.test_in_and_out", "systemd-suspend.service.d"),
    (PHONE, "\tsystemctl stop river-charge.service  ", "\ttrue  ", "test_phone.Trial.test_passes", "the phone may not sleep"),
    (PHONE, "OnUnitInactiveSec=90s", "OnUnitInactiveSec=30min", "test_phone.Trial.test_passes", "TRIAL"),
    (PHONE, "\tsystemctl stop river-lowbatt-awake.service 2>/dev/null ", "\ttrue ", "test_phone.Trial.test_passes", "may not sleep: trial sleep"),
    (PHONE, "until_so 420 woken_three_times", "true", "test_phone.Trial.test_passes", "TRIAL FAILED"),
    (PHONE, "\t: > \"$R/charge-stopped\"\n", "", "test_phone.Trial.test_failures_end_well", "AssertionError: False != True"),
    (PHONE, "systemctl daemon-reload && systemctl start river-lowbatt-end.timer &&", "systemctl daemon-reload &&", "test_phone.Trial.test_the_second_timer", "Assert"),
    (PHONE, "AccuracySec=1s\\nWakeSystem=yes", "AccuracySec=1s", "test_phone.Trial.test_the_second_timer", "Assert"),
    (PHONE, 'rm -f "$FAST/50-trial.conf"; ', "", "test_phone.Trial.test_passes", "1800"),
    (PHONE, "\t\tif switched_off; then", "\t\tif false; then", "test_phone.Trial.test_switched_off_meanwhile", "left so"),
    (PHONE, "|| { say \"NOT CLEAN", "|| true || { say \"NOT CLEAN", "test_phone.Trial.test_an_end_that_fails_is_tried_again", "NOT CLEAN"),
    (PHONE, "\t! active river-lowbatt-trial.service || systemctl stop river-lowbatt-trial.service\n", "", "test_phone.Trial.test_removed_in_the_middle", "Assert"),
    (PHONE, 'off || fail "charge enable does not read off: PULL', 'true || fail "charge enable does not read off: PULL', "test_phone.Trial.test_charge_enable_stuck", "PULL THE CABLE"),
    (PHONE, '\tcharging && [ "$(slept)" = "$n1" ] ||', "\ttrue ||", "test_phone.Trial.test_failures_end_well", "Assert"),
    (PHONE, '[ "$r" -ge 3900000 ] ||', "true ||", "test_phone.Trial.test_refusals", "Assert"),
    (PHONE, "until_so 120 checked_three_times", "checked_three_times", "test_phone.Trial.test_passes", "only 2 checks said ok"),
    (PHONE, "[ $k -lt 20 ]", "false", "test_phone.Trial.test_passes", "Assert"),
    (PHONE, "mine=1; echo \"low-battery trial: taking the sleep blocker\" > \"$S/run/river-lowbatt.hold\"; ", "mine=1; ", "test_phone.Trial.test_passes", "nothing keeps the phone awake"),
    (PHONE, "\t[ -z \"$mine\" ] || rm -f \"$S/run/river-lowbatt.hold\"\n", "", "test_phone.Trial.test_passes", "Assert"),
    (PHONE, ' && [ "$(told at)" -gt "$up1" ]', "", "test_phone.More.test_full_enough", "TRIAL FAILED: no charge within"),
    (PHONE, "charging_or_full() { charging || full; }", "charging_or_full() { charging; }", "test_phone.More.test_full_enough", "no charge within 4 min"),
    (PHONE, "until_so 60 sleep_again", "true", "test_phone.More.test_a_sleep_is_aborted", "asleep 0 times"),
    (PHONE, 'rm -f "$R"/*; rmdir "$R"; say "REFUSED: cannot copy', 'say "REFUSED: cannot copy', "test_phone.More.test_no_copy", "Assert"),
    (PHONE, "\tin_place || { echo", "\ttrue || { echo", "test_phone.Trial.test_refusals", "Assert"),
    ("river-lowbatt.conf", "LOWBATT_UV=3750000", "LOWBATT_UV=3740000", "test_phone.Install.test_the_threshold", "not greater than"),
    ("river-lowbatt.conf", "LOWBATT_UV=3750000", "LOWBATT_UV=37500000", "test_phone.Install.test_in_and_out", "using 3650000"),
    ("river-lowbatt.timer", "WakeSystem=yes\n", "", "test_phone.Trial.test_passes", "TRIAL"),
    ("river-lowbatt.service", "OnSuccess=river-lowbatt-sleep.service\n", "", "test_phone.Trial.test_passes", "PASS sleep"),
    ("suspend-resumed.conf", "river-lowbatt resumed", "river-lowbatt status", "test_phone.Trial.test_passes", "PASS sleep"),
    ("river-lowbatt", '\tcase $b in *sleep*) why="sleep is inhibited"; return 1 ;; esac\n', "", "test_phone.Trial.test_passes", "Assert"),
    ("river-lowbatt", "\tin) line=\"low, USB present: $line\"; return 1 ;;\n", "\tin) ;;\n", "test_phone.Guard.test_low", "poweroff"),
    (PC, "same_there ||", "true ||", "test_kit.Kit.test_sums_read_from_here", "0 != 1"),
    (PC, "flock -n 8 ||", "true ||", "test_kit.Kit.test_another_kit_works", "!= 3"),
    (PC, "(( age >= 0 && age <= 3 )) ||", "true ||", "test_kit.Kit.test_gates", "0 != 3"),
    (PC, "[[ ! -e $charging/stop ]] ||", "true ||", "test_kit.Kit.test_gates", "0 != 3"),
    (PC, 'why=$(phone look install 2>&1); [[ -z $why ]] ||', "true ||", "test_kit.Kit.test_the_phone_says_no", "1 != 3"),
]
PART, PARTS = (int(n) for n in os.environ.get("LBI_PART", "0/1").split("/"))


class Broken(unittest.TestCase):
    def test_each(self):
        for file, old, new, test, words in BROKEN[PART::PARTS]:
            with self.subTest(file=file, without=old[:60]):
                module, _, name = test.partition(".")
                p = subprocess.run([sys.executable, "-B", str(HERE / (module + ".py")), *([name] if name else [])], cwd=HERE,
                                   env={**os.environ, "LBI_BREAK": json.dumps([file, old, new])}, capture_output=True, text=True, timeout=110)
                self.assertNotEqual(p.returncode, 0, f"{test} did not notice")
                self.assertIn("FAILED (", p.stderr, p.stderr[-800:])
                self.assertNotIn("assert text.count", p.stderr)
                self.assertIn(words, p.stderr, f"{test} failed for another reason: {p.stderr[-2500:]}")


if __name__ == "__main__":
    unittest.main()
