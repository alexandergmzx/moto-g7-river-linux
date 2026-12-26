#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The PC side, build/riverX18-charging/charging.sh, whole commands in a scratch copy of the repo against a made-up phone.
Runs only in the closed namespace of the controller's tests: no network, no real ssh or fastboot, no sound."""
import json
import os
from pathlib import Path
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
import unittest

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "tests/river-charge-controller/own-charge"))
import sandbox      # noqa: E402

REL = "7.1.3-riverX18"
KIT = "build/riverX18-charging"
RECORD = "devices/river/approvals/riverX18-charging.md"
# The phone: ssh and sudo end here. State in phone.json; what a command does is decided by the text it contains
SSH = '''#!/usr/bin/env python3
import json, os, sys, time
at = os.environ["FAKE"]
def load(): return json.load(open(at + "/phone.json"))
def save(p): json.dump(p, open(at + "/phone.new", "w")); os.rename(at + "/phone.new", at + "/phone.json")
host = next(i for i, a in enumerate(sys.argv) if a.startswith("user@"))
cmd = " ".join(sys.argv[host + 1:])
p = load()
open(at + "/ssh.log", "a").write(cmd.replace("\\n", " ") + "\\n")
if p["dead"] or time.time() < p["back_at"]: sys.exit(255)
if p["mute"] and "switch-exit" in cmd: p["mute"] -= 1; save(p); sys.exit(255)
def out(text): sys.stdout.write(text)
def reading():
    on = p["enable"]
    out(f"1006: {'43' if on else '47'}\\n1042: {on:02x}\\n1061: 06\\n1107: 0a\\n1310: {p['cable']}\\nvoltage_now {p['uv']}\\ncurrent_now {290000 if on else 0}\\n"
        f"temp {p['temp']}\\nuptime 500\\nboot {p['boot']}\\nrelease {p['release']}\\n")
def settings(): out("".join(f"{a:04x}: {(p['drift'] if a == 0x1370 else 0):02x}\\n" for a in (0x1042,0x1061,0x1070,0x1340,0x1342,0x1362,0x1365,0x1366,0x1370,0x1380,0x1651,0x1653)))
def boot():
    p["boot"] += "x"; p["dead"] = p["lost"]; p["back_at"] = time.time() + p["late"]
    p["enable"] = p["after_boot"]
if "for a in 1006 1042" in cmd: reading()
elif "grep -qx test /var/lib/river-charging/off" in cmd: sys.exit(0 if p["off"] == "test" and not p["fault"] else 1)
elif cmd == "true": pass
elif cmd == "uname -r": out(p["release"] + "\\n")
elif "cut -d. -f1 /proc/uptime" in cmd: out("500\\n")
elif cmd == "cat /proc/sys/kernel/random/boot_id": out(p["boot"] + "\\n")
elif "tar -xf" in cmd:      # really unpacked and checked, with the phone's kind of sha256sum
    import os, subprocess
    os.makedirs(at + "/bb", exist_ok=True)
    if not os.path.exists(at + "/bb/sha256sum"): os.symlink("/usr/bin/busybox", at + "/bb/sha256sum")
    assert "/tmp/river-charging" in cmd
    q = subprocess.run(["/usr/bin/busybox", "ash", "-c", cmd.replace("/tmp/river-charging", at + "/staged")], stdin=sys.stdin.buffer, capture_output=True, text=True,
                       env={"PATH": at + "/bb:/usr/bin:/bin"})
    out((q.stdout + q.stderr) if p["stage"] else "no\\n")
elif "place.sh" in cmd: p["placed"] = cmd.split()[-1]; out("PLACED, switched off\\n" if p["place"] else "REFUSED: x\\n")
elif "river-charge-driver settings" in cmd: settings()
elif "systemd-run" in cmd: p["trial"] = 1
elif "river-charging-trial.log" in cmd:
    out("1 start\\n2 PASS on: x\\n" + ("3 TRIAL PASSED\\n4 TRIAL END\\n" if p["trial_ok"] else "3 TRIAL FAILED: made up\\n4 TRIAL END\\n"))
    p["drift"] = p["drift_after"]
elif "/river-charging " in cmd and "switch-exit" in cmd:
    word = cmd.rsplit("$T/river-charging ", 1)[1].split(";")[0]
    p["words"].append(word)
    if not p["placed"]: out("NOT-THERE\\n"); save(p); sys.exit(9)
    if word == "off" or word == "test-off" and p["off"] != "off": p["off"] = word.replace("test-off", "test")
    if word == "test-off" and p["stuck"]: p["enable"] = 1
    if word in ("off", "test-off", "remove"):
        if not p["stuck"]: p["enable"] = 0
        p["driver"] = 0
        if word == "remove": p["placed"] = ""
    if word == "kit-on": p["driver"], p["fault"], p["off"], p["enable"] = 1, 0, "", p["starts"]
    out(f"switch-exit {1 if p['stuck'] or word in p['fails'] else 0}\\n")
elif "faults clear" in cmd: p["fault"] = 0
elif "journalctl" in cmd and "-b -1" in cmd: out(p["before"] + ("driver unloaded, charging off, settings as before\\n" if p["clean"] else "driver unloaded, charging off, settings differ: x\\n"))
elif "journalctl" in cmd and "river-charge" in cmd:
    out(f"charger at the start: 1042: {p['after_boot']:02x} 1061: 14 \\n" + ("driver not loaded: the last charge\\nFAULT: the last charge did not end in an orderly way\\n" if p["crashed"] else "driver loaded and armed, charging off, 31 s after the start of the phone\\n"))
elif "sysrq" in cmd: p["crashed"], p["fault"], p["driver"] = 1, 1, p["loads_after_crash"]; boot()
elif "systemctl reboot" in cmd: boot()
elif "grep -q orderly" in cmd: save(p); sys.exit(0 if p["fault"] and not p["driver"] else 1)
elif "test -d /sys/module/qcom_smbx && test ! -e" in cmd: save(p); sys.exit(0 if p["driver"] and not p["fault"] else 1)
elif "is-enabled" in cmd: save(p); time.sleep(p["slow"]); sys.exit(0 if p["driver"] else 1)
elif "/sys/class/udc" in cmd: out("configured\\n")
elif "test -s /boot/riverX18" in cmd: sys.exit(0 if p["installed"] else 1)
elif "panic_on_oops" in cmd: pass
elif "test ! -e \\"$m\\"" in cmd: sys.exit(0 if not p["driver"] else 1)
elif "journalctl" in cmd: pass
else: open(at + "/unknown", "a").write(cmd + "\\n"); sys.exit(98)
save(p)
'''
CHAIN = "charging on, from 3950 mV at rest, 27.0 C\ncharging off: the program ends\ncharging off verified\n"
PHONE = dict(dead=0, enable=0, cable="10", uv=3950000, temp=270, boot="a", release=REL, drift=10, drift_after=10, after_boot=0, lost=0, stage=1, place=1, placed="", trial_ok=1,
             words=[], stuck=0, driver=0, fails=[], fault=0, clean=1, crashed=0, loads_after_crash=0, installed=1, before=CHAIN, off="", starts=0, late=0, back_at=0, mute=0, slow=0)


class Kit(unittest.TestCase):
    def setUp(self):
        self.t = t = Path(tempfile.mkdtemp(prefix="x15c-kit-"))
        self.addCleanup(shutil.rmtree, t, ignore_errors=True)
        r = self.repo = t / "repo"
        for f in (REPO / KIT / "SHA256SUMS").read_text().splitlines():
            f = f.split(None, 1)[1]
            (r / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(REPO / f, r / f)
        if "X15C_BREAK" in os.environ:      # test_broken.py: one protection of charging.sh taken out
            old, new = json.loads(os.environ["X15C_BREAK"])
            text = (r / KIT / "charging.sh").read_text()
            (r / KIT / "charging.sh").write_text(text.replace(old, new))
        (r / "build/river-charge-own/state").mkdir()
        (r / "devices/river/approvals").mkdir(parents=True)
        (r / "devices/river/private.md").write_text("sudo PIN: `0000`\n")
        c = r / "build/riverX15-charging"
        (c / "state").mkdir(parents=True)
        (c / "SHA256SUMS").write_text("x\n")
        self.charge = c / "state/passed-try"
        self.charge.write_text(subprocess.run(["sha256sum", c / "SHA256SUMS"], capture_output=True, text=True).stdout.split()[0] + "\n")
        self.script("scripts/river-battery-check.sh", "#!/bin/sh\necho battery: OK\n")
        self.script("scripts/river-rootfs-backup.sh", '#!/bin/sh\n[ ! -e "$2/bad" ]\n')
        b = r / f"backups/river/{time.strftime('%Y-%m-%d')}-rootfs"
        b.mkdir(parents=True)
        (b / "SHA256SUMS").write_text("x\n")
        self.backup = b
        self.sum_again()
        (t / "bin").mkdir()
        for name, text in (("ssh", SSH), ("fastboot", "#!/bin/sh\nexit 1\n"), ("sleep", "#!/bin/sh\nexec /usr/bin/sleep 0.02\n")):
            (t / "bin" / name).write_text(text); (t / "bin" / name).chmod(0o755)
        self.phone()

    def script(self, path, text):
        (self.repo / path).write_text(text)
        (self.repo / path).chmod(0o755 | stat.S_IXUSR)

    def sum_again(self, approval="approved 2026-12-24 by a test"):
        names = [x.split(None, 1)[1] for x in (REPO / KIT / "SHA256SUMS").read_text().splitlines()]
        sums = subprocess.run(["sha256sum", *names], cwd=self.repo, capture_output=True, text=True, check=True).stdout
        (self.repo / KIT / "SHA256SUMS").write_text(sums)
        self.total = subprocess.run(["sha256sum", f"{KIT}/SHA256SUMS"], cwd=self.repo, capture_output=True, text=True).stdout.split()[0]
        (self.repo / RECORD).write_text(f"# x\n\nApproval: {approval}\n\n`{self.total}`\n")

    def phone(self, **values):
        now = json.loads((self.t / "phone.json").read_text()) if (self.t / "phone.json").exists() else dict(PHONE)
        (self.t / "phone.json").write_text(json.dumps({**now, **values}))

    def now(self):
        return json.loads((self.t / "phone.json").read_text())

    def passed(self, *names):
        (self.repo / KIT / "state").mkdir(exist_ok=True)
        for n in names:
            (self.repo / KIT / "state" / f"passed-{n}").write_text(self.total + "\n")

    def has(self, name):
        return (self.repo / KIT / "state" / f"passed-{name}").exists()

    def run_kit(self, *args, rc=0, says="", **env):
        p = subprocess.run(["bash", f"{KIT}/charging.sh", *args], cwd=self.repo, capture_output=True, text=True, timeout=120,
                           env={**os.environ, "PATH": f"{self.t}/bin:/usr/bin:/bin", "FAKE": str(self.t), "POLL_S": "0", "SETTLE_S": "0", "SAFE_S": "2", "BACK_S": "3", "TRY_S": "10", **env})
        self.assertEqual(p.returncode, rc, p.stdout + p.stderr)
        self.assertIn(says, p.stdout, p.stderr)
        self.assertFalse((self.t / "unknown").exists() and (self.t / "unknown").read_text())
        if args[0] != "check":
            self.assertIn(f"FINAL {args[0]}: ", p.stdout.strip().splitlines()[-1])
        return p.stdout

    def untouched(self):
        self.assertFalse((self.t / "ssh.log").exists())

    def test_the_way_through(self):
        self.run_kit("check", says="try: may run\nenable: 'try' has not passed")
        self.untouched()
        self.run_kit("try", says="FINAL try: PASSED")
        self.assertEqual((self.now()["words"], self.now()["placed"]), (["remove"], ""))      # the trial has switched off by itself
        self.run_kit("enable", says="enabled and running")
        self.assertEqual((self.now()["placed"], self.now()["words"][-1]), ("install", "kit-on"))
        self.phone(enable=1)
        out = self.run_kit("restart", says="FINAL restart: PASSED")
        self.assertIn("a charge is on: 1006: 43 1042: 01", out)
        self.assertIn("31 s after the start of the phone", out)
        self.phone(enable=1)
        self.run_kit("crash", says="FINAL crash: PASSED")
        self.assertTrue(self.has("crash"))
        self.run_kit("status", says="switch-exit 0")
        self.run_kit("off", says="charging is off, also over restarts")
        self.run_kit("remove", says="removed, charging is off")
        self.assertFalse(self.has("enable") or self.has("restart") or self.has("crash"))

    def test_gates(self):
        def refused(cmd, says):
            self.run_kit(cmd, rc=3, says=says); self.untouched()
            self.run_kit("check", cmd, rc=3, says=says)
        (self.repo / RECORD).rename(self.repo / "gone"); refused("try", "does not say"); (self.repo / "gone").rename(self.repo / RECORD)
        for word in ("pending", "not approved", "approved\nApproval: pending"):
            self.sum_again(word); refused("try", "does not say 'Approval: approved'")
        self.sum_again()
        text = self.charge.read_text(); self.charge.write_text("old\n"); refused("try", "charging.sh try' has not passed"); self.charge.write_text(text)
        for cmd, before in (("enable", "try"), ("restart", "enable"), ("crash", "restart")):
            refused(cmd, f"'{before}' has not passed with these files")
        self.passed("try")
        with open(self.repo / KIT / "phone/river-charge-guard", "a") as f: f.write("#\n")
        refused("try", "a file is not the recorded one")
        subprocess.run(["bash", "-c", f"sha256sum $(cut -c67- {KIT}/SHA256SUMS) > x && mv x {KIT}/SHA256SUMS"], cwd=self.repo, check=True)
        refused("try", "the record does not name the sum")
        self.sum_again(); refused("enable", "'try' has not passed with these files")
        for f in ("build/river-charge-own/state/stop", f"{KIT}/state/stop"):
            (self.repo / f).write_text("made up\n"); refused("try", "until this is understood: made up"); (self.repo / f).unlink()
        (self.backup / "bad").touch(); refused("try", "fails its check"); (self.backup / "bad").unlink()
        self.backup.rename(self.backup.with_name("2026-01-01-rootfs")); refused("try", "days old")

    def test_another_kit_works(self):
        lock = open(self.repo / "build/river-charge-own/state/lock", "a")
        self.addCleanup(lock.close)
        import fcntl
        fcntl.flock(lock, fcntl.LOCK_EX)
        self.run_kit("try", rc=3, says="another charging run is working"); self.untouched()
        self.phone(placed="install", enable=1)
        self.run_kit("off", says="charging is off, also over restarts")       # the way out never waits for a lock

    def test_phone_not_as_needed(self):
        for change, says in ((dict(release="7.1.3-riverX12-g91c551eeacd7"), "does not run"), (dict(driver=1), "charger module"), (dict(enable=1), "not ruled out"),
                             (dict(uv=4041000), "at rest"), (dict(uv=3840000), "at rest"), (dict(temp=330), "17 to 32"), (dict(dead=1), "does not answer")):
            self.phone(**{**PHONE, **change})
            self.run_kit("try", rc=3, says=says)
            self.assertEqual(self.now()["placed"], "")
        self.phone(**{**PHONE, "installed": 0}); self.passed("try")
        self.run_kit("enable", rc=3, says="not installed")

    def test_try_fails(self):
        self.phone(trial_ok=0)
        self.run_kit("try", rc=1, says="NOT PASSED, charging is off: the trial: 3 TRIAL FAILED: made up")
        self.phone(**{**PHONE, "drift_after": 48})
        self.run_kit("try", rc=1, says="settings are not as before")
        self.phone(**{**PHONE, "stage": 0})
        self.run_kit("try", rc=1, says="nothing was started")
        self.phone(**{**PHONE, "place": 0})
        self.run_kit("try", rc=1, says="place: REFUSED: x")
        self.assertFalse(self.has("try"))
        self.phone(**PHONE)                 # the PC's wait runs out while the trial still runs: "off", which ends the trial
        self.run_kit("try", rc=1, says="NOT PASSED, charging is off: the trial", TRY_S="0")
        self.assertEqual(self.now()["words"], ["off"])

    def test_off_not_verified(self):
        self.phone(trial_ok=0, stuck=1)
        p = json.loads((self.t / "phone.json").read_text())
        self.phone(placed="install", enable=1)
        self.run_kit("off", rc=4, says="CHARGING OFF NOT VERIFIED")
        self.phone(**{**p, "dead": 1})
        self.run_kit("off", rc=4, says="Pull the cable")
        self.run_kit("remove", rc=4, says="Pull the cable")

    def test_restart_fails(self):
        self.passed("try", "enable")
        base = {**PHONE, "driver": 1, "placed": "install", "enable": 1}
        for change, rc, says, stop in ((dict(clean=0), 1, "no clean unload before the restart", False), (dict(after_boot=1), 1, "charge enable was not off at the start", True),
                                       (dict(lost=1), 4, "as soon as the phone answers: charging.sh off", True), (dict(cable="00"), 3, "the cable is not in", False), (dict(driver=0), 3, "does not run: switched off by somebody, or a fault", False),
                                       (dict(driver=0, off="off"), 3, "switched off by somebody", False), (dict(driver=0, off="test", fault=1), 3, "or a fault stands", False),
                                       (dict(enable=0), 1, "charging is off: NOT RUN: no charge started", False),
                                       (dict(before=CHAIN.replace("charging off verified\n", "")), 1, "before the restart: not in this order", False),
                                       (dict(before=CHAIN.replace("charging off: the program ends\n", "")), 1, "before the restart: not in this order", False),
                                       (dict(before=""), 1, "shows no charge", False),
                                       (dict(before=CHAIN.replace("the program ends", "unplugged")), 1, "had just ended by itself (charging off: unplugged)", False)):
            self.phone(**{**base, **change})
            self.run_kit("restart", rc=rc, says=says)
            f = self.repo / KIT / "state/stop"
            self.assertEqual(f.exists(), stop, says)
            if stop: f.unlink()
            self.assertEqual("systemctl reboot" in (self.t / "ssh.log").read_text(), rc != 3 and "NOT RUN" not in says, says)
            (self.t / "ssh.log").unlink()
            if rc == 3:
                self.assertEqual(self.now()["words"], [])              # refused: nothing is switched
            elif rc == 1:                                              # off unless passed; "test" only where nothing is wrong with the phone
                again = "ended by itself" in says or "no charge" in says
                self.assertEqual((self.now()["words"], self.now()["driver"]), (["test-off" if again else "off"], 0), says)
        self.assertFalse(self.has("restart"))

    def test_on_again_by_themselves(self):
        """After an "off" of its own the next run switches on; it ends off again, or passes."""
        self.passed("enable", "restart")
        for cmd in ("restart", "crash"):
            with self.subTest(cmd=cmd):
                self.phone(**{**PHONE, "driver": 1, "placed": "install"})
                for before in (["test-off"], ["test-off", "kit-on", "test-off"]):
                    out = self.run_kit(cmd, rc=1, says="NOT PASSED, charging is off: NOT RUN: no charge started")
                    self.assertIn("Run it again", out)
                    self.assertEqual((self.now()["words"], self.now()["off"], self.now()["driver"]), (before, "test", 0))
                self.phone(starts=1)
                self.run_kit(cmd, says=f"FINAL {cmd}: PASSED")
                self.assertEqual((self.now()["off"], self.now()["driver"]), ("", 1))
                self.phone(**{**PHONE, "driver": 0, "off": "test", "placed": "install", "cable": "00"})
                self.run_kit(cmd, rc=3, says="the cable is not in")
                self.assertEqual(self.now()["words"], [])              # refused before anything was switched on
                self.phone(**{**PHONE, "driver": 0, "off": "test", "placed": "install", "fails": ["kit-on"]})
                self.run_kit(cmd, rc=1, says="it does not switch on")
                self.assertEqual(self.now()["off"], "off")

    def test_off_after_not_run(self):
        """Not verified is 4, as everywhere; a switch that did not say that it holds: the plain off once more."""
        self.passed("enable")
        base = {**PHONE, "driver": 1, "placed": "install"}
        self.phone(**{**base, "fails": ["test-off"]})
        self.run_kit("restart", rc=1, says="charging is off: NOT RUN")
        self.assertEqual((self.now()["words"], self.now()["off"]), (["test-off", "off"], "off"))
        self.phone(**{**base, "stuck": 1})
        self.run_kit("restart", rc=4, says="CHARGING OFF NOT VERIFIED")
        self.assertTrue((self.repo / KIT / "state/stop").exists())

    def test_the_phone_comes_back_late(self):
        """After the PC has stopped waiting for it, and charging: it is switched off all the same, and the cause must be looked at."""
        self.passed("enable", "restart")
        for cmd in ("restart", "crash"):
            with self.subTest(cmd=cmd):
                self.phone(**{**PHONE, "driver": 1, "placed": "install", "enable": 1, "late": 4, "after_boot": 1})
                self.run_kit(cmd, rc=1, says="NOT PASSED, charging is off: the phone did not come back within 1 s", BACK_S="1", SAFE_S="60")
                self.assertEqual((self.now()["words"], self.now()["off"], self.now()["enable"]), (["off"], "off", 0))
                stop = self.repo / KIT / "state/stop"
                self.assertIn("did not come back", stop.read_text()); stop.unlink()

    def test_off_needs_the_switchs_answer(self):
        """Just started, it reads off, but the switch did not run: it would charge a little later."""
        self.passed("enable")
        self.phone(**{**PHONE, "driver": 1, "placed": "install", "mute": 2})
        out = self.run_kit("restart", rc=1, says="charging is off: NOT RUN", SAFE_S="60")
        self.assertEqual(out.count("the switch gave no answer"), 2)
        self.assertEqual((self.now()["words"], self.now()["off"]), (["test-off"], "test"))

    def test_interrupted_on_the_pc(self):
        """Ctrl-C, a closed terminal, a kill, a pipe that is gone: once charging may be on, the end is off."""
        self.passed("try", "enable", "restart")
        signal.signal(signal.SIGINT, signal.default_int_handler)        # a shell starts what runs in its background with SIGINT ignored
        for cmd, how in (("restart", signal.SIGINT), ("restart", signal.SIGTERM), ("crash", signal.SIGHUP), ("crash", signal.SIGPIPE), ("enable", signal.SIGTERM)):
            with self.subTest(cmd=cmd, how=how.name):
                self.phone(**{**PHONE, "driver": int(cmd != "enable"), "placed": "install", "slow": 3})
                p = subprocess.Popen(["bash", f"{KIT}/charging.sh", cmd], cwd=self.repo, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, start_new_session=True,
                                     env={**os.environ, "PATH": f"{self.t}/bin:/usr/bin:/bin", "FAKE": str(self.t), "POLL_S": "0", "SETTLE_S": "0", "SAFE_S": "60"})
                self.addCleanup(p.stdout.close)
                if cmd == "enable":
                    end = time.monotonic() + 30
                    while "kit-on" not in self.now()["words"] and time.monotonic() < end: time.sleep(0.005)
                else:
                    while "waiting for a charge" not in p.stdout.readline(): self.assertIsNone(p.poll())
                if how == signal.SIGPIPE:
                    p.stdout.close(); self.phone(enable=1)          # its next line finds nobody
                while how != signal.SIGPIPE and p.poll() is None:       # and again and again: switching off is not cut short
                    if how == signal.SIGINT: os.killpg(p.pid, how)      # as from the keyboard
                    else: p.send_signal(how)
                    time.sleep(0.05)
                self.assertEqual(p.wait(timeout=60), 1)
                log = (self.repo / KIT / "state/run.log").read_text().splitlines()[-1]
                self.assertIn(f"FINAL {cmd}: NOT PASSED, charging is off: {cmd} was interrupted on the PC", log)
                self.assertEqual((self.now()["words"][-1], self.now()["off"], self.now()["driver"], self.now()["enable"]), ("off", "off", 0, 0))

    def test_crash_fails(self):
        self.passed("restart")
        base = {**PHONE, "driver": 1, "placed": "install", "enable": 1}
        for change, says in ((dict(enable=0), "NOT RUN: no charge started"), (dict(loads_after_crash=1), "there should be a fault and no driver"), (dict(fails=["kit-on"]), "does not start again")):
            self.phone(**{**base, **change})
            self.run_kit("crash", rc=1, says=says)
            if "enable" in change:
                self.assertNotIn("sysrq", (self.t / "ssh.log").read_text())     # no charge, no restart

    def test_nothing_of_the_kit_there(self):
        self.run_kit("remove", says="nothing of this kit is on the phone")
        self.run_kit("off", rc=1, says="the switch did not say that it holds")


if __name__ == "__main__":
    sandbox.enter()
    unittest.main()
