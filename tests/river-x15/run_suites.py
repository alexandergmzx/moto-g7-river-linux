#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The existing charger, controller, display and gauge host tests, unchanged, on riverX15's kernel tree.

Usage: python3 tests/river-x15/run_suites.py        about three minutes; runs in the same closed namespace as test_x15.py
"""
import importlib.util
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
TREE = ROOT / 'build/riverX15/linux'
spec = importlib.util.spec_from_file_location('sandbox', ROOT / 'tests/river-charge-controller/own-charge/sandbox.py')
sandbox = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sandbox)
if not TREE.exists():
    print('SKIPPED: no kernel worktree here')
    sys.exit(0)
sandbox.enter()

SMBX, QG = TREE / 'drivers/power/supply/qcom_smbx.c', TREE / 'drivers/power/supply/qcom_qg.c'
# Left out: river-charger/test_disable.py is older than the hardware dead-man and does not compile riverX13's or the controller's
# driver either; the hw-deadman suite replaced it. charge-stops/test_limits.py needs the test limits of the riverX13-stops driver.
SUITES = (      # file, arguments; the first one runs the hw-deadman suite too
    ('river-charge-controller/test_driver_pause.py', TREE),
    ('river-charge-controller/own-charge/test_modules.py',),       # reads the controller's commit; test_x15.py shows the file is the same
    ('river-charge-controller/test_controller.py',),
    ('river-charge-controller/test_process.py',),
    ('river-display/test_display.py', TREE),
    ('river-gauge/test_capacity.py', TREE),
    ('river-gauge/test_follow.py', QG),
    ('river-gauge/test_anchor_floor.py', TREE),
)
# modinfo is one program with insmod, which the namespace closes: a stand-in that reads one field
tools = Path(tempfile.mkdtemp())
(tools / 'modinfo').write_text('''#!/usr/bin/python3 -I
import re, sys
print(re.search(sys.argv[2].encode() + b'=([^\\0]*)', open(sys.argv[3], 'rb').read())[1].decode())
''')
(tools / 'modinfo').chmod(0o755)
bad = 0
for name, *args in SUITES:
    began = time.monotonic()
    p = subprocess.run([sys.executable, '-B', str(ROOT / 'tests' / name), *map(str, args)], capture_output=True, text=True, check=False, cwd='/tmp',
                       env={**os.environ, 'PATH': f'{tools}:/usr/bin:/bin'})
    text = (p.stdout + p.stderr).strip().splitlines()
    skipped = any(x.lower().startswith('skip') for x in text)
    ok = p.returncode == 0 and not skipped
    bad += not ok
    print(f'{"PASS" if ok else "SKIPPED" if skipped else "FAIL"} {name} ({time.monotonic() - began:.0f} s)')
    for x in text if not ok else [t for t in text if t.startswith(('PASS', 'OK', 'ok ')) or 'passed' in t or t.startswith('Ran ')][-6:]:
        print('     ' + x)
print(f'{len(SUITES) - bad} of {len(SUITES)} suites passed')
sys.exit(1 if bad else 0)
