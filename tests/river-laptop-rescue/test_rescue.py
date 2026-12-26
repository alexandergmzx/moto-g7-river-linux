#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""build/laptop-rescue: river-rescue against a made-up phone (this file, called as ssh, fastboot or root tool), and the real menu.sh under BusyBox ash."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

HERE = Path(__file__).resolve().parent
KIT = HERE.parents[1] / "build/laptop-rescue"
X18, X15, X12 = "7.1.3-riverX18", "7.1.3-riverX15-gdfd7223a42f1", "7.1.3-riverX12-g91c551eeacd7"
TREE = "sdm632-motorola-river.dtb"


def sha(b):
    return hashlib.sha256(b).hexdigest()


# --- the made-up phone -----------------------------------------------------------------------------------
def phone():
    f = Path(os.environ["FAKE"])
    p = json.loads((f / "p.json").read_text())
    name, args = Path(sys.argv[0]).name, sys.argv[1:]
    now = time.time()
    if p["next"] and now >= p["at"]:
        p.update(mode=p["next"], next="", id=p["id"] + 1)

    def go(mode, kernel=None, after=0.3):
        p.update(next=mode, at=now + after)
        if kernel:
            p["kernel"] = kernel

    def end(code=0, text=""):
        (f / "p.json").write_text(json.dumps(p))
        sys.stdout.write(text)
        sys.exit(code)
    if name == "fastboot":
        with open(f / "calls", "a") as c:
            c.write("fastboot " + " ".join(args) + "\n")
        if p["mode"] not in ("fastboot", "lk2nd"):
            end(1 if args[0] != "devices" else 0)
        if args[0] == "devices":
            end(0, "X\tfastboot\n")
        if args[0] == "getvar":
            v = {"product": "river" if p["mode"] == "fastboot" else "lk2nd-msm8953", "current-slot": p["slot"], "lk2nd:device": p["device"]}[args[1]]
            sys.stderr.write(f"{args[1]}: {v}\n")
            end()
        if args[0] == "boot":
            if "lk2nd" in args[1]:
                go("lk2nd")
            else:
                assert p["mode"] == "lk2nd"
                k = re.search(r"ramboot-(.*)\.img", args[1])[1]
                go("up", k if p["boots"] else X15 if k != X15 else X18)
            end()
        if args[0] == "reboot":
            if p["stops"]:
                p["stops"] -= 1
                go("fastboot")
            else:
                go("up", p["default"])
            end()
        if args[0] == "reboot-bootloader":
            go("fastboot")
            end()
        raise SystemExit("unknown " + str(args))
    if p["mode"] != "up":
        end(255)
    if name == "roottool":
        cmd = args[0]
        with open(f / "calls", "a") as c:
            c.write("root " + cmd + "\n")
        if cmd == "reboot":
            go("fastboot" if p["stops"] else "up", p["default"], 0.6)
        elif cmd == "reboot bootloader":
            go("fastboot", after=0.6)
        elif cmd.startswith("sh /tmp/river-rescue-menu.sh"):
            q = subprocess.run(["busybox", "ash", f / "root/tmp/river-rescue-menu.sh", *cmd.split()[2:]], env={"PATH": "/usr/bin:/bin", "RIVER_TEST_ROOT": str(f / "root")}, capture_output=True, text=True)
            end(q.returncode, q.stdout + q.stderr)
        elif cmd.startswith("/usr/local/sbin/river-charging "):
            word = cmd.split()[1]
            assert word in ("status", "on", "off")
            if word == "on" and p["fault"]:
                end(1, "NOT switched on, a fault stands: x\n")
            end(0, f"did {word}\n")
        else:
            raise SystemExit("unknown root " + cmd)
        end()
    i = next(i for i, a in enumerate(args) if a.startswith("user@"))
    cmd = " ".join(args[i + 1:])
    if m := re.match(r"cat > (/tmp/\S+)$", cmd):
        data = sys.stdin.buffer.read()
        (f / "root" / m[1][1:]).write_bytes(data[:-1] if p["damage"] else data)
        end()
    known = {"uname -r": p["kernel"], "cat /proc/sys/kernel/random/boot_id": str(p["id"]), "cut -d. -f1 /proc/uptime": "50", "cat /sys/class/power_supply/qcom-qg/voltage_now": str(p["uv"]), "cat /sys/class/power_supply/qcom-qg/current_now": str(p["ua"]),
             "systemctl --failed --no-legend --plain": ""}
    if cmd in known:
        end(0, known[cmd] + "\n")
    if "qcom_smbx" in cmd:
        end(0, ("none", "loaded", "service")[p["charger"]] + "\n")
    if cmd.startswith("tar -C"):
        end(subprocess.run(["tar", "-C", f / "summary", "-cf", "-", "."]).returncode)
    raise SystemExit("unknown " + cmd)


@unittest.skipUnless(KIT.is_dir(), "no kit here: build/ is not in Git")
class Rescue(unittest.TestCase):
    def setUp(self):
        self.t = t = Path(tempfile.mkdtemp(prefix="rescue-"))
        self.addCleanup(shutil.rmtree, t, ignore_errors=True)
        self.repo, self.f = t / "repo", t / "fake"
        (self.repo / "build").mkdir(parents=True)
        shutil.copytree(KIT, self.repo / "build/laptop-rescue")
        self.sums = []
        self.art("river/lk2nd-forcefastboot/lk2nd-23.1-forcefastboot-msm8953.img")
        for n, k in (("riverX18", X18), ("riverX15", X15), ("riverX12", X12)):
            self.art(f"river/{n}/ramboot-{k}.img")
            self.art(f"river/{n}/boot/extlinux.conf", f"default {n}\nlabel {n}\n")
        (self.repo / "artifacts/SHA256SUMS").write_text("".join(self.sums))
        boot = self.f / "root/boot"
        for n in ("riverX18", "riverX15"):
            (boot / n).mkdir(parents=True)
            for x in ("vmlinuz", "initramfs", TREE):
                (boot / n / x).write_text("x")
        (boot / "extlinux").mkdir()
        (self.f / "root/tmp").mkdir()
        self.menu = boot / "extlinux/extlinux.conf"
        self.menu.write_text("default riverX18\nlabel riverX18\n")
        (self.f / "summary").mkdir()
        (self.f / "summary/20261226-140000.txt").write_text("run\n")
        (self.f / "bin").mkdir()
        for n in ("ssh", "fastboot", "roottool"):
            (self.f / "bin" / n).symlink_to(Path(__file__).resolve())
        self.p = dict(mode="up", next="", at=0, id=1, kernel=X18, default=X18, slot="a", device="river", boots=1, stops=0, damage=0, charger=0, uv=4060000, ua=0, fault=0)
        self.set()

    def art(self, name, text=None):
        f = self.repo / "artifacts" / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text or name)
        self.sums.append(f"{sha(f.read_bytes())}  {name}\n")

    def set(self, **v):
        self.p.update(v)
        (self.f / "p.json").write_text(json.dumps(self.p))

    def now(self):
        return json.loads((self.f / "p.json").read_text())

    def go(self, *args, rc=0, says=(), stdin=None):
        env = {"PATH": f"{self.f}/bin:/usr/bin:/bin", "HOME": str(self.t), "FAKE": str(self.f), "RIVER_REPO": str(self.repo), "RIVER_ROOT_TOOL": "roottool", "XDG_RUNTIME_DIR": str(self.t),
               "T_BOOT": "4", "T_FAST": "3", "T_POLL": "0.1"}
        q = subprocess.run([self.repo / "build/laptop-rescue/river-rescue", *args], env=env, capture_output=True, text=True, input=stdin, timeout=60)
        out = q.stdout + q.stderr
        self.assertEqual(q.returncode, rc, out)
        for s in [says] if isinstance(says, str) else says:
            self.assertIn(s, out)
        calls = self.calls()
        self.assertNotRegex(calls, r"flash|erase|set_active|format|oem|unlock")
        return out

    def calls(self):
        return (self.f / "calls").read_text() if (self.f / "calls").exists() else ""

    def test_look(self):
        self.go("look", says=("right system", "4060 mV", "does not charge now"))
        self.set(ua=292511)
        self.go("look", says="charges now, 292 mA")
        self.set(ua=-120000)
        self.set(kernel=X15, uv=3700000)
        self.go("look", says=("except sound in calls", "battery is low"))
        self.set(mode="fastboot")
        self.go("look", says="waits in fastboot")
        self.set(mode="off")
        self.go("look", rc=1, says=("\n  3. Stuck: hold ONLY Power", "\n  Never press both volume"))
        self.assertNotIn("root", self.calls())

    def test_from_memory(self):
        for what, kernel in (("x18", X18), ("x15", X15), ("x12", X12)):
            for mode in ("up", "fastboot", "lk2nd"):
                self.set(mode=mode, kernel=X18, next="")
                self.go(what, says="GOOD: River runs river" + kernel[11:14])
                self.assertEqual(self.now()["kernel"], kernel)
        self.assertEqual(self.menu.read_text(), "default riverX18\nlabel riverX18\n")

    def test_from_memory_refuses(self):
        for change, says in ((dict(slot="b"), "slot a"), (dict(device="other"), "does not say river"), (dict(boots=0), "instead of riverX18"), (dict(mode="off"), "does not see River"),
                             (dict(charger=1), "charger driver is loaded")):
            with self.subTest(change):
                self.set(**{**dict(mode="up", next="", kernel=X18, slot="a", device="river", boots=1, charger=0), **change})
                self.go("x18", rc=1, says=says)
        self.set(mode="up", next="", charger=0, boots=1, slot="a", device="river")
        for name in (f"river/riverX18/ramboot-{X18}.img", "river/lk2nd-forcefastboot/lk2nd-23.1-forcefastboot-msm8953.img"):
            f = self.repo / "artifacts" / name
            keep = f.read_text()
            f.write_text("damaged")
            (self.f / "calls").write_text("")
            self.go("x18", rc=1, says="missing or damaged")
            self.assertEqual(self.calls(), "")
            f.write_text(keep)

    def test_restart(self):
        self.go("reboot", says="GOOD: River runs " + X18)
        self.assertGreater(self.now()["id"], 1)         # really a new start
        self.set(mode="up", next="", stops=1)
        self.go("reboot", rc=1, says="stopped in fastboot")
        self.go("restart", rc=1, says="once more")
        self.go("restart", says="GOOD")
        self.go("restart", says="not in fastboot")
        self.set(charger=1)
        (self.f / "calls").write_text("")
        self.go("reboot", rc=1, says="charger driver is loaded")
        self.assertNotIn("root", self.calls())
        self.set(charger=2, stops=0)                             # automatic charging: its service takes the driver out by itself
        self.go("reboot", says="GOOD: River runs " + X18)
        self.set(charger=0, mode="off")
        self.go("reboot", rc=1, says="does not see River")

    def test_menu(self):
        self.go("menu15", says="River starts riverX15")
        self.assertEqual(self.menu.read_text(), "default riverX15\nlabel riverX15\n")
        self.go("menu15", says="already the normal system")
        self.go("menu18", says="River starts riverX18")
        self.assertEqual(self.menu.read_text(), "default riverX18\nlabel riverX18\n")
        self.assertEqual([x.name for x in self.menu.parent.iterdir()], ["extlinux.conf"])

    def test_menu_refuses(self):
        before = self.menu.read_bytes()
        self.set(damage=1)
        self.go("menu15", rc=1, says="NOT changed")
        self.set(damage=0)
        (self.f / f"root/boot/riverX15/{TREE}").unlink()
        self.go("menu15", rc=1, says=("is not there", "NOT changed"))
        (self.f / f"root/boot/riverX15/{TREE}").write_text("x")
        conf = self.repo / "artifacts/river/riverX15/boot/extlinux.conf"
        conf.write_text("default other\n")
        self.go("menu15", rc=1, says="missing or damaged")
        self.set(mode="fastboot")
        self.go("menu18", rc=1, says="River must run for this")
        self.set(mode="off")
        self.go("menu18", rc=1, says="does not see River")
        self.assertEqual(self.menu.read_bytes(), before)

    def test_charging_in_river(self):
        for word, does in (("charging", "status"), ("charge-on", "on"), ("charge-off", "off")):
            self.go(word, says="did " + does)
        self.go(stdin="11\n12\n13\nq\n", says=("did status", "did on", "did off"))
        self.set(fault=1)
        self.go("charge-on", rc=1, says=("a fault stands", "tell the desktop", "fastboot screen"))
        (self.f / "calls").write_text("")
        self.set(mode="fastboot")
        self.go("charge-on", rc=1, says="charges by itself")
        self.set(mode="off")
        self.go("charge-on", rc=1, says=("does not see River", "Battery empty"))
        self.assertNotIn("root", self.calls())

    def test_charge_save_and_the_list(self):
        self.go("save", says="20261226-140000.txt")
        self.go("charge", says="GOOD: it charges")
        self.assertEqual(self.now()["mode"], "fastboot")
        out = self.go(stdin="x\n1\n2\n1\nq\n", says=("RIVER RESCUE", "waits in fastboot", "GOOD", "right system"))
        self.assertEqual(out.count("RIVER RESCUE"), 5)
        self.go("nonsense", rc=2)


if __name__ == "__main__":
    if Path(sys.argv[0]).name in ("ssh", "fastboot", "roottool"):
        phone()
    unittest.main()
