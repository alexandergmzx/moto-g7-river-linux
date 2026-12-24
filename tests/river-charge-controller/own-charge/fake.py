#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""A made-up phone for test_phone.py and test_pc.py. No real phone, module, sound or restart.

  fake.py sim ROOT        the kernel, charger chip, driver, battery and clock ($SPEED times as fast), until ROOT/quit exists
  fake.py NAME ARGS...    what the commands of that name do here: insmod, systemctl, ssh, fastboot ... A sound tool only leaves a line in ROOT/sound
$SIM holds faults, "name" or "name=value". Times are seconds since charging first went on.
"""
import errno
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import socket
import subprocess
import sys
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sandbox  # noqa: E402

ROOT = Path(os.environ.get("RIVER_ROOT") or sys.argv[2])
SPEED = float(os.environ.get("SPEED", "20"))
SIM = dict((x.split("=", 1) + ["0"])[:2] for x in os.environ.get("SIM", "").split())
DAILY, TRIAL = "7.1.3-riverX12-g91c551eeacd7", "7.1.3-riverX13-g5d3b9cbe9efd"
RESET = "7.1.3-river29-charger-disabled-g8437cb0261ec-dirty"
CTL = ROOT / "sys/class/power_supply/pmi632-charger/device/river_confirm"
REGS = {0x1004: 2, 0x1005: 0x80, 0x1007: 8, 0x1051: 0x2d, 0x1060: 3, 0x1061: 0x14, 0x1070: 0x3c, 0x1072: 1, 0x1107: 10, 0x1108: 10, 0x110b: 0x95,
        0x1110: 0x80, 0x1307: 0x11, 0x1308: 1, 0x1310: 0x10, 0x1362: 0xc, 0x1366: 3, 0x1370: 10, 0x1380: 0xc8, 0x1653: 0x8f}
OHM, MAH_PER_V, CHARGER = 0.285, 300, "qcom-smbx-charger 200f000.spmi:pmic@2:charger@1000"


def put(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    new = path.with_name(path.name + ".sim")
    new.write_text(f"{text}\n")
    new.replace(path)


class Phone:
    def __init__(self):
        self.lock = threading.RLock()
        self.t0, self.base = time.monotonic(), float(SIM.get("up", 1000))
        self.ocv, self.release = float(SIM.get("v", 4.05)), os.environ.get("RELEASE", TRIAL)
        self.regs, self.shown, self.first, self.boots, self.net, self.fb = dict(REGS), {}, None, 1, True, ""
        self.state = 7
        self.fresh()
        self.show()

    def fresh(self):
        self.module, self.on, self.latched, self.barked, self.bitten = None, False, False, None, False
        self.confirmed = self.pet = self.checked = 0
        self.pause = "none"
        self.offs = None

    def now(self):
        return self.base + (time.monotonic() - self.t0) * SPEED

    def since(self, key):
        return key in SIM and self.first is not None and self.now() - self.first >= float(SIM[key])

    def kmsg(self, text):
        with open(ROOT / "dev/kmsg", "a") as f:
            f.write(f"[{self.now():12.6f}] {text}\n")

    def switch(self, on, level):
        """level: 1 a 0 written, 2 the driver's own stop, 3 the unload, 4 the switch-off module."""
        if not on and level <= int(SIM.get("stuck", 0)):
            return
        if self.on and not on:
            self.offs = self.now()
        self.on = on

    def wrote(self, word):
        """What the driver answers to a confirmation: 0 or an errno."""
        if self.latched:
            return errno.EPERM
        if word == "0":
            if self.on:
                self.switch(False, 1)
                if not self.on:
                    self.pause = "river_confirm 0"
                    self.kmsg(f"{CHARGER}: charging disabled: river_confirm 0")
            return 0
        if self.since("pull"):
            return errno.ENOLINK
        self.confirmed = self.pet = self.now()
        if not self.on:
            self.switch(True, 0)
            self.first = self.first or self.now()
            self.kmsg(f"{CHARGER}: charging enabled; next confirmation due within 20 s")
        return 0

    def latch(self, why):
        self.latched = True
        self.switch(False, 2)
        self.kmsg(f"{CHARGER}: stop ({why}): charging disabled until the module is reloaded")

    def step(self):
        now = self.now()
        dt, self.last = now - getattr(self, "last", now), now
        if self.fb:
            return
        cable = not self.since("pull")
        flows = self.on and cable and not self.bitten and not self.since("deadcell")
        amp = 0.292 if flows else 0.0
        if self.on and self.since("over"):
            amp = 0.5
        if not self.on and self.offs and "leak" in SIM and now - self.offs > 30:
            amp = 0.08
        self.state = 3 if flows else 7
        self.ocv += amp * dt / 3.6 / MAH_PER_V
        self.uv = self.ocv + amp * OHM + (0.1 if self.on and self.since("high") else 0)
        self.ua = amp if cable else -0.25
        self.temp = 270 + (70 if self.since("warm") else 0)
        self.board = 29000 + (20000 if self.since("board") else 0)
        if self.on and self.module == "hold":
            if self.barked is None and now - self.pet >= 129.4:
                self.barked = now
                self.kmsg(f"{CHARGER}: TEST: hardware watchdog bark, software stop held back")
            if self.barked and now - self.barked >= 8.5 and "nobite" not in SIM:
                self.bitten = True
        if self.on and self.module in ("armed", "hold"):
            if not cable:
                self.switch(False, 2)
                self.pause = "no USB input"
            elif now - self.confirmed >= (158 if self.module == "hold" else 20):
                self.latch("no confirmation from userspace")
        if self.since("crash") and self.boots == int(os.environ.get("BOOTS", 1)):
            self.restart(DAILY)
        if self.since("netdown"):
            self.net = False

    def show(self):
        if self.fb:
            return
        self.step()
        now, regs = self.now(), self.regs
        armed = self.module in ("armed", "hold")
        regs.update({0x1006: 0x40 | self.state, 0x1042: int(self.on), 0x1310: 0 if self.since("pull") else 0x10,
                     0x1061: 6 if armed and not self.latched or self.module == "reset" else 0x14, 0x1651: 0x42 if self.on and armed else 0})
        if self.since("icl"):
            regs[0x1107] = 0x14
        files = {"proc/uptime": f"{now:.2f} 1.00", "proc/sys/kernel/osrelease": self.release, "proc/sys/kernel/random/boot_id": f"boot-{self.boots}",
                 "sys/class/power_supply/qcom-qg/voltage_now": int(self.uv * 1e6) + int(now) % 7 * 200,
                 "sys/class/power_supply/qcom-qg/current_now": int(self.ua * 1e6) + (int(now) % 7 * 200 if self.ua else 0),
                 "sys/class/power_supply/qcom-qg/temp": self.temp, "sys/kernel/debug/regmap/0-02/registers":
                 "\n".join(f"{r:04x}: {regs.get(r, 0):02x}" for r in range(0x1700))}
        for n, kind in enumerate(("msm", "chg", "pa", "xo", "quiet", "gpu")):
            files[f"sys/class/thermal/thermal_zone{n}/temp"] = self.board if kind == "chg" else 90000 if kind == "gpu" else 27000
        for name, text in files.items():
            if self.shown.get(name) != text:
                put(ROOT / name, text)
                self.shown[name] = text
        if armed:
            text = (f"charging={int(self.on)} latched={int(self.latched)} disable_failed=0 confirm_age_ms=0 timeout_ms=20000\n"
                    f"hw_deadman=1 wdog_armed={int(self.on)}")
            try:
                word = CTL.read_text().strip()
            except OSError:
                word = "?"
            if word in ("0", "1"):              # from the shell; its answer comes too late, so no errno
                self.wrote(word)
                put(CTL, text)
            elif word != text:
                put(CTL, text)
            put(CTL.parent / "river_last_pause", self.pause)
            folder = ROOT / "run/river-own"
            if self.module == "hold" and folder.exists():
                fields = ",".join(f"{regs.get(r, 0):02x}" for r in (0x1006, 0x1007, 0x100d, 0x1042, 0x1107, 0x1108, 0x110b, 0x1110, 0x1310))
                for n in range(max(1, round((now - getattr(self, "logged", now)) / 0.25))):
                    with open(folder / "fast.csv", "a") as f:
                        f.write("uptime\n" * (f.tell() == 0) + f"{now + n * 0.01:.2f},{int(self.uv * 1e6)},{int(self.ua * 1e6)},{fields},1,1\n")
                self.logged = now

    def restart(self, release):
        """Everything in RAM is gone; the network is back after about 20 s."""
        self.boots += 1
        self.release, self.fb = release, ""
        self.net = False
        self.end_units()
        for folder in ("tmp", "run"):
            for f in sorted((ROOT / folder).rglob("*"), reverse=True):
                f.rmdir() if f.is_dir() and not f.is_symlink() else f.unlink(missing_ok=True)
        for f in (ROOT / "sys/module").iterdir():
            f.rmdir()
        CTL.unlink(missing_ok=True)
        left = self.on and "lefton" in SIM
        self.fresh()
        self.on = left
        (ROOT / "dev/kmsg").write_text("")
        self.t0, self.base = time.monotonic(), 5.0
        self.last = 5.0

        def up():
            self.net = not ("gone" in SIM and self.boots >= int(SIM["gone"]))
        threading.Timer(20 / SPEED, up).start()

    def ask(self, words):
        name, *args = words
        if name == "confirm":
            return self.wrote(args[0])
        if name == "insmod":
            # The word in the file is where it was built; a module for another kernel is refused, as by its vermagic
            built = next((r for part, r in (("off-x12", DAILY), ("charge_reset", RESET)) if part in Path(args[0]).read_text()), TRIAL)
            return 1 if built != self.release else self.insmod(Path(args[0]).name, args[1:])
        if name == "rmmod":
            if "keepmodule" in SIM and args[0] == "qcom_smbx":
                return 1
            folder = ROOT / "sys/module" / args[0]
            if not folder.exists():
                return 1
            if args[0] == "qcom_smbx":
                self.switch(False, 3)
                self.module = None
                CTL.unlink(missing_ok=True)
                if "settings" in SIM:
                    self.regs[0x1380] = 0x54
            folder.rmdir()
        elif name == "cable":
            SIM["pull"], self.first = "0", self.now()
        elif name == "reboot":
            if args and "noreboot" in SIM and self.boots >= int(SIM["noreboot"]):
                return 1
            self.unsafe("reboot")
            if args:
                self.fb, self.net = "river", False
                (ROOT / "sim/fastboot").touch()
                self.end_units()
            elif "homefb" in SIM and self.release == TRIAL:     # the way home stops in Motorola's fastboot
                self.fb, self.net = "river", False
                self.end_units()
            else:
                self.restart(DAILY)
        elif name == "fastboot":
            return self.fastboot(args)
        elif name == "state":
            return {"net": self.net and not self.fb, "release": self.release, "on": self.on, "fb": self.fb, "first": self.first, "module": self.module, "boots": self.boots,
                    "up": self.now(), "usb": not self.since("nousb")}
        elif name == "set":
            SIM.update({args[0]: args[1]})
        return 0

    def unsafe(self, how):
        what = ", charge enable on" * self.on + ", module loaded" * bool(self.module)
        if what:
            with open(ROOT / "sim/unsafe", "a") as f:
                f.write(how + what.replace(", module loaded", "" if how.startswith("emergency") else ", module loaded") + "\n")

    def end_units(self):
        for f in ROOT.glob("sim/pid-*"):
            try:
                os.killpg(int(f.read_text()), signal.SIGKILL)
            except (ProcessLookupError, ValueError):
                pass
            f.unlink(missing_ok=True)

    def fastboot(self, args):
        if not self.fb:
            return 1
        if args[0] == "getvar":
            return "product: " + self.fb
        if args[0] == "boot":
            if "lk2nd" in args[1]:
                self.fb = "lk2nd-msm8953"
            elif "noimage" in SIM:
                return 1
            else:
                self.restart(TRIAL if "riverX13" in args[1] else RESET)
        if args[0] == "reboot" and "again" in SIM:      # it stops in Motorola's fastboot once more
            del SIM["again"]
            self.fb = "river"
        elif args[0] == "reboot" and "nohome" not in SIM:
            self.restart(DAILY)
        return 0

    def insmod(self, name, args):
        if name.startswith("qcom_smbx"):
            (ROOT / "sys/module/qcom_smbx").mkdir()
            if "river_arm=1" not in args:
                self.module = "unarmed"
                self.kmsg(f"{CHARGER}: LOCAL TEST ONLY: not armed (river_arm=1 not given); charger not touched")
                return 0
            assert "river_hw_deadman=1" in args and ("hold" in name) == ("river_test_hold_s=158" in args)
            self.module = "hold" if "hold" in name else "armed"
            CTL.parent.mkdir(parents=True, exist_ok=True)
            CTL.write_text("\n")
            self.show()
        elif name == "river_pmi632_off.ko":
            self.switch(False, 4)
            if self.on:
                return 1
            (ROOT / "sys/module/river_pmi632_off").mkdir()
        elif name == "river_pmi632_charge_reset.ko":
            if "recover=1" in args:
                self.switch(False, 4)
                return int(self.on)
            assert args == ["arm=1", "kind=reboot"], args
            self.module = "reset"
            self.switch(True, 0)
            self.first = self.now()
            threading.Thread(target=self.reset_pulse, daemon=True).start()
            return "wait"
        return 0

    def reset_pulse(self):
        for n in range(20):
            with self.lock:
                self.kmsg(f"river reset: sample {n} t={n * 250} uv=3991000 ua={0 if 'nocurrent' in SIM else 291000} decic=270")
            time.sleep(0.25 / SPEED)
        with self.lock:
            if "nocurrent" in SIM:
                self.kmsg("river reset: ABORT no charge current")
                self.kmsg("river reset: software stop by the module")
                self.kmsg("river reset: charging off verified")
                self.switch(False, 1)
                self.module = None
                return
            self.kmsg("river reset: charging proven, next: reboot")
        time.sleep(1 / SPEED + 0.6)             # the PC gets the line
        with self.lock:
            self.unsafe("emergency restart")
            self.restart(DAILY)


def simulate():
    phone = Phone()
    server = socket.socket(socket.AF_UNIX)
    os.chdir(ROOT / "sim")
    server.bind("s")
    server.listen(20)

    def serve():
        while True:
            conn, _ = server.accept()
            with conn, conn.makefile("rw") as f:
                line = f.readline()
                if not line:
                    continue
                try:
                    with phone.lock:
                        answer = phone.ask(json.loads(line))
                        phone.show()
                except Exception as e:          # shown by the test
                    (ROOT / "sim/error").write_text(f"{line}{type(e).__name__}: {e}")
                    answer = 1
                try:
                    conn.sendall(json.dumps(answer).encode() + b"\n")
                except OSError:                 # the one who asked was killed
                    pass
    threading.Thread(target=serve, daemon=True).start()
    end = time.monotonic() + 200
    while not (ROOT / "quit").exists() and time.monotonic() < end:
        with phone.lock:
            phone.show()
        time.sleep(0.01)


HOOKS = """
sleep() { "$RIVER_ROOT/bin/sleep" "$1"; }
timeout() { shift; "$@"; }
dmesg() { "$RIVER_ROOT/bin/dmesg"; }
insmod() { "$RIVER_ROOT/bin/insmod" "$@"; }
rmmod() { "$RIVER_ROOT/bin/rmmod" "$@"; }
reboot() { "$RIVER_ROOT/bin/reboot" "$@"; }
"""     # functions, because BusyBox would take its own applets before PATH
PSH = """#!/bin/sh
s=$1 h=$RIVER_ROOT/sim/$$-${1##*/}; shift
[ -f "$s" ] || exit 127
sed -e "/^set -u/r $RIVER_ROOT/sim/hooks" -e 's|\\([^>]\\)> "$S/dev/kmsg"|\\1>> "$S/dev/kmsg"|' -e 's|\\([^>]\\)> "$KMSG"|\\1>> "$KMSG"|' "$s" > "$h"
exec $PSH "$h" "$@"
"""
NAMES = ("ssh fastboot reboot insmod rmmod systemctl systemd-run systemd-inhibit uname dmesg runuser").split()


def tree(root):
    """Files that do not change, and every command that must not be the real one."""
    for name, text in {"proc/sys/kernel/panic_on_oops": 1, "proc/sys/kernel/panic": 10, "proc/cmdline": "quiet oops=panic", "dev/kmsg": "", "sim/hooks": HOOKS,
                       "sys/class/power_supply/qcom-qg/health": "Good", "sys/class/power_supply/qcom-qg/capacity": 60, "sys/class/backlight/panel/brightness": 9,
                       "sys/class/backlight/panel/bl_power": 0, "sys/class/udc/usb/state": "configured", "sys/class/udc/usb/device/gadget.0/suspended": 0,
                       "sys/firmware/devicetree/base/soc@0/spmi@200f000/pmic@2/charger@1000/status": "okay"}.items():
        put(root / name, text)
    for n, kind in enumerate(("msm", "chg", "pa", "xo", "quiet", "gpu")):
        put(root / f"sys/class/thermal/thermal_zone{n}/type", f"{kind}-thermal")
    for name in ("tmp", "run", "sys/module", "bin"):
        (root / name).mkdir(parents=True, exist_ok=True)
    scripts = {name: f"#!/bin/sh\necho {name} >> {root}/sound\n" for name in sandbox.SOUND}
    scripts |= {name: f'#!/bin/sh\nexec {sys.executable} -B {Path(__file__).resolve()} {name} "$@"\n' for name in NAMES}
    scripts.update({"psh": PSH, "systemd-notify": "#!/bin/sh\n[ -n \"$NOTIFY_SOCKET\" ] || { echo 'No status data could be sent: $NOTIFY_SOCKET was not set' >&2; exit 1; }\ncut -d' ' -f1 $RIVER_ROOT/proc/uptime > $RIVER_ROOT/sim/ping.new && mv $RIVER_ROOT/sim/ping.new $RIVER_ROOT/sim/ping\n", "sleep": '#!/bin/sh\nexec /bin/sleep "$(awk "BEGIN { print $1 / $SPEED }")"\n',
                    "python3": f'#!/bin/sh\ncase "$*" in *ceiling-log.py*) exec /bin/sleep 1000 ;; esac\nexec {sys.executable} "$@"\n'})
    for name, text in scripts.items():
        (root / "bin" / name).write_text(text)
        (root / "bin" / name).chmod(0o755)


def ask(*words):
    s = socket.socket(socket.AF_UNIX)
    os.chdir(ROOT / "sim")
    s.settimeout(20)
    s.connect("s")
    with s.makefile("rw") as f:
        f.write(json.dumps(words) + "\n")
        f.flush()
        return json.loads(f.readline() or "1")


# --- the commands -----------------------------------------------------------------------------------
def unit(name):
    text = (ROOT / f"run/systemd/system/{name}.service").read_text()
    return {k: re.findall(rf"^{k}=(.*)$", text, re.M) for k in ("ExecStart", "ExecStopPost", "Environment", "BindsTo", "WatchdogSec")}


def shell(line):
    """A unit's or the PC's command, with this phone's shell and paths."""
    line = re.sub(rf"(?<![\w/.-])(?!{re.escape(str(ROOT))}/)/(tmp|run|sys|proc|dev)/(?!null)", rf"{ROOT}/\1/", line)
    return re.sub(r"(^|[\s;&'])(?:/bin/)?sh (?=/\S+\.sh)", rf"\1{ROOT}/bin/psh ", line)


def uptime():
    return float((ROOT / "proc/uptime").read_text().split()[0])


def supervise(name):
    """One unit from its start to its end, as systemd does it: ExecStopPost always, then what is bound to it."""
    u = unit(name)
    env = {**os.environ, **dict(e.split("=", 1) for e in u["Environment"]), "RIVER_ROOT": str(ROOT)}
    if name == "river-own-watch":
        env["NOTIFY_SOCKET"] = "made-up"
    line = shell(u["ExecStart"][0])
    if "river-charge.py" in line:
        line = f"{sys.executable} -B {Path(__file__).resolve()} controller"
    out = open(ROOT / f"sim/{name}.out", "a")
    p = subprocess.Popen(line, shell=True, env=env, stdout=out, stderr=out, start_new_session=True)
    ping = ROOT / "sim/ping"
    if name == "river-own-watch":
        ping.write_text(str(uptime()))
    (ROOT / f"sim/pid-{name}").write_text(str(p.pid))
    while name == "river-own-watch" and p.poll() is None:      # only this unit's pings are modelled
        try:
            if uptime() - float(ping.read_text()) > float(u["WatchdogSec"][0]):
                (ROOT / "sim/watchdog").write_text(f"{uptime()}")
                os.killpg(p.pid, signal.SIGKILL)
                break
        except (OSError, ValueError):           # just being written
            pass
        time.sleep(0.02)
    p.wait()
    if not (ROOT / f"sim/pid-{name}").exists():
        return                                  # the whole phone restarted
    for post in u["ExecStopPost"]:
        subprocess.run(shell(post), shell=True, env=env, stdout=out, stderr=out)
    (ROOT / f"sim/pid-{name}").unlink(missing_ok=True)
    for f in ROOT.glob("run/systemd/system/*.service"):
        if f"BindsTo={name}.service" in f.read_text():
            stop(f.stem)


def stop(name):
    f = ROOT / f"sim/pid-{name}"
    if f.exists():
        try:
            os.killpg(int(f.read_text() or 0), signal.SIGTERM)
        except (ProcessLookupError, ValueError):
            pass
    for _ in range(1500):
        if not f.exists():
            return
        time.sleep(0.02)


def systemctl(args):
    names = [a.removesuffix(".service") for a in args[1:] if not a.startswith("-")]
    if args[0] == "start":
        for n in names:
            subprocess.Popen([sys.executable, "-B", Path(__file__).resolve(), "supervise", n], start_new_session=True, stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            for _ in range(100):
                if (ROOT / f"sim/pid-{n}").exists():
                    break
                time.sleep(0.01)
    if args[0] == "show":                       # -p ActiveState --value UNIT
        print("active" if (ROOT / f"sim/pid-{names[-1]}").exists() else "inactive")
    if args[0] == "stop":
        for n in names:
            stop(n)
    return 0


def controller():
    """The unchanged river-charge.py; only its clock, its sleeps and the driver's answer are this phone's."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("rc", ROOT / "tmp/river-own/river-charge.py")
    rc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rc)

    def confirm(self, text):
        n = ask("confirm", text)
        if n:
            raise OSError(n, os.strerror(n))
    rc.Phone.now = lambda self: float((ROOT / "proc/uptime").read_text().split()[0])
    rc.Phone.asleep = lambda self: 0.0
    rc.Phone.sleep = lambda self, s: time.sleep(s / SPEED)
    rc.Phone.confirm = confirm
    rc.Phone.block_sleep = lambda self: True
    os.environ["RIVER_ROOT"] = str(ROOT / "run/river-own/root")
    if "nocontroller" in SIM:
        time.sleep(1000)
    return rc.main(["run"])


def remote(host, command, stdin=None):
    state = ask("state")
    if not state["net"] or not state["usb"] and host.startswith("172"):
        return 255
    if "cat > " in command and "nocopy" in SIM and state["boots"] >= int(SIM["nocopy"]):
        return 255
    if "cat > " in command and state["up"] < 90:
        (ROOT / "sim/early").write_text(command)
    if m := re.search(r"charge-reset-phone.sh kmsg \w", command):        # the stream ends with the boot
        text = ""
        while (now := ask("state"))["boots"] == state["boots"] and now["up"] < state["up"] + 80:
            new = (ROOT / "dev/kmsg").read_text()
            if new.startswith(text):
                print(new[len(text):], end="", flush=True)
                text = new
            time.sleep(0.03)
        return 255
    if command == "uname -r" and "nouname" in SIM and (ROOT / "sim/safe").exists():
        return 255
    if command.startswith("cut -d. -f1 /proc/uptime") and "noup" in SIM and state["boots"] >= int(SIM["noup"]) and (state["up"] < 90 or "ever" in SIM):
        return 255
    if command == "uname -r":
        print(state["release"])
        return 0
    if command.startswith("ip -4"):
        print("192.0.2.1")
        return 0
    p = subprocess.Popen(["dash", "-c", shell(command)], stdin=stdin, start_new_session=True)
    here = ROOT / f"sim/pid-ssh-{p.pid}"
    here.write_text(str(p.pid))                 # it ends when the phone restarts
    rc = p.wait()
    here.unlink(missing_ok=True)
    return rc if rc >= 0 else 255


def main():
    sandbox.check()
    name, args = sys.argv[1], sys.argv[2:]
    if name == "sim":
        return simulate()
    if name in ("ssh", "bite-sudo.py", "fastboot", "reboot", "insmod", "rmmod"):
        with open(ROOT / "calls", "a") as f:
            f.write(f"{name} {' '.join(args)[-700:]}\n")
    if name == "supervise":
        return supervise(args[0])
    if name == "controller":
        return controller()
    if name == "ssh":
        n = next(n for n, x in enumerate(args) if x.startswith("user@"))
        return remote(args[n][5:], " ".join(args[n + 1:]))
    if name == "bite-sudo.py":
        return remote(args[0], args[1])
    if name == "systemctl":
        return systemctl(args)
    if name == "uname":
        print(ask("state")["release"])
    elif name in ("insmod", "rmmod", "reboot", "fastboot"):
        answer = ask(name, *args)
        if answer == "wait":                    # the module works in its init until the restart, or until it gives up
            while ask("state")["module"] == "reset":
                time.sleep(0.05)
            return 1
        if isinstance(answer, str):
            print(answer)
            return 0
        return answer
    elif name == "dmesg":
        print((ROOT / "dev/kmsg").read_text())
    elif name == "runuser":                     # the screen off
        put(ROOT / "sys/class/backlight/panel/bl_power", "4" if args[-1] == "3" else "0")
    elif name == "systemd-run":
        unit_name = next(a.split("=")[1] for a in args if a.startswith("--unit="))
        while args[0].startswith("-"):
            args = args[2:] if args[0] == "-p" else args[1:]
        p = subprocess.Popen(shell(" ".join(f"'{a}'" if " " in a else a for a in args)), shell=True, start_new_session=True, stdin=subprocess.DEVNULL,
                             stdout=open(ROOT / f"sim/{unit_name}.out", "a"), stderr=subprocess.STDOUT)
        (ROOT / f"sim/pid-{unit_name}").write_text(str(p.pid))
    elif name == "systemd-inhibit":
        if "--list" in args:
            print("river-reset-sitting")
            return 0
        while args[0].startswith("-"):
            args = args[1:]
        os.environ.pop("NOTIFY_SOCKET", None)   # as the real one does (seen on River, systemd 262)
        os.execvp(args[0], args)
    elif name == "sleep":
        time.sleep(float(args[0]) / SPEED)
    return 0


if __name__ == "__main__":
    sys.exit(main())
