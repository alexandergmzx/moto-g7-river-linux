#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Host test of build/riverX18/run.sh with its real files and a fake phone (fake.py). Start it through run.sh of this folder."""
import fcntl
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
K = 'build/riverX18'
KIT = REPO / K
work = Path(sys.argv[1])
assert os.getpid() < 200, 'start it with run.sh'
X12, X15, X16 = '7.1.3-riverX12-g91c551eeacd7', '7.1.3-riverX15-gdfd7223a42f1', '7.1.3-riverX18'
IMAGE = next(x[10:74] for x in (KIT / 'run.sh').read_text().splitlines() if x.startswith('image_sum='))
RECORD = 'devices/river/approvals/riverX18.md'
LOCK = 'build/river-charge-own/state/lock'
passed = failed = count = 0
mutex = threading.Lock()


def check(ok, text, detail=''):
    global passed, failed
    if ok:
        passed += 1
    else:
        failed += 1
        print('FAIL', text, '\n' + str(detail)[-3500:], flush=True)


def put(path, text, mode=0o755):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(mode)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def each(do, cases):
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(lambda c: do(*c), cases))


class Lab:
    def __init__(self, **phone):
        global count
        with mutex:
            count += 1
            n = count
        self.r, self.f = work / f'{n}/repo', work / f'{n}/fake'
        r, f = self.r, self.f
        (r / K).mkdir(parents=True)
        for n in KIT.iterdir():
            if n.name in ('out', 'linux', 'riverX18.patch'):
                (r / K / n.name).symlink_to(n)
            elif n.name in ('phone', 'ucm', 'tests'):
                shutil.copytree(n, r / K / n.name)
            elif n.is_file():
                shutil.copy(n, r / K / n.name)
        for n in ('artifacts', 'build/riverX15/phone.py', 'build/riverX12/accept-phone.py', 'build/riverX15-daily/check-phone.py', 'build/riverX18-daily/files', 'build/river-charger/bite-sudo.py', 'devices/river/fixes'):
            (r / n).parent.mkdir(parents=True, exist_ok=True)
            (r / n).symlink_to(REPO / n)
        # The two scripts that would talk to a phone or read the real backups are stand-ins, with their sums in the kit's list
        put(r / 'scripts/river-battery-check.sh', '#!/bin/sh\ncat "$FAKE/battery" 2>/dev/null && exit 1\ncat "$FAKE/volts" 2>/dev/null || echo "battery: V 3.975 V, I 0 mA, V_est 3.975 V, temp 30.0 C"\necho "battery: OK ($1)"\n')
        put(r / 'scripts/river-rootfs-backup.sh', '#!/bin/sh\n[ "$1" = --verify ] && [ ! -e "$2/BAD" ]\n')
        put(r / 'devices/river/private.md', '- sudo PIN: `<PIN>`\n')
        self.sums()
        (r / LOCK).parent.mkdir(parents=True)
        self.backup = r / f'backups/river/{date.today()}-rootfs'
        put(self.backup / 'listing.jsonl', '{}')
        put(self.backup / 'SHA256SUMS', 'a  b\n')
        for n in ('ssh', 'fastboot'):
            put(f / 'bin' / n, (HERE / 'fake.py').read_text())
        put(f / 'bin/systemd-inhibit', '#!/bin/bash\nwhile [[ $1 == --* ]]; do shift; done\nexec "$@"\n')
        self.phone = {'mode': 'up', 'release': X15, 'reason': 0, 'ready': 0, 'boot_id': 'first', 'n': {}, 'faults': {}, 'state': [], 'enable': '00', 'jobs': {}, 'units': []}
        self.save(**phone)

    def sums(self):
        s = self.r / K / 'SHA256SUMS'
        # The scripts as they are now: whether they are the recorded ones is what "run.sh check" says, not this test
        text = [f'{sha(self.r / K / x[66:])}  {x[66:]}' if re.search(r'\.(sh|py|conf)$', x) and 'linux' not in x else x for x in (KIT / 'SHA256SUMS').read_text().splitlines()]
        s.write_text('\n'.join(text) + '\n')
        self.paper = f'| image | `{IMAGE}` |\n| `SHA256SUMS` | `{sha(s)}` |\n\nApproval: approved by a test\nApproval part B: approved by a test\n'
        put(self.r / RECORD, self.paper)

    def save(self, **kw):
        self.phone.update(kw)
        (self.f / 'phone.json').write_text(json.dumps(self.phone))

    def load(self):
        self.phone = json.loads((self.f / 'phone.json').read_text())
        return self.phone

    def env(self):
        return dict(PATH=f"{self.f / 'bin'}:/usr/bin:/bin:/usr/sbin", HOME='/nonexistent', FAKE=str(self.f), T_HOME='6', T_ALL='30', T_SETTLE='0', T_PRODUCT='4', T_BOOT='4',
                    T_POLL='0.2', T_AGAIN='3', T_SURE='3', T_LOST='3', T_CHECK='1', T_VOICE='1', T_QUIET='1', T_GRACE='2')

    def start(self, verb):
        return subprocess.Popen([self.r / K / 'run.sh', verb], env=self.env(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, start_new_session=True,
                                preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL))     # a background job starts with it ignored

    def run(self, *args):
        p = subprocess.run([self.r / K / 'run.sh', *args], env=self.env(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=150)
        return p.returncode, p.stdout

    def calls(self):
        c = self.f / 'calls'
        return c.read_text() if c.exists() else ''

    def pending(self):
        return (self.r / K / 'state/PENDING').exists()

    def at_home(self, text, out=''):
        p = self.load()
        c = self.calls()
        check(p['mode'] == 'up' and p['release'] == X15 and not p.get('crash') and not self.pending(), text + ': back', f'{out}\n{p}\n{c}')
        self.clean(text)

    def clean(self, text):
        c = self.calls()
        check('FORBIDDEN' not in c and not any(w in c for w in ('flash:', ' erase', 'set_active', 'fastboot flash', 'river_arm=', 'modprobe', 'insmod', 'aplay')), text + ': nothing forbidden', c)

    def reboots(self):
        return self.calls().count('fastboot reboot\n')


def gates():
    def refused(text, change, want):
        lab = Lab()
        change(lab)
        for verb in ('run', 'check'):
            rc, out = lab.run(verb)
            check(rc == 2 and want in out and lab.calls() == '', f'{verb}: {text}', out + lab.calls())
    lab = Lab()
    rc, out = lab.run('check')
    check(rc == 0 and out.count('ok   ') == 3 and 'ready' in out and lab.calls() == '', 'check: ready', out)
    refused('no record', lambda l: (l.r / RECORD).unlink(), 'MISSING record')
    refused('pending', lambda l: put(l.r / RECORD, l.paper.replace('approved', 'pending')), 'MISSING approval')
    refused('two lines', lambda l: put(l.r / RECORD, l.paper + 'Approval: approved\n'), 'MISSING approval')
    refused('inside a line', lambda l: put(l.r / RECORD, l.paper.replace('Approval:', 'x Approval:')), 'MISSING approval')
    refused('another image', lambda l: put(l.r / RECORD, l.paper.replace('`' + IMAGE, '`' + '0' * 64)), 'MISSING image sum')
    refused('another kit', lambda l: put(l.r / RECORD, l.paper.replace('SHA256SUMS` | `', 'SHA256SUMS` | `0')), 'MISSING kit')
    refused('an edited script', lambda l: put(l.r / K / 'phone/voice-nosim.sh', '#\n'), 'a sum is wrong')

    def image(lab):
        o = lab.r / K / 'out'
        o.unlink()
        shutil.copytree(KIT / 'out/accept', o / 'accept')
        for n in ('build', 'modules-7.1.3-riverX18.tar'):
            (o / n).symlink_to(KIT / 'out' / n)
        with open(o / f'accept/ramboot-{X16}.img', 'r+b') as f:
            f.write(b'x')
    refused('a damaged image', image, 'MISSING image')
    refused('an old backup', lambda l: os.rename(l.backup, l.backup.with_name(f'{date.today() - timedelta(days=5)}-rootfs')), 'MISSING fresh')
    refused('an unfinished backup', lambda l: os.rename(l.backup, l.backup.with_name(l.backup.name + '.partial')), 'MISSING root filesystem')
    refused('a damaged backup', lambda l: put(l.backup / 'BAD', ''), 'fails its check')
    for a in ((), ('go',), ('run', 'x')):
        check(Lab().run(*a)[0] == 2, f'usage {a}')

    def busy(text, want, change=lambda l: None, left=False, **phone):
        lab = Lab(**phone)
        change(lab)
        rc, out = lab.run('run')
        check(rc == 2 and want in out and 'reboot' not in lab.calls() and lab.pending() == left, 'refused: ' + text, out + lab.calls())
    busy('riverX12 runs', 'does not run riverX15', release=X12)
    busy('no phone', 'does not run riverX15', mode='gone')
    busy('charger module', 'charging.sh off', state=['module qcom_smbx Y'])
    busy('charging switched on', 'charging.sh off', state=['charging switched-on'])
    busy('charge enable 01', 'does not read 00', enable='01')
    busy('another unit', 'another run owns', state=['unit river-battguard.service'])
    busy('battery', 'battery', change=lambda l: put(l.f / 'battery', 'battery: REFUSE\n'))
    busy('an unproven run before, or riverX18 stays', 'run.sh home first', left=True, change=lambda l: put(l.r / K / 'state/PENDING', 'x\n'))
    # Part B has its own line; part A's is not enough, and the other way round
    line = 'Approval part B: approved by a test\n'
    for text, paper in (('missing', lambda p: p.replace(line, '')), ('pending', lambda p: p.replace(line, 'Approval part B: pending\n')),
                        ('twice', lambda p: p + line), ('inside a line', lambda p: p.replace(line, 'x ' + line)), ('part A pending', lambda p: p.replace('Approval: approved', 'Approval: pending'))):
        lab = Lab()
        put(lab.r / RECORD, paper(lab.paper))
        rc, out = lab.run('stay')
        check(rc == 2 and 'MISSING approval' in out and lab.calls() == '', 'stay refused, part B ' + text, out + lab.calls())
        if text != 'part A pending':
            rc, out = lab.run('check')
            check(rc == 0 and 'ready: run.sh run' in out and 'not ready: run.sh stay' in out, 'check says so, part B ' + text, out)
    for text, volts in (('low', 'battery: V 3.880 V, I 0 mA, V_est 3.880 V, temp 30.0 C'), ('not told', 'battery: something')):
        lab = Lab()
        put(lab.f / 'volts', volts + '\n')
        rc, out = lab.run('stay')
        check(rc == 2 and 'Charge first' in out and 'reboot' not in lab.calls() and not lab.pending(), 'stay refused, battery ' + text, out + lab.calls())
    lab = Lab()
    with open(lab.r / LOCK, 'w') as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        for verb in ('run', 'home'):
            rc, out = lab.run(verb)
            check(rc == 2 and 'another command holds the phone' in out and lab.calls() == '', f'{verb} while a charge runs', out)
    put(lab.r / 'build/mobian/start.sh', 'sleep 60; exit\n')
    other = subprocess.Popen(['bash', 'build/mobian/start.sh'], cwd=lab.r, start_new_session=True)
    time.sleep(0.3)
    rc, out = lab.run('run')
    check(rc == 2 and 'another phone run is active' in out and lab.calls() == '', 'another kit runs', out)
    os.killpg(other.pid, signal.SIGKILL)
    other.wait()


def runs():
    lab = Lab(awake=True)
    rc, out = lab.run('run')
    print(out, flush=True)
    check(rc == 0 and 'RESULT 0: PASSED' in out and 'helper runs again' in out and lab.load()['awake'], 'a whole run', out + lab.calls())
    check(lab.reboots() == 1, 'exactly one fastboot reboot after the stop in fastboot', lab.calls())
    lab.at_home('a whole run', out)

    def goes_home(text, faults, code, want):
        lab = Lab(faults=faults)
        rc, out = lab.run('run')
        check(rc == code and want in out, f'{text}: exit {rc}', out + lab.calls())
        lab.at_home(text, out)
        check(lab.reboots() <= 1, f'{text}: at most one fastboot reboot', lab.calls())
        if faults.get('boot') in ('stop', 'endless', 'traceback') or 'alone' in faults:
            check('x16-voice' not in lab.calls(), f'{text}: no voice test', lab.calls())
    each(goes_home, (
            ('hang into fastboot, then a second try', {'reboot bootloader#1': 'hang'}, 0, 'PASSED'),
            ('hang into fastboot twice', {'reboot bootloader': 'hang'}, 1, 'did not start'),
            ('the restart into fastboot is lost', {'reboot bootloader': 'lost'}, 1, 'did not start'),
            ('stuck in Motorola fastboot', {'loader': 'stuck'}, 1, 'lk2nd did not come up'),
            ('crash at the start', {'ram': 'crash'}, 1, 'did not stay up'),
            ('a check fails', {'boot': 'fail'}, 1, 'NOT PASSED'),
            ('a check says stop', {'boot': 'stop'}, 1, 'the checks after the start'),
            ('an error inside the checks', {'boot': 'traceback'}, 1, 'did not reach the speaker ceilings'),
            ('the checks never end', {'boot': 'endless'}, 1, 'no end in time'),
            ('the voice test fails', {'voice': 'fail'}, 1, 'NOT PASSED'),
            ('the voice test never ends', {'voice': 'endless'}, 1, 'no end in time'),
            ('crash in the voice test, stops in fastboot', {'voice': 'crash'}, 1, 'NOT PASSED'),
            ('crash in the voice test, starts by itself', {'voice': 'crash-clean'}, 1, 'restarted by itself'),
            ('the link is lost and comes back', {'voice': 'cable'}, 1, 'stopped answering'),
            ('a new warning after the test', {'after': 'fail'}, 1, 'FAIL after the test'),
            ('no way home of its own', {'alone': 'lost'}, 1, 'own way home'),
            ('a lost restart request', {'reboot#1': 'lost'}, 0, 'request 2'),
            ('an unarmed charger module appears', {'after': 'module'}, 0, 'unloading it'),
            ('a failed service on riverX15', {'home': 'fail'}, 1, 'RESULT 1: the voice path passed, but a check on riverX15 failed; riverX15 runs'),
            ('a failed service on riverX15, charging switched on', {'home': 'own'}, 1, 'RESULT 1: the voice path passed, but a check on riverX15 failed; riverX15 runs'),
            ('the proof is lost once', {'home#1': 'lost'}, 0, 'PASSED')))
    for text, phone, want in (('the helper does not start again', dict(awake=True, faults={'awake': 'lost'}), 'RESULT 1: the voice path passed, but the stay-awake helper did not start; riverX15 runs'),
                              ('a service had failed before', dict(state=['failed old.service'], faults={'home': 'fail'}), 'NOTE already failed on riverX15 before the run: old.service')):
        lab = Lab(**phone)
        rc, out = lab.run('run')
        check(rc == 1 and want in out and 'RESULT 1: PASSED' not in out, f'{text}: exit {rc}', out + lab.calls())
        lab.at_home(text, out)
    lab = Lab(slot='b')
    rc, out = lab.run('run')
    check(rc == 1 and 'slot is not a' in out and 'fastboot boot' not in lab.calls(), 'slot b', out)
    lab.at_home('slot b', out)

    # Not home: said so, and "home" does the rest
    def not_home(text, faults, want):
        lab = Lab(faults=faults)
        rc, out = lab.run('run')
        check(rc == 4 and want in out and lab.pending(), f'{text}: exit {rc}', out + lab.calls())
        lab.clean(text)
        p = lab.load()
        lab.save(faults={}, module='', **({'mode': 'up', 'release': X15, 'boot_id': 'by hand', 'ready': 0} if p['mode'] == 'gone' else {}))
        rc, out = lab.run('home')
        check(rc == 0, f'{text}, then home: exit {rc}', out)
        lab.at_home(text + ', then home', out)
    each(not_home, (('riverX18 hangs at the start', {'ram': 'hang'}, 'Never both volume keys'), ('riverX18 dies in the test', {'voice': 'dead'}, 'Never both volume keys'),
                               ('riverX15 hangs', {'disk': 'hang'}, 'install.sh undo'), ('three lost requests', {'reboot': 'lost'}, 'after three restart requests'),
                               ('fastboot does not let go', {'fastboot reboot': 'stuck'}, 'after two'), ('charging not shown off on riverX15', {'home': 'stop'}, 'pull the cable'),
                               ('an armed charger module', {'after': 'armed'}, 'no restart'),
                               ('an error inside the proof', {'home': 'traceback'}, 'pull the cable'), ('charge enable not read on riverX15', {'home': 'unread'}, 'pull the cable'),
                               ('another release at the proof', {'home': 'release'}, 'pull the cable')))


def installed():
    """riverX18 is the default on the disk (build/riverX18-daily): no start from RAM, and "home" is a fresh start of riverX18"""
    def lab_(**kw):
        lab = Lab(**{'release': X16, 'disk': X16, **kw})
        put(lab.r / 'build/riverX18-daily/state/INSTALLED', '')
        return lab

    def home(lab, text, out, fresh=True):
        p, c = lab.load(), lab.calls()
        check(p['mode'] == 'up' and p['release'] == X16 and (p['boot_id'] != 'first') == fresh and not p['units'] and not lab.pending(), f'{text}: a fresh riverX18', f'{out}\n{p}\n{c}')
        check('fastboot boot' not in c and 'reboot bootloader' not in c, f'{text}: nothing from RAM', c)
        lab.clean(text)
    lab = lab_(awake=True)
    rc, out = lab.run('stay')
    p, c = lab.load(), lab.calls()
    check(rc == 0 and 'riverX18 runs and stays' in out and p['boot_id'] == 'first' and p['units'] == ['x16-outdoor'] and p['awake'], 'installed, stays without any restart', out + c)
    check('check16.py installed 7.1.3-riverX18 /tmp/voice/modules.sums' in c and 'cat > /tmp/voice/modules.sums' in c and 'check16.py boot' not in c, 'installed: the checks of the installed kernel', c)
    lab.clean('installed, stays')
    rc, out = lab.run('home')
    check(rc == 0 and out.count('restart, request') == 1 and 'riverX18 runs' in out, 'installed, home after a stay', out)
    home(lab, 'installed, home after a stay', out)
    lab = lab_()
    rc, out = lab.run('stay')
    lab.save(boot_id='after a crash', units=[], awake=False)
    rc, out = lab.run('home')
    check(rc == 0 and 'request 1' not in out, 'installed, home after a restart outside', out)
    home(lab, 'installed, home after a restart outside', out)
    lab = lab_()
    rc, out = lab.run('run')
    check(rc == 0 and 'PASSED' in out, 'installed, run', out + lab.calls())
    home(lab, 'installed, run', out)
    lab = lab_(release=X15)
    rc, out = lab.run('stay')
    check(rc == 2 and 'does not run riverX18' in out, 'installed, but riverX15 runs', out)
    for text, faults, want in (('a check fails', {'boot': 'fail'}, 'NOT PASSED'), ('the voice test fails', {'voice': 'fail'}, 'NOT PASSED'), ('crash in the voice test', {'voice': 'crash-clean'}, 'restarted by itself'),
                               ('the profile stops', {'quiet': 'stop'}, 'not in place'), ('no SIM seen', {'modem': 'failed'}, 'does not see a SIM'), ('a lost restart request', {'voice': 'fail', 'reboot#1': 'lost'}, 'request 2')):
        lab = lab_(faults=faults)
        rc, out = lab.run('stay')
        check(rc == 1 and want in out and 'and stays' not in out, f'installed, {text}: exit {rc}', out + lab.calls())
        home(lab, f'installed, {text}', out)
    lab = lab_(faults={'voice': 'fail', 'reboot': 'lost'})
    rc, out = lab.run('stay')
    check(rc == 4 and 'NOT back yet' in out and lab.pending(), f'installed, no restart at all: exit {rc}', out)


def stays():
    """Part B: riverX18 stays only after every check, without its restart timer; anything else goes back"""
    lab = Lab(awake=True)
    rc, out = lab.run('stay')
    print(out, flush=True)
    p, c = lab.load(), lab.calls()
    check(rc == 0 and 'RESULT 0: riverX18 runs and stays' in out and 'run.sh home' in out, 'stays', out + c)
    check(p['mode'] == 'up' and p['release'] == X16 and p['units'] == ['x16-outdoor'] and p['awake'], 'riverX18 runs, only the sleep blocker and the helper are left', p)
    check('sudo -S -p "" reboot\n' not in c and lab.reboots() == 0, 'no restart after the start of riverX18', c)
    order = [c.index(w) for w in ('--unit=x16-alone', 'unit=x16-boot', 'unit=x16-voice', 'unit=x16-after', 'cat > /tmp/voice/quiet-profile.sh', 'cat > /tmp/voice/HiFi-calltest.conf',
                                  'unit=x16-quiet', 'unit=x16-last', 'unit=river-usb-awake', 'systemctl stop x16-alone.timer')]
    check(order == sorted(order), 'the timer ends last', order)
    check('-c \'{ sh /tmp/voice/mic-supply.sh && python3 -I -B /tmp/voice/check16.py boot' in c and c.index('cat > /tmp/voice/mic-proof.py') < c.index('unit=x16-boot'), 'the microphone supply before the checks', c)
    lab.clean('stays')
    check(lab.pending(), 'the way back is still open')
    for verb in ('run', 'stay'):
        rc, out = lab.run(verb)
        check(rc == 2 and 'run.sh home first' in out, f'{verb} while riverX18 stays', out)
    check(lab.load()['boot_id'] == p['boot_id'], 'untouched by the refusals')
    rc, out = lab.run('home')
    check(rc == 0 and lab.load()['awake'], 'home after a stay', out)
    lab.at_home('home after a stay', out)
    # Outside something restarted the phone: riverX15 runs already
    lab = Lab()
    rc, out = lab.run('stay')
    check(rc == 0 and lab.load()['awake'], 'stays, the helper did not run before', out)
    lab.save(release=X15, boot_id='after a crash', units=[], awake=False)
    rc, out = lab.run('home')
    check(rc == 0 and lab.reboots() == 0 and 'request 1' not in out, 'home after a restart outside', out)
    lab.at_home('home after a restart outside', out)

    def goes_home(text, faults, want):
        lab = Lab(faults=faults)
        rc, out = lab.run('stay')
        check(rc == 1 and want in out and 'and stays' not in out, f'stay, {text}: exit {rc}', out + lab.calls())
        lab.at_home('stay, ' + text, out)
        if 'quiet' not in faults and 'last' not in faults and 'awake' not in faults and 'outdoor' not in faults:
            check('x16-quiet' not in lab.calls() and 'x16-outdoor' not in lab.calls(), f'stay, {text}: no quiet profile', lab.calls())
    each(goes_home, (
        ('a check fails', {'boot': 'fail'}, 'NOT PASSED'), ('a check says stop', {'boot': 'stop'}, 'the checks after the start'), ('the voice test fails', {'voice': 'fail'}, 'NOT PASSED'),
        ('a warning after the test', {'after': 'fail'}, 'NOT PASSED'), ('crash in the voice test', {'voice': 'crash'}, 'NOT PASSED'),
        ('the profile stops', {'quiet': 'stop'}, 'not in place: exit 3'), ('the profile never ends', {'quiet': 'endless'}, 'no end in time'), ('crash at the profile', {'quiet': 'crash-clean'}, 'restarted by itself'),
        ('a warning after the profile', {'last': 'fail'}, 'the check after the quiet profile'), ('no stay-awake helper', {'awake': 'lost'}, 'the stay-awake helper did not start'),
        ('the timer cannot be ended', {'outdoor': 'armed'}, 'could not be ended'), ('no sleep blocker', {'outdoor': 'asleep'}, 'could not be ended'), ('the answer is lost', {'outdoor': 'lost'}, 'could not be ended')))

    def stopped(word, sig):
        lab = Lab()
        p = lab.start('stay')
        until = time.time() + 60
        while word not in lab.calls() and time.time() < until:
            time.sleep(0.02)
        os.killpg(p.pid, sig)
        out = p.communicate(timeout=120)[0]
        check(p.returncode == 1, f'stay, {sig.name} at "{word}": exit {p.returncode}', out + lab.calls())
        lab.at_home(f'stay, {sig.name} at "{word}"', out)

    def no_modem(how):
        lab = Lab(awake=True, faults={'modem': how})
        rc, out = lab.run('stay')
        check(rc == 1 and 'the modem does not see a SIM on riverX18' in out, f'stay, modem {how}: exit {rc}', out + lab.calls())
        lab.at_home(f'stay, modem {how}', out)
    each(no_modem, (('failed',), ('silent',)))
    each(stopped, (('x16-quiet', signal.SIGINT), ('x16-quiet', signal.SIGHUP), ('x16-last', signal.SIGTERM)))


def homes():
    def from_there(text, phone):
        lab = Lab(**phone)
        (lab.r / RECORD).unlink()          # needs no approval
        rc, out = lab.run('home')
        check(rc == 0, f'home from {text}: exit {rc}', out + lab.calls())
        lab.at_home('home from ' + text, out)
        check(lab.reboots() == (phone.get('mode') in ('fastboot', 'lk2nd') or 'reason' in phone), f'home from {text}: fastboot reboots', lab.calls())
    each(from_there, (('riverX15 already', {}), ('riverX18', dict(release=X16)), ('riverX18 with a stop', dict(release=X16, reason=1)), ('riverX12', dict(release=X12)),
                        ('Motorola fastboot', dict(mode='fastboot')), ('lk2nd', dict(mode='lk2nd')), ('late start', dict(release=X16, ready=time.time() + 6))))
    # The PC died just after asking for fastboot: riverX15 still answers, and must not count as home
    lab = Lab(crash=time.time() + 2.5, reason=1)
    put(lab.r / K / 'state/PENDING', 'first\n')
    rc, out = lab.run('home')
    check(rc == 0 and lab.reboots() == 1, 'an old start that is going down is not home', out + lab.calls())
    lab.at_home('going down', out)


def signals():
    def stopped(word, sig):
        lab = Lab(awake=True, faults={'reboot bootloader': 'slow'} if word == 'reboot bootloader' else {})
        p = lab.start('run')
        until = time.time() + 60
        while word not in lab.calls() and time.time() < until:
            time.sleep(0.02)
        os.killpg(p.pid, sig)          # as from the terminal: to all of them
        if sig == signal.SIGINT:
            time.sleep(1)
            os.killpg(p.pid, sig)
        out = p.communicate(timeout=120)[0]
        check(p.returncode == (0 if word == 'fastboot reboot' else 1), f'{sig.name} at "{word}": exit {p.returncode}', out + lab.calls())
        lab.at_home(f'{sig.name} at "{word}"', out)
        check(lab.load()['awake'], f'{sig.name} at "{word}": the helper runs again', out)
    each(stopped, [(w, s) for w in ('reboot bootloader', 'forcefastboot', f'ramboot-{X16}', 'x16-boot', 'x16-voice', 'fastboot reboot')
                   for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)])
    lab = Lab()                             # killed for good, then home
    p = lab.start('run')
    while 'x16-voice' not in lab.calls():
        time.sleep(0.02)
    check(lab.load()['units'] == ['x16-alone', 'x16-awake'], 'the phone would go home without the PC')
    os.killpg(p.pid, signal.SIGKILL)
    p.communicate()
    time.sleep(1)
    rc, out = lab.run('home')
    check(rc == 0, 'killed, then home', out)
    lab.at_home('killed, then home', out)


def shell():
    """The commands as the phone's shell gets them, run by dash with stand-ins: the quoting, and what phone_ready makes of the answers.
    The real systemctl, systemd-run and the like are /dev/null in this namespace (run.sh)"""
    assert os.path.realpath('/usr/bin/systemd-run') and os.stat('/usr/bin/systemd-run').st_size == 0, 'the real systemd-run can be reached'
    b = work / 'shell/bin'
    put(b / 'systemctl', '#!/bin/sh\ncase "$*" in "is-active --quiet "*) grep -qx "$3" "$W/active" ;; "is-active x16-outdoor.service") ;; "is-active x16-alone.timer x16-alone.service") echo inactive; echo inactive; exit 3 ;; "is-active "*) cat "$W/$2" 2>/dev/null || { echo inactive; exit 3; } ;; --failed*) cat "$W/failed" ;; esac\n')
    put(b / 'systemd-run', '#!/bin/sh\nfor a; do printf "[%s]" "$a"; done; echo\n')
    put(b / 'dd', '#!/bin/sh\necho "$*" > "$W/dd"; cat "$W/enable"\n')
    transient = Path('/run/systemd/transient')
    text = (KIT / 'run.sh').read_text().split('\n[[ $# == 1 ]] || usage')[0].replace('self=$(readlink -f "$0")', f'self={KIT}/run.sh')
    put(work / 'shell/functions.sh', text + """
root() { PATH=$W/bin:$PATH dash -c "$1"; }
phone() { PATH=$W/bin:$PATH dash -c "$1"; }
""")
    alone = (KIT / 'run.sh').read_text().split('T=30 root "sh -c \'systemd-run --quiet --collect --unit=x16-alone')[1].split(' > /dev/null 2>&1 ||')[0]

    def bash(line):
        p = subprocess.run(['bash', '-c', f'. "$W/functions.sh"; {line}'], env=dict(PATH='/usr/bin:/bin', W=str(work / 'shell')), stdin=subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=30)
        return p.returncode, p.stdout
    w = work / 'shell'
    for text, files, units, want in (('ready', {}, [], ''), ('charge enable 01', {'enable': '1042: 01\n'}, [], 'does not read 00: 1042: 01'), ('no reading', {'enable': ''}, [], 'no reading'),
                                     ('charging is starting', {'river-charge.service': 'activating\n'}, [], 'charging.sh off'), ('the driver unit', {'river-charge-driver.service': 'active\n'}, [], 'charging.sh off'),
                                     ('the helper and the apps only', {'active': 'river-usb-awake.service\nriver-apps-x.service\n'}, ['river-usb-awake.service', 'river-apps-x.service', 'x15-old.service'], ''),
                                     ('another unit', {'active': 'river-battguard.service\n'}, ['river-battguard.service'], 'another run owns the phone: unit river-battguard.service'),
                                     ('an old failed service', {'failed': 'old.service loaded failed failed Old\n'}, [], 'NOTE already failed on riverX15 before the run: old.service'),
                                     ('another timer', {'active': 'x15-a.timer\n'}, ['x15-a.timer'], 'another run owns')):
        for n, t in dict({'enable': '1042: 00\n', 'active': '', 'failed': '', 'river-charge.service': 'inactive\n', 'river-charge-driver.service': 'inactive\n'}, **files).items():
            put(w / n, t)
        shutil.rmtree(transient, ignore_errors=True)
        for u in units:
            put(transient / u, '')
        rc, out = bash('phone_ready')
        check((rc == 0 and out == '') if not want else (rc == (0 if want.startswith('NOTE') else 1) and want in out), f'phone_ready, {text}', out)
    check((w / 'dd').read_text() == 'if=/sys/kernel/debug/regmap/0-02/registers bs=9 skip=4162 count=1\n', 'the register that is read', (w / 'dd').read_text())
    rc, out = bash('charger_out')
    check(rc == 0 and out == '', 'charger_out', out)
    rc, out = bash('T=30 root "sh -c \'systemd-run --quiet --collect --unit=x16-alone' + alone)
    check(rc == 0 and out == '[--quiet][--collect][--unit=x16-alone][--on-active=1500][sh][-c][test -d /sys/module/qcom_smbx || systemctl reboot]\n'
          '[--quiet][--collect][--unit=x16-awake][-p][RuntimeMaxSec=1800][systemd-inhibit][--what=sleep:idle][--who=riverX18][--why=test][--mode=block][sleep][1800]\n', "the phone's own way home", out)
    end = (KIT / 'run.sh').read_text().split("r=$(T=30 root \"sh -c 'systemd-run")[1].split('" 2> /dev/null)')[0]
    put(b / 'sleep', '#!/bin/sh\n')
    put(b / 'uname', f'#!/bin/sh\necho {X16}\n')
    rc, out = bash('T=30 root "sh -c \'systemd-run' + end + '"')
    check(out == '[--quiet][--collect][--unit=x16-outdoor][-p][RuntimeMaxSec=14400][systemd-inhibit][--what=sleep:idle][--who=riverX18][--why=outdoor][--mode=block][sleep][14400]\n'
          f'inactive\ninactive\n{X16}\nanswered\n', 'the end of the restart timer', out)
    job = next(x for x in (KIT / 'run.sh').read_text().splitlines() if 'unit=x16-$1' in x).split(' > /dev/null 2>&1 ||')[0]
    rc, out = bash('f() { local f=/tmp/voice/$1.txt; ' + job + '; }; f voice 9 "sh /tmp/voice/voice-nosim.sh"')
    check(out == '[--quiet][--collect][--unit=x16-voice][-p][RuntimeMaxSec=9][-p][TimeoutStopSec=30][sh][-c]'
          '[{ sh /tmp/voice/voice-nosim.sh; } > /tmp/voice/voice.txt 2>&1; echo job-exit $? >> /tmp/voice/voice.txt]\n', 'a job', out)


parts = {'shell': shell, 'gates': gates, 'runs': runs, 'stays': stays, 'homes': homes, 'signals': signals, 'installed': installed}
for name in sys.argv[2:] or parts:
    parts[name]()
    print(f'{name}: {passed} passed, {failed} failed so far', flush=True)
sys.exit(1 if failed else 0)
