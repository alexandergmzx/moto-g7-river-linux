#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The outdoor kit (build/saturday-outdoor) on the PC, with made-up commands: no phone, no network, no sound.
A pseudo-terminal plays the user. PATH holds only the made-up tools and a few harmless ones."""
import importlib.util
import os
import pty
import re
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import termios
import time
import unittest
import unittest.mock
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = Path(__file__).resolve().parents[2]
KIT = HERE.parents[1] / "build/saturday-outdoor"
FAKES = ("mmcli qmicli nmcli systemctl systemd-run systemd-inhibit gdbus amixer dmesg pactl parec ping curl pgrep runuser").split()
REAL = "python3 sh env cat sleep dd mkdir rm sed head".split()
SHELLS = [s for s in (["dash"], ["busybox", "ash"]) if shutil.which(s[0])]
KERNEL, CALLS_KERNEL = "7.1.3-riverX15-gdfd7223a42f1", "7.1.3-riverX18"
# Plainly made-up numbers, put together from parts so that no whole number stands in this file
AREA, ZEROS, END = "55", "0" * 4, "1234"
LOCAL = AREA + ZEROS + END
NUMBER = "+52" + LOCAL
SPACED = f"+52 {AREA} {ZEROS} {END}"

sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("saturday", KIT / "phone/saturday.py")
sat = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sat)

# what the user answers: a pattern on the screen, then the line typed
ANSWERS = [(r"Type the number of the second phone", NUMBER), (r"is this right\?", "y"), (r"Did the second phone ring", "y"),
           (r"Press Enter: River then calls", ""),
           (r"Answer on River's screen", "a"), (r"Did River ring aloud", "y"), (r"Did River vibrate", "y"),
           (r"Plug the headset in and put", ""),
           (r"How is it\?", "1"), (r"plugged in\. Plug it in", "")]


class Base(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp(prefix="river-saturday-test."))
        self.addCleanup(shutil.rmtree, self.t)
        self.fake, self.root, self.kit, self.bin = (self.t / d for d in ("fake", "root", "home/saturday", "bin"))
        for d in (self.fake, self.bin, self.kit, self.root / "sys/class/power_supply/qcom-qg", self.root / "proc/asound",
                  self.root / "sys/module", self.root / "sys/kernel/debug/regmap/spi1.0-cs47l35_16bit",
                  self.root / "sys/kernel/debug/regmap/0-02", self.t / "home/.local/share/river-apps/radio"):
            d.mkdir(parents=True)
        for f in (KIT / "phone").iterdir():
            if f.is_file():
                shutil.copy(f, self.kit)
        shutil.copy(HERE / "fake_fm_tuner.py", self.t / "home/.local/share/river-apps/radio/fm_tuner.py")
        (self.kit / "buzz.py").write_text(f"import sys\nopen({str(self.fake / 'buzz')!r}, 'a').write(sys.argv[1])\n")
        for f in FAKES:
            (self.bin / f).symlink_to(HERE / "fake_tool.py")
        for f in REAL:
            (self.bin / f).symlink_to(shutil.which(f))
        os.chmod(HERE / "fake_tool.py", 0o755)
        self.battery(4000000)
        (self.root / "proc/asound/pcm").write_text("00-00: MultiMedia1 (*) :  : playback 1\n00-01: MultiMedia2 (*) :  : capture 1\n")
        (self.root / "sys/kernel/debug/regmap/spi1.0-cs47l35_16bit/registers").write_text("2c5: 0000\n2c6: 0014\n2c7: 0000\n")
        self.env = {"PATH": str(self.bin), "FAKE": str(self.fake), "SATURDAY_ROOT": str(self.root), "SATURDAY_SCALE": "0.02",
                    "SATURDAY_KERNEL": KERNEL, "SATURDAY_HOME": str(self.t / "home"), "LC_ALL": "C.UTF-8", "TERM": "dumb"}

    def battery(self, uv, ua=-300000, temp=250):
        for name, value in (("voltage_now", uv), ("current_now", ua), ("temp", temp), ("capacity", 70)):
            (self.root / "sys/class/power_supply/qcom-qg" / name).write_text(f"{value}\n")

    def kernel_log(self):
        """A /dev/kmsg that seeks like the kernel's (printk.c, devkmsg_llseek): Python's append mode fails on it."""
        (self.root / "dev").mkdir()
        (self.root / "dev/kmsg").touch()
        subprocess.run(["cc", "-shared", "-fPIC", "-Wall", "-Werror", "-o", str(self.t / "kmsg.so"), str(HERE / "fake_kmsg.c"), "-ldl"], check=True)
        self.env["LD_PRELOAD"] = str(self.t / "kmsg.so")

    def set(self, key, value=""):
        (self.fake / key).write_text(value)

    def read(self, key):
        p = self.fake / key
        return p.read_text() if p.exists() else ""

    def play(self, *args, answers=ANSWERS, hooks=(), limit=60):
        """Runs saturday.py on a pseudo-terminal. hooks: (pattern, function(pid)) once each. Returns (exit code, screen)."""
        pid, fd = pty.fork()
        if pid == 0:
            os.environ.clear()
            os.environ.update(self.env)
            os.execv(sys.executable, ["python3", str(self.kit / "saturday.py"), *args])
        screen, at, hooks, end = "", 0, list(hooks), time.monotonic() + limit
        while time.monotonic() < end:
            if select.select([fd], [], [], 0.1)[0]:
                try:
                    data = os.read(fd, 65536)
                except OSError:
                    break
                if not data:
                    break
                screen += data.decode(errors="replace").replace("\r\n", "\n")
            for hook in list(hooks):
                if re.search(hook[0], screen):
                    hooks.remove(hook)
                    try:
                        hook[1](pid)
                    except OSError:
                        pass
            while (ask := re.search(r"\(waits [^)]*\)\n", screen[at:])):
                text = screen[at:at + ask.end()]
                at += ask.end()
                for pattern, reply in answers:
                    if re.search(pattern, text):
                        if reply is None:       # the user stays silent
                            break
                        time.sleep(0.15)        # the program first throws away what was typed before
                        os.write(fd, (reply + "\n").encode())
                        break
        else:
            os.kill(pid, signal.SIGKILL)
        code = os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1])
        os.close(fd)
        return code, screen

    def summary(self):
        files = list((self.kit / "summary").glob("*.txt"))
        self.assertEqual(len(files), 1)
        return files[0].read_text()

    def incoming(self, _):
        """The second phone calls."""
        self.set("call2", "3")
        with open(self.fake / "bus", "a") as f:
            f.write("/org/freedesktop/ModemManager1/Modem/0: org.freedesktop.ModemManager1.Modem.Voice.CallAdded "
                    "(objectpath '/org/freedesktop/ModemManager1/Call/2',)\n/org/freedesktop/ModemManager1/Call/2: "
                    "org.freedesktop.ModemManager1.Call.StateChanged (0, 3, uint32 2)\n")

    def other_ends(self, _):
        self.set("call2", "7")
        with open(self.fake / "bus", "a") as f:
            f.write("/org/freedesktop/ModemManager1/Call/2: org.freedesktop.ModemManager1.Call.StateChanged (4, 7, uint32 4)\n")

    CALLER = property(lambda self: [(r"Call River from", self.incoming), (r"Now hang up on the second", self.other_ends)])

    def assert_put_back(self):
        self.assertEqual(self.read("wifi") or "enabled", "enabled")
        self.assertNotEqual(self.read("gps"), "on")
        self.assertNotEqual(self.read("guard"), "on")
        self.assertNotEqual(self.read("audio"), "play")
        self.assertFalse((self.root / "sys/module/radio_wcnss_fm").exists())
        if self.read("guard"):
            end = time.monotonic() + 3
            while self.read("awake") != "released" and time.monotonic() < end:
                time.sleep(0.05)
            self.assertEqual(self.read("awake"), "released")


class Pure(unittest.TestCase):
    def test_numbers(self):
        for good in (NUMBER, SPACED, LOCAL, "+521" + LOCAL, f"({AREA}) {ZEROS}-{END}", "521555" + "0123"):
            self.assertTrue(sat.check_number(good), good)
        for bad in ("911", "112", "066", "060", "065", "089", "999", "000", "08", "110", "118", "+52911", "0052911", "52 1 911",
                    "00000911", "+52" + "0" * 7 + "911", "+5200000066", "000000112", "*264", "*67911", "#31#" + LOCAL, "", "abc",
                    LOCAL + "5678901", LOCAL + ";911", "+", "044911", "+52\n911", "911 911 911", "91191100", "+1 911 0000",
                    "911" * 3 + "9", "+52 911 " + "000 0000", "112911" + "2911", "+1520" + "555" + "0123", "+" + LOCAL, LOCAL[:8]):
            self.assertIsNone(sat.check_number(bad), bad)
        self.assertIsNone(sat.check_number("+52" + "87654" + "32109", ["8765 " + "432109"]))

    def test_same_number(self):
        for sender, same in ((LOCAL, True), ("+521" + LOCAL, True), ("1234", False), ("", False), ("TELCEL", False),
                             (NUMBER[:-1] + "5", False)):
            self.assertEqual(sat.same_number(sender, NUMBER), same, sender)

    def test_no_echo_is_put_back(self):
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        shown = lambda: bool(termios.tcgetattr(slave)[3] & termios.ECHO)
        self.assertTrue(shown())
        with self.assertRaises(sat.Stop):
            with sat.no_echo(slave):
                self.assertFalse(shown())
                raise sat.Stop("Ctrl+C")
        self.assertTrue(shown())

    def test_nmea(self):
        def line(body):
            check = 0
            for c in body:
                check ^= ord(c)
            return f"${body}*{check:02X}"
        got = sat.parse_nmea([line("GPG" "GA,123519,1912.3000,N,09906.0000,W,1,08,0.9,545.4,M,46.9,M,,") + "\\r\\n",
                              line("GPGSV,1,1,03,01,40,083,46,02,17,308,,12,07,344,39"), line("GLGSV,1,1,01,65,40,083,30")])
        self.assertTrue(got["fix"])
        self.assertAlmostEqual(got["lat"], 19.205)
        self.assertAlmostEqual(got["lon"], -99.1)
        self.assertEqual((got["used"], got["hdop"], got["seen"], got["snr"]), (8, 0.9, 3, 38.3))
        self.assertFalse(sat.parse_nmea(["$GPG" + "GA,123519,1912.3,N,09906.0,W,1,08,0.9,,,,,,*00"])["fix"])
        self.assertFalse(sat.parse_nmea([line("GPG" "GA,,,,,,0,,,,,,,,"), "rubbish", ""])["fix"])

    def test_spread(self):
        self.assertIsNone(sat.spread([(19, -99)]))
        near, far = sat.spread([(19.0, -99.0), (19.0, -99.0), (19.0001, -99.0)])
        self.assertEqual(near, 0)
        self.assertAlmostEqual(far, 11.1, 1)


class Runs(Base):
    def test_whole_run(self):
        code, screen = self.play("run", hooks=self.CALLER)
        s = self.summary()
        self.assertEqual(code, 0, screen)
        for text in ("SIM usable: yes", "band: eutran-7", "LTE RSRP, dBm: -98", "ping answers of 10: 10", "data: pass",
                     "wifi    on again: yes", "sms     sent: yes", "sms     received: yes", "call 1  answered: yes",
                     "call 1  ended from this phone: yes", "call 1  states: dialing > ringing-out > active > terminated",
                     "call 2  came in: yes", "call 2  answered: yes", "call 2  ended from the second phone: yes",
                     "first start: first fix after", "second start: first fix after", "HDOP, median: 1.1",
                     "first start since the phone started: yes", "97.7 MHz by ear: good", "RDS station name received: yes",
                     "driver unloaded: yes", "sound route put back: yes", "call 2  headset plugged in: yes", "kernel holds the microphone clamp on",
                     "call 2  sound test: skipped", "calls   sound step skipped: calls have no sound on riverX15", "off again as found: yes", "result: finished"):
            self.assertIn(text, s)
        self.assertNotIn("withheld", s)
        self.assert_put_back()
        self.assertEqual(self.read("buzz")[-1], "2")
        self.assertNotIn("3", self.read("buzz"))
        calls = self.read("calls")
        self.assertIn("--messaging-delete-sms=/org/freedesktop/ModemManager1/SMS/3", calls)
        self.assertLess(calls.index("--unit=river-saturday-wifi --on-active"), calls.index("nmcli radio wifi off"))

    def test_summary_holds_nothing_private(self):
        self.play("run", hooks=self.CALLER)
        s = self.summary()
        for secret in ("SECRET", LOCAL, "1912", "9908", "19.2", "99.1", "334020", "River test"):
            self.assertNotIn(secret, s)
        private = next((self.kit / "private").iterdir())
        self.assertIn(NUMBER, (private / "log.txt").read_text())
        self.assertEqual((self.kit / "private").stat().st_mode & 0o777, 0o700)

    def test_rehearsal_without_a_kernel_mark(self):
        """No /dev/kmsg here: said aloud, and the rest goes on."""
        code, screen = self.play("rehearse", "--unattended", "--only", "mic", answers=[])
        self.assertEqual(code, 0, screen)
        self.assertIn("kernel mark written and found: no", self.summary())
        self.assertIn("WARNING: no mark in the kernel log", screen)
        self.assertIn("kernel mark not written: FileNotFoundError", self.log_text())

    def test_rehearsal_alone(self):
        self.kernel_log()
        self.set("sim", "failed")
        code, screen = self.play("rehearse", "--unattended", answers=[])
        self.assertEqual(code, 0, screen)
        calls = self.read("calls")
        for never in ("--start", "--send", "enable-gps", "create-call", "create-sms", "c up", "curl", "set-engine-lock", "--pin"):
            self.assertNotIn(never, calls)
        s = self.summary()
        for text in ("emergency numbers refused: yes", "kernel mark written and found: yes", "sound output and levels readable: yes", "97.7 MHz by ear: not asked", "state: failed", "wifi    off: yes"):
            self.assertIn(text, s)
        self.assertEqual(self.read("buzz"), "1232")
        self.assert_put_back()

    def test_weak_signal_stops_early(self):
        self.set("rsrp", "-121")
        code, screen = self.play("run", answers=[(r"signal is weak", "")] + ANSWERS)
        self.assertEqual(code, 0, screen)
        s, calls = self.summary(), self.read("calls")
        self.assertIn("stopped early: weak", s)
        self.assertIn("sms     skipped: weak signal", s)
        self.assertIn("fm      driver unloaded: yes", s)
        for never in ("create-sms", "create-call", "wifi off"):
            self.assertNotIn(never, calls)

    def test_refusals(self):
        for change, text in ((lambda: self.battery(3750000), "battery is too low"),
                             (lambda: self.battery(4000000, temp=430), "above 42 C"),
                             (lambda: self.env.update(SATURDAY_KERNEL="7.1.3-riverX12-g91c551eeacd7"), "not riverX15, riverX16 or riverX18"),
                             (lambda: self.env.update(SATURDAY_KERNEL="7.1.3-riverX15-gffffffffffff"), "not riverX15, riverX16 or riverX18"),
                             (lambda: self.env.update(SATURDAY_KERNEL="7.1.3-riverX16-g000000000000"), "not riverX15, riverX16 or riverX18")):
            shutil.rmtree(self.kit / "summary", ignore_errors=True)
            self.battery(4000000)
            change()
            code, screen = self.play("run")
            self.assertEqual(code, 1)
            self.assertIn(text, screen)
            self.assertNotIn("nmcli", self.read("calls"))
            self.assertEqual(self.read("buzz")[-1], "3")

    def test_rest_voltage_while_charging(self):
        self.battery(3880000, ua=300000)        # 3.88 V with 0.3 A going in is 3.805 V at rest
        self.assertEqual(self.play("run")[0], 1)
        self.assertIn("battery is too low", self.summary().replace("the ", ""))

    def test_no_sim(self):
        self.set("sim", "failed")
        code, screen = self.play("run", answers=[(r"radio only", "n")])
        self.assertEqual(code, 1)
        self.assertIn("no SIM seen", screen)

    def test_no_sim_radio_only(self):
        self.set("sim", "failed")
        code, screen = self.play("run", answers=[(r"radio only", "y")] + ANSWERS)
        self.assertEqual(code, 0, screen)
        self.assertIn("97.7 MHz by ear: good", self.summary())
        self.assertNotIn("enable-gps", self.read("calls"))

    def test_sim_pin_once_and_unlogged(self):
        self.set("sim", "locked")
        code, screen = self.play("run", "--only", "mobile,sms", answers=[(r"asks for its PIN", "8642"),
                                                                         (r"Type the number", SPACED)] + ANSWERS)
        self.assertEqual(code, 0, screen)
        self.assertNotIn("8642", screen)
        self.assertIn(SPACED, screen)     # typed so; the program itself shows it without spaces       # later answers show again
        self.assertEqual(self.read("calls").count("--pin="), 1)
        for f in self.kit.rglob("*.txt"):
            self.assertNotIn("8642", f.read_text())

    def test_sim_pin_few_tries(self):
        self.set("sim", "locked")
        self.set("tries", "1")
        code, screen = self.play("run", "--only", "mobile", answers=[])
        self.assertEqual(code, 1, screen)
        self.assertNotIn("--pin=", self.read("calls"))

    def test_ctrl_c_with_wifi_off(self):
        self.env["PATH"] = str(self.bin)
        (self.bin / "ping").unlink()
        (self.bin / "ping").write_text("#!/bin/sh\nexec sleep 30\n")
        (self.bin / "ping").chmod(0o755)
        code, screen = self.play("run", hooks=[(r"Wi-Fi off for", lambda pid: self.when(
            lambda: "ping" in self.log_text() or self.read("wifi") == "disabled", lambda: os.kill(pid, signal.SIGINT)))])
        self.assertEqual(code, 1, screen)
        self.assertIn("stopped by: Ctrl C", self.summary())
        self.assertIn("wifi    on again: yes", self.summary())
        self.assert_put_back()
        self.assertEqual(self.read("buzz")[-1], "3")

    def when(self, ready, act):
        end = time.monotonic() + 5
        while not ready() and time.monotonic() < end:
            time.sleep(0.02)
        act()

    def log_text(self):
        return "".join(f.read_text() for f in self.kit.rglob("log.txt"))

    def test_terminal_gone_and_term(self):
        for number, pattern in ((signal.SIGHUP, r"Station 2 of 3"), (signal.SIGTERM, r"Call 1 of 2")):
            with self.subTest(number):
                for d in ("summary", "private"):
                    shutil.rmtree(self.kit / d, ignore_errors=True)
                shutil.rmtree(self.fake)
                self.fake.mkdir()
                code, _ = self.play("run", hooks=[(pattern, lambda pid: os.kill(pid, number))] + self.CALLER)
                self.assertEqual(code, 1)
                self.assert_put_back()

    def test_killed_hard(self):
        """Nothing can clean up then: the timer for Wi-Fi is armed, the radio and the sleep blocker end by themselves."""
        self.play("run", "--only", "fm", hooks=[(r"Station 2 of 3", lambda pid: os.kill(pid, signal.SIGKILL))])
        self.when(lambda: not (self.root / "sys/module/radio_wcnss_fm").exists() and self.read("awake"), lambda: None)
        self.assertFalse((self.root / "sys/module/radio_wcnss_fm").exists())
        self.assertEqual(self.read("audio"), "stop")
        self.assertEqual(self.read("awake"), "released")

    def test_killed_during_gps(self):
        """Killed hard with GPS on and the engine lock changed: a timer is armed, and any next start puts both back,
        also one that is then refused."""
        for again in (("run", "--only", "gps"), ("run", "--only", "fm"), None):
            with self.subTest(again):
                for d in ("summary", "private"):
                    shutil.rmtree(self.kit / d, ignore_errors=True)
                self.battery(4000000)
                self.set("engine", "mi")
                self.set("gps", "off")
                self.set("sky", "none")
                self.set("calls")
                self.play("run", "--only", "gps", hooks=[(r"GPS is searching", lambda pid: self.when(
                    lambda: self.read("gps") == "on", lambda: os.kill(pid, signal.SIGKILL)))])
                self.assertEqual((self.read("gps"), self.read("engine")), ("on", "none"))
                calls = self.read("calls")
                self.assertLess(calls.index("--unit=river-saturday-gps --on-active=3660"), calls.index("--location-enable-gps"))
                self.set("sky", "open")
                shutil.rmtree(self.kit / "summary")
                if again is None:
                    self.battery(3700000)
                code, screen = self.play(*(again or ("run",)))
                self.assertEqual(code, 0 if again else 1, screen)
                self.assertIn("put back after a run that was cut off: yes", self.summary())
                self.assertEqual((self.read("gps"), self.read("engine")), ("off", "mi"))
                self.assertFalse((self.root / "run/river-saturday/gps-found").exists())
                self.assertIn("systemctl stop river-saturday-gps.timer", self.read("calls"))

    def test_one_run_at_a_time(self):
        import fcntl
        d = self.root / "run/river-saturday"
        d.mkdir(parents=True)
        (d / "gps-found").write_text('{"on": false, "lock": null}')
        self.set("guard", "on")
        with open(d / "lock", "w") as other:
            fcntl.flock(other, fcntl.LOCK_EX)
            code, screen = self.play("run", "--only", "gps")
        self.assertEqual(code, 1)
        self.assertIn("another run is going on", screen)
        self.assertEqual(self.read("guard"), "on")
        self.assertTrue((d / "gps-found").exists())

    def test_modem_silent_about_gps(self):
        (self.bin / "mmcli").unlink()
        (self.bin / "mmcli").write_text('#!/bin/sh\ncase "$*" in *--location-status*) exit 1 ;; esac\n'
                                        f'exec {sys.executable} -c "import sys; sys.argv[0]=\'mmcli\'; '
                                        f'exec(open(\'{HERE}/fake_tool.py\').read())" "$@"\n')
        (self.bin / "mmcli").chmod(0o755)
        self.play("run", "--only", "gps")
        self.assertIn("so it was not started", self.summary())
        self.assertNotIn("enable-gps", self.read("calls"))

    def test_logs_belong_to_the_user(self):
        """Owner changes are recorded: this test has only one user."""
        given = set()
        with unittest.mock.patch.object(sat, "HERE", self.kit), \
                unittest.mock.patch.object(sat.os, "chown", lambda p, *a, **k: given.add(Path(p))):
            run = sat.Run("run")
            self.assertLessEqual({self.kit / "private", run.private, run.private / "log.txt", self.kit / "summary",
                                  run.summary_file}, given)       # already at the start
            (run.private / "signals.txt").write_text("")
            run.hand_over()
            self.assertIn(run.private / "signals.txt", given)
            run.log_file.close()
        self.assertIn("run.hand_over()", (self.kit / "saturday.py").read_text().split("run.clean_up()")[1])

    def test_foreign_sms_is_not_the_answer(self):
        for arriving, answers, received in (("4 5", (), "yes"), ("4", ((r"Did the SMS arrive", "y"),), "no"),
                                            ("6", ((r"could not read it", "y"),), "yes"),
                                            ("6", ((r"could not read it", "n"), (r"Did the SMS arrive", "y")), "no")):
            with self.subTest(arriving=arriving, received=received):
                shutil.rmtree(self.kit / "summary", ignore_errors=True)
                self.set("arriving", arriving)
                code, screen = self.play("run", "--only", "sms", answers=list(answers) + ANSWERS)
                self.assertEqual(code, 0, screen)
                self.assertIn("sms     received: " + received, self.summary())
                self.assertEqual("Another SMS arrived" in screen, "4" in arriving or answers[0][1] == "n")
                self.assertNotIn("SECRET", screen)
                for f in self.kit.glob("private/*/log.txt"):
                    self.assertNotIn("SECRETSENDER", f.read_text())
                    self.assertNotIn("SECRETOFFER", f.read_text())

    def test_only_calls_leaves_wifi_and_data_alone(self):
        code, screen = self.play("run", "--only", "calls", hooks=self.CALLER)
        self.assertEqual(code, 0, screen)
        self.assertIn("LTE RSRP", self.summary())
        for never in ("wifi off", "curl", "c up", "ping"):
            self.assertNotIn(never, self.read("calls"))

    def test_headset_is_asked_for_at_the_radio(self):
        self.set("plug", "off")
        code, screen = self.play("run", "--only", "calls,fm", hooks=self.CALLER + [
            (r"The headset is not plugged in", lambda _: self.set("plug", "on"))])
        self.assertEqual(code, 0, screen)
        self.assertLess(screen.index("Did River ring aloud"), screen.index("Plug the headset in"))
        self.assertIn("call 2  headset plugged in: no", self.summary())
        self.assertIn("97.7 MHz by ear: good", self.summary())
        shutil.rmtree(self.kit / "summary")
        self.set("plug", "off")
        self.play("run", "--only", "fm")
        self.assertIn("fm      problem: the headset is not plugged in", self.summary())

    def test_sheet_agrees_with_the_program(self):
        sheet = (KIT / "README.md").read_text()
        self.assertNotIn("](#", sheet)          # no links inside: the laptop shows it as plain text
        for text in ("SIM in, power it on", "sets the quiet call volume by itself", "riverX15", "riverX18", "kit.sh fetch"):
            self.assertIn(text, sheet)
        self.assertLess(sheet.index("SIM in, power it on"), sheet.index("## Outdoors"))
        self.assertIn(f"at most about {round((sat.COLD_S + sat.PAUSE_S + sat.WARM_S) / 60)} min", sheet)
        self.assertIn(f"after {sat.TOTAL_S // 60} min", sheet)

    def test_battery_guard_stops_the_run(self):
        code, screen = self.play("run", hooks=[(r"Station 1 of 3", lambda _: (
            self.root / "run/river-saturday/STOP").write_text("battery too low\n"))], answers=ANSWERS[:5])
        self.assertEqual(code, 1, screen)
        self.assertIn("stopped by: battery too low", self.summary())
        self.assert_put_back()
        calls = self.read("calls")      # the installed guard stands down with this one, and only as long
        self.assertIn("ExecStartPre=-/usr/local/sbin/river-lowbatt hold outdoor-run", calls)
        self.assertIn("ExecStopPost=-/usr/local/sbin/river-lowbatt release", calls)

    def test_nobody_answers(self):
        code, screen = self.play("run", "--only", "sms,calls,fm", answers=[])
        self.assertEqual(code, 1)
        self.assertIn("nobody answered twice", self.summary())
        self.assertNotIn("create-call", self.read("calls"))

    def test_emergency_number_is_never_dialled(self):
        code, screen = self.play("run", "--only", "calls", answers=[(r"Type the number", "911")])
        self.assertEqual(screen.count("Refused:"), 3)
        self.assertIn("no number given", self.summary())
        self.assertNotIn("create-call", self.read("calls"))

    def test_no_credit(self):
        self.set("credit", "none")
        self.play("run", "--only", "sms")
        self.assertIn("sms     sent: no", self.summary())
        self.assertIn("RP cause 21): yes", self.summary())

    def test_call_not_answered(self):
        self.set("answers", "no")
        code, screen = self.play("run", "--only", "calls")
        self.assertEqual(code, 0, screen)
        s = self.summary()
        self.assertIn("call 1  answered: no", s)
        self.assertIn("call 2  came in: no", s)
        self.assertEqual(self.read("call1"), "7")

    def test_gps_without_sky(self):
        self.set("sky", "none")
        self.env["SATURDAY_SCALE"] = "0.01"
        code, screen = self.play("run", "--only", "gps")
        self.assertEqual(code, 0, screen)
        self.assertIn("no satellite seen in 4 minutes", self.summary())
        self.assert_put_back()

    def test_engine_lock_is_put_back(self):
        self.set("engine", "all")
        self.play("run", "--only", "gps")
        self.assertIn("--loc-set-engine-lock=none", self.read("calls"))
        self.assertEqual(self.read("engine"), "all")
        self.assertIn("engine lock put back: yes", self.summary())

    def test_gps_found_on_stays_on(self):
        self.set("gps", "on")
        self.set("gps-since", "0")
        self.play("run", "--only", "gps")
        self.assertEqual(self.read("gps"), "on")
        self.assertIn("first start since the phone started: no", self.summary())

    def test_own_data_connection(self):
        for saved, up in (("saved", "c up bbbb-2"), ("", "c up river-saturday-data")):
            with self.subTest(saved or "none"):
                self.set("gsm", saved)
                self.set("calls")
                shutil.rmtree(self.kit / "summary", ignore_errors=True)
                self.play("run", "--only", "mobile")
                calls = self.read("calls")
                self.assertIn(up, calls)
                self.assertEqual("c delete river-saturday-data" in calls, not saved)
                self.assertNotIn("delete bbbb", calls)

    def test_radio_faults(self):
        self.set("fm-weak")
        self.play("run", "--only", "fm")
        self.assertIn("stopped early: weak", self.summary())
        self.assertNotIn("river-fm-audio", self.read("calls").split("systemctl")[0])
        shutil.rmtree(self.kit / "summary")
        self.set("fm-broken")
        code, _ = self.play("run", "--only", "fm,mic")
        self.assertEqual(code, 0)
        self.assertIn("The FM driver did not load", self.summary())
        self.assertIn("mic     headset microphone: skipped", self.summary())


class CallSound(Base):
    """riverX18: the sound step of the calls part, with a made-up sound server and mixer."""

    LEVELS = ("Speaker Digital Volume", "HPOUT1 Digital Volume", "SPK Digital PCM Volume", "SPK Analog PCM Volume")
    TESTS = [(r"Sound test 2 of 3.*Plug the headset in", ""), (r"Sound test 3 of 3", ""), (r"loudspeaker\? y = yes", "y"),
             (r"Do you hear the scratching or tapping", "y")]

    def setUp(self):
        super().setUp()
        self.env["SATURDAY_KERNEL"] = CALLS_KERNEL
        self.kernel_log()
        (self.root / "sys/kernel/debug/dynamic_debug").mkdir(parents=True)
        with open(self.root / "proc/asound/pcm", "a") as f:
            f.write("00-04: VoiceMMode1 (*) :  : playback 1 : capture 1\n")
        for n in (1, 4):
            d = self.root / f"proc/asound/card0/pcm{n}c/sub0"
            d.mkdir(parents=True)
            (d / "status").write_text("closed\n")

    def other_ends(self, _):
        super().other_ends(_)
        (self.root / "proc/asound/card0/pcm4c/sub0/status").write_text("closed\n")

    def go(self, *first, hooks=(), **kw):
        return self.play("run", "--only", "calls", answers=[*first, *self.TESTS, *ANSWERS], hooks=[*hooks, *self.CALLER], **kw)

    def assert_sound_back(self, profile="HiFi (Headphones, Mic)"):
        self.assertEqual(self.read("profile"), profile)
        self.assertEqual((self.read("volume-Earpiece") or "70", self.read("volume-Headphones") or "70"), ("70", "70"))
        self.assertFalse((self.kit / "private/sound-found").exists())
        self.assertNotIn("none", self.read("pactl-server"))        # never a client that could start a server of its own

    def kernel_file(self, part):
        return next(self.kit.glob(f"private/*/kernel-{part}.txt")).read_text()

    def test_three_calls_one_after_the_other(self):
        code, screen = self.go()
        self.assertEqual(code, 0, screen)
        s, calls = self.summary(), self.read("calls")
        for part in ("earpiece", "headset", "loudspeaker"):
            for text in ("answered: yes", "output kept when the call began: yes", "microphone free when the call began: yes", "hears the second phone: yes",
                         "second phone hears this one: yes", "call path opened: yes", "call path errors in the kernel log: 0", "call path closed again: yes",
                         "states: dialing > ringing-out > active > terminated"):
                self.assertIn(f"{part:<7} {text}", s)
            self.assertIn("voice path 6 started", self.kernel_file(part))
            self.assertNotIn("before", self.kernel_file(part))
        for text in ("sound in calls possible: yes", "sound output and levels put back: yes", "earpiece level: 84", "headset level: 76",
                     "loudspeaker digital level, ceiling 817: 577", "loudspeaker analog level, ceiling 8: 0", "call 2  hears the second phone: yes",
                     "call 2  second phone hears this one: yes", "call 2  level: 84", "earpiece level kept when the call began: yes",
                     "call 2  this phone rang aloud: skipped", "call 2  call path opened: yes", "kernel: 7.1.3-riverX18"):
            self.assertIn(text, s)
        self.assertNotIn("withheld", s)
        self.assertNotIn(LOCAL, s)
        self.assertNotIn("voice path", s)
        self.assertEqual(calls.count("voice-create-call"), 3)
        self.assertEqual(self.read("loudest"), "577")
        # what each call began with: output and levels
        for part, want in (("earpiece", "route HiFi (Earpiece, Mic) levels 84 "), ("headset", "route HiFi (Headphones, Mic) levels 64 76,76 "),
                           ("loudspeaker", "route HiFi (Mic, Speaker) levels 64 64,64 577")):
            self.assertIn(want, self.kernel_file(part))
        order = [screen.index(x) for x in ("Sound test 1 of 3, earpiece", "Sound test 2 of 3, headset", "Sound test 3 of 3, loudspeaker", "Last call.")]
        self.assertEqual(order, sorted(order))
        self.assertEqual(set(self.read("buzz")), {"1", "2"})
        self.assert_sound_back()
        self.assert_put_back()

    def test_nobody_hears_river(self):
        """A dead microphone ends the sound tests after the first call, unless the user wants to go on and listen"""
        code, screen = self.go((r"tapping in the second phone", "n"), (r"The second phone heard nothing", ""))
        self.assertEqual(code, 0, screen)
        s = self.summary()
        self.assertIn("earpiece second phone hears this one: no", s)
        self.assertIn("earpiece microphone: SLIMTX1 Input 1: ", s)
        self.assertIn("calls   other sound tests: left out, the second phone heard nothing", s)
        self.assertNotIn("headset states", s)
        self.assert_sound_back()
        shutil.rmtree(self.kit / "summary")
        code, screen = self.go((r"tapping in the second phone", "n"), (r"The second phone heard nothing", "g"))
        self.assertEqual(code, 0, screen)
        self.assertIn("headset states", self.summary())
        self.assert_sound_back()

    def test_no_call_without_enter(self):
        """Each call waits for its own Enter; silence or s is no call."""
        code, screen = self.go((r"Press Enter: River then calls", "s"))
        self.assertEqual(code, 0, screen)
        self.assertNotIn("create-call", self.read("calls"))
        self.assertEqual(self.summary().count("skipped: not started by the user"), 3)
        self.assert_sound_back()
        shutil.rmtree(self.kit / "summary")
        code, screen = self.play("run", "--only", "calls", answers=ANSWERS[:2])
        self.assertEqual(code, 1, screen)
        self.assertNotIn("create-call", self.read("calls"))
        self.assertIn("nobody answered twice", self.summary())
        self.assert_sound_back()

    def test_a_little_louder(self):
        code, screen = self.go((r"Hold River to your ear", "n"), (r"Put the headset on", "n"), (r"little louder now", "y"))
        self.assertEqual(code, 0, screen)
        s = self.summary()
        self.assertIn("earpiece level: 104", s)
        self.assertIn("headset level: 96", s)
        self.assertIn("route HiFi (Earpiece, Mic) levels 84 ", self.kernel_file("earpiece"))
        self.assertIn("route HiFi (Earpiece, Mic) levels 104 ", self.kernel_file("call-2"))     # the level that was heard
        self.assert_sound_back()

    def test_loudspeaker_in_steps_never_above_the_ceiling(self):
        code, screen = self.go((r"loudspeaker\? y = yes", "u"))
        self.assertEqual(code, 0, screen)
        s = self.summary()
        self.assertIn("loudspeaker digital level, ceiling 817: 817", s)
        self.assertIn("loudspeaker analog level, ceiling 8: 8", s)
        self.assertIn("loudest that is allowed", screen)
        self.assertEqual(screen.count("One step louder."), 10)
        self.assertEqual(self.read("loudest"), "817")
        self.assertEqual([self.read("ctl-" + c.replace(" ", "_")) for c in self.LEVELS[2:]], ["577", "0"])
        self.assert_sound_back()

    def test_howling_ends_the_call(self):
        code, screen = self.go((r"loudspeaker\? y = yes", "n"))
        self.assertEqual(code, 0, screen)
        s = self.summary()
        self.assertIn("loudspeaker hears the second phone: no", s)
        self.assertNotIn("loudspeaker second phone hears this one", s)
        self.assertIn("loudspeaker ended from this phone: yes", s)

    def test_profile_that_is_not_quiet(self):
        self.set("loud", "1")
        code, screen = self.go()
        self.assertEqual(code, 0, screen)
        self.assertIn("route HiFi (Mic, Speaker) levels 64 64,64 577", self.kernel_file("loudspeaker"))      # lowered before the call
        self.assert_sound_back()

    def test_loudspeaker_on_at_the_ear_is_refused(self):
        self.set("leaky", "1")
        code, screen = self.go()
        self.assertEqual(code, 0, screen)
        s = self.summary()
        for part in ("earpiece", "headset"):
            self.assertIn(f"{part:<7} problem: this output could not be chosen at its low level", s)
        self.assertEqual(self.read("calls").count("voice-create-call"), 1)      # the loudspeaker's own
        self.assertIn("call 2  skipped: the earpiece could not be chosen", s)
        for never in ("Hold River to your ear", "Put the headset on", "Call River from"):
            self.assertNotIn(never, screen)

    def test_kernel_log_that_refuses_append_mode(self):
        """The emulated device must fail as the real one does, or the tests above prove nothing."""
        for mode, want in (("a", "22"), ("w", "ok")):
            p = subprocess.run([sys.executable, "-c", "import sys\ntry: open(sys.argv[1], sys.argv[2]).close(); print('ok')\nexcept OSError as e: print(e.errno)",
                                str(self.root / "dev/kmsg"), mode], env=self.env, capture_output=True, text=True)
            self.assertEqual(p.stdout.strip(), want, p.stderr)

    def test_app_takes_the_loudspeaker_and_keeps_it(self):
        """The switch back is refused in the call: nobody is told to put anything to an ear."""
        self.set("app-takes-speaker", "1")
        code, screen = self.go()
        s = self.summary()
        self.assertIn("earpiece problem: output or level not proven, the call was ended", s)
        self.assertIn("earpiece output kept when the call began: no", s)
        self.assertIn("earpiece states: dialing > ringing-out > active > terminated", s)
        self.assertIn("call 2  skipped: the earpiece could not be chosen", s)
        for never in ("Hold River to your ear", "Put the headset on", "Call River from"):
            self.assertNotIn(never, screen)

    def test_app_takes_the_loudspeaker_in_the_incoming_call(self):
        self.set("app-takes-speaker", "")
        code, screen = self.go((r"Press Enter: River then calls", "s"),
                               hooks=[(r"Answer on River's screen", lambda _: self.set("app-takes-speaker", "1"))])
        self.assertIn("call 2  problem: output or level not proven, the call was ended", self.summary())
        self.assertNotIn("Hold River to your ear", screen)
        self.assertNotIn("Now hang up on the second", screen)
        self.assertEqual(self.read("call2"), "7")

    def test_volume_that_comes_back(self):
        self.set("volume-returns", "1")
        code, screen = self.go()
        self.assertEqual(code, 0, screen)
        s = self.summary()
        for part, level in (("earpiece", 84), ("headset", 76), ("call 2", 84)):
            self.assertIn(f"{part:<7} level kept when the call began: no", s)
            self.assertIn(f"{part:<7} output kept when the call began: yes", s)
            self.assertIn(f"{part:<7} level: {level}\n", s)
        self.assert_sound_back()

    def test_volume_that_comes_back_between_the_questions(self):
        levels = []

        def back(_):
            self.set("ctl-HPOUT1_Digital_Volume", "120,120")
        def look(_):
            levels.append(self.read("ctl-HPOUT1_Digital_Volume"))
        code, screen = self.go((r"Put the headset on", "n"), hooks=[(r"Put the headset on", back), (r"in the headset now", look)])
        self.assertEqual(code, 0, screen)
        self.assertEqual(levels, ["96,96"])
        shutil.rmtree(self.kit / "summary")
        code, screen = self.go(hooks=[(r"Put the headset on", back), (r"Take the headset off, but", look)])
        self.assertEqual(levels, ["96,96", "76,76"])
        self.assertIn("headset output or level put right during the call: yes", self.summary())

    def test_volume_that_cannot_be_put_right(self):
        """The level is lost in the call and does not go back: the headset stays off."""
        self.set("volume-returns", "1")
        code, screen = self.go(hooks=[(r"Calling\. Answer", lambda _: self.set("stuck", "1"))])
        self.assertIn("earpiece problem: output or level not proven, the call was ended", self.summary())
        for never in ("Hold River to your ear", "Put the headset on"):
            self.assertNotIn(never, screen)

    def test_no_answer_in_a_call_ends_only_that_call(self):
        code, screen = self.play("run", "--only", "calls", hooks=self.CALLER, limit=90,
                                 answers=[(r"Do you hear the scratching or tapping in (River|the headset)\?", None), *self.TESTS, *ANSWERS])
        self.assertEqual(code, 0, screen)
        s = self.summary()
        for part in ("earpiece", "headset", "call 2"):
            self.assertIn(f"{part:<7} hears the second phone: no answer", s)
            self.assertNotIn(f"{part:<7} second phone hears this one", s)
        self.assertIn("loudspeaker second phone hears this one: yes", s)
        self.assertIn("run     result: finished", s)
        self.assertEqual(screen.count("This call ends. The run goes on."), 3)

    def test_loudspeaker_is_low_after_its_call(self):
        low = []
        code, screen = self.go((r"One step louder", "y"), (r"loudspeaker\? y = yes", "u"), hooks=[
            (r"Leave River where it is", lambda _: low.append((self.read("ctl-SPK_Digital_PCM_Volume"), self.read("ctl-SPK_Analog_PCM_Volume"))))])
        self.assertEqual(code, 0, screen)
        self.assertEqual(low, [("577", "0")])
        self.assertIn("loudspeaker digital level, ceiling 817: 617", self.summary())
        self.assertNotIn("from now on never", screen)
        self.assertIn("loudspeaker is off again", screen)

    def test_phone_app_takes_another_output(self):
        self.set("app-chooses", "1")
        code, screen = self.go()
        self.assertEqual(code, 0, screen)
        self.assertIn("earpiece output kept when the call began: no", self.summary())
        self.assertIn("route HiFi (Earpiece, Mic) levels 84 ", self.kernel_file("earpiece"))      # put right while it still rang
        self.assertIn("route HiFi (Headphones, Mic) levels 64 76,76 ", self.kernel_file("headset"))
        self.assert_sound_back()

    def test_recording_is_waited_for(self):
        status = self.root / "proc/asound/card0/pcm1c/sub0/status"
        status.write_text("state: RUNNING\n")
        code, screen = self.go((r"Another app is recording", ""), hooks=[(r"Another app is recording", lambda _: status.write_text("closed\n"))])
        self.assertEqual(code, 0, screen)
        self.assertLess(screen.index("Another app is recording"), screen.index("Calling."))
        shutil.rmtree(self.kit / "summary")
        self.set("calls")
        status.write_text("state: RUNNING\n")
        code, screen = self.go((r"Another app is recording", ""))
        self.assertIn("calls   problem: another app is recording", self.summary())
        self.assertNotIn("create-call", self.read("calls"))
        self.assert_sound_back()

    def test_path_that_does_not_open(self):
        self.set("path", "fails")
        code, screen = self.go()
        self.assertEqual(code, 0, screen)
        s = self.summary()
        self.assertIn("earpiece call path opened: no", s)
        self.assertIn("earpiece call path errors in the kernel log: 2", s)
        self.assertIn("other sound tests: left out, the path did not open", s)
        self.assertEqual(self.read("calls").count("voice-create-call"), 1)
        self.assertIn("call 2  came in: yes", s)
        self.assert_sound_back()

    def test_skipped_with_one_line(self):
        def no_routes():
            self.set("ctl-VoiceMMode1_Capture_Mixer_SLIMBUS_0_TX", "off")
        for change, why in ((lambda: self.env.update(SATURDAY_KERNEL=KERNEL), "calls have no sound on riverX15"), (no_routes, "call profile is not in place"),
                            (lambda: (self.root / "proc/asound/pcm").write_text("00-00: MultiMedia1\n"), "no call stream")):
            with self.subTest(why):
                self.set("calls")
                self.env["SATURDAY_KERNEL"] = CALLS_KERNEL
                shutil.rmtree(self.kit / "summary", ignore_errors=True)
                change()
                code, screen = self.go()
                self.assertEqual(code, 0, screen)
                self.assertEqual(screen.count("The sound step is skipped"), 1)
                self.assertIn(why, self.summary())
                self.assertIn("call 1  answered: yes", self.summary())
                self.assertIn("Call 2 of 2", screen)
                for never in ("set-card-profile", "cset", "set-sink-volume"):
                    self.assertNotIn(never, self.read("calls"))

    def test_stopped_in_a_call(self):
        for number, at in ((signal.SIGINT, r"Do you hear the scratching or tapping in River"), (signal.SIGHUP, r"loudspeaker\? y = yes")):
            with self.subTest(number):
                shutil.rmtree(self.kit / "summary", ignore_errors=True)
                self.set("calls")
                code, screen = self.go(hooks=[(at, lambda pid: os.kill(pid, number))])
                self.assertEqual(code, 1, screen)
                self.assertIn("sound output and levels put back: yes", self.summary())
                calls = self.read("calls")
                self.assertLess(calls.index("--voice-hangup-all"), calls.rindex("set-card-profile"))
                self.assert_sound_back()
                self.assertEqual(self.read("buzz")[-1], "3")

    def test_crash_in_a_call(self):
        """The phone restarts into riverX15: the next start puts back the output that PulseAudio kept on the disk."""
        self.go(hooks=[(r"Do you hear the scratching or tapping in River", lambda pid: os.kill(pid, signal.SIGKILL))])
        self.assertEqual(self.read("profile"), "HiFi (Earpiece, Mic)")
        self.assertTrue((self.kit / "private/sound-found").exists())
        shutil.rmtree(self.kit / "summary")
        self.env["SATURDAY_KERNEL"] = KERNEL
        self.set("guard", "off")
        self.play("run", "--only", "mic")
        self.assertIn("sound output put back after a run that was cut off: yes", self.summary())
        self.assert_sound_back()

    def test_speaker_steps_are_the_reviewed_ones(self):
        source = KIT.parent / "riverX16-voice/phone/speaker-call.sh"
        self.assertEqual((KIT / "phone/speaker-call.sh").read_bytes(), source.read_bytes())


class Guard(Base):
    def guard(self, shell, usb, seconds=1.0):
        line = f"1310: {usb}\n".encode()
        (self.root / "sys/kernel/debug/regmap/0-02/registers").write_bytes(b"\0" * (9 * 0x1310) + line)
        p = subprocess.Popen([shutil.which(shell[0]), *shell[1:], str(self.kit / "guard.sh")], env={**self.env, "GUARD_EVERY": "0.05"},
                             stdout=subprocess.DEVNULL, start_new_session=True)
        time.sleep(seconds)
        os.killpg(p.pid, signal.SIGKILL)        # with a command that it may just have started
        p.wait()
        stop = self.root / "run/river-saturday/STOP"
        return stop.read_text().strip() if stop.exists() else "", "poweroff" in self.read("calls")

    def test_limits(self):
        for shell in SHELLS:
            for uv, ua, temp, usb, want in (
                    (4000000, -300000, 250, "00", ("", False)), (3700000, -100000, 250, "00", ("battery too low", False)),
                    (3600000, -100000, 250, "00", ("battery too low", True)), (3600000, -100000, 250, "10", ("battery too low", False)),
                    (4000000, 0, 430, "00", ("battery too warm", True)), (4000000, 0, 430, "10", ("battery too warm", False)),
                    ("x", 0, 250, "00", ("battery cannot be read", False)), (3600000, 0, 250, "zz", ("battery too low", False))):
                with self.subTest(shell=shell[0], uv=uv, temp=temp, usb=usb):
                    self.set("calls")
                    self.battery(uv, ua, temp)
                    self.assertEqual(self.guard(shell, usb), want, self.read("calls"))


class Desk(Base):
    """kit.sh with the shared phone library and ssh made up: commands run in a folder that plays the phone's home."""

    def setUp(self):
        super().setUp()
        repo, self.home = self.t / "repo", self.t / "home/user"
        (repo / "scripts").mkdir(parents=True)
        (repo / "devices/river").mkdir(parents=True)
        (self.home / ".ssh").mkdir(parents=True)
        (self.home / ".ssh/authorized_keys").write_text("ssh-ed25519 AAAAdesk desk\n")
        sshbin = self.t / "deskbin"
        sshbin.mkdir()
        # the "phone" shell gets this test's home; paths are shortened so that they look like /home/user
        (sshbin / "ssh").write_text(f'#!/bin/bash\nfor c; do :; done\necho "$c" >>{self.fake}/ssh\nHOME={self.home} exec sh -c "$c"\n')
        (sshbin / "tmux").write_text("#!/bin/sh\nexit 1\n")
        for f in sshbin.iterdir():
            f.chmod(0o755)
        (repo / "scripts/river-phone-lib.sh").write_text(
            'SSH=ssh host=phone opts=()\nphone() { ssh phone "$1" </dev/null; }\nas_root() { echo "ROOT $1"; }\n'
            'battery() { :; }\nbackup() { :; }\n')
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "someone@laptop", "-f", str(self.t / "river-key")], check=True)
        shutil.copy(self.t / "river-key.pub", repo / "devices/river/.known_hosts")
        kh = (self.t / "river-key.pub").read_text().split()
        (repo / "devices/river/.known_hosts").write_text(f"phone {kh[0]} {kh[1]}\n")
        self.desk = {"PATH": f"{sshbin}:/usr/bin:/bin", "HOME": str(self.t), "SATURDAY_REPO": str(repo)}

    def do(self, *args):
        return subprocess.run([str(KIT / "kit.sh"), *args], env=self.desk, capture_output=True, text=True, cwd=self.t)

    def test_key(self):
        keys = self.home / ".ssh/authorized_keys"
        for _ in range(2):      # twice: still one line
            self.assertEqual(self.do("add-key", "river-key.pub").returncode, 0)
        lines = keys.read_text().splitlines()
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[1].endswith(" river-saturday-laptop"))
        self.assertNotIn("someone", keys.read_text())
        self.assertEqual(self.do("remove-key").returncode, 0)
        self.assertEqual(keys.read_text(), "ssh-ed25519 AAAAdesk desk\n")

    def test_deploy_fetch_remove(self):
        kit = self.home / "saturday"
        for _ in range(2):
            p = self.do("deploy")
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertEqual({f.name for f in kit.iterdir()} - {"summary", "private"},
                             {"start", "saturday.py", "fm.py", "guard.sh", "buzz.py", "speaker-call.sh", "root.sh", "quiet-profile.sh", "HiFi-calltest.conf"})
            self.assertTrue(os.access(kit / "start", os.X_OK))
            for d, f in (("summary", "20261226-120000.txt"), ("private", "log.txt")):
                (kit / d).mkdir(exist_ok=True)
                (kit / d / f).write_text(d)
        self.assertEqual([f.name for f in self.home.glob(".saturday*")], [])
        p = self.do("rehearse")
        self.assertIn("rehearse --unattended", p.stdout)
        shutil.copytree(KIT, self.t / "kitcopy", ignore=shutil.ignore_patterns("work", "results"))
        p = subprocess.run([str(self.t / "kitcopy/kit.sh"), "fetch"], env=self.desk, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual([f.name for f in (self.t / "kitcopy/results").rglob("*")], ["20261226-120000.txt"])
        self.assertEqual(self.do("remove").returncode, 0)
        self.assertEqual({f.name for f in kit.iterdir()}, {"summary", "private"})

    def test_deploy_during_a_run(self):
        (self.t / "deskbin/tmux").write_text("#!/bin/sh\nexit 0\n")
        self.assertEqual(self.do("deploy").returncode, 1)
        self.assertFalse((self.home / "saturday").exists())
        self.assertEqual([f.name for f in self.home.glob(".saturday*")], [])

    def test_wrong_keys(self):
        (self.t / "two.pub").write_text((self.t / "river-key.pub").read_text() * 2)
        (self.t / "bad.pub").write_text("ssh-ed25519 AAAA'; rm x' me\n")
        for f in ("river-key", "two.pub", "bad.pub", "missing.pub"):
            self.assertEqual(self.do("add-key", f).returncode, 1, f)
        self.assertFalse((self.fake / "ssh").exists())

    def test_usage(self):
        for args in ((), ("deploy", "x"), ("add-key",), ("nonsense",)):
            self.assertEqual(self.do(*args).returncode, 2)


class Start(Base):
    @unittest.skipUnless(shutil.which("tmux"), "needs tmux")
    def test_run_survives_a_lost_link(self):
        """The real tmux on a socket of its own: the terminal goes away, the run goes on, the same command comes back to it."""
        beat = self.t / "beat"
        (self.kit / "saturday.py").write_text(
            f"import sys, time\nprint('HELLO', sys.argv[1:], flush=True)\nfor n in range(200):\n    open({str(beat)!r}, 'a').write('x')\n"
            "    time.sleep(0.05)\n")
        bindir = self.t / "startbin"
        bindir.mkdir()
        (bindir / "sudo").write_text('#!/bin/sh\nshift 2\nexec "$@"\n')
        (bindir / "systemd-run").write_text('#!/bin/sh\nwhile case $1 in --*) true ;; *) false ;; esac; do shift; done\nexec "$@"\n')
        for f in bindir.iterdir():
            f.chmod(0o755)
        env = {"PATH": f"{bindir}:/usr/bin:/bin", "TMUX_TMPDIR": str(self.t), "TERM": "xterm", "HOME": str(self.t)}
        self.addCleanup(subprocess.run, ["tmux", "-L", "saturday", "kill-server"], env=env, capture_output=True)

        def connect(*args):
            pid, fd = pty.fork()
            if pid == 0:
                os.execve("/bin/sh", ["sh", str(self.kit / "start"), *args], env)
            text, end = "", time.monotonic() + 4
            while time.monotonic() < end and "HELLO" not in text:
                if select.select([fd], [], [], 0.1)[0]:
                    text += os.read(fd, 65536).decode(errors="replace")
            os.close(fd)        # the link is lost
            os.waitpid(pid, 0)
            return text
        self.assertIn("['rehearse', '--only', 'fm']", connect("rehearse", "--only", "fm"))
        while not beat.exists():        # HELLO comes a moment before the first beat
            time.sleep(0.05)
        size = beat.stat().st_size
        time.sleep(0.5)
        self.assertGreater(beat.stat().st_size, size)
        text = connect()
        self.assertIn("already going", text)
        self.assertIn("HELLO", text)
        text = connect("--only", "fm")      # no Enter: it stays at the message, the run is not shown over it
        self.assertIn("options were NOT used: --only fm", text)
        self.assertNotIn("HELLO", text)

    def test_call_volume_first(self):
        """root.sh: on riverX18 the quiet call profile once per start of the phone, never on another kernel; a failure is said and does not stop the run."""
        kit, mark = self.kit, self.t / "calls-set"
        (kit / "saturday.py").write_text("import sys\nprint('RUN', sys.argv[1:])\n")
        bindir = self.t / "rootbin"
        bindir.mkdir()

        def go(kernel, code):
            (bindir / "uname").write_text(f"#!/bin/sh\necho {kernel}\n")
            (bindir / "uname").chmod(0o755)
            (kit / "quiet-profile.sh").write_text(f'test -s "$B/HiFi-calltest.conf" || exit 9\necho PASS x\n[ {code} = 0 ] || echo "STOP a reason"\nexit {code}\n')
            p = subprocess.run(["sh", str(kit / "root.sh"), "--only", "fm"], env={"PATH": f"{bindir}:/usr/bin:/bin", "RIVER_CALLS_SET": str(mark)}, capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertIn("RUN ['--only', 'fm']", p.stdout)
            return p.stdout
        self.assertNotIn("volume", go("7.1.3-riverX15-gdfd7223a42f1", 3))
        out = go("7.1.3-riverX18", 3)
        self.assertIn("STOP a reason", out)
        self.assertIn("NOT set", out)
        self.assertFalse(mark.exists())
        self.assertIn("volume: set", go("7.1.3-riverX18", 0))
        self.assertNotIn("volume", go("7.1.3-riverX18", 3))         # once is enough until the next restart

    def test_quiet_profile_is_the_reviewed_one(self):
        for ours, theirs in (("quiet-profile.sh", "phone/quiet-profile.sh"), ("HiFi-calltest.conf", "ucm/HiFi-calltest.conf")):
            self.assertEqual((KIT / "phone" / ours).read_bytes(), (REPO / "build/riverX18" / theirs).read_bytes())

    def test_shells_and_arguments(self):
        for shell in SHELLS:
            for f in ("start", "guard.sh", "speaker-call.sh", "root.sh", "quiet-profile.sh"):
                self.assertEqual(subprocess.run([*shell, "-n", str(KIT / "phone" / f)]).returncode, 0)
            p = subprocess.run([*shell, str(KIT / "phone/start"), "run;reboot"], capture_output=True, text=True)
            self.assertEqual(p.returncode, 2)
            self.assertIn("Not understood", p.stderr)


if __name__ == "__main__":
    unittest.main()
