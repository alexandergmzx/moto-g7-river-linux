#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Do the tests notice? One protection at a time is taken out of the guard; the named test must then fail."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
SCRIPT = HERE.parents[1] / "scripts/river-lowbatt.sh"
T, M = "NoticeTests.test_", "MeansTests.test_"
BROKEN = [      # text, instead, test
    ("-h string:x-phosh-fb-profile:none", "-h string:x-phosh-fb-profile:quiet", T + "low_once_until_a_cable_was_in"),
    ("-h string:x-phosh-fb-profile:none", "-h string:x-phosh-fb-profile:none -h boolean:suppress-sound:true", T + "countdown_then_off"),
    ('\t[ ! -e "$D/told" ] || return\n', "", T + "low_once_until_a_cable_was_in"),
    ('\t\trm -f "$D/told"\n', "", T + "low_once_until_a_cable_was_in"),
    ("\t\ttimeout 3 systemctl stop --no-block $SOON\n", "", T + "low_once_until_a_cable_was_in"),
    ('\t[ "$u" = out ] && num "$vest"', '\tnum "$vest"', T + "not_above_it_and_not_unless_certain"),
    ("NOTICE=40000 ", "NOTICE=40005 ", T + "not_above_it_and_not_unless_certain"),
    ('USB=$u" vest= ', 'USB=$u" vest=1 ', T + "not_above_it_and_not_unless_certain"),
    ("\tscreen_on || return 0\n", "", T + "no_countdown_without_somebody_to_see_it"),
    ('{ note "notice not shown: no countdown"; may_sleep; return 0; }', '{ note "notice not shown"; }', T + "no_countdown_without_somebody_to_see_it"),
    ('\t\t[ "$u" != in ] ||', "\t\ttrue ||", T + "plugging_in_stops_it"),
    ('\t[ "$u" != out ] || return 0\n', "\treturn 0\n", T + "plugging_in_stops_it"),
    ('\t[ "$u" != out ] || return 0\n', '\t[ "$u" = in ] || return 0\n', T + "unknown_cable_at_the_end_is_no_power_off"),
    ("|| [ $((now - from)) -lt $COUNT ] || break", "|| true", T + "a_slow_countdown_ends_by_the_clock"),
    ("[1-9][0-9][0-9][0-9]*/bus", "*/bus", T + "system_accounts_get_none"),
    ("active | activating |", "active |", T + "check_in_between_leaves_the_main_one_alone"),
    ("\tstay_awake\n\ttell critical", "\ttell critical", T + "countdown_then_off"),
    ("\tstay_awake\n\tif tell", "\tif tell", T + "low_once_until_a_cable_was_in"),
    ("then early; else", "then :; else", T + "plugging_in_stops_it"),
    ("timeout -k 1 3 runuser", "runuser", T + "a_hanging_notice_is_cut_off"),
    ("timeout -k 1 3 runuser", "timeout 3 runuser", T + "a_hanging_notice_is_cut_off"),
    # the estimate, the means and the hard floor
    ("R_MOHM=350", "R_MOHM=250", M + "2026_12_28_half_full_under_load_stays_on"),
    ("R_MOHM=350", "R_MOHM=250", "CheckTests.test_estimate_and_boundary"),
    ("R_MOHM=350", "R_MOHM=450", M + "2026_12_28_low_switches_off"),
    ("\tjudge; rc=$?\n", "\tjudge means keep; rc=$?\n", M + "second_reading_is_a_new_one"),
    ("\tjudge means keep; rc=$?\n", "\tjudge; rc=$?\n", M + "one_dip_is_not_enough"),
    ("\tjudge means keep; rc=$?\n", "\tjudge; rc=$?\n", M + "wake_from_sleep"),
    ("|| twice=\"battery low\"", "|| twice=", M + "2026_12_28_low_switches_off"),
    ("[ $rc$low1$low != 011 ]", "[ $rc$low1 != 01 ]", M + "floor_once_and_estimate_once_are_not_twice"),
    ("[ $rc$low1$low != 011 ]", "[ $rc$low != 01 ]", M + "floor_once_and_estimate_once_are_not_twice"),
    ("[ $rc$low1$low != 011 ]", "[ $low1$low != 11 ]", "CheckTests.test_usb_plugged_between_readings"),
    ("[ $rc$floor1$floor != 011 ]", "[ $rc$floor != 01 ]", M + "floor_once_and_estimate_once_are_not_twice"),
    ("[ $rc$floor1$floor != 011 ]", "[ $rc$floor1 != 01 ]", M + "floor_once_and_estimate_once_are_not_twice"),
    ("[ $rc$floor1$floor != 011 ]", "[ $floor1$floor != 11 ]", M + "hard_floor_only_if_certain"),
    ("|| floor=1 dip=1", "|| dip=1", M + "hard_floor"),
    ("FLOOR=3350000 ", "FLOOR=3350001 ", M + "hard_floor"),
    ("FLOOR=3350000 ", "FLOOR=3349999 ", M + "hard_floor"),
    ('\t[ "$v" -ge $FLOOR ]', '\t[ "${mv:-$v}" -ge $FLOOR ]', M + "hard_floor"),
    ('\t[ "$i" -le 0 ] ||', "\ttrue ||", M + "hard_floor_only_if_certain"),
    ('\tnum "$mv" && num "${mi#-}" || return 1\n', "", M + "means_that_cannot_be_trusted"),
    ('\tsane "$mv" "$mi" ||', "\ttrue ||", M + "means_that_cannot_be_trusted"),
    ('\tsane "$v" "$i" ||', "\ttrue ||", "CheckTests.test_implausible_reads_only_log"),
    ('\t[ "$mi" -le 0 ] ||', "\ttrue ||", M + "means_that_cannot_be_trusted"),
    ("[ $((mest - $1)) -le $FAR ] ||", "true ||", M + "means_that_cannot_be_trusted"),
    ("FAR=150000", "FAR=149999", M + "means_that_cannot_be_trusted"),
    ("[ $((at - pt)) -lt $STALE ] ||", "true ||", M + "old_means_are_found_out"),
    ("STALE=60 ", "STALE=59 ", M + "old_means_are_found_out"),
    (' && num "$pt" && ', " && ", M + "means_that_cannot_be_noted_are_not_used"),
    ('|| { mean="$mean,no-note"; return 1; }', "|| :", M + "means_that_cannot_be_noted_are_not_used"),
    ('\telif [ "$2" = keep ]; then', "\telif true; then", M + "status_notes_no_means"),
    ('"$pv $pi" ]', '"$pv $mi" ]', M + "new_means_are_not_old"),
    ('\t[ "$vest" -ge "$thr" ] || dip=1\n', "", M + "one_dip_is_not_enough"),
    (" || [ $dip$near != 00 ] || return\n", " || [ $near = 1 ] || return\n", M + "one_dip_is_not_enough"),
    (" || [ $dip$near != 00 ] || return\n", " || [ $dip = 1 ] || return\n", M + "closer_checks_start_before_the_notice"),
    ("CLOSER=100000 ", "CLOSER=40000 ", M + "closer_checks_start_before_the_notice"),
    ("NEAR=3450000 ", "NEAR=3449999 ", M + "closer_checks_start_before_the_notice"),
    (' || { note "no notice yet: a check every 5 minutes"; return; }', "", M + "one_dip_is_not_enough"),
    (" || vest=$vest1\n", " || :\n", M + "one_dip_is_not_enough"),
    ("\t\tdip=1\n", "", M + "hard_floor"),
    ('\tv=$(rd $Q/voltage_now) i=', "\tsleep 1; v=$(timeout 20 cat $Q/voltage_now) i=", "UnitTests.test_every_limit_in_a_check_fits_into_the_unit"),
    ('\tcountdown || return\n\twhy=$(stand_down) && { note "stand down: $why"; return; }\n', "\tcountdown || return\n", T + "hold_in_the_countdown"),
]


def one(piece):
    old, new, test = piece
    text = SCRIPT.read_text()
    if text.count(old) != 1:
        return f"{text.count(old)} times in the guard: {old!r}"
    with tempfile.TemporaryDirectory() as directory:
        copy = Path(directory) / "river-lowbatt.sh"
        copy.write_text(text.replace(old, new))
        p = subprocess.run([sys.executable, "-B", str(HERE / "test_lowbatt.py"), test], capture_output=True, text=True,
                           timeout=60, env={**os.environ, "LOWBATT_SCRIPT": str(copy)})
    return "" if p.returncode and "FAILED (" in p.stderr or "TimeoutExpired" in p.stderr else f"{test} did not notice: {old!r} -> {new!r}\n{p.stderr[-600:]}"


class Broken(unittest.TestCase):
    def test_each(self):
        with ThreadPoolExecutor(8) as pool:
            self.assertEqual([r for r in pool.map(one, BROKEN) if r], [])


if __name__ == "__main__":
    unittest.main()
