#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""x20.py gauge against made-up readings: right ones pass, each wrong one is noticed"""
import os, subprocess, sys, tempfile
from pathlib import Path
X = Path(__file__).resolve().parents[2] / 'build/riverX20/phone/x20.py'
GOOD = dict(cur='Y', volt='Y', cap='61', start='1', shown='61', sv='59400', win='3')
def go(**k):
    d = {**GOOD, **k}
    with tempfile.TemporaryDirectory() as t:
        for p, v in {'sys/module/qcom_qg/parameters/follow_current': d['cur'], 'sys/module/qcom_qg/parameters/follow_volt': d['volt'],
                     'sys/class/power_supply/qcom-qg/capacity': d['cap'],
                     'sys/kernel/debug/qcom_qg/follow': f"capacity 1\nvolt_shown {d['shown']}\nvolt_est_uv 3900000\nvolt_sv_m {d['sv']}\nvolt_windows {d['win']}\nvolt_start {d['start']}\n"}.items():
            if v is not None:
                f = Path(t, p); f.parent.mkdir(parents=True, exist_ok=True); f.write_text(v)
        code = f"import sys; sys.argv=['x','gauge']; import importlib.util as u; s=u.spec_from_file_location('x', {str(X)!r}); m=u.module_from_spec(s); s.loader.exec_module(m); m.gauge(wait=0); sys.exit(1 if m.bad else 0)"
        return subprocess.run([sys.executable, '-B', '-c', code], env={**os.environ, 'X20_ROOT': t}, capture_output=True, text=True)
assert go().returncode == 0, go()
for k in dict(volt='N'), dict(cur=None), dict(start='0'), dict(cap='70'), dict(sv='50000'), dict(sv='70000'), dict(win='0'), dict(shown='61', cap=''):
    r = go(**k); assert r.returncode == 1 and 'FAIL' in r.stdout and not r.stderr, (k, r)
print('ok')
