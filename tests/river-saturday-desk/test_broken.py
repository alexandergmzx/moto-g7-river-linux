#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Do the other tests notice? One protection at a time is taken out of a copy; the named test must then fail, with the words that belong to it."""
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

HERE = Path(__file__).resolve().parent
D = "desk.sh"
BROKEN = [      # file, text in it, instead, test, words of its failure
    (D, "    until answered; do window_there || refuse", "    until true || answered; do window_there || refuse", "test_nothing_before_start", "closed before Start"),
    (D, "off_or_alarm off-2\n", "true\n", "test_leave_then_back", "RESULT sound: FAIL"),
    (D, "off_or_alarm off-1\n", "true\n", "test_leave_then_back", "the charger driver is still there"),
    (D, "  charger_out || { say \"the charger driver is still there: no restart\"; exit 1; }\n", "", "test_no_order_with_the_driver_in", "the charger driver is still there: no restart"),
    (D, "  trap ending EXIT\n", "", "test_window_closed_1", "'off'"),
    (D, "dry=0 d=''", "dry=1 d=''", "test_leave_then_back", "!="),
    (D, 'watch() { window_there || { say "the window was closed"; exit 1; }; }', "watch() { true; }", "test_window_closed_1", "timed out"),
    (D, "  T=30 root \"systemctl stop river-desk-nap.service\" > /dev/null 2>&1\n  (( ! own", "  (( ! own", "test_stopped_and_killed", "1 != 0"),
    (D, "in on) is=running ;;", "in on) is=true ;;", "test_battery", "'off'"),
    (D, "  awake_again || rc=1\n", "", "test_window_closed_1", "'AWAKE'"),
    (D, "grep -q '^Approval test 4: approved' $record ||", "true ||", "test_check", "MISSING approval"),
    (D, "  sha256sum -c --quiet --strict $K/SHA256SUMS > /dev/null 2>&1 ||", "  true ||", "test_check_files", "a sum is wrong"),
    (D, '''grep -qF "\\`$(sum $K/SHA256SUMS)\\`" $record ||''', "true ||", "test_check_files", "MISSING this kit in"),
    (D, "  for f in build/riverX15-charging/state/stop build/river-charge-own/state/stop; do [[ ! -e $f ]] ||", "  for f in build/riverX15-charging/state/stop build/river-charge-own/state/stop; do true ||", "test_check_files", "MISSING an explanation"),
    (D, "  gate_leave || refuse", "  true || refuse", "test_leave_waits_for_the_way_home", "First: build/saturday-desk/desk.sh back, or safe"),
    (D, '''  [[ ! -e $state/DISTRUST ]] || { why=$(cat "$state/DISTRUST"); return 1; }''', "", "test_4a_goes_wrong_1", "'river-charging on' unexpectedly found"),
    (D, "echo off > \"$state/WANTED\"; say", "say", "test_4b_enable_survives", "1 != 0"),
    (D, "proven=0 why=$1; echo \"$1\" > \"$state/DISTRUST\"; echo off > \"$state/WANTED\"; say \"charging stays off: $1\"; off_or_alarm distrust", "proven=0 why=$1", "test_4b_enable_survives", "Charging stays off until I have looked at it"),
    (D, "(( rc != 4 )) || alarm", "true || alarm", "test_4b_enable_stuck", "!= 4"),
    (D, "  reads_off \"$d/$1-reading.txt\" && return 1\n  return 4\n", "  return 1\n", "test_4b_enable_stuck", "!= 4"),
    (D, "  elif grep -q '^log FAULT: charge enable was on at the start' \"$f-after.txt\"; then", "  elif false; then", "test_4b_enable_survives", "outlived"),
    (D, "  elif ! reads_off \"$f-reading.txt\"; then", "  elif false; then", "test_4b_driver_after_a_crash", "charging was not ruled out"),
    (D, "[[ $ended == @(poweroff|reboot) ]] && running", "false && running", "test_4b_other_ends_1", "1 != 0"),
    (D, "    [[ $(now_id) == \"$1\" ]] || return 0 ", "    false || return 0 ", "test_4b_other_ends_2", "only its answers were lost"),
    (D, "    [[ $(now_id) == \"$1\" ]] || return 0 ", "    true || return 0 ", "test_4b_reset_after_the_time", "RESULT 4b: NOT SHOWN"),
    (D, "    (( more == 0 && n < 3 )) || break\n", "    break\n", "test_4b_second_try", "!= 'PASS'"),
    (D, "    { quickly \"$host\" \"$2\" && shows_charging \"$2\"; } ||", "    true ||", "test_4b_no_charge_for_another_try", "and no charge for another try"),
    (D, "if (( most >= T_LONG )); then", "if true; then", "test_4b_other_ends_2", "1 != 0"),
    (D, "  start_log \"$began\" \"$f-after.txt\" after_reset\n", "  start_log \"$began\" \"$f-after.txt\"\n", "test_4b_late_lines", "there should be a fault and no driver"),
    (D, "  start_log \"$began\" \"$f-after.txt\" after_reset\n", "  start_log \"$began\" \"$f-after.txt\"\n", "test_4b_late_controller", "RESULT 4b: FAIL"),
    (D, "NOT CHECKED' \"$f\" checked\n", "NOT CHECKED' \"$f\"\n", "test_4b_late_lines", "the check has not run to its end"),
    (D, " || \"$3\" \"$2\" || enable_on \"$2\"; do", " || \"$3\" \"$2\"; do", "test_4b_enable_survives", "timed out"),
    (D, "  (( ! own_reset )) || start_log \"$began\" \"$f\" after_reset\n", "", "test_window_closed_4", "'WANTED'"),
    (D, "hot=1; echo off > \"$state/WANTED\"\n", "hot=1\n", "test_too_hot", "!= 1"),
    (D, "  if (( go )) && [[ $want == on ]]; then want=off keep=1; fi ", "  true ", "test_stopped_and_he_may_still_go", "'off'"),
    (D, "  (( ! go )) || [[ -e $state/WANTED ]] || value \"$f\" switch > \"$state/WANTED\" ", "  true ", "test_stopped_on_the_first_page", "'off'"),
    (D, "        elif [[ -n $text && -n $words ]]; then", "        elif false; then", "test_4a_goes_wrong_1", "Unplug the phone and go. "),
    (D, "  window_there || go=0 ", "  true ", "test_window_closed_1", "'off'"),
    (D, "  watch                                  # run.sh did not look", "  true #", "test_window_closed_3", "0 != 1"),
    (D, "  elif (( ! keep )); then rm -f", "  elif (( ! keep )); then true", "test_an_old_wish_does_not_come_back", "'WANTED'"),
    (D, "    *\"asked by the low-battery guard,\"* | *\"asked by the stay-awake helper,\"* | *\"asked by unknown,\"*)", "    never)", "test_4c_who_asked", "PASS. by itself"),
    (D, "  if (( ! away )) && [[ -z $first ]]; then", "  if (( ! away )); then", "test_4c_3", "KeyError: '4c sleep'"),
    (D, "    find_phone \"$T_PRODUCT\" || wake_by_hand || { result 4c", "    true || { result 4c", "test_4c_asleep_before_the_pause", "the phone's own recorder did not start"),
    (D, "  helper             # the reset has ended it", "  true #", "test_leave_then_back", "not in this order: 'systemctl stop river-usb-awake'"),
    (D, "  [[ $got != without ]] || sim=0 ", "  true ", "test_without_the_sim", "'sound': 'PASS'"),
    (D, "result \"$1\" SKIPPED \"by him\"; return 1; }\n  if", "result \"$1\" SKIPPED \"by him\"; return 0; }\n  if", "test_checks_that_need_another_one", "torch off"),
    (D, "  quickly \"$host\" \"$f-before.txt\" && shows_charging \"$f-before.txt\" ||", "  true ||", "test_4b_the_charge_ends_before", "NOT SHOWN. the charge ended before the test"),
    (D, "    if (( n >= 2 && sent < 2 )); then", "    if false; then", "test_4b_dark_and_fastboot", "4 != 0"),
    (D, "  elif ! cool; then", "  elif false; then", "test_warm", "too warm"),
    (D, "  ! low 3770 ||", "  true ||", "test_4c_low", "it needs 3770"),
    (D, "  ! low 3750 ||", "  true ||", "test_4c_low", "it needs 3750"),
    (D, "  (( mv >= 3750 )) || { result 4d", "  true || { result 4d", "test_4c_low", "it needs 3750"),
    (D, "    (( mv >= 3750 )) || { say \"below", "    true || { say \"below", "test_battery", "0 != 1"),
    (D, "  find_phone \"$T_PRODUCT\" || { result 4d", "  true || { result 4d", "test_4d_without_the_cable", "is the cable in?"),
    (D, "    if enable_on \"$f\"; then distrust \"charge enable was on at the start of riverX12\"; fi\n", "", "test_4d_enable_on", "DISTRUST"),
    (D, "  exec 8>&-\n  for", "  for", "test_leave_then_back", "RESULT sound: FAIL"),
    (D, "  exec 8>> \"$lock\"; flock -w 60 8 ||", "  true ||", "test_the_lock_is_held", "was free"),
    (D, "    if [[ $(now_id) == \"$id\" ]]; then own_reset=0;", "    if false; then own_reset=0;", "test_4b_answers_lost", "4 != 1"),
    (D, "    distrust \"charge enable was on after a start with charging switched off\"\n", "", "test_4a_goes_wrong_1", "FAIL. ; it is off now"),
    (D, "  has \"$f\" \"driver no\" || l+=\" the driver is loaded;\"\n", "", "test_4a_goes_wrong_2", "the driver is loaded"),
    (D, "return $((nohome ? 4 : 3))", "return 3", "test_sound_and_no_way_home", "1 != 4"),
    (D, "  if (( sound )) && [[ -e $state/DISTRUST ]]; then", "  if false; then", "test_4a_goes_wrong_1", "riverX16 was not started"),
    (D, "if (( out )); then result 4c", "if false; then result 4c", "test_4c_the_cable_stays_out", "the cable stayed out"),
    (D, "; : > \"$d/summary.txt\"", "", "test_wrong_then_again", "0 steps passed"),
    (D, "< 4165000 ))", "< 9165000 ))", "test_4b_battery_too_full", "the battery is too full"),
    (D, "  elif [[ $ended == cut ]] && running", "  elif false && running", "test_4b_the_charge_ends_while_he_holds", "FAIL"),
    (D, "    (( rc )) && grep -q '^REFUSED: another", "    false && grep -q '^REFUSED: another", "test_another_run_for_a_moment", "4 != 0"),
    (D, "        if [[ -n $(now_id) ]]; then\n", "        if false; then\n", "test_it_runs_but_not_home", "press nothing"),
    (D, "  if (( sound && dry )); then", "  if false; then", "test_rehearse_leave", "ready for riverX16"),
    (D, "  buzz 3\n  exit 4", "  exit 4", "test_4b_enable_stuck", "3"),
    (D, "stage || true; sleep \"$T_POLL\"", "sleep \"$T_POLL\"", "test_safe", "SAFE"),
    (D, "tidy() { T=20 root \"sh $box/look.sh clean\" > /dev/null 2>&1; }", "tidy() { true; }", "test_window_closed_1", "own files are still on the phone"),
]
PART, PARTS = (int(n) for n in os.environ.get("DESK_PART", "0/1").split("/"))      # to run it in pieces side by side


class Broken(unittest.TestCase):
    def test_kit(self):
        for name, old, new, test, words in BROKEN[PART::PARTS]:
            with self.subTest(without=old[:70]):
                try:
                    p = subprocess.run([sys.executable, "-B", HERE / "test_kit.py", f"Kit.{test}"], env={**os.environ, "DESK_BREAK": json.dumps([name, old, new])}, capture_output=True, text=True, timeout=70)
                    code, said = p.returncode, p.stderr
                except subprocess.TimeoutExpired:
                    code, said = 1, "timed out"
                self.assertNotIn("AssertionError: (0, ", said)
                self.assertNotEqual(code, 0, "nobody noticed")
                self.assertIn(words, said)


if __name__ == "__main__":
    unittest.main()
