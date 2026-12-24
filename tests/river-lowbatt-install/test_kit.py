#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The PC side, build/lowbatt-install/lowbatt-install.sh, whole commands in a scratch copy of the repo against the made-up phone.
"ssh" runs each command on it with BusyBox."""
import fcntl
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest

from rig import KIT, REPO, Phone, adapt, broken, sandbox

RECORD = "devices/river/approvals/river-lowbatt.md"
SSH = '''#!/usr/bin/python3
import os, re, subprocess, sys
at, root = os.environ["FAKE"], os.environ["PHONE_ROOT"]
host = next(i for i, a in enumerate(sys.argv) if a.startswith("user@"))
cmd = " ".join(sys.argv[host + 1:])
open(at + "/ssh.log", "a").write(cmd + "\\n")
if os.path.exists(at + "/dead") or os.path.exists(at + "/dies-after") and open(at + "/dies-after").read() in open(at + "/ssh.log").read().rsplit("\\n", 2)[0]: sys.exit(255)
if cmd.startswith('sudo -S -p "" '): cmd = cmd[14:]; sys.stdin.readline()
cmd = re.sub(r"(?<![\\\\w/])/(tmp/river|usr/local|etc|run)/?", lambda m: root + m[0], cmd)
p = subprocess.run(["busybox", "ash", "-c", cmd], stdin=sys.stdin, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env={**eval(os.environ["PHONE_ENV"])})
sys.stdout.write(p.stdout.replace(root, "")); sys.exit(p.returncode)
'''


class Kit(unittest.TestCase):
    def setUp(self):
        self.t = t = Path(tempfile.mkdtemp(prefix="lbi-pc-"))
        self.addCleanup(shutil.rmtree, t, ignore_errors=True)
        self.p = Phone(self)
        r = self.repo = t / "repo"
        for f in (KIT / "SHA256SUMS").read_text().splitlines():
            f = f.split(None, 1)[1]
            (r / f).parent.mkdir(parents=True, exist_ok=True)
            name = "river-lowbatt" if f.endswith("river-lowbatt.sh") else Path(f).name
            text = (REPO / f).read_text()
            (r / f).write_text(adapt(name, text, self.p.root) if name != "lowbatt-install.sh" else broken(name, text))
        (r / "devices/river/approvals").mkdir(parents=True)
        (r / "devices/river/private.md").write_text("sudo PIN: `0000`\n")
        (r / "build/riverX15-charging/state").mkdir(parents=True)
        (r / "build/riverX15-charging/state/lock").touch()
        self.script(r / "scripts/river-rootfs-backup.sh", '#!/bin/sh\n[ ! -e "$2/bad" ]\n')
        b = self.backup = r / f"backups/river/{time.strftime('%Y-%m-%d')}-rootfs"
        b.mkdir(parents=True)
        (b / "SHA256SUMS").write_text("x\n")
        (t / "bin").mkdir()
        self.script(t / "bin/ssh", SSH)
        self.script(t / "bin/sleep", "#!/bin/sh\nexec /usr/bin/sleep 0.02\n")
        self.sums()

    def script(self, path, text):
        path.write_text(text)
        path.chmod(0o755)

    def sums(self, approval="approved 2026-12-24 by a test"):
        names = [x.split(None, 1)[1] for x in (KIT / "SHA256SUMS").read_text().splitlines()]
        (self.repo / "build/lowbatt-install/SHA256SUMS").write_text(subprocess.run(["sha256sum", *names], cwd=self.repo, capture_output=True, text=True, check=True).stdout)
        total = subprocess.run(["sha256sum", "build/lowbatt-install/SHA256SUMS"], cwd=self.repo, capture_output=True, text=True).stdout.split()[0]
        (self.repo / RECORD).write_text(f"# x\n\nApproval: {approval}\n\n`{total}`\n")

    def run_kit(self, cmd, rc=0, says="", **env):
        p = subprocess.run(["bash", "build/lowbatt-install/lowbatt-install.sh", cmd], cwd=self.repo, capture_output=True, text=True, timeout=100,
                           env={**os.environ, "PATH": f"{self.t}/bin:/usr/bin:/bin", "FAKE": str(self.t), "PHONE_ROOT": str(self.p.root), "PHONE_ENV": repr(self.p.env), "POLL_S": "0", "QUIET_S": "0", **env})
        self.assertEqual(p.returncode, rc, p.stdout + p.stderr)
        self.assertIn(says, p.stdout, p.stderr)
        if cmd != "check":
            self.assertIn(f"FINAL {cmd}: ", p.stdout.strip().splitlines()[-1])
        return p.stdout

    def test_the_way_through(self):
        before = self.p.tree()
        self.run_kit("check", says="may run")
        self.assertFalse((self.t / "ssh.log").exists())
        self.run_kit("install", says="FINAL install: INSTALLED, all sums read back")
        self.assertNotIn("not shown", self.run_kit("trial", says="FINAL trial: PASSED"))
        self.p.set(uv=4_098_000, enable=0)
        self.run_kit("trial", says="Battery full enough: a check during a charge was not shown")
        out = self.run_kit("status", says="TRIAL PASSED")
        self.assertIn("threshold=3750000 dry=0", out)
        self.run_kit("remove", says="FINAL remove: REMOVED, nothing left")
        self.assertEqual(self.p.tree(), before)
        self.assertNotRegex((self.t / "ssh.log").read_text(), r"river-battery-check|iio|in_voltage")

    def test_gates(self):
        def refused(says):
            for cmd in ("check", "install", "trial"):
                self.run_kit(cmd, rc=3, says=says)
            self.assertFalse((self.t / "ssh.log").exists())
        record = self.repo / RECORD
        text = record.read_text(); record.unlink(); refused("does not say 'Approval: approved'"); record.write_text(text)
        for word in ("pending", "not approved", "approved\nApproval: pending"):
            self.sums(word); refused("does not say")
        self.sums()
        with open(self.repo / "build/lowbatt-install/river-lowbatt.conf", "a") as f: f.write("#\n")
        refused("a file is not the recorded one")
        self.sums(); record.write_text("Approval: approved\n"); refused("does not name the sum"); self.sums()
        stop = self.repo / "build/riverX15-charging/state/stop"
        stop.write_text("made up\n"); refused("until this is understood: made up"); stop.unlink()
        (self.backup / "bad").touch(); refused("fails its check"); (self.backup / "bad").unlink()
        self.backup.rename(self.backup.with_name("2026-01-01-rootfs")); refused("days old")

    def test_another_kit_works(self):
        for lock in ("build/riverX15-charging/state/lock", "build/lowbatt-install/state/lock"):
            (self.repo / lock).parent.mkdir(exist_ok=True)
            with open(self.repo / lock, "a") as f:
                fcntl.flock(f, fcntl.LOCK_EX)
                self.run_kit("install", rc=3, says="is working")
        self.assertFalse((self.t / "ssh.log").exists())

    def test_the_phone_says_no(self):
        self.p.set(uv=3_700_000)
        self.run_kit("install", rc=3, says="REFUSED: battery about 3700000 uV at rest")
        self.p.set(uv=3_990_000)
        self.run_kit("trial", rc=3, says="REFUSED: not installed")
        self.p.set(no_guard_log=1)
        self.run_kit("install", rc=1, says="NOT INSTALLED as wanted: ")
        self.p.set(no_guard_log=0)
        self.run_kit("install")
        self.p.set(never_charges=1)
        self.run_kit("trial", rc=1, says="NOT PASSED: ")

    def test_no_answer(self):
        (self.t / "dead").touch()
        self.run_kit("install", rc=4, says="nothing was done")
        self.run_kit("remove", rc=4)

    def test_lost_in_the_middle(self):
        """The PC does not reach the phone any more: it says so, and the phone finishes alone."""
        (self.t / "dies-after").write_text("job install")
        self.run_kit("install", rc=4, says="no result from the phone", WAIT_S="1")
        self.assertIn(" INSTALLED; ", self.p.text("run/river-lowbatt-job.log"))
        (self.t / "dies-after").write_text("phone.sh begin")
        self.run_kit("trial", rc=4, says="press Power once", WAIT_S="1")
        self.assertRegex(self.p.text("run/river-lowbatt-trial.log"), "TRIAL PASSED\n(.*\n)*.* TRIAL END\n$")

    def test_sums_read_from_here(self):
        """A file that is wrong although the phone says it is fine."""
        phone = self.repo / "build/lowbatt-install/lowbatt-phone.sh"
        phone.write_text(phone.read_text().replace('\tsay "INSTALLED; ', '\techo >> "$S/etc/river-lowbatt.conf"\n\tsay "INSTALLED; '))
        self.sums()
        self.run_kit("install", rc=1, says="the sums read from here differ")


if __name__ == "__main__":
    sandbox.enter()
    unittest.main()
