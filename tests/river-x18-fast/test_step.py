#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Host test of river_current, the steps of the charging current. Contacts no phone.

Compiles the complete driver with step.c against the simulated charger, then breaks the driver in many places:
each time a scenario must fail. usage: test_step.py [driver.c]    (skipped without the driver's source)
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
DEADMAN = HERE.parent / "river-charger/hw-deadman"
SCENARIOS = 60
driver = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE.parents[1] / "build/riverX18-fast/driver/qcom_smbx.c"
if not driver.exists():
    print("SKIPPED: no driver source here")
    sys.exit(0)
SOURCE = driver.read_text()
BROKEN = {      # what is taken out: (old, new)
    "any value is taken": ("want == ARRAY_SIZE(smb_local_steps_ma) || ma > river_current_max_ma", "ma > river_current_max_ma"),
    "above the load's maximum": ("|| ma > river_current_max_ma)", ")"),
    "steps may be skipped": ("if (want != now + 1)", "if (0)"),
    "no wait between steps": ("PMI632_LOCAL_FAST_WAIT_MS)", "0)"),
    "without the dead-man": ("if (river_current_max_ma && !river_hw_deadman)", "if (0)"),
    "a PC's port will do": ("(result != DCP_CHARGER_BIT && result != OCP_CHARGER_BIT)", "0"),
    "no look at the 3 A offer": ("(snk & SMB5_DETECTED_SRC_TYPE_MASK) != SMB5_SNK_RP_3P0_BIT", "0"),
    "Quick Charge does not matter": ("HVDCP_EN_BIT)) || (usbin", "HVDCP_EN_BIT) && 0) || (usbin"),
    "overvoltage does not matter": ("(usbin & SMB5_USBIN_OV_RT_STS_BIT)", "0"),
    "no check while fast": ("return smb_local_check_fast(chip, vbat_uv, temp_decic);", "return 0;"),
    "a hot chip goes on": ("SMB5_DIE_TEMP_SHDN_BIT | SMB5_DIE_TEMP_RST_BIT)", "0)"),
    "too much current goes on": ("ibat_ua > PMI632_LOCAL_FAST_OVER_UA(smb_local_step_seen(chip))", "0"),
    "no time to settle": ("FAST_SETTLE_MS\t\t\t5000", "FAST_SETTLE_MS\t\t\t0"),
    "settles for ever": ("FAST_SETTLE_MS\t\t\t5000", "FAST_SETTLE_MS\t\t\t5000000"),
    "3 A above 4.25 V": ("vbat_uv > PMI632_LOCAL_FAST_HIGH_UV &&\n\t    chip->local_step_ma", "0 &&\n\t    chip->local_step_ma"),
    "a new cable keeps the step": ("if (chip->local_step_ma && smb_local_set_step(chip, 0))", "if (0)"),
    "a pause keeps the step": ("for (try = 0; chip->local_step_ma &&", "for (try = 0; 0 &&"),
    "a failed stop stays high": ("chip->local_disable_failed = true;\n\tif (chip->local_step_ma)", "chip->local_disable_failed = true;\n\tif (0)"),
    "a panic stays high": ("if (READ_ONCE(chip->local_step_ma)) {", "if (0) {"),
    "battery current first": ("const bool icl = up ? !i : i;", "const bool icl = up ? i : !i;"),
    "not read back": ("if (!rc && reg != (icl ? icl_sel : fcc_sel))", "if (0)"),
    "a failed step goes on": ('smb_local_stop(chip, "current step failed", false);', ";"),
    "the charger's limit is not seen": ("if (reg < chip->local_icl_ua / chip->icl_step_ua)", "if (0)"),
    "the cable going is a stop": ("return usb_online ? 0 : -ENOLINK;", "return -EIO;"),
    "another source keeps the step": ("if (rc == -ENODEV) {", "if (rc == -ENODEV) {\n\t\treturn 0;"),
    "a pause forgets a failed limit": ('smb_local_stop(chip, "current step not taken back", false);', ";"),
    "raised limits are put back": ("if (chip->local_saved[i].val <= most)", "if (1)"),
    "Quick Charge on after a stop": ("if (saved->addr == USBIN_OPTIONS_1_CFG && river_current_max_ma)", "if (0)"),
    "heat sources not checked": ("(src & SMB5_THERMREG_DIE_SRC_EN_BITS) != SMB5_THERMREG_DIE_SRC_EN_BITS", "0"),
    "heat channel not checked": ("!(chan & SMB5_DIE_TEMP_CHANNEL_EN_BIT)", "0"),
    "no heat check before a step": ("if (!rc)\n\t\t\trc = smb_local_check_die(chip);", ""),
    "any current while settling": ("max(chip->local_prev_ma, chip->local_step_ma) : chip->local_step_ma;\n}", "9000 : chip->local_step_ma;\n}"),
    "late work lowers the limit": ("if (strict && chip->local_step_ma) {", "if (0) {"),
    "a restart stays high": ("\tsmb_local_clear_nolock(data->cb_data);\n", ""),
    "an oops stays high": ("if (event == DIE_OOPS)", "if (0)"),
    "a stop during a step is not seen": ('if (atomic_read(&smb_local_tripped)) {\n\t\tsmb_local_stop(chip, "stopped without the lock while stepping"', 'if (0) {\n\t\tsmb_local_stop(chip, "stopped without the lock while stepping"'),
    "nor during the step at 4.25 V": ("if (!rc && atomic_read(&smb_local_tripped))", "if (0)"),
    "a failed step at 4.25 V goes on": ("rc = smb_local_set_step(chip, PMI632_LOCAL_FAST_HIGH_MA);", "smb_local_set_step(chip, PMI632_LOCAL_FAST_HIGH_MA); rc = 0;"),
    "a plug event that fails is no stop": ("if (chip->local_step_ma && smb_local_set_step(chip, 0))", "if (chip->local_step_ma && smb_local_set_step(chip, 0) && 0)"),
    "the current need not read": ('rc = smb_local_read_current(chip, &ibat_ua);\n\tif (rc) {', 'ibat_ua = 0;\n\trc = smb_local_read_current(chip, &ibat_ua);\n\tif (0) {'),
    "a step down ends at its first error": ("if (up)\n\t\t\t\tbreak;", "break;"),
    "a failed step down is forgotten": ("if (!up && !ret)", "if (!up)"),
    "only the last error counts": ("ret = ret ?: rc;", "ret = 0;"),
    "the plug itself is not looked at": ("reg & SMB5_USBIN_PLUGIN_RT_STS_BIT)", "0)"),
    "a PC found late keeps the step": ("if (charger_type != POWER_SUPPLY_USB_TYPE_DCP &&", "if (0 &&"),
    "only one try in a pause": ("try < PMI632_LOCAL_DISABLE_TRIES; try++)\n\t\t\t\tsmb", "try < 1; try++)\n\t\t\t\tsmb"),
    "source gone, step kept": ("rc = smb_local_set_step(chip, 0);\n\t\tif (rc)", "smb_local_set_step(chip, 0);\n\t\tif (0)"),
    "a charge begins with a step left": ("/* No charge begins with a step that was not taken back */\n\tif (chip->local_step_ma)", "if (0)"),
    "only the last step is remembered": ("max(chip->local_prev_ma, chip->local_step_ma) : chip->local_step_ma;\n\n", "chip->local_step_ma : chip->local_step_ma;\n\n"),
    "a step after the deadline": ('smb_local_stop(chip, "confirmation deadline expired", false);\n\t\treturn -ETIMEDOUT;\n\t}\n\n\trc = smb_local_guard(chip);\n\tif (rc < 0)\n\t\treturn rc;', "}\n\n\trc = smb_local_guard(chip);\n\tif (rc < 0)\n\t\treturn rc;"),
}


def run(name, source):
    """The scenarios that failed."""
    with tempfile.TemporaryDirectory(prefix="step-") as temp:
        work = Path(temp)
        (work / "linux/iio").mkdir(parents=True)
        (work / "qcom_smbx.c").write_text(source)
        pause = (HERE.parent / "river-charge-controller/driver_pause.c").read_text()
        (work / "driver_pause_only.c").write_text(pause.replace("\nint main(", "\nint pause_main("))
        for header in re.findall(r"^#include <(linux/[^>]+)>", source, re.M):
            (work / header).write_text('#include "kstub.h"\n')
        subprocess.run(["cc", "-std=gnu11", "-g", "-w", "-fsanitize=undefined", "-fno-sanitize-recover=all", "-DNEW_DRIVER",
                        f"-I{work}", f"-I{DEADMAN}", f'-DDRIVER_SOURCE="{work}/qcom_smbx.c"', str(HERE / "step.c"),
                        "-o", str(work / "run")], check=True)
        failed = {}
        for n in range(SCENARIOS):
            for deadman in "01":
                r = subprocess.run([work / "run", str(n), deadman], capture_output=True, text=True, timeout=60)
                if r.returncode:
                    failed[n, deadman] = r.stderr[-300:]
        return failed


for name, (old, new) in BROKEN.items():
    if SOURCE.count(old) != 1:
        sys.exit(f"FAIL: cannot break the driver: {name}")
with ThreadPoolExecutor(4) as pool:
    good = pool.submit(run, "good", SOURCE)
    broken = {name: pool.submit(run, name, SOURCE.replace(*edit)) for name, edit in BROKEN.items()}
if good.result():
    sys.exit(f"FAIL: {good.result()}")
missed = []
for name, result in broken.items():
    if not result.result():
        missed.append(name)
        continue
    print(f"noticed: {name}: scenarios {sorted({n for n, _ in result.result()})}")
if missed:
    sys.exit(f"FAIL: not noticed: {missed}")
print(f"PASS: {SCENARIOS} current scenarios, with and without the dead-man; {len(BROKEN)} broken drivers noticed")
