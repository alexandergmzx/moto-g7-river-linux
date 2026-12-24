#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""scripts/river-packages.sh against a made-up phone: a fake ssh with fake apk and sudo.

The script runs from a temporary copy of the repo; the battery and upgrade checks are stand-ins.
No phone, no network.
"""
from datetime import date, timedelta
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[2]
PIN = "not-a-real-pin"
HOLD = "linux-postmarketos-qcom-msm8953=7.1.3-r2"
SSH = r"""#!/bin/sh
[ ! -e "$T/ssh-down" ] || exit 255
for a; do cmd=$a; done
cmd=$(printf '%s' "$cmd" | sed "s#/etc/apk/#$T/phone/etc/apk/#g; s#/boot/#$T/phone/boot/#g; s#/run/systemd#$T/phone/run/systemd#g; s#/sys/module#$T/phone/sys/module#g")
PATH="$T/bin:$PATH" exec sh -c "$cmd"
"""
SUDO = f"""#!/bin/sh
[ "$1" = -S ] && [ "$2" = -p ] || exit 99
read -r pin; [ "$pin" = {PIN} ] || {{ echo "sudo: incorrect password" >&2; exit 1; }}
shift 3; exec "$@"
"""
APK = r"""#!/bin/sh
echo "$*" >> "$T/apk-calls"
w=$T/phone/etc/apk/world
case "$*" in
update) echo "OK: 1 distinct packages available" ;;
"add --simulate linux-"*) cat "$T/hold-out" ;;
"add linux-"*) shift; echo "$1" >> $w; echo "OK: 5 MiB" ;;
"add --simulate "*) cat "$T/add-out" ;;
"add "*) shift; for p; do grep -qx "$p" $w || echo "$p" >> $w; done
  [ ! -e "$T/world-extra" ] || echo surprise >> $w
  cat "$T/add-real" 2>/dev/null || cat "$T/add-out" ;;
"del --simulate "*|"del "*) cat "$T/del-out" ;;
*) echo "fake apk: refused: $*" >&2; exit 99 ;;
esac
"""


def lines(verb, *names):
    """As apk 3.0.11 prints it on the phone, downloads first."""
    down = "".join(f"({i:>2}/{len(names)}) Downloading {n}-1.0-r0\n" for i, n in enumerate(names, 1))
    return (f"Downloading {len(names)} packages...\n{down}Proceeding with upgrade...\n" if verb == "Installing" else "") + "".join(f"({i:>2}/{len(names)}) {verb} {n} (1.0-r0)\n" for i, n in enumerate(names, 1)) + "OK: 9 MiB\n"


class Packages(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.t = t = Path(tmp.name)
        self.repo, self.phone = t / "repo", t / "phone"
        self.script = self.put(self.repo / "scripts/river-packages.sh",
                               (REPO / "scripts/river-packages.sh").read_text(), 0o755)
        self.put(self.repo / "scripts/river-phone-lib.sh", (REPO / "scripts/river-phone-lib.sh").read_text())
        self.put(self.repo / "scripts/river-battery-check.sh", '#!/bin/sh\n[ ! -e "$T/battery-low" ]\n', 0o755)
        self.put(self.repo / "scripts/river-apply-fixes.sh",
                 '#!/bin/sh\ncat "$T/upgrade-rc" 2>/dev/null | grep -q . && exit 3\n'
                 'grep -q "^%s$" "$T/phone/etc/apk/world" || exit 3\necho "Upgrade check: OK"\n' % HOLD, 0o755)
        self.put(self.repo / "devices/river/apps/packages.list", "# names\nbeta\nalpha\n")
        self.put(self.repo / "devices/river/apps/packages.expected", "# all\nalpha\nbeta\nlibz\n")
        self.backup(0)
        self.put(t / "pin", PIN + "\n", 0o600)
        for name, text in (("ssh", SSH), ("apk", APK), ("sudo", SUDO),
                           ("uname", '#!/bin/sh\ncat "$T/kernel"\n'),
                           ("systemctl", "#!/bin/sh\nexit 0\n"),
                           ("pgrep", '#!/bin/sh\ncat "$T/processes" 2>/dev/null\n')):
            self.put(t / "bin" / name, text, 0o755)
        self.put(t / "kernel", "7.1.3-riverX12-g91c551eeacd7\n")
        self.world = self.put(self.phone / "etc/apk/world", f"busybox\n{HOLD}\n")
        self.menu = self.put(self.phone / "boot/extlinux/extlinux.conf", "default riverX12\n")
        self.put(t / "add-out", lines("Installing", "libz", "alpha", "beta"))
        self.put(t / "del-out", lines("Purging", "beta", "alpha", "libz"))
        self.put(t / "hold-out", "OK: 5 MiB\n")

    def put(self, path, text, mode=0o644):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        path.chmod(mode)
        return path

    def backup(self, days):
        d = self.repo / "backups/river"
        if d.exists():
            shutil.rmtree(d)
        (d / f"{date.today() - timedelta(days=days)}-rootfs").mkdir(parents=True)

    def run_it(self, command, rc=0, text=""):
        p = subprocess.run([self.script, command], text=True, capture_output=True, timeout=60,
                           env={"PATH": f"{self.t}/bin:{os.environ['PATH']}", "T": str(self.t), "HOME": str(self.t),
                                "SSH": str(self.t / "bin/ssh"), "SUDO_PIN_FILE": str(self.t / "pin")})
        said = p.stdout + p.stderr
        self.assertEqual(p.returncode, rc, said)
        self.assertIn(text, said)
        self.assertNotIn(PIN, said)
        return said

    def calls(self):
        f = self.t / "apk-calls"
        return f.read_text().splitlines() if f.exists() else []

    def changed(self):
        return [c for c in self.calls() if "--simulate" not in c and c != "update"]

    def test_install(self):
        self.run_it("install", text="installed: 3 packages")
        self.assertEqual(self.calls(), ["add --simulate alpha beta", "add alpha beta"])
        self.assertEqual(sorted(self.world.read_text().split()), sorted(["busybox", HOLD, "alpha", "beta"]))

    def test_check_and_simulate_change_nothing(self):
        before = self.world.read_text()
        self.run_it("check", text="kernel package: held")
        self.run_it("simulate", text="3 new packages")
        self.assertEqual((self.world.read_text(), self.changed()), (before, []))

    def test_any_other_action_stops_before_the_install(self):
        good = lines("Installing", "alpha", "beta")
        for text, why in ((good.replace("OK", "( 3/3) Upgrading libc (1-r0 -> 2-r0)\nOK"), "Upgrading libc"),
                          (good.replace("OK", "( 3/3) Purging alpha (1-r0)\nOK"), "Purging alpha"),
                          (good.replace("OK", "( 3/3) Replacing alpha (1-r0)\nOK"), "Replacing alpha"),
                          (good.replace("OK", "( 3/3) Installing linux-firmware (1-r0)\nOK"), "linux-firmware"),
                          (good.replace("OK", "( 3/3) ??\nOK"), "cannot read"),
                          (good.replace("OK", "ERROR: broken\nOK"), "broken"),
                          (good.replace("OK: 9 MiB\n", ""), "did not end with OK")):
            with self.subTest(why=why):
                self.put(self.t / "add-out", text)
                self.run_it("install", 3, why)
                self.assertEqual(self.changed(), [])

    def test_gates(self):
        def undo_backup(): self.backup(0)
        for name, do, undo, why in (
                ("old backup", lambda: self.backup(4), undo_backup, "4 days old"),
                ("battery", lambda: self.put(self.t / "battery-low", ""), lambda: (self.t / "battery-low").unlink(), "battery"),
                ("kernel", lambda: self.put(self.t / "kernel", "7.1.3-riverX14-g1\n"),
                 lambda: self.put(self.t / "kernel", "7.1.3-riverX12-g1\n"), "not riverX12"),
                ("charger", lambda: (self.phone / "sys/module/qcom_smbx").mkdir(parents=True),
                 lambda: (self.phone / "sys/module/qcom_smbx").rmdir(), "module qcom_smbx"),
                ("unit", lambda: self.put(self.phone / "run/systemd/transient/x13-watch.service", ""),
                 lambda: (self.phone / "run/systemd/transient/x13-watch.service").unlink(), "unit x13-watch"),
                ("kit", lambda: self.put(self.t / "processes", "4194999 bash build/river-charge-own/own.sh charge\n"),
                 lambda: (self.t / "processes").unlink(), "another phone run"),
                ("backup running", lambda: self.put(self.t / "processes", "4194999 bash scripts/river-rootfs-backup.sh --run\n"),
                 lambda: (self.t / "processes").unlink(), "another phone run"),
                ("no answer", lambda: self.put(self.t / "ssh-down", ""), lambda: (self.t / "ssh-down").unlink(), "did not answer"),
                ("upgrade check", lambda: self.put(self.t / "upgrade-rc", "3\n"),
                 lambda: (self.t / "upgrade-rc").unlink(), "nothing was installed")):
            with self.subTest(name):
                do()
                self.run_it("install", 3, why)
                self.assertEqual(self.changed(), [])
                undo()
        self.run_it("install")

    def test_a_kernel_build_is_no_phone_run(self):
        self.put(self.t / "processes", "4194999 bash build/riverX15/build.sh\n")
        self.run_it("simulate")

    def test_a_test_copy_elsewhere_is_no_phone_run(self):
        self.put(self.t / "processes", "12 /bin/bash /dev/shm/x/pc/build/river-charge-own/own.sh charge\n")
        self.run_it("simulate")
        self.put(self.t / "processes", f"12 /bin/bash {self.repo}/build/river-charge-own/own.sh charge\n")
        self.run_it("simulate", 3, "another phone run")

    def test_own_units_do_not_count_as_busy(self):
        self.put(self.phone / "run/systemd/transient/river-usb-awake.service", "")
        self.put(self.phone / "run/systemd/transient/river-apps-awake.service", "")
        self.run_it("check")

    def test_lock_of_the_charging_kit(self):
        lock = self.put(self.repo / "build/river-charge-own/state/lock", "")
        with subprocess.Popen(["flock", str(lock), "sh", "-c", "echo held; read x"], stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, text=True) as p:
            p.stdout.readline()
            self.run_it("simulate", 3, "holds the phone")
            p.communicate("\n")
        self.run_it("simulate")
        # a caller that already holds it passes it on
        env = {"PATH": f"{self.t}/bin:{os.environ['PATH']}", "T": str(self.t), "HOME": str(self.t),
               "SSH": str(self.t / "bin/ssh"), "SUDO_PIN_FILE": str(self.t / "pin")}
        p = subprocess.run(["bash", "-c", f'exec 9>"{lock}"; flock -n 9 && "{self.script}" simulate'],
                           env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

    def test_prepare_holds_the_kernel_and_keeps_the_menu(self):
        self.world.write_text("busybox\n")
        self.run_it("install", 3)
        self.run_it("prepare", text="prepared")
        self.assertIn(HOLD, self.world.read_text())
        copy = self.menu.with_name("extlinux.conf.riverX12")
        self.assertEqual(copy.read_text(), self.menu.read_text())
        n = len(self.changed())
        self.run_it("prepare")
        self.assertEqual(len(self.changed()), n, "a second run changes nothing")
        copy.write_text("something else\n")
        self.run_it("prepare", 3, "differs")
        self.assertEqual(copy.read_text(), "something else\n")

    def test_prepare_stops_if_the_hold_would_change_packages(self):
        self.world.write_text("busybox\n")
        self.put(self.t / "hold-out", lines("Upgrading", "foo"))
        self.run_it("prepare", 3, "would change packages")
        self.assertEqual(self.changed(), [])

    def test_after_the_install(self):
        self.put(self.t / "world-extra", "")
        self.run_it("install", 3, "AFTER the install")

    def test_real_run_differs_from_the_simulation(self):
        self.put(self.t / "add-real", lines("Upgrading", "alpha"))
        self.run_it("install", 3, "Upgrading alpha")

    def test_remove(self):
        self.run_it("remove", text="removed: 3 packages")
        self.assertEqual(self.changed(), ["del alpha beta"])
        self.put(self.t / "del-out", lines("Purging", "alpha", "phosh"))
        self.run_it("remove", 3, "phosh")
        self.assertEqual(self.changed(), ["del alpha beta"])

    def test_wrong_pin_and_usage(self):
        self.put(self.t / "pin", "wrong\n", 0o600)
        self.run_it("simulate", 3, "apk failed")
        self.run_it("upgrade", 2)


class Lists(unittest.TestCase):
    def test_lists(self):
        d = REPO / "devices/river/apps"
        names, expected = ([x for x in (d / f).read_text().splitlines() if not x.startswith("#")]
                           for f in ("packages.list", "packages.expected"))
        self.assertEqual(names, sorted(set(names)))
        self.assertEqual(expected, sorted(set(expected)))
        self.assertLessEqual(set(names), set(expected))
        for n in expected:
            self.assertNotRegex(n, r"^(linux-|postmarketos-|systemd|mesa|dnsmasq$)|firmware|udev|plymouth|mkinitfs")


if __name__ == "__main__":
    unittest.main()
