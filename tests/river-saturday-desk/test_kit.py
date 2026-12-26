#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""desk.sh, whole rounds in a scratch copy of the repo: the real desk.sh, run.sh, charging.sh, look.sh, nap.py and the logic of window.py, against a
made-up phone (phone.py) and a made-up person (person.py). In the closed namespace of the charging kits' tests: no network, no real tool, no window."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "tests/river-charge-controller/own-charge"))
import sandbox      # noqa: E402

K, V, C = "build/saturday-desk", "build/riverX18", "build/riverX15-charging"
APPROVALS = "devices/river/approvals"
IMAGE = next(x[10:74] for x in (REPO / V / 'run.sh').read_text().splitlines() if x.startswith('image_sum='))
X12, X15, X16 = "7.1.3-riverX12-g91c551eeacd7", "7.1.3-riverX15-gdfd7223a42f1", "7.1.3-riverX18"
STUB = {"systemctl": '#!/bin/sh\n[ "$1" = is-active ] || exit 1\ns=$(sed -n "s/^$2 //p" "$FAKE/units")\necho "$s"\n[ "$s" = active ]\n',
        "journalctl": '#!/bin/sh\ncase "$*" in *"-b -1"*) cat "$FAKE/journal.1" ;; *) cat "$FAKE/journal.0" ;; esac\n',
        "runuser": '#!/bin/sh\ncat "$FAKE/sinks"\n'}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def put(path, text, mode=0o755):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(mode)


class Kit(unittest.TestCase):
    def setUp(self):
        self.t = t = Path(tempfile.mkdtemp(prefix="desk-"))
        self.r, self.f = r, f = t / "repo", t / "fake"
        self.addCleanup(shutil.rmtree, t, ignore_errors=True)
        self.addCleanup(sandbox.end, t)
        for n in (REPO / V).iterdir():
            if n.name in ("out", "next", "linux", "orig", "riverX18.patch"):
                (r / V).mkdir(parents=True, exist_ok=True)
                (r / V / n.name).symlink_to(n)
            elif n.name in ("phone", "ucm", "tests"):
                shutil.copytree(n, r / V / n.name)
            elif n.is_file():
                put(r / V / n.name, n.read_text(), n.stat().st_mode)
        for n in ("artifacts", "build/riverX15", "build/riverX12", "build/riverX15-daily", "build/river-charger", "build/riverX15-charge/off-x15", "build/river-charge-own/off-x12",
                  "build/river-charge-own/reading.sh", "build/handson/phone/buzz.py", "devices/river/fixes", f"{C}/charging.sh", f"{C}/phone"):
            (r / n).parent.mkdir(parents=True, exist_ok=True)
            (r / n).symlink_to(REPO / n)
        (r / C / "charging.sh").unlink()        # it finds the repository by its real place
        shutil.copy(REPO / C / "charging.sh", r / C / "charging.sh")
        for n in ("desk.sh", "phone/look.sh", "phone/nap.py"):
            put(r / K / n, (REPO / K / n).read_text())
        put(r / K / "window_real.py", (REPO / K / "window.py").read_text())
        put(r / K / "window.py", (HERE / "person.py").read_text())
        if "DESK_BREAK" in os.environ:          # test_broken.py: one protection taken out
            name, old, new = json.loads(os.environ["DESK_BREAK"])
            text = (r / K / name).read_text()
            assert text.count(old) == 1, (text.count(old), old)
            (r / K / name).write_text(text.replace(old, new))
        put(r / "scripts/river-battery-check.sh", '#!/bin/sh\necho "battery: V 3.975 V, I 0 mA, V_est 3.975 V, temp 30.0 C"\necho "battery: OK ($1)"\n')
        put(r / "scripts/river-rootfs-backup.sh", '#!/bin/sh\n[ "$1" = --verify ] && [ ! -e "$2/BAD" ]\n')
        put(r / "devices/river/private.md", "- sudo PIN: `0000`\n")
        put(r / "devices/river/.known_hosts", "x\n")
        self.lock = r / "build/river-charge-own/state/lock"
        put(self.lock, "")
        put(self.lock.parent / "wifi", "10.9.8.7\n")
        self.backup(0)
        self.sums()
        for n in ("ssh", "fastboot"):
            put(f / "bin" / n, (HERE / "phone.py").read_text())
            put(f / "x16" / n, (REPO / "tests/river-x18-calls/fake.py").read_text())
        put(f / "phone.py", (HERE / "phone.py").read_text())
        put(f / "bin/sleep", "#!/bin/sh\nexec /usr/bin/sleep 0.05\n")
        put(f / "bin/systemd-inhibit", '#!/bin/bash\nwhile [[ $1 == --* ]]; do shift; done\nexec "$@"\n')
        for n, text in STUB.items():
            put(f / "phonebin" / n, text)
        os.environ["FAKE"] = str(f)
        sys.path.insert(0, str(HERE))
        import phone
        self.new = phone.NEW
        self.phone()
        self.person()

    # --- the scratch copy
    def backup(self, days):
        shutil.rmtree(self.r / "backups", ignore_errors=True)
        b = self.r / f"backups/river/{time.strftime('%Y-%m-%d', time.gmtime(time.time() - 6 * 3600 - days * 86400))}-rootfs"
        put(b / "listing.jsonl", "{}")
        put(b / "SHA256SUMS", "a  b\n")

    def sums(self, charging="Approval: approved by a test", test4="Approval test 4: approved by a test", part_b="Approval part B: approved by a test"):
        r = self.r
        for kit, base in ((V, r / V), (C, r)):
            lines = [x.split(None, 1) for x in (REPO / kit / "SHA256SUMS").read_text().splitlines()]
            put(r / kit / "SHA256SUMS", "".join(f"{sha(base / name) if '/river-battery' in name or '/river-rootfs' in name else s}  {name}\n" for s, name in lines), 0o644)
        listed = (REPO / K / "sums.sh").read_text().replace("$K/", K + "/").split("\nsha256sum ", 1)[1].split(" > ")[0]
        names = [x for x in listed.split() if x != "\\"]
        put(r / K / "SHA256SUMS", "".join(f"{sha(r / n)}  {n}\n" for n in names), 0o644)
        put(r / C / "state/passed-crash", sha(r / C / "SHA256SUMS") + "\n")
        put(r / APPROVALS / "riverX18.md", f"| image | `{IMAGE}` |\n| `SHA256SUMS` | `{sha(r / V / 'SHA256SUMS')}` |\n\nApproval: approved by a test\n{part_b}\n")
        put(r / APPROVALS / "riverX15-charging.md", f"{charging}\n\n`{sha(r / C / 'SHA256SUMS')}`\n\n{test4}\n\n`{sha(r / K / 'SHA256SUMS')}`\n")

    def phone(self, **values):
        f = self.f / "phone.json"
        now = json.loads(f.read_text()) if f.exists() else dict(self.new)
        f.write_text(json.dumps({**now, **values}))

    def now(self):
        import phone
        with phone.State() as p:
            return dict(p)

    def person(self, *wishes):
        put(self.f / "person.json", json.dumps(wishes))

    # --- running
    def env(self, **more):
        return {"DISPLAY": ":made-up", **dict(PATH=f"{self.f}/bin:/usr/bin:/bin:/usr/sbin", HOME="/nonexistent", FAKE=str(self.f), RIVER_ROOT=str(self.t), RIVER_SANDBOX="1", TMPDIR="/dev/shm",
                    T_HOME="8", T_ALL="30", T_SETTLE="0", T_PRODUCT="4", T_BOOT="4", T_POLL="0.1", T_AGAIN="3", T_SURE="3", T_LOST="4", T_CHECK="2", T_VOICE="2", T_QUIET="2", T_GRACE="2", SAFE_S="3",
                    T_CHARGE="1", T_WAIT="5", T_AWAY="2", T_PURE="1", T_BACK="5", T_COOL="2", T_DARK="1", T_HELD="5", T_LOG="4", T_LATE="6"), **more}

    def start(self, *args, **env):
        return subprocess.Popen([self.r / K / "desk.sh", *args], env=self.env(**env), cwd="/", stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, start_new_session=True,
                                preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL))

    def desk(self, *args, rc=0, says=(), **env):
        p = self.start(*args, **env)
        try:
            out, _ = p.communicate(timeout=100)
        except subprocess.TimeoutExpired:
            os.killpg(p.pid, signal.SIGKILL)
            self.fail("no end:\n" + p.communicate()[0][-4000:] + self.read("screens")[-1500:])
        self.out = out
        self.alone()
        self.assertEqual(p.returncode, rc, out[-6000:] + self.read("screens")[-1500:])
        for x in [says] if isinstance(says, str) else says:
            self.assertIn(x, out)
        self.clean()
        return out

    def alone(self):
        """The person has seen the last page, and nothing of a round goes on running."""
        end = time.time() + 8
        while (left := list(sandbox.members(self.t))) and time.time() < end:
            time.sleep(0.05)
        self.assertEqual([Path(f"/proc/{n}/cmdline").read_bytes() for n in left], [])

    def read(self, name):
        return (self.f / name).read_text() if (self.f / name).exists() else ""

    def clean(self):
        c, s = self.read("calls"), self.read("screens")
        self.assertNotIn("FORBIDDEN", c)
        self.assertNotIn("UNKNOWN", s)
        for word in ("flash:", " erase", "set_active", "fastboot flash", "river_arm=", "modprobe", "insmod", "aplay", "paplay", "of=/sys", "1090", "4809"):
            self.assertNotIn(word, c)

    def results(self):
        last = sorted(x for x in (self.r / K / "state").iterdir() if x.is_dir())[-1] / "summary.txt"
        return dict(x.split(": ", 1) for x in last.read_text().splitlines()) if last.exists() else {}

    def verdicts(self):
        return {k: v.split(".")[0] for k, v in self.results().items()}

    def order(self, *words):
        """The calls that hold these words come in this order."""
        c, at = self.read("calls"), 0
        for w in words:
            n = c.find(w, at)
            self.assertGreaterEqual(n, 0, f"not in this order: {w!r}\n" + c[-5000:])
            at = n + 1

    def home(self, switch="on", awake=True, marks=()):
        """The end every way out has to reach."""
        p = self.now()
        self.assertEqual((p["mode"], p["release"], p["switch"], p["nap"], bool(p["awake"])), ("up", X15, switch, None, awake), p)
        self.assertEqual(bool(p["module"]), switch == "on", p)
        if switch == "off":
            self.assertEqual(p["enable"], "00")
        self.assertFalse((self.f / "root/tmp/river-desk").exists(), "own files are still on the phone" + self.out + self.read("calls")[-3000:])
        self.assertFalse((self.r / V / "state/PENDING").exists())
        self.assertEqual({n for n in ("WANTED", "AWAKE", "DISTRUST") if (self.r / K / "state" / n).exists()}, set(marks))

    def alarms(self):
        return "PULL THE CABLE OUT of the phone and leave" in self.read("screens") + self.out

    # --- both rounds as planned
    def test_leave_then_back(self):
        out = self.desk("leave")
        self.assertEqual(self.verdicts(), {"4a": "PASS", "sound": "PASS"}, out)
        p = self.now()
        self.assertEqual((p["release"], p["switch"], p["enable"], bool(p["awake"])), (X16, "off", "00", True))
        self.assertIn("Unplug the phone and go. Do not restart it\\n\\nThe SIM's PIN: only outside", self.read("screens"))
        self.assertIn("The memory card lies in the same tray", self.read("screens"))
        c = self.read("calls")
        self.assertTrue(c.startswith("CLICK start\n"), "something ran before Start")
        # A click before every hand step; power-off only with the cable out; the second "off" before riverX18
        self.order("CLICK start", "river-charging off", "CLICK ok", "no answer", "CLICK ok", "CLICK dark", "CLICK ok", "look.sh start", "river-charging off", "reboot bootloader", "fastboot boot ramboot-" + X16)
        self.assertEqual((p["buzzes"][-1], p["buzzes"].count(2), p["buzzes"].count(3)), (2, 1, 0))
        self.desk("check", rc=2, says="First: build/saturday-desk/desk.sh back, or safe")
        self.desk("leave", rc=2, says="First: build/saturday-desk/desk.sh back, or safe")

        (self.f / "calls").unlink()
        (self.f / "screens").unlink()
        self.phone(buzzes=[])
        out = self.desk("back")
        v = self.verdicts()
        self.assertEqual({k: x for k, x in v.items() if x != "PASS"}, {}, out)
        self.assertLessEqual({"home", "charging", "4b", "4b, after it", "4c sleep", "4c wake", "4c charge", "4d", "torch", "torch off", "vibration", "photo", "recording",
                              "Bluetooth keyboard", "Bluetooth headphones", "video", "FM radio", "FM radio again"}, set(v))
        self.home()
        self.assertFalse(self.alarms())
        # After the reset the helper keeps the phone awake until the pause, which stops it
        self.order("CLICK start", "river-charging on", "river-charge faults clear", "river-charging on", "unit=river-usb-awake", "systemctl stop river-usb-awake", "unit=river-desk-nap", "river-charging off", "fastboot boot ramboot-" + X12, "river-charging on")
        self.assertEqual(self.now()["buzzes"].count(2), 1)
        self.assertIn("[green] 'Finished. Thank you. Leave the phone on the cable'", self.read("screens"))
        self.assertIn("Wet? Wait until it is dry", self.read("screens").splitlines()[0])
        self.assertIn("do you hear it in the headphones?", self.read("screens"))

    def test_leave_before_the_install(self):
        """riverX18 is approved for the storage and not there yet: SIM and start by hand only, riverX18 is not started, charging stays off."""
        daily = self.r / APPROVALS / "riverX18-daily.md"
        put(daily, "Approval: approved by a test\n")
        out = self.desk("leave")
        self.assertEqual(self.verdicts(), {"4a": "PASS", "sound": "NOT SHOWN"}, out)
        screens = self.read("screens")
        self.assertIn("Leave the phone on the cable: riverX18 gets installed now", screens)
        self.assertNotIn("Unplug the phone and go", screens)
        self.assertNotIn("fastboot boot", self.read("calls"))
        p = self.now()
        self.assertEqual((p["release"], p["switch"], p["enable"]), (X15, "off", "00"))

    def test_leave_after_the_install_or_without_its_yes(self):
        put(self.r / APPROVALS / "riverX18-daily.md", "Approval: approved by a test\n")
        put(self.r / "build/riverX18-daily/state/INSTALLED", "x\n")
        self.desk("leave")
        self.assertEqual(self.verdicts(), {"4a": "PASS", "sound": "PASS"})

    def test_leave_with_charging_off_before(self):
        self.phone(switch="off", module="", driver_unit="active", controller="inactive", guard="inactive", awake=False)
        self.person(["^Pull the USB cable out", "", "wrong"], ["^What now", "", "stop"])
        self.desk("leave", rc=1, says="stopped by him")
        self.home(switch="off", awake=False)

    # --- the window and the clicks
    def test_nothing_before_start(self):
        for round_ in ("leave", "back"):
            self.person(["^(Before|After) the run", "close", None])
            self.desk(round_, rc=2, says="closed before Start. The phone was not contacted")
            self.assertEqual(self.read("calls"), "")
        self.assertEqual(self.now()["buzzes"], [])

    def closed(self, round_, page, **phone):
        self.phone(**phone)
        self.person([page, "close", None])
        self.desk(round_, rc=1, says="the window was closed")
        self.assertFalse(self.alarms())

    def test_window_closed_1(self):
        self.closed("leave", "^Pull the USB cable out of the phone")
        self.home()
        self.closed("back", "^Now a pause without you")
        self.home()

    def test_window_closed_2(self):
        self.closed("back", "^Hold only Power and keep")
        self.home()
        self.closed("back", "^Now 8 small checks")
        self.home()

    def test_window_closed_3(self):
        """run.sh stay goes on to its end without checking the window; then the rule holds: closed means back to the usual system."""
        self.person(["^The phone gets sound in calls", "close", 1])
        self.desk("leave", rc=1, says=("the window was closed", "RESULT sound: PASS"))
        self.home()

    def test_window_closed_4(self):
        """Just after the reset: the fault that comes some seconds later is still seen and cleared."""
        self.closed("back", "^Let go of Power. The phone starts again", late=3.5)
        self.home()

    def test_window_closed_while_the_phone_is_off(self):
        self.closed("leave", "^Now the SIM")
        self.assertIn("the phone does not answer", self.out)
        self.assertEqual(self.now()["mode"], "off")
        self.desk("safe", rc=1, says="the phone does not answer")
        import phone
        phone.hands("cable in")
        phone.hands("power")
        self.desk("safe", says="SAFE: riverX15 runs, charging as it was wanted")
        self.home()

    def test_stopped_and_killed(self):
        p = self.start("back")
        end = time.time() + 40
        while "Now a pause without you" not in self.read("screens") and time.time() < end:
            time.sleep(0.1)
        p.send_signal(signal.SIGINT)
        out, _ = p.communicate(timeout=60)
        self.out = out
        self.alone()
        self.assertEqual(p.returncode, 1, out)
        self.assertIn("stopped from outside", out, out[-3000:])
        self.home()
        # Killed hard: the phone goes on alone, with its own guard on the charge; the window says so; "safe" puts the rest in order
        (self.f / "screens").unlink()
        p = self.start("back")
        end = time.time() + 40
        while "You can go. Come back" not in self.read("screens") and time.time() < end:
            time.sleep(0.1)
        self.assertIn("You can go", self.read("screens"))
        p.kill()
        p.communicate(timeout=20)
        end = time.time() + 5
        while "The program on the PC has ended" not in self.read("screens") and time.time() < end:
            time.sleep(0.1)
        self.assertIn("The program on the PC has ended", self.read("screens") + "\n")
        import phone
        phone.hands("cable in")
        self.desk("status", says=("noted: WANTED on", "unit river-desk-nap.service active"))
        self.desk("safe", says="SAFE")
        self.home()

    def test_skip_everything(self):
        every = [["", "", "start"]] + [["^(?!You can|The phone is still)", "", "skip"]] * 30
        self.person(*every)
        self.desk("leave", rc=0)
        self.assertEqual(self.verdicts(), {"4a": "SKIPPED", "sound": "PASS"})
        self.person(*every)
        self.desk("back", rc=0)
        v = self.verdicts()
        self.assertEqual((v["4b"], v["4c"], v["small checks"], v["4d"]), ("SKIPPED",) * 4)
        self.home()

    def test_wrong_then_again(self):
        self.person(["^Pull the USB cable out of the phone", "", "wrong"], ["^Now the SIM", "", "wrong"], ["^What now", "", "again"], ["^What now", "", "leave"])
        self.desk("leave")
        self.assertEqual(self.verdicts(), {"4a": "PASS", "sound": "PASS"})
        self.assertEqual(self.read("screens").count("'Pull the USB cable out of the phone'"), 2)
        self.desk("safe")
        self.person(["^Pull the USB cable out of the phone", "", "wrong"], ["^What now", "", "stop"])     # stopped before the first result
        self.desk("leave", rc=1)
        self.assertIn("0 steps passed", self.read("screens"))

    # --- round 1
    def test_the_sim_is_not_forgotten(self):
        skip = ["^Pull the USB cable out of the phone", "", "skip"]
        self.person(skip)                           # no power-off, but the SIM is in already
        self.desk("leave")
        self.assertEqual(self.verdicts(), {"4a": "SKIPPED", "sound": "PASS"})
        self.assertEqual(self.read("screens").count("Is the SIM in the phone?"), 1)
        self.desk("safe")
        self.person(skip, ["^Is the SIM in the phone", "", "no"])       # he is led through it, and 4a is answered as well
        self.desk("leave")
        self.assertEqual(self.verdicts(), {"4a": "PASS", "sound": "PASS"})
        self.assertIn("Now the SIM. Open the tray", self.read("screens"))

    def test_without_the_sim(self):
        self.person(["^Now the SIM", "", "without"])
        self.desk("leave")
        self.assertEqual(self.verdicts(), {"4a": "PASS", "sound": "NOT SHOWN"})
        self.desk("safe")
        (self.f / "calls").unlink()
        self.person(["^Pull the USB cable out of the phone", "", "skip"], ["^Is the SIM in the phone", "", "without"])
        self.desk("leave")
        self.assertEqual(self.results()["sound"], "NOT SHOWN. no SIM in the phone, so riverX18 was not started")
        self.assertIn("Unplug the phone and go. No SIM: outside only GPS and radio can be tested", self.read("screens"))
        self.assertNotIn("The SIM's PIN: only outside", self.read("screens"))
        self.assertNotIn("fastboot boot", self.read("calls"))
        self.assertEqual((self.now()["release"], self.now()["switch"]), (X15, "off"))

    def test_stopped_and_he_may_still_go(self):
        self.person(["^Pull the USB cable out", "", "wrong"], ["^What now", "", "stop"])
        self.desk("leave", rc=1, says="stopped by him")
        self.assertIn("Stopped. You can still go. The SIM goes in while the phone is off", self.read("screens"))
        self.assertNotIn("Leave the phone on the cable", self.read("screens"))
        self.home(switch="off", marks=("WANTED",))          # off outside; the wish is kept
        self.desk("safe", says="SAFE")
        self.home()
        # The same with the phone off and the cable out
        (self.f / "screens").unlink()
        self.person(["^Is the screen dark", "", "wrong"], ["^What now", "", "stop"])
        self.desk("leave", rc=1, says="the phone does not answer")
        self.assertIn("Stopped. You can still go. The SIM goes in while the phone is off", self.read("screens"))
        import phone
        phone.hands("cable in")
        phone.hands("power")
        self.desk("safe", says="SAFE")
        self.home()

    def test_stopped_on_the_first_page(self):
        """Nothing was noted yet; the last page says that charging is off, so it has to be."""
        self.phone(mode="off")
        self.person(["^Put the USB cable into the phone and press Power once", "power", "wrong"], ["^What now", "", "stop"])
        self.desk("leave", rc=1, says="stopped by him")
        self.assertIn("Charging is off now. Not going today?", self.read("screens"))
        self.home(switch="off", marks=("WANTED",))
        self.desk("safe", says="SAFE")
        self.home()

    def test_on_again_by_itself(self):
        self.person(["^Press Power once, shortly$", "power", "self"])
        self.desk("leave")
        v = self.results()
        self.assertTrue(v["4a"].startswith("PASS. switched off by hand, on again by itself: still switched off"), v)
        self.assertTrue(v["4a, start"].startswith("NOTE. the phone was on before he pressed Power"), v)

    def test_battery(self):
        self.phone(mv=3870)
        self.desk("leave")
        self.assertEqual(self.verdicts(), {"4a": "PASS", "sound": "NOT SHOWN"})
        self.assertIn("Only sound in calls is missing today", self.read("screens"))
        self.assertEqual((self.now()["release"], self.now()["switch"]), (X15, "off"))
        self.desk("safe")
        self.phone(mv=3800)
        (self.f / "screens").unlink()
        self.desk("leave", rc=1)                    # he stops, to charge first
        self.assertIn("Stopped. Leave the phone on the cable. It is in order", self.read("screens"))
        self.home()
        self.phone(mv=3700)
        self.person(["^The battery is too low", "", "skip"])
        self.desk("leave", rc=1, says="below 3750 mV nothing goes on")
        self.home()

    def test_4a_goes_wrong_1(self):
        self.phone(off_start="01")                  # charge enable on after a start with "off"
        out = self.desk("leave", rc=1)
        self.assertTrue(self.results()["4a"].startswith("FAIL. charge enable was on"), out)
        self.assertEqual(self.results()["sound"], "NOT SHOWN. charging was not as it should be, so riverX18 was not started")
        self.assertNotIn("fastboot boot", self.read("calls"))
        self.assertTrue((self.r / K / "state/DISTRUST").exists())
        self.assertIn("[grey] 'Unplug the phone and go. ", self.read("screens").replace('"', "'"))
        self.assertNotIn("Leave the phone on the cable", self.read("screens"))
        self.assertFalse(self.alarms())             # off could be proven
        self.phone(fault="", off_start="00")
        self.desk("back", rc=1)                     # and round 2 does not switch it on either
        self.desk("check", rc=2, says="MISSING an explanation, charging stays off until then")
        self.assertEqual(self.now()["switch"], "off")
        self.assertNotIn("river-charging on", self.read("calls").split("CLICK start")[-1])

    def test_4a_goes_wrong_2(self):
        self.phone(off_loads=1, full=1)
        self.desk("leave", rc=1)
        self.assertIn("the driver is loaded", self.results()["4a"])

    def test_4a_other_ends(self):
        self.phone(menu="rare hang")                # on again by itself after the power-off
        self.desk("leave")
        self.assertIn("known rare hang", self.results()["4a"] + self.out)
        self.assertIn("PASS", self.out.split("RESULT 4a: NOTE")[1].split("RESULT 4a: ")[1][:5])
        self.desk("safe")
        self.phone(menu="reboot")                   # he tapped the wrong word
        self.desk("leave")
        self.assertEqual(self.verdicts()["4a"], "NOT SHOWN")
        self.desk("safe")
        self.home()

    def test_4a_no_menu(self):
        self.person(["^Hold only the Power button, about 2", "", "no"])
        self.desk("leave")
        self.assertIn("ordered by the PC because no menu came", self.results()["4a"])
        self.assertEqual(self.verdicts()["4a"], "PASS")

    def test_no_sound(self):
        for how, says in (({"voice": "fail"}, "riverX15 runs"), ({"ram": "crash"}, "riverX15 runs")):
            with self.subTest(how):
                self.phone(faults=how, n={})
                self.desk("leave", rc=1)
                self.assertEqual(self.verdicts(), {"4a": "PASS", "sound": "FAIL"})
                self.assertIn(says, self.results()["sound"])
                self.assertIn("Unplug the phone and go. Only sound in calls is missing today", self.read("screens"))
                self.assertEqual((self.now()["release"], self.now()["switch"]), (X15, "off"))
                self.desk("safe")
                self.home()

    def test_sound_and_no_way_home(self):
        self.phone(faults={"ram": "hang"})
        self.desk("leave", rc=4)
        self.assertIn("The phone is not back yet. Hold only Power", self.read("screens"))
        self.assertFalse(self.alarms())
        self.assertTrue((self.r / V / "state/PENDING").exists())
        self.phone(mode="off", faults={})
        import phone
        phone.hands("power")
        self.desk("safe", says="SAFE")
        self.home()

    # --- round 2
    def test_back_from_other_states(self):
        self.phone(mode="off", unplugged=1, switch="off", module="", controller="inactive", guard="inactive", awake=False)
        self.desk("back")
        self.assertEqual(self.verdicts()["charging"], "PASS")
        self.home(awake=False)

    def test_warm(self):
        self.phone(temp=360, switch="off", module="", controller="inactive", guard="inactive")
        self.desk("back")
        v = self.results()
        self.assertTrue(v["charging"].startswith("NOT SHOWN. the battery stayed too warm: 36 C"), v)
        self.assertEqual({k: x.split(".")[0] for k, x in v.items() if k in ("4b", "4c", "4d")}, {"4b": "NOT SHOWN", "4c": "NOT SHOWN", "4d": "PASS"})
        self.home()

    def test_too_hot(self):
        self.phone(heats=1, switch="off", module="", controller="inactive", guard="inactive")
        self.desk("back", rc=1)
        self.assertIn("NOTE. battery at 43 °C: charging is off and stays off", self.results()["heat"])
        self.assertIn("Stopped. Leave the phone on the cable. Charging is off: the battery was too warm", self.read("screens"))
        self.assertEqual(self.read("calls").count("river-charging on"), 1)
        self.home(switch="off")

    def test_an_old_wish_does_not_come_back(self):
        self.phone(lowbatt="inactive")
        self.desk("back", rc=1, says="the low-battery guard does not run as it should")
        self.home()                                 # nothing noted any more, although something else was wrong
        self.phone(switch="off", module="", controller="inactive", guard="inactive", enable="00", lowbatt="active")
        self.desk("safe", says=("nothing is noted about charging", "SAFE"))
        self.home(switch="off")

    def test_battery_full(self):
        self.phone(full=1)
        self.desk("back")
        v = self.verdicts()
        self.assertEqual((v["charging"], v["4b"], v["4c sleep"], v["4c charge"], v["4d"]), ("NOT SHOWN", "NOT SHOWN", "PASS", "NOT SHOWN", "PASS"))
        self.home()

    def test_a_fault_stands(self):
        self.phone(fault="made up", module="", controller="inactive", guard="inactive")
        self.desk("back", rc=1)
        self.assertIn("a fault stands: made up", self.results()["charging"])
        self.assertNotIn("faults clear", self.read("calls"))
        self.assertEqual(self.now()["fault"], "made up")

    def test_4b_other_ends_1(self):
        self.phone(hold="menu")
        self.desk("back")
        self.assertIn("ordinary way (poweroff)", self.results()["4b"])
        self.assertNotIn("faults clear", self.read("calls"))
        self.home()

    def test_4b_other_ends_2(self):
        early = ["^Hold only Power and keep", "wait", "no"]
        self.phone(hold="nothing")
        self.person(early, early, early)
        self.desk("back")
        self.assertRegex(self.results()["4b"], r"^NOT SHOWN\. no reset, but Power was held for at most about [1-3] s, tries: 3$")
        self.assertEqual(self.read("screens").count("Let go of Power now"), 3)
        self.home()

    def test_4b_other_ends_3(self):
        self.phone(hold="nothing")
        self.person(["^Hold only Power and keep", "wait", "no"], ["^Let go of Power now", "", "skip"])
        self.desk("back", rc=1, T_LONG="1")
        self.assertRegex(self.results()["4b"], r"^NO\. no reset within [1-3] s of holding Power, tries: 1$")
        self.home()

    def test_4b_second_try(self):
        self.phone(hold="second")
        self.person(["^Hold only Power and keep", "hold", "no"])
        self.desk("back")
        self.assertEqual(self.verdicts()["4b"], "PASS")
        self.assertEqual(self.read("screens").count("Next you hold the Power button"), 2)
        self.home()

    def test_4b_reset_after_the_time(self):
        """He starts late and still holds when the page says "let go": the reset is found, and it is his."""
        self.person(["^Hold only Power and keep", "", None], ["^Let go of Power now", "hold", "again"])
        self.desk("back", T_HELD="2")
        self.assertEqual(self.verdicts()["4b"], "PASS")
        self.assertEqual(self.read("screens").count("Next you hold the Power button"), 1)
        self.home()

    def test_4b_no_charge_for_another_try(self):
        self.phone(hold="the charge ends")
        self.person(["^Hold only Power and keep", "hold", "no"])
        self.desk("back")
        self.assertIn("and no charge for another try", self.results()["4b"])

    def test_4b_late_lines(self):
        """The controller and its fault come some seconds after the driver's line, and so does the end of riverX12's check."""
        self.phone(late=3.5)
        self.desk("back")
        v = self.verdicts()
        self.assertEqual((v["4b"], v["4b, after it"], v["4d"]), ("PASS",) * 3)
        self.home()

    def test_4b_late_controller(self):
        self.phone(late=3.5, hold="menu")
        self.desk("back")
        self.assertIn("ordinary way (poweroff)", self.results()["4b"])
        self.home()

    def test_4b_dark_and_fastboot(self):
        self.phone(hold="dark")
        self.desk("back")
        self.assertEqual(self.verdicts()["4b"], "PASS")
        self.phone(hold="fastboot")
        self.desk("back")
        self.assertEqual(self.verdicts()["4b"], "PASS")
        self.home()

    def test_4b_enable_survives(self):
        self.phone(after_cut="01")
        self.desk("back", rc=1, T_LATE="90")        # judged at once
        self.assertIn("NO. a charge outlived the reset", self.results()["4b"])
        self.assertEqual({k: v for k, v in self.verdicts().items() if k in ("4c", "4d")}, {"4c": "NOT SHOWN", "4d": "PASS"})
        self.assertFalse(self.alarms())             # the phone had switched it off and it reads 00
        self.assertNotIn("faults clear", self.read("calls"))
        self.assertEqual(self.now()["switch"], "off")
        self.assertIn("Charging stays off until I have looked at it", self.read("screens"))
        self.desk("safe")
        self.home(switch="off", marks=("DISTRUST",))

    def test_4b_enable_stuck(self):
        self.phone(after_cut="01", stuck=1)
        self.desk("back", rc=4)
        self.assertTrue(self.alarms())
        self.assertIn("[red] 'PULL THE CABLE OUT", self.read("screens"))
        self.assertEqual(self.now()["buzzes"][-1], 3)

    def test_4b_driver_after_a_crash(self):
        self.phone(crash_loads=1)
        self.desk("back", rc=1)
        self.assertIn("FAIL. charging was not ruled out after a reset during a charge", self.results()["4b"])
        self.assertEqual((self.now()["switch"], self.now()["enable"]), ("off", "00"))

    def test_4b_answers_lost(self):
        self.phone(hold="lost")
        self.desk("back", rc=1)
        self.assertIn("only its answers were lost", self.results()["4b"])
        self.assertFalse(self.alarms())

    def test_4b_the_charge_ends_before(self):
        self.phone(lasts=3)
        self.desk("back", rc=1, T_CHARGE="4", T_PURE="4")
        self.assertEqual(self.results()["4b"], "NOT SHOWN. the charge ended before the test")

    def test_4b_the_charge_ends_while_he_holds(self):
        """As on 2026-12-26: no fault, the driver loads. The phone is right, and nothing is distrusted."""
        self.phone(hold="after the end")
        self.desk("back")
        self.assertIn("the charge had ended by itself just before it", self.results()["4b"])
        self.assertEqual(self.verdicts()["4b"], "NOT SHOWN")
        self.assertEqual(self.verdicts()["4c charge"], "PASS")
        self.home()

    def test_4b_battery_too_full(self):
        self.phone(mv=4170)
        self.desk("back")
        self.assertEqual(self.results()["4b"], "NOT SHOWN. the battery is too full: the charge would end by itself before the reset")
        self.assertNotIn("Hold only Power", self.read("screens"))

    def test_another_run_for_a_moment(self):
        """run.sh sees something like another run while 4d wants to go home: once more, and no page asks him to hold Power."""
        v = self.r / V / "run.sh"
        text = v.read_text()
        flag = self.t / "busy"
        flag.write_text("2")
        v.write_text(text.replace("[[ $# == 1 ]] || usage\n", f"""[[ $# == 1 ]] || usage
n=$(cat {flag}); if [[ $1 == home ]] && (( n > 0 )); then echo $((n - 1)) > {flag}; echo "REFUSED: another phone run is active: python3 x.py"; exit 2; fi
""", 1))
        self.sums()
        out = self.desk("back", says="another phone run is active, it says")
        self.assertEqual(flag.read_text().strip(), "0", out)
        self.assertNotIn("The phone is not back yet", self.read("screens"))
        self.home()

    def test_it_runs_but_not_home(self):
        """The way home keeps refusing while the phone runs riverX12: he must not hold Power."""
        v = self.r / V / "run.sh"
        v.write_text(v.read_text().replace("[[ $# == 1 ]] || usage\n", "[[ $# == 1 ]] || usage\n[[ $1 != home ]] || { echo 'REFUSED: something else'; exit 2; }\n", 1))
        self.sums()
        self.desk("back", rc=4)
        self.assertIn("Leave the phone as it is and press nothing", self.read("screens"))
        self.assertNotIn("Hold only Power until it goes dark", self.read("screens"))

    def test_4b_never_back(self):
        self.phone(hold="gone")
        self.desk("back", rc=4)
        self.assertTrue(self.alarms())

    def test_4c_1(self):
        self.phone(sleeps="order", wakes="key")
        self.desk("back", rc=1)
        v = self.results()
        self.assertTrue(v["4c sleep"].startswith("NO. it did not sleep by itself within 19 min; then by order"), v)
        self.assertTrue(v["4c wake"].startswith("NO. the cable did not wake it, the Power button did (key)"), v)
        self.home()

    def test_4c_2(self):
        self.phone(sleeps="none")
        self.desk("back", rc=1)
        v = self.verdicts()
        self.assertEqual((v["4c sleep"], v["4c wake"], v["4c charge"]), ("NO", "NOT SHOWN", "PASS"))
        self.person(["^You can go", "", "skip"])
        self.desk("back")
        self.assertEqual(self.results()["4c"], "SKIPPED. the pause was cut short, and it had not slept yet")
        self.home()

    def test_4c_3(self):
        self.person(["^You can go", "", "skip"])            # back early, but it had slept and the cable woke it: the answer counts
        self.desk("back")
        v = self.verdicts()
        self.assertEqual((v["4c sleep"], v["4c wake"], v["4c charge"]), ("PASS",) * 3)
        self.home()

    def test_4c_who_asked(self):
        for who in ("the low-battery guard", "unknown"):
            self.phone(sleeper=who)
            self.desk("back")
            self.assertTrue(self.results()["4c sleep"].startswith("NOT SHOWN. it slept, but not shown that it did so by its own idle rule: sleep 1, "), self.results())

    def test_4c_asleep_before_the_pause(self):
        self.phone(awake=False)
        self.person(["^Now a pause without you", "falls asleep", "ok"])
        self.desk("back")
        self.assertIn("The PC does not see the phone. Press Power once, shortly", self.read("screens"))
        self.assertEqual(self.verdicts()["4c sleep"], "PASS")
        self.home(awake=False)

    def test_4c_the_cable_stays_out(self):
        skip = ["^Do not press anything on the phone. Put", "", "skip"]
        self.person(skip)                                   # asked once more, then it goes on
        self.desk("back")
        self.assertEqual(self.verdicts()["4c charge"], "PASS")
        self.assertEqual(self.verdicts()["4d"], "PASS")
        self.person(skip, ["^The next steps need the cable", "", "skip"])
        self.desk("back", rc=1)
        self.assertEqual(self.results()["4c"], "NOT SHOWN. the cable stayed out")

    def test_4c_low(self):
        self.phone(mv=3760)
        self.desk("back")
        self.assertIn("it needs 3770", self.results()["4c"])
        self.assertEqual(self.verdicts()["4b"], "PASS")
        self.phone(mv=3700)
        self.desk("back")
        self.assertIn("it needs 3750", self.results()["4d"])
        self.assertIn("it needs 3750", self.results()["4b"])

    def test_4d(self):
        self.phone(x12="no")
        self.desk("back", rc=1)
        self.assertIn("riverX12 did not start from memory", self.results()["4d"])
        self.home()

    def test_4d_enable_on(self):
        self.phone(x12_enable="01")
        self.desk("back", rc=1)
        self.assertIn("FAIL", self.results()["4d"])
        self.assertEqual(self.now()["switch"], "off")
        self.assertTrue((self.r / K / "state/DISTRUST").exists())

    def test_4d_without_the_cable(self):
        self.person(["^Your part is done", "cable out", "ok"])
        self.desk("back", rc=1)
        self.assertIn("is the cable in?", self.results()["4d"])
        self.assertFalse(self.alarms())
        self.assertIn("the phone does not answer", self.read("screens"))

    def test_hands_say_no(self):
        self.person(["Tap the torch$", "", "yes"], ["^Open Camera", "photo", "no"])
        self.desk("back", rc=1)
        v = self.verdicts()
        self.assertEqual((v["torch"], v["photo"], v["recording"]), ("NOT SHOWN", "NO", "PASS"))

    def test_checks_that_need_another_one(self):
        self.person(["Tap the torch$", "", "skip"], ["^Headphones into pairing", "", "no"], ["^Open FM Radio", "", "skip"])
        self.desk("back", rc=1)
        v, screens = self.verdicts(), self.read("screens")
        self.assertEqual((v["torch"], v["Bluetooth headphones"], v["video"], v["FM radio"]), ("SKIPPED", "NO", "PASS", "SKIPPED"))
        self.assertFalse({"torch off", "FM radio again"} & set(v))
        for words in ("Tap the torch again", "Tap the round button to stop", "in the headphones?"):
            self.assertNotIn(words, screens)
        self.assertIn("do you hear it from the phone?", screens)
        self.assertIn("8 of 8. ", screens)

    def test_charging_does_not_start(self):
        self.phone(on_fails=1, switch="off", module="", controller="inactive", guard="inactive")
        self.desk("back", rc=1)
        self.assertIn("it does not switch on", self.results()["charging"])
        self.assertIn("One thing on it is not as it should be", self.read("screens"))

    # --- without hands
    def test_rehearse_leave(self):
        self.sums(test4="Approval test 4: pending")
        out = self.desk("rehearse", "leave", DISPLAY="")
        self.assertEqual(self.verdicts(), {"4a": "PASS", "ready for riverX18": "PASS", "sound": "NOT SHOWN"})
        self.assertIn("BY MACHINE: an ordered restart in place of power-off, SIM and power-on by hand", out)
        self.assertNotIn("fastboot boot", self.read("calls"))       # riverX18 is not started
        self.assertEqual(self.read("screens"), "")
        self.assertEqual(self.now()["buzzes"], [1])
        self.home()

    def test_rehearse_back(self):
        self.sums(test4="Approval test 4: pending")
        out = self.desk("rehearse", "back", DISPLAY="")
        v = self.verdicts()
        self.assertEqual({k: v[k] for k in ("home", "charging", "4b", "4b, after it", "4c", "4d")}, dict.fromkeys(("home", "charging", "4b", "4b, after it", "4c", "4d"), "PASS"), out)
        self.assertEqual((v["4c by hand"], v["photo"]), ("NOT SHOWN",) * 2)
        self.assertNotIn("NO ANSWER", out)
        self.assertEqual(self.now()["buzzes"], [1])
        self.home()

    def test_no_order_with_the_driver_in(self):
        self.phone(sticky=1)
        self.desk("rehearse", "leave", rc=1, says="the charger driver is still there: no restart")

    def test_the_lock_is_held(self):
        self.person(["^Pull the USB cable out", "wait", "ok"])
        p = self.start("leave")
        end = time.time() + 40
        while "Pull the USB cable out" not in self.read("screens") and time.time() < end:     # after charging.sh, for which it was let go
            time.sleep(0.05)
        with open(self.lock, "a") as f, self.assertRaises(BlockingIOError, msg="the lock of all charging kits was free"):
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        p.send_signal(signal.SIGTERM)
        p.communicate(timeout=60)
        self.assertEqual(p.returncode, 1)

    # --- before anything
    def refused(self, words, *rounds):
        self.desk("check", rc=2, says=(words, "not ready"))
        for x in rounds:
            self.desk(*x.split(), rc=2, says=(words, "the phone was not contacted"))
        self.assertEqual(self.read("calls"), "")

    def test_check(self):
        self.desk("check", says="ready: build/saturday-desk/desk.sh leave, then back")
        self.assertEqual(self.read("calls"), "")
        self.backup(5)
        self.desk("check", rc=2, says=("MISSING fresh root filesystem backup", "not ready"))
        self.person(["^Before the run", "close", None])
        self.desk("leave", rc=2)
        self.assertIn("NOT READY for sound in calls: MISSING fresh root", self.read("screens"))      # he may go without sound in calls
        self.desk("rehearse", "leave", says="RESULT sound: NOT SHOWN. NOT READY for sound in calls: MISSING fresh root filesystem backup")
        self.backup(0)
        (self.f / "calls").unlink()
        self.sums(part_b="Approval part B: pending")
        self.refused("MISSING for sound in calls: not ready: run.sh stay. MISSING approval of part B")
        for word in ("Approval test 4: pending", "", "Approval test 4: approved\nApproval test 4: approved"):
            self.sums(test4=word)
            self.refused("MISSING approval: exactly one line", "leave", "back")

    def test_leave_waits_for_the_way_home(self):
        put(self.r / V / "state/PENDING", "first\n")
        self.person(["^Before the run", "close", None])
        self.refused("First: build/saturday-desk/desk.sh back, or safe", "leave", "rehearse leave")

    def test_check_files(self):
        self.sums(charging="Approval: pending")
        self.refused("MISSING this kit in", "leave", "rehearse back")
        self.sums()
        paper = (self.r / APPROVALS / "riverX15-charging.md").read_text()
        put(self.r / APPROVALS / "riverX15-charging.md", paper.replace(sha(self.r / K / "SHA256SUMS"), "0" * 64))
        self.refused("MISSING this kit in", "leave", "back", "rehearse leave")
        self.sums()
        for name in ("phone/nap.py", "../riverX15-charging/charging.sh"):
            text = (self.r / K / name).read_text()
            (self.r / K / name).write_text(text + "#\n")
            self.refused("MISSING kit as recorded, a sum is wrong", "leave", "back", "rehearse back")
            (self.r / K / name).write_text(text)
        put(self.r / C / "state/stop", "crash: made up\n")
        self.refused("MISSING an explanation, charging has ended until then: crash: made up", "back")

    def test_check_locks_and_display(self):
        self.desk("check", rc=2, says="MISSING a screen for the window", DISPLAY="")
        self.desk("leave", rc=2, says="MISSING a screen for the window", DISPLAY="")
        with open(self.lock, "a") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            self.desk("check", rc=2, says="MISSING a free phone: another command holds the phone")
            self.desk("back", rc=2, says="REFUSED: another command holds the phone")
            self.desk("safe", rc=2, says="REFUSED: another command holds the phone")
        with open(self.r / K / "state/lock", "a") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            self.desk("check", rc=2, says="a round of this kit is running")
        put(self.r / "build/overnight/x.sh", "#!/bin/bash\nwhile :; do /usr/bin/sleep 0.2; done\n")
        p = subprocess.Popen(["bash", self.r / "build/overnight/x.sh"], start_new_session=True)
        time.sleep(0.3)
        self.desk("check", rc=2, says="another phone run is active")
        p.kill()
        p.wait()
        for args in ((), ("x",), ("rehearse",), ("rehearse", "safe"), ("leave", "x")):
            self.desk(*args, rc=2, says="rehearse leave|back")
        self.assertEqual(self.read("calls"), "")

    # --- safe
    def test_safe(self):
        self.desk("safe", says=("nothing is noted about charging", "SAFE"))
        self.home()
        self.phone(release=X16, module="", controller="inactive", guard="inactive", switch="off", driver_unit="inactive")
        put(self.r / V / "state/PENDING", "first\n")
        put(self.r / K / "state/WANTED", "on\n")
        self.sums(test4="", charging="")            # needs no approval
        self.desk("safe", says="SAFE")
        self.home(awake=False)
        self.phone(release=X12, module="", controller="inactive", guard="inactive", switch="off")
        put(self.r / K / "state/WANTED", "off\n")
        self.desk("safe", says="SAFE")
        self.home(switch="off", awake=False)
        self.phone(stuck=1, enable="01")
        put(self.r / K / "state/WANTED", "off\n")
        self.desk("safe", rc=4, says="PULL THE CABLE OUT")


if __name__ == "__main__":
    sandbox.enter()
    unittest.main()
