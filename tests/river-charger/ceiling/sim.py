#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""A made-up phone for test_phone.py and test_pc.py: sim.py ROOT SECONDS lets simulated time pass.

A small battery (its voltage rises quickly) behind 0.285 ohm, a chip that holds 4.20 V and stops at
102 mA, a stand-in for the driver (check every 5 s, 20 s dead-man, pause, latch) and for the fast log.
$SIM holds faults, for example "hot=100 stuck"; times are seconds since the first confirmation.
"""
import json
import os
from pathlib import Path
import sys

ROOT = Path(sys.argv[1])
SIM = dict((x.split("=", 1) + [""])[:2] for x in os.environ.get("SIM", "").split())
CTL = ROOT / "sys/class/power_supply/pmi632-charger/device/river_confirm"
REGS = {0x1004: 2, 0x1005: 0x80, 0x1006: 0x47, 0x1007: 8, 0x1051: 0x2d, 0x1060: 3, 0x1061: 0x14, 0x1070: 0x3c, 0x1072: 1, 0x1107: 10,
        0x1108: 10, 0x110b: 0x95, 0x1110: 0x80, 0x1310: 0x10, 0x1362: 0xc, 0x1366: 3, 0x1370: 10, 0x1380: 0xc8, 0x1653: 0x8f}
OHM, MAH_PER_V, FLOAT = 0.285, 300, 4.2


def put(name, text):
    path = ROOT / name
    path.parent.mkdir(parents=True, exist_ok=True)
    new = path.with_name(path.name + ".n")
    new.write_text(f"{text}\n")
    new.replace(path)


def log(s, text):
    with open(ROOT / "dev/kmsg", "a") as f:
        f.write(f"12,{int(s['now'] * 100)},{int(s['now'] * 1e6)},-;qcom-smbx-charger 200f000.spmi:pmic@2:charger@1000: {text}\n")


def since(s, key):
    return s["first"] is not None and key in SIM and s["now"] - s["first"] >= float(SIM[key])


def step(s, dt):
    s["now"] += dt
    s["i"], volts = 0.0, s["ocv"]
    cable = not since(s, "pull")
    if s["on"] and cable:
        state = s["state"]
        if state == 7:
            state = 0 if "inhibit" in SIM else 3
        amp = 0 if "nocurrent" in SIM else min(0.292, max(0, (FLOAT - s["ocv"]) / OHM))
        if state in (3, 4):
            s["i"] = amp
            state = 3 if amp > 0.28 else 4
            if amp < 0.1017 and "noterm" not in SIM and "nocurrent" not in SIM:
                state = 5
        elif state == 5 and "recharge" in SIM:       # terminated for a moment only
            state, s["ocv"] = 4, s["ocv"] - 0.02
        if since(s, "pause"):
            state = 6
        s["state"] = state
    elif not s["on"]:
        s["state"] = 7
        if s["off_at"] and "leak" in SIM and s["now"] - s["off_at"] > 30:
            s["i"] = 0.08
        if s["off_at"] and "creep" in SIM:
            s["ocv"] += 0.0001 * dt
    s["ocv"] += s["i"] * dt / 3.6 / MAH_PER_V
    volts = s["ocv"] + s["i"] * OHM + (0.04 if "high" in SIM and s["on"] else 0)
    if not cable:
        s["i"] = -0.25
    if since(s, "dip") and s["now"] - s["first"] < float(SIM["dip"]) + float(SIM.get("for", 5)):
        s["i"] -= 0.5
    if since(s, "over") and s["on"]:
        s["i"] = 0.5
    temp = 270 + (100 if since(s, "hot") else 0)
    # the driver
    if s["on"] and "deaf" not in SIM and s["now"] >= s["next"]:
        s["next"] = s["now"] + 5
        if not cable:
            off(s, "charging disabled: no USB input", False)
        elif s["now"] - s["confirmed"] >= 20:
            off(s, "stop (no confirmation from userspace): charging disabled until the module is reloaded")
        elif s["state"] in (0, 5, 6, 7):
            log(s, f"stopping session at charger state {s['state']}")
            off(s, "stop (safety check failed): charging disabled until the module is reloaded")
    regs = dict(REGS)
    regs[0x1006] = 0x40 | s["state"]
    regs[0x1042] = int(s["on"])
    if not cable:
        regs[0x1310] = regs[0x110b] = 0
    if since(s, "lost"):
        regs[0x1107] = None
    if s["seen"] != s["state"]:
        s["seen"] = s["state"]
        with open(ROOT / "tmp/x13-ceiling.states", "a") as f:
            f.write(f"{s['now']:.2f} {s['state']}\n")
    with open(ROOT / "tmp/x13-ceiling.csv", "a") as f:
        if f.tell() == 0:
            f.write("uptime\n")
        fields = ",".join(f"{regs.get(r, 0) or 0:02x}" for r in (0x1006, 0x1007, 0x100d, 0x1042, 0x1107, 0x1108, 0x110b, 0x1110, 0x1310))
        f.write(f"{s['now']:.2f},{volts * 1e6:.0f},{s['i'] * 1e6:.0f},{fields},{int(s['now'] * 10)},{int(s['now'] * 90)}\n")
    noise = int(s["now"]) % 7 * 200
    if since(s, "freeze") and s["show"]:
        s["show"] = (*s["show"][:3], {f"{k:04x}": v for k, v in regs.items()})
        return
    s["show"] = (int(volts * 1e6) + noise, int(s["i"] * 1e6) + (noise if s["i"] else 0), temp, {f"{k:04x}": v for k, v in regs.items()})


def off(s, why, latch=True):
    s["on"], s["off_at"], s["latched"] = False, s["now"], s["latched"] or latch
    log(s, why)


def main():
    file = ROOT / "sim.json"
    s = json.loads(file.read_text()) if file.exists() else {
        "now": float(SIM.get("up", 1000)), "ocv": float(SIM.get("v", 4.05)), "i": 0, "on": False, "state": 7, "first": None, "next": 0, "confirmed": 0, "off_at": None,
        "latched": False, "seen": None, "show": None}
    if CTL.exists() and not CTL.is_symlink() and (word := CTL.read_text().strip()):
        CTL.write_text("")
        if word == "0" and s["on"] and "stuck" not in SIM:
            off(s, "charging disabled: river_confirm 0", False)
        if word == "1" and not s["latched"]:
            s["confirmed"] = s["now"]
            if not s["on"]:
                s["on"], s["next"], s["first"] = True, s["now"] + 5, s["first"] or s["now"]
    left = float(sys.argv[2])
    if since(s, "stall") and left == 5 and not s.get("stalled"):
        s["stalled"], left = True, 17
    while left > 0:
        step(s, min(1, left))
        left -= 1
    if since(s, "refuse") and not CTL.is_symlink():
        off(s, "stop (safety check failed): charging disabled until the module is reloaded")
        s["show"][3]["1042"] = 0
        CTL.unlink()
        CTL.symlink_to("/dev/full")
    v, i, t, regs = s["show"]
    put("proc/uptime", f"{s['now']:.2f} 1.00")
    for name, value in (("voltage_now", v), ("current_now", i), ("temp", t), ("health", "Good"), ("capacity", 50)):
        put(f"sys/class/power_supply/qcom-qg/{name}", value)
    regs = {int(k, 16): x for k, x in regs.items()}
    put("sys/kernel/debug/regmap/0-02/registers", "\n".join(f"{r:04x}: " + ("XX" if regs.get(r, 0) is None else f"{regs.get(r, 0):02x}") for r in range(0x1700)))
    file.write_text(json.dumps(s))


main()
