#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Charging from a PC that has fallen asleep or was switched off: build/riverX18-sleeppc/charge/river-charge.py against a made-up phone.

  test_sleeppc.py          the rules, each protection taken out once, and the suites of the installed version on this copy
No phone, no network. The simulated phone is the one of tests/river-charge-controller/sim.py, with the charger's interrupt count.
"""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[2]
CHARGE = Path(os.environ.get("RIVER_CHARGE", REPO / "build/riverX18-sleeppc/charge"))
if not (CHARGE / "river-charge.py").exists():
    print("skipped: no build/riverX18-sleeppc")
    sys.exit(0)
os.environ["RIVER_CHARGE"] = str(CHARGE)
sys.path.insert(0, str(REPO / "tests/river-charge-controller"))
import sim                                                                      # noqa: E402
import test_controller as base                                                  # noqa: E402

rc = sim.rc
# What the phone may show while the PC is off, "host" and "state" of Phone: suspended as in sleep, or what a bus reset or a disconnect leaves
OFF = [("asleep", None)] + [(host, state) for host in (None, "asleep") for state in ("not attached", "default", "addressed", "powered")]
LINE = " 210:  {0:9}          0          0          2  pmic_arb 35717136 Edge      usb-plugin\n"


class Phone(sim.Sim):
    """A river that counts the changes of its input voltage in /proc/interrupts, as the real driver makes it do."""
    edges, _cable, counted, state = 5, True, True, None

    @property
    def cable(self):
        return self._cable

    @cable.setter
    def cable(self, value):
        self.edges += value != self._cable
        self._cable = value

    def show(self):
        super().show()
        self.interrupts.parent.mkdir(exist_ok=True)
        self.interrupts.write_text("           CPU0       CPU1       CPU2       CPU3\n" +
                                   (LINE.format(self.edges) if self.counted and self.loaded else "") +
                                   " 211:          9          0          0          0  pmic_arb 1 Edge      usbin-icl-change\n")
        if self.state:                  # another word of the USB controller
            (self.udc / "state").write_text(self.state + "\n")

    def set(self, **values):
        for name, value in values.items():
            setattr(self, name, value)
        self.show()


class Case(base.Case):
    def phone(self, **kw):
        self.p = Phone(self.t, **kw)
        self.c = rc.Controller(self.p)
        self.c.begin()
        return self.p

    def no_fault(self):
        self.assertFalse((self.p.keep / "fault").exists(), self.log)

    def refused(self, seconds=900):
        """Not one start in all that time."""
        n = len(self.p.starts)
        self.go(seconds)
        self.assertEqual((len(self.p.starts), self.p.enable), (n, 0), self.log)
        self.no_fault()


class Asleep(Case):
    host = "asleep"

    def test_falls_asleep_during_the_charge(self):
        """It goes on without a break, and ends where every charge ends."""
        p = self.charging(percent=60)
        p.set(host="asleep")
        self.go(600)
        self.assertEqual((p.enable, len(p.starts)), (1, 1), self.log)
        self.assertIn("the PC sleeps or is off", self.c.why)
        self.until("hold", 6 * 3600)
        self.assertIn("mV while charging", self.c.last_end)
        self.no_fault()

    def test_wakes_again(self):
        p = self.charging()
        p.set(host="asleep"); self.go(300)
        p.set(host="awake"); self.go(300)
        self.assertEqual((p.enable, len(p.starts)), (1, 1), self.log)
        self.assertNotIn("the PC sleeps", self.c.why)

    def test_wakes_with_a_usb_reset(self):
        """The PC sets the phone up again: nothing new on the cable, so the charge goes on."""
        p = self.charging()
        p.set(host="asleep"); self.go(300)
        p.set(host="awake", state="default"); self.go(10)
        p.set(state=None); self.go(300)
        self.assertEqual((p.enable, len(p.starts)), (1, 1), self.log)

    def test_starts_while_it_sleeps(self):
        """The PC falls asleep before the first charge, or after a pause: the charge begins all the same."""
        p = self.phone(up=100)
        self.go(20)
        p.set(host="asleep"); self.go(300)
        self.assertEqual((p.enable, len(p.starts)), (1, 1), self.log)
        p.set(temp=401); self.go(10)
        self.assertEqual(p.enable, 0)
        p.set(temp=270); self.go(1000)
        self.assertEqual((p.enable, len(p.starts)), (1, 2), self.log)

    def test_never_seen_awake(self):
        """What a sleeping PC, a power bank or a wall adapter after a PC may leave behind: "configured" and suspended."""
        self.phone().set(host="asleep")
        self.refused(3600)
        self.assertIn("not awake since", self.c.why)
        self.p.set(host="awake"); self.go(200)
        self.assertEqual(self.p.enable, 1)

    def test_moved_to_a_power_bank(self):
        for rounds in (30, 0):          # seen without a cable, or moved between two rounds
            for charging in (True, False):
                with self.subTest(rounds=rounds, charging=charging):
                    p = self.charging()
                    if not charging:
                        self.c.end("test")
                    p.set(cable=False)
                    if rounds:
                        self.go(rounds)
                    p.set(host="asleep", cable=True)
                    if charging and not rounds:
                        self.c.round()  # still the first charge: off at the first look
                        self.assertEqual(p.enable, 0, self.log)
                    self.refused()

    def test_port_loses_its_power_in_the_sleep(self):
        p = self.charging()
        p.set(host="asleep"); self.go(60)
        p.set(cable=False); self.go(10)
        self.assertEqual((p.enable, self.c.state), (0, "unplugged"))
        p.set(cable=True)
        self.refused()                  # the port is back, the PC is not
        p.set(host="awake"); self.go(200)
        self.assertEqual(p.enable, 1)

    def test_cable_out_without_an_interrupt(self):
        """The plug-in bit alone is enough, should the count ever miss a change."""
        p = self.charging()
        p.set(host="asleep"); self.go(60)
        p.set(_cable=False); self.go(10)
        self.assertEqual(p.enable, 0)
        p.set(_cable=True)
        self.refused()

    def test_three_looks(self):
        """One or two looks at an awake PC are not enough for the time after it."""
        for looks in (1, 2, 3):
            with self.subTest(looks=looks):
                p = self.phone(percent=50)
                self.go(5 * looks)
                p.set(host="asleep")
                if looks < 3:
                    self.refused()
                else:
                    self.go(300)
                    self.assertEqual(p.enable, 1, self.log)
                base.shutil.rmtree(self.t)

    def test_looks_in_a_row(self):
        p = self.phone(percent=50)
        for _ in range(4):
            p.set(host="awake"); self.go(10)
            p.set(host="asleep"); self.go(5)
        self.refused()

    def test_wall_charger_and_unknown_detection(self):
        for detected in ((0x01, 0x08), (0x03, 0x28), (0x00, 0x00)):
            with self.subTest(detected=detected):
                p = self.charging()
                p.set(host="asleep"); self.go(60)
                self.assertEqual(p.enable, 1)
                p.set(detected=detected); self.go(5)
                self.assertEqual(p.enable, 0)
                self.refused()
                p.set(detected=(0x11, 0x01))    # another word about the same cable is another cable
                self.refused()

    def test_program_or_phone_started_again(self):
        """Nothing about the PC is kept: it must be seen awake again."""
        p = self.charging()
        p.set(host="asleep"); self.go(60)
        self.c.end("the program ends")
        self.c = rc.Controller(p); self.c.begin()
        self.refused()
        self.assertEqual([f.name for f in p.keep.iterdir()], [])

    def test_count_unreadable(self):
        """Then a cable moved between two rounds would not show, so only an awake PC counts."""
        p = self.charging()
        p.set(counted=False); self.go(60)
        self.assertEqual(p.enable, 1)
        p.set(host="asleep"); self.go(5)
        self.assertEqual(p.enable, 0)
        self.refused()
        p.set(counted=True)
        self.refused()

    def test_rounds_missed(self):
        """Also the sleep of the phone itself: nobody looked, so the PC must be seen awake again."""
        p = self.phone(percent=50)
        self.go(20)
        p.set(host="asleep"); self.go(5)
        self.assertTrue(self.c.fed)
        p.suspend(600); p.show()
        self.refused()

    def test_a_reading_failed(self):
        p = self.phone(percent=50)
        self.go(20)
        p.set(host="asleep", broken={"reg:1310"}); self.go(5)
        p.set(broken=set())
        self.refused()

    def test_log(self):
        """One line for each change that lasts, with the kernel's word for the state."""
        p = self.charging()
        for values in ({"host": "asleep"}, {"host": None}, {"state": "default"}, {"state": None, "host": "awake"}):
            p.set(**values); self.go(60)
        p.set(host="asleep"); self.go(5)        # a short one: no line
        p.set(host="awake"); self.go(60)
        p.set(cable=False); self.go(60)
        p.set(cable=True, host="asleep"); self.go(60)
        self.assertEqual([line for line in self.log if line.startswith("the PC: ")],
                         ["the PC: awake", "the PC: asleep or off, USB suspended, seen awake on this port",
                          "the PC: off or starting, USB not attached, seen awake on this port",
                          "the PC: off or starting, USB default, seen awake on this port", "the PC: awake",
                          "the PC: asleep or off, USB suspended, not seen awake on this port"])

    def test_all_limits_hold(self):
        """Each of these ends the charge of a sleeping PC at the next look, or at the look that it needs."""
        for what, values, seconds in (("warm", {"temp": 401}, 5), ("hot", {"temp": 431}, 5), ("cold", {"temp": 149}, 5),
                                      ("8 C more", {"temp": 351}, 5), ("over-current", {"dip": 460_000}, 5),
                                      ("timer", {"chip": 7}, 5), ("weak port", {"dip": 90_000}, 130), ("frozen", {"frozen": {}}, 70)):
            with self.subTest(what=what):
                p = self.charging()
                p.set(host=self.host); self.go(60)
                self.assertEqual(p.enable, 1)
                p.set(**values); self.go(seconds)
                self.assertEqual(p.enable, 0, self.log)
                base.shutil.rmtree(self.t)

    def test_time_and_charge_limits_hold(self):
        for name, value, seconds in (("MAX_CHARGE_S", 600, 800), ("MAX_MAH", 40, 800)):
            with self.subTest(name=name), base.mock.patch.object(rc, name, value):
                p = self.charging()
                p.set(host=self.host); self.go(seconds)
                self.assertEqual((p.enable, self.c.state), (0, "fault"))
                base.shutil.rmtree(self.t)

    def test_what_a_file_may_say(self):
        """The count is read from the real layout of /proc/interrupts; anything odd is no count."""
        p = self.phone()
        self.assertEqual(p.plugs(), 7)
        for text, want in (("", None), ("usb-plugin\n", None), (" 1: x usb-plugin\n", None),
                           (" 1: 3 4 pmic_arb 5 Edge usb-plugin\n", 7), (" 1: 3 pmic_arb 5 Edge usb-plugin2\n", None)):
            p.interrupts.write_text(text)
            self.assertEqual(p.plugs(), want, text)
        p.interrupts.unlink()
        self.assertIsNone(p.plugs())


class Off(Case):
    """The PC is switched off and its port keeps its power. Each test with everything that the phone may show then."""

    def each(self, **kw):
        for host, state in OFF:
            with self.subTest(host=host, state=state):
                p = self.charging(**kw)
                p.set(host=host, state=state); self.go(60)
                self.assertEqual((p.enable, len(p.starts)), (1, 1), self.log)
                yield p
                base.shutil.rmtree(self.t)

    def test_goes_on_to_the_end(self):
        for p in self.each(percent=70):
            self.until("hold", 6 * 3600)
            self.assertIn("mV while charging", self.c.last_end)
            self.no_fault()

    def test_starts_while_off(self):
        """After a pause for warmth: the charge begins again."""
        for p in self.each():
            p.set(temp=401); self.go(10)
            self.assertEqual(p.enable, 0)
            p.set(temp=270); self.go(1000)
            self.assertEqual((p.enable, len(p.starts)), (1, 2), self.log)

    def test_boots(self):
        """Firmware and system take the phone one after the other."""
        for p in self.each():
            for host, state, seconds in ((None, "default", 10), ("asleep", "addressed", 5), ("asleep", None, 20),
                                         (None, "not attached", 5), ("awake", "default", 5), ("awake", None, 300)):
                p.set(host=host, state=state); self.go(seconds)
            self.assertEqual((p.enable, len(p.starts)), (1, 1), self.log)
            self.assertNotIn("the PC", self.c.why)

    def test_port_drops_at_the_boot(self):
        """Some PCs switch the port's power at the start or the shutdown: another cable, as far as this program can know."""
        for p in self.each():
            host, state = p.host, p.state
            p.set(cable=False); p.set(cable=True); self.go(5)
            self.assertEqual(p.enable, 0, self.log)
            self.refused()
            p.set(host="awake", state=None); self.go(300)
            self.assertEqual((p.enable, len(p.starts)), (1, 2), self.log)
            p.set(host=host, state=state); self.go(60)
            self.assertEqual(p.enable, 1)

    def test_cable_pulled(self):
        for p in self.each():
            p.set(cable=False); self.go(10)
            self.assertEqual((p.enable, self.c.state), (0, "unplugged"))
            p.set(cable=True)
            self.refused()

    def test_swapped_to_another_supply(self):
        """A wall charger, or one that the detection does not know (float, SDP): within two rounds, and with a round in between."""
        for detected in ((0x01, 0x08), (0x01, 0x10), (0x01, 0x01)):
            for seconds in (0, 10):
                for p in self.each():
                    p.set(cable=False); self.go(seconds)
                    p.set(cable=True, detected=detected); self.go(5)
                    self.assertEqual(p.enable, 0, self.log)
                    self.refused()

    def test_program_started_again(self):
        for p in self.each():
            self.c.end("the program ends")
            self.c = rc.Controller(p); self.c.begin()
            self.refused()
            p.set(host="awake", state=None); self.go(300)
            self.assertEqual(p.enable, 1, self.log)

    def test_no_known_answer(self):
        """A word that is not expected, or no gadget: off, and the PC must be seen awake again."""
        for values in ({"state": "UNKNOWN"}, {"state": "suspended"}, {"gadget": False}):
            with self.subTest(values):
                p = self.charging()
                p.set(host=None, **values); self.go(5)
                self.assertEqual(p.enable, 0, self.log)
                p.set(state=None, gadget=True)
                self.refused()
                base.shutil.rmtree(self.t)


class Setting92(Case):
    """The setting that River uses, 4.33 V: the falling current ends the charge, also with the PC off. The phone of river-x18-92/test_92.py."""
    def test_goes_on_to_the_end(self):
        sys.path.insert(0, str(REPO / "tests/river-x18-92"))
        import test_92
        phone = type("Phone92", (Phone, test_92.Sim92), {})
        for host, state in OFF:
            with self.subTest(host=host, state=state), base.mock.patch.dict(globals(), Phone=phone):
                p = self.charging(percent=80)
                p.set(host=host, state=state)
                self.until("hold", 6 * 3600)
                self.assertRegex(self.c.last_end, r"^down to 1[12]\d mA at 435\d mV$")
                self.assertEqual(len(p.starts), 1)
                self.no_fault()
                base.shutil.rmtree(self.t)


class OffLimits(Case):
    """The limits once more, with a PC that has left the bus."""
    host = None
    test_all_limits_hold = Asleep.test_all_limits_hold
    test_time_and_charge_limits_hold = Asleep.test_time_and_charge_limits_hold


class Unchanged(unittest.TestCase):
    def test_only_the_host_rule_differs(self):
        """Every limit and every other method is that of the installed version."""
        import ast
        def parts(path):
            tree, out = ast.parse(path.read_text()), {}
            for node in tree.body:
                for n in node.body if isinstance(node, ast.ClassDef) else [node]:
                    key = getattr(n, "name", None) or ast.dump(n.targets[0]) if isinstance(n, (ast.FunctionDef, ast.ClassDef, ast.Assign)) else ast.dump(n)
                    out[getattr(node, "name", ""), key] = ast.dump(n)
            return out
        old, new = parts(REPO / "build/riverX18-92/charge/river-charge.py"), parts(CHARGE / "river-charge.py")
        differ = {key[1] for key in old.keys() | new.keys() if old.get(key) != new.get(key)}
        self.assertEqual({d for d in differ if "(" not in d},
                         {"__init__", "plugs", "pc", "read", "host", "tell_pc", "round", "round_on", "idle"})
        self.assertEqual(sum("(" in d for d in differ), 5)      # the file's own text, before and after; "import itertools"; Reading; LOOKS


# (text, instead, the test that must fail)
BROKEN = [
    ("or self.looks >= LOOKS)", 'or r.pc != "")', "Asleep.test_never_seen_awake"),
    ("LOOKS = 3 ", "LOOKS = 2 ", "Asleep.test_three_looks"),
    ('self.looks + 1 if r.pc == "awake" else 0', 'self.looks + (r.pc == "awake")', "Asleep.test_looks_in_a_row"),
    ("self.looks + 1 if r.pc ==", "self.looks + 1 if r.pc or", "Asleep.test_never_seen_awake"),
    ("good = r and r.plugged and", "good = r and", "Asleep.test_cable_out_without_an_interrupt"),
    (" or r.plugs != self.met", "", "Asleep.test_moved_to_a_power_bank"),
    (" or r.plugs != self.met", "", "Off.test_swapped_to_another_supply"),
    (" or r.plugs != self.met", "", "Off.test_port_drops_at_the_boot"),
    ('and r.port == "other" and r.pc and', "and r.pc and", "Asleep.test_wall_charger_and_unknown_detection"),
    ("and r.pc and r.plugs is not None", "and r.plugs is not None", "Off.test_no_known_answer"),
    (" and r.plugs is not None", "", "Asleep.test_count_unreadable"),
    ("not good or gap > GAP_S or", "not good or", "Asleep.test_rounds_missed"),
    ("        if not good or gap", "        if not r:\n            return False\n        if not good or gap", "Asleep.test_a_reading_failed"),
    ('if not self.fed or r.port != "other":', 'if r.port != "other":', "Off.test_no_known_answer"),
    ('if r.port == "wall" or not self.fed:', 'if r.port == "wall":', "Asleep.test_never_seen_awake"),
    ("self.met, self.looks = None, 0", "self.met, self.looks = phone.plugs(), LOOKS", "Off.test_program_started_again"),
    (" or self.looks >= LOOKS)", ")", "Setting92.test_goes_on_to_the_end"),
    ('elif state in ("not attached", ', "elif state in (", "Off.test_boots"),
    ("if self.pc_same >= LOOKS and", "if", "Asleep.test_log"),
]


def one(piece):
    old, new, test = piece
    text = (CHARGE / "river-charge.py").read_text()
    if text.count(old) != 1:
        return f"{text.count(old)} times: {old!r}"
    text = text.replace(old, new)
    with tempfile.TemporaryDirectory() as folder:
        (Path(folder) / "river-charge.py").write_text(text)
        p = subprocess.run([sys.executable, "-B", __file__, test], capture_output=True, text=True, timeout=100,
                           env={**os.environ, "RIVER_CHARGE": folder, "SLEEPPC_BROKEN": "1"})
    return "" if "AssertionError" in p.stderr and "FAILED (" in p.stderr else f"{test} did not notice {old!r}\n{p.stderr[-500:]}"


@unittest.skipIf("SLEEPPC_BROKEN" in os.environ, "a broken copy")
class Broken(unittest.TestCase):
    def test_each(self):
        with ThreadPoolExecutor(4) as pool:
            self.assertEqual([r for r in pool.map(one, BROKEN) if r], [])


if __name__ == "__main__":
    unittest.main()
