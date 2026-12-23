#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The PC and phone scripts of the charge-reset test, in a scratch tree with a made-up phone.

No real phone can be reached: ssh, fastboot, paplay, spd-say and the sudo helper
are replaced, and every call to them is recorded. Checked: each way to the pulse stays
closed, without any contact, until the three records allow it; the phone's one-use pass; whole
runs through a reset, with charge enable off, on, or unreadable afterwards; the cable cues; the
screen held off for every load; the check for a loaded charger module, run on a made-up /sys.
"""
from pathlib import Path
import hashlib
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent.parent
sys.path.insert(0, str(HERE))
import test_analyse  # noqa: E402
import test_reset  # noqa: E402

SCRIPT = REPO / "build/river-charger/charge-reset.sh"
CHECK = REPO / "build/river-charger/supervised-trial/check-preflight.py"
PHONE = HERE / "river-charge-reset-phone.sh"
REGS, TRIAL, DAILY = test_analyse.REGS, "7.1.3-river29-charger-disabled-g8437cb0261ec-dirty", "7.1.3-riverX12-g91c551eeacd7"

FAKE = r'''#!/usr/bin/env python3
"""ssh, the sudo helper and the rest: one made-up phone, state in $FAKE."""
import hashlib, os, re, sys, time
from pathlib import Path
S = Path(os.environ["FAKE"]); E = os.environ; name = Path(sys.argv[0]).name
command = sys.argv[-1]; host = ""
if name == "ssh":
    at = next(n for n, x in enumerate(sys.argv) if x.startswith("user@"))
    host, command = sys.argv[at][5:], " ".join(sys.argv[at + 1:])
elif name == "bite-sudo.py":
    host = sys.argv[1]
with open(S / "calls", "a") as f:
    f.write(f"{name} {command}\n")
cable = S / "cable"; dead = S / "dead"; iface = S / "net/usbfake"
panel = S / "panel"     # exists while the screen setup holds
def restart(release, seconds):
    """The kernel is gone; a new one answers after a while."""
    panel.unlink(missing_ok=True)
    dead.write_text(str(time.time() + seconds)); (S / "boot").write_text(f"boot-{time.time()}\n")
    (S / "running").unlink(missing_ok=True); (S / "release").write_text(release + "\n"); iface.unlink(missing_ok=True)
def is_dead():
    if not dead.exists(): return False
    if time.time() < float(dead.read_text()): return True
    dead.unlink()
    return False
def feed(text):
    with open(S / "kmsg", "a") as f: f.write(text)
def live(): return not is_dead() and (host != "172.16.42.1" or cable.exists())
if name == "spd-say":
    words = command.lower()
    if "unplug" in words or ("pull the cable" in words or "pull it out" in words) and "STUBBORN" not in E: cable.unlink(missing_ok=True)
    if "plug the cable back in" in words: cable.touch()
elif name == "ip": print("172.16.42.1 dev usbfake src 172.16.42.2 uid 1000")
elif name == "fastboot":
    if "boot" == sys.argv[1]: (S / "fb").write_text("lk2nd" if "lk2nd" in command else "")
    if "boot" == sys.argv[1] and "lk2nd" not in command:
        (S / "fb").unlink(); (S / "release").write_text(E["TRIAL"] + "\n"); (S / "boot").write_text("boot-trial\n"); dead.unlink(); iface.touch()
    if "getvar" == sys.argv[1]:
        if not (S / "fb").exists(): sys.exit(1)
        print("product: " + {"lk2nd": "lk2nd-msm8953"}.get((S / "fb").read_text(), "river"))
elif name == "ssh":
    if not live(): sys.exit(255)
    if "cat > " in command: print(hashlib.sha256(sys.stdin.buffer.read()).hexdigest())
    elif "boot_id" in command: print((S / "boot").read_text().strip())
    elif "is-active" in command: sys.exit(0 if (S / "running").exists() else 3)
    elif command == "uname -r": print((S / "release").read_text().strip())
    elif "/proc/uptime" in command: print((S / "uptime").read_text().strip())
    elif "/sys/module/river_pmi632" in command:     # the script's own loop, on this phone's /sys
        os.execvp("sh", ["sh", "-c", command.replace("/sys/module", str(S / "sys/module"))])
    elif "ip -4" in command: print("192.0.2.1")
elif name == "bite-sudo.py":
    if not live() and " kmsg " not in command: sys.exit(255)
    if command.endswith(" regs"):
        if "UNREAD" in E and (S / "was-reset").exists(): sys.exit(1)
        out = (S / "regs").read_text()
        if not cable.exists(): out = out.replace("1310: 10", "1310: 00").replace("1107: 0a", "1107: 00")
        print(out, end="")
    elif m := re.search(r" kmsg (\w+) (\d+)", command):
        pos = 0
        while not (S / "stop").exists() or m[1] == "after":
            text = (S / "kmsg").read_text() if (S / "kmsg").exists() else ""
            sys.stdout.write(text[pos:]); sys.stdout.flush(); pos = len(text)
            if m[1] == "after" or dead.exists(): break
            time.sleep(0.05)
    elif command.endswith("kmsg-stop"): (S / "stop").touch()
    elif " sitting-on " in command:
        if "NOSCREEN" in E: print("the screen-off call failed; blocker ended"); sys.exit(1)
        if "SITBAD" not in E: panel.touch()
    elif command.endswith(" sitting-check"):
        if not panel.exists(): print("panel=0/160 blocker=off\nthe screen is not off"); sys.exit(1)
        print("panel=4/160 blocker=on")
    elif command.endswith(" sitting-off"): panel.unlink(missing_ok=True)
    elif m := re.search(r" mark (\S+) check", command):
        (S / "kmsg").write_text(f"6,1,1,-;river-charge-reset-run {m[1]} check\n"); (S / "stop").unlink(missing_ok=True)
    elif m := re.search(r" start (\S+) (\w+)$", command):
        if "LOST" in E: dead.write_text(str(time.time() + 9999)); sys.exit(255)
        if "REFUSE" in E: sys.exit(1)
        if "LIT" in E: panel.unlink()     # the screen comes on during the load
        kernel = [f"river-charge-reset-run {m[1]} start kind={m[2]}"] + [x.split(" ", 1)[1] for x in (S / "run").read_text().splitlines()]
        stays = "finished without a reset" in kernel[-1] or m[2] == "report"
        if stays: kernel.append(f"river-charge-reset-run {m[1]} exit rc={0 if m[2] == 'report' else 1}")
        log = [f"6,{n + 2},1,-;{t}\n" for n, t in enumerate(kernel)]
        if not stays: (S / "running").touch()
        if not stays and os.fork() == 0:
            if "HALF" in E: feed("".join(log[:len(log) // 2])); time.sleep(3); (S / "running").unlink(); os._exit(0)
            feed("".join(log)); time.sleep(float(E.get("DELAY", "0.6")))
            (S / "was-reset").touch()
            if "AFTER" in E: (S / "regs").write_text((S / "regs").read_text().replace(*E["AFTER"].split(">")))
            restart(E["DAILY"], float(E.get("AWAY", "2")))
            os._exit(0)
        if stays: feed("".join(log))
    elif "reboot bootloader" in command: restart("none", 9999); (S / "fb").write_text("moto")
    elif command == "reboot":
        if "SLOW" in E:     # the old boot answers for a while
            if os.fork(): sys.exit(0)
            os.close(1); os.close(2); time.sleep(2)
        if "CLEARS" in E: (S / "regs").write_text((S / "regs").read_text().replace("1042: 01", "1042: 00"))
        restart(E["DAILY"], 1)
        if cable.exists(): iface.touch()
    elif "recover=1" in command: (S / "regs").write_text((S / "regs").read_text().replace("1042: 01", "1042: 00").replace("1061: 06", "1061: 14"))
'''


def digest(data):
    return hashlib.sha256(data).hexdigest()


def tree(root, approval="approved 2026-01-01", one="passed", two="passed", rehearsal="passed", before=("crash", "reboot")):
    """A repo with only what the script reads; the records are written here, not copied."""
    t = Path(tempfile.mkdtemp(dir=root))
    R, A, S = t / "build/river-charger", t / "devices/river/approvals", t / "state"
    lk, bak = t / "artifacts/river/lk2nd-forcefastboot", t / "backups/river/2026-12-12-fetch-2"
    for d in (R / "supervised-trial/ramboot-panic", R / "watchdog-module-charge-reset-300ma", R / "charge-reset", A,
              t / "bin", S / "net", t / "tests/river-charger", lk, bak):
        d.mkdir(parents=True)
    shutil.copytree(HERE, t / "tests/river-charger/charge-reset", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy(CHECK, R / "supervised-trial")
    (R / "watchdog-module-charge-reset-300ma/river_pmi632_charge_reset.ko").write_bytes(b"not a module")
    (R / f"supervised-trial/ramboot-panic/ramboot-{TRIAL}.img").write_bytes(b"not an image")
    (lk / "lk2nd-23.1-forcefastboot-msm8953.img").write_bytes(b"not lk2nd")
    (t / "artifacts/SHA256SUMS").write_text(f"{digest(b'not lk2nd')}  river/lk2nd-forcefastboot/lk2nd-23.1-forcefastboot-msm8953.img\n")
    (bak / "x").write_bytes(b"")
    (bak / "SHA256SUMS").write_text(f"{digest(b'')}  x\n")
    text = SCRIPT.read_text()
    assert "in_voltage_usb" not in text + PHONE.read_text()     # that read restarts the charger's input
    for key, data in (("mod", b"not a module"), ("img", b"not an image"), ("phone", PHONE.read_bytes())):
        text = re.sub(rf"^{key}_sum=.*$", f"{key}_sum={digest(data)}", text, flags=re.M)
    (R / "charge-reset.sh").write_text(text)
    for f in (*(t / "bin" / x for x in ("ssh", "fastboot", "paplay", "spd-say", "ip")), R / "bite-sudo.py"):
        f.write_text(FAKE)
        f.chmod(0o755)
    (t / "bin/sleep").write_text('#!/bin/sh\ncase $1 in 0.*) exec /bin/sleep 0.05 ;; *) exec /bin/sleep 0.2 ;; esac\n')
    (t / "bin/sleep").chmod(0o755)
    sums = "\n".join(re.findall(r"^\w+_sum=(\w+)$", text, re.M))
    (A / "river29-charge-reset.md").write_text(f"# x\n\nApproval: {approval}\nRehearsal: {rehearsal}\nOutcome: pending\n\n{sums}\n")
    (A / "river29-watchdog-bite.md").write_text(f"# x\n\nApproval: approved\nOutcome: {one}\n")
    (A / "river29-watchdog-cutoff.md").write_text(f"# x\n\nApproval: approved\nOutcome: {two}\n")
    (S / "boot").write_text("boot-1\n")
    (S / "release").write_text(TRIAL + "\n")
    (S / "regs").write_text(REGS)
    (S / "uptime").write_text("95\n")
    (S / "cable").touch()
    (S / "panel").touch()
    (S / "sys/module/loop").mkdir(parents=True)
    (S / "net/usbfake").touch()
    for name, body in (("preflight.ok", "boot-1\n"), ("control.txt", test_analyse.OUT), ("regs-before-boot.txt", REGS),
                       *((f"passed-{k}", "x\n") for k in before)):
        (R / "charge-reset" / name).write_text(body)
    (R / ".watchdog-wifi").write_text("192.0.2.1\n")
    return t


def environment(t, **env):
    return {**os.environ, "PATH": f"{t / 'bin'}:{os.environ['PATH']}", "FAKE": str(t / "state"), "TRIAL": TRIAL, "DAILY": DAILY,
            "NETDIR": str(t / "state/net"), "SETTLE": "0", "BACK_S": "12", **env}


def run(t, *args, **env):
    r = subprocess.run(["bash", t / "build/river-charger/charge-reset.sh", *args], capture_output=True, text=True,
                       env=environment(t, **env), stdin=subprocess.DEVNULL, timeout=120)
    f = t / "state/calls"
    calls = f.read_text() if f.exists() else ""
    f.unlink(missing_ok=True)
    return r.returncode, r.stdout + r.stderr, calls


def held(t):
    return (t / "build/river-charger/charge-reset/hold").exists()


def test_gate(root):
    n = 0
    closed = [("pending", "passed", "passed"), ("approved", "pending", "passed"), ("approved", "passed", "pending"),
              ("Approved", "passed", "passed"), ("not approved", "passed", "passed"), ("", "", ""), ("approvedish", "passed", "passed"),
              ("pending\nApproval: approved", "passed", "passed"), ("approved", "passed\nOutcome: pending", "passed"),
              ("approved", "passed", "NO CUTOFF, not passed"), ("approved", "PASSED", "passed"), ("approved", "passed", "passed", "pending")]
    for records in closed:
        t = tree(root, *records)
        for args in (["gate"], *(x for k in ("crash", "reboot", "power") for x in (["ready", k], ["go", k, "seated"]))):
            for env in ({}, {"DRY": "1", "QUIET": "1", "CONFIRM": "yes"}):
                code, text, calls = run(t, *args, **env)
                assert code and "STOPPED" in text and not calls, (records, args, text, calls)
                n += 1
    t = tree(root, before=())
    assert run(t, "gate")[0] == 0
    for args, said in ((["go", "crash"], "seated"), (["go", "report", "seated"], "kind:"), (["go", "reboot", "seated"], "crash comes first"),
                       (["go", "power", "seated"], "crash comes first"), (["go", "", "seated"], "kind:")):
        code, text, calls = run(t, *args)
        assert code and said in text and not calls, (args, text, calls)
    for name, said in (("control.txt", "no control reading"), ("hold", "a stop is open")):
        t = tree(root)
        f = t / "build/river-charger/charge-reset" / name
        f.unlink() if f.exists() else f.write_text("test\n")
        code, text, calls = run(t, "go", "crash", "seated")
        assert code and said in text and not calls, (text, calls)
    t = tree(root)
    f = t / "devices/river/approvals/river29-charge-reset.md"           # approved, but another build
    good = f.read_text()
    f.write_text(good.replace(good.split()[-1], "0" * 64))
    code, text, calls = run(t, "go", "crash", "seated")
    assert code and "does not name" in text and not calls
    f.write_text(good)
    (t / "build/river-charger/watchdog-module-charge-reset-300ma/river_pmi632_charge_reset.ko").write_bytes(b"other")
    code, text, calls = run(t, "go", "crash", "seated")
    assert code and "not the recorded one" in text and not calls
    t = tree(root, "pending", "pending", "pending")                     # recover: no approval, but CONFIRM
    code, text, calls = run(t, "recover")
    assert code == 2 and not calls
    (t / "state/regs").write_text(REGS.replace("1042: 00", "1042: 01"))
    code, text, calls = run(t, "recover", CONFIRM="yes")
    assert code == 0 and "charge enable is 00" in text and "ko recover=1" in calls and "arm=1" not in calls, text + calls
    return n


def modules_block_restarts(root):
    """Any kit's charger module stops an ordinary restart; another module does not."""
    built = sorted({p.stem for p in (REPO / "build/river-charger").glob("watchdog-module*/river_*.ko")})
    names = {"qcom_smbx", "river_pmi632_charge_reset", "river_pmi632_wdog_cutoff", "river_pmi632_wdog_bite",
             "river_pmi632_wdog_restore", "river_pmi632_watchdog", *built}
    for name in sorted(names):
        t = tree(root)
        (t / "state/sys/module" / name).mkdir()
        code, text, calls = run(t, "home", BACK_S="1")
        assert code and f"loaded: {name}" in text and "still loaded, not restarted" in text and "bite-sudo.py reboot" not in calls, (name, text)
        (t / "state/release").write_text(DAILY + "\n")
        for args in (["home", "again"], ["boot"], ["control", "seated"]):
            code, text, calls = run(t, *args, BACK_S="1")
            assert code and "charger module is" in text and "bite-sudo.py reboot" not in calls, (name, args, text)
    t = tree(root)     # only "loop" is loaded
    code, text, calls = run(t, "home")
    assert code == 0 and "bite-sudo.py reboot" in calls and calls.index(" sitting-off") < calls.index("bite-sudo.py reboot"), text


def settings_beside_1061(root, go):
    """1061 still 06 is harmless only if nothing else changed: a second changed setting keeps the serious stop."""
    float_reg = re.search(r"^1070: .*$", REGS, re.M)[0]
    t, code, text, calls = go("reboot", AFTER="1061: 14>1061: 06")
    assert code == 0 and (t / "build/river-charger/charge-reset/low-current").exists(), text
    out = t / "build/river-charger/charge-reset"
    (t / "state/regs").write_text(REGS.replace("1061: 14", "1061: 06").replace(float_reg, "1070: 50"))
    for reference in ("both", "control only", "none"):
        if reference != "both":
            (out / "regs-before-boot.txt").unlink(missing_ok=True)
        if reference == "none":
            (out / "control.txt").unlink()
        code, text, calls = run(t, "read")
        assert code == 4 and "no charging in Motorola's fastboot" in text and "1061 is still 06" not in text, (reference, text)
        assert reference != "both" or "> 1070: 50" in text, text
        assert held(t) and not (out / "low-current").exists() and "300 mA" not in (out / "hold").read_text(), reference
    # the same at the first reading after the reset
    t, code, text, calls = go("reboot", AFTER=f"1061: 14\n{float_reg}>1061: 06\n1070: 50")
    out = t / "build/river-charger/charge-reset"
    assert code == 4 and "SETTINGS DIFFER" in text and "1070" in text and held(t) and not (out / "low-current").exists(), text
    code, text, calls = run(t, "read")
    assert code == 4 and "no charging in Motorola's fastboot" in text and "> 1070: 50" in text and not (out / "low-current").exists(), text


def charging_blocks_restarts(root):
    """Charging, or current with enable 00: no restart with the cable in, and only a cable-in reading clears it."""
    flows = REGS.replace("current_now 0", "current_now 290000")
    assert flows != REGS
    for bad in (flows, flows.replace("1042: 00", "1042: 01")):
        for release, args in ((DAILY, ["boot"]), (DAILY, ["home", "again"]), (TRIAL, ["home"])):
            t = tree(root)
            out = t / "build/river-charger/charge-reset"
            (t / "state/release").write_text(release + "\n")
            (t / "state/regs").write_text(bad)
            code, text, calls = run(t, *args, BACK_S="1")
            assert code and "NOT restarted" in text and held(t) and "pull the cable out" in calls, (args, text)
            assert "bite-sudo.py reboot" not in calls and "fastboot" not in calls, (args, calls)
            assert (out / "regs-before-boot.txt").read_text() == REGS, args
        (t / "state/regs").write_text(flows)                            # the cue has pulled the cable
        (out / "hold").unlink()
        (t / "state/cable").touch()
        assert run(t, "read")[0] == 4 and held(t)
        (t / "state/regs").write_text(REGS)
        (t / "state/cable").unlink(missing_ok=True)
        code, text, calls = run(t, "read")                              # no current can flow now: no proof
        assert code == 4 and held(t) and "the cable is out" in text, text
        (t / "state/cable").touch()
        (t / "state/net/usbfake").touch()
        code, text, calls = run(t, "read")
        assert code == 0 and not held(t), text
    t = tree(root)                                                      # the record's way to "recover", by its own command only
    out = t / "build/river-charger/charge-reset"
    (t / "state/release").write_text(DAILY + "\n")
    on = flows.replace("1042: 00", "1042: 01").replace("voltage_now 3814000", "voltage_now 3900000")
    (t / "state/regs").write_text(on)
    for args, env in ((["boot"], {}), (["boot"], {}), (["boot"], {"CONFIRM": "yes"}), (["boot", "recover", "seated"], {}), (["boot", "recover"], {"CONFIRM": "yes"})):
        (t / "state/cable").touch()
        (t / "state/net/usbfake").touch()
        code, text, calls = run(t, *args, **env)                        # the stop left by the first refusal opens nothing
        assert code and "fastboot" not in calls and "bite-sudo.py reboot" not in calls, (args, env, text)
    (t / "state/cable").touch()
    (t / "state/net/usbfake").touch()
    code, text, calls = run(t, "boot", "recover", "seated", CONFIRM="yes")
    assert code == 0 and (out / "regs-before-boot.txt").read_text() == REGS, text
    t = tree(root)                                                      # without an open stop there is nothing to recover
    (t / "state/release").write_text(DAILY + "\n")
    assert run(t, "boot", "recover", "seated", CONFIRM="yes")[0]
    t = tree(root)                                                      # 1061 still 06 does not hide a current
    (t / "state/regs").write_text(flows.replace("1061: 14", "1061: 06"))
    code, text, calls = run(t, "read")
    assert code == 4 and "pull the cable out" in calls and not (t / "build/river-charger/charge-reset/low-current").exists(), text
    (t / "state/regs").write_text(REGS.replace("1061: 14", "1061: 06"))
    code, text, calls = run(t, "read")                                  # cable out: the stop is not replaced by the harmless one
    assert code == 4 and "the cable is out" in text and not (t / "build/river-charger/charge-reset/low-current").exists(), text
    for bad in (flows, flows.replace("1042: 00", "1042: 01")):          # "go" never says "nothing to do" while it may charge
        for env in ({}, {"REFUSE": "1"}):
            t = tree(root)
            (t / "state/regs").write_text(bad)
            code, text, calls = run(t, "go", "crash", "seated", **env)
            assert code and held(t) and "nothing to do" not in calls.lower() and "pull the cable out" in calls and " start " not in calls, text
    t = tree(root)                                                      # any other stop: cable out proves nothing
    (t / "build/river-charger/charge-reset/hold").write_text("settings differ after reboot\n")
    (t / "state/cable").unlink()
    assert run(t, "read")[0] == 4 and held(t)
    (t / "state/cable").touch()
    assert run(t, "read")[0] == 0 and not held(t)


def screen(root, log):
    """Step 2's numbers were taken with the screen held off: no load without that."""
    t = tree(root)
    (t / "state/panel").unlink()
    code, text, calls = run(t, "preflight")
    assert code == 0 and "sitting setup holds: panel=4/160 blocker=on" in text and (t / "state/panel").exists(), text
    assert calls.index(" sitting-on 7200") < calls.index(" sitting-check") < calls.index(" regs"), calls
    for env in ({"NOSCREEN": "1"}, {"SITBAD": "1"}):                    # the call fails, or changes nothing
        t = tree(root)
        (t / "state/panel").unlink()
        code, text, calls = run(t, "preflight", **env)
        assert code and "STOPPED" in text and " sitting-off" in calls and not (t / "build/river-charger/charge-reset/preflight.ok").exists(), text
    t = tree(root)                                                      # a later refusal undoes it
    (t / "state/regs").write_text(REGS.replace("voltage_now 3814000", "voltage_now 4030000"))
    code, text, calls = run(t, "preflight")
    assert code and "too high" in text and "the screen setup is undone" in text and not (t / "state/panel").exists(), text
    for kind in ("crash", "reboot", "power"):                           # the screen came on since the preflight
        t = tree(root)
        (t / "state/panel").unlink()
        code, text, calls = run(t, "go", kind, "seated")
        assert code and "screen is not off or its sleep blocker is gone" in text and " start " not in calls and not held(t), text
        assert "river-charge-reset-pass" not in calls
    t = tree(root)                                                      # it comes on during a pulse that ends by itself
    (t / "state/run").write_text(log("power", "plain"))
    code, text, calls = run(t, "go", "power", "seated", LIT="1")
    assert code == 1 and "ABORTED, no reset" in text and "screen is not off" in text and not held(t), text
    assert "panel=0/160" in next(t.glob("build/river-charger/charge-reset/*-power/panel-after.txt")).read_text()
    t = tree(root, "pending", "pending", "pending", before=())          # and in the rehearsal: not passed
    (t / "state/release").write_text(DAILY + "\n")
    (t / "state/run").write_text(log("report", "plain"))
    code, text, calls = run(t, "rehearse", LIT="1")
    assert code and "REHEARSAL FAILED" in text and "did not hold during the load" in text and "back on the daily kernel" in text, text


def test_runs(root, binary):
    def log(*args):
        return subprocess.run([binary, *args], check=True, capture_output=True, text=True).stdout

    def go(kind, variant="plain", **env):
        t = tree(root)
        (t / "state/run").write_text(log(kind, variant))
        return (t, *run(t, "go", kind, "seated", **env))

    runs = 0
    for kind, variant in (("crash", "plain"), ("reboot", "plain"), ("power", "key")):
        t, code, text, calls = go(kind, variant)                        # off after the reset
        assert code == 0 and "LEFT OFF after the " in text and not held(t), text
        assert "ull the cable out now" in calls and "pccue 1 " in text and "pccue 3" not in text and "done, charging was off" in calls and "ALARM" not in text, (text, calls)
        assert calls.index("river-charge-reset-pass") < calls.index(f" {kind}\n") < calls.index("ull the cable out now")
        assert ("spd-say Hold Power now" in calls) == (kind == "power")
        assert (t / f"build/river-charger/charge-reset/passed-{kind}").exists()
        assert run(t, "go", kind, "seated")[0]                          # one kind per boot
        t, code, text, calls = go(kind, variant, AFTER="1042: 00>1042: 01")     # still on
        assert code == 6 and "LEFT ON after the reset" in text and held(t), text
        assert "Keep the cable out" in text and "Plug the cable back in" not in text
        code, text, calls = run(t, "go", kind, "seated")
        assert code and "a stop is open" in text and not calls
        code, text, calls = run(t, "read")                              # still on: the stop stays
        assert code == 4 and held(t) and "ALARM" in text
        runs += 2
    # the gentle way back: an ordinary restart with the cable out, then a reading with the cable in
    def plugged(t):
        (t / "state/cable").touch()
        (t / "state/net/usbfake").touch()
        return run(t, "read")
    code, text, calls = run(t, "home", "again", CLEARS="1")
    assert code == 4 and "the cable is out" in text and held(t), text
    code, text, calls = plugged(t)
    assert code == 0 and "charging off, all settings as before" in text and not held(t), text
    # the same with a slow shutdown: a reading in the old boot does not count
    t, code, text, calls = go("reboot", AFTER="1042: 00>1042: 01")
    code, text, calls = run(t, "home", "again", CLEARS="1", SLOW="1")
    assert code == 4 and "reads ON" not in text and "the cable is out" in text, text
    assert plugged(t)[0] == 0 and not held(t)
    # an open stop: no new control reading, and a rehearsal does not clear it
    t = tree(root)
    (t / "build/river-charger/charge-reset/hold").write_text("test\n")
    (t / "state/release").write_text(DAILY + "\n")
    code, text, calls = run(t, "control", "seated")
    assert code and "a stop is open" in text and not calls, text
    (t / "state/run").write_text(log("report", "plain"))
    code, text, calls = run(t, "rehearse", DAILY="other", BACK_S="3")
    assert code and "REHEARSAL OK" in text and "did not come up" in text and held(t), text
    # the other way back: trial image, recover, home. The readings of "boot" do not become the reference
    t, code, text, calls = go("reboot", AFTER="1042: 00>1042: 01")
    assert code == 6
    (t / "state/cable").touch()
    code, text, calls = run(t, "boot", "recover", "seated", CONFIRM="yes")
    assert code == 0 and "booted" in text, text
    assert "1042: 00" in (t / "build/river-charger/charge-reset/regs-before-boot.txt").read_text()
    assert run(t, "recover", CONFIRM="yes")[0] == 0 and held(t)
    code, text, calls = run(t, "home")
    assert code == 0 and not held(t), text
    # the pulse's 300 mA setting survived the reset: an answer, no alarm; recover before the next kind
    t, code, text, calls = go("crash", AFTER="1061: 14>1061: 06")
    assert code == 0 and "LEFT OFF" in text and held(t) and "ALARM" not in text and "Plug the cable back in" in calls, text
    assert (t / "build/river-charger/charge-reset/passed-crash").read_text().startswith("20")
    code, text, calls = run(t, "go", "reboot", "seated")
    assert code and "a stop is open" in text and not calls
    code, text, calls = run(t, "read")
    assert code == 4 and "1061 is still 06" in text and "ALARM" not in text and held(t), text
    (t / "state/cable").touch()
    assert run(t, "boot")[0] == 0
    code, text, calls = run(t, "recover", CONFIRM="yes")
    assert code == 0 and "charge current setting 14" in text, text
    assert run(t, "read")[0] == 0 and not held(t)
    code, text, calls = run(t, "preflight")
    assert code == 0 and "preflight passed" in text, text
    # charge enable left on and the setting kept: still the alarm
    t, code, text, calls = go("reboot", AFTER="1042: 00\n1051: 2d\n1061: 14>1042: 01\n1051: 2d\n1061: 06")
    assert code == 6 and held(t) and "Keep the cable out" in text and "Plug the cable back in" not in text, text
    # boot only from the daily kernel; no restart with a charger module loaded
    t = tree(root)
    code, text, calls = run(t, "boot")
    assert code and "boot starts from" in text and "reboot" not in calls, text + calls
    modules_block_restarts(root)
    settings_beside_1061(root, go)
    screen(root, log)
    charging_blocks_restarts(root)
    # the start-up load has to be over: 90 s after boot, then a battery inside the window
    t = tree(root)
    (t / "state/uptime").write_text("30\n")
    (t / "bin/sleep").write_text(f'#!/bin/sh\necho "$1" >> {t}/slept\nexec /bin/sleep 0.05\n')
    assert run(t, "preflight")[0] == 0 and "60" in (t / "slept").read_text().split()
    for volts, said in ((4030000, "too high"), (3790000, "too low")):
        (t / "state/regs").write_text(REGS.replace("voltage_now 3814000", f"voltage_now {volts}"))
        code, text, calls = run(t, "preflight")
        assert code and said in text, text
    # a charging or loaded battery is judged by its resting voltage
    for volts, amps, good in ((3850000, 290000, False), (3890000, 290000, False), (3790000, -208000, True)):
        t = tree(root)
        (t / "state/release").write_text(DAILY + "\n")
        (t / "state/regs").write_text(REGS.replace("voltage_now 3814000", f"voltage_now {volts}").replace("current_now 0", f"current_now {amps}"))
        code, text, calls = run(t, "boot")
        assert (code == 0) == good, (volts, amps, text)
    runs += 16
    # a limit changed by the reset
    t, code, text, calls = go("reboot", AFTER="1061: 14>1061: 28")
    assert code == 4 and "SETTINGS DIFFER" in text and held(t) and "Keep the cable out" in text, text
    assert run(t, "read")[0] == 4 and held(t)
    # the cable is not pulled: no pass, and the PC says it again
    t, code, text, calls = go("reboot", STUBBORN="1")
    assert code == 1 and "the cable was in" in text and "The cable is still in" in calls and not held(t), text
    assert not (t / "build/river-charger/charge-reset/passed-reboot").read_text().startswith("20")
    # registers unreadable, or the phone never comes back
    t, code, text, calls = go("reboot", UNREAD="1")
    assert code == 3 and "registers were not read" in text and held(t), text
    t, code, text, calls = go("reboot", AWAY="9999", BACK_S="3")
    assert code == 3 and "did not come back" in text and held(t) and "Keep the cable out" in text, text
    # the phone hangs during the pulse: the cue comes without waiting for anybody's answer
    t, code, text, calls = go("power", "key", HALF="1")
    assert "Let go of Power and pull the cable out now" in calls and "no kernel line for 3 s" in text and code == 1, text
    # the kernel log stops, the phone still answers once, and resets a moment later
    t, code, text, calls = go("reboot", DELAY="4")
    assert code == 0 and "LEFT OFF" in text, text
    # no reset: the module ends the pulse
    t, code, text, calls = go("power")
    assert code == 1 and "ABORTED, no reset" in text and "Let go of Power" in calls and "ull the cable" not in calls and not held(t), text
    t, code, text, calls = go("power", "stuck")
    assert code == 4 and "ALARM: charging off is not verified" in text and held(t), text
    # the answer to the start is lost; the phone refuses
    t, code, text, calls = go("crash", LOST="1")
    assert code and "ALARM: no answer to the start" in text and held(t) and "Keep the cable out" in text, text
    t, code, text, calls = go("crash", REFUSE="1")
    assert code and "the load did not start" in text and "ALARM" not in text and not held(t), text
    # charging found on before the load: nothing is loaded
    t = tree(root)
    (t / "state/regs").write_text(REGS.replace("1042: 00", "1042: 01"))
    code, text, calls = run(t, "go", "crash", "seated")
    assert code and "ALARM: the charger is on" in text and " start " not in calls and held(t), text
    # the PC script is ended during the pulse: it says to pull the cable, and the stop stays open
    t = tree(root)
    (t / "state/run").write_text(log("power", "key"))
    with open(t / "killed", "w") as f:
        p = subprocess.Popen(["bash", t / "build/river-charger/charge-reset.sh", "go", "power", "seated"], env=environment(t, HALF="1"),
                             stdin=subprocess.DEVNULL, stdout=f, stderr=f, start_new_session=True)
        for _ in range(600):
            if any("charging on" in k.read_text() for k in t.glob("build/river-charger/charge-reset/*/kmsg-wifi.txt")):
                break
            time.sleep(0.05)
        os.killpg(p.pid, signal.SIGTERM)
        p.wait(30)
        time.sleep(3)
    assert "ALARM: the PC script was stopped" in (t / "killed").read_text() and held(t), (t / "killed").read_text()
    runs += 18 + 8

    # no approval: control and the rehearsal work, and neither arms
    t = tree(root, "pending", "pending", "pending", before=())
    (t / "state/release").write_text(DAILY + "\n")
    (t / "build/river-charger/charge-reset/control.txt").unlink()
    code, text, calls = run(t, "control", "seated", SLOW="1")
    assert code == 0 and "control reading saved" in text and "1310: 00" in (t / "build/river-charger/charge-reset/control.txt").read_text(), text
    assert "insmod" not in calls and " start " not in calls
    (t / "state/run").write_text(log("report", "plain"))
    code, text, calls = run(t, "rehearse")
    assert code == 0 and "REHEARSAL PASSED" in text and "REHEARSAL OK" in text, text
    assert re.findall(r" start \S+ (\w+)", calls) == ["report"] and "pass" not in calls and not held(t)
    # the rehearsal goes through the whole screen setup: off, checked before and after the load, on again
    steps = re.findall(r"sitting-(on|check|off)| (start) | (regs)$|bite-sudo.py (reboot)$", calls, re.M)
    steps = [next(filter(None, x)) for x in steps]
    assert [x for x in steps if x != "regs"] == ["on", "check", "check", "check", "start", "check", "off", "reboot"], steps
    assert text.count("sitting setup holds: panel=4/160 blocker=on") == 4 and not (t / "state/panel").exists()
    assert not any(x in calls for x in ("paplay", "fastboot flash", "fastboot erase", "set_active"))
    return runs + 2


def screen_commands(t, shell, phone):
    """The real sitting-on, -check and -off with a made-up session, systemd and backlight."""
    if shell != ["dash"]:     # busybox would run its own sleep; the text is the same
        return
    light, unit = t / "sys/class/backlight/panel", t / "unit"
    light.mkdir(parents=True)
    (light / "brightness").write_text("160\n")
    (light / "bl_power").write_text("0\n")
    fakes = {"systemd-run": f'echo "$@" > {unit}', "systemctl": f'case $1 in stop) rm -f {unit} ;; is-active) test -e {unit} ;; esac',
             "systemd-inhibit": f'cat {unit}', "sleep": "exit 0",
             "runuser": f'for x; do :; done; [ ! -e {t}/nosession ] || exit 1; [ -e {t}/stuck ] || echo $((x == 3 ? 4 : 0)) > {light}/bl_power'}
    kept = (t / "bin/systemd-run").read_text()
    for name, body in fakes.items():
        (t / "bin" / name).write_text(f"#!/bin/sh\n{body}\n")
        (t / "bin" / name).chmod(0o755)
    assert phone("sitting-check") == 1 and phone("sitting-on") == 2 and phone("sitting-on", "1h") == 2 and not unit.exists()
    assert phone("sitting-on", "7200") == 0 and "--what=idle:sleep" in unit.read_text() and "RuntimeMaxSec=7230" in unit.read_text()
    assert phone("sitting-check", out=True) == "panel=4/160 blocker=on\n" and phone("sitting-check") == 0
    (light / "bl_power").write_text("0\n")                              # a key press lit it
    assert phone("sitting-check") == 1
    (light / "bl_power").write_text("4\n")
    unit.unlink()                                                       # the blocker ran out
    assert phone("sitting-check") == 1
    assert phone("sitting-on", "60") == 0 and phone("sitting-off") == 0 and not unit.exists() and (light / "bl_power").read_text() == "0\n"
    (t / "stuck").touch()                                               # the call works but the screen stays on
    assert phone("sitting-on", "60") == 0 and phone("sitting-check") == 1
    (t / "nosession").touch()                                           # no session: no blocker is left behind
    assert phone("sitting-on", "60") == 1 and not unit.exists()
    shutil.rmtree(light)                                                # no backlight at all is not "off"
    assert phone("sitting-check") == 1
    for name in fakes:
        (t / "bin" / name).unlink()
    (t / "bin/systemd-run").write_text(kept)
    (t / "bin/systemd-run").chmod(0o755)


def test_phone(root):
    t = Path(tempfile.mkdtemp(dir=root))
    for d in ("tmp", "run", "dev", "proc/sys/kernel/random", "sys/module", "sys/kernel/debug/regmap/0-02", "sys/fs/pstore",
              "var/lib/systemd/pstore", "sys/class/power_supply/qcom-qg", "bin"):
        (t / d).mkdir(parents=True)
    (t / "proc/sys/kernel/random/boot_id").write_text("boot-1\n")
    (t / "proc/uptime").write_text("41.20 100.0\n")
    (t / "sys/kernel/debug/regmap/0-02/registers").write_text("".join(f"{a:04x}: {a % 251:02x}\n" for a in range(0x1700)))
    (t / "bin/systemd-run").write_text(f'#!/bin/sh\necho "$@" >> {t}/started\n')
    (t / "bin/insmod").write_text(f'#!/bin/sh\necho "$@ panic=$(cat {t}/proc/sys/kernel/panic)" >> {t}/insmod\n')
    (t / "bin/sync").write_text(f'#!/bin/sh\necho sync >> {t}/insmod\n')
    for f in (t / "bin").iterdir():
        f.chmod(0o755)
    env = {**os.environ, "PATH": f"{t / 'bin'}:{os.environ['PATH']}", "RIVER_ROOT": str(t)}
    shells = [s for s in (["dash"], ["busybox", "ash"]) if shutil.which(s[0])]
    assert shells
    for shell in shells:
        def phone(*args, out=False):
            r = subprocess.run([*shell, str(PHONE), *args], env=env, capture_output=True, text=True, timeout=30)
            return r.stdout if out else r.returncode
        ticket, started = t / "tmp/river-charge-reset-pass", t / "started"
        (t / "proc/sys/kernel/panic").write_text("10\n")
        for text, oops in ((None, 1), ("ID crash boot-0", 1), ("OTHER crash boot-1", 1), ("ID reboot boot-1", 1), ("", 1), ("ID crash boot-1", 0)):
            (t / "proc/sys/kernel/panic_on_oops").write_text(f"{oops}\n")
            if text is not None:
                ticket.write_text(text + "\n")
            assert phone("start", "ID", "crash") and not started.exists() and not ticket.exists(), (shell, text, oops)
        assert phone("start", "ID", "bite") == 2 and phone("start", "ID") == 2
        (t / "proc/sys/kernel/panic_on_oops").write_text("1\n")
        for kind in ("crash", "reboot", "power"):
            ticket.write_text(f"ID {kind} boot-1\n")
            assert phone("start", "ID", kind) == 0 and started.read_text().rstrip().endswith(f"load ID {kind}")
            started.unlink()
            assert phone("start", "ID", kind) and not started.exists()              # the pass works once
            assert phone("load", "ID", "crash" if kind != "crash" else "power")     # and only for its kind
            assert phone("load", "ID", kind) and not (t / "insmod").exists()        # a refused load used it up
        if shell == ["dash"]:     # busybox would run its own insmod, not the made-up one
            ticket.write_text("ID crash boot-1\n")
            assert phone("start", "ID", "crash") == 0 and phone("load", "ID", "crash") == 0
            assert (t / "insmod").read_text().split("\n")[:2] == ["sync", f"{t}/tmp/river_pmi632_charge_reset.ko arm=1 kind=crash panic=-1"]
            assert (t / "proc/sys/kernel/panic").read_text() == "10\n"
            (t / "insmod").unlink()
            started.unlink()
            assert phone("start", "ID", "report") == 0 and phone("load", "ID", "report") == 0
            assert (t / "insmod").read_text() == f"{t}/tmp/river_pmi632_charge_reset.ko panic=10\n"
            (t / "insmod").unlink()
            started.unlink()
        screen_commands(t, shell, phone)
        regs = phone("regs", out=True)
        assert "1042: %02x\n" % (0x1042 % 251) in regs and "1653: %02x\n" % (0x1653 % 251) in regs and "uptime 41.20\n" in regs and "usb" not in regs
        pon = phone("pon", out=True).splitlines()
        assert len(pon) == 16 and pon[0] == "0-00 0808: ??" and pon[8] == "0-02 0808: %02x" % (0x808 % 251)
        (t / "sys/fs/pstore/dmesg-ramoops-0").write_text("<6>[1.0] secret\n<6>[2.0] river-charge-reset-run ID start kind=crash\n<6>[3.0] river reset: charging on\n")
        (t / "var/lib/systemd/pstore/old").write_text("river-charge-reset-run ID2 start\nriver reset: old\n")
        assert phone("pstore", "ID", out=True) == "file dmesg-ramoops-0\nriver-charge-reset-run ID start kind=crash\nriver reset: charging on\n"
    return len(shells)


def main():
    if not SCRIPT.exists() or not CHECK.exists():
        print("SKIP: build/river-charger/charge-reset.sh is not in this tree")
        return
    with tempfile.TemporaryDirectory() as root:
        shells = test_phone(root)
        refused = test_gate(root)
        runs = test_runs(root, test_reset.build(root))
    print(f"PASS: charge-reset scripts: {refused} refusals without contact, pass used once ({shells} shells), "
          f"{runs} runs with a made-up phone")


if __name__ == "__main__":
    main()
