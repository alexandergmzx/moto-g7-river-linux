#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Exercise River's low-battery guard under dash and BusyBox sh, with fixtures and mocks.

No phone and no system call: /sys, /proc, /run and /etc point at a temporary folder, and
systemctl, busctl, systemd-inhibit, sync and sleep are replaced by recorders.
"""
from pathlib import Path
import hashlib
import os
import re
import subprocess
import tempfile
import time
import unittest

REPO = Path(__file__).resolve().parents[2]
SCRIPT = Path(os.environ.get("LOWBATT_SCRIPT", REPO / "scripts/river-lowbatt.sh"))
UNITS = REPO / "devices/river/fixes/lowbatt"
AWAKE = REPO / "devices/river/fixes/awake/river-usb-awake.sh"
TRIAL = REPO / "tests/river-lowbatt/river-lowbatt-trial.sh"
PAGE = REPO / "docs/research/river-lowbatt-phone-trial.md"
MAP = "sys/kernel/debug/regmap/0-02/registers"
SHELLS = (["dash"], ["busybox", "sh"])
ROOTS = "SYS=/sys PROC=/proc RUN=/run ETC=/etc\n"
IN = "1310: 10\n"
OFF = "systemctl poweroff"
FORCE = "systemctl poweroff --force"
SUSPEND = "systemctl suspend"
INTERRUPTS = """           CPU0       CPU1
 40:          {keys}          1  pmic_arb 8388608 Edge      pm8941_pwrkey
 41:          {alarms}          0  pmic_arb 6356993 Edge      pm8xxx_rtc_alarm
 42:          0          0  msmgpio  85 Edge      Volume Up
"""
# Functions win over PATH and BusyBox applets. "timeout" drops its first argument, so a mocked
# command behind it is still the mock.
MOCKS = r"""
act() { echo "$*" >> "$T/actions"; }
timeout() {
    [ "$1" != -k ] || { echo "$2" >> "$T/limits"; shift 2; }
    echo "$1" >> "$T/limits"
    shift
    # a function name with a hyphen is a syntax error in dash
    case $1 in systemd-inhibit) inhibit_mock "$@" ;; *) "$@" ;; esac
}
sync() { act sync; }
sleep() { act sleep; step; }
second() { [ ! -d "$T/second" ] || cp -r "$T/second/." "$T/"; }
inhibit_mock() {
    case "$*" in *" sleep 45") act blocker; return ;; esac      # held in the background
    act systemd-inhibit; step
    [ ! -e "$T/no-inhibit" ]
}
step() {
    second
    # "after-N" is copied over the phone after the Nth wait: 1 is between the readings
    k=$(($(cat "$T/waits" 2>/dev/null || echo 0) + 1)); echo $k > "$T/waits"
    [ ! -d "$T/after-$k" ] || cp -r "$T/after-$k/." "$T/"
}
runuser() {
    act "$*"
    [ ! -e "$T/no-notice" ]
}
busctl() { [ ! -e "$T/no-logind" ] && cat "$T/inhibited"; }
systemctl() {
    case "$*" in
    "is-active --quiet river-battguard.service") [ -e "$T/battguard" ]; return ;;
    "is-active --quiet river-lowbatt.service") return 3 ;;      # so it is for a oneshot unit at work
    "show river-lowbatt.service -p ActiveState --value") cat "$T/main" 2>/dev/null || echo inactive; return ;;
    "is-active --quiet river-usb-awake.service") [ -e "$T/usb-awake" ]; return ;;
    "is-enabled --quiet river-lowbatt.timer") return 0 ;;
    "is-active river-lowbatt.timer") echo active; return ;;
    "show river-lowbatt.timer -p SubState --value") cat "$T/timer"; return ;;
    esac
    act systemctl "$@"
    case "$*" in
    poweroff) [ ! -e "$T/no-poweroff" ] ;;
    suspend) [ ! -e "$T/no-suspend" ] ;;
    esac
}
"""


class Phone:
    def __init__(self, shell, base):
        self.shell, self.base = shell, Path(base)
        self.put("timer", "waiting")
        self.put("inhibited", 's "handle-power-key"')
        self.put("proc/uptime", "5000.42 100.00")
        self.put("proc/1/cmdline", "/sbin/init\0")
        self.put("proc/interrupts", INTERRUPTS.format(keys=3, alarms=7))
        (self.base / "run").mkdir()
        (self.base / "etc").mkdir()
        self.gauge()

    def put(self, name, text):
        path = self.base / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(str(text))

    def gauge(self, v=4_000_000, i=-100_000, usb="1310: 00\n", where=""):
        for name, value in (
                ("sys/class/power_supply/qcom-qg/voltage_now", v),
                ("sys/class/power_supply/qcom-qg/current_now", i)):
            if value is None:
                (self.base / where / name).unlink(missing_ok=True)
            else:
                self.put(Path(where) / name, value)
        self.register(usb, where)

    def means(self, v=None, i=None, where=""):
        """The gauge's cached means; None = the file is there but cannot be read, as with ENODATA (a folder)."""
        for name, value in (("voltage_avg", v), ("current_avg", i)):
            path = self.base / where / "sys/class/power_supply/qcom-qg" / name
            if value is None:
                path.unlink(missing_ok=True)
                path.mkdir(parents=True, exist_ok=True)
            else:
                self.put(path.relative_to(self.base), value)

    def register(self, line, where=""):
        """The 9-byte line of register 0x1310, at its real offset; None = no register file."""
        path = self.base / where / MAP
        path.unlink(missing_ok=True)
        if line is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"\0" * (9 * 0x1310) + line.encode())

    def run(self, *args, errors=False):
        source = SCRIPT.read_text()
        assert source.count(ROOTS) == 1
        roots = "T='{0}'\nSYS=$T/sys PROC=$T/proc RUN=$T/run ETC=$T/etc\n".format(self.base)
        (self.base / "actions").unlink(missing_ok=True)
        result = subprocess.run([*self.shell, "-s", "--", *args],
                                input=source.replace(ROOTS, roots + MOCKS),
                                text=True, capture_output=True, timeout=20)
        assert errors or not result.stderr, result.stderr
        assert result.returncode == 0, result
        actions = self.base / "actions"
        self.actions = actions.read_text().splitlines() if actions.exists() else []
        return f"{result.stdout}(under {' '.join(self.shell)})"

    def session(self, lit=True):
        """A user's session with its message bus, and the screen."""
        self.put("run/user/10000/bus", "")
        self.put("sys/class/backlight/panel/bl_power", "0" if lit else "4")

    def notices(self):
        return [a for a in self.actions if "notify-send" in a]

    def soon(self):
        return [a.split()[1] for a in self.actions if a.endswith("river-lowbatt-soon.timer") and "--no-block" in a]

    def off(self):
        return [a for a in self.actions if a.startswith("systemctl poweroff")]


class Base(unittest.TestCase):
    def phones(self):
        for shell in SHELLS:
            with tempfile.TemporaryDirectory() as directory:
                yield Phone(shell, directory)


class CheckTests(Base):
    def check(self, expected, text, setup=None, **gauge):
        for phone in self.phones():
            phone.gauge(**gauge)
            if setup:
                setup(phone)
            out = phone.run("check")
            self.assertEqual(phone.off(), expected, out)
            self.assertIn(text, out)

    def test_normal_battery_only_logs(self):
        for phone in self.phones():
            self.assertIn("ok: V_est=4035000", phone.run("check"))
            self.assertEqual(phone.actions, [])

    def test_low_twice_powers_off_after_sync(self):
        for phone in self.phones():
            phone.gauge(v=3_600_000)
            out = phone.run("check")
            self.assertEqual(sorted(phone.actions), ["sync", OFF, "systemd-inhibit"])
            self.assertIn("second reading: LOW", out)

    def test_estimate_and_boundary(self):
        # 3.58 V at 200 mA is 3.65 V at rest: not below the threshold
        self.check([], "ok: V_est=3650000", v=3_580_000, i=-200_000)
        self.check([OFF], "LOW: V_est=3649999", v=3_579_999, i=-200_000)

    def test_low_once_is_not_enough(self):
        self.check([], "second reading: ok", v=3_600_000,
                   setup=lambda p: p.gauge(v=3_700_000, where="second"))

    def test_usb_or_charging_prevents_power_off(self):
        for line in (IN, "1310: 1c\n", "1310: ff\n"):
            self.check([], "USB present", v=3_500_000, usb=line)
        self.check([], "charging", v=3_500_000, i=100_000)
        self.check([OFF], "LOW", v=3_500_000, i=0)

    def test_usb_present_while_discharging_does_not_power_off(self):
        self.check([], "USB present", v=3_500_000, i=-300_000, usb=IN)

    def test_other_register_bits_are_not_usb(self):
        # a cable in a port without power reads like no cable: only bit 4 counts
        for line in ("1310: 00\n", "1310: 05\n", "1310: ef\n"):
            self.check([OFF], "USB=out", v=3_500_000, usb=line)

    def test_unknown_plug_in_bit_never_powers_off(self):
        # missing file, end of file, failed read, wrong register, other line width, cut short
        for line in (None, "", "1310: XX\n", "1311: 00\n", "01310: 00\n", "1310: 0"):
            self.check([], "USB unknown", v=3_500_000, usb=line)

    def test_unknown_plug_in_bit_at_the_second_reading(self):
        self.check([], "second reading: low, USB unknown", v=3_500_000,
                   setup=lambda p: p.gauge(v=3_500_000, usb="1310: XX\n", where="second"))

    def test_never_reads_the_usb_adc(self):
        for phone in self.phones():
            # a fifo without a writer: any read would hang the script until the test's time limit
            node = phone.base / "sys/bus/iio/devices/iio:device0/in_voltage_usb_in_v_div_16_input"
            node.parent.mkdir(parents=True)
            os.mkfifo(node)
            phone.gauge(v=3_500_000)
            for verb in ("status", "check", "resleep"):
                phone.run(verb)
        code = "\n".join(re.sub(r"(^|\s)#.*", "", x) for x in SCRIPT.read_text().splitlines())
        self.assertNotRegex(code, r"iio|in_voltage")

    def test_no_reading_in_the_first_90_seconds(self):
        for up, expected, text in (("89.99 1.0", [], "no reading: up 89 s"),
                                   ("", [], "no reading"),
                                   ("90.00 1.0", [OFF], "LOW")):
            self.check(expected, text, v=3_500_000, setup=lambda p: p.put("proc/uptime", up))

    def test_usb_plugged_between_readings(self):
        self.check([], "second reading: low, USB present", v=3_500_000,
                   setup=lambda p: p.gauge(v=3_500_000, usb=IN, where="second"))

    def test_failed_reads_only_log(self):
        for bad in ({"v": None}, {"v": ""}, {"v": "abc"}, {"i": None}, {"i": "-"}):
            self.check([], "read failed", **{"v": 3_500_000, **bad})

    def test_implausible_reads_only_log(self):
        for bad in ({"v": 0}, {"v": 2_499_999}, {"v": 5_000_001}, {"i": -10_000_001}):
            self.check([], "not plausible", **{"v": 3_500_000, **bad})

    def test_failed_second_read_only_logs(self):
        self.check([], "second reading: read failed", v=3_500_000,
                   setup=lambda p: p.gauge(v="", where="second"))

    def test_second_reading_without_an_inhibitor(self):
        self.check([OFF], "LOW", v=3_500_000, setup=lambda p: p.put("no-inhibit", ""))

    def test_forced_power_off_is_the_fallback(self):
        self.check([OFF, FORCE], "forcing", v=3_500_000,
                   setup=lambda p: p.put("no-poweroff", ""))

    def test_powers_off_without_a_state_folder(self):
        for phone in self.phones():
            phone.put("run/river-lowbatt", "a file: nothing can be created below it")
            phone.gauge(v=3_500_000)
            phone.run("check", errors=True)
            self.assertEqual(phone.off(), [OFF])

    def test_stands_down(self):
        for name, text in (("run/river-lowbatt.hold", "record 7"),
                           ("battguard", ""),
                           ("proc/77/cmdline", "sh\0/tmp/river-batt-guard.sh\0-u\0x\0"),
                           ("second/run/river-lowbatt.hold", "late")):
            self.check([], "stand down", v=3_500_000, setup=lambda p: p.put(name, text))

    def test_own_grep_is_not_a_guard(self):
        pattern = re.search(r"grep -qs '([^']+)'", SCRIPT.read_text()).group(1)
        self.check([OFF], "LOW", v=3_500_000, setup=lambda p: p.put(
            "proc/78/cmdline", f"grep\0-qs\0{pattern}\0"))

    def test_dry_run_never_acts(self):
        for value in ("1", "yes"):
            for phone in self.phones():
                phone.put("etc/river-lowbatt.conf", f"LOWBATT_DRY={value}\n")
                phone.gauge(v=3_500_000)
                self.assertIn("DRY RUN: would power off", phone.run("check"))
                self.assertEqual(phone.actions, ["systemd-inhibit"])

    def test_raised_threshold(self):
        raised = "LOWBATT_UV=4300000\n"
        self.check([OFF], "threshold=4300000", v=4_100_000,
                   setup=lambda p: p.put("run/river-lowbatt.conf", raised))
        # USB still prevents it, and /run wins over /etc
        self.check([], "USB present", v=4_100_000, usb=IN,
                   setup=lambda p: p.put("run/river-lowbatt.conf", raised))

        def both(phone):
            phone.put("etc/river-lowbatt.conf", "LOWBATT_DRY=1\nLOWBATT_UV=3700000\n")
            phone.put("run/river-lowbatt.conf", "LOWBATT_DRY=0\n" + raised)
        self.check([OFF], "threshold=4300000 dry=0", v=4_100_000, setup=both)

    def test_bad_threshold_falls_back(self):
        for bad in ("4.3", "9000000", "365", "-3650000", "03650000", "$(reboot)"):
            self.check([], "threshold=3650000", setup=lambda p: p.put(
                "run/river-lowbatt.conf", f"LOWBATT_UV={bad}\n"))


class MeansTests(Base):
    """0.35 ohm, the gauge's means first and a single reading second, and the hard floor. Threshold 3.75 V, as on river."""

    def river(self, v, i, mean=None, second=None, usb="1310: 00\n"):
        for phone in self.phones():
            phone.put("etc/river-lowbatt.conf", "LOWBATT_UV=3750000\n")
            phone.session()
            phone.gauge(v=v, i=i, usb=usb)
            if mean:
                phone.means(*mean)
            if second:
                phone.gauge(**{"v": v, "i": i, **second}, where="second")
            yield phone

    def expect(self, off, *texts, **setup):
        for phone in self.river(**setup):
            out = phone.run("check")
            self.assertEqual(phone.off(), [OFF] if off else [], out)
            for text in texts:
                self.assertIn(text, out)
            self.soon = phone.soon()
            self.notes = len(phone.notices())

    # The readings of 2026-12-28 from the phone's log. The means were not logged: a mean that says the same as the reading stands in.
    def both_ways(self, off, first, second, *texts):
        second = dict(zip(("v", "i"), second))
        self.expect(off, *texts, v=first[0], i=first[1], second=second)
        self.expect(off, *texts, v=first[0], i=first[1], second=second, mean=first)

    def test_2026_12_28_half_full_under_load_stays_on(self):
        self.both_ways(False, (3_506_385, -951_843), (3_538_695, -860_443), "ok: V_est=3839530")
        self.assertEqual((self.soon, self.notes), (["start"], 0))       # within 0.10 V of the limit: looked at more often, no notice
        # the later reading alone, twice; and the one half an hour before
        self.both_ways(False, (3_538_695, -860_443), (3_538_695, -860_443), "ok: V_est=3839850")
        self.both_ways(False, (3_626_087, -788_879), (3_626_087, -788_879), "ok: V_est=3902194")
        self.assertEqual((self.soon, self.notes), ([], 0))

    def test_2026_12_28_low_switches_off(self):
        self.both_ways(True, (3_481_666, -693_512), (3_486_921, -648_193), "LOW: V_est=3724395", "second reading: LOW: V_est=3713788")
        # two minutes after the start that followed
        self.both_ways(True, (3_527_017, -623_627), (3_554_655, -495_453), "LOW: V_est=3745286", "second reading: LOW: V_est=3728063")

    def test_one_dip_is_not_enough(self):
        dip, fine = dict(v=3_500_000, i=-500_000), dict(v=3_650_000, i=-500_000)
        # the single reading dips, the means do not
        self.expect(False, "ok: V_est=3800000", "no notice yet: a check every 5 minutes", **dip, second=dip, mean=(3_625_000, -500_000))
        self.assertEqual((self.soon, self.notes), (["start"], 0))
        # the same with means far above the limits: only the dip starts the checks
        self.expect(False, "ok: V_est=3860000", **dip | dict(v=3_550_000, i=-550_000), second=dip, mean=(3_685_000, -500_000))
        self.assertEqual((self.soon, self.notes), (["start"], 0))
        # the means are low, the single reading is not: no switch-off, but the notice
        self.expect(False, "LOW: V_est=3745000", "second reading: ok", **fine, second=fine, mean=(3_570_000, -500_000))
        self.assertEqual((self.soon, self.notes), (["start"], 1))
        # no means, and only the first reading is low
        self.expect(False, "second reading: ok", **dip, second=fine)
        self.assertEqual((self.soon, self.notes), (["start"], 1))

    def test_second_reading_is_a_new_one(self):
        """The means stay the same for 30 s: read twice, they would confirm themselves."""
        for phone in self.river(v=3_900_000, i=0, mean=(3_700_000, 0)):
            self.assertIn("second reading: ok: V_est=3900000 V=3900000 I=0 USB=out", phone.run("check"))
            self.assertEqual(phone.off(), [])

    def test_wake_from_sleep(self):
        """The first means cover the sleep: hardly any current, so they are the voltage at rest."""
        self.expect(True, "LOW: V_est=3742749", v=3_550_000, i=-550_000, mean=(3_740_000, -7_857))
        self.expect(False, "ok: V_est=3782749", v=3_550_000, i=-600_000, mean=(3_780_000, -7_857))

    def test_means_that_cannot_be_trusted(self):
        low = dict(v=3_500_000, i=-500_000)            # 3.675 V at rest
        self.expect(True, "mean=none ", **low)
        for v, i, why in ((None, None, "none"), (3_800_000, None, "none"), (None, 0, "none"), ("", 0, "none"), ("abc", 0, "none"), (3_800_000, "-", "none"),
                          (0, 0, "implausible"), (2_499_999, 0, "implausible"), (5_000_001, 0, "implausible"), (3_800_000, -10_000_001, "implausible"),
                          (3_500_000, -9_900_000, "far"), (3_825_001, 0, "far"), (3_800_000, 1, "charging")):
            self.expect(True, f"{why} USB=out", "POWEROFF: battery low twice", **low, mean=(v, i))
        # 0.15 V above it is still believed; both readings are needed again without the means
        self.expect(False, "ok: V_est=3825000", **low, mean=(3_825_000, 0))
        self.expect(False, "second reading: ok", **low, second=dict(v=3_800_000), mean=(None, None))

    def test_old_means_are_found_out(self):
        """The driver's worker hangs: the same numbers for ever, from a time when the battery was fuller."""
        for phone in self.river(v=3_550_000, i=-500_000, mean=(3_800_000, -10_000)):
            self.assertIn("ok: V_est=3803500", phone.run("check"))
            self.assertEqual((phone.off(), phone.soon()), ([], ["start"]))
            phone.put("proc/uptime", "5059.9 1.0")
            self.assertIn("ok: V_est=3803500", phone.run("soon"))
            phone.put("proc/uptime", "5060.1 1.0")
            self.assertIn(",old USB=out", phone.run("status"))
            self.assertIn(",old USB=out", phone.run("soon"))
            self.assertEqual(phone.off(), [OFF])

    def test_new_means_are_not_old(self):
        for phone in self.river(v=3_550_000, i=-500_000, mean=(3_780_000, -10_000)):
            for up, mean in ((5000, (3_780_000, -10_000)), (5300, (3_780_000, -10_001)), (5600, (3_779_800, -10_001))):
                phone.put("proc/uptime", f"{up}.1 1.0")
                phone.means(*mean)
                self.assertNotIn(",old", phone.run("check"))
                self.assertEqual(phone.off(), [])

    def test_means_that_cannot_be_noted_are_not_used(self):
        for phone in self.river(v=3_550_000, i=-500_000, mean=(3_780_000, -10_000)):
            phone.put("run/river-lowbatt", "a file: nothing can be created below it")
            self.assertIn("no-note", phone.run("check", errors=True))
            self.assertEqual(phone.off(), [OFF])
        for note in ("3780000 -10000\n", "3780000 -10000 5000x\n"):      # damaged: no time in it
            for phone in self.river(v=3_550_000, i=-500_000, mean=(3_780_000, -10_000)):
                phone.put("run/river-lowbatt/mean", note)
                self.assertIn(",old", phone.run("check"))
                self.assertEqual(phone.off(), [OFF])

    def test_status_notes_no_means(self):
        for phone in self.river(v=3_900_000, i=0, mean=(3_900_000, 0)):
            self.assertIn("ok: V_est=3900000 V=3900000 I=0 mean=3900000/0 USB=out threshold=3750000 dry=0", phone.run("status"))
            self.assertFalse((phone.base / "run/river-lowbatt").exists())

    def test_hard_floor(self):
        under, at = dict(v=3_349_999, i=-1_500_000), dict(v=3_350_000, i=-1_500_000)     # 3.87 V at rest by the formula
        for mean in (None, (3_400_000, -1_400_000), (3_850_000, 0)):
            self.expect(True, "LOW, below the floor: V_est=", "POWEROFF: battery below the floor twice", **under, mean=mean)
            self.expect(False, "ok: V_est=", **at, mean=mean)
            self.expect(False, "second reading: ok", **under, second=at, mean=mean)
            self.expect(False, "ok: V_est=", **at, second=under, mean=mean)
        self.expect(False, "second reading: ok", **under, second=dict(v=3_650_000))
        self.assertEqual((self.soon, self.notes), (["start"], 0))

    def test_closer_checks_start_before_the_notice(self):
        """From 0.10 V above the limit, or measured below 3.45 V: half an hour of heavy use can take more than the notice's 0.04 V."""
        for v, i, soon in ((3_849_999, 0, ["start"]), (3_850_000, 0, []), (3_515_000, -800_000, ["start"]),
                           (3_350_000, -1_500_000, ["start"]), (3_449_999, -1_500_000, ["start"]), (3_450_000, -1_500_000, [])):
            self.expect(False, "ok: V_est=", v=v, i=i)
            self.assertEqual((self.soon, self.notes), (soon, 0), (v, i))

    def test_hard_floor_only_if_certain(self):
        under = dict(v=3_300_000, i=-1_500_000)
        self.expect(False, "USB present", **under, usb=IN)
        self.expect(False, "USB unknown", **under, usb="1310: XX\n")
        self.expect(False, "charging", v=3_300_000, i=1)
        self.expect(False, "read failed", v=3_300_000, i=None)
        self.expect(False, "not plausible", v=2_499_999, i=0)
        for later, text in ((dict(usb=IN), "USB present"), (dict(usb="1310: XX\n"), "USB unknown"), (dict(i=1), "charging"), (dict(i=""), "read failed")):
            self.expect(False, f"second reading: {'' if 'read' in text else 'low, '}{text}", **under, second=later)

    def test_floor_once_and_estimate_once_are_not_twice(self):
        self.expect(False, "not twice by the same rule", v=3_300_000, i=-1_500_000, second=dict(v=3_500_000, i=0))
        self.assertEqual((self.soon, self.notes), (["start"], 1))
        self.expect(False, "not twice by the same rule", v=3_500_000, i=0, second=dict(v=3_300_000, i=-1_500_000))

    def test_second_reading_that_fails_still_leads_to_checks(self):
        self.expect(False, "second reading: read failed", v=3_500_000, i=-500_000, second=dict(v=""))
        self.assertEqual((self.soon, self.notes), (["start"], 1))


class NoticeTests(Base):
    """Silent notices: once when low, and 30 s to plug in before a power-off with the screen on."""
    BELOW = 3_689_999      # threshold 3.65 V in the script itself, plus 0.04 V

    def ready(self, lit=True, **gauge):
        for phone in self.phones():
            phone.session(lit)
            phone.gauge(**{"i": 0, **gauge})
            yield phone

    def silent(self, phone):
        for a in phone.notices():
            self.assertIn(" -h string:x-phosh-fb-profile:none ", a)
            self.assertNotIn("suppress-sound", a)      # Phosh would turn "none" into "quiet"
            self.assertNotIn("sound-", a)
            self.assertNotIn("category", a)

    def test_low_once_until_a_cable_was_in(self):
        for phone in self.ready(v=self.BELOW):
            self.assertIn("notice: battery low", phone.run("check"))
            self.assertEqual((len(phone.notices()), phone.actions.count("blocker")), (1, 1))
            self.assertIn("Battery low", phone.notices()[0])
            self.assertIn("unix:path=", phone.notices()[0])
            self.silent(phone)
            self.assertEqual((phone.soon(), phone.off()), (["start"], []))
            for verb in ("check", "soon"):
                phone.run(verb)
                self.assertEqual((phone.notices(), phone.soon()), ([], ["start"]))
            phone.gauge(v=self.BELOW, i=0, usb=IN)
            phone.run("soon")
            self.assertEqual((phone.notices(), phone.soon()), ([], ["stop"]))
            phone.gauge(v=self.BELOW, i=0)
            phone.run("check")
            self.assertEqual(len(phone.notices()), 1)

    def test_not_above_it_and_not_unless_certain(self):
        for gauge in (dict(v=self.BELOW + 1), dict(v=self.BELOW, usb=None), dict(v=None), dict(v=0), dict(v=self.BELOW, usb=IN)):
            for phone in self.ready(**gauge):
                phone.run("check")
                self.assertEqual((phone.notices(), "start" in phone.soon()), ([], gauge == dict(v=self.BELOW + 1)), gauge)

    def test_a_notice_that_failed_comes_again(self):
        for phone in self.ready(v=self.BELOW):
            phone.put("no-notice", "")
            self.assertIn("notice not shown", phone.run("check"))
            self.assertEqual(phone.soon(), ["start"])
            (phone.base / "no-notice").unlink()
            phone.run("soon")
            self.assertEqual(len(phone.notices()), 1)

    def test_countdown_then_off(self):
        for phone in self.ready(v=3_500_000):
            out = phone.run("check")
            self.assertEqual(phone.off(), [OFF], out)
            self.assertEqual(len(phone.notices()), 1)
            self.assertIn("Switching off in 30 seconds", phone.notices()[0])
            self.silent(phone)
            self.assertEqual((phone.actions.count("systemd-inhibit"), phone.actions.count("sleep"), phone.actions.count("blocker")), (1, 15, 1))
            self.assertLess(phone.actions.index(phone.notices()[0]), phone.actions.index(OFF))

    def test_a_slow_countdown_ends_by_the_clock(self):
        for phone in self.ready(v=3_500_000):
            phone.put("after-3/proc/uptime", "5030.42 1.0")
            phone.run("check")
            self.assertEqual((phone.off(), phone.actions.count("sleep")), ([OFF], 2))

    def test_plugging_in_stops_it(self):
        for wait in (2, 9, 16):
            for phone in self.ready(v=3_500_000):
                phone.gauge(v=3_500_000, i=0, usb=IN, where=f"after-{wait}")
                self.assertIn("no power-off: USB in", phone.run("check"))
                self.assertEqual((phone.off(), len(phone.notices())), ([], 2))
                self.assertIn("Switch-off stopped", phone.notices()[1])
                self.silent(phone)
                self.assertEqual((phone.actions.count("sleep"), phone.soon()), (wait - 1, ["stop"]))
                self.assertFalse((phone.base / "run/river-lowbatt/told").exists())
                self.assertFalse((phone.base / "run/river-lowbatt/poweroff").exists())

    def test_unknown_cable_at_the_end_is_no_power_off(self):
        for phone in self.ready(v=3_500_000):
            phone.gauge(v=3_500_000, i=0, usb="1310: XX\n", where="after-5")
            self.assertIn("no power-off: USB unknown", phone.run("check"))
            self.assertEqual((phone.off(), phone.soon()), ([], ["start"]))

    def test_hold_in_the_countdown(self):
        for phone in self.ready(v=3_500_000):
            phone.put("after-4/run/river-lowbatt.hold", "late")
            self.assertIn("stand down", phone.run("check"))
            self.assertEqual(phone.off(), [])

    def test_no_countdown_without_somebody_to_see_it(self):
        def dark(p): p.put("sys/class/backlight/panel/bl_power", "4")
        def no_light(p): (p.base / "sys/class/backlight/panel/bl_power").unlink()
        def no_session(p): (p.base / "run/user/10000/bus").unlink()
        def failed(p): p.put("no-notice", "")
        for change, tried in ((dark, 0), (no_light, 0), (no_session, 0), (failed, 1)):
            for phone in self.ready(v=3_500_000):
                change(phone)
                phone.run("check")
                self.assertEqual((phone.off(), len(phone.notices()), phone.actions.count("sleep")), ([OFF], tried, 0), change)

    def test_system_accounts_get_none(self):
        for phone in self.phones():
            phone.put("run/user/0/bus", "")
            phone.put("run/user/113/bus", "")
            phone.gauge(v=self.BELOW, i=0)
            self.assertIn("notice not shown", phone.run("check"))
            self.assertEqual(phone.notices(), [])

    def test_check_in_between_leaves_the_main_one_alone(self):
        for phone in self.ready(v=3_500_000):
            phone.run("soon")
            self.assertEqual(phone.off(), [OFF])
            self.assertFalse((phone.base / "run/river-lowbatt/started").exists())
            for state in ("activating", "active", "deactivating"):
                phone.put("main", state)
                self.assertIn("main check runs", phone.run("soon"))
                self.assertEqual(phone.actions, [])
            self.assertTrue((phone.base / "run/river-lowbatt/poweroff").exists())

    def test_a_dry_run_shows_everything_but_stays_on(self):
        for phone in self.ready(v=3_500_000):
            phone.put("run/river-lowbatt.conf", "LOWBATT_DRY=1\n")
            self.assertIn("DRY RUN: would power off", phone.run("check"))
            self.assertEqual((phone.off(), len(phone.notices())), ([], 1))

    def test_a_hanging_notice_is_cut_off(self):
        """The real timeout, with a program that never ends and ignores the first signal."""
        source = SCRIPT.read_text()
        tell = source[source.index("tell() {"):source.index("\nscreen_on() {")]
        for shell in SHELLS:
            with tempfile.TemporaryDirectory() as directory:
                base = Path(directory)
                (base / "user/10000").mkdir(parents=True)
                (base / "user/10000/bus").write_text("")
                (base / "bin").mkdir()
                (base / "bin/runuser").write_text("#!/bin/sh\ntrap '' TERM\nwhile :; do sleep 1; done\n")
                (base / "bin/runuser").chmod(0o755)
                start = time.monotonic()
                result = subprocess.run([*shell, "-c", f"RUN={base}\n{tell}\ntell normal a b"], timeout=20,
                                        env={"PATH": f"{base}/bin:/usr/bin:/bin"})
                self.assertEqual(result.returncode, 1)
                self.assertLess(time.monotonic() - start, 7)


class ResleepTests(Base):
    """A check, the note of systemd-suspend.service, then the sleep unit."""

    def resleep(self, expected, text, setup=None, resumed=5000, alarms=8, keys=3, during=None):
        for phone in self.phones():
            if resumed is not None:
                phone.run("suspending")
                phone.put("proc/interrupts", INTERRUPTS.format(keys=keys, alarms=alarms))
                if during:
                    during(phone)
                phone.put("proc/uptime", f"{resumed}.10 1.00")
                phone.run("resumed")
                phone.put("proc/uptime", "5000.42 100.00")
            phone.run("check")
            if setup:
                setup(phone)
            out = phone.run("resleep")
            self.assertEqual(phone.actions, expected, out)
            self.assertIn(text, out)

    def test_own_wake_suspends_again(self):
        self.resleep([SUSPEND], "own wake (alarm interrupts 7 to 8)")
        self.resleep([SUSPEND], "own wake", resumed=4997)
        self.resleep([SUSPEND], "own wake", resumed=5002)   # noted after the check began

    def test_awake_phone_stays_awake(self):
        self.resleep([], "already awake", resumed=4996)
        self.resleep([], "already awake", resumed=5011)
        self.resleep([], "no suspend ended", resumed=None)

    def test_key_wake_stays_awake(self):
        self.resleep([], "not woken by the alarm", alarms=7, keys=4)
        self.resleep([], "key pressed", keys=4)   # both in the same seconds

    def test_other_wake_stays_awake(self):
        self.resleep([], "not woken by the alarm", alarms=7)

    def test_unknown_interrupts_stay_awake(self):
        self.resleep([], "interrupts unknown", during=lambda p: p.put("proc/interrupts", ""))
        self.resleep([], "interrupts unknown",
                     lambda p: (p.base / "run/river-lowbatt/before").unlink())

    def test_failed_suspend_leaves_no_old_resume(self):
        self.resleep([], "no suspend ended", lambda p: p.run("suspending"))

    def test_key_after_the_wake_stays_awake(self):
        self.resleep([], "key pressed",
                     lambda p: p.put("proc/interrupts", INTERRUPTS.format(keys=4, alarms=8)))

    def test_other_reasons_to_stay_awake(self):
        for name, text, reason in (
                ("run/river-lowbatt.hold", "x", "stand down"),
                ("battguard", "", "stand down"),
                ("timer", "running", "timer not waiting"),
                ("timer", "dead", "timer not waiting"),
                ("inhibited", 's "sleep:idle"', "sleep is inhibited"),
                ("no-logind", "", "inhibitors unknown"),
                ("run/river-lowbatt/poweroff", "", "powering off")):
            self.resleep([], reason, lambda p: p.put(name, text))

    def test_cable_in_leaves_the_phone_to_river_usb_awake(self):
        def cable(running, **gauge):
            def setup(phone):
                phone.gauge(usb=IN, **gauge)
                if running:
                    phone.put("usb-awake", "")
            return setup
        self.resleep([], "river-usb-awake keeps the phone awake", cable(True))
        self.resleep([], "river-usb-awake keeps the phone awake", cable(True, v=3_700_000))
        # below its floor, or with an unreadable gauge, it lets the phone sleep
        self.resleep([SUSPEND], "own wake", cable(True, v=3_699_999))
        self.resleep([SUSPEND], "own wake", cable(True, v=""))
        # without it nothing would put the phone back to sleep
        self.resleep([SUSPEND], "own wake", cable(False))

    def test_unknown_plug_in_bit_does_not_keep_the_phone_awake(self):
        def setup(phone):
            phone.put("usb-awake", "")
            phone.register(None)
        self.resleep([SUSPEND], "own wake", setup)

    def test_blocker_of_river_usb_awake_counts_without_the_bit(self):
        self.resleep([], "sleep is inhibited", lambda p: p.put("inhibited", 's "sleep"'))

    def test_dry_run_does_not_suspend(self):
        self.resleep([], "DRY RUN: would suspend",
                     lambda p: p.put("etc/river-lowbatt.conf", "LOWBATT_DRY=1\n"))

    def test_refused_suspend_is_tried_three_times(self):
        self.resleep([SUSPEND, "sleep", SUSPEND, "sleep", SUSPEND], "refused three times", lambda p: p.put("no-suspend", ""))


class HoldTests(Base):
    def test_hold_and_release(self):
        for phone in self.phones():
            phone.run("hold", "record", "7")
            self.assertEqual(phone.actions,
                             ["systemctl stop river-lowbatt.timer river-lowbatt-soon.timer river-lowbatt.service river-lowbatt-soon.service"])
            phone.gauge(v=3_500_000)
            self.assertIn("stand down: hold file: record 7", phone.run("check"))
            self.assertIn("standing down", phone.run("status"))
            phone.run("release")
            self.assertEqual(phone.actions, ["systemctl start river-lowbatt.timer"])
            phone.run("check")
            self.assertEqual(phone.off(), [OFF])

    def test_status_changes_nothing(self):
        for phone in self.phones():
            phone.gauge(v=3_500_000)
            self.assertIn("LOW", phone.run("status"))
            self.assertEqual(phone.actions, [])
            self.assertFalse((phone.base / "run/river-lowbatt").exists())


class UnitTests(unittest.TestCase):
    def text(self, name):
        return (UNITS / name).read_text()

    def test_timing(self):
        timer = self.text("river-lowbatt.timer")
        self.assertIn("OnUnitInactiveSec=30min", timer)
        self.assertIn("WakeSystem=yes", timer)
        self.assertEqual(re.findall(r"TimeoutStartSec=(\d+)", self.text("river-lowbatt.service")),
                         re.findall(r"TimeoutStartSec=(\d+)", self.text("river-lowbatt-soon.service")))
        limits = [int(n) for unit in ("river-lowbatt.service", "river-lowbatt-sleep.service")
                  for n in re.findall(r"^Timeout(?:Start|Stop)Sec=(\d+)$", self.text(unit), re.M)]
        self.assertEqual(len(limits), 4)
        self.assertLessEqual(sum(limits), 120)
        soon = self.text("river-lowbatt-soon.timer")
        self.assertIn("OnUnitInactiveSec=5min", soon)
        self.assertNotRegex(soon, r"(?m)^(WakeSystem|\[Install\])")
        self.assertNotRegex(self.text("river-lowbatt-soon.service"), r"(?m)^On(Success|Failure)")

    def test_every_limit_in_a_check_fits_into_the_unit(self):
        """Every command uses its whole time limit, the sleep blocker fails late, the power-off is refused."""
        for shell in SHELLS:
            with tempfile.TemporaryDirectory() as directory:
                phone = Phone(shell, directory)
                phone.session(lit=False)       # the countdown goes by the clock: added below
                phone.gauge(v=3_500_000, i=0)
                phone.means(3_500_000, 0)
                phone.put("no-poweroff", "")
                phone.run("soon")
                self.assertEqual(phone.off(), [OFF, FORCE])
                limits = [int(n) for n in (phone.base / "limits").read_text().split()]
                spent = sum(limits) + 5                     # sleep GAP after a blocker that failed at its limit
                spent += 4 + (30 + 2 + 2) + 4               # notice, 30 s and one round more, notice
                self.assertGreater(spent, 80)
                self.assertLess(spent, int(re.search(r"TimeoutStartSec=(\d+)", self.text("river-lowbatt-soon.service")).group(1)) - 5)

    def test_agrees_with_river_usb_awake(self):
        guard, awake = SCRIPT.read_text(), AWAKE.read_text()
        floor = re.search(r"^AWAKE_FLOOR=(\d+)", guard, re.M).group(1)
        self.assertIn(f"\nFLOOR_UV={floor}\n", awake)
        self.assertGreater(int(floor), int(re.search(r"^DEF_UV=(\d+)", guard, re.M).group(1)))
        for text in ("/kernel/debug/regmap/0-02/registers", "bs=9 skip=$((0x1310)) count=1"):
            self.assertIn(text, guard)
            self.assertIn(text, awake)
        self.assertIn("--unit=river-usb-awake ", awake)

    def test_sleep_unit_follows_every_end_of_the_check(self):
        unit = self.text("river-lowbatt.service")
        for key in ("OnSuccess", "OnFailure"):
            self.assertIn(f"\n{key}=river-lowbatt-sleep.service\n", unit)
        self.assertNotRegex(unit, r"(?m)^(Condition|Assert)")

    def test_sleep_unit_waits_for_the_end_of_the_suspend(self):
        self.assertIn("\nAfter=systemd-suspend.service\n", self.text("river-lowbatt-sleep.service"))
        drop_in = self.text("suspend-resumed.conf")
        self.assertIn("ExecStartPre=-timeout 3 /usr/local/sbin/river-lowbatt suspending", drop_in)
        self.assertIn("ExecStartPost=-timeout 3 /usr/local/sbin/river-lowbatt resumed", drop_in)


class TrialTests(unittest.TestCase):
    """river-lowbatt-trial.sh, the copy under /run for the trial on the phone."""
    ROOTS = "RUN=/run ETC=/etc USR=/usr\n"

    def run_trial(self, shell, base, *args, code=0):
        source = TRIAL.read_text()
        self.assertEqual(source.count(self.ROOTS), 1)
        mocks = (f"T='{base}'\nRUN=$T/run ETC=$T/etc USR=$T/usr FROM=$T/from\n"
                 'systemctl() { echo "systemctl $*" >> "$T/calls"; '
                 '[ "$1" != show ] || cat "$T/timer"; }\n'
                 'timeout() { shift; "$@"; }\n'
                 'busctl() { [ ! -e "$T/no-logind" ] && cat "$T/inhibited"; }\n')
        # a hyphen in a function name is a syntax error in dash
        source = source.replace(self.ROOTS, mocks).replace("systemd-run ", "echo RUN ")
        result = subprocess.run([*shell, "-s", "--", *args], input=source, text=True,
                                capture_output=True, timeout=20)
        self.assertEqual(result.returncode, code, result)
        return result.stdout + result.stderr

    def trials(self):
        for shell in SHELLS:
            with tempfile.TemporaryDirectory() as directory:
                base = Path(directory)
                for name in ("run", "etc", "usr", "from"):
                    (base / name).mkdir()
                for source in (SCRIPT, *UNITS.iterdir()):
                    (base / "from" / source.name).write_text(source.read_text())
                (base / "timer").write_text("dead\n")
                (base / "inhibited").write_text('s "handle-power-key"\n')
                yield shell, base

    def test_setup_is_dry_and_undo_leaves_nothing(self):
        for shell, base in self.trials():
            self.run_trial(shell, base, "setup")
            self.assertEqual((base / "run/river-lowbatt.conf").read_text(),
                             "LOWBATT_DRY=1\nLOWBATT_UV=3650000\n")
            self.assertEqual((base / "run/river-lowbatt-trial/river-lowbatt").read_text(),
                             SCRIPT.read_text())
            units = [x for x in (base / "run/systemd/system").rglob("*") if x.is_file()]
            self.assertEqual(len(units), 4)
            text = "".join(x.read_text() for x in units)
            self.assertNotIn("/usr/local", text)
            self.assertEqual(text.count("/bin/sh /run/river-lowbatt-trial/river-lowbatt "), 4)
            self.assertIn("\nOnUnitInactiveSec=3min\n", text)
            self.assertEqual((base / "calls").read_text(), "systemctl daemon-reload\n")
            self.run_trial(shell, base, "undo")
            self.assertEqual([x for x in (base / "run").rglob("*") if x.is_file()], [])

    def test_refusals(self):
        for shell, base in self.trials():
            self.assertIn("not armed", self.run_trial(shell, base, "sleep", code=1))
            (base / "timer").write_text("waiting\n")
            out = self.run_trial(shell, base, "sleep")
            self.assertIn("RUN --quiet --on-active=3 --timer-property=AccuracySec=1s ", out)
            self.assertIn("systemctl suspend", out)
            for bad in (("2", "4300000"), ("0", "430000"), ("0", "")):
                self.run_trial(shell, base, "conf", *bad, code=1)
            self.assertFalse((base / "run/river-lowbatt.conf").exists())
            self.run_trial(shell, base, "conf", "0", "4300000")
            self.assertEqual((base / "run/river-lowbatt.conf").read_text(),
                             "LOWBATT_DRY=0\nLOWBATT_UV=4300000\n")
            (base / "usr/local/sbin").mkdir(parents=True)
            (base / "usr/local/sbin/river-lowbatt").write_text("x")
            self.assertIn("installed", self.run_trial(shell, base, "setup", code=1))

    def test_sleep_refuses_while_a_sleep_blocker_is_held(self):
        for shell, base in self.trials():
            (base / "timer").write_text("waiting\n")
            (base / "inhibited").write_text('s "sleep:handle-power-key"\n')
            out = self.run_trial(shell, base, "sleep", code=1)
            self.assertIn("sleep blocker is held", out)
            self.assertNotIn("RUN", out)
            (base / "inhibited").write_text('s "handle-power-key"\n')
            (base / "no-logind").write_text("")
            out = self.run_trial(shell, base, "sleep", code=1)
            self.assertIn("cannot read the sleep blockers", out)
            self.assertNotIn("RUN", out)

    def test_a_suspend_refused_later_reaches_the_log(self):
        """The suspend runs detached: its refusal must show under the guard's log name."""
        for shell, base in self.trials():
            (base / "timer").write_text("waiting\n")
            out = self.run_trial(shell, base, "sleep")
            self.assertIn("-p SyslogIdentifier=river-lowbatt ", out)
            command = re.search(r"sh -c (.*)", out).group(1)
            for code, seen in ((0, False), (1, True)):
                result = subprocess.run([*shell, "-c", f"systemctl() {{ return {code}; }}\n{command}"],
                                        text=True, capture_output=True, timeout=20)
                self.assertEqual("trial suspend refused" in result.stdout, seen, result)

    def test_dry_run_says_that_it_does_not_protect(self):
        for shell, base in self.trials():
            for args in (("setup",), ("conf", "1", "3650000")):
                self.assertIn("does not protect the battery", self.run_trial(shell, base, *args))
            self.assertNotIn("protect", self.run_trial(shell, base, "conf", "0", "3650000"))


class PageTests(unittest.TestCase):
    """The order of the commands on the trial page, where a wrong order can empty the battery."""

    def setUp(self):
        self.page = PAGE.read_text()

    def section(self, start, end=None):
        text = self.page[self.page.index(start):]
        return text[:text.index(end, 1)] if end else text

    def test_part_1_ends_without_a_dry_copy(self):
        part = self.section("## Part 1", "## Part 2")
        self.assertGreater(part.rfind('R "$T undo"'), part.rfind('R "$T sleep"'))
        self.assertGreater(part.rfind("systemd-run --unit=river-usb-awake"), part.rfind('R "$T undo"'))
        part = self.section("## Part 2")
        self.assertLess(part.index('R "$T setup"'), part.index('R "$T conf'))
        self.assertLess(part.index("systemctl start river-lowbatt.timer"), part.index('R "$T conf'))

    def test_pc_off_check_runs_a_guard_that_protects(self):
        part = self.section("## Separate check: PC switched off")
        modes = re.findall(r"\$T conf (\d \d+)", part)
        self.assertEqual(modes, ["0 3650000"])
        order = [part.index(x) for x in ('$T conf 0', "stop river-usb-awake", '$T sleep', '$T undo')]
        self.assertEqual(order, sorted(order))
        self.assertIn("3.80 V", part)

    def test_wait_between_the_last_pull_and_the_suspend(self):
        # river-usb-awake can keep its blocker for one round after the cable is out
        every = int(re.search(r"EVERY_S:-(\d+)", AWAKE.read_text()).group(1))
        step = self.section("\n6. ", "\n7. ")
        self.assertGreater(int(re.findall(r"[Ww]ait \**(\d+) s", step)[-1]), every)
        self.assertGreater(step.rfind("ait "), step.rfind("Pull it out"))

    def test_time_of_part_2_covers_its_waits(self):
        part = self.section("## Part 2", "## Separate check")
        seconds = sum(int(n) * (60 if unit == "min" else 1) for n, unit in
                      re.findall(r"\*\*(\d+) (min|s)\*\*", part))
        stated = re.search(r"written waits add up to about (\d+) minutes; plan for (\d+)", part)
        self.assertLess(abs(int(stated.group(1)) - seconds / 60), 1)
        self.assertGreaterEqual(int(stated.group(2)), int(stated.group(1)) + 10)
        self.assertIn(f"about {stated.group(2)} minutes", part.splitlines()[0])

    def test_checksums(self):
        for path in (SCRIPT, TRIAL):
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            self.assertTrue(f"{digest}  {path.name}" in self.page, f"{path.name} is now {digest}")


if __name__ == "__main__":
    unittest.main()
