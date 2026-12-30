#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""session.sh with made-up commands: the order of the steps, and never an unload while a charger is connected."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile

KIT = Path(__file__).resolve().parents[2] / "build/riverX18-steps"
HOOKS = r'''
R=$RIVER_ROOT
note() { echo "$*" >> "$R/calls"; }
regs() { "$PY" -IS -c 'import sys; r=dict(a.split("=") for a in sys.argv[2:]); open(sys.argv[1],"w").write("".join("%04x: %s\n" % (a, r.get("%04x" % a, "00")) for a in range(0x1400)))' "$MAP" "$@"; }
plug() { mkdir -p "$R/sys/class/udc/x"; case $1 in pc | pcodd) echo configured ;; *) echo "not attached" ;; esac > "$R/sys/class/udc/x/state"
	case $1 in pcodd) regs 1310=10 1308=02 1042=$CE ;; ocp) regs 1310=10 1308=02 1506=02 1042=$CE ;; pc) regs 1310=10 1308=01 1042=$CE ;; wall) regs 1310=10 1308=08 1042=$CE ;; none) regs 1310=00 1042=$CE ;; esac; [ -z "${LEFT:-}" ] || sed -i "s/^1061: .*/1061: 3c/; s/^1370: .*/1370: 3c/" "$MAP"; echo "$1" > "$R/plug"; }
tick=0
sleep() { tick=$((tick + 1)); for e in $PLAN; do [ "${e%%:*}" != $tick ] || { note "plug ${e#*:}"; plug "${e#*:}"; }; done; }
insmod() { note "insmod with $(cat "$R/plug")"; case " $* " in *" river_current_max_ma="*) ;; *) note "NO MAX" ;; esac; LEFT=; [ -z "${NOLOAD:-}" ] || return 1; mkdir -p "$R/sys/module/qcom_smbx"; [ -n "${NOARM:-}" ] || : > "$R/sys/class/power_supply/pmi632-charger/device/river_confirm"; }
rmmod() { [ -z "${LEFT:-}" ] && [ -z "${HARD:-}" ] && plug "$(cat "$R/plug")";  note "rmmod with $(cat "$R/plug")"; rmdir "$R/sys/module/qcom_smbx"; }
sh() { shift; note "phone $*"; case $1 in sensors) [ -z "${SWAP:-}" ] || plug "$SWAP"; echo ok ;; wall) case $(cat "$R/plug") in wall | ocp) [ -z "${BAD:-}" ] || { echo "NO: $BAD"; return 1; }; echo "wall charger" ;; pc) echo "NO: not the expected charger, 1308 01"; return 1 ;; pcodd) echo "NO: a PC may be on the data lines (configured), 1308 02"; return 1 ;; *) echo "NO: the cable is out"; return 1 ;; esac ;; *) echo "ended X" > "$R/tmp/x18-ceiling.log"; return ${RC:-0} ;; esac; }
'''


def session(shell, plan="", args=("go", "run", "2000", "120", "1800", "600", "300"), start="pc", files=(), kernel="7.1.3-riverX18", ko=True, volts="3850000", amps="0", temp="250", ce="00", **env):
    with tempfile.TemporaryDirectory(dir="/dev/shm" if os.access("/dev/shm", os.W_OK) else None) as d:
        root = Path(d)
        for x in ("tmp", "dev", "proc/sys/kernel", "sys/module", "sys/class/power_supply/qcom-qg", "sys/kernel/debug/regmap/0-02", "sys/class/power_supply/pmi632-charger/device", "usr/local/sbin",
                  "usr/lib/modules/7.1.3-riverX18/kernel/drivers/power/supply", "var/lib/river-charge", "var/lib/river-charging"):
            (root / x).mkdir(parents=True)
        (root / "proc/sys/kernel/osrelease").write_text(kernel + "\n")
        (root / "sys/class/power_supply/qcom-qg/voltage_now").write_text(volts + "\n")
        (root / "sys/class/power_supply/qcom-qg/current_now").write_text(amps + "\n")
        (root / "sys/class/power_supply/qcom-qg/temp").write_text(temp + "\n")
        for f in files:
            (root / f).write_text("x\n")
        (root / "usr/lib/modules/7.1.3-riverX18/kernel/drivers/power/supply/qcom_smbx.ko").write_text("driver")
        text = (KIT / "session.sh").read_text()
        (root / "qcom_smbx.ko").write_text("driver")
        real = hashlib.sha256((KIT / "qcom_smbx.ko").read_bytes()).hexdigest()
        assert text.count(real) == 1 and text.count("\ncase ${1:-} in\ngo)") == 1
        assert text.count("-lt 7200 ]") == 1
        text = text.replace("-lt 7200 ]", "-lt 200 ]")          # the wait for the pull, shorter
        text = text.replace(real, hashlib.sha256(b"driver" if ko else b"other").hexdigest())
        text = text.replace("\ncase ${1:-} in\ngo)", "\n" + HOOKS + f"\nplug {start}\ncase ${{1:-}} in\ngo)")
        (root / "session.sh").write_text(text)
        for name in ("river-charging", "river-charge-driver", "river-charge-off"):
            p = root / "usr/local/sbin" / name
            p.write_text(f'#!/bin/sh\necho "{name} $*" >> "$RIVER_ROOT/calls"\n')
            p.chmod(0o755)
        r = subprocess.run([*shell, str(root / "session.sh"), *args], env={**os.environ, "RIVER_ROOT": d, "PY": sys.executable, "PLAN": plan, "CE": ce, **env}, capture_output=True, text=True, timeout=300)
        calls = (root / "calls").read_text() if (root / "calls").exists() else ""
        log = (root / "tmp/river-wall300.log").read_text() if (root / "tmp/river-wall300.log").exists() else ""
        return r.returncode, [c for c in calls.splitlines() if c != "phone wall"], log + r.stdout + r.stderr


def main():
    n = 0
    for sh in (["busybox", "ash"], ["dash"]):
        good = "3:none 8:wall 60:none"
        rc, calls, log = session(sh, good)
        assert rc == 0 and calls == ["phone sensors", "river-charging off", "insmod with pc", "plug none", "plug wall", "phone run 2000 120 1800 600 300 steps-run", "plug none", "rmmod with none", "river-charging on"], (calls, log)
        rc, calls, log = session(sh, good, RC="1")
        assert rc == 1 and calls[-1] == "rmmod with none" and "stays off" in log, (calls, log)
        rc, calls, log = session(sh, "3:none 8:wall 60:none 62:wall 90:none")          # a loose cable: not out until 5 looks in a row
        assert rc == 0 and calls[-5:] == ["plug none", "plug wall", "plug none", "rmmod with none", "river-charging on"], (calls, log)
        for swap in "wall", "ocp", "none":                                             # changed while the sensors are read: River's driver stays in
            rc, calls, log = session(sh, SWAP=swap)
            assert rc == 1 and "did not stay in" in log and calls == ["phone sensors"], (calls, log)
            n += 1
        rc, calls, log = session(sh, "3:none 8:wall 20:none 25:wall 90:none")          # not 30 looks in a row at first
        assert rc == 0 and calls.count("phone run 2000 120 1800 600 300 steps-run") == 1, (calls, log)
        rc, calls, log = session(sh, "700:none")                                        # never changed to the charger
        assert rc == 1 and not any("phone run" in c for c in calls) and calls[-1] == "rmmod with none", (calls, log)
        rc, calls, log = session(sh, "3:none 8:wall")                                   # never pulled: the driver stays
        assert rc == 4 and not any("rmmod" in c or c.endswith(" on") for c in calls) and "never pulled" in log, (calls, log)
        for kw, words in (({"start": "wall"}, "begin with the PC"), ({"start": "none"}, "begin with the PC"), ({"start": "ocp"}, "begin with the PC"), ({"kernel": "7.1.3-riverX12"}, "not on riverX18"), ({"ko": False}, "not the recorded"),
                          ({"files": ["var/lib/river-charge/fault"]}, "a fault"), ({"files": ["var/lib/river-charging/off"]}, "is not on"),
                          ({"volts": "3921000"}, "to begin between"), ({"volts": "3900000", "amps": "290000"}, "to begin between"), ({"amps": ""}, "does not read"), ({"temp": "290"}, "too warm"), ({"temp": "160"}, "too cold"), ({"volts": "3799000"}, "to begin between"), ({"volts": ""}, "does not read")):
            rc, calls, log = session(sh, **kw)
            assert rc == 1 and words in log and not any("insmod" in c or "off" in c for c in calls), (kw, calls, log)
            n += 1
        rc, calls, log = session(sh, good, volts="4010000", amps="290000")             # 3.894 V at rest, read during a charge
        assert rc == 0 and calls[-1] == "river-charging on", (calls, log)
        n += 1
        for kw in ({"NOLOAD": "1"}, {"NOARM": "1"}):
            rc, calls, log = session(sh, "40:none", **kw)
            assert rc == 1 and not any("phone run" in c or c.endswith(" on") for c in calls), (kw, calls, log)
            n += 1
        for bad, late in (("over-voltage at the input, 1310 18", 0), ("Quick Charge is on, 1362 0c", 0), ("not the expected charger, 1308 28", 20), ("the charger is not identified, 1307 00", 20), ("the charger's registers do not read", 20), ("a PC may be on the data lines (default), 1308 02", 20)):
            rc, calls, log = session(sh, f"3:none 8:wall {8 + late + 6}:none", BAD=bad)          # called before the cable goes, so within late + 5 s
            assert rc == 1 and f"accepted: NO: {bad}" in log and "PULL THE CABLE" in log and calls[-2:] == ["plug none", "rmmod with none"] and not any("phone run" in c for c in calls), (bad, calls, log)
            assert "never pulled" not in log and log.index("waiting: NO: " + bad) < log.index("PULL THE CABLE"), log
            n += 1
        rc, calls, log = session(sh, "100:none 105:wall 160:none")                      # the PC cable left in for a long time is no trouble
        assert rc == 0 and calls.count("phone run 2000 120 1800 600 300 steps-run") == 1, (calls, log)
        n += 1
        rc, calls, log = session(sh, "100:none 105:ocp 160:none", start="pcodd")        # a PC port that reads 02, for a long time, then the borrowed charger
        assert rc == 0 and calls.count("phone run 2000 120 1800 600 300 steps-run") == 1 and calls[-2:] == ["rmmod with none", "river-charging on"], (calls, log)
        n += 1
        assert session(sh, args=("back",), start="ocp")[0] == 1
        assert session(sh, args=("back",), start="wall")[0] == 1 and session(sh, args=("back",), start="none")[0] == 0
        assert session(sh, args=("go", "run", "2500", "120", "1800", "600", "300"))[0] == 2 and session(sh, args=("go", "charge"))[0] == 2 and session(sh, args=())[0] == 2
        for start in "wall", "pc", "none":          # charge enable stuck on: never "river-charge-driver out", which may unload at the charger
            rc, calls, log = session(sh, args=("back",), start=start, ce="01")
            assert rc == (4 if start == "none" else 1) and calls == ["river-charge-off "] * (start == "none"), (start, calls, log)
        n += 13
        # after a crash at a high step: this driver in and out with the cable out, then River's own charging
        rc, calls, log = session(sh, args=("back",), start="none", LEFT="1")
        assert rc == 0 and calls == ["insmod with none", "rmmod with none", "river-charging on"] and "high limits left over" in log, (calls, log)
        rc, calls, log = session(sh, args=("back",), start="none", LEFT="1", HARD="1")
        assert rc == 1 and "river-charging on" not in calls and "STILL THERE" in log, (calls, log)
        rc, calls, log = session(sh, args=("back",), start="none", LEFT="1", ko=False)
        assert rc == 1 and not calls and "STILL THERE" in log, (calls, log)
        rc, calls, log = session(sh, args=("back",), start="ocp", LEFT="1")
        assert rc == 1 and not calls, (calls, log)
        n += 4
    print(f"OK: {n} tests of the session of the charge in steps")


if __name__ == "__main__":
    if not (KIT / "session.sh").exists():
        sys.exit(print("skipped: the kit is not part of the repository"))
    main()
