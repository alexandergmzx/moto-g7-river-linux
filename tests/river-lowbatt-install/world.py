#!/usr/bin/python3 -S
# SPDX-License-Identifier: MIT
"""A made-up phone in a folder: systemd, logind, the journal, battery and charge controller, as far as the kit can see them.

Called under the names systemctl, systemd-run, systemd-inhibit, busctl, journalctl, nap and clock. The guard and the kit's phone side
are the real scripts, run by BusyBox. Time passes only in "nap", so a trial of 9 min takes about a second. A suspend jumps to the next
timer with WakeSystem=yes. Units and added lines count only from the last daemon-reload on, as in systemd.
"""
import contextlib
import fcntl
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time

ROOT = Path(os.environ.get("RIVER_ROOT", "/nowhere"))
ETC, RUN = ROOT / "etc/systemd/system", ROOT / "run/systemd/system"
EPOCH = 1_700_000_000
START = dict(t=1000.0, awake=1000.0, pending=0, sleeps=0, alarms=5, keys=3, units={}, hooks=[], active=["river-charge.service"], timers={}, inactive={}, pid=400,
             job={}, ctl=999.0, enable=0, uv=3_990_000, plugged=1, broken=0, stuck=0, kernel="7.1.3-riverX15-gdfd7223a42f1", temp=280,
             # what goes wrong
             refuse=0, no_reload=0, guard_sleeps_on=0, key_at_wake=0, never_charges=0, no_blocker=0, unplug_at=0, off_at=0, fault_at=0, stuck_on=0, reload_fails=0,
             foreign_blocker=0, no_guard_log=0, check_cuts=0, sleep_aborts=0,
             early_poll=0)      # the caller's poll comes back between the wake and the guard's check
SECONDS = {"min": 60, "s": 1, "": 1}


@contextlib.contextmanager
def world():
    with open(ROOT / "lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        w = json.loads((ROOT / "world.json").read_text())
        yield w
        put("world.json", json.dumps(w))
        show(w)


def put(path, text):
    path = ROOT / path
    path.parent.mkdir(parents=True, exist_ok=True)
    new = path.with_name(path.name + ".w")
    new.write_text(str(text))
    os.replace(new, path)


def show(w):
    put("proc/uptime", f"{w['t']:.2f} 1.00\n")
    put("proc/sys/kernel/osrelease", w["kernel"] + "\n")
    put("proc/interrupts", f"  CPU0\n 40: {w['keys']} pmic_arb 8 Edge pm8941_pwrkey\n 48: {w['alarms']} pmic_arb 6 Edge pm8xxx_rtc_alarm\n 49: {int(w['t'])} pmic_arb 7 Edge usb-plugin\n")
    put("sys/power/suspend_stats/success", f"{w['sleeps']}\n")
    q = "sys/class/power_supply/qcom-qg/"
    ua = 290_000 if w["enable"] else 0 if w["plugged"] else -100_000
    put(q + "voltage_now", w["uv"] + ua * 3 // 10)
    put(q + "current_now", ua)
    put(q + "temp", w["temp"])
    regs = ROOT / "sys/kernel/debug/regmap/0-02/registers"
    regs.parent.mkdir(parents=True, exist_ok=True)
    regs.touch()
    with open(regs, "r+b") as f:
        for a, v in ((0x1042, w["enable"]), (0x1310, 0x10 if w["plugged"] else 0)):
            f.seek(9 * a)
            f.write(b"%04x: %02x\n" % (a, v))
    if w["ctl"] and w["awake"] - w["ctl"] >= 1:     # one that has stopped, or only just started, leaves the last lines
        put("run/river-charge/status", f"state={'charging' if w['enable'] else 'hold' if settled(w) and w['uv'] >= 4_080_000 else 'measure'}\nwhy=made up\nat={w['t']:.0f}\n")


def settled(w):
    """The controller has measured long enough to decide; with never_charges it gets nowhere after the first sleep."""
    return w["ctl"] and w["plugged"] and w["awake"] - w["ctl"] >= 75 and not (w["never_charges"] and w["sleeps"])


def journal(ident, text):
    now = json.loads((ROOT / "world.json").read_text())["t"]
    with open(ROOT / "journal", "a") as f:
        for line in text.splitlines():
            f.write(f"{EPOCH + now:.2f}\t{ident}\t{line}\n")


def run(command, ident):
    words = ["busybox", "ash", *command[1:]] if command[0] == "/bin/sh" else ["busybox", "ash", str(ROOT) + command[0], *command[1:]]
    p = subprocess.run(words, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    journal(ident, p.stdout)
    return p.returncode


def load(w):
    w["units"], w["hooks"] = {}, []
    for f in [*ETC.glob("*.service"), *ETC.glob("*.timer"), *RUN.glob("*.service"), *RUN.glob("*.timer")]:
        text = f.read_text() + "".join(d.read_text() for b in (ETC, RUN) for d in sorted((b / (f.name + ".d")).glob("*.conf")))
        unit = dict(start=[], active=[], inactive=0, wake=0, then="", ident="")
        for key, value in re.findall(r"(?m)^(\w+)=(.*)$", text):
            if key == "ExecStart": unit["start"] = value.split()
            elif key == "OnActiveSec" and not value: unit["active"], unit["inactive"] = [], 0      # an empty one resets them all
            elif key in ("OnActiveSec", "OnUnitInactiveSec"):
                n, u = re.fullmatch(r"(\d+)(min|s)", value).groups()
                if key == "OnActiveSec": unit["active"].append(int(n) * SECONDS[u])
                else: unit["inactive"] = int(n) * SECONDS[u]
            elif key == "WakeSystem": unit["wake"] = int(value == "yes")
            elif key == "OnSuccess": unit["then"] = value
            elif key == "SyslogIdentifier": unit["ident"] = value
        w["units"][f.name] = unit
    for f in sorted((ETC / "systemd-suspend.service.d").glob("*.conf")):
        w["hooks"] = [x.split("timeout 3 ")[1].split() for x in re.findall(r"(?m)^ExecStart(?:Pre|Post)=(.*)$", f.read_text())]


def due(w, name):
    """When this timer elapses, or None."""
    timer, unit = w["timers"][name], timer_unit(w, name)
    times = [timer["from"] + s for s in unit["active"] if timer["from"] + s > timer["last"]]
    last = w["inactive"].get(name.replace(".timer", ".service"))
    if unit["inactive"] and last is not None:
        times.append(last + unit["inactive"])
    return min(times, default=None)


def timer_unit(w, name):
    return w["units"].get(name) or w["timers"][name]["unit"]


def fire(name):
    service = name.replace(".timer", ".service")
    with world() as w:
        w["timers"][name]["last"] = w["t"]
        unit = w["units"][service]
        quiet = w["no_guard_log"] and name == "river-lowbatt.timer"
        w["active"].append(service)
    if not quiet:
        run(unit["start"], unit["ident"])
    with world() as w:
        w["active"].remove(service)
        w["inactive"][service] = w["t"]
        if w["check_cuts"] and w["enable"] and "river-lowbatt-awake.service" not in w["active"]:
            w["enable"], w["never_charges"] = 0, 1
        w["t"] += 1
        follow = w["units"].get(unit["then"])
    if follow and not quiet:
        run(follow["start"], follow["ident"])


def suspend():
    with world() as w:
        w["pending"] = 0
        if w["enable"]:
            w["enable"], w["broken"] = 0, w["broken"] + 1
        w["ctl"] = w["ctl"] and w["awake"]          # it measures again after a sleep
        hooks = w["hooks"]
    if hooks:
        run(hooks[0], "systemd")
    with world() as w:
        if w["sleep_aborts"]:       # ExecStartPost does not run then
            w["sleep_aborts"] -= 1
            return
        ends = [due(w, n) for n in w["timers"] if timer_unit(w, n)["wake"] and not (w["guard_sleeps_on"] and w["sleeps"] and n == "river-lowbatt.timer")]
        ends = [e for e in ends if e is not None]
        w["sleeps"] += 1
        if ends:
            w["t"] = max(w["t"], min(ends)) + 0.6
            w["alarms"] += 1
        else:                       # nobody would ever wake it
            w["t"] += 36000
            w["stuck"] = 1
        w["keys"] += w["key_at_wake"]
    if hooks:
        run(hooks[1], "systemd")


def nap(seconds):
    left = float(seconds)
    with world() as w:
        if left == 1 and w["early_poll"] and not w["pending"]:      # and the check needs longer than this
            w["t"] += 1
            w["awake"] += 1
            return
        ahead = [due(w, n) for n in w["timers"]]
        if left == 2 and not w["pending"]:      # a poll with nothing near: several at once
            left = max(2, min([20] + [d - w["t"] - 3 for d in ahead if d is not None]))
    first = True
    while True:
        if left <= 0 and not first:                 # also when a suspend is just coming: the caller still runs for a moment
            return
        first = False
        with world() as w:
            pending = w["pending"]
            dues = {n: due(w, n) for n in w["timers"]}
            ready = [n for n, d in dues.items() if d is not None and d <= w["t"] + 0.01]
            if not pending and not ready:
                step = min([left] + [d - w["t"] for d in dues.values() if d is not None])
                left -= step
                w["t"] += step
                w["awake"] += step
                if settled(w) and w["uv"] < 4_080_000:
                    w["enable"] = 1
                if w["unplug_at"] and w["t"] >= w["unplug_at"]:
                    w["plugged"] = w["enable"] = 0
                if w["off_at"] and w["t"] >= w["off_at"]:         # a person's "river-charging off"
                    put("var/lib/river-charging/off", "off\n")
                    w["ctl"] = w["enable"] = w["off_at"] = 0
                    w["active"].remove("river-charge.service")
                if w["fault_at"] and w["t"] >= w["fault_at"]:
                    put("var/lib/river-charge/fault", "made up\n")
                    w["enable"] = w["fault_at"] = 0
        if pending:
            suspend()
            if seconds == "1" or json.loads((ROOT / "world.json").read_text())["early_poll"]:
                return                          # what is left of a second is over before the check is through
        elif ready:
            fire(ready[0])
            left -= 1.5 if left > 2 else left   # the wake was that long, and a poll of 2 s ends within it


def blockers(w):
    return ([] if not w["ctl"] or w["no_blocker"] else ["river-charge"]) + (["trial"] if "river-lowbatt-awake.service" in w["active"] else []) + (["somebody"] if w["foreign_blocker"] else [])


def systemctl(args):
    words = [a for a in args if not a.startswith("-")]
    verb, names = words[0], words[1:]
    (ROOT / "calls").open("a").write(" ".join(args) + "\n")
    if verb in ("poweroff", "reboot"):
        with world() as w:
            w["stuck"] = 2
        return 0
    if verb == "suspend":
        with world() as w:
            if blockers(w) or w["refuse"]:
                print("Operation inhibited")
                return 1
            w["pending"] = 1
        return 0
    if verb == "daemon-reload":
        with world() as w:
            if w["reload_fails"]:
                w["reload_fails"] -= 1
                return 1
            if not w["no_reload"]:
                load(w)
        return 0
    if verb == "is-active":
        with world() as w:
            on = names[0] in w["active"] or names[0] in w["timers"]
        if "--quiet" not in args:
            print("active" if on else "inactive")
        return 0 if on else 3
    if verb in ("enable", "disable"):
        link = ETC / "timers.target.wants" / names[0]
        if verb == "enable":
            link.parent.mkdir(exist_ok=True)
            link.unlink(missing_ok=True)
            link.symlink_to(ETC / names[0])
        else:
            link.unlink(missing_ok=True)
            with contextlib.suppress(OSError):
                link.parent.rmdir()
        return 0
    if verb == "show":
        with world() as w:
            what = args[args.index("-p") + 1]
            names = [n for n in names if n != what]
            print({"MainPID": w["pid"] if w["ctl"] else 0, "ExecStartPre": " ".join(" ".join(h) for h in w["hooks"]),
                   "LoadState": "loaded" if names[0] in w["units"] else "not-found",
                   "SubState": ("running" if names[0].replace(".timer", ".service") in w["active"] else "waiting") if names[0] in w["timers"] else "dead"}[what])
        return 0
    for name in names if verb in ("start", "stop", "restart") else []:
        with world() as w:
            if name.endswith(".timer"):
                w["timers"].pop(name, None)
                if verb != "stop":
                    if name not in w["units"]:
                        return 5
                    w["timers"][name] = {"from": w["t"], "last": 0, "unit": w["units"][name]}
            elif name == "river-charge.service":
                if verb == "stop":
                    w["ctl"] = 0
                    w["enable"] = w["stuck_on"]
                elif not w["ctl"] and not (ROOT / "var/lib/river-charging/off").exists():
                    w["ctl"], w["pid"] = w["awake"], w["pid"] + 1
                w["active"] = [a for a in w["active"] if a != name] + ([name] if w["ctl"] else [])
            elif name == "river-lowbatt-awake.service" and name in w["active"]:
                w["active"].remove(name)
            job = w["job"].get(name) if verb == "stop" else None
        if job:
            with contextlib.suppress(ProcessLookupError):
                os.kill(job, signal.SIGKILL)
            for _ in range(1000):
                if name not in json.loads((ROOT / "world.json").read_text())["job"]:
                    break
                time.sleep(0.01)
    return 0


def systemd_run(args):
    unit = next(a.split("=")[1] for a in args if a.startswith("--unit=")) + ".service"
    ident = next((a.split("=")[1] for a in args if a.startswith("SyslogIdentifier=")), unit)
    post = next((a.split("=", 1)[1].split() for a in args if a.startswith("ExecStopPost=")), None)
    if "systemd-inhibit" in args:
        with world() as w:
            # logind refuses once a suspend has begun; seen on the phone: without the guard's hold one always has
            w["active"] += [] if w["pending"] or not (ROOT / "run/river-lowbatt.hold").exists() else [unit]
        return 0
    command = args[args.index("/bin/sh"):]
    log = open(ROOT / "job.out", "a")
    p = subprocess.Popen(["busybox", "ash", *command[1:]], stdout=log, stderr=log)
    with world() as w:
        w["active"].append(unit)
        w["job"][unit] = p.pid
    p.wait()
    with world() as w:
        w["active"].remove(unit)
    if post:
        run(post, ident)
    with world() as w:
        del w["job"][unit]
    return 0


def journalctl(args):
    since = float(args[args.index("--since") + 1][1:]) if "--since" in args else 0
    idents = [args[i + 1] for i, a in enumerate(args) if a == "-t"]
    with contextlib.suppress(FileNotFoundError):
        for line in open(ROOT / "journal"):
            at, ident, text = line.rstrip("\n").split("\t", 2)
            if float(at) >= since and ident in idents:
                print(text)
    return 0


def main(name, args):
    if name == "nap": return nap(args[0])
    if name == "clock": return print(int(EPOCH + json.loads((ROOT / "world.json").read_text())["t"]))
    if name == "systemctl": return systemctl(args)
    if name == "systemd-run": return systemd_run(args)
    if name == "journalctl": return journalctl(args)
    with world() as w:
        if name == "busctl": print('s "handle-power-key%s"' % (":sleep" if blockers(w) else ""))
        elif name == "systemd-inhibit" and "--list" in args: print("\n".join(f"{b} sleep" for b in blockers(w)))
        else: return 99


if __name__ == "__main__":
    sys.exit(main(os.path.basename(sys.argv[0]), sys.argv[1:]))
