#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""PC test of build/riverX18-wall-look/look.sh on a made-up phone. Runs under every shell found."""
import os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

LOOK = Path(__file__).resolve().parents[2] / 'build/riverX18-wall-look/look.sh'
SHELLS = [s for s in (['dash'], ['busybox', 'ash']) if shutil.which(s[0])]
GOOD = {0x1042: 0, 0x1107: 0x0a, 0x110b: 0x95, 0x1307: 0x11, 0x1308: 0x08, 0x1309: 0, 0x1310: 0x10, 0x1360: 8, 0x1362: 8, 0x1506: 2}


def phone(root, regs=(), volts='4270000', temp='239', amps='-1600', board='28000', driver=True, sensors=4):
    def put(path, text):
        p = root / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    have = {**GOOD, **dict(regs)}
    put('sys/kernel/debug/regmap/0-02/registers', ''.join(f'{a:04x}: {have.get(a, 0):02x}\n' for a in range(0x1700)))
    for name, x in (('voltage_now', volts), ('temp', temp), ('current_now', amps)):
        put(f'sys/class/power_supply/qcom-qg/{name}', x + '\n')
    for n, name in enumerate(('chg', 'msm', 'pa', 'xo')[:sensors]):
        put(f'sys/class/thermal/thermal_zone{n}/type', name + '-thermal\n')
        put(f'sys/class/thermal/thermal_zone{n}/temp', board + '\n')
    put('sys/class/typec/port0/power_operation_mode', '3.0A\n')
    put('sys/class/typec/port0/power_role', 'source [sink]\n')
    put('sys/class/typec/port0/orientation', 'reverse\n')
    (root / 'tmp').mkdir()
    if driver:
        (root / 'sys/module/qcom_smbx').mkdir(parents=True)


def run(shell, args, **kw):
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        phone(root, **kw)
        before = {p: p.read_bytes() for p in (root / 'sys').rglob('*') if p.is_file()}
        r = subprocess.run([*shell, str(LOOK), *args], env={**os.environ, 'RIVER_ROOT': d}, capture_output=True, text=True, timeout=30)
        assert before == {p: p.read_bytes() for p in (root / 'sys').rglob('*') if p.is_file()}, 'something in /sys was written'
        log = root / 'tmp/river-wall-look.log'
        return r.returncode, r.stdout + r.stderr, log.read_text() if log.exists() else ''


def main():
    assert SHELLS, 'no shell to test with'
    text = LOOK.read_text()
    code = '\n'.join(l for l in text.splitlines() if not l.lstrip().startswith('#'))
    assert not re.search(r'iio|usb_in|insmod|rmmod|of=|tee /sys|> *"?\$(MAP|Q|P)', code), 'it may only read, and never the ADC'
    count = 0
    for sh in SHELLS:
        rc, out, _ = run(sh, ['check'])
        assert rc == 0 and out.startswith('FIT '), out
        for kw, word in (({'driver': False}, 'not loaded'), ({'regs': {0x1362: 0x0c}}, 'Quick Charge is on'), ({'regs': {0x1362: 0x48}}, 'Quick Charge is on'),
                         ({'regs': {0x1362: 0x28}}, 'Quick Charge is on'), ({'regs': {0x1042: 1}}, 'charge enable'), ({'volts': '4090000'}, 'own'),
                         ({'volts': ''}, 'does not read'), ({'sensors': 3}, 'missing'), ({'temp': '330'}, 'warm'), ({'temp': '140'}, 'cold'), ({'board': '36500'}, 'warm')):
            for args in (['check'], ['run', '1']):
                rc, out, log = run(sh, args, **kw)
                assert rc == 1 and 'NOT FIT' in out and word in out and 'look n=' not in log, (sh, kw, out)
                count += 1
        rc, out, log = run(sh, ['run', '2'])
        assert rc == 0 and log.count('look n=') == 2 and log.endswith('look end\n') and 'PULL-OUT' not in log, log
        assert 'offer=3.0A role=sink side=reverse 1307=11 1308=08' in log and '1506=02' in log and '1362=08' in log, log
        for kw, word in (({'amps': '60000'}, 'CURRENT-INTO-BATTERY'), ({'regs': {0x1310: 0x18}}, 'OVERVOLTAGE'), ({'amps': ''}, None)):
            rc, out, log = run(sh, ['run', '1'], **kw)
            assert rc == 0 and ((word in log) if word else 'i=X' in log and 'PULL-OUT' not in log), log
            count += 1
        for bad in ([], ['run'], ['run', '0'], ['run', '901'], ['run', '1x'], ['run', '9999']):
            assert run(sh, bad)[0] == 2, bad
            count += 1
    print(f'PASS: {count} cases under {len(SHELLS)} shells: {", ".join(" ".join(s) for s in SHELLS)}')


if __name__ == '__main__':
    sys.exit(main())
