#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Host test of the hardware dead-man in the PMI632 charger driver (branch river-charge5).

Compiles the complete driver, unchanged, against a simulated charger. Contacts no phone.

1. Off (the default): every scenario must give the same register log, kernel messages,
   works and timers as the source commit, also with a bus error injected at each access.
2. On: the scenarios of both, the dead-man's own ones, and the same error sweep, with
   rules checked at every write (see rules_write() in scenarios.c).

usage: test_hw_deadman.py <kernel worktree> [--base <commit>] [--driver <file>] [--show <scenario>]
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
DRIVER = "drivers/power/supply/qcom_smbx.c"
SOURCE_COMMIT = "f2fc5248913d"


def compile_driver(work, name, source, new):
    folder = work / name
    (folder / "linux/iio").mkdir(parents=True)
    (folder / "qcom_smbx.c").write_text(source)
    for header in re.findall(r"^#include <(linux/[^>]+)>", source, re.M):
        (folder / header).write_text('#include "kstub.h"\n')
    command = ["cc", "-std=gnu11", "-g", "-Wall", "-Wextra", "-Werror", "-Wno-unused-parameter",
               "-Wno-sign-compare", "-Wno-pointer-sign", "-Wno-unused-function", "-Wno-unused-variable",
               "-Wno-unused-const-variable", "-fsanitize=undefined",
               "-fno-sanitize-recover=all", f"-I{folder}", f"-I{HERE}",
               f'-DDRIVER_SOURCE="{folder}/qcom_smbx.c"', str(HERE / "scenarios.c"), "-o", str(folder / "run")]
    if new:
        command.insert(1, "-DNEW_DRIVER")
    subprocess.run(command, check=True)
    return folder / "run"


def run(binary, *args):
    result = subprocess.run([binary, *map(str, args)], capture_output=True, text=True, timeout=120)
    if result.returncode:
        sys.exit(f"FAIL: {' '.join(map(str, args))}\n{result.stdout[-3000:]}\n{result.stderr[-3000:]}")
    return result.stdout


def accesses(log):
    return int(re.search(r"^end: accesses=(\d+)", log, re.M).group(1))


def error_runs(name, deadman, count):
    """One error, eight in a row, or all from there on; failing writes are lost, or reach the chip."""
    return [(name, deadman, n, last, lands) for n in range(1, count + 1)
            for last in (n, n + 7, 10**8) for lands in (0, 1)]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("kernel", type=Path)
    parser.add_argument("--base", default=SOURCE_COMMIT)
    parser.add_argument("--driver", type=Path, help="test this driver file instead of the worktree's (for broken copies)")
    parser.add_argument("--show", help="print the register log of one scenario with the dead-man on")
    args = parser.parse_args()

    new_source = (args.driver or args.kernel / DRIVER).read_text()
    old_source = subprocess.run(["git", "-C", args.kernel, "show", f"{args.base}:{DRIVER}"],
                                check=True, capture_output=True, text=True).stdout
    if new_source == old_source:
        sys.exit("FAIL: the worktree holds the source commit's driver, nothing to compare")

    with tempfile.TemporaryDirectory(prefix="hw-deadman-") as temp, ThreadPoolExecutor() as pool:
        work = Path(temp)
        new = compile_driver(work, "new", new_source, True)
        if args.show:
            print(run(new, args.show, 1), end="")
            return
        old = compile_driver(work, "old", old_source, False)
        both = run(old, "list").split()
        only_new = run(new, "list-new").split()

        def same(job):
            before, after = run(old, *job), run(new, *job)
            if before != after:
                (a, b) = next((x, y) for x, y in zip(before.splitlines() + ["(end)"], after.splitlines() + ["(end)"]) if x != y)
                sys.exit(f"FAIL: off is not the same as before in {job}:\n  before: {a}\n  after:  {b}")
            return before

        lines = 0
        sweep = []
        for name, log in zip(both, pool.map(same, [(name, 0) for name in both])):
            lines += log.count("\n")
            sweep += error_runs(name, 0, accesses(log))
        list(pool.map(same, sweep))
        print(f"PASS: off = {args.base}: {len(both)} scenarios ({lines} log lines) and {len(sweep)} bus-error runs identical")

        sweep = []
        for name, log in zip(both + only_new, pool.map(lambda name: run(new, name, 1), both + only_new)):
            if name in both:
                sweep += error_runs(name, 1, accesses(log))
        list(pool.map(lambda job: run(new, *job), sweep))
        print(f"PASS: on: {len(both)} shared and {len(only_new)} dead-man scenarios, {len(sweep)} bus-error runs, rules held at every write")


if __name__ == "__main__":
    main()
