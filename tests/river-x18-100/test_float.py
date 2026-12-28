#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Host test of river_float_mv, the choice of the charging voltage. Contacts no phone.

Compiles the complete driver with float.c against the simulated charger, then breaks the driver in ten places:
each time a scenario must fail. usage: test_float.py [driver.c]    (skipped without the driver's source)
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
DEADMAN = HERE.parent / "river-charger/hw-deadman"
SCENARIOS = 23
driver = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE.parents[1] / "build/riverX18-100/driver/qcom_smbx.c"
if not driver.exists():
    print("SKIPPED: no driver source here")
    sys.exit(0)
SOURCE = driver.read_text()
BROKEN = {      # what is taken out: (old, new)
    "any voltage is taken": ("\tdefault:\n\t\treturn dev_err_probe(chip->dev, -EINVAL,\n\t\t\t\t     \"river_float_mv=%u is not",
                             "\tdefault:\n\t\tfloat_uv = river_float_mv * 1000;\n\t\tbreak;\n\t\treturn dev_err_probe(chip->dev, -EINVAL,\n\t\t\t\t     \"river_float_mv=%u is not"),
    "the choice is ignored": ("\t\tfloat_uv = river_float_mv * 1000;\n", ""),
    "a stop keeps the raised voltage": ("\t\tchip->local_saved[i].val = chip->local_dt_fv_sel;\n", ""),
    "a stop at the battery node's voltage": ("float_uv = chip->match_data->fv_min_uv +\n\t\t   chip->local_fv_sel", "float_uv = chip->match_data->fv_min_uv +\n\t\t   chip->local_dt_fv_sel"),
    "no stop for a high reading": ("vbat_uv > float_uv + chip->local_vbat_margin_uv", "vbat_uv > 9000000"),
    "the distance to the battery's maximum counts": ("river_float_mv * 1000 + chip->local_vbat_margin_uv > design_uv", "river_float_mv * 1000 > design_uv"),
    "4.37 V with the wide margin": ("\t\tchip->local_vbat_margin_uv = PMI632_LOCAL_VBAT_MARGIN_4370_UV;\n", ""),
    "4.37 V stops only at 4.41 V": ("MARGIN_4370_UV\t\t30000", "MARGIN_4370_UV\t\t40000"),
    "another battery node is not seen": ("if (float_voltage_sel != chip->local_dt_fv_sel) {", "if (0) {"),
    "a changed register is not seen": ("if (reg != chip->local_fv_sel) {", "if (0) {"),
}


def run(name, source):
    """The scenarios that failed."""
    with tempfile.TemporaryDirectory(prefix="float-") as temp:
        work = Path(temp)
        (work / "linux/iio").mkdir(parents=True)
        (work / "qcom_smbx.c").write_text(source)
        pause = (HERE.parent / "river-charge-controller/driver_pause.c").read_text()
        (work / "driver_pause_only.c").write_text(pause.replace("\nint main(", "\nint pause_main("))
        for header in re.findall(r"^#include <(linux/[^>]+)>", source, re.M):
            (work / header).write_text('#include "kstub.h"\n')
        subprocess.run(["cc", "-std=gnu11", "-g", "-w", "-fsanitize=undefined", "-fno-sanitize-recover=all", "-DNEW_DRIVER",
                        f"-I{work}", f"-I{DEADMAN}", f'-DDRIVER_SOURCE="{work}/qcom_smbx.c"', str(HERE / "float.c"),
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
for name, result in broken.items():
    if not result.result():
        sys.exit(f"FAIL: not noticed: {name}")
    print(f"noticed: {name}: scenarios {sorted({n for n, _ in result.result()})}")
print(f"PASS: {SCENARIOS} voltage scenarios, with and without the dead-man; {len(BROKEN)} broken drivers noticed")
