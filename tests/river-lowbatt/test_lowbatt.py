#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Exercise River's low-battery guard under dash and BusyBox sh, with fixtures and mocks.

No phone and no system call: /sys, /proc, /run and /etc point at a temporary folder, and
systemctl, busctl, systemd-inhibit, sync and sleep are replaced by recorders.
"""
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "scripts/river-lowbatt.sh"
UNITS = REPO / "devices/river/fixes/lowbatt"
SHELLS = (["dash"], ["busybox", "sh"])
ROOTS = "SYS=/sys PROC=/proc RUN=/run ETC=/etc\n"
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
    shift
    # a function name with a hyphen is a syntax error in dash
    case $1 in systemd-inhibit) inhibit_mock ;; *) "$@" ;; esac
}
sync() { act sync; }
sleep() { second; }
second() { [ ! -d "$T/second" ] || cp -r "$T/second/." "$T/"; }
inhibit_mock() { act systemd-inhibit; second; [ ! -e "$T/no-inhibit" ]; }
busctl() { [ ! -e "$T/no-logind" ] && cat "$T/inhibited"; }
systemctl() {
    case "$*" in
    "is-active --quiet river-battguard.service") [ -e "$T/battguard" ]; return ;;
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

    def gauge(self, v=4_000_000, i=-100_000, usb=0, where=""):
        for name, value in (
                ("sys/class/power_supply/qcom-qg/voltage_now", v),
                ("sys/class/power_supply/qcom-qg/current_now", i),
                ("sys/bus/iio/devices/iio:device0/in_voltage_usb_in_v_div_16_input", usb)):
            if value is None:
                (self.base / where / name).unlink(missing_ok=True)
            else:
                self.put(Path(where) / name, value)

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
            self.assertIn("ok: V_est=4025000", phone.run("check"))
            self.assertEqual(phone.actions, [])

    def test_low_twice_powers_off_after_sync(self):
        for phone in self.phones():
            phone.gauge(v=3_600_000)
            out = phone.run("check")
            self.assertEqual(sorted(phone.actions), ["sync", OFF, "systemd-inhibit"])
            self.assertIn("second reading: LOW", out)

    def test_estimate_and_boundary(self):
        # 3.60 V at 200 mA is 3.65 V at rest: not below the threshold
        self.check([], "ok: V_est=3650000", v=3_600_000, i=-200_000)
        self.check([OFF], "LOW: V_est=3649999", v=3_599_999, i=-200_000)

    def test_low_once_is_not_enough(self):
        self.check([], "second reading: ok", v=3_600_000,
                   setup=lambda p: p.gauge(v=3_700_000, where="second"))

    def test_usb_or_charging_prevents_power_off(self):
        self.check([], "USB present", v=3_500_000, usb=5_000_000)
        self.check([], "USB present", v=3_500_000, usb=4_500_000)
        self.check([], "USB unknown", v=3_500_000, usb=None)
        self.check([], "USB unknown", v=3_500_000, usb="")
        self.check([], "charging", v=3_500_000, i=100_000)
        self.check([OFF], "LOW", v=3_500_000, i=0)

    def test_usb_plugged_between_readings(self):
        self.check([], "second reading: low, USB present", v=3_500_000,
                   setup=lambda p: p.gauge(v=3_500_000, usb=5_000_000, where="second"))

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
        self.check([], "USB present", v=4_100_000, usb=5_000_000,
                   setup=lambda p: p.put("run/river-lowbatt.conf", raised))

        def both(phone):
            phone.put("etc/river-lowbatt.conf", "LOWBATT_DRY=1\nLOWBATT_UV=3700000\n")
            phone.put("run/river-lowbatt.conf", "LOWBATT_DRY=0\n" + raised)
        self.check([OFF], "threshold=4300000 dry=0", v=4_100_000, setup=both)

    def test_bad_threshold_falls_back(self):
        for bad in ("4.3", "9000000", "365", "-3650000", "03650000", "$(reboot)"):
            self.check([], "threshold=3650000", setup=lambda p: p.put(
                "run/river-lowbatt.conf", f"LOWBATT_UV={bad}\n"))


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
        self.resleep([], "USB present", lambda p: p.gauge(usb=5_000_000))

    def test_dry_run_does_not_suspend(self):
        self.resleep([], "DRY RUN: would suspend",
                     lambda p: p.put("etc/river-lowbatt.conf", "LOWBATT_DRY=1\n"))

    def test_refused_suspend_is_tried_three_times(self):
        self.resleep([SUSPEND] * 3, "refused three times", lambda p: p.put("no-suspend", ""))


class HoldTests(Base):
    def test_hold_and_release(self):
        for phone in self.phones():
            phone.run("hold", "record", "7")
            self.assertEqual(phone.actions,
                             ["systemctl stop river-lowbatt.timer river-lowbatt.service"])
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
        limits = [int(n) for unit in ("river-lowbatt.service", "river-lowbatt-sleep.service")
                  for n in re.findall(r"^Timeout(?:Start|Stop)Sec=(\d+)$", self.text(unit), re.M)]
        self.assertEqual(len(limits), 4)
        self.assertLessEqual(sum(limits), 30)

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


if __name__ == "__main__":
    unittest.main()
