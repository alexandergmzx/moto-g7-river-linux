#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""scripts/river-apps.sh and the driver helper against a made-up phone. No phone, no network, no module."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import time
import unittest

REPO = Path(__file__).resolve().parents[2]
PIN = "not-a-real-pin"
# Commands run unchanged under BusyBox sh in a private mount namespace, where the phone's folders lie over the PC's
SSH = r"""#!/bin/bash
[ ! -e "$T/ssh-down" ] || exit 255
for a; do cmd=$a; done
exec unshare -Urm --propagation private bash -c 'set -e
  mount --bind "$T/phone/usr/local" /usr/local; mount --bind "$T/phone/etc/systemd" /etc/systemd
  mount --bind "$T/phone/home" /home
  HOME=/home/user PATH="$T/bin:$PATH" exec busybox sh -c "uname() { echo 7.1.3-riverX12-g1; }; $1"' - "$cmd"
"""
SUDO = f"""#!/bin/sh
[ "$1" = -S ] && [ "$2" = -p ] || exit 99
read -r pin; [ "$pin" = {PIN} ] || exit 1
shift 3; exec busybox "$@"
"""


class Install(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.t = t = Path(tmp.name)
        self.repo, self.phone = t / "repo", t / "phone"
        for f in ("scripts/river-apps.sh", "scripts/river-phone-lib.sh", "scripts/fm-radio", "scripts/river-radio-audio.sh",
                  "scripts/river-radio-post.sh"):
            (self.repo / "scripts").mkdir(parents=True, exist_ok=True)
            shutil.copy(REPO / f, self.repo / f)
        shutil.copytree(REPO / "apps", self.repo / "apps", ignore=shutil.ignore_patterns("__pycache__"))
        self.put(self.repo / "scripts/river-battery-check.sh", '#!/bin/sh\n[ ! -e "$T/battery-low" ]\n', 0o755)
        self.put(t / "pin", PIN + "\n", 0o600)
        for name, text in (("ssh", SSH), ("sudo", SUDO), 
                           ("systemctl", '#!/bin/sh\necho "$*" >> "$T/systemctl"\n'), ("pgrep", "#!/bin/sh\nexit 1\n"),
                           ("gtk-update-icon-cache", "#!/bin/sh\n")):
            self.put(t / "bin" / name, text, 0o755)
        # what is there before, and must be there after a removal
        self.put(self.phone / "home/user/.local/share/applications/other.desktop", "other\n")
        self.put(self.phone / "etc/systemd/system/other.service", "other\n")
        self.put(self.phone / "usr/local/share/x", "x\n")
        self.before = self.files()

    def put(self, path, text, mode=0o644):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        path.chmod(mode)
        return path

    def files(self):
        return {str(p.relative_to(self.phone)): p.read_bytes() for p in self.phone.rglob("*") if p.is_file()}

    def run_it(self, *args, rc=0, text=""):
        p = subprocess.run([self.repo / "scripts/river-apps.sh", *args], text=True, capture_output=True, timeout=60,
                           env={"PATH": f"{self.t}/bin:{os.environ['PATH']}", "T": str(self.t), "HOME": str(self.t),
                                "SSH": str(self.t / "bin/ssh"), "SUDO_PIN_FILE": str(self.t / "pin")})
        said = p.stdout + p.stderr
        self.assertEqual(p.returncode, rc, said)
        self.assertIn(text, said)
        self.assertNotIn(PIN, said)
        return said

    def test_install_status_remove(self):
        self.run_it("status", "radio", rc=1, text="not installed")
        self.run_it("install", "radio", text="installed: radio")
        app = self.phone / "home/user/.local/share/river-apps/radio"
        for f in ("sirius-fm", "fm-radio", "river-radio-audio.sh"):
            self.assertEqual((app / f).stat().st_mode & 0o777, 0o755, f)
        desktop = (self.phone / "home/user/.local/share/applications/local.river.FmRadio.desktop").read_text()
        self.assertIn("Exec=/home/user/.local/share/river-apps/radio/sirius-fm\n", desktop)
        self.assertIn("X-Purism-FormFactor=Workstation;Mobile;", desktop)
        self.assertEqual((self.phone / "usr/local/libexec/river-fm-driver").read_bytes(),
                         (REPO / "apps/river-fm-driver/river-fm-driver").read_bytes())
        self.assertTrue((self.phone / "etc/systemd/system/river-fm-driver@.service").exists())
        self.assertIn("enable --now river-fm-driver.socket", (self.t / "systemctl").read_text())
        self.assertNotIn("FAILED", self.run_it("status", "radio"))
        self.run_it("install", "radio")          # again: the same
        self.run_it("remove", "radio", text="removed: radio")
        self.assertEqual(self.files(), self.before)
        self.assertFalse((self.phone / "home/user/.local/share/river-apps").exists())
        self.run_it("remove", "radio")           # again: nothing to do

    def test_changed_file_is_shown_and_kept(self):
        self.run_it("install", "radio")
        f = self.phone / "home/user/.local/share/river-apps/radio/fm_tuner.py"
        f.write_text("mine\n")
        self.run_it("status", "radio", rc=1, text="fm_tuner.py: FAILED")
        self.run_it("remove", "radio", rc=1, text="kept, it was changed")
        self.assertEqual(f.read_text(), "mine\n")

    def test_stops_before_a_change(self):
        for make in (lambda: self.put(self.t / "battery-low", ""), lambda: self.put(self.t / "ssh-down", "")):
            make()
            self.run_it("install", "radio", rc=3)
            self.assertEqual(self.files(), self.before)
            for f in ("battery-low", "ssh-down"):
                (self.t / f).unlink(missing_ok=True)
        self.run_it("install", "browser", rc=2)

    def test_no_stage_left(self):
        old = set(Path("/tmp").glob("river-apps.*"))
        self.run_it("install", "radio")
        self.assertEqual(set(Path("/tmp").glob("river-apps.*")), old)


class Driver(unittest.TestCase):
    """The root helper: loaded while connected, unloaded after, and only if it loaded the driver itself."""

    def start(self, group="video", loaded=False, stubborn=0):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.t = t = Path(tmp.name)
        (t / "bin").mkdir()
        (t / "module").mkdir()
        if loaded:
            (t / "module/radio_wcnss_fm").mkdir()
        (t / "stubborn").write_text(str(stubborn))
        for name, text in (("modprobe", 'echo "modprobe $1" >> $T/log; [ ! -e $T/broken ]'),
                           ("rmmod", 'echo "rmmod $1" >> $T/log; n=$(cat $T/stubborn); echo $((n - 1)) > $T/stubborn; [ $n -le 0 ]'),
                           ("stat", f"echo {group}"), ("sleep", "exit 0")):
            (t / "bin" / name).write_text(f"#!/bin/sh\n{text}\n")
            (t / "bin" / name).chmod(0o755)
        s = (REPO / "apps/river-fm-driver/river-fm-driver").read_text()
        # /dev/null is a character device that is always there
        (t / "helper").write_text(s.replace("/sys/module", f"{t}/module").replace("/dev/radio0", "/dev/null"))
        return subprocess.Popen(["dash", t / "helper"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, text=True,
                                env={"PATH": f"{t}/bin:{os.environ['PATH']}", "T": str(t)})

    def log(self):
        return (self.t / "log").read_text().splitlines()

    def test_load_and_unload(self):
        p = self.start(stubborn=3)
        self.assertEqual(p.stdout.readline(), "ready\n")
        time.sleep(0.2)
        self.assertEqual(self.log(), ["modprobe radio_wcnss_fm"])
        p.communicate()
        self.assertEqual(p.returncode, 0)
        self.assertEqual(self.log()[1:], ["rmmod radio_wcnss_fm"] * 4)

    def test_somebody_elses_driver_stays(self):
        p = self.start(loaded=True)
        p.communicate()
        self.assertNotIn("rmmod radio_wcnss_fm", self.log())

    def test_wrong_group_is_not_ready_and_unloads(self):
        out, _ = self.start(group="root").communicate()
        self.assertIn("no /dev", out)
        self.assertIn("rmmod radio_wcnss_fm", self.log())

    def test_module_that_stays(self):
        p = self.start(stubborn=99)
        p.communicate()
        self.assertEqual(p.returncode, 1)
        self.assertEqual(len(self.log()), 11)


if __name__ == "__main__":
    if subprocess.run(["unshare", "-Urm", "true"], capture_output=True).returncode or not shutil.which("busybox"):
        raise SystemExit("unshare for users and busybox are needed for these tests")
    unittest.main()
