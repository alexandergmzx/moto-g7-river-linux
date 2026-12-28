#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The installer of the silent notices on a made-up phone: in, again, out, and back to the older guard when a step fails."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[2]
KIT, UNITS = REPO / "build/lowbatt-notice", REPO / "devices/river/fixes/lowbatt"
NEW = {"river-lowbatt": REPO / "scripts/river-lowbatt.sh", "20-river.conf": KIT / "20-river.conf",
       **{n: UNITS / n for n in ("river-lowbatt.service", "river-lowbatt-soon.service", "river-lowbatt-soon.timer")}}
WHERE = {"river-lowbatt": "usr/local/sbin/", "20-river.conf": "etc/UPower/UPower.conf.d/"}
STUB = r'''#!/bin/sh
T=$RIVER_ROOT
case ${0##*/} in
systemctl)
    echo "$*" >> "$T/calls"
    [ ! -e "$T/fail" ] || ! grep -qxF -- "$*" "$T/fail" || { rm "$T/fail"; exit 1; }
    case "$*" in "is-active --quiet river-lowbatt.timer") [ ! -e "$T/no-timer" ] ;; is-active*) false ;; esac ;;
journalctl) [ -e "$T/no-check" ] || echo "ok: V_est=4025000 V=4000000 I=-100000 USB=in threshold=3750000 dry=0" ;;
esac
'''


@unittest.skipUnless(KIT.is_dir(), "the kit in build/ is not in git")
class Kit(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.r = r = Path(d.name)
        self.stage = r / "tmp/stage"
        for p in ("bin", "tmp/stage", "usr/local/sbin", "etc/systemd/system", "proc", "run"):
            (r / p).mkdir(parents=True)
        for n in ("systemctl", "journalctl", "runuser", "notify-send", "sync"):
            (r / "bin" / n).write_text(STUB)
            (r / "bin" / n).chmod(0o755)
        for n, f in NEW.items():
            (self.stage / n).write_bytes(f.read_bytes())
        (self.stage / "phone.sh").write_bytes((KIT / "phone.sh").read_bytes())
        subprocess.run("sha256sum -- * > SUMS", shell=True, cwd=self.stage, check=True)
        (r / "proc/uptime").write_text("5000.1 1.0\n")
        (r / "etc/river-lowbatt.conf").write_text("# x\nLOWBATT_UV=3750000\n")
        self.path("river-lowbatt").write_text("old guard\n")
        self.path("river-lowbatt").chmod(0o755)
        self.path("river-lowbatt.service").write_text("old unit\n")
        self.path("river-lowbatt.service").chmod(0o644)
        self.before = self.tree()

    def path(self, name):
        return self.r / WHERE.get(name, "etc/systemd/system/") / name

    def tree(self):
        return {str(f.relative_to(self.r)): (f.read_bytes(), f.stat().st_mode & 0o777) for d in ("usr", "etc") for f in (self.r / d).rglob("*") if f.is_file()}

    def sh(self, verb):
        p = subprocess.run(["busybox", "sh", str(self.stage / "phone.sh"), verb], capture_output=True, text=True, timeout=30,
                           env={"PATH": f"{self.r}/bin:/usr/bin:/bin", "RIVER_ROOT": str(self.r), "NAP": "true"})
        self.out = p.stdout + p.stderr
        return p.returncode

    def new(self):
        for n, f in NEW.items():
            self.assertEqual(self.path(n).read_bytes(), f.read_bytes(), n)
            self.assertEqual(self.path(n).stat().st_mode & 0o777, 0o755 if n == "river-lowbatt" else 0o644, n)

    def test_in_again_and_out(self):
        for _ in 1, 2:
            self.assertEqual(self.sh("install"), 0, self.out)
            self.assertIn("INSTALLED", self.out)
            self.new()
        self.assertEqual(self.sh("undo"), 0, self.out)
        self.assertEqual(self.tree(), self.before)
        self.assertIn("restart river-lowbatt.timer", (self.r / "calls").read_text())

    def test_a_step_fails_and_the_old_guard_is_back(self):
        for what in ("daemon-reload", "restart river-lowbatt.timer", "try-restart upower.service", "no-check"):
            (self.r / ("no-check" if what == "no-check" else "fail")).write_text(what + "\n")
            self.assertEqual(self.sh("install"), 1, what + self.out)
            self.assertIn("BACK: the older guard", self.out)
            self.assertNotIn("INSTALLED", self.out)
            self.assertEqual(self.tree(), self.before, what)
            (self.r / "no-check").unlink(missing_ok=True)

    def test_refusals_change_nothing(self):
        def changed(): (self.stage / "river-lowbatt").write_text("other")
        def young(): (self.r / "proc/uptime").write_text("90.1 1.0\n")
        def limit(): (self.r / "etc/river-lowbatt.conf").write_text("LOWBATT_UV=3650000\n")
        for change in (lambda: (self.r / "no-timer").touch(), lambda: (self.r / "run/river-lowbatt.hold").touch(), young, limit, changed):
            change()
            before = self.tree()
            self.assertEqual(self.sh("install"), 3, self.out)
            self.assertEqual(self.tree(), before)

    def test_undo_without_kept_files_changes_nothing(self):
        self.assertEqual(self.sh("undo"), 1)
        self.assertEqual(self.tree(), self.before)

    def test_the_trial_copy_cannot_switch_off(self):
        """The edits of "trial", applied to today's guard; then a battery far too low, for real."""
        import re
        text = (KIT / "phone.sh").read_text()
        sed = text[text.index("\tsed -i -e 's|^case"):text.index("\tgrep -q 'LOWBATT_DRY:-0'")]
        t = self.r / "trial"
        (t / "state").mkdir(parents=True)
        guard = (REPO / "scripts/river-lowbatt.sh").read_text().replace("SYS=/sys PROC=/proc RUN=/run ETC=/etc\n", f"SYS={self.r}/sys PROC={self.r}/proc RUN={self.r}/run ETC={self.r}/etc\n")
        (t / "guard").write_text(guard)
        subprocess.run(["busybox", "sh", "-c", f"T={t}\n{sed}"], check=True)
        q = self.r / "sys/class/power_supply/qcom-qg"
        q.mkdir(parents=True)
        (q / "voltage_now").write_text("3500000\n")
        (q / "current_now").write_text("0\n")
        (t / "cable").write_text("out\n")
        (t / "limit").write_text("3750000\n")
        (self.r / "run/river-lowbatt.conf").write_text("LOWBATT_DRY=0\n")
        (self.r / "bin/systemd-inhibit").write_text("#!/bin/sh\n")
        (self.r / "bin/systemd-inhibit").chmod(0o755)
        p = subprocess.run(["busybox", "sh", str(t / "guard"), "check"], capture_output=True, text=True, timeout=30, env={"PATH": f"{self.r}/bin:/usr/bin:/bin", "RIVER_ROOT": str(self.r)})
        calls = (self.r / "calls").read_text()
        self.assertIn("DRY RUN: would power off", p.stdout, p.stderr)
        self.assertNotIn("poweroff", calls)
        self.assertNotRegex(calls, re.compile(r"river-lowbatt-soon|stop|start"))


if __name__ == "__main__":
    unittest.main()
