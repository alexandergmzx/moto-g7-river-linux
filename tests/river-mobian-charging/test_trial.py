#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""build/mobian-charging/phone/trial.sh in dash with GNU tools: equal to Nura's trial but for the sleep and whom it kills, and its verdict on a made-up phone
where one thing at a time goes wrong. The units themselves are tested in tests/river-x15-charging."""
import difflib
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[2]
NURA = REPO / "build/riverX15-charging/phone/trial.sh"
TRIAL = Path(os.environ.get("MOBC_TRIAL", REPO / "build/mobian-charging/phone/trial.sh"))
# One program for systemctl, river-charging, river-charge and sleep. "nap" is the only clock: what happens later happens there
WORLD = '''#!/usr/bin/env python3
import json, os, sys
r = os.environ["RIVER_ROOT"]; me = os.path.basename(sys.argv[0]); a = sys.argv[1:]
w = json.load(open(r + "/world"))
def put(path, text): os.makedirs(os.path.dirname(r + path), exist_ok=True); open(r + path, "w").write(text)
def gone(path):
    if os.path.exists(r + path): os.remove(r + path)
rc = 0
if me == "nap":
    if w["fault_in"]:
        w["fault_in"] -= 1
        if not w["fault_in"]: put("/var/lib/river-charge/fault", "the last charge did not end in an orderly way\\n")
    elif w["units"] and not os.path.exists(r + "/var/lib/river-charge/fault") and "no_charge" not in w["wrong"]: w["on"] = 1
    if w["naps"] == w["somebody"]: put("/var/lib/river-charging/off", "off\\n")
    w["naps"] += 1
elif me == "systemctl" and a[0] == "is-active": rc = 0 if w["units"] else 3
elif me == "systemctl" and a[0] == "kill":
    guard = "guard" in a[-1]
    # As seen with systemd 257: a kill of the whole unit also kills its ExecStopPost, so nothing switches off
    if "--kill-whom=main" in a and ("guard_lives" if guard else "stays_on") not in w["wrong"]: w["on"] = 0
    if guard: w["units"] = 0
    elif "no_fault" not in w["wrong"]: w["fault_in"] = 3
    else: w["units"] = 0
elif me == "river-charging" and a[0] == "kit-on":
    if os.path.exists(r + "/var/lib/river-charge/fault") and "ignores_fault" not in w["wrong"]: rc = 1
    else: w["units"] = 1; gone("/var/lib/river-charging/off"); gone("/var/lib/river-charge/fault"); os.makedirs(r + "/sys/module/qcom_smbx", exist_ok=True)
elif me == "river-charging" and a[0] == "kit-off":
    w["units"] = w["on"] = 0; put("/var/lib/river-charging/off", "trial\\n")
    if os.path.isdir(r + "/sys/module/qcom_smbx") and "driver_stays" not in w["wrong"]: os.rmdir(r + "/sys/module/qcom_smbx")
elif me == "river-charge" and a == ["faults", "clear"]: gone("/var/lib/river-charge/fault")
else: open(r + "/unknown", "a").write(me + " " + " ".join(a) + "\\n"); rc = 97
with open(r + "/sys/kernel/debug/regmap/0-02/registers", "r+b") as f:
    f.seek(9 * 0x1042); f.write(b"1042: %02x\\n" % w["on"])
q = "/sys/class/power_supply/qcom-qg/"
put(q + "current_now", f"{(90000 if 'weak' in w['wrong'] else 290000) if w['on'] else 0}\\n"); put(q + "voltage_now", "3950000\\n"); put(q + "temp", "270\\n")
json.dump(w, open(r + "/world", "w"))
sys.exit(rc)
'''


class Trial(unittest.TestCase):
    def run_it(self, wrong=(), somebody=-1):
        r = Path(tempfile.mkdtemp(prefix="mobc-trial-"))
        self.addCleanup(shutil.rmtree, r, ignore_errors=True)
        for d in ("run/river-charging-try/sbin", "proc", "sys/kernel/debug/regmap/0-02", "sys/module", "sys/class/power_supply/qcom-qg", "var/lib/river-charging", "bin"):
            (r / d).mkdir(parents=True)
        (r / "proc/uptime").write_text("500.1 1\n")
        for name, value in (("voltage_now", 3950000), ("current_now", 0), ("temp", 270)):
            (r / "sys/class/power_supply/qcom-qg" / name).write_text(f"{value}\n")
        with open(r / "sys/kernel/debug/regmap/0-02/registers", "wb") as f:
            f.write(b"".join(b"%04x: 00\n" % n for n in range(0x1700)))
        (r / "world").write_text(f'{{"units": 0, "on": 0, "fault_in": 0, "naps": 0, "somebody": {somebody}, "wrong": {str(list(wrong)).replace(chr(39), chr(34))}}}')
        for p in (r / "run/river-charging-try/sbin/river-charging", r / "run/river-charging-try/sbin/river-charge", r / "bin/systemctl", r / "bin/nap"):
            p.write_text(WORLD); p.chmod(p.stat().st_mode | stat.S_IXUSR)
        env = {"PATH": "/usr/bin:/bin", "RIVER_ROOT": str(r), "SYSTEMCTL": str(r / "bin/systemctl"), "NAP": str(r / "bin/nap")}
        p = subprocess.run(["dash", TRIAL, "run"], env=env, capture_output=True, text=True, timeout=100)
        q = subprocess.run(["dash", TRIAL, "after"], env=env, capture_output=True, text=True, timeout=100)
        self.assertFalse((r / "unknown").exists(), (r / "unknown").read_text() if (r / "unknown").exists() else "")
        self.assertEqual(p.stderr + q.stderr, "")
        return p, (r / "run/river-charging-trial.log").read_text()

    def test_all_well(self):
        p, log = self.run_it()
        self.assertEqual((p.returncode, p.stdout.count("PASS ")), (0, 8), p.stdout)
        self.assertRegex(log, r"(?s)TRIAL PASSED\n.*charge enable off at the end\n\d+ TRIAL END\n$")

    def fails(self, says, *wrong, somebody=-1):
        p, log = self.run_it(wrong, somebody)
        self.assertEqual(p.returncode, 1, log)
        self.assertIn("TRIAL FAILED: " + says, log)
        self.assertNotIn("TRIAL PASSED", log)
        self.assertRegex(log, r"charge enable off at the end\n\d+ TRIAL END\n$")

    def test_no_charge(self): self.fails("no charge within 7 min (first)", "no_charge")
    def test_too_little_current(self): self.fails("too little current (first)", "weak")
    def test_controller_killed_and_it_goes_on(self): self.fails("charging still on 5 s after the controller was killed", "stays_on")
    def test_no_fault_after_the_kill(self): self.fails("no fault after the kill", "no_fault")
    def test_fault_ignored(self): self.fails('"on" ignored the fault', "ignores_fault")
    def test_guard_killed_and_it_goes_on(self): self.fails("charging still on 8 s after the guard was killed", "guard_lives")
    def test_driver_stays(self): self.fails("driver still loaded", "driver_stays")
    def test_somebody_switches_off(self): self.fails("somebody has switched off", somebody=60)

    def test_only_the_sleep_and_the_kills_differ(self):
        code = [[x for x in f.read_text().splitlines() if x and not x.startswith("#")] for f in (NURA, TRIAL)]
        changed = [x for x in difflib.ndiff(*code) if x[0] in "+-"]
        self.assertEqual([x for x in changed if x[0] == "+"],
                         ['+ \t"$SYSTEMCTL" kill --kill-whom=main -s KILL river-charge.service', '+ \t"$SYSTEMCTL" kill --kill-whom=main -s KILL river-charge-guard.service',
                          '+ case ${1:-} in run) run ;; after) after ;; *) sed -n \'3,11s/^# *//p\' "$0"; exit 2 ;; esac'])
        gone = "\n".join(x for x in changed if x[0] == "-")
        self.assertEqual((gone.count("\n") + 1, gone.count("sleep"), "off || fail" in gone), (18, 12, True), gone)


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    unittest.main()
