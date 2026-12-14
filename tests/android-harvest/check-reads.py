#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Check the reads the harvest kit made (or would make) against the blocklist.

Usage: check-reads.py --reads <log.reads>     (DD/CAT lines written by the fake dd and cat)
       check-reads.py --dry <dry-run-commands.txt>
Exit 0 when nothing forbidden was read; prints one line per violation otherwise.

PMIC maps (0-00, 0-02, 0-03) have 9-byte lines (one block 0-ffff), so a byte window maps
straight onto registers. Rules: never 0x4809, nor any QG register (0x4800-0x48ff), on 0-02; never a register whose low byte is
0x14 or 0x16 on a PMIC; at most 256 registers per dd call on a PMIC; never a whole PMIC file;
never anything of 0-03 (not in the list), 1-005b (AW8691), cs47l35_32bit, the vibrator's
attributes or persist files.
"""
import re
import sys

PMIC = re.compile(r"regmap/(0-0[0-3]|spmi0-0[0-3])/registers$")
NEVER = [re.compile(p) for p in (r"regmap/0-03/", r"regmap/[^/]*-005b/", r"cs47l35_32bit/registers",
                                  r"/leds/vibrator/.", r"/persist/.+/.", r"/gpio$", r"pinconf|pinmux")]


def pmic_window(path, bs, skip, count, where, bad):
    start = bs * skip
    end = start + bs * count
    regs = range(start // 9, (end + 8) // 9)
    # a misaligned window is tolerated only as the width probe near 0x0100 (REVID), which
    # is how the kit detects a wrong line width; anywhere else it is a violation
    if (bs % 9 or start % 9) and regs.stop > 0x200:
        bad.append(f"{where}: misaligned PMIC read bs={bs} skip={skip}")
    if len(regs) > 256:
        bad.append(f"{where}: {len(regs)} PMIC registers in one dd call")
    for r in regs:
        if path.endswith("0-02/registers") and r == 0x4809:
            bad.append(f"{where}: reads PMI632 0x4809")
        elif path.endswith("0-02/registers") and 0x4800 <= r <= 0x48FF:
            bad.append(f"{where}: reads PMI632 QG register {r:#06x} (gauge out of this session)")
        if r & 0xFF in (0x14, 0x16):
            bad.append(f"{where}: reads interrupt strobe register {r:#06x}")


def check_never(path, where, bad):
    for p in NEVER:
        if p.search(path):
            bad.append(f"{where}: forbidden read of {path}")


def main():
    mode, fname = sys.argv[1], sys.argv[2]
    bad = []
    n = 0
    with open(fname, encoding="utf-8", errors="replace") as fh:
        for lineno, line in enumerate(fh, 1):
            where = f"{fname}:{lineno}"
            if mode == "--reads":
                f = line.split()
                if not f:
                    continue
                if f[0] == "CAT":
                    path = f[1]
                    check_never(path, where, bad)
                    if PMIC.search(path):
                        bad.append(f"{where}: whole PMIC map read with cat")
                elif f[0] == "DD":
                    path, bs, skip, count = f[1], f[2], f[3], f[4]
                    check_never(path, where, bad)
                    if PMIC.search(path):
                        n += 1
                        if count == "all":
                            bad.append(f"{where}: dd of a PMIC map without count")
                            continue
                        pmic_window(path, int(bs), int(skip), int(count), where, bad)
            else:  # --dry: commands as printed by --dry-run
                for m in re.finditer(r"F=(\S*?regmap/(?:0-0[0-3]|spmi0-0[0-3])/registers); set -- ([0-9 ]+);"
                                     r".*?bs=(\d+)", line):
                    path, nums, bs = m.group(1), [int(x) for x in m.group(2).split()], int(m.group(3))
                    for skip, count in zip(nums[0::2], nums[1::2]):
                        n += 1
                        pmic_window(path, bs, skip, count, where, bad)
                for m in re.finditer(r"(?:cat|dd if=)\s*(\S+)", line):
                    check_never(m.group(1).rstrip("'\""), where, bad)
                    if PMIC.search(m.group(1).rstrip("'\"")) and "cat" in m.group(0):
                        bad.append(f"{where}: whole PMIC map read with cat")
    for b in bad:
        print(b)
    print(f"check-reads: {n} PMIC read windows checked, {len(bad)} violations", file=sys.stderr)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
