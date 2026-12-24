#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The kit's modules on the PC: the unarmed driver, the test driver (hold.patch) and the switch-off module.

Skipped without the kernel worktree. Contacts no phone.
"""
from pathlib import Path
import re
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
KIT = REPO / "build/river-charge-own"
LINUX = REPO / "build/river-charge-controller/linux"
DEADMAN = REPO / "tests/river-charger/hw-deadman"
FLAGS = ["-std=gnu11", "-g", "-Wall", "-Wextra", "-Werror", "-Wno-unused-parameter", "-Wno-sign-compare", "-Wno-pointer-sign", "-Wno-unused-function",
         "-Wno-unused-variable", "-Wno-unused-const-variable", "-fsanitize=undefined", "-fno-sanitize-recover=all"]


def body(source, head):
    start = source.index(head)
    return re.sub(r"/\*.*?\*/", "", source[start:source.index("\n}\n", start)], flags=re.S)


def unarmed(source):
    """Without river_arm=1 the probe leaves before it could read or write a register or register anything."""
    probe = body(source, "static int smb_probe(struct platform_device *pdev)\n")
    before = probe[:probe.index("return -ENODEV;")]
    assert "local_strict && !river_arm" in before
    assert set(re.findall(r"\b(\w+)\(", before)) == {"smb_probe", "device_get_match_data", "dev_info"}, before
    match = source[source.index("static const struct smb_match_data pmi632_match_data = {"):]
    assert ".local_strict = true" in match[:match.index("};")]
    assert '{ .compatible = "qcom,pmi632-charger", .data = &pmi632_match_data }' in source
    assert "static bool river_arm;" in source and "module_param(river_arm, bool, 0444)" in source       # off unless given, fixed after loading
    assert "module_platform_driver(qcom_spmi_smb);" in source and not re.search(r"^module_init|_initcall", source, re.M)    # loading does nothing else
    dts = (REPO / "build/riverX13/linux/arch/arm64/boot/dts/qcom/pmi632.dtsi").read_text()
    assert re.findall(r'compatible = "([^"]*-charger)"', dts) == ["qcom,pmi632-charger"]


OFF = r'''
#include <assert.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#define pr_info(...) printf(__VA_ARGS__)
#define pr_err(...) printf(__VA_ARGS__)
#define msleep(ms) ((void)0)
struct regmap { int x; };
static int value, stuck, bad, writes, reads;
static int regmap_write(struct regmap *m, unsigned int a, unsigned int v)
{ assert(a == 0x1042 && v == 0); writes++; if (bad-- > 0) return -EIO; if (!stuck) value = 0; return 0; }
static int regmap_read(struct regmap *m, unsigned int a, unsigned int *v) { assert(a == 0x1042); reads++; *v = value; return 0; }
@RUN@
int main(void)
{
	value = 1; assert(!river_off_run(0) && !value && writes == 1);
	value = 1; bad = 19; assert(!river_off_run(0) && !value);
	value = 1; bad = 0; stuck = 1; writes = 0; assert(river_off_run(0) == -EIO && writes == 20);
	stuck = 0; bad = 1000; assert(river_off_run(0) == -EIO);
	return 0;
}
'''


def main():
    if not LINUX.exists():
        print("SKIPPED: no kernel worktree here")
        return
    original = subprocess.run(["git", "-C", LINUX, "show", "641b5d01ca5a:drivers/power/supply/qcom_smbx.c"], capture_output=True, text=True, check=True).stdout
    built = REPO / "build/river-charge-controller/module/qcom_smbx.c"
    assert built.read_text() == original, "the controller's module was built from another source"
    unarmed(original)
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        (work / "qcom_smbx.c").write_text(original)
        subprocess.run(["patch", "-s", work / "qcom_smbx.c", HERE / "hold.patch"], check=True)
        source = (work / "qcom_smbx.c").read_text()
        assert (KIT / "hold/qcom_smbx.c").read_text() == source, "hold/ was built from another source"
        unarmed(source)
        (work / "linux/iio").mkdir(parents=True)
        for header in re.findall(r"^#include <(linux/[^>]+)>", source, re.M):
            (work / header).write_text('#include "kstub.h"\n')
        subprocess.run(["cc", *FLAGS, "-DNEW_DRIVER", f"-I{work}", f"-I{DEADMAN}", f'-DDRIVER_SOURCE="{work}/qcom_smbx.c"', HERE / "hold.c", "-o", work / "run"], check=True)
        for n in range(19):
            r = subprocess.run([work / "run", str(n)], capture_output=True, text=True, timeout=60)
            assert r.returncode == 0, f"hold scenario {n}\n{r.stdout[-1500:]}\n{r.stderr[-1500:]}"
        # Without river_test_hold_s it is the controller's driver: the whole older suite on it
        (work / "bin").mkdir()
        (work / "driver.c").write_text(source.replace("dev_warn_once(", "dev_warn("))
        r = subprocess.run([sys.executable, "-B", HERE.parent / "test_driver_pause.py", "--driver", work / "driver.c"], capture_output=True, text=True, timeout=300)
        assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
        text = (HERE / "off/river_pmi632_off.c").read_text()
        for x in ("off-x12", "off-x13"):
            assert (KIT / x / "river_pmi632_off.c").read_text() == text
        assert len(re.findall(r"regmap_write\(|regmap_update|module_param", text)) == 1
        run = "#define PMI632_CHARGE_ENABLE 0x1042\n#define TRIES 20\n" + body(text, "static int river_off_run(") + "\n}\n"
        (work / "off.c").write_text(OFF.replace("@RUN@", run))
        subprocess.run(["cc", "-std=gnu11", work / "off.c", "-o", work / "off"], check=True)
        r = subprocess.run([work / "off"], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
    for name, release in (("hold/qcom_smbx.ko", "riverX13-g5d3b9cbe9efd"), ("off-x13/river_pmi632_off.ko", "riverX13-g5d3b9cbe9efd"), ("off-x12/river_pmi632_off.ko", "riverX12-g91c551eeacd7")):
        magic = subprocess.run(["modinfo", "-F", "vermagic", KIT / name], capture_output=True, text=True, check=True).stdout
        assert magic.startswith(f"7.1.3-{release} "), magic
    print("OK: unarmed driver, 19 scenarios of the test driver, the older driver suite on it, the switch-off module")


main()
