#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""A made-up phone for test_phone.py and test_pc.py: sim.py ROOT COMMAND [ARGUMENTS]

Holds simulated time, the battery, the cable and a stand-in for the charger driver (its documented
behaviour: check at a confirmation and every 5 s, 20 s dead-man, pause on cable loss, latch, the
chip's timer on before charge enable and off after it). The
real driver check is tested in test_limits.py. Writes the files the phone script reads.
$SIM holds faults, for example "pull=12 back=20 stuck". dip=A:B lowers the charge current and the
battery voltage from A to B s after the start; tight makes a loop turn a little under its sleep; pullconfirm=N pulls the cable during confirmation N, for 12 s.
"""
import json
import os
from pathlib import Path
import signal
import sys
import time

ROOT = Path(sys.argv[1])
FAULTS = dict((x.split("=", 1) + [""])[:2] for x in os.environ.get("SIM", "").split())
PSY, DBG = "sys/class/power_supply", "sys/kernel/debug/regmap/0-02/registers"
REGS = {0x1004: 2, 0x1005: 0x80, 0x1006: 0x47, 0x1007: 8, 0x1051: 0x2d, 0x1060: 3, 0x1061: 0x14, 0x1067: 0xfd, 0x1068: 0x65,
        0x1069: 1, 0x106a: 0x46, 0x106b: 0xb, 0x1070: 0x3c, 0x1072: 1, 0x107e: 0x54, 0x107f: 0x4a, 0x1092: 10, 0x1093: 10,
        0x1094: 0x1b, 0x1095: 255, 0x1106: 10, 0x1107: 10, 0x1108: 10, 0x110b: 0x95, 0x1310: 0x10, 0x1362: 0xc, 0x1365: 0x35,
        0x1366: 3, 0x1370: 10, 0x1380: 0xc8, 0x1653: 0x8f}
TRACE = "              sh-51    [005] d..1.  {t:.6f}: {what}\n"


def put(name, text):
    (ROOT / name).parent.mkdir(parents=True, exist_ok=True)
    (ROOT / name).write_text(f"{text}\n")


class Phone:
    def __init__(self):
        self.file = ROOT / "sim.json"
        self.s = json.loads(self.file.read_text()) if self.file.exists() else {
            "now": float(FAULTS.get("up", 100)), "v0": 3889000, "t0": int(FAULTS.get("t0", 275)), "regs": {f"{k:04x}": v for k, v in REGS.items()}, "loaded": False, "on": None,
            "confirmed": 0, "next": None, "latched": 0, "vlim": 0, "tlim": 0, "hw": False, "since_off": 99, "start": None, "cable": True}

    def log(self, text):
        with open(ROOT / "dev/kmsg", "a") as f:
            f.write(f"[{self.s['now']:12.6f}] qcom-smbx-charger 200f000.spmi:pmic@2:charger@1000: {text}\n")

    def trace(self, what):
        path = ROOT / "sys/kernel/tracing/instances/river-charge-stops"
        if path.is_dir() and (path / "tracing_on").read_text().strip() == "1":
            with open(path / "trace", "a") as f:
                f.write(TRACE.format(t=self.s["now"], what=what))

    def write(self, reg, value):
        if self.s["regs"].get(reg, 0) != value:
            self.s["regs"][reg] = value
            self.trace(f"regmap_reg_write: 0-02 reg={reg} val={value:x}")

    def usb(self):
        if self.s.get("pulled"):                # by hand, in test_pc.py
            return False
        if (at := self.s.get("pullat")) is not None:
            return not at <= self.s["now"] < at + 12
        began = self.s["start"]
        if began is None or "pull" not in FAULTS:
            return True
        t = self.s["now"] - began
        return not float(FAULTS["pull"]) <= t < float(FAULTS.get("back", 1e9))

    def measure(self):
        flowing = self.s["on"] is not None and self.s["now"] - self.s["on"] > 0.9
        if self.s["on"] is None and self.s["since_off"] < 1:
            flowing = True                      # the first gauge sample after a stop is old
        flat = "flat" in FAULTS
        v = self.s["v0"] + (0 if flat or not flowing else 84000)
        i = 290000 if flowing and self.usb() and "nocurrent" not in FAULTS else 0 if self.usb() else -240000
        if "dip" in FAULTS and flowing and self.s["on"] is not None:
            first, last = map(float, FAULTS["dip"].split(":"))
            if first <= self.s["now"] - self.s["on"] <= last:
                v, i = v - 50000, i - 147000        # more than the largest dip of 2026-12-23 (39 mV, 147 mA)
        return v, i, self.s["t0"]

    def switch(self, on):
        if not on and "stuck" in FAULTS:
            return False
        if on and self.s["hw"]:
            self.write("1651", 0x42)
        self.write("1042", int(on))
        if not on and self.s["hw"] and "timerleft" not in FAULTS:
            self.write("1651", 0)
        if self.s["on"] is not None and not on:
            self.s["since_off"] = 0
        self.s["on"] = self.s["now"] if on else None
        return True

    def check(self, charging):
        v, _, t = self.measure()
        vlim = min(4250000, self.s["vlim"] or 4250000) if charging and "deaf" not in FAULTS else 4250000
        tlim = min(450, self.s["tlim"] or 450) if charging and "deaf" not in FAULTS else 450
        if not self.usb() and "blind" not in FAULTS:
            return "usb"
        if v > vlim:
            self.log(f"safety check: battery at {v} uV, allowed 3000000 to {vlim} uV")
            return "bad"
        if t > tlim:
            self.log(f"safety check: battery temperature {t}, allowed 100 to {tlim} (0.1 degC)")
            return "bad"
        return ""

    def latch(self, why):
        self.s["latched"] = 1
        self.switch(False)
        self.log(f"stop ({why}): charging disabled until the module is reloaded")

    def pause(self, why):
        if self.switch(False):
            self.log(f"charging disabled: {why}")

    def guard(self):
        result = self.check(self.s["on"] is not None)
        if self.s["on"] is not None and result:
            self.pause("no USB input") if result == "usb" else self.latch("safety check failed")
        return result

    def advance(self, seconds):
        end = self.s["now"] + seconds
        while self.s["now"] < end:
            step = min(0.1, end - self.s["now"])
            self.s["now"] += step
            self.s["since_off"] += step
            if self.usb() != self.s["cable"]:    # the Type-C port driver starts to look for a partner
                self.s["cable"] = self.usb()
                for reg, value in (("1552", 0), ("1544", 1), ("1544", 0x10)):
                    self.trace(f"regmap_reg_write: 0-02 reg={reg} val={value:x}")
            if self.s["loaded"] and self.s["on"] is not None and "hung" not in FAULTS:
                if self.s["now"] - self.s["confirmed"] >= 20:
                    self.latch("no confirmation from userspace")
                elif self.s["now"] >= self.s["next"]:
                    self.s["next"] = self.s["now"] + 5
                    self.guard()
        if "again" in FAULTS and self.s["start"] and self.s["on"] is None and self.s["now"] - self.s["start"] > 25:
            self.switch(True)

    def save(self):
        s = self.s
        v, i, t = self.measure()
        regs = dict(s["regs"])
        regs["1006"] = 0x47 if s.get("idle_state") else 0x43 if s["on"] is not None or "chargeson" in FAULTS and s["start"] else 0x47
        if not self.usb():
            regs.update({"1107": 0, "110b": 0, "1310": 0})
        if "lostreg" in FAULTS and s["loaded"] and s["start"] and s["now"] - s["start"] > 3:
            regs["1107"] = 0x100
        put("proc/uptime", f"{s['now']:.2f} 500.00")
        put(f"{PSY}/qcom-qg/voltage_now", v)
        put(f"{PSY}/qcom-qg/current_now", i)
        put(f"{PSY}/qcom-qg/temp", "" if "lostgauge" in FAULTS and s["start"] and s["now"] - s["start"] > 3 else t)
        put(f"{PSY}/qcom-qg/health", "Good")
        put(f"{PSY}/qcom-qg/capacity", 67)
        block = "".join(f"{a:04x}: {regs.get(f'{a:04x}', 0):02x}\n" if regs.get(f"{a:04x}", 0) < 256 else f"{a:04x}: XX\n" for a in range(0x1000, 0x1700))
        (ROOT / DBG).parent.mkdir(parents=True, exist_ok=True)
        with open(ROOT / DBG, "wb") as f:
            f.seek(0x1000 * 9)                  # sparse below the charger
            f.write(block.encode())
        if s["loaded"] == "armed":
            put(f"{PSY}/pmi632-charger/device/river_confirm",
                f"charging={int(s['on'] is not None)} latched={s['latched']} disable_failed={int('stuck' in FAULTS and s['on'] is not None)} confirm_age_ms=-1 timeout_ms=20000\n"
                f"hw_deadman=1 wdog_armed={int(s['regs'].get('1651', 0) == 0x42)}")
        self.file.write_text(json.dumps(s))


def main():
    command, args = sys.argv[2], sys.argv[3:]
    p = Phone()
    s = p.s
    rc = 0
    if command != "ctl":        # the driver never sees more than the register file shows; pullconfirm is the race
        s["pulled"] = (ROOT / "cable-out").exists()
    if command == "init":
        for name in ("tmp", "run", "dev", "sys/module", "sys/kernel/tracing/instances"):
            (ROOT / name).mkdir(parents=True, exist_ok=True)
        (ROOT / "dev/kmsg").touch()
        put("proc/sys/kernel/random/boot_id", "boot-1")
        put("proc/sys/kernel/panic_on_oops", 1)
        s["v0"] = int(FAULTS.get("v0", s["v0"]))
    elif command == "sleep":
        p.advance(float(args[0]) * (0.99 if "tight" in FAULTS else 1.12))     # the work around a sleep takes time too
        if s["start"] and s["now"] - s["start"] > 3:
            if "freeze" in FAULTS and not (ROOT / "frozen").exists():
                (ROOT / "frozen").touch()
                time.sleep(7)
            if "reset" in FAULTS:               # the kernel is gone, and with it the script
                p.s.update(loaded=False, on=None, start=None)
                p.s["regs"]["1042"] = int("lefton" in FAULTS)
                p.save()
                (ROOT / "dead").touch()
                os.kill(os.getppid(), signal.SIGKILL)
                return
    elif command == "insmod":
        given = dict(x.split("=") for x in args[1:])
        s["start"] = None
        s.update(loaded="armed" if given.get("river_arm") == "1" else "idle", latched=0,
                 vlim=int(given.get("river_test_vbat_max_uv", 0)), tlim=int(given.get("river_test_temp_max_decic", 0)),
                 hw=given.get("river_hw_deadman") == "1")
        for name, value in (("river_arm", "Y" if s["loaded"] == "armed" else "N"), ("river_confirm_s", 20), ("river_hw_deadman", "Y" if s["hw"] else "N"),
                            ("river_test_vbat_max_uv", s["vlim"]), ("river_test_temp_max_decic", s["tlim"])):
            put(f"sys/module/qcom_smbx/parameters/{name}", value)
        if s["loaded"] == "armed":
            p.log(f"test limits while charging (0 = off): battery {s['vlim']} uV, temperature {s['tlim']} (0.1 degC)")
            s["saved"] = dict(s["regs"])
            p.write("1366", 2)
            p.write("1380", 0x9c)
            p.write("1061", 0x14 if "oneamp" in FAULTS else 0x06)
            if "badwrite" in FAULTS:
                p.write("1094", 0x20)
        else:
            p.log("LOCAL TEST ONLY: not armed (river_arm=1 not given); charger not touched")
    elif command == "rmmod":
        if "keepmod" in FAULTS:
            sys.exit(1)
        if s["loaded"] == "armed":
            p.latch("driver unbind")
            for reg in ("1366", "1380", "1061"):
                if "norestore" not in FAULTS:
                    p.write(reg, s["saved"][reg])
        s["loaded"] = False
        import shutil
        shutil.rmtree(ROOT / "sys/module/qcom_smbx")
        shutil.rmtree(ROOT / PSY / "pmi632-charger", ignore_errors=True)
    elif command == "ctl":
        value = args[0]
        s["asked"] = s.get("asked", 0) + (value == "1")
        if value == "1" and str(s["asked"]) == FAULTS.get("pullconfirm"):
            s["pullat"] = s["now"]
        p.advance(0.02)
        if s["latched"] or "deny" in FAULTS:
            rc = 1
        elif value == "0":
            p.pause("river_confirm 0")
        elif p.guard():
            rc = 1
        else:
            s["confirmed"] = s["now"]
            if s["on"] is not None and s["hw"]:
                p.trace("regmap_reg_write: 0-02 reg=1643 val=1")
            if s["on"] is None:
                p.switch(True)
                s["next"] = s["now"] + 5
                s["start"] = s["start"] or s["now"]
                p.log("charging enabled; next confirmation due within 20 s")
    elif command == "trace":                    # a new trace instance
        path = ROOT / "sys/kernel/tracing/instances/river-charge-stops"
        for event in ("regmap_reg_write", "regmap_bulk_write"):
            (path / "events/regmap" / event).mkdir(parents=True)
        (path / "per_cpu/cpu0").mkdir(parents=True)
        lost = 3 if "lost" in FAULTS else 0
        (path / "per_cpu/cpu0/stats").write_text(f"entries: 9\noverrun: {lost}\ncommit overrun: 0\ndropped events: 0\n")
        (path / "trace").write_text("# tracer: nop\n")
        (path / "trace_marker").symlink_to("trace")
    p.save()
    sys.exit(rc)


if __name__ == "__main__":
    main()
