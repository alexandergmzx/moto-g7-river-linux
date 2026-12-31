#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""session.sh of the fast charge with made-up commands: the order of the steps, never an unload at a wall charger, and PC charging paused before and after."""
import importlib.util
from pathlib import Path
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("steps_session", HERE.parent / "river-x18-steps/test_session.py")
steps = importlib.util.module_from_spec(spec)
spec.loader.exec_module(steps)
KIT = HERE.parents[1] / "build/river-dell-fast"
steps.KIT = KIT
OLD = "sleep() { tick=$((tick + 1));"
assert steps.HOOKS.count(OLD) == 1
steps.HOOKS = steps.HOOKS.replace(OLD, 'echo "1000.00 1.0" > "$R/proc/uptime"\n' + OLD + ' echo "$((1000 + tick * ${SPEED:-1})).00 1.0" > "$R/proc/uptime";')
steps.HOOKS = steps.HOOKS.replace("return ${RC:-0} ;; esac; }", 'case $1 in run-pc) return ${RCPC:-0} ;; dry-pc) return ${RCDRY:-0} ;; esac; return ${RC:-0} ;; esac; }')
PAUSED = "var/lib/river-charge/stopped"
steps.HOOKS = steps.HOOKS.replace("case $1 in pc | pcodd) echo", "case $1 in pc | pcodd | stale) echo").replace(" ocp) regs", " ocp | stale) regs").replace("in range(0x1400)", "in range(0x1700)")
GO = ("go", "run", "3000", "60", "2400", "1200", "300")
RUN = "phone run 3000 60 2400 1200 300 steps-run"
TRY = ("go", "rehearse", "3000", "30", "2400", "1200", "300")


def session(sh, plan="", args=GO, files=(PAUSED,), **kw):
    return steps.session(sh, plan, args, files=files, **kw)


def main():
    n = 0
    for sh in (["busybox", "ash"], ["dash"]):
        good = "3:none 8:ocp 60:none"
        rc, calls, log = session(sh, good)
        assert rc == 0 and calls == ["phone sensors", "river-charging off", "insmod with pc", "plug none", "plug ocp", RUN, "plug none", "rmmod with none"] and "stays paused" in log, (calls, log)
        rc, calls, log = session(sh, good, RC="1")                                      # a charge that ended early: the same way out
        assert rc == 1 and calls[-1] == "rmmod with none" and "stays paused" in log, (calls, log)
        rc, calls, log = session(sh, "3:none 8:ocp 60:none 62:pc")                      # from the charger straight into the PC
        assert rc == 0 and calls[-1] == "rmmod with pc" and "stays paused" in log, (calls, log)
        rc, calls, log = session(sh, "3:none 8:ocp")                                    # never pulled: the driver stays
        assert rc == 4 and not any("rmmod" in c for c in calls) and "never pulled" in log, (calls, log)
        rc, calls, log = session(sh, "3000:none 3005:ocp 3100:none")                    # 50 min until he comes
        assert rc == 0 and calls.count(RUN) == 1, (calls, log)
        rc, calls, log = session(sh, "5000:none")                                       # nobody comes: out at the PC after 60 min by the clock
        assert rc == 1 and RUN not in calls and calls[-1] == "rmmod with pc" and "stays paused" in log, (calls, log)
        rc, calls, log = session(sh, "2000:none 2005:ocp 2100:none", SPEED="2")         # the clock counts, not the looks
        assert rc == 1 and RUN not in calls, (calls, log)
        n += 7
        for kw, words in (({"files": ()}, "pause PC charging first"), ({"ce": "01"}, "charge enable must be off"), ({"start": "ocp"}, "begin with the PC"), ({"start": "wall"}, "begin with the PC"), ({"start": "none"}, "begin with the PC"),
                          ({"kernel": "7.1.3-riverX20"}, "not on riverX18"), ({"ko": False}, "not the recorded"), ({"files": (PAUSED, "var/lib/river-charge/fault")}, "a fault"), ({"volts": "3961000"}, "to begin between"),
                          ({"volts": "3549000"}, "to begin between"), ({"temp": "410"}, "too warm"), ({"temp": "140"}, "too cold"), ({"volts": ""}, "does not read"), ({"SWAP": "ocp"}, "did not stay in")):
            rc, calls, log = session(sh, **kw)
            assert rc == 1 and words in log and not any("insmod" in c or "charging off" in c for c in calls), (kw, calls, log)
            n += 1
        rc, calls, log = session(sh, good, volts="3560000", temp="390")
        assert rc == 0, log
        for kw in ({"NOLOAD": "1"}, {"NOARM": "1"}):
            rc, calls, log = session(sh, **kw)
            assert rc == 1 and not any("phone run" in c for c in calls), (kw, calls, log)
        for bad, late in (("over-voltage at the input, 1310 18", 0), ("Quick Charge is on, 1362 0c", 0), ("not the expected charger, 1308 28", 20)):
            rc, calls, log = session(sh, f"3:none 8:ocp {8 + late + 6}:none", BAD=bad)
            assert rc == 1 and f"accepted: NO: {bad}" in log and "PULL THE CABLE" in log and calls[-2:] == ["plug none", "rmmod with none"] and RUN not in calls, (bad, calls, log)
        for state in "configured", "addressed", "default":                              # a PC port that reads 02 and is slow to answer
            rc, calls, log = session(sh, "3:ocp 60:none 65:pc", BAD=f"a PC may be on the data lines ({state}), 1308 02", SPEED="60")
            assert "accepted" in log and rc == 1 and RUN not in calls, (calls, log)
        n += 9
        # the rehearsal: everything at the PC, no hands
        rc, calls, log = session(sh, args=TRY)
        assert rc == 0 and calls == ["phone sensors", "river-charging off", "insmod with pc", "phone dry-pc 3000 30 30 50 15 rehearse-dry", "phone run-pc 3000 30 100 50 15 rehearse-run", "rmmod with pc"], (calls, log)
        assert "PULL" not in log and "stays paused" in log and "within 20 s" in log, log
        rc, calls, log = session(sh, args=TRY, RCDRY="1")
        assert rc == 1 and not any("run-pc" in c for c in calls) and calls[-1] == "rmmod with pc", (calls, log)
        rc, calls, log = session(sh, args=TRY, RCPC="4")
        assert rc == 4 and calls[-1] == "rmmod with pc", (calls, log)
        rc, calls, log = session(sh, good)
        assert not any("-pc " in c for c in calls)                                      # never in the real one
        n += 4
        # the way back
        assert session(sh, args=("back",), start="ocp")[0] == 1 and session(sh, args=("back",), start="wall")[0] == 1
        for start in "none", "pc":
            rc, calls, log = session(sh, args=("back",), start=start)
            assert rc == 0 and "stays paused" in log and not any("charging on" in c for c in calls), (calls, log)
            rc, calls, log = session(sh, args=("back",), start=start, LEFT="1")          # high limits left over: this driver in and out
            assert rc == 0 and calls == [f"insmod with {start}", f"rmmod with {start}"] and "high limits left over" in log, (calls, log)
            rc, calls, log = session(sh, args=("back",), start=start, LEFT="1", HARD="1")
            assert rc == 1 and "STILL THERE" in log, (calls, log)
            rc, calls, log = session(sh, args=("back",), start=start, ce="01")
            assert rc == 4 and calls == ["river-charge-off "], (calls, log)
        rc, calls, log = session(sh, "3:none 8:ocp 60:stale", start="pc")               # the data side still says PC, the registers say the Dell: no unload
        assert rc == 4 and not any("rmmod" in c for c in calls), (calls, log)
        n += 1
        assert session(sh, args=("go", "run", "2500", "120", "1800", "600", "300"))[0] == 2 and session(sh, args=("go", "charge"))[0] == 2 and session(sh, args=())[0] == 2
        n += 13
    print(f"OK: {n} tests of the session of the fast charge")


if __name__ == "__main__":
    if not (KIT / "session.sh").exists():
        sys.exit(print("skipped: the kit is not part of the repository"))
    main()
