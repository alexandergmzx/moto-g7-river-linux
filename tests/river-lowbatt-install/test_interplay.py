#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The guard's wake every 30 min against the real charge controller (river-charge.py, unchanged) on the controller's own made-up phone:
awake 1.5 to 4 s each time, asleep again unless the controller holds its sleep blocker by then."""
from pathlib import Path
import random
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "river-charge-controller"))
from sim import Sim, rc     # noqa: E402


class Interplay(unittest.TestCase):
    def phone(self, **kw):
        t = Path(tempfile.mkdtemp(prefix="lbi-charge-"))
        self.addCleanup(shutil.rmtree, t, ignore_errors=True)
        for name, new in (("say", lambda text: None),):
            patch = mock.patch.object(rc, name, new); patch.start(); self.addCleanup(patch.stop)
        patch = mock.patch.object(rc.os, "fsync", lambda fd: None); patch.start(); self.addCleanup(patch.stop)
        self.p = Sim(t, up=1000, **kw)
        self.c = rc.Controller(self.p)
        self.c.begin()
        self.awake = 0.0            # since the controller's last round
        return self.p

    def own_wake(self, rnd):
        """Asleep for 30 min, then the guard's short wake. True: asleep again; False: the controller's blocker came first."""
        p = self.p
        self.assertEqual(rc.go_to_sleep(p), 0)                      # river-charge-sleep.service, before every sleep
        self.assertEqual(p.enable, 0)
        p.suspend(1800); p.show()
        if rnd.random() < 0.8:
            (p.run / "sleeping").unlink()                           # its other half, not always as quick
        left = rnd.uniform(1.5, 4)
        while self.awake + left >= rc.ROUND_S:
            step = rc.ROUND_S - self.awake
            p.sleep(step); left -= step; self.awake = 0
            self.c.round()
            if p.blocked:
                return False
        p.sleep(left); self.awake += left
        return True

    def clean(self, breaks=0):
        self.assertFalse((self.p.keep / "fault").exists() or (self.p.keep / "faults").exists())
        self.assertFalse(self.p.latched)
        self.assertEqual((len(self.c.breaks), self.c.blocked), (breaks, None))

    def go(self, seconds):
        for _ in range(int(seconds / rc.ROUND_S)):
            self.c.round(); self.p.sleep(rc.ROUND_S)

    def test_a_charge_that_is_due_starts_and_is_not_cut(self):
        waits = []
        for seed in range(20):
            rnd, p = random.Random(seed), self.phone(percent=60)
            n = 1
            while self.own_wake(rnd):
                n += 1
                self.assertEqual(p.starts, [])
                self.assertLess(n, 20)
            waits.append(n)
            self.go(3000)
            self.assertEqual((self.c.state, len(p.starts)), ("charging", 1))
            self.assertTrue(p.blocked)                              # so the check in the middle of it leaves the phone awake
            self.clean()
        print(f"a phone asleep at the cable: the charge begins after {sorted(waits)[10]} own wakes (median), at most {max(waits)}")

    def test_full_enough(self):
        rnd, p = random.Random(1), self.phone(percent=78)
        held = 0
        for _ in range(80):
            if not self.own_wake(rnd):
                held += 1
                self.go(300)
                self.assertEqual((self.c.state, p.blocked), ("hold", False))
        self.assertGreater(held, 8)
        self.assertEqual(p.starts, [])
        self.clean()

    def test_on_battery_the_controller_never_keeps_it_awake(self):
        rnd, p = random.Random(2), self.phone(percent=60)
        p.cable = False; p.show()
        for _ in range(80):
            self.assertTrue(self.own_wake(rnd))
        self.assertEqual(p.starts, [])
        self.clean()

    def test_a_sleep_forced_into_a_charge(self):
        """Not something the guard does. It is one interruption or none, no fault, and the charge goes on."""
        rnd, p = random.Random(3), self.phone(percent=60)
        for _ in range(8):
            self.go(400)
            self.assertEqual(self.c.state, "charging")
            self.own_wake(rnd)
        self.go(400)
        self.assertEqual(self.c.state, "charging")
        self.assertFalse((p.keep / "faults").exists())


if __name__ == "__main__":
    unittest.main()
