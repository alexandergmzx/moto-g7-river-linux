#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The parts of build/saturday-desk by themselves: nap.py's rules with a made-up phone and clock, look.sh in dash and BusyBox over a made-up tree,
the logic of the window without a display."""
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[2]
KIT = REPO / "build/saturday-desk"
sys.dont_write_bytecode = True


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


nap, window = load("nap", KIT / "phone/nap.py"), load("window", KIT / "window.py")


class Sim:
    """A phone for watch(): what happens at which second. A sleep ends at the first event after it: "cable", "alarm" or "key"."""

    def __init__(self, cable=((5, False), (1330, True)), idle=None, key=None, refuses=0, starts_after=30):
        self.t = self.slept = 0.0
        self.changes, self.idle, self.key, self.refuses, self.starts_after = cable, idle, key, refuses, starts_after
        self.n = {"cable": 3, "alarm": 1, "key": 2}
        self.said, self.orders, self.by, self.guards, self.seen = [], [], "", 0, 0

    def cable(self, t):
        now = True
        for at, value in self.changes:
            now = value if t >= at else now
        return now

    def look(self):
        while self.seen < len(self.changes) and self.changes[self.seen][0] <= self.t:
            self.n["cable"] += 1
            self.seen += 1
        since = max([at for at, value in self.changes if value and at <= self.t] or [-999])
        return nap.Look(self.t, self.slept, self.cable(self.t), self.cable(self.t) and self.t - since > self.starts_after and self.t - getattr(self, "woke", -999) > self.starts_after, dict(self.n))

    def sleep(self, by, alarm=0):
        ends = [(at, "cable") for at, _ in self.changes if at > self.t] + ([(self.t + alarm, "alarm")] if alarm else []) + ([(self.key, "key")] if self.key and self.key > self.t else [])
        at, kind = min(ends)
        self.slept += at - self.t
        self.t, self.by, self.woke = at, by, at
        if kind != "cable":
            self.n[kind] += 1

    def nap(self, seconds):
        self.t += seconds
        if self.idle and self.t >= self.idle:
            self.idle = None
            self.sleep("gsd-power")

    def suspend(self, alarm=0):
        self.orders.append(round(self.t))
        if self.refuses:
            self.refuses -= 1
        else:
            self.sleep("this test", alarm)

    def now(self):
        return self.t

    def guard_again(self):
        self.guards += 1

    def blockers(self):
        return "none"

    def asked_by(self):
        return self.by

    def say(self, text):
        self.said.append(text)

    def has(self, *words):
        return any(all(w in x for w in words) for x in self.said)


class Nap(unittest.TestCase):
    def run_it(self, mode="wait", first=1140, limit=10800, **kw):
        s = Sim(**kw)
        nap.watch(s, mode, first, limit)
        return s

    def test_sleeps_by_itself(self):
        s = self.run_it(idle=900)
        self.assertTrue(s.has("sleep 1, 894 s after the cable came out", "asked by gsd-power, ended by cable, cable in"), s.said)
        self.assertEqual((s.orders, s.guards), ([], 1))
        self.assertTrue(s.has("end: a charge runs after the sleep"))
        self.assertLess(s.t, 1330 + 30 + 60 + 10)

    def test_ordered(self):
        s = self.run_it()
        self.assertEqual(s.orders, [1146])           # 1140 s after the cable came out
        self.assertTrue(s.has("so a sleep is ordered; sleep blockers: none") and s.has("asked by this test, ended by cable, cable in"), s.said)

    def test_ordered_three_times_at_most(self):
        s = self.run_it(refuses=9, limit=3000)
        self.assertEqual(s.orders, [1146, 1166, 1186])
        self.assertFalse(s.has("sleep 1"))
        self.assertTrue(s.has("end: the time is over"))
        s = self.run_it(refuses=1)
        self.assertEqual(s.orders, [1146, 1166])
        self.assertTrue(s.has("sleep 1"))

    def test_power_button(self):
        s = self.run_it(idle=900, cable=((5, False),), key=1500, limit=2000)
        self.assertTrue(s.has("sleep 1", "ended by key, cable out"), s.said)

    def test_never_out(self):
        s = self.run_it(cable=(), limit=2000)
        self.assertEqual(s.orders, [])                # with the cable in no sleep is ordered in "wait"
        self.assertTrue(s.has("end: the time is over"))

    def test_plugged_again_before_the_order(self):
        s = self.run_it(cable=((5, False), (600, True)), limit=3000)
        self.assertEqual(s.orders, [])

    def test_rehearsal(self):
        s = self.run_it("order", 60, 900, cable=())
        self.assertEqual((s.orders, s.guards), ([0], 0))
        self.assertTrue(s.has("sleep 1, cable in before: 60 s long, asked by this test, ended by alarm, cable in"), s.said)
        self.assertTrue(s.has("end: a charge runs after the sleep"))

    def test_a_look_fails(self):
        s = Sim(idle=900)
        good, n = s.look, []

        def look():
            n.append(1)
            if len(n) in (3, 4, 200):
                raise OSError("register")
            return good()
        s.look = look
        nap.watch(s, "wait", 1140, 10800)
        self.assertTrue(s.has("a look failed: register") and s.has("ended by cable, cable in"), s.said)

    def test_interrupts(self):
        text = ("            CPU0       CPU1\n 27:   10   5  GICv3 pmic_arb  usb-plugin\n 30:  3 4  spmi rtc_alarm\n 31: 1 0 pwrkey_resin_x\n 32: 2 2 gpio-keys Volume Up\nIPI0: 7 8 Rescheduling interrupts\n")
        self.assertEqual(nap.counts(text), {"cable": 15, "alarm": 7, "key": 5})
        self.assertEqual(nap.counts(""), {"cable": None, "alarm": None, "key": None})
        a = nap.Look(0, 0, False, False, {"cable": 1, "alarm": 1, "key": None})
        self.assertEqual(nap.ended_by(a, a._replace(counts={"cable": 2, "alarm": 1, "key": None})), "cable")
        self.assertEqual(nap.ended_by(a, a), "something else")
        self.assertEqual(nap.ended_by(a, a._replace(counts={"cable": 2, "alarm": 3, "key": None})), "cable and alarm")

    def test_asked_by(self):
        class P(nap.Phone):
            def run(self, *_):
                return self.text
        p = P()
        line = "The system will suspend now!\nsuspend requested from client PID 5 ('systemctl') (unit {})...\n"
        for unit, who in (("river-desk-nap.service", "this test"), ("river-lowbatt-sleep.service", "the low-battery guard"), ("river-usb-awake.service", "the stay-awake helper"), ("user@10000.service", "systemctl")):
            p.text = line.format("x.service") + line.format(unit)
            self.assertEqual(p.asked_by(), who)
        p.text = ""
        self.assertEqual(p.asked_by(), "unknown")


class Look(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(prefix="desk-look-")
        self.addCleanup(t.cleanup)
        self.s = Path(t.name)
        for name, text in {"proc/sys/kernel/random/boot_id": "abc\n", "proc/sys/kernel/osrelease": "7.1.3-x\n", "proc/uptime": "61.5 9\n", "sys/class/power_supply/qcom-qg/temp": "271\n", "var/lib/river-charge/count": "a=1 temp=250 b=2\n",
                           "sys/class/leds/white:flash/brightness": "0\n", "proc/bus/input/devices": "I: Bus=0019 V\nH: Handlers=kbd e\n", "run/river-charge/status": "state=hold\nwhy=a = b\nrest=3950 mV\n", "journal": "", "before": "",
                           "sys/kernel/debug/regmap/0-02/registers": "".join(f"{a:04x}: {a & 255:02x}\n" for a in range(0x1100)), "sys/kernel/debug/regmap/0-00/registers": "".join(f"{a:04x}: {a & 255:02x}\n" for a in range(0x900))}.items():
            self.file(name, text)
        (self.s / "tmp/river-desk").mkdir(parents=True)
        (self.s / "home/user/Pictures").mkdir(parents=True)
        for name, text in {"systemctl": "echo inactive; exit 3", "journalctl": f'case "$*" in *"-b -1"*) cat {self.s}/before ;; *) cat {self.s}/journal ;; esac', "runuser": f"cat {self.s}/sinks"}.items():
            self.file(f"bin/{name}", f"#!/bin/sh\n{text}\n")
            (self.s / f"bin/{name}").chmod(0o755)

    def file(self, name, text):
        (self.s / name).parent.mkdir(parents=True, exist_ok=True)
        (self.s / name).write_text(text)

    def look(self, what, rc=0):
        said = []
        for shell in (["dash"], ["busybox", "ash"]):
            p = subprocess.run([*shell, KIT / "phone/look.sh", what], capture_output=True, text=True, env={"PATH": f"{self.s}/bin:/usr/bin:/bin", "RIVER_ROOT": str(self.s)})
            self.assertEqual((p.returncode, p.stdout.splitlines()[-1] == "answered"), (rc, rc == 0), p.stdout + p.stderr)
            said.append(p.stdout)
        self.assertEqual(said[0], said[1])
        return said[0].splitlines()

    def test_start(self):
        a = self.look("start")
        for line in ("boot abc", "release 7.1.3-x", "uptime 61", "switch on", "driver no", "enable 1042: 42", "temp 271", "count-temp 250", "unit river-lowbatt.timer inactive", "ended unknown"):
            self.assertIn(line, a)
        self.assertFalse(any(x.startswith(("fault", "lowbatt-hold")) for x in a))
        self.file("var/lib/river-charging/off", "off\n")
        self.file("sys/module/qcom_smbx/x", "")
        self.file("var/lib/river-charge/fault", "made up\nmore\n")
        self.file("run/river-lowbatt.hold", "")
        self.file("journal", "charger at the start: 1042: 00\n")
        for text, how in (("a\nReached target System Power Off.\nShutting down.\n", "poweroff"), ("Reached target System Reboot.\nb\n", "reboot"), ("a\nb\n", "cut")):
            self.file("before", text)
            a = self.look("start")
            for line in ("switch off", "driver yes", "fault made up", "lowbatt-hold", "log charger at the start: 1042: 00", f"ended {how}"):
                self.assertIn(line, a)

    def test_words_and_power_chip(self):
        self.assertEqual(self.look("words"), ["state hold", "why a = b", "rest 3950 mV", "answered"])
        self.assertEqual(self.look("pon")[:2] + self.look("pon")[-2:], ["0808: 08", "0809: 09", "0843: 43", "answered"])

    def test_hands(self):
        self.file("sinks", "1 alsa SUSPENDED\n")
        self.look("mark")
        os.utime(self.s / "tmp/river-desk/mark", (1000, 1000))
        for what in ("torch", "photo", "sound", "keyboard", "headphones", "player", "radio"):
            self.assertEqual(self.look(what), ["seen no", "answered"], what)
        self.file("home/user/Pictures/old.jpg", "")
        os.utime(self.s / "home/user/Pictures/old.jpg", (900, 900))
        self.assertEqual(self.look("photo")[0], "seen no")
        self.file("sinks", "1 bluez_output.x RUNNING\n")
        self.assertEqual(self.look("radio")[0], "seen no")          # sound, but not from the radio
        self.file("sys/module/radio_wcnss_fm/x", "")
        self.file("sys/class/leds/white:flash/brightness", "9\n")
        self.file("home/user/Pictures/new.jpg", "")
        self.file("home/user/.local/share/org.gnome.SoundRecorder/Recording 1", "")
        self.file("proc/bus/input/devices", "I: Bus=0019 V\nH: Handlers=e\n\nI: Bus=0005 V\nH: Handlers=sysrq kbd e\n")
        for what in ("torch", "photo", "sound", "keyboard", "headphones", "player", "radio"):
            self.assertEqual(self.look(what), ["seen yes", "answered"], what)

    def test_clean(self):
        for name in ("look.sh", "nap.py", "nap.txt", "buzz.py", "mark"):
            self.file(f"tmp/river-desk/{name}", "")
        self.file("tmp/other", "")
        p = subprocess.run(["busybox", "ash", KIT / "phone/look.sh", "clean"], capture_output=True, text=True, env={"PATH": "/usr/bin:/bin", "RIVER_ROOT": str(self.s)})
        self.assertEqual((p.returncode, p.stderr, (self.s / "tmp/river-desk").exists(), (self.s / "tmp/other").exists()), (0, "", False, True))
        self.look("nonsense", rc=2)


class Screen(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(prefix="desk-window-")
        self.addCleanup(t.cleanup)
        self.d = Path(t.name)
        self.l = window.Logic(self.d, os.getpid())
        self.l.DEAD_S = 0

    def page(self, n, buttons="ok=Done|skip=Skip this", until=0, colour="blue", big="Two\nlines", small="s"):
        (self.d / "page").write_text(f"{n}\n{colour}\n{buttons}\n{until}\n{big}\n--\n{small}\n")

    def test_pages_and_clicks(self):
        self.assertEqual(self.l.tick()[1], "One moment")
        self.page(1)
        self.assertEqual(self.l.tick(), ("blue", "Two\nlines", "s", [("ok", "Done"), ("skip", "Skip this")], True))
        self.assertIsNone(self.l.tick())
        self.assertFalse(self.l.click("other"))
        self.assertEqual(list(self.d.glob("answer.*")), [])
        self.assertFalse(self.l.click("ok"))
        self.assertEqual((self.d / "answer.1").read_text(), "ok\n")
        self.l.click("skip")                                        # a second click on the same page changes nothing
        self.assertEqual((self.d / "answer.1").read_text(), "ok\n")
        self.assertEqual(self.l.tick()[1], "One moment")
        self.page(2, buttons="", colour="grey")
        self.assertEqual(self.l.tick()[3], [])
        self.page(1)                                                # an old page never comes back
        self.assertIsNone(self.l.tick())
        self.page(3, until=-1, buttons="", colour="green")
        self.assertEqual(self.l.tick()[3], [("close", "Close")])
        self.assertTrue(self.l.click("close"))

    def test_double_click(self):
        """Two clicks 0.3 s apart, and desk.sh puts the next page there in between: the second one does not answer it, and does not close the last page."""
        self.l.DEAD_S = window.Logic.DEAD_S
        self.assertGreaterEqual(self.l.DEAD_S, 0.6)
        self.page(1)
        self.assertFalse(self.l.tick()[4])
        self.l.since -= 1
        self.assertTrue(self.l.tick()[4])
        self.l.click("ok")
        for number, code, until in ((2, "ok", 0), (3, "close", -1)):
            self.page(number, until=until)
            self.assertFalse(self.l.tick()[4])                      # the buttons are grey
            self.l.since -= 0.3
            self.assertFalse(self.l.click(code))
            self.assertFalse((self.d / f"answer.{number}").exists())
        self.l.since -= 1
        self.assertTrue(self.l.tick()[4])
        self.assertTrue(self.l.click("close"))
        self.l.page = None
        self.page(4)
        self.l.tick()
        self.l.since -= 1
        self.l.click("ok")
        self.assertEqual((self.d / "answer.4").read_text(), "ok\n")

    def test_countdown(self):
        self.page(1, until=1000, buttons="skip=Skip")
        self.assertEqual(self.l.tick(now=0)[2], "about 17 min left\ns")
        self.assertEqual(self.l.tick(now=950)[2], "about 1 min left\ns")
        self.assertEqual(self.l.tick(now=1001)[2], "s")

    def test_chimes(self):
        """1 for a step, 2 at the end, 3 for a stop; once each; nothing on a page without anything to do."""
        said = []
        for n, (colour, until, big) in enumerate((("blue", 0, "Tap the torch"), ("grey", 0, "The phone starts"), ("grey", 10 ** 10, "You can go"), ("grey", 0, "Let go of Power. The phone starts again"),
                                                  ("green", -1, "Finished"), ("grey", -1, "Finished, thank you"), ("grey", -1, "Unplug the phone and go"), ("grey", -1, "Stopped"), ("red", -1, "PULL")), 1):
            self.page(n, colour=colour, until=until, big=big)
            self.l.tick()
            said.append(self.l.due)
            self.l.due = 0
            self.l.tick()
            self.assertEqual(self.l.due, 0)                         # the same page does not chime again
        self.assertEqual(said, [1, 0, 0, 1, 2, 2, 2, 3, 3])
        self.assertTrue(Path(window.CHIME).is_file())

    def test_a_hidden_window_is_silent(self):
        played = []
        self.addCleanup(setattr, window, "play", window.play)
        window.play = played.append
        for hidden in (True, False):
            w = object.__new__(window.Window)
            w.logic, w.hidden, w.logic.due = self.l, hidden, 2
            w.logic.tick = lambda: None
            w.draw()
        self.assertEqual(played, [2])

    def test_half_a_page(self):
        for text in ("", "1\nblue\n", "1\nblue\nok=Done\n0\nbig\n", "1\npink\nok=Done\n0\nbig\n--\n", "x\nblue\n\n0\nbig\n--\n"):
            (self.d / "page").write_text(text)
            self.l.tick()
            self.assertIsNone(self.l.page, text)

    def test_the_script_is_gone(self):
        self.page(1)
        self.l.tick()
        self.l.pid = 2 ** 22 + 5
        view = self.l.tick()
        self.assertEqual((view[0], view[3]), ("red", [("close", "Close")]))
        self.assertIn("desk.sh safe", view[2])
        self.assertNotIn("PULL", " ".join(view[:3]).upper())        # nothing proves a charge at that moment
        self.l.click("ok")
        self.assertEqual(list(self.d.glob("answer.*")), [])
        l = window.Logic(self.d, 2 ** 22 + 5)
        l.DEAD_S = 0
        self.page(4, until=-1, buttons="", colour="green", big="Finished")
        self.assertEqual(l.tick()[1], "Finished")                   # after its last page the script may go


if __name__ == "__main__":
    unittest.main()
