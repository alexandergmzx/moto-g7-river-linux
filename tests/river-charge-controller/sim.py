# SPDX-License-Identifier: MIT
"""A made-up river: battery, charger chip, qcom_smbx driver and the files they show. No phone.

The rules in Sim.confirm() and Sim.tick() are checked in every test: no confirmation without a
cable and a PC, never two starts without a rest, never above the float voltage.
"""
import errno
import importlib.util
import os
from pathlib import Path

FIXES = Path(os.environ.get("RIVER_CHARGE") or Path(__file__).resolve().parents[2] / "devices/river/fixes/charge")      # another folder: a version not installed yet
SCRIPT = FIXES / "river-charge.py"
spec = importlib.util.spec_from_file_location("river_charge", SCRIPT)
rc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rc)

# 25 C table of the ATL cell (sdm632-motorola-river.dts), percent: uV
OCV = {0: 3000000, 5: 3643200, 10: 3688200, 20: 3740000, 30: 3775300, 40: 3805900, 50: 3851400,
       60: 3941000, 70: 4030400, 74: 4070100, 76: 4090600, 78: 4111800, 80: 4133500, 82: 4155700,
       84: 4178300, 86: 4201200, 90: 4247800, 100: 4380000}


def ocv(percent):
    points = sorted(OCV.items())
    for (a, va), (b, vb) in zip(points, points[1:]):
        if percent <= b:
            return va + (vb - va) * (percent - a) / (b - a)
    return points[-1][1]


class Sim(rc.Phone):
    MAH = 3000

    def __init__(self, root, percent=50, up=100):
        super().__init__(str(root))
        self.t = float(up)
        self.percent, self.temp, self.load_ua = percent, 270, 0
        self.ohm, self.slow_ohm, self.slow_uv = 0.27, 0.06, 0.0     # slow: relaxes in minutes
        self.cable = True
        self.host = "awake"             # "asleep": the PC suspends the bus; None: nothing set the phone up
        self.gadget = True              # a gadget driver is bound
        self.detected = (0x11, 0x01)    # 0x1307, 0x1308 (01: a PC port; 02 and 10 were seen on one as well)
        self.dip = None                 # battery current of a dip, uA; sampled once, as on river
        self.dip_uv = True              # the voltage follows the dip (it did not always)
        self.slept = 0.0
        self.loaded = True
        self.enable = self.latched = self.disable_failed = self.drv_charging = 0
        self.last_pause = "none"
        self.last_confirm = None
        self.chip = None                # forced charger state
        self.stuck_on = False           # charge enable does not go off
        self.confirm_error = None       # errno for the next writes of 1
        self.broken = set()             # files that cannot be read: "voltage_now", "reg:1310", ...
        self.frozen = None
        self.dead_blocker = False
        self.blocked = False
        self.hooks = []                 # (time, function)
        self.starts, self.confirms, self.max_uv, self.trace = [], 0, 0, []
        self.old_driver = False
        # as drivers/usb/gadget/udc/core.c lays it out
        self.usb = self.sys / "devices/platform/soc@0/7000000.usb"
        self.udc = self.usb / "udc/7000000.usb"
        for d in (self.gauge, self.control.parent, self.udc, self.usb / "gadget.0", self.sys / "class/udc",
                  self.sys / "kernel/debug/regmap/0-02", self.run, self.keep):
            d.mkdir(parents=True, exist_ok=True)
        for link, to in ((self.udc / "device", self.usb), (self.sys / "class/udc/7000000.usb", self.udc)):
            if not link.is_symlink():
                link.symlink_to(to)
        self.show()

    # the driver, as far as the controller sees it
    def pause(self, why, latch=False):
        if self.drv_charging:
            self.last_pause = why
        self.drv_charging = 0
        if self.stuck_on and self.enable:
            self.disable_failed = self.latched = 1
        else:
            self.enable = 0
        if latch:
            self.latched = 1

    def confirm(self, text):
        assert text in ("0", "1")
        if not self.loaded:
            raise OSError(errno.ENOENT, "no driver")
        try:
            if self.latched:
                raise OSError(errno.EPERM, "stopped for good")
            if text == "0":
                self.pause("river_confirm 0")
                return
            if self.confirm_error:
                self.pause("error", latch=self.confirm_error not in (errno.ENOLINK, errno.ECANCELED))
                raise OSError(self.confirm_error, "refused")
            if not self.cable:
                self.pause("no USB input")
                raise OSError(errno.ENOLINK, "no input")
            # rules for the controller
            assert not (self.keep / "stopped").exists() and not (self.keep / "fault").exists()
            assert (self.keep / "session").exists() and self.blocked
            self.confirms += 1
            self.last_confirm = self.t
            if not self.drv_charging:
                assert ocv(self.percent) < 4100000, "start inside the chip's inhibit range"
                self.starts.append((self.t, round(self.percent, 1)))
                self.drv_charging = self.enable = 1
        finally:
            self.show()

    def flows(self):
        return self.enable and self.cable and self.chip in (None, 3, 4)

    def ua(self):
        if not self.cable:
            return -250000 - self.load_ua
        if not self.flows():
            return -max(self.load_ua - 450000, 0)
        if self.dip is not None:
            return self.dip
        top = (4200000 - ocv(self.percent) - self.slow_uv) / self.ohm      # the chip holds 4.20 V
        return int(min(292000, top, 750000 - self.load_ua))

    def show(self):
        ua = self.ua()
        felt = ua
        if self.dip is not None and not self.dip_uv:
            dip, self.dip = self.dip, None
            felt, self.dip = self.ua(), dip
        uv = int(ocv(self.percent) + self.slow_uv + felt * self.ohm)
        self.max_uv = max(self.max_uv, uv)
        # as the real gauge: a little noise, so that two readings differ
        noise = int(self.t / 5) % 7 * 195 if ua else 0
        self.trace.append((self.t, uv, ua, self.enable))
        out = {self.gauge / "voltage_now": uv + noise, self.gauge / "current_now": ua + noise * 3,
               self.gauge / "temp": self.temp}
        if self.frozen:
            out = self.frozen
        elif self.frozen is not None:
            self.frozen = out
        for path, value in out.items():
            self.file(path, path.name, f"{value}\n")
        chip = self.chip if self.chip is not None else 3 if self.flows() else 7
        for a, v in ((0x1310, 0x10 if self.cable else 0), (0x1042, self.enable), (0x1006, 0x40 | chip),
                     (0x1070, 0x3C), (0x1307, self.detected[0]), (0x1308, self.detected[1])):
            with open(self.sys / "kernel/debug/regmap/0-02/registers", "a+b"):
                pass
            with open(self.sys / "kernel/debug/regmap/0-02/registers", "r+b") as f:
                f.seek(9 * a)
                f.write(b"XXXXXXXXX" if f"reg:{a:04x}" in self.broken else f"{a:04x}: {v:02x}\n".encode())
        # A sleeping PC leaves "state" at "configured" (dwc3 and composite.c never set "suspended")
        self.file(self.udc / "state", "state", "configured\n" if self.host else "not attached\n")
        path = self.usb / "gadget.0/suspended"
        if self.gadget:
            self.file(path, "suspended", f"{int(self.host == 'asleep')}\n")
        else:
            path.unlink(missing_ok=True)
        if self.loaded:
            self.file(self.control, "river_confirm",
                      f"charging={self.drv_charging} latched={self.latched} disable_failed={self.disable_failed} "
                      f"confirm_age_ms=0 timeout_ms=20000\nhw_deadman=1 wdog_armed={self.drv_charging}\n")
            if not self.old_driver:
                self.file(self.control.parent / "river_last_pause", "river_last_pause", self.last_pause + "\n")
        else:
            self.control.unlink(missing_ok=True)

    def file(self, path, name, text):
        if name not in self.broken:
            if path.is_dir():
                path.rmdir()
            path.write_text(text)
        elif name in ("state", "suspended"):    # there, but an error: a folder cannot be read as a file
            if not path.is_dir():
                path.unlink(missing_ok=True)
                path.mkdir()
        else:
            path.unlink(missing_ok=True)

    # time only passes here
    def now(self):
        return self.t

    def asleep(self):
        return self.slept

    def sleep(self, seconds):
        end = self.t + seconds
        while self.t < end - 1e-6:
            self.tick(min(1.0, end - self.t))
        self.show()

    def tick(self, dt):
        self.t += dt
        for hook in [h for h in self.hooks if h[0] <= self.t]:
            self.hooks.remove(hook)
            hook[1]()
        ua = self.ua()
        self.percent += ua * dt / 3600 / 1000 / self.MAH * 100
        self.slow_uv += (ua * self.slow_ohm - self.slow_uv) * dt / 60
        assert ocv(self.percent) + self.slow_uv + ua * self.ohm <= 4201000
        if self.drv_charging:
            if not self.cable:
                self.pause("no USB input")
            elif self.t - self.last_confirm > 20:
                self.pause("no confirmation", latch=True)

    def suspend(self, seconds):         # the driver's suspend hook
        self.pause("suspend", latch=bool(self.drv_charging))
        self.t += seconds
        self.slept += seconds

    def block_sleep(self):
        self.blocked = not self.dead_blocker
        return self.blocked

    def allow_sleep(self):
        self.blocked = False
