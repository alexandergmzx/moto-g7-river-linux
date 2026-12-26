#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Fake ssh and fastboot for test_kit.py: one phone in $FAKE/phone.json, with a room to play and record in. Opens no socket and no USB device."""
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
BOX = '/tmp/x17s'
TRACE = 'Traceback (most recent call last):\n  File "x", line 1\nFileNotFoundError: x\n'
X15, X17 = '7.1.3-riverX15-gdfd7223a42f1', '7.1.3-riverX17b'
now = time.time()
lock = open(F / 'fake.lock', 'w')
fcntl.flock(lock, fcntl.LOCK_EX)
p = json.loads((F / 'phone.json').read_text())


def save():
    (F / 'phone.json.new').write_text(json.dumps(p))
    os.replace(F / 'phone.json.new', F / 'phone.json')


def room(kind, way, name, how):
    """What the phone's microphone records, as a WAV file"""
    import importlib.util
    import numpy as np
    spec = importlib.util.spec_from_file_location('measure', os.environ['MEASURE'])
    M = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(M)
    rng = np.random.default_rng(3)
    if kind == 'speaker':
        x = M.A.read_wav(F / 'box' / name)[:, 0] * 10 ** (-20 / 20) * (10 ** ((15 if how == 'louder' else 2) / 20) if way == 'dsp' else 1)       # the firmware is 2 dB louder here
        if how == 'distorted':
            x = np.clip(x, -np.abs(x).max() / 3, np.abs(x).max() / 3)
        if how == 'mute':
            x = x * 0
        x = M.pad(x, 0.9, 2.5)
        if how.startswith('knock'):          # 0.15 s of noise during this tone
            at = round((0.9 + M.LEAD + M.A.tone_starts()[int(how[5:])] + 0.1) * 48000)
            x[at:at + 7200] += 10 ** (-45 / 20) * rng.standard_normal(7200)
        x += 10 ** ((-40 if how == 'loud room' else -75) / 20) * rng.standard_normal(len(x))
    else:
        more = 10 ** (12 / 20) if way == '44' else 1
        t = np.arange(9 * 48000) / 48000
        voice = 0 if name.startswith('room') or how == 'nobody speaks' else 10 ** ((-10 if name.startswith('loud') and how == 'shout' else -30 if name.startswith('loud') else -48) / 20)
        voice = 0.5 / more if how == 'too loud' else voice
        x = more * (voice * 1.41 * (np.sin(4 * t) > 0) * np.sin(1400 * t) + 10 ** ((-60 if how == 'other room' else -74) / 20) * rng.standard_normal(len(t)))
    path = F / f'room-{os.getpid()}.wav'
    M.A.write_wav(path, x)
    return path.read_bytes()


def end(rc, text='', err=''):
    save()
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
    power_on('gone' if fault('disk') == 'hang' else 'up', X15)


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
        elif p['mode'] == 'lk2nd' and a[1].endswith(f'/ramboot-{X17}.img'):
            how = fault('ram')
            p['reason'] = 0 if how == 'crash' else 1        # as seen on the phone: the first restart after a RAM boot may stop in fastboot
            if how == 'crash':
                from_disk()
            else:
                power_on('gone' if how == 'hang' else 'up', X17)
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
    data = sys.stdin.buffer.read()
    m = re.match(r'cat > ' + BOX + r'/([\w.-]+\.wav);', cmd)
    if m:
        (F / 'box').mkdir(exist_ok=True)
        (F / 'box' / m[1]).write_bytes(data)
    end(0, hashlib.sha256(data).hexdigest() + '  -\n')
if cmd.startswith('systemd-run') and '--unit=river-usb-awake' in cmd:
    p['awake'] = fault('awake') != 'lost'
    end(0)
if 'x17-alone' in cmd and 'x17-awake' in cmd:
    p['units'] = ['x17-alone', 'x17-awake']
    end(0 if fault('alone') != 'lost' else 255)
m = re.match(r'systemd-run .*--unit=x17-(boot|off|after) .*RuntimeMaxSec=\d+ .*sh -c', cmd)
if m and sudo:
    name, how = m[1], fault(m[1])
    if p['release'] != X17 or not p['units']:
        log('FORBIDDEN test outside riverX17b, or without its own way home')
    if name == 'off':
        p['fw'] = ''
    rc, text = {'boot': (0, 'ok   all\n'), 'off': (0, 'RESULT {"off": true}\n'), 'after': (0, 'ok   all\n')}[name]
    if how in ('fail', 'stop', 'traceback'):
        rc, text = {'fail': (1, 'ok   amp_fw is off\nFAIL one thing\n'), 'stop': (3, 'STOP one thing\nRESULT {"stop": "not put back: x"}\n'), 'traceback': (1, TRACE)}[how]
    p['jobs'][name] = [now + 0.4, text + ('' if how == 'endless' else f'job-exit {rc}\n')]
    if how == 'module':
        p['module'] = 'N'
    if how == 'armed':
        p['module'] = 'Y'
    end(0)
m = re.match(r'python3 -I -B ' + BOX + r'/sound17\.py (\w+) ?(.*)$', cmd)
if m and sudo:
    name, args = m[1], m[2].split()
    if p['release'] != X17 or not p['units']:
        log('FORBIDDEN sound outside riverX17b, or without its own way home')
    how, answer = fault(name), {}

    def free(seconds):
        """The phone works: others may ask it meanwhile. False if "stop" came"""
        for _ in range(int(seconds * 20)):
            save()
            fcntl.flock(lock, fcntl.LOCK_UN)
            time.sleep(0.05)
            fcntl.flock(lock, fcntl.LOCK_EX)
            p.clear()
            p.update(json.loads((F / 'phone.json').read_text()))
            if p.get('stop'):
                p['stop'] = 0
                return False
        return True
    if how == 'crash':
        p.update(crash=now + 0.3, reason=1)
        end(255)
    if how == 'cable':                          # the link is away for a while, the phone goes on
        p['cable'] = now + 1.5
        end(255)
    if how == 'dead':
        p['mode'] = 'gone'
        end(255)
    if how == 'refuse':
        end(1, 'RESULT {"refused": "x"}\n')
    if how == 'garbage':
        end(0, 'Traceback\n')
    if how and how.startswith('stop:'):
        end(3, 'RESULT ' + json.dumps({'stop': how[5:]}) + '\n')
    if name == 'stop':
        p['stop'] = p.get('playing', 0)
        end(0, 'RESULT {"stopped": true}\n')
    if name in ('prepare', 'cal'):
        p['fw'] = 'low' if args == ['low'] else 'true'
        answer = {'cal_r': 0x2602 if args == ['low'] else 0x26c9, 'true_r': 0x26c9}
    elif not p.get('fw'):
        log('FORBIDDEN sound without the firmware')
    if name == 'play':
        path, file, out = args
        source = Path(file).name
        with open(F / 'heard', 'a') as h:
            h.write(f'{path} {source} {p["fw"]}\n')
        if out != '-':
            p.setdefault('recordings', {})[Path(out).name] = ['speaker', path, source, how or '']
        p['playing'] = 1
        if not free(4 if how == 'long' else 0.1):
            p['playing'] = 0
            end(3, 'RESULT {"stop": "interrupted"}\n')
        p['playing'] = 0
        rows = []
        if path == 'dsp':
            hot = {'low': 5.4 if not p.get('deaf') else 0}.get(p['fw'], 0)
            silent = p.get('silent')            # what the value does without a signal: falls back to the start value
            for i in range(26):
                t = 1.8 + 0.6 * i
                rows.append({'t': t, 'temp': 23 if silent and not 4 <= t < 8.6 or p.get('stuck') else (30 if t < 4 else 32 if t < 8.6 else 30.5) + hot, 'exc': 0.01 if t < 4 else 0.08, 'hot': 33, 'beat': i})
        answer = {'seconds': 8, 'loud': 4, 'readings': rows, 'refused': bool(p.get('guards') and p['fw'] == 'low'), 'underruns': 3 if how == 'underrun' else 0, 'interrupts': 0, 'board': {}}
    if name == 'mic':
        p.setdefault('recordings', {})[Path(args[2]).name] = ['mic', args[0], Path(args[2]).name, how or '']
        sys.stdout.write('OPEN\n')
        sys.stdout.flush()
        p['playing'] = 1
        free(0.4)
        p['playing'] = 0
        answer = {'volume': int(args[0]), 'begin': 1.1, 'reads': 9}
    end(0, 'PASS one thing\nRESULT ' + json.dumps(answer) + '\n')
m = re.match(r'cat ' + BOX + r'/([\w.-]+\.wav)$', cmd)
if m:
    sys.stdout.flush()
    data = room(*p['recordings'][m[1]])
    if p.get('slow copy') == m[1]:         # time to click while it is copied
        time.sleep(2.5)
    sys.stdout.buffer.write(data)
    end(0)
if cmd.startswith(f'python3 -I {BOX}/buzz.py ') and sudo:
    end(0)
m = re.match(r'uname -r; cat /tmp/x17s/(\w+)\.txt', cmd)
if m:
    at, text = p['jobs'].get(m[1], [0, ''])
    end(0, p['release'] + '\n' + (text if now >= at else ''))
if 'check17.py home ' + X15 in cmd and sudo:
    HOME = 'ok   riverX15: charge enable 00, no charging\n'
    how = fault('home')
    end(255 if how == 'lost' else 0, '' if how == 'lost' else {'fail': HOME + 'FAIL failed services: x\njob-exit 1\n', 'own': 'NOTE automatic charging is switched on; charge enable 01 belongs to it\nFAIL failed services: x\njob-exit 1\n',
        'traceback': TRACE + 'job-exit 1\n', 'unread': 'FAIL failed services: x\njob-exit 1\n', 'release': 'FAIL release x\n' + HOME + 'job-exit 1\n', 'stop': 'STOP charging is not off\njob-exit 3\n'}.get(how, 'ok   all\njob-exit 0\n'))
if cmd.startswith(('umask 022; mkdir -p /tmp/x17s/fw', 'dmesg', "sh -c 'cat /proc/asound/cards /proc/asound/pcm;")) or 'journalctl' in cmd:
    end(0)
log('FORBIDDEN unknown command')
end(1)
