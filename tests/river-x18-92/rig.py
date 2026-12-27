# SPDX-License-Identifier: MIT
"""A made-up root folder for the phone's programs of build/riverX18-92: files, stand-ins for insmod and rmmod, and a
charger that answers. No phone, no network, no real module: every path is below a temporary folder."""
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tempfile
import threading
import time

REPO = Path(__file__).resolve().parents[2]
KIT = REPO / "build/riverX18-92"
PHONE = Path(os.environ.get("X15C_PHONE", KIT / "phone"))      # another folder: a deliberately broken copy (test_broken.py)
FIXES = Path(os.environ.get("X15C_CHARGE", KIT / "charge"))
REL = "7.1.3-riverX18"
X15 = "7.1.3-riverX15-gdfd7223a42f1"
X12 = "7.1.3-riverX12-g91c551eeacd7"
OK = "charging=0 latched=0 disable_failed=0 confirm_age_ms=-1 timeout_ms=20000\nhw_deadman=1 wdog_armed=0\n"


def script(path, text):
    path.write_text(text)
    path.chmod(path.stat().st_mode | stat.S_IXUSR)


class Chip(threading.Thread):
    """qcom_smbx, the switch-off module and the PMI632, as far as files show them."""
    FOUND = {0x1042: 0, 0x1061: 0x14, 0x1070: 0x3C, 0x1340: 0, 0x1342: 0, 0x1362: 0x38, 0x1365: 0, 0x1366: 2, 0x1370: 0x0A,
             0x1380: 0xC4, 0x1651: 0, 0x1653: 0x8F, 0x1006: 0x47, 0x1307: 0x11, 0x1308: 1, 0x1310: 0x10}
    DEADLINE = 4

    def __init__(self, root):
        super().__init__(daemon=True)
        self.root = root
        self.regs = dict(self.FOUND)
        self.kept = None
        self.latched = self.failed = self.charging = 0
        self.stuck = set()          # what does not end a charge: "zero", "stop", "rmmod", "module"
        self.refuse = False         # the driver leaves at its probe
        self.state = None           # another first state line
        self.fv = None              # a voltage setting that the driver was not asked for
        self.state_on = 0x43        # the chip while it charges; 0x44: its voltage limit is at work
        self.spoil = {}             # registers that the driver leaves changed
        self.uv, self.ua, self.temp = 3_950_000, 290_000, 270
        self.loads, self.events, self.last = 0, [], 0
        self.ending = False
        s = root / "sys"
        self.map, self.sup = s / "kernel/debug/regmap/0-02/registers", s / "class/power_supply/pmi632-charger"
        self.ctl, self.gauge = self.sup / "device/river_confirm", s / "class/power_supply/qcom-qg"
        usb = s / "devices/usb"
        for d in (self.map.parent, self.gauge, s / "module", usb / "gadget.0", usb / "udc/x", s / "class/udc", s / "class/thermal",
                  root / "proc/sys/kernel", root / "ask", root / "run", root / "var/lib", s / "power/suspend_stats"):
            d.mkdir(parents=True, exist_ok=True)
        (usb / "udc/x/device").symlink_to(usb)
        (s / "class/udc/x").symlink_to(usb / "udc/x")
        (usb / "udc/x/state").write_text("configured\n")
        (usb / "gadget.0/suspended").write_text("0\n")
        for i, kind in enumerate(("msm-thermal", "chg-thermal", "pa-thermal", "xo-thermal", "quiet-thermal")):
            z = s / f"class/thermal/thermal_zone{i}"
            z.mkdir()
            (z / "type").write_text(kind + "\n")
            (z / "temp").write_text("30000\n")
        (root / "proc/sys/kernel/osrelease").write_text(REL + "\n")
        (root / "proc/sys/kernel/panic_on_oops").write_text("1\n")
        for i, name in enumerate(("200f000.spmi:pmic@0:adc@3100", "200f000.spmi:pmic@2:adc@3100")):
            d = s / f"bus/iio/devices/iio:device{i}"
            d.mkdir(parents=True)
            (d / "name").write_text(name + "\n")
        (root / "proc/uptime").symlink_to("/proc/uptime")
        self.show()

    def zone(self, kind, value):
        for z in (self.root / "sys/class/thermal").iterdir():
            if (z / "type").read_text().strip() == kind:
                self.write(z / "temp", f"{value}\n")

    def write(self, path, text):
        new = path.with_name(path.name + ".rig")
        new.write_text(text)
        os.replace(new, path)

    def off(self, how):
        if self.regs[0x1042] and how not in self.stuck:
            self.regs[0x1042] = 0
            self.events.append(f"off by {how}")
        if not self.regs[0x1042]:
            self.charging = 0

    def show(self):
        on = self.regs[0x1042] & 1
        self.regs[0x1006] = self.state_on if on else 0x47
        text = b"".join(b"%04x: %02x\n" % (a, self.regs.get(a, 0)) for a in range(0x1042 - 0x42, 0x1700))
        if self.map.is_file():
            old = self.map.read_bytes()[9 * 0x1000:]
        else:
            self.map.write_bytes(b"\0" * (9 * 0x1000))
            old = b""
        if old != text:
            with open(self.map, "r+b") as f:
                for a in range(0x1000, 0x1700):
                    at = 9 * (a - 0x1000)
                    if old[at:at + 9] != text[at:at + 9]:
                        f.seek(9 * a)
                        f.write(text[at:at + 9])
        noise = int(time.monotonic() * 40) % 9 * 100
        for name, value in (("voltage_now", self.uv + (75_000 if on else 0) + noise), ("current_now", self.ua + noise if on else 0), ("temp", self.temp)):
            self.write(self.gauge / name, f"{value}\n")

    def line(self):
        return self.state or (f"charging={self.charging} latched={self.latched} disable_failed={self.failed} confirm_age_ms=0 "
                              f"timeout_ms=20000\nhw_deadman=1 wdog_armed={self.charging}\n")

    def asked(self, word):
        """What a write to river_confirm does: "" or an error number."""
        if self.latched:
            return "1"
        if word == "0":
            if self.charging:
                self.write(self.sup / "device/river_last_pause", "river_confirm 0\n")
            self.off("zero")
            return ""
        if word == "go on" and not self.charging:
            return ""
        self.last = time.monotonic()
        if not self.charging:
            self.regs[0x1042], self.charging = 1, 1
            self.events.append("on")
        return ""

    def run(self):
        mod, off_mod = self.root / "sys/module/qcom_smbx", self.root / "sys/module/river_pmi632_off"
        shown = None
        while not self.ending:
            if mod.exists() and self.kept is None and not self.refuse:
                self.kept = dict(self.regs)
                self.loads += 1
                self.events.append("load")
                self.latched = self.failed = 0
                self.regs.update({0x1070: self.fv or int((self.root / "float").read_text()) if (self.root / "float").exists() else 0x3C, 0x1061: 6, 0x1362: 0x10, 0x1366: 3})
                (self.sup / "device").mkdir(parents=True, exist_ok=True)
                self.write(self.sup / "device/river_last_pause", "none\n")
                self.show()
                shown = self.line()
                self.write(self.ctl, shown)
            elif not mod.exists() and self.kept is not None:
                self.events.append("unload")
                self.off("rmmod")
                on = self.regs[0x1042]
                self.regs = {**self.kept, **self.spoil, 0x1042: on}
                self.kept = None
                shutil.rmtree(self.sup)
            if off_mod.exists():
                self.off("module")
            for ask in sorted((self.root / "ask").glob("*.ask")):
                answer = self.asked(ask.read_text())
                if self.kept is not None:
                    shown = self.line()
                    self.write(self.ctl, shown)
                self.show()
                ask.rename(ask.with_suffix(".busy"))
                self.write(ask.with_suffix(".done"), answer)
            if self.kept is not None and self.ctl.exists():
                if self.ctl.read_text() == "0\n":           # a shell wrote
                    self.asked("0")
                    shown = None
                if self.charging and time.monotonic() - self.last > self.DEADLINE:
                    self.off("stop")
                    self.latched = 1
                    self.events.append("latched")
                if self.line() != shown:
                    shown = self.line()
                    self.write(self.ctl, shown)
            self.show()
            time.sleep(0.01)

    def end(self):
        self.ending = True
        self.join()


ASK = '''
def _ask(word, root=os.environ["RIVER_ROOT"]):       # the made-up driver answers like a sysfs write
    import errno, uuid
    if not os.path.exists(root + "/sys/class/power_supply/pmi632-charger/device/river_confirm"):
        raise FileNotFoundError(errno.ENOENT, "no driver")
    name = f"{root}/ask/{uuid.uuid4().hex}"
    with open(name + ".tmp", "w") as f:
        f.write(word)
    os.rename(name + ".tmp", name + ".ask")
    for _ in range(300):
        if os.path.exists(name + ".done"):
            answer = open(name + ".done").read()
            if answer:
                raise OSError(int(answer), "refused")
            return
        time.sleep(0.01)
    raise OSError(errno.EIO, "no answer")
'''


class Rig:
    def __init__(self, test):
        self.root = Path(tempfile.mkdtemp(prefix="x15c-"))
        test.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.bin = self.root / "standins"
        self.bin.mkdir()
        mod = self.root / "sys/module"
        script(self.bin / "insmod", f'#!/bin/sh\necho "insmod $*" >> "{self.root}/calls"\n[ ! -e "{self.root}/insmod-fails" ] || exit 1\n'
               f'read -r k < "{self.root}/proc/sys/kernel/osrelease"\n'        # like vermagic: each module fits one kernel
               f'case $1:$k in *off.ko:*riverX18|*off-x15.ko:*riverX15*|*off-x12.ko:*riverX12*|*riverX18/*smbx.ko:*riverX18|*smbx-float.ko:*riverX18|*riverX15*/*smbx.ko:*riverX15*) ;; *) echo "FORBIDDEN $*" >> "{self.root}/calls"; exit 1 ;; esac\n'
               f'case $1 in *qcom_smbx.ko|*smbx-float.ko) case $* in *river_float_mv=4330*) echo 73 ;; *) echo 60 ;; esac > "{self.root}/float"; mkdir "{mod}/qcom_smbx" ;; *off.ko|*off-x15.ko|*off-x12.ko) mkdir "{mod}/river_pmi632_off"; sleep 0.1 ;; esac\n')
        script(self.bin / "rmmod", f'#!/bin/sh\necho "rmmod $*" >> "{self.root}/calls"\n[ ! -e "{self.root}/rmmod-fails" ] || exit 1\n'
               f'rmdir "{mod}/$1" && sleep 0.1\n')
        script(self.bin / "dmesg", '#!/bin/sh\necho "qcom-smbx-charger charger@1000: made up reason"\n')
        script(self.bin / "sync", "#!/bin/sh\nexit 0\n")
        for name in ("modprobe", "reboot", "ssh", "rtcwake", "systemd-inhibit", "systemd-run"):
            script(self.bin / name, f'#!/bin/sh\necho "FORBIDDEN {name} $*" >> "{self.root}/calls"\nexit 99\n')
        ko, ko15 = (self.root / f"usr/lib/modules/{x}/kernel/drivers/power/supply/qcom_smbx.ko" for x in (REL, X15))
        for f, text in ((ko, "driver\n"), (ko15, "driver of riverX15\n")):
            f.parent.mkdir(parents=True)
            f.write_text(text)
        self.env = {"PATH": f"{self.bin}:/usr/bin:/bin", "RIVER_ROOT": str(self.root), "TICK": "0.05", "LC_ALL": "C"}
        self.staged = self.root / "tmp/river-charging"
        self.staged.mkdir(parents=True)
        for f in PHONE.iterdir():
            shutil.copy(f, self.staged)
        for f in ("river-charge.service", "river-charge-sleep.service"):
            shutil.copy(FIXES / f, self.staged)
        shutil.copy(FIXES / "river-charge-off.sh", self.staged / "river-charge-off")
        (self.staged / "river_pmi632_off.ko").write_text("off\n")
        (self.staged / "qcom_smbx-float.ko").write_text("driver with a voltage\n")
        (self.staged / "river_pmi632_off-x15.ko").write_text("off for riverX15\n")
        (self.staged / "river_pmi632_off-x12.ko").write_text("off for riverX12\n")
        self.edit("river-charge-driver", [(r"^KO_SUM=\w+$", "KO_SUM=" + self.sum(ko)), (r"^OFF_SUM=\w+$", "OFF_SUM=" + self.sum(self.staged / "river_pmi632_off.ko")),
                                          (r"^KO_X15_SUM=\w+$", "KO_X15_SUM=" + self.sum(ko15)), (r"^OFF_X15_SUM=\w+$", "OFF_X15_SUM=" + self.sum(self.staged / "river_pmi632_off-x15.ko")),
                                          (r"^FLOAT_SUM=\w+$", "FLOAT_SUM=" + self.sum(self.staged / "qcom_smbx-float.ko")), (r"^OFF_X12_SUM=\w+$", "OFF_X12_SUM=" + self.sum(self.staged / "river_pmi632_off-x12.ko"))])
        # The real controller, 50 times as fast, with the made-up driver behind confirm()
        (self.staged / "river-charge").write_text(f'''#!/usr/bin/env python3
import importlib.util, os, sys, time
{ASK}
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("rc", {str(FIXES / "river-charge.py")!r})
rc = importlib.util.module_from_spec(spec); spec.loader.exec_module(rc)
rc.ROUND_S, rc.GAP_S, rc.BOOT_S, rc.PLUG_S, rc.SETTLE_S, rc.LEARN_S, rc.SLEEP_ORDER_S, rc.RETRY_S = 0.1, 2, 0, 0.1, 0.6, 0.5, 8, 2
# The controller reads "charging=1" and confirms: microseconds on the phone, up to 20 ms here. A 0 of the guard in between must not become a new charge
def driver(self, real=rc.Phone.driver):
    d = real(self)
    self.goes_on = bool(d) and d["charging"] == 1
    return d
rc.Phone.driver = driver
rc.Phone.confirm = lambda self, text: _ask("go on" if text == "1" and self.goes_on else text)
rc.Phone.block_sleep = lambda self: True
rc.Phone.asleep = lambda self: float(open({str(self.root / "slept")!r}).read())
sys.exit(rc.main(sys.argv[1:]))
''')
        (self.root / "slept").write_text("0")
        self.edit("river-charge-guard", [(r"^EVERY_S = 5$", "EVERY_S = 0.1"), (r"^ALONE_S = 30 ", "ALONE_S = 2 "), (r"^import time$", "import time\n" + ASK),
                                         (r"(?s)^def zero\(\):.*?\n\n\n", 'def zero():\n    try:\n        _ask("0")\n    except OSError:\n        pass\n\n\n')])
        # The trial's waits for systemd and the shell: those are not 50 times as fast here, least of all beside other tests
        self.edit("trial.sh", [(r"until_so 5 off", "until_so 100 off"), (r"until_so 8 off", "until_so 100 off"), (r"until_so 20 eval", "until_so 100 eval")])
        self.sums()
        self.chip = Chip(self.root)
        self.chip.start()
        test.addCleanup(self.chip.end)

    @staticmethod
    def sum(path):
        return subprocess.run(["sha256sum", path], capture_output=True, text=True, check=True).stdout.split()[0]

    def edit(self, name, changes):
        text = (self.staged / name).read_text()
        for old, new in changes:
            text, n = re.subn("(?m)" + old if not old.startswith("(?s)") else "(?ms)" + old[4:], lambda _: new, text)
            assert n == 1, (name, old, n)
        (self.staged / name).write_text(text)

    def busybox(self):
        """The shell scripts as BusyBox ash runs them; it would take its own insmod before PATH, so those get their full path."""
        for name in ("river-charge-driver", "river-charge-off", "river-charging"):
            text = (self.staged / name).read_text().replace("#!/bin/sh", "#!/usr/bin/busybox ash", 1)
            (self.staged / name).write_text(self.full_paths(text))
        self.sums()

    def full_paths(self, text):
        for name in ("insmod", "rmmod", "dmesg", "sync"):
            text = re.sub(rf"(?m)(^|[;|&({{\t]\s*|\d |\$\(){name}( |$|;)", rf"\g<1>{self.bin}/{name}\2", text)
        assert not re.search(r"(?m)^[^#\n]*\d (insmod|rmmod) ", text)
        return text

    def kernel(self, name):
        (self.root / "proc/sys/kernel/osrelease").write_text(name + "\n")

    def sums(self):
        names = sorted(f.name for f in self.staged.iterdir() if f.name != "SUMS")
        out = subprocess.run(["sha256sum", *names], cwd=self.staged, capture_output=True, text=True, check=True).stdout
        (self.staged / "SUMS").write_text(out)

    def calls(self):
        try:
            return (self.root / "calls").read_text().splitlines()
        except FileNotFoundError:
            return []

    def own(self, name):
        return self.root / "var/lib/river-charging" / name

    def ctrl(self, name):
        return self.root / "var/lib/river-charge" / name

    def wait(self, what, seconds=15):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if what():
                return True
            time.sleep(0.02)
        return False
