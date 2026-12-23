#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Host test of the driver change on branch river-charge-controller: pauses that are not faults.

Compiles the complete qcom_smbx.c against the simulated charger of tests/river-charger/hw-deadman
and also runs that suite on it (same registers as before in all its scenarios). Contacts no phone.
usage: test_driver_pause.py [<kernel worktree>] [--driver <file>]    (skipped without the worktree)
"""
import argparse
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
DEADMAN = HERE.parent / "river-charger/hw-deadman"
SCENARIOS = 10

parser = argparse.ArgumentParser()
parser.add_argument("kernel", type=Path, nargs="?", default=HERE.parents[1] / "build/river-charge-controller/linux")
parser.add_argument("--driver", type=Path)
args = parser.parse_args()
driver = args.driver or args.kernel / "drivers/power/supply/qcom_smbx.c"
if not driver.exists():
    print("SKIPPED: no kernel worktree here")
    sys.exit(0)

with tempfile.TemporaryDirectory(prefix="driver-pause-") as temp:
    work = Path(temp)
    (work / "linux/iio").mkdir(parents=True)
    source = driver.read_text()
    (work / "qcom_smbx.c").write_text(source)
    for header in re.findall(r"^#include <(linux/[^>]+)>", source, re.M):
        (work / header).write_text('#include "kstub.h"\n')
    subprocess.run(["cc", "-std=gnu11", "-g", "-Wall", "-Wextra", "-Werror", "-Wno-unused-parameter", "-Wno-sign-compare",
                    "-Wno-pointer-sign", "-Wno-unused-function", "-Wno-unused-variable", "-Wno-unused-const-variable",
                    "-fsanitize=undefined", "-fno-sanitize-recover=all", "-DNEW_DRIVER", f"-I{work}", f"-I{DEADMAN}",
                    f'-DDRIVER_SOURCE="{work}/qcom_smbx.c"', str(HERE / "driver_pause.c"), "-o", str(work / "run")], check=True)
    for n in range(SCENARIOS):
        for deadman in "01":
            r = subprocess.run([work / "run", str(n), deadman], capture_output=True, text=True, timeout=60)
            if r.returncode:
                sys.exit(f"FAIL: scenario {n}, dead-man {deadman}\n{r.stdout[-2000:]}\n{r.stderr[-2000:]}")
    print(f"PASS: {SCENARIOS} pause scenarios, with and without the dead-man")

    # The shared stand-in does not know these two names yet
    (work / "bin").mkdir()
    cc = work / "bin/cc"
    cc.write_text("#!/bin/sh\nexec /usr/bin/cc '-DDEVICE_ATTR_RO(n)=struct device_attribute dev_attr_##n = { n##_show, NULL, { #n } }' "
                  "'-Dfallthrough=__attribute__((__fallthrough__))' \"$@\"\n")
    cc.chmod(0o755)
    command = [sys.executable, "-B", str(DEADMAN / "test_hw_deadman.py"), str(args.kernel)]
    if args.driver:
        command += ["--driver", str(args.driver)]
    sys.exit(subprocess.run(command, env={**os.environ, "PATH": f"{work / 'bin'}:{os.environ['PATH']}"}).returncode)
