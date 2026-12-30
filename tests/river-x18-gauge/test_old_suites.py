#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The three suites of tests/river-gauge on the new driver, with follow_volt=0. Exit 77 without the kernel tree."""
from pathlib import Path
import re
import sys
import tempfile

import gauge as g

sys.path.insert(0, str(g.REPO / "tests/river-gauge"))
import test_capacity    # noqa: E402

# Those suites cut out single functions: the new ones must not be reached with follow_volt=0
STUBS = r"""
#define dev_warn(dev, ...) ((void)(dev))
static void qg_volt_update(struct qcom_qg *qg) { (void)qg; abort(); }
static int qg_volt_get(struct qcom_qg *qg, int *a, int *b) { (void)qg; (void)a; (void)b; abort(); }
static void qg_volt_show(struct seq_file *s, struct qcom_qg *qg) { (void)s; (void)qg; abort(); }
unsigned int unused_parameters(void);
unsigned int unused_parameters(void) { return follow_volt + follow_full_mah + follow_r_mohm + follow_down_s + follow_up_s; }
"""


def function(source, name):
    """As in test_follow.py, but past a declaration without a body"""
    m = re.search(r"^static [^;{]*?\b" + name + r"\([^;{]*\)\n\{", source, re.M)
    return source[m.start():source.index("\n}\n", m.start()) + 3]


def main():
    if not g.NEW.is_file() or not g.OLD.is_file():
        print("SKIP: no driver or kernel tree in build/")
        return 77
    bad = 0
    with tempfile.TemporaryDirectory() as temp:
        for name in (g.anchor.CORE, g.anchor.FIXP, g.anchor.DTS):
            (Path(temp) / name).parent.mkdir(parents=True, exist_ok=True)
            (Path(temp) / name).symlink_to(g.KERNEL / name)
        (Path(temp) / g.anchor.DRIVER).symlink_to(g.NEW)
        g.follow.function = function
        g.follow.STUBS += STUBS
        g.anchor.STUBS += STUBS
        for module, path in ((test_capacity, temp), (g.follow, g.NEW), (g.anchor, temp)):
            sys.stdout.flush()
            sys.argv = [module.__name__, str(path)]
            bad += bool(module.main())
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
