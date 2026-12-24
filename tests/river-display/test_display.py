#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""River's battery display: the kernel's status step, and the phone check on invented readings.

Compiles three functions cut out of the kernel tree: the charger's state table (qcom_smbx.c), the
gauge's status rule and its status property (qcom_qg.c). Contacts no phone.
Usage: tests/river-display/test_display.py [linux tree]   (skipped, exit 77, without the tree)
"""
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

REPO = Path(__file__).resolve().parents[2]
KIT = REPO / "build/handson/display"
TREE = Path(sys.argv[1]) if len(sys.argv) > 1 else KIT / "linux"
if not (TREE / "drivers/power/supply/qcom_qg.c").exists() or not (KIT / "check.sh").exists():
    print("skipped: no kernel tree or no check.sh")
    sys.exit(77)
smbx = (TREE / "drivers/power/supply/qcom_smbx.c").read_text()
qg = (TREE / "drivers/power/supply/qcom_qg.c").read_text()


def cut(text, start, end="\n}\n"):
    return text[text.index(start):text.index(end, text.index(start)) + len(end)]


case = cut(qg, "\tcase POWER_SUPPLY_PROP_STATUS:\n", "\t\treturn 0;\n\n").split("\n", 1)[1]
names = sorted(set(re.findall(r"POWER_SUPPLY_STATUS_\w+", smbx + qg)))
code = "\n".join([
    "#include <errno.h>\n#include <stdio.h>\n#include <stdbool.h>\ntypedef unsigned int u32;",
    "enum {" + ",".join(names) + "};",
    "static const char *name[] = {" + ",".join('"%s"' % n[20:] for n in names) + "};",
    "enum { SMB2, SMB5 }; struct smb_chip { int gen; }; struct device { struct device *parent; int locked; };",
    "struct power_supply { struct device dev; bool removing; };",
    "union power_supply_propval { int intval; }; struct qcom_qg { bool batt_present; };",
    "enum { POWER_SUPPLY_PROP_STATUS };",
    cut(smbx, "enum smb2_charger_status {", "};\n"), cut(smbx, "enum smb5_charger_status {", "};\n"),
    cut(smbx, "static int smb_map_charge_status("),
    "static int present, state, err; static struct device pdev; static struct power_supply chg = { { &pdev, 0 }, false };",
    "static int device_trylock(struct device *d) { return d->locked ? 0 : (d->locked = 1); }",
    "static void device_unlock(struct device *d) { d->locked = 0; }",
    "static struct power_supply *power_supply_get_by_name(const char *n) { (void)n; return present ? &chg : 0; }",
    "static void power_supply_put(struct power_supply *p) { (void)p; }",
    "static int power_supply_am_i_supplied(struct power_supply *p) { (void)p; return -ENODEV; }",
    "static int power_supply_get_property(struct power_supply *p, int q, union power_supply_propval *v) {",
    " struct smb_chip c = { SMB5 }; (void)q;",
    " if (!pdev.locked || p->removing) { puts(\"read without the lock or while removing\"); return -EIO; }",
    " if (err) return err;",
    " if (state < 0) { v->intval = POWER_SUPPLY_STATUS_DISCHARGING; return 0; }",
    " return smb_map_charge_status(&c, state, &v->intval); }",
    cut(qg, "#define QG_LOCAL_CHARGER_NAME", "\n"),
    cut(qg, "static int qg_local_charger_status("),
    "static int status(struct qcom_qg *qg, struct power_supply *psy, union power_supply_propval *val) {",
    " int ret;\n" + case + "}",
    "int main(void) { struct qcom_qg q = { true }; union power_supply_propval v;",
    " printf(\"no charger supply: %s\\n\", (status(&q, 0, &v), name[v.intval])); present = 1;",
    " err = -EIO; printf(\"charger unreadable: %s\\n\", (status(&q, 0, &v), name[v.intval])); err = 0;",
    " state = 3; pdev.locked = 1;",
    " printf(\"charger being unloaded: %s\\n\", (status(&q, 0, &v), name[v.intval])); pdev.locked = 0;",
    " chg.removing = true;",
    " printf(\"charger just removed: %s\\n\", (status(&q, 0, &v), name[v.intval])); chg.removing = false;",
    " for (state = -1; state < 8; state++)",
    "  printf(\"%s %d: %s\\n\", state < 0 ? \"no input\" : \"state\", state, (status(&q, 0, &v), name[v.intval]));",
    " return pdev.locked; }"])
with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    (tmp / "t.c").write_text(code)
    subprocess.run(["gcc", "-Wall", "-Werror", "-o", tmp / "t", tmp / "t.c"], check=True)
    got = subprocess.run([tmp / "t"], check=True, capture_output=True, text=True).stdout
    print(got, end="")
    rest, charge = "NOT_CHARGING", "CHARGING"
    want = ["DISCHARGING"] * 5 + [rest, charge, charge, charge, charge, rest, rest, rest]
    assert [line.split(": ")[1] for line in got.splitlines()] == want

    # The check, with ssh replaced by a local shell, invented files and an invented upower
    bin_ = tmp / "bin"
    bin_.mkdir()
    (bin_ / "ssh").write_text("#!/bin/sh\nexec sh -s\n")
    (bin_ / "busctl").write_text("#!/bin/sh\necho b false\n")
    (bin_ / "upower").write_text('#!/bin/sh\necho "    state:               $STATE"\n'
                                 'echo "    percentage:          $CAP%"\necho "    warning-level:       none"\n')
    for f in bin_.iterdir():
        f.chmod(0o755)
    power = tmp / "sys/class/power_supply"
    (power / "qcom-qg").mkdir(parents=True)

    def check(charger, gauge, current, cap, state, rc, text):
        (power / "pmi632-charger").mkdir(exist_ok=True)
        for f, value in (("status", charger), ("online", "1")):
            (power / "pmi632-charger" / f).write_text(f"{value}\n")
        if charger is None:
            for f in ("status", "online"):
                (power / "pmi632-charger" / f).unlink()
            (power / "pmi632-charger").rmdir()
        for f, value in (("status", gauge), ("current_now", current), ("capacity", cap), ("voltage_now", 4100000)):
            (power / "qcom-qg" / f).write_text(f"{value}\n")
        env = dict(os.environ, PATH=f"{bin_}:{os.environ['PATH']}", SSH=str(bin_ / "ssh"), ROOT=str(tmp),
                   STEP="0", STATE=state, CAP=str(cap))
        run = subprocess.run([KIT / "check.sh"], env=env, capture_output=True, text=True)
        assert run.returncode == rc and text in run.stdout, (run.returncode, run.stdout, run.stderr)

    check(None, "Discharging", 0, 76, "discharging", 0, "battery-level-70-symbolic")          # today
    check("Not charging", "Not charging", 0, 78, "pending-charge", 0, "battery-level-70-symbolic")
    check("Charging", "Charging", 290000, 78, "charging", 0, "battery-level-70-charging-symbolic")
    check("Full", "Not charging", 0, 92, "fully-charged", 0, "battery-level-100-charged-symbolic")
    check("Charging", "Charging", -90000, 50, "discharging", 0, "battery-level-50-symbolic")   # load above the input
    check("Charging", "Discharging", 290000, 60, "discharging", 1, "WRONG gauge")              # riverX13 as it is
    check("Not charging", "Charging", 0, 78, "charging", 1, "WRONG gauge")                    # a supplier link alone
    check("Not charging", "Not charging", 0, 78, "charging", 1, "WRONG UPower")
print("OK: 13 kernel cases, 8 check cases")
