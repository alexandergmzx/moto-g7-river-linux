#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""phone/check17.py with the real, unmodified phone helpers of riverX12 and riverX15, on the made-up phone of tests/river-x15-daily/test_check.py
changed to riverX17 from RAM: a right phone passes, each single fault is found with the right exit code. Start it through run.sh of this folder."""
import hashlib
import os
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
KIT17 = REPO / 'build/riverX17'
RIG = REPO / 'tests/river-x15-daily/test_check.py'
rig = {'__file__': str(RIG), '__name__': 'rig'}
exec(compile(RIG.read_text().split('\nAFTER = ')[0], str(RIG), 'exec'), rig)       # its made-up phone, without its tests
Base, check, work, R15 = rig['Phone'], rig['check'], rig['work'], rig['R15']
R17 = '7.1.3-riverX17'
CMDLINE = next(x[8:] for x in (KIT17 / 'pack-acceptance.log').read_text().splitlines() if x.startswith('cmdline '))
rig['LINE'][R17] = CMDLINE
AMIXER = 'case "$*" in *Digital*) echo "  ; type=INTEGER,min=0,max=%s,step=0" ;; *) echo "  ; type=INTEGER,min=0,max=%s,step=0" ;; esac'
OPTION = 'sys/module/snd_soc_river_madera/parameters/amp_fw'
MOUNT = 'exec python3 -I -B "$P/wrap.py" "$P/box/check-phone.py" "$@"'


class Phone(Base):
    def __init__(self, release=R17):
        super().__init__(R15)
        self.release = release
        if release == R17:
            (self.r / 'modules' / R15).rename(self.r / 'modules' / R17)
            self.put('proc/mounts', 'tmpfs /usr/lib/modules tmpfs rw 0 0\n')
            self.put('proc/cmdline', CMDLINE)
            self.put(OPTION, 'N\n')
            self.put('sys/kernel/debug/qcom_qg/follow', 'capacity_v1 72\nocv_uv 4058181\nsleep_empty_ms 0\nsleep_anchors 0\n')
        for n, source in (('check-phone.py', KIT17 / 'phone/check17.py'), ('daily.py', REPO / 'build/riverX15-daily/check-phone.py')):
            shutil.copy(source, self.r / 'box' / n)
        self.tools['amixer'] = AMIXER % (817, 8)


def f(path, text):
    return lambda p: p.put(path, text)


def tool(name, body):
    return lambda p: p.tools.update({name: body})


def log(text):
    return lambda p: setattr(p, 'log', p.log + text)


def enable(value):
    return f('sys/kernel/debug/regmap/0-02/registers', ''.join(f'{n:04x}: {value if n == 0x1042 else "00"}\n' for n in range(0x2000)))


REGISTERS = 'sys/kernel/debug/regmap/0-02/registers'
BOOT, AFTER, HOME = ('boot', R17, 'SUMS'), ('after',), ('home', R15)
FAILED = tool('systemctl', 'case "$*" in *is-system-running*) echo degraded ;; *failed*) echo x.service failed ;; esac')
WARN = 'WARNING: sound/soc/x.c:1 at y+0x1\n'
for args, release in ((BOOT, R17), (AFTER, R17), (HOME, R15)):
    rc, out = Phone(release).run(*args)
    check(rc == 0 and 'FAIL' not in out, f'a right phone: {args[0]}', out)
for args, release, text, change, code, want in (
        (BOOT, R15, 'riverX15 runs', lambda p: None, 3, 'release'),
        (BOOT, R17, 'the charger module is loaded', f('sys/module/qcom_smbx/x', ''), 3, 'no charger driver'),
        (BOOT, R17, 'a charger supply', f('sys/class/power_supply/pmi632-charger/status', 'x'), 3, 'no charger driver'),
        (BOOT, R17, 'charge enable 01', enable('01'), 3, 'charging is not off'),
        (BOOT, R17, 'no register file', lambda p: (p.r / 'sys/kernel/debug/regmap/0-02/registers').write_text(''), 3, 'not readable'),
        *((a, r, 'the register file is missing', lambda p: (p.r / REGISTERS).unlink(), 3, 'STOP FileNotFoundError') for a, r in ((BOOT, R17), (AFTER, R17), (HOME, R15))),
        (BOOT, R17, 'a helper file is missing', lambda p: (p.r / 'box/daily.py').unlink(), 3, 'STOP FileNotFoundError'),
        (HOME, R15, 'a tool that cannot be started', lambda p: p.tools.pop('systemctl'), 3, 'STOP PermissionError'),
        (BOOT, R17, 'current into the battery', f('sys/class/power_supply/qcom-qg/current_now', '290000'), 3, 'charging is not off'),
        (BOOT, R17, 'a failed service', FAILED, 1, 'failed services: x.service'),
        (BOOT, R17, 'another module file', f(f'modules/{R17}/kernel/drivers/power/supply/qcom_smbx.ko', 'x'), 1, 'modules match'),
        (BOOT, R17, 'the block list is missing', f('proc/cmdline', CMDLINE.replace(',qcom_smbx', '')), 1, 'blocked'),
        (BOOT, R17, 'no sound card', f('proc/asound/cards', ''), 3, 'sound card'),
        (BOOT, R17, 'another cap in the log', lambda p: setattr(p, 'log', p.log.replace('817', '900')), 3, 'speaker caps'),
        (BOOT, R17, 'another digital ceiling', tool('amixer', AMIXER % (913, 8)), 3, 'ceiling 913'),
        (BOOT, R17, 'another analog ceiling', tool('amixer', AMIXER % (817, 20)), 3, 'ceiling 20'),
        (BOOT, R17, 'no answer from amixer', tool('amixer', 'exit 1'), 3, 'not readable'),
        (BOOT, R17, 'the option is on', f(OPTION, 'Y\n'), 3, 'amp_fw is on'),
        (BOOT, R17, 'the option is missing', lambda p: (p.r / OPTION).unlink(), 3, 'amp_fw is'),
        (BOOT, R17, 'a new kernel warning', log(WARN), 1, 'serious'),
        (AFTER, R17, 'a new kernel warning', log(WARN), 1, 'serious'),
        (AFTER, R17, 'an oops', log('Internal error: Oops: 1\n'), 1, 'serious'),
        (AFTER, R17, 'a failed service', FAILED, 1, 'failed services'),
        (AFTER, R17, 'charge enable 01', enable('01'), 3, 'charging is not off'),
        (HOME, R17, 'riverX17 still runs', lambda p: None, 1, 'FAIL release'),
        (HOME, R15, 'charge enable 01', enable('01'), 3, 'charging is not off'),
        (HOME, R15, 'the charger module is loaded', f('sys/module/qcom_smbx/x', ''), 3, 'no charger driver'),
        (HOME, R15, 'a failed service', FAILED, 1, 'failed services')):
    p = Phone(release)
    change(p)
    rc, out = p.run(*args)
    check('Traceback' not in out, f'{args[0]}, {text}: no traceback', out)
    bad = [x for x in out.splitlines() if x.startswith(('FAIL', 'STOP'))]
    check(rc == code and any(want in x for x in bad), f'{args[0]}, {text}: exit {rc}', out)

# run.sh reads these two lines: without them a code 1 proves nothing
for args, release, line in ((BOOT, R17, 'ok   amp_fw is off'), (HOME, R15, 'ok   riverX15: charge enable 00, no charging')):
    p = Phone(release)
    FAILED(p)
    rc, out = p.run(*args)
    check(rc == 1 and line in out.splitlines(), f'{args[0]}, a failed service: the line run.sh looks for', out)

sums = {x[66:]: x[:64] for x in (KIT17 / 'SHA256SUMS').read_text().splitlines()}
check(sums[f'out/accept/ramboot-{R17}.img'] == '8e86883b60544a0c2961c024dc7ce727a7eda09e03c0a8c39f2f1ba76a5d1968', 'the reviewed image')
check(hashlib.sha256((KIT17 / 'phone/check17.py').read_bytes()).hexdigest() == sums['phone/check17.py'], 'SHA256SUMS is up to date: sums.sh')
print(f"check: {rig['passed']} passed, {rig['failed']} failed")
sys.exit(1 if rig['failed'] else 0)
