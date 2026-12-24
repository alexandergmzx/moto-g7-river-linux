# SPDX-License-Identifier: MIT
"""One made-up phone (world.py) with the kit's real files staged on it. Runs only in the closed namespace of the controller's tests."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
KIT = REPO / "build/lowbatt-install"
UNITS = REPO / "devices/river/fixes/lowbatt"
sys.path.insert(0, str(REPO / "tests/river-charge-controller/own-charge"))
import sandbox      # noqa: E402,F401
import world        # noqa: E402

NAMES = ("systemctl", "systemd-run", "systemd-inhibit", "busctl", "journalctl", "nap", "clock")


def broken(name, text):
    """test_broken.py: one protection taken out of one file."""
    if "LBI_BREAK" in os.environ:
        file, old, new = json.loads(os.environ["LBI_BREAK"])
        if file == name:
            assert text.count(old) == 1, (file, old, text.count(old))
            return text.replace(old, new)
    return text


def adapt(name, text, root):
    """What differs on the made-up phone: the clock, no real sync, and the guard's four folders."""
    text = broken(name, text)
    if name == "lowbatt-phone.sh":
        text, n = re.subn(r"\$\(date \+%s\)", "$(clock)", text)
        assert n == 3, n
        text = re.sub(r"(?m)^(\t*)sync$", r"\1true", text)
    if name == "river-lowbatt":
        text, n = re.subn(r"(?m)^SYS=/sys PROC=/proc RUN=/run ETC=/etc$", f"SYS={root}/sys PROC={root}/proc RUN={root}/run ETC={root}/etc", text)
        assert n == 1
    return text


class Phone:
    def __init__(self, test, **values):
        self.root = r = Path(tempfile.mkdtemp(prefix="lbi-"))
        test.addCleanup(shutil.rmtree, r, ignore_errors=True)
        test.addCleanup(sandbox.end, r)
        self.bin = r / "standins"
        self.bin.mkdir()
        shutil.copy(HERE / "world.py", self.bin / "world.py")
        for name in NAMES:
            (self.bin / name).symlink_to("world.py")
        (self.bin / "world.py").chmod(0o755)
        (self.bin / "sha256sum").symlink_to("/usr/bin/busybox")     # the phone's, which does not know --quiet and --strict
        self.env = {"PATH": f"{self.bin}:/usr/bin:/bin", "RIVER_ROOT": str(r), "NAP": "nap", "LC_ALL": "C", "PYTHONDONTWRITEBYTECODE": "1", "TMPDIR": "/dev/shm"}
        for d in ("etc/systemd/system", "usr/local/sbin", "var/lib/river-charge", "var/lib/river-charging", "sys/module/qcom_smbx", "run/systemd/system", "tmp"):
            (r / d).mkdir(parents=True)
        (r / "world.json").write_text(json.dumps(world.START))
        self.set(**values)
        self.staged = r / "tmp/river-lowbatt-install"
        self.staged.mkdir()
        for f in (KIT / "lowbatt-phone.sh", KIT / "river-lowbatt.conf", *UNITS.iterdir()):
            (self.staged / f.name).write_text(adapt(f.name, f.read_text(), r))
        (self.staged / "river-lowbatt").write_text(adapt("river-lowbatt", (REPO / "scripts/river-lowbatt.sh").read_text(), r))
        subprocess.run("sha256sum -- * > SUMS", shell=True, cwd=self.staged, check=True)

    def set(self, **values):
        assert set(values) <= set(world.START), values
        w = {**self.w, **values}
        (self.root / "world.json").write_text(json.dumps(w))
        world.ROOT = self.root
        world.show(w)

    @property
    def w(self):
        return json.loads((self.root / "world.json").read_text())

    def sh(self, *args):
        p = subprocess.run(["busybox", "ash", str(self.staged / "lowbatt-phone.sh"), *args], env=self.env, capture_output=True, text=True, timeout=100)
        assert "Traceback" not in p.stderr and "not found" not in p.stderr, p.stderr
        self.out = p.stdout + p.stderr
        return p.returncode

    def tool(self, *args):
        return subprocess.run([str(self.bin / args[0]), *args[1:]], env=self.env, capture_output=True, text=True, timeout=100).stdout

    def text(self, path):
        try:
            return (self.root / path).read_text()
        except FileNotFoundError:
            return ""

    def tree(self):
        """What the kit may write to, without logs."""
        return sorted(str(f.relative_to(self.root)) for d in ("etc", "usr", "run", "var") for f in (self.root / d).rglob("*")
                      if f.name not in ("river-lowbatt-job.log", "river-lowbatt-trial.log"))
