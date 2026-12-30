#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""build/riverX18-sleeppc/setup.sh on a made-up phone, under dash and BusyBox: install, undo, what it refuses, and the way back by itself.

systemctl is a stand-in; the programs that setup.sh starts are the real ones. No phone, no network.
"""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[2]
KIT, OLD = REPO / "build/riverX18-sleeppc", REPO / "build/riverX18-92/charge/river-charge.py"
SETUP = Path(os.environ.get("SETUP", KIT / "setup.sh"))
if not SETUP.exists() or not OLD.exists():
    print("skipped: no build/riverX18-sleeppc")
    sys.exit(0)
sys.path.insert(0, str(REPO / "tests/river-charge-controller"))
import sim                                                                      # noqa: E402

# "active" lists the services that run; "bad" names what goes wrong at a restart with the new program: hang, dead, fault, refuse
SYSTEMCTL = """#!/bin/sh
echo "$*" >> "$RIVER_ROOT/calls"
case $1 in
is-active) grep -qx "$3" "$RIVER_ROOT/active" ;;
restart)
	bad=; cmp -s "$RIVER_ROOT/usr/local/sbin/river-charge" "$RIVER_ROOT/old" || bad=$(cat "$RIVER_ROOT/bad")
	[ "$bad" != refuse ] || exit 1
	[ "$bad" != dead ] || echo river-charge.service > "$RIVER_ROOT/active"
	[ "$bad" != hang ] || exit 0
	at=$(($(cut -d. -f1 /proc/uptime) + 5)) state=measure
	[ "$bad" != fault ] || echo "made up" > "$RIVER_ROOT/var/lib/river-charge/fault"
	[ ! -e "$RIVER_ROOT/var/lib/river-charge/fault" ] || state=fault	# on disk: it blocks the old program too
	printf 'state=%s\\nwhy=made up\\nat=%s\\n' $state $at > "$RIVER_ROOT/run/river-charge/status" ;;
*) exit 9 ;;
esac
"""


class Setup(unittest.TestCase):
    shell = ["dash"]

    def setUp(self):
        base = Path(tempfile.mkdtemp(prefix="river-setup-"))
        self.addCleanup(shutil.rmtree, base, ignore_errors=True)
        self.r, self.kit = base / "phone", base / "kit"
        self.phone = sim.Sim(self.r)
        shutil.copytree(KIT, self.kit, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy(SETUP, self.kit / "setup.sh")
        subprocess.run(["sh", "sums.sh"], cwd=self.kit, check=True, capture_output=True)
        self.prog, self.kept = self.r / "usr/local/sbin/river-charge", self.r / "var/lib/river-sleeppc/river-charge.old"
        self.prog.parent.mkdir(parents=True)
        shutil.copy(OLD, self.prog); shutil.copy(OLD, self.r / "old")
        self.prog.chmod(0o755)
        (self.r / "proc").mkdir()
        (self.r / "proc/uptime").symlink_to("/proc/uptime")
        (self.r / "active").write_text("river-charge.service\nriver-charge-guard.service\n")
        (self.r / "bad").write_text("")
        (self.r / "run/river-charge/status").write_text("state=hold\nwhy=before\nat=5\n")
        (self.r / "systemctl").write_text(SYSTEMCTL)
        (self.r / "systemctl").chmod(0o755)
        self.old, self.new = OLD.read_bytes(), (KIT / "charge/river-charge.py").read_bytes()

    def do(self, word, code):
        p = subprocess.run([*self.shell, str(self.kit / "setup.sh"), word], capture_output=True, text=True, timeout=60, cwd="/",
                           env={**os.environ, "RIVER_ROOT": str(self.r), "SYSTEMCTL": str(self.r / "systemctl"), "TICK": "0"})
        self.out = p.stdout + p.stderr
        self.assertEqual(p.returncode, code, self.out)
        return self.out

    def restarts(self):
        calls = self.r / "calls"
        lines = calls.read_text().splitlines() if calls.exists() else []
        self.assertEqual({x for x in lines if not x.startswith("is-active ")} - {"restart river-charge.service"}, set())
        return lines.count("restart river-charge.service")

    def untouched(self, word, why):
        before = self.prog.read_bytes()
        self.assertIn(why, self.do(word, 1))
        self.assertIn("REFUSED, nothing changed", self.out)
        self.assertEqual((self.prog.read_bytes(), self.restarts()), (before, 0))

    def test_install_and_undo(self):
        self.assertIn("installed: the old one", self.do("status", 0))
        self.assertIn("INSTALLED", self.do("install", 0))
        self.assertEqual((self.prog.read_bytes(), self.kept.read_bytes(), self.restarts()), (self.new, self.old, 1))
        self.assertEqual(self.prog.stat().st_mode & 0o777, 0o755)
        self.assertIn("installed: the one for a sleeping", self.do("status", 0))
        self.assertIn("already", self.do("install", 0))
        self.assertIn("UNDONE", self.do("undo", 0))
        self.assertEqual((self.prog.read_bytes(), self.restarts()), (self.old, 2))
        self.assertIn("nothing to undo", self.do("undo", 0))
        self.assertEqual([f.name for f in self.prog.parent.iterdir()], ["river-charge"])

    def test_refuses_while_charging(self):
        """Each sign of a charge alone is enough, for both ways."""
        for word in ("install", "undo"):
            if word == "undo":
                self.do("install", 0)
                (self.r / "calls").unlink()
            regs = self.r / "sys/kernel/debug/regmap/0-02/registers"
            for text in (b"1042: 01\n", b"XXXXXXXXX"):
                with open(regs, "r+b") as f:
                    f.seek(9 * 0x1042); f.write(text)
                self.untouched(word, "charge enable cannot be read")
            self.phone.show()
            text = self.phone.control.read_text()
            self.phone.control.write_text(text.replace("charging=0", "charging=1"))
            self.untouched(word, "the driver says")
            self.phone.control.write_text(text)
            (self.r / "var/lib/river-charge/session").write_text("charging\n")
            self.untouched(word, "orderly")
            (self.r / "var/lib/river-charge/session").unlink()

    def test_refuses_what_it_does_not_know(self):
        with self.subTest("a fault"):
            (self.r / "var/lib/river-charge/fault").write_text("made up\n")
            self.untouched("install", "made up")
            (self.r / "var/lib/river-charge/fault").unlink()
        with self.subTest("another version"):
            self.prog.write_bytes(self.old + b"#\n")
            self.untouched("install", "not the version")
            self.untouched("undo", "missing")
            self.prog.write_bytes(self.old)
        with self.subTest("unreadable here"):
            (self.phone.gauge / "voltage_now").unlink()
            self.untouched("install", "cannot read")
            self.phone.show()
        with self.subTest("a damaged kit"):
            with open(self.kit / "charge/river-charge.py", "a") as f:
                f.write("#\n")
            self.untouched("install", "SHA256SUMS")

    def test_damaged_old_file(self):
        self.do("install", 0)
        (self.r / "calls").unlink()
        self.kept.write_bytes(b"x")
        self.untouched("undo", "not the recorded one")

    def test_goes_back_by_itself(self):
        for bad in ("refuse", "hang", "dead", "fault"):
            with self.subTest(bad):
                (self.r / "bad").write_text(bad)
                (self.r / "run/river-charge/status").write_text("state=hold\nwhy=before\nat=5\n")
                (self.r / "active").write_text("river-charge.service\nriver-charge-guard.service\n")
                self.do("install", 3)
                self.assertEqual(self.prog.read_bytes(), self.old)
                self.assertNotIn("INSTALLED\n", self.out.replace("NOT INSTALLED", ""))
                stays = bad in ("dead", "fault")    # the guard's service stays away here; a fault holds the old program back too
                self.assertIn("FAILED, the old one is in place" if stays else "the old one is back", self.out)
                self.assertEqual("made up. Look at it, then: river-charge faults clear" in self.out, bad == "fault", self.out)

    def test_switched_off(self):
        """river-charging off: the file changes, nothing is started."""
        (self.r / "active").write_text("")
        self.assertIn("not started by this", self.do("install", 0))
        self.assertEqual((self.prog.read_bytes(), self.restarts()), (self.new, 0))
        self.do("undo", 0)
        self.assertEqual((self.prog.read_bytes(), self.restarts()), (self.old, 0))

    def test_undo_with_a_fault(self):
        self.do("install", 0)
        (self.r / "bad").write_text("")
        (self.r / "var/lib/river-charge/fault").write_text("made up\n")
        self.do("undo", 0)
        self.assertEqual(self.prog.read_bytes(), self.old)

    def test_the_recorded_sums(self):
        """Of the kit itself; the other tests write their own."""
        p = subprocess.run(["sha256sum", "-c", "--quiet", "--strict", "SHA256SUMS"], cwd=KIT, capture_output=True, text=True)
        self.assertEqual((p.returncode, p.stdout + p.stderr), (0, ""))
        self.assertEqual(len((KIT / "SHA256SUMS").read_text().splitlines()), 6)

    def test_usage(self):
        self.assertIn("setup.sh install", self.do("", 2))


@unittest.skipUnless(shutil.which("busybox"), "no busybox")
class Busybox(Setup):
    shell = ["busybox", "sh"]


# (text, instead, the test that must fail)
BROKEN = [
    ('"1042: "[0-9a-f][02468ace]) ;;', '*) ;;', "refuses_while_charging"),
    ("|| no \"the driver says", "|| echo \"the driver says", "refuses_while_charging"),
    ('[ ! -e "$CTRL/session" ] ||', "true ||", "refuses_while_charging"),
    ('[ -z "$fault" ] || no', "true || no", "refuses_what_it_does_not_know"),
    ('[ "$now" = $OLD_SUM ] || no', "true || no", "refuses_what_it_does_not_know"),
    ('*"cannot read"* | ', "", "refuses_what_it_does_not_know"),
    ("sha256sum -c SHA256SUMS > /dev/null 2>&1 ||", "true ||", "refuses_what_it_does_not_know"),
    ('[ "$(sum "$KEPT")" = $OLD_SUM ] || no "the kept', 'true || no "the kept', "damaged_old_file"),
    ('[ "${at:-0}" -gt $((from + 1)) ]', "true", "goes_back_by_itself"),
    ('[ "$state" != fault ] ||', "true ||", "goes_back_by_itself"),
    ("for u in river-charge river-charge-guard; do running $u || {", "for u in river-charge; do running $u || {", "goes_back_by_itself"),
    ('[ -n "$ran" ] || {', "true || {", "switched_off"),
    ('[ ! -e "$CTRL/fault" ] || echo "Nothing', 'true || echo "Nothing', "goes_back_by_itself"),
]


def one(piece):
    old, new, test = piece
    text = (KIT / "setup.sh").read_text()
    if text.count(old) != 1:
        return f"{text.count(old)} times: {old!r}"
    with tempfile.TemporaryDirectory() as folder:
        (Path(folder) / "setup.sh").write_text(text.replace(old, new))
        p = subprocess.run([sys.executable, "-B", __file__, f"Setup.test_{test}"], capture_output=True, text=True, timeout=100,
                           env={**os.environ, "SETUP": f"{folder}/setup.sh"})
    return "" if "AssertionError" in p.stderr and "FAILED (" in p.stderr else f"{test} did not notice {old!r}\n{p.stderr[-500:]}"


@unittest.skipIf("SETUP" in os.environ, "a broken copy")
class Broken(unittest.TestCase):
    def test_each(self):
        with ThreadPoolExecutor(4) as pool:
            self.assertEqual([r for r in pool.map(one, BROKEN) if r], [])


if __name__ == "__main__":
    unittest.main()
