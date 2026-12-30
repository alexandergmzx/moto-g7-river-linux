#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""scripts/river-apps.sh and the driver helper against a made-up phone. No phone, no network, no module."""
from pathlib import Path
import json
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
  mount --bind "$T/phone/home" /home; mount --bind "$T/phone/etc/udev" /etc/udev
  HOME=/home/user PATH="$T/bin:$PATH" exec busybox sh -c "uname() { echo 7.1.3-riverX18; }; $1"' - "$cmd"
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
        shutil.copytree(REPO / "LICENSES", self.repo / "LICENSES")
        shutil.copytree(REPO / "devices/river/fixes/video", self.repo / "devices/river/fixes/video")
        out = self.repo / "build/river-apps/pace-beads/out"     # stands for the built Pace Beads
        app = "io.github.x_vlad_x.PaceBeads"
        for f in ("pace-beads", "pace-beads-recorder", "LICENSE.pace-beads", "pace-beads-recorder.service",
                  f"{app}.Recorder.service", f"{app}.svg", f"{app}-symbolic.svg", f"{app}.desktop"):
            self.put(out / f, "Exec=@APPDIR@/pace-beads\n", 0o755)
        self.put(self.repo / "scripts/river-battery-check.sh", '#!/bin/sh\n[ ! -e "$T/battery-low" ]\n', 0o755)
        self.put(t / "pin", PIN + "\n", 0o600)
        for name, text in (("ssh", SSH), ("sudo", SUDO), 
                           ("systemctl", '#!/bin/sh\necho "$*" >> "$T/systemctl"\n'
                            'case "$*" in *is-active*) [ -e "$T/playing" ] ;; esac\n'), ("pgrep", '#!/bin/sh\n[ -e "$T/open" ]\n'),
                           ("udevadm", '#!/bin/sh\necho "udevadm $*" >> "$T/systemctl"\n'),
                           ("gdbus", '#!/bin/sh\necho gdbus >> "$T/systemctl"\n'),
                           ("pkill", '#!/bin/sh\necho "pkill $*" >> "$T/systemctl"\n'), ("sleep", "#!/bin/sh\n"),
                           ("gtk-update-icon-cache", "#!/bin/sh\n")):
            self.put(t / "bin" / name, text, 0o755)
        # what is there before, and must be there after a removal
        self.put(self.phone / "home/user/.local/share/applications/other.desktop", "other\n")
        self.put(self.phone / "etc/systemd/system/other.service", "other\n")
        self.put(self.phone / "usr/local/share/x", "x\n")
        self.put(self.phone / "etc/udev/rules.d/60-other.rules", "other\n")
        (self.phone / "home/user/.local/share/systemd/user").mkdir(parents=True)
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

    def test_tree(self):
        """The same files for a system image, without a phone"""
        out = self.t / "image"
        out.mkdir()
        (self.t / "ssh-down").touch()
        self.run_it("tree", "radio", str(out), "/home/user")
        self.run_it("tree", "level", os.path.relpath(out), "/home/user")     # relative to where it is called
        desktop = (out / "user/.local/share/applications/local.river.FmRadio.desktop").read_text()
        self.assertIn("Exec=/home/user/.local/share/river-apps/radio/sirius-fm", desktop)
        self.assertTrue((out / "root/etc/systemd/system/river-fm-driver.socket").exists())
        self.assertTrue((out / "root/etc/udev/rules.d/62-river-accel-rate.rules").exists())
        self.assertEqual(self.files(), self.before)
        self.run_it("tree", "radio", str(out), "/root", rc=2)
        self.run_it("tree", "radio", rc=2)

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

    def test_every_app_installs_and_leaves_nothing(self):
        for app, program in (("wifi", "app.py"), ("scout", "network-scout"), ("level", "spirit_level.py"),
                             ("sound", "sound-meter"), ("pedometer", "walk-mode"), ("calls", "river-call-audio"),
                             ("whatsapp", "whatsapp")):
            with self.subTest(app=app):
                self.run_it("install", app, text=f"installed: {app}")
                folder = self.phone / "home/user/.local/share/river-apps" / app
                self.assertEqual((folder / program).stat().st_mode & 0o777, 0o755)
                for f in (self.phone / "home/user/.local/share").rglob("*"):
                    if f.is_file() and f.suffix in (".desktop", ".service"):
                        self.assertNotIn("@APPDIR@", f.read_text(errors="replace"), f)
                if app == "whatsapp":       # Firefox finds the call screen by this file
                    entry = json.loads((self.phone / "home/user/.mozilla/native-messaging-hosts/local.river.whatsapp_call.json").read_text())
                    self.assertTrue(entry["path"].endswith("/.local/share/river-apps/whatsapp/call-screen"), entry)
                    self.assertEqual((folder / "call-screen").stat().st_mode & 0o777, 0o755)
                self.assertNotIn("FAILED", self.run_it("status", app))
                self.run_it("remove", app, text=f"removed: {app}")
                self.assertFalse((self.phone / "home/user/.mozilla").exists())
                self.assertEqual(self.files(), self.before)
                self.assertFalse(folder.exists())
        said = (self.t / "systemctl").read_text()
        for words in ("udevadm control --reload", "gdbus", "--user daemon-reload",
                      "--user stop pace-beads-recorder.service river-walk-bridge.service",
                      "--user disable --now river-whatsapp.service",
                      "pkill -x callaudiod", "pkill -f [.]local/share/river-apps/calls/"):
            self.assertIn(words, said)

    def test_video(self):
        link = self.phone / "usr/local/lib/libgstclapper.so"
        conf = self.phone / "usr/local/lib/environment.d/50-river-video.conf"
        link.parent.mkdir()
        self.run_it("status", "video", rc=1, text="FAILED")
        for _ in range(2):                       # a second install changes nothing
            self.run_it("install", "video", text="installed: video")
            self.assertEqual(os.readlink(link), "/usr/lib/gstreamer-1.0/libgstclapper.so")
        self.assertIn("v4l2h264dec:NONE", conf.read_text())
        for name in ("com.github.rafostar.Clapper", "org.gnome.Showtime"):
            service = (self.phone / f"usr/local/share/dbus-1/services/{name}.service").read_text()
            self.assertIn(f"Name={name}\nExec=/usr/bin/env GSK_RENDERER=gl /usr/bin/", service)
        self.assertNotIn("FAILED", self.run_it("status", "video", text="libgstclapper.so: OK"))
        self.run_it("remove", "video", text="removed: video")
        self.assertFalse(link.is_symlink() or conf.parent.exists())
        self.assertEqual(self.files(), self.before)
        link.write_text("somebody else's\n")     # a real file there is neither replaced nor removed
        self.run_it("install", "video", rc=1, text="failed")
        self.run_it("remove", "video")
        self.assertEqual(link.read_text(), "somebody else's\n")

    def test_two_sensor_rules(self):
        self.run_it("install", "level")
        self.run_it("install", "pedometer")
        (self.t / "systemctl").unlink()
        self.run_it("remove", "level")
        self.assertIn("udevadm trigger", (self.t / "systemctl").read_text())
        self.assertTrue((self.phone / "etc/udev/rules.d/63-river-accel-walk.rules").exists())
        self.assertFalse((self.phone / "etc/udev/rules.d/62-river-accel-rate.rules").exists())
        self.assertNotIn("FAILED", self.run_it("status", "pedometer"))

    def test_an_open_app_is_not_removed(self):
        self.run_it("install", "radio")
        before = self.files()
        for sign in ("open", "playing"):
            self.put(self.t / sign, "")
            self.run_it("remove", "radio", rc=3, text="close the app")
            self.assertEqual(self.files(), before)
            (self.t / sign).unlink()

    def test_a_stage_changed_on_the_way_is_refused(self):
        """The stage is the user's; root must take nothing from it that the PC did not send."""
        real = (self.t / "bin/sudo").read_text()
        old = set(Path("/tmp").glob("river-apps.*"))
        for change, text in (('echo bad >> "$s/usr/local/libexec/river-fm-driver"', ""),
                             ('echo bad >> "$s/usr/local/libexec/river-fm-driver"; (cd "$s"; find . -type f |'
                              ' xargs sha256sum > "$s.sums")', "changed on the way")):
            self.put(self.t / "bin/sudo", real.replace("shift 3;", 'shift 3; s=$(ls -d /tmp/river-apps.??????);'
                                                       f" {change};"), 0o755)
            self.run_it("install", "radio", rc=1, text=text)
            driver = self.phone / "usr/local/libexec/river-fm-driver"
            self.assertFalse(driver.exists())
            self.assertFalse(driver.with_name(driver.name + ".new").exists())
            for f in set(Path("/tmp").glob("river-apps.*")) - old:
                shutil.rmtree(f) if f.is_dir() else f.unlink()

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

    def start(self, group="video", loaded=False, stubborn=0, left=False, args=()):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.t = t = Path(tmp.name)
        (t / "bin").mkdir()
        (t / "module").mkdir()
        if left:        # a helper that was killed: its driver is still loaded
            (t / "marker").touch()
            loaded = True
        if loaded:
            (t / "module/radio_wcnss_fm").mkdir()
        (t / "stubborn").write_text(str(stubborn))
        for name, text in (("modprobe", 'echo "modprobe $1" >> $T/log; mkdir -p $T/module/$1'),
                           ("rmmod", 'echo "rmmod $1" >> $T/log; n=$(cat $T/stubborn); echo $((n - 1)) > $T/stubborn; [ $n -le 0 ] && rmdir $T/module/$1'),
                           ("stat", f"echo {group}"), ("sleep", "exit 0")):
            (t / "bin" / name).write_text(f"#!/bin/sh\n{text}\n")
            (t / "bin" / name).chmod(0o755)
        s = (REPO / "apps/river-fm-driver/river-fm-driver").read_text()
        # /dev/null is a character device that is always there
        (t / "helper").write_text(s.replace("/sys/module", f"{t}/module").replace("/dev/radio0", "/dev/null")
                                .replace("/run/river-fm-driver.loaded", f"{t}/marker"))
        return subprocess.Popen(["dash", t / "helper", *args], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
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
        self.assertFalse((self.t / "marker").exists())

    def test_after_a_killed_helper(self):
        p = self.start(left=True, args=["unload"])      # ExecStopPost
        p.communicate()
        self.assertEqual((p.returncode, self.log()), (0, ["rmmod radio_wcnss_fm"]))
        self.assertFalse((self.t / "marker").exists())
        p = self.start(left=True)                       # or, if it was in use then, the next connection
        self.assertEqual(p.stdout.readline(), "ready\n")
        p.communicate()
        self.assertIn("rmmod radio_wcnss_fm", self.log())

    def test_unload_with_nothing_to_do(self):
        p = self.start(loaded=True, args=["unload"])
        p.communicate()
        self.assertEqual((p.returncode, (self.t / "log").exists()), (0, False))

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
