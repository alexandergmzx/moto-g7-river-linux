#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""devices/river/fixes/charge/river-charge.py against a made-up phone (sim.py). Contacts no phone.

Every error path must end in "not charging": Case.after() checks charge enable after each test.
"""
import errno
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest import mock

from sim import Sim, ocv, rc


def higher_ceiling(uv=4_210_000):
    """For the version with one set of numbers, and for the one with a set for each voltage setting."""
    if hasattr(rc, "SETS"):
        return mock.patch.dict(rc.SETS, {0x3C: rc.SETS[0x3C]._replace(ceiling=uv)})
    return mock.patch.object(rc, "CEILING_UV", uv)


class Case(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp(prefix="river-charge-"))
        self.addCleanup(shutil.rmtree, self.t, ignore_errors=True)
        self.log = []
        patch = mock.patch.object(rc, "say", self.log.append)
        patch.start()
        self.addCleanup(patch.stop)
        # the simulated phone needs no real disk barrier
        patch = mock.patch.object(rc.os, "fsync", lambda fd: None)
        patch.start()
        self.addCleanup(patch.stop)

    def phone(self, **kw):
        self.p = Sim(self.t, **kw)
        self.c = rc.Controller(self.p)
        self.c.begin()
        return self.p

    def go(self, seconds):
        end = self.p.t + seconds
        while self.p.t < end:
            self.c.round()
            self.p.sleep(rc.ROUND_S)

    def charging(self, **kw):
        self.phone(**kw)
        self.go(200)
        self.assertEqual((self.c.state, self.p.enable), ("charging", 1), self.log)
        return self.p

    def until(self, state, limit):
        end = self.p.t + limit
        while self.c.state != state and self.p.t < end:
            self.go(rc.ROUND_S)
        self.assertEqual(self.c.state, state, self.log)

    def fault_blocks(self, word):
        """Off, on disk, and off for good: a replug, a new program and waiting do not end it."""
        self.assertEqual(self.p.enable, 0)
        self.assertIn(word, (self.p.keep / "faults").read_text())
        starts = len(self.p.starts)
        self.p.broken.clear(); self.p.chip = self.p.confirm_error = self.p.frozen = None
        self.p.latched = 0              # even with the driver loaded again
        self.p.temp, self.p.load_ua, self.p.host = 270, 0, "awake"
        self.p.cable = False; self.p.show(); self.go(60)
        self.p.cable = True; self.p.show(); self.go(900)
        self.c = rc.Controller(self.p); self.c.begin(); self.go(900)
        self.assertEqual((self.c.state, len(self.p.starts), self.p.enable), ("fault", starts, 0))
        rc.faults(self.p, clear=True)
        self.go(400)
        self.assertGreater(len(self.p.starts), starts)


class Normal(Case):
    def test_whole_charge_and_resume(self):
        self.phone(percent=50)
        self.until("hold", 6 * 3600)
        self.assertEqual(self.p.enable, 0)
        self.assertTrue(75.5 <= self.p.percent <= 80.5, self.p.percent)
        self.assertLess(self.p.max_uv, 4201000)
        self.assertFalse(self.p.blocked)        # the phone may sleep while holding
        self.assertIn("while charging", self.c.last_end)        # the ceiling came first
        self.assertLess(self.p.max_uv, 4195000)
        self.assertGreater(len(self.p.starts), 1)   # paused to measure
        n = len(self.p.starts)
        self.go(3600)
        self.assertEqual(len(self.p.starts), n)     # stays off while the battery is high enough
        self.p.percent = 71.0; self.p.slow_uv = 0
        self.go(3600)
        self.assertEqual(len(self.p.starts), n)     # no small top-ups
        self.p.percent = 69.5
        self.go(300)
        self.assertEqual((len(self.p.starts), self.p.enable), (n + 1, 1))
        self.assertFalse((self.p.keep / "faults").exists())

    def test_settling_battery_starts_no_new_charge(self):
        """River, 2026-12-24: 4.090 V two minutes after the end, 4.079 V after eleven, and still falling."""
        p = self.phone(percent=70)
        self.until("hold", 6 * 3600)
        n = len(p.starts)
        for uv in (4_085_000, 4_079_000, 4_070_000, 4_055_000, 4_035_000):
            p.percent, p.slow_uv = 70, uv - ocv(70)
            self.go(120)
            self.assertEqual((self.c.state, len(p.starts)), ("hold", n), uv)

    def test_found_charged_then_settling(self):
        p = self.phone(percent=76)
        self.go(300)
        self.assertEqual(self.c.state, "hold")
        p.percent = 73; self.go(600)
        self.assertEqual(p.starts, [])

    def test_replug_and_pause_go_on_below_resume(self):
        p = self.phone(percent=76)
        self.go(300)
        p.percent = 73
        p.cable = False; p.show(); self.go(30)
        p.cable = True; p.show(); self.go(300)
        self.assertEqual((len(p.starts), p.enable), (1, 1))     # a new plug-in counts as a new wish to charge
        self.c.end("pause to measure the voltage at rest")
        self.go(400)
        self.assertEqual((len(p.starts), p.enable), (2, 1))     # between AGAIN_UV and RESUME_UV

    def test_one_charge_that_rests_below_resume_at_once(self):
        """An old battery: the first rest reading after the end is already below RESUME_UV."""
        p = self.phone(percent=73)
        p.ohm = 0.42
        self.until("hold", 3 * 3600)
        self.assertIn("while charging", self.c.last_end)
        self.assertLess(self.c.rest, rc.RESUME_UV)
        self.go(3600)
        self.assertEqual((self.c.state, len(p.starts)), ("hold", 1))

    def test_pause_in_a_second_charge_goes_on(self):
        p = self.phone(percent=76)
        self.go(300)
        self.assertEqual(self.c.state, "hold")
        p.percent = 69; self.go(300)
        self.assertEqual((len(p.starts), p.enable), (1, 1))
        p.percent = 72
        self.c.end("pause to measure the voltage at rest")
        self.go(400)
        self.assertEqual((len(p.starts), p.enable), (2, 1))

    def test_target_through_the_falling_current(self):
        """With the higher ceiling the chip holds 4.20 V and the estimate ends the charge near 80 %."""
        with higher_ceiling():
            self.phone(percent=70)
            self.until("hold", 6 * 3600)
        self.assertTrue(78 <= self.p.percent <= 80.5, self.p.percent)
        self.assertIn("at rest", self.c.last_end)

    def test_starts_only_below_resume(self):
        for percent, wants in ((74.5, True), (76, False), (79, False), (85, False)):
            with self.subTest(percent=percent):
                self.phone(percent=percent)
                self.go(600)
                self.assertEqual(bool(self.p.starts), wants)
                self.c.end("test")

    def test_never_far_above_target_whatever_the_resistance(self):
        for ohm, slow in ((0.05, 0.02), (0.15, 0.05), (0.27, 0.06), (0.38, 0.1), (0.6, 0.2)):
            with self.subTest(ohm=ohm):
                p = self.phone(percent=70)
                p.ohm, p.slow_ohm = ohm, slow
                self.go(4 * 3600)
                self.assertEqual(p.enable, 0)
                self.assertLess(ocv(p.percent), 4140000)
                self.assertLess(len(p.starts), 12)

    def test_rests_between_two_charges(self):
        p = self.phone(percent=50); self.go(3 * 3600)
        on = [(a[0], b[3] - a[3]) for a, b in zip(p.trace, p.trace[1:]) if a[3] != b[3]]
        ends, starts = [t for t, way in on if way < 0], [t for t, way in on if way > 0][1:]
        self.assertGreaterEqual(len(starts), 2)
        for end, start in zip(ends, starts):
            self.assertGreaterEqual(start - end, rc.SETTLE_S + 50)

    def test_waits_after_boot(self):
        self.phone(up=20)
        self.go(65)
        self.assertEqual(self.p.starts, [])
        self.go(120)
        self.assertGreaterEqual(self.p.starts[0][0], 90 + 55)

    def test_unplug_and_replug(self):
        p = self.charging()
        p.cable = False
        self.go(20)
        self.assertEqual((self.c.state, p.enable), ("unplugged", 0))
        self.assertFalse((p.keep / "session").exists())
        self.go(600)
        p.cable = True
        self.go(300)
        self.assertEqual((p.enable, len(p.starts)), (1, 2))
        self.assertFalse((p.keep / "faults").exists())

    def test_quick_replug_between_rounds(self):
        p = self.charging()
        p.pause("no USB input"); p.show()
        self.go(10)
        self.assertEqual((self.c.charging, p.enable), (False, 0))
        self.go(300)
        self.assertEqual(p.enable, 1)

    def test_cable_out_seen_first_as_chip_state(self):
        p = self.charging()
        p.chip = 7; p.show()
        p.hooks.append((p.t + 0.5, lambda: setattr(p, "cable", False)))
        self.c.round()
        self.assertEqual((self.c.last_end, p.enable), ("unplugged", 0))
        self.assertFalse((p.keep / "fault").exists())

    def test_loose_contact_ends_in_waiting_for_a_replug(self):
        p = self.phone()
        for _ in range(9):
            self.go(280)
            if p.enable:
                p.pause("no USB input"); p.show()
        self.assertIn("plugged in again", self.c.why)
        self.assertEqual(len(p.starts), rc.BREAK_MAX)
        p.cable = False; self.go(10); p.cable = True; self.go(300)
        self.assertEqual(p.enable, 1)

    def test_chip_inhibit_is_not_a_fault(self):
        for state in (0, 6):
            with self.subTest(state=state):
                p = self.charging()
                p.chip = state; p.show()
                self.go(5)
                self.assertEqual((p.enable, self.c.state), (0, "wait"))
                self.assertFalse((p.keep / "fault").exists())

    def test_wrong_port(self):
        """Wall charger, sleeping PC, power bank, no gadget driver, Quick Charge, detection still running."""
        for key, value in (("host", "asleep"), ("host", None), ("gadget", False), ("detected", (0x01, 0x08)),
                           ("detected", (0x03, 0x28)), ("detected", (0x00, 0x00))):
            with self.subTest(value=value):
                p = self.phone(); setattr(p, key, value); p.show()
                self.go(600)
                self.assertEqual(p.starts, [])
                p = self.charging(); setattr(p, key, value); p.show()
                self.go(5)
                self.assertEqual(p.enable, 0)
                self.assertFalse((p.keep / "fault").exists())

    def test_pc_sleeps_and_wakes(self):
        """The bus is suspended, "state" still says "configured": off within a round, on again after the wake."""
        p = self.charging()
        p.host = "asleep"; p.show()
        self.assertEqual((p.udc / "state").read_text(), "configured\n")
        self.c.round()
        self.assertEqual(p.enable, 0)
        self.go(3600)
        self.assertEqual((len(p.starts), self.c.state), (1, "wait"))
        p.host = "awake"; p.show(); self.go(200)
        self.assertEqual((p.enable, len(p.starts)), (1, 2))

    def test_pc_port_detected_as_something_else(self):
        """0x1308 read 02 and 10 on river's PC port too, which usb_type calls [DCP]."""
        for result in (0x01, 0x02, 0x04, 0x10, 0x81):
            with self.subTest(result=result):
                p = self.phone(); p.detected = (0x01, result); p.show()
                self.go(200)
                self.assertEqual(p.enable, 1)
                self.c.end("test")

    def test_temperature_pause(self):
        for temp in (149, 401):
            with self.subTest(temp=temp):
                p = self.phone(); p.temp = 170 if temp < 200 else 370; p.show()
                self.go(200)
                self.assertEqual(p.enable, 1)
                p.temp = temp; p.show()
                self.go(5)
                self.assertEqual(p.enable, 0)
                self.go(1500)
                self.assertEqual(len(p.starts), 1)
                p.temp = 270; p.show(); self.go(300)
                self.assertEqual(p.enable, 1)
                self.c.end("test")

    def test_heavy_use_pauses_then_retries(self):
        p = self.charging()
        p.load_ua = 700000; p.show()
        self.go(200)
        self.assertEqual(p.enable, 0)
        self.assertFalse((p.keep / "fault").exists())
        p.load_ua = 0; self.go(900)
        self.assertEqual(p.enable, 1)

    def test_empty_battery_is_left_to_fastboot(self):
        p = self.phone(percent=3); self.go(600)
        self.assertLess(ocv(3), rc.LOW_UV)
        self.assertEqual(p.starts, [])

    def test_wrong_driver(self):
        p = self.phone(); p.old_driver = True
        (p.control.parent / "river_last_pause").unlink(); p.show(); self.go(400)
        self.assertEqual(p.starts, [])

    def test_no_driver(self):
        p = self.phone(); p.loaded = False; p.show(); self.go(400)
        self.assertIn("not loaded", self.c.why)
        p.loaded = True; p.show(); self.go(200)
        self.assertEqual(p.enable, 1)


class Sleep(Case):
    def test_orderly_sleep(self):
        p = self.charging()
        self.assertEqual(rc.go_to_sleep(p), 0)
        self.assertEqual(p.enable, 0)
        self.c.round()                          # a round that still runs before the sleep
        self.assertEqual((p.enable, len(p.starts)), (0, 1))
        p.suspend(3600)
        (p.run / "sleeping").unlink()
        self.go(20)
        self.assertEqual(p.enable, 0)           # measures again first
        self.go(300)
        self.assertEqual((p.enable, p.latched), (1, 0))

    def test_wake_never_ran(self):
        """The sleep unit failed to start, so systemd does not run its ExecStop after the wake."""
        p = self.charging()
        p.broken.add("reg:1042"); p.show()
        self.assertEqual(rc.go_to_sleep(p), 1)
        p.broken.clear(); p.show()
        self.go(20)
        self.assertTrue((p.run / "sleeping").exists())      # not before the phone has slept
        p.suspend(3600); p.show(); self.go(10)
        self.assertFalse((p.run / "sleeping").exists())
        self.go(300)
        self.assertEqual((p.enable, len(p.starts)), (1, 2), self.log)

    def test_sleep_ordered_but_never_happened(self):
        p = self.charging()
        self.assertEqual(rc.go_to_sleep(p), 0)
        self.go(rc.SLEEP_ORDER_S - 30)
        self.assertEqual((len(p.starts), self.c.why), (1, "going to sleep"))
        self.go(300)
        self.assertEqual((p.enable, len(p.starts)), (1, 2))

    def test_unreadable_sleep_file_goes_on_forbidding(self):
        p = self.phone(); (p.run / "sleeping").write_text("x\n")
        self.go(2000)
        self.assertEqual((p.starts, self.c.why), ([], "going to sleep"))

    def test_sleep_without_the_hook(self):
        p = self.charging()
        p.suspend(3600); p.show()
        self.go(10)
        self.fault_blocks("driver stopped for good")

    def test_no_blocker_no_charge(self):
        p = self.phone(); p.dead_blocker = True; self.go(400)
        self.assertEqual(p.starts, [])


class User(Case):
    def test_stop_holds_over_replug_and_restart(self):
        p = self.charging()
        self.assertEqual(rc.off_with_file(p, p.keep / "stopped", "x\n"), 0)
        self.assertEqual(p.enable, 0)
        self.go(300)
        p.cable = False; self.go(20); p.cable = True; self.go(300)
        self.c = rc.Controller(p); self.c.begin(); self.go(300)
        self.assertEqual((len(p.starts), self.c.state), (1, "stopped"))
        (p.keep / "stopped").unlink(); self.go(300)
        self.assertEqual(p.enable, 1)

    def test_stop_between_the_checks_and_the_confirmation(self):
        p = self.charging()
        real = p.lock
        def lock(*a):
            (p.keep / "stopped").write_text("x")
            return real(*a)
        p.lock = lock
        n = p.confirms
        self.c.round()
        self.assertEqual((p.confirms, p.enable), (n, 0))

    def test_stop_when_nothing_can_be_stored(self):
        p = self.charging()
        with mock.patch.object(rc, "put", side_effect=OSError(errno.ENOSPC, "full")):
            self.assertEqual(rc.off_with_file(p, p.keep / "stopped", "x\n"), 1)
        self.assertEqual(p.enable, 0)

    def test_status_and_faults(self):
        p = self.charging()
        self.c.write_status()
        self.log.clear()
        rc.status(p); rc.faults(p, False)
        text = "\n".join(self.log)
        for word in ("charging", "cable in, charge enable 1", "no fault recorded"):
            self.assertIn(word, text)
        p.t += 60; self.log.clear(); rc.status(p)
        self.assertIn("NOT RUNNING", self.log[0])


class Dips(Case):
    """One low current sample is no fault, no "full" and no lost charge (see the 2026-12-23 samples)."""

    def rounds(self, currents, seconds=5):
        for ua in currents:
            self.p.dip = ua; self.p.show()
            self.c.round()
            if self.p.enable:
                self.p.dip = None
            self.p.sleep(seconds)

    def undisturbed(self):
        self.assertEqual((self.c.state, self.p.enable, len(self.p.starts)), ("charging", 1, 1), self.log)
        self.assertFalse((self.p.keep / "faults").exists())
        self.assertEqual(len(self.c.breaks), 0)

    def test_one_or_two_low_samples(self):
        for follows in (True, False):
            for ua in (225_000, 145_000, 90_000, 0, -300_000):
                with self.subTest(ua=ua, follows=follows):
                    p = self.charging(); p.dip_uv = follows
                    self.rounds([ua] + [None] * 4 + [ua, ua] + [None] * 8)
                    self.undisturbed()
                    self.c.end("test")

    def test_many_single_dips(self):
        """Every third sample is low, for an hour: still never a run of low ones."""
        with mock.patch.object(rc, "MEASURE_S", 9999):
            p = self.charging()
            self.rounds([90_000, None, None] * 240)
            self.undisturbed()

    def test_dip_while_the_resistance_is_learned(self):
        p = self.phone(); p.dip_uv = False
        while not p.enable:
            self.go(5)
            self.assertLess(p.t, 600)
        self.rounds([None, 145_000] + [None] * 12)
        self.undisturbed()
        self.assertLess(abs(self.c.rest - ocv(p.percent) - p.slow_uv), 10_000)

    def test_dip_near_the_target_is_not_full(self):
        """A dip without a voltage dip makes the estimate jump up, by 41 mV at 145 mA and 0.28 ohm."""
        with higher_ceiling():
            for ua in (225_000, 145_000, 0):
                with self.subTest(ua=ua):
                    p = self.phone(percent=70); p.dip_uv = False
                    while not (self.c.charging and len(self.c.recent) == 6 and self.c.rest > rc.TARGET_UV - 6_000):
                        self.go(5)
                        self.assertLess(p.t, 6 * 3600)
                    self.rounds([None] * 6 + [ua] + [None] * 6)
                    self.assertEqual((self.c.state, p.enable), ("charging", 1), self.log)
                    self.c.end("test")

    def test_low_for_two_minutes_waits(self):
        p = self.charging()
        self.rounds([90_000] * 24)
        self.undisturbed()
        self.rounds([90_000] * 3)
        self.assertEqual((p.enable, self.c.state), (0, "wait"))
        self.assertIn("mA for", self.c.last_end)
        self.assertFalse((p.keep / "fault").exists())

    def test_low_and_an_abnormal_charger_state_is_immediate(self):
        for chip, fault in ((0, False), (6, False), (5, True), (7, True)):
            with self.subTest(chip=chip):
                p = self.charging(); p.chip = chip; p.show()
                self.c.round()
                self.assertEqual((p.enable, (p.keep / "fault").exists()), (0, fault))
                shutil.rmtree(self.t)

    def test_other_stops_stay_immediate(self):
        """Voltage, temperature, over-current and cable: one sample, also during a dip."""
        for name, value in (("voltage_now", 4_221_000), ("voltage_now", 4_191_000), ("voltage_now", 3_399_000),
                            ("temp", 401), ("temp", 149), ("temp", 431), ("current_now", 451_000), ("cable", None)):
            with self.subTest(name=name, value=value):
                p = self.charging(); p.dip = 145_000
                if name == "cable":
                    p.cable = False
                p.show()
                if name != "cable":
                    (p.gauge / name).write_text(f"{value}\n")
                self.c.round()
                self.assertEqual(p.enable, 0)
                shutil.rmtree(self.t)


class Faults(Case):
    def one(self, change, word, seconds=5, **kw):
        p = self.charging(**kw)
        change(p); p.show()
        self.go(seconds)
        self.fault_blocks(word)

    def test_each_unreadable_file(self):
        for name in ("voltage_now", "current_now", "temp", "reg:1310", "reg:1006", "reg:1307", "reg:1308",
                     "state", "suspended", "river_confirm"):
            with self.subTest(name=name):
                self.one(lambda p: p.broken.add(name), "")
                shutil.rmtree(self.t)

    def test_nonsense_readings(self):
        for name, text in (("voltage_now", "0\n"), ("voltage_now", ""), ("current_now", "x\n"), ("temp", "9999\n"),
                           ("temp", "nan\n"), ("current_now", "99999999\n")):
            with self.subTest(name=name, text=text):
                p = self.charging()
                (p.gauge / name).write_text(text)
                self.c.round()
                self.fault_blocks("a reading failed")
                shutil.rmtree(self.t)

    def test_garbled_driver_line(self):
        p = self.charging(); p.control.write_text("charging=1\n"); self.c.round()
        self.fault_blocks("river_confirm")

    def test_charge_enable_unreadable(self):
        """Without register 1042 "off" cannot be shown: an alarm, and tried again every round."""
        p = self.charging(); p.broken.add("reg:1042"); p.show()
        self.go(15)
        self.assertEqual((self.c.state, self.c.why, p.enable), ("fault", rc.PULL, 0))
        p.broken.clear(); p.show(); self.go(10)
        self.assertFalse(self.c.unverified)
        self.fault_blocks("PULL THE CABLE")

    def test_charge_enable_stuck_on(self):
        p = self.charging(); p.stuck_on = True; p.chip = 5; p.show()
        self.go(30)
        self.assertEqual((self.c.why, p.enable), (rc.PULL, 1))
        self.c.write_status(); self.log.clear()
        self.assertEqual((rc.faults(p, True), rc.faults(p, False)), (1, 0))
        self.assertIn("NOT cleared", self.log[0])
        self.assertNotIn("none blocks", "\n".join(self.log))
        self.assertTrue((p.keep / "fault").exists())
        self.assertTrue((p.keep / "session").exists() or (p.keep / "fault").exists())
        n = p.confirms
        self.go(300)
        self.assertEqual(p.confirms, n)
        p.stuck_on = False; p.enable = 0; p.disable_failed = 0; p.show(); self.go(10)
        self.fault_blocks("PULL THE CABLE")

    def test_watchdog_bite(self):               # enable stays 1, state 7, no current
        self.one(lambda p: setattr(p, "chip", 7), "state 7")

    def test_chip_says_full(self):
        self.one(lambda p: setattr(p, "chip", 5), "state 5")

    def test_chip_timer_off(self):
        p = self.charging()
        p.control.write_text(p.control.read_text().replace("wdog_armed=1", "wdog_armed=0")); self.c.round()
        self.fault_blocks("timer is not running")

    def test_driver_latched(self):
        self.one(lambda p: p.pause("x", latch=True), "driver stopped for good")

    def test_driver_unloaded(self):
        def gone(p):
            p.enable = p.drv_charging = 0; p.loaded = False
        p = self.charging(); gone(p); p.show(); self.go(5)
        self.assertEqual(self.c.state, "fault")
        p.loaded = True
        self.fault_blocks("driver is gone")

    def test_frozen_gauge(self):
        self.one(lambda p: setattr(p, "frozen", {}), "frozen", seconds=90)

    def test_hot(self):
        self.one(lambda p: setattr(p, "temp", 431), "temperature")

    def test_fast_rise(self):
        if hasattr(rc, "COOL"):         # a pause in the later version
            p = self.charging(); p.temp = 351; p.show(); self.c.round()
            self.assertEqual((p.enable, self.c.state, (p.keep / "fault").exists()), (0, "wait", False))
            return self.assertIn("temperature", self.c.last_end)
        self.one(lambda p: setattr(p, "temp", 351), "temperature")

    def test_battery_out_of_range(self):
        for name, value, word in (("voltage_now", 4230000, "voltage"), ("voltage_now", 3390000, "voltage"),
                                  ("current_now", 460000, "current")):
            with self.subTest(value=value):
                p = self.charging(); (p.gauge / name).write_text(f"{value}\n"); self.c.round()
                self.fault_blocks(word)
                shutil.rmtree(self.t)

    def test_confirmation_refused(self):
        for error, fault in ((errno.EPERM, True), (errno.EIO, True), (errno.ERANGE, True),
                             (errno.ENOLINK, False), (errno.ECANCELED, False)):
            for running in (False, True):
                with self.subTest(error=error, running=running):
                    p = self.charging() if running else self.phone()
                    p.confirm_error = error
                    self.go(200)
                    self.assertEqual(p.enable, 0)
                    self.assertEqual((p.keep / "fault").exists(), fault)
                    shutil.rmtree(self.t)

    def test_current_with_charging_off(self):
        p = self.phone(percent=79); self.go(200)
        p.frozen = {p.gauge / "voltage_now": 4120000, p.gauge / "current_now": 120000, p.gauge / "temp": 270}
        p.show(); self.go(15)
        p.percent = 60
        self.fault_blocks("current into the battery")

    def test_enable_on_by_someone_else(self):
        p = self.phone(percent=79); self.go(100)
        p.drv_charging = p.enable = 1; p.last_confirm = p.t; p.show()
        self.go(5)
        p.percent = 60
        self.fault_blocks("charge enable was on")

    def test_too_long(self):
        with mock.patch.object(rc, "MAX_CHARGE_S", 1800):
            self.one(lambda p: None, "too long", seconds=2000)

    def test_too_much(self):
        with mock.patch.object(rc, "MAX_MAH", 100):
            self.one(lambda p: None, "too long", seconds=2000)

    def test_stalled(self):
        """The program stood still for less than the driver's 20 s: off, not a fault."""
        p = self.charging(); p.sleep(12)
        self.c.round()
        self.assertEqual(p.enable, 0)
        self.assertFalse((p.keep / "fault").exists())
        p = self.charging(); p.sleep(30)        # longer: the driver has stopped for good
        self.go(5)
        self.fault_blocks("driver stopped for good")

    def test_disk_full(self):
        p = self.phone()
        with mock.patch.object(rc, "put", side_effect=OSError(errno.ENOSPC, "full")):
            self.go(400)
            self.assertEqual(p.starts, [])      # no marker, no charge
        self.go(700)
        self.assertEqual(p.enable, 1)
        with mock.patch.object(rc, "put", side_effect=OSError(errno.ENOSPC, "full")):
            p.temp = 450; p.show(); self.go(10)
            self.c.write_status(); self.log.clear()
            self.assertTrue((p.keep / "session").exists())          # would tell the next program
            self.assertEqual((rc.faults(p, True), rc.faults(p, False)), (1, 0))
            self.assertIn("NOT cleared", self.log[0])
            self.assertIn("held by the controller", self.log[-1])
        p.temp = 270; p.show(); self.go(900)
        self.assertEqual((p.enable, self.c.state, len(p.starts)), (0, "fault", 1))
        self.assertIn("temperature", (p.keep / "fault").read_text())    # stored later
        self.assertEqual((p.keep / "faults").read_text().count("\n"), 1)
        self.assertFalse((p.keep / "session").exists())
        self.c.write_status()
        self.assertEqual(rc.faults(p, True), 0)
        self.go(300)
        self.assertEqual((p.enable, len(p.starts)), (1, 2))

    def test_disk_full_and_the_program_ends(self):
        p = self.charging()
        with mock.patch.object(rc, "put", side_effect=OSError(errno.ENOSPC, "full")):
            p.temp = 450; p.show(); self.go(10)
        p.temp = 270; p.show()
        self.c = rc.Controller(p); self.c.begin(); self.go(900)     # the marker tells the next program
        self.assertEqual((p.enable, self.c.state, len(p.starts)), (0, "fault", 1))

    def test_only_the_list_cannot_be_written(self):
        """The fault is on disk and can be cleared; the line in the list follows later."""
        p = self.charging(); real = rc.put
        def put(path, text, append=False):
            if append:
                raise OSError(errno.ENOSPC, "full")
            real(path, text)
        with mock.patch.object(rc, "put", put):
            p.temp = 450; p.show(); self.go(10)
            p.temp = 270; p.show(); self.go(200)
            self.c.write_status()
            self.assertEqual(rc.faults(p, True), 0)
            self.go(300)
            self.assertEqual((p.enable, len(p.starts)), (1, 2))
            self.c.end("test")
        self.go(5)
        self.assertEqual((p.keep / "faults").read_text().count("\n"), 1)

    def test_state_folder_gone(self):
        p = self.charging(); shutil.rmtree(p.keep); self.go(300)
        self.assertEqual((p.enable, self.c.state), (0, "fault"), self.log)
        self.assertIn("marker is gone", (p.keep / "fault").read_text())
        self.assertEqual(len(p.starts), 1)

    def test_lock_held(self):
        p = self.charging(); p.lock = lambda *a: None; self.c.round()
        self.assertEqual(p.enable, 0)

    def test_every_step_may_raise(self):
        """An unforeseen error at each call in turn: run() must leave charging off and a fault."""
        for name in ("read", "driver", "confirm", "reg", "pc", "port", "lock", "number"):
            with self.subTest(name=name):
                p = self.phone()
                real, calls = getattr(p, name), [0]
                def broken(*a, **k):
                    if p.enable and not calls[0]:
                        calls[0] = 1
                        raise RuntimeError("made up")
                    return real(*a, **k)
                setattr(p, name, broken)
                with self.assertRaises(RuntimeError):
                    self.c.run(rounds=100)
                self.assertEqual((p.enable, calls[0]), (0, 1))
                self.assertIn("made up", (p.keep / "fault").read_text())
                shutil.rmtree(self.t)

    def test_unclean_end(self):
        p = self.charging()
        self.c = rc.Controller(p)               # as after a kill -9 or a crash of the phone
        self.c.begin()
        self.assertEqual(p.enable, 0)
        self.fault_blocks("orderly")

    def test_faults_do_not_fill_the_disk(self):
        p = self.phone(percent=79)
        p.frozen = {p.gauge / "voltage_now": 4120000, p.gauge / "current_now": 120000, p.gauge / "temp": 270}
        p.show(); self.go(3600)
        self.assertEqual((p.keep / "faults").read_text().count("\n"), 1)


if __name__ == "__main__":
    os.chdir(Path(__file__).parent)
    unittest.main()
