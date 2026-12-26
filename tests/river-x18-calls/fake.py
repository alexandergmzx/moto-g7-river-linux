#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Fake ssh and fastboot for test_kit.py: one phone in $FAKE/phone.json. Opens no socket and no USB device."""
import fcntl
import hashlib
import json
import os
import re
import sys
import time
import uuid
from pathlib import Path

F = Path(os.environ['FAKE'])
NAME = os.path.basename(sys.argv[0])
TRACE = 'Traceback (most recent call last):\n  File "x", line 1\nFileNotFoundError: x\n'
X15, X16 = '7.1.3-riverX15-gdfd7223a42f1', '7.1.3-riverX18'
now = time.time()
lock = open(F / 'fake.lock', 'w')
fcntl.flock(lock, fcntl.LOCK_EX)
p = json.loads((F / 'phone.json').read_text())


def end(rc, text='', err=''):
    (F / 'phone.json.new').write_text(json.dumps(p))
    os.replace(F / 'phone.json.new', F / 'phone.json')
    sys.stdout.write(text)
    sys.stdout.flush()
    sys.stderr.write(err)
    sys.exit(rc)


def log(text):
    with open(F / 'calls', 'a') as f:
        f.write(f'{NAME} {text}\n')


def fault(event):
    p['n'][event] = p['n'].get(event, 0) + 1
    return p['faults'].get(f"{event}#{p['n'][event]}") or p['faults'].get(event)


def power_on(mode, release='', wait=0.4):
    p.update(awake=False, mode=mode, release=release, ready=now + wait, boot_id=str(uuid.uuid4()), jobs={}, units=[], module='')


def from_disk():
    """Motorola's fastboot stops once at a stored reason; then the default boot entry"""
    if p['reason']:
        p['reason'] = 0
        return power_on('fastboot')
    power_on('gone' if fault('disk') == 'hang' else 'up', p.get('disk', X15))


if p.get('crash') and now >= p['crash']:       # panic: restarts by itself
    p['crash'] = 0
    from_disk()
if p.get('cable') and now >= p['cable']:       # the link comes back
    p['cable'] = 0
ready = now >= p['ready'] and not p.get('cable')
if NAME == 'fastboot':
    a = sys.argv[1:]
    log(' '.join(re.sub(r'.*/', '', x) for x in a))
    if not ready or p['mode'] not in ('fastboot', 'lk2nd'):
        end(0 if a == ['devices'] else 1)
    if a == ['devices']:
        end(0, 'FAKE\tfastboot\n')
    if a[0] == 'getvar':
        v = {'product': 'river' if p['mode'] == 'fastboot' else 'lk2nd-msm8953', 'current-slot': p.get('slot', 'a'), 'lk2nd:device': 'river'}[a[1]]
        end(0, err=f'{a[1]}: {v}\n')
    if a == ['reboot']:
        if fault('fastboot reboot') != 'stuck':
            p['reason'] = 0
            from_disk()
        end(0)
    if a[0] == 'boot' and len(a) == 2 and os.path.exists(a[1]):
        if 'forcefastboot' in a[1]:
            if fault('loader') != 'stuck':
                power_on('lk2nd')
        elif p['mode'] == 'lk2nd' and a[1].endswith(f'/ramboot-{X16}.img'):
            how = fault('ram')
            p['reason'] = 0 if how == 'crash' else 1        # as seen on the phone: the first restart after a RAM boot may stop in fastboot
            if how == 'crash':
                from_disk()
            else:
                power_on('gone' if how == 'hang' else 'up', X16)
        end(0, 'OKAY\n')
    log('FORBIDDEN')
    end(1)

cmd = ' '.join(sys.argv[sys.argv.index('user@172.16.42.1') + 1:])
log(cmd.replace('\n', ' ')[:2000])
if not ready or p['mode'] != 'up':
    end(255, err='ssh: timed out\n')
sudo = cmd.startswith('sudo ')
if sudo:
    sys.stdin.readline()
    cmd = cmd.split('"" ', 1)[1]
if cmd in ('reboot', 'reboot bootloader'):
    if not sudo or p.get('module'):
        log('FORBIDDEN restart with a charger module')
    how = fault(cmd)
    if how == 'lost':
        end(255)
    if how == 'hang':                           # as in 6 of 306 cases: a normal start
        p['reason'] = 0
        from_disk()
        end(255)
    if cmd == 'reboot':
        from_disk()
    elif how == 'slow':                         # still answers for a moment
        p.update(crash=now + 1.5, reason=1)
    else:
        power_on('fastboot')
        p['reason'] = 1
    end(255)
if cmd == 'uname -r':
    end(0, p['release'] + '\n')
if cmd.startswith('cat /proc/sys/kernel/random/boot_id'):
    end(0, p['boot_id'] + '\n' + (('stopping' if p.get('crash') else 'running') + '\n' if 'is-system-running' in cmd else ''))
if 'systemd/transient/river-*' in cmd:
    end(0, ''.join(f'{x}\n' for x in p['state']) + f"1042: {p['enable']}\nanswered\n")
if cmd.startswith('for m in qcom_smbx'):
    end(0, (f"module qcom_smbx {p['module']}\n" if p.get('module') else '') + 'answered\n')
if cmd == 'rmmod qcom_smbx' and sudo:
    if p.get('module') != 'N':
        log('FORBIDDEN unload of an armed driver')
    p['module'] = ''
    end(0)
if cmd == 'systemctl is-active --quiet river-usb-awake':
    end(0 if p.get('awake') else 3)
if cmd.startswith('cat > '):
    end(0, hashlib.sha256(sys.stdin.buffer.read()).hexdigest() + '  -\n')
if cmd.startswith('systemd-run') and '--unit=river-usb-awake' in cmd:
    p['awake'] = fault('awake') != 'lost'
    end(0)
if cmd == 'mmcli -m any -K' and sudo:
    how = fault('modem')
    end(0, '' if how == 'silent' else f"modem.generic.model : x\nmodem.generic.state                            : {'failed' if how == 'failed' else 'locked'}\n")
if 'x16-outdoor' in cmd:                        # the end of "stay"
    if p['release'] != X16 or not p.get('awake') or not p['jobs'].get('last'):
        log('FORBIDDEN the timer ended too early')
    how = fault('outdoor')
    if how == 'lost':
        end(255)
    if how == 'asleep':                         # the sleep blocker did not start
        end(0, f'inactive\ninactive\ninactive\n{X16}\nanswered\n')
    if how == 'armed':                          # the restart timer is still there
        end(0, f'active\nactive\ninactive\n{X16}\nanswered\n')
    p['units'] = ['x16-outdoor']
    end(0, f'active\ninactive\ninactive\n{X16}\nanswered\n')
if 'x16-alone' in cmd and 'x16-awake' in cmd:
    p['units'] = ['x16-alone', 'x16-awake']
    end(0 if fault('alone') != 'lost' else 255)
m = re.match(r'systemd-run .*--unit=x16-(boot|voice|after|quiet|last) .*RuntimeMaxSec=\d+ .*sh -c', cmd)
if m and sudo:
    name, how = m[1], fault(m[1])
    if p['release'] != X16 or not p['units']:
        log('FORBIDDEN test outside riverX18, or without its own way home')
    rc, text = {'boot': (0, 'ok   all\n'), 'voice': (0, 'PASS card\nPASS as-built: started\nEND fails=0 routes off/off\n'), 'after': (0, 'ok   all\n'), 'last': (0, 'ok   all\n'),
                'quiet': (0, 'PASS all\nEND quiet profile in place\n')}[name]
    if how in ('fail', 'stop', 'traceback'):
        rc, text = {'fail': (1, 'ok   SPK Analog PCM Volume: ceiling 8, wanted 8\nFAIL one thing\nEND fails=1\n'), 'stop': (3, 'STOP one thing\n'), 'traceback': (1, TRACE)}[how]
    p['jobs'][name] = [now + 0.4, text + ('' if how == 'endless' else f'job-exit {rc}\n')]
    if how == 'crash':
        p['jobs'][name][1] = 'PASS card\n'
        p.update(crash=now + 0.6, reason=1)
    if how == 'crash-clean':
        p.update(crash=now + 0.6, reason=0)
        p['jobs'][name][1] = 'PASS card\n'
    if how == 'cable':
        p['jobs'][name][1] = ''
        p['cable'] = now + 5
    if how == 'dead':
        p['mode'] = 'gone'
    if how == 'module':
        p['module'] = 'N'
    if how == 'armed':
        p['module'] = 'Y'
    end(0)
m = re.match(r'uname -r; cat /tmp/voice/(\w+)\.txt', cmd)
if m:
    at, text = p['jobs'].get(m[1], [0, ''])
    end(0, p['release'] + '\n' + (text if now >= at else ''))
if 'check16.py home ' + p.get('disk', X15) + ';' in cmd and sudo:
    OFF = 'ok   riverX15: charge enable 00, no charging\n'
    how = fault('home')
    end(255 if how == 'lost' else 0, '' if how == 'lost' else {'fail': OFF + 'FAIL failed services: x\njob-exit 1\n', 'own': 'NOTE automatic charging is switched on; charge enable 01 belongs to it\nFAIL failed services: x\njob-exit 1\n',
        'traceback': TRACE + 'job-exit 1\n', 'unread': 'FAIL failed services: x\njob-exit 1\n', 'release': 'FAIL release x\n' + OFF + 'job-exit 1\n', 'stop': 'STOP charging is not off\njob-exit 3\n'}.get(how, 'ok   all\njob-exit 0\n'))
if cmd.startswith(('umask 022; mkdir -p /tmp/voice', 'cd /tmp/voice/out && tar', 'dmesg')) or 'journalctl' in cmd:
    end(0)
log('FORBIDDEN unknown command')
end(1)
