#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Fake ssh and fastboot for test_drivers.py: one phone in $FAKE/phone.json whose /boot and modules
are real folders. phone.sh runs for real on them, and what starts after a reboot is decided from
them by lk2nd_model.py. It opens no socket and no USB device."""
import fcntl
import hashlib
import json
import os
import re
import signal
import subprocess
import sys
import time
import uuid
from pathlib import Path

F = Path(os.environ['FAKE'])
NAME = os.path.basename(sys.argv[0])
sys.path.insert(0, os.environ['KIT'])
import lk2nd_model  # noqa: E402  (build/roadmap/install-x12)

REL = {'riverX12': '7.1.3-riverX12-g91c551eeacd7', 'riverX15': '7.1.3-riverX15-gdfd7223a42f1', 'river29': '7.1.3-river29-g8437cb0261ec',
       'postmarketOS': '7.1.3-msm8953'}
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


def power_on(mode, release=''):
    if p.get('left'):                        # a command left behind by a lost link ends with the restart
        try:
            os.killpg(p['left'], signal.SIGKILL)
        except ProcessLookupError:
            pass
        p['left'] = 0
    p.update(awake=False, mode=mode, release=release, ready=now + 0.4, boot_id=str(uuid.uuid4()))
    for f in (F / 'box').iterdir():          # /tmp is memory
        f.unlink()


def from_disk():
    """Motorola's fastboot stops once at a stored reason; then lk2nd reads the boot menu"""
    if p['reason']:
        p['reason'] = 0
        return power_on('fastboot')
    entry, why = lk2nd_model.decide(F / 'root/boot')
    log('lk2nd: ' + (entry['label'] if entry else why))
    if not entry:
        if fault('bad boot') == 'starts':        # lk2nd behaves unlike its source
            return power_on('up', REL['riverX12'])
        return power_on('lk2nd')
    if fault('start ' + entry['label']) == 'hang':
        return power_on('gone')
    power_on('up', REL[entry['label']])


ready = now >= p['ready']
if NAME == 'fastboot':
    a = sys.argv[1:]
    log(' '.join(re.sub(r'.*/', '', x) for x in a))
    if not ready or p['mode'] not in ('fastboot', 'lk2nd'):
        end(0 if a == ['devices'] else 1)
    if a == ['devices']:
        end(0, 'FAKE\tfastboot\n')
    if a[0] == 'getvar':
        v = {'product': 'river' if p['mode'] == 'fastboot' else 'lk2nd-msm8953', 'current-slot': p.get('slot', 'a'),
             'lk2nd:device': 'river'}[a[1]]
        end(0, err=f'{a[1]}: {v}\n')
    if a == ['reboot']:
        p['reason'] = 0
        from_disk()
        end(0)
    if a[0] == 'boot' and len(a) == 2 and os.path.exists(a[1]):
        if 'forcefastboot' in a[1]:
            power_on('lk2nd')
        elif p['mode'] == 'lk2nd':
            release = re.search(r'ramboot-(.*)\.img', a[1])[1]
            power_on('gone' if fault('ram ' + release) == 'hang' else 'up', release)
        end(0, 'OKAY\n')
    log('FORBIDDEN')
    end(1)

cmd = ' '.join(sys.argv[sys.argv.index('user@172.16.42.1') + 1:])
log(cmd.replace('\n', ' ')[:200])
if not ready or p['mode'] != 'up':
    end(255, err='ssh: timed out\n')
if cmd.startswith('sudo '):
    sys.stdin.readline()
    cmd = cmd.split('"" ', 1)[1]
if cmd == 'reboot':
    if p.get('module'):
        log('FORBIDDEN restart with a charger module')
    if fault('reboot') == 'lost':
        end(255)
    from_disk()
    end(255)
if cmd == 'reboot bootloader':
    if p.get('module'):
        log('FORBIDDEN restart with a charger module')
    if fault('bootloader') == 'hang':           # as in 6 of 306 cases: comes back by itself with a normal start
        p['reason'] = 0
        from_disk()
        end(255)
    p['reason'] = 1
    power_on('fastboot')
    p['reason'] = 1
    end(255)
if cmd == 'uname -r':
    end(0, p['release'] + '\n')
if cmd.startswith('cat /proc/sys/kernel/random/boot_id'):
    end(0, p['boot_id'] + '\n')
if '/sys/module/$m' in cmd:
    end(0, p.get('module', '') + 'answered\n')
if '/run/systemd/transient/river-*' in cmd:
    end(0, p.get('unit', '') + 'answered\n')
if cmd == 'systemctl is-active --quiet river-usb-awake':
    end(0 if p.get('awake') else 3)
if cmd.startswith('cat > /tmp/river-usb-awake.sh'):
    end(0, hashlib.sha256(sys.stdin.buffer.read()).hexdigest() + '  -\n')
if cmd.startswith('systemd-run') and '--unit=river-usb-awake' in cmd:
    p['awake'] = True
    end(0)
if cmd.startswith('systemctl --failed'):
    end(0)
if 'python3 ' in cmd and 'check-phone.py' in cmd:
    what = re.search(r'check-phone.py (\w+)', cmd)[1]
    bad = fault(f"{what} {p['release'].split('-')[1]}")
    text = 'ok   all\n' if what != 'rest' else (
        f"PART bluetooth {'no' if bad == 'no-bluetooth' else 'yes'}\nPART video-decoder no x\nMODULE btqca\n")
    if bad == 'fail':
        text += 'FAIL touch\n'
    end(0, text + f"phone-exit {1 if bad == 'fail' else 0}\n")
box = str(F / 'box')
cmd = cmd.replace('/tmp/x15inst', box)
if cmd.startswith("sh -c 'sh " + box + '/phone.sh'):
    verb = cmd.split('phone.sh ')[1].split(';')[0].split()[0]
    bad = fault(verb)
    if bad == 'cable':                       # the command runs, the answer is lost
        subprocess.run(cmd, shell=True, env=dict(os.environ, ROOT=str(F / 'root'), RELEASE=p['release'], PATH=str(F / 'phonebin') + ':/usr/bin:/bin'), capture_output=True)
        end(255)
    if bad == 'lost':                        # the command never starts
        end(255)
    if bad in ('late', 'slow', 'stuck'):     # the link is gone, and the command goes on without it
        new = F / 'root/boot/extlinux/extlinux.conf.new'
        env = dict(os.environ, ROOT=str(F / 'root'), RELEASE=p['release'], PATH=str(F / 'phonebin') + ':/usr/bin:/bin')
        if bad != 'late':                    # sync (a stand-in) takes this long once the new menu lies beside the old one
            env['SLOW'] = {'slow': '2', 'stuck': '60'}[bad]
        left = os.fork()
        if not left:
            os.setsid()
            lock.close()
            null = os.open('/dev/null', os.O_RDWR)
            for fd in (0, 1, 2):
                os.dup2(null, fd)
            if bad == 'late':                # it even starts late: nothing to be seen before
                time.sleep(2)
            os.execvpe('dash', ['dash', '-c', cmd + f'; echo ended >> {F}/calls'], env)
        while bad != 'late' and not new.exists():
            time.sleep(0.02)
        p['left'] = left
        end(255)
env = dict(os.environ, ROOT=str(F / 'root'), RELEASE=p['release'], PATH=str(F / 'phonebin') + ':/usr/bin:/bin')
r = subprocess.run(['dash', '-c', cmd], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
end(r.returncode, r.stdout)
