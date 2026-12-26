#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Host test of build/riverX17/run.sh with its real files and a fake phone (fake.py). Start it through run.sh of this folder."""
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
K = 'build/riverX17'
KIT = REPO / K
work = Path(sys.argv[1])
assert os.getpid() < 200, 'start it with run.sh'
X12, X15, X17 = '7.1.3-riverX12-g91c551eeacd7', '7.1.3-riverX15-gdfd7223a42f1', '7.1.3-riverX17'
IMAGE = '8e86883b60544a0c2961c024dc7ce727a7eda09e03c0a8c39f2f1ba76a5d1968'
RECORD = 'devices/river/approvals/riverX17.md'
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
            if n.name in ('out', 'linux', 'riverX17.patch'):
                (r / K / n.name).symlink_to(n)
            elif n.name in ('phone', 'firmware'):
                shutil.copytree(n, r / K / n.name)
            elif n.is_file():
                shutil.copy(n, r / K / n.name)
        for n in ('artifacts', 'build/riverX15/phone.py', 'build/riverX12/accept-phone.py', 'build/riverX15-daily/check-phone.py', 'build/river-charger/bite-sudo.py', 'devices/river/fixes'):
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
        # Seen from outside, nothing of this closed world may look like a run at the real phone: pc_side_free of the other kits takes a short-lived
        # "python3 build/river..." for one of this repository. So these get another name; seen_from_outside() watches it
        put(f / 'bin/python3', '#!/bin/bash\nexec -a made-up-python /usr/bin/python3 "$@"\n')
        put(f / 'bin/bash', '#!/bin/bash\ncase $1 in build/* | scripts/*) exec -a made-up-bash /bin/bash "$@" ;; esac\nexec -a bash /bin/bash "$@"\n')
        put(f / 'bin/systemd-inhibit', '#!/bin/bash\nwhile [[ $1 == --* ]]; do shift; done\nexec "$@"\n')
        self.phone = {'mode': 'up', 'release': X15, 'reason': 0, 'ready': 0, 'boot_id': 'first', 'n': {}, 'faults': {}, 'state': [], 'enable': '00', 'jobs': {}, 'units': []}
        self.save(**phone)

    def sums(self):
        s = self.r / K / 'SHA256SUMS'
        text = [f"{sha(self.r / 'scripts' / x.split('/')[-1])}  {x[66:]}" if '/scripts/river-' in x else x for x in (KIT / 'SHA256SUMS').read_text().splitlines()]
        s.write_text('\n'.join(text) + '\n')
        self.paper = f'| image | `{IMAGE}` |\n| `SHA256SUMS` | `{sha(s)}` |\n\nApproval: approved by a test\n'
        put(self.r / RECORD, self.paper)

    def save(self, **kw):
        self.phone.update(kw)
        (self.f / 'phone.json').write_text(json.dumps(self.phone))

    def load(self):
        self.phone = json.loads((self.f / 'phone.json').read_text())
        return self.phone

    def env(self):
        return dict(PATH=f"{self.f / 'bin'}:/usr/bin:/bin:/usr/sbin", HOME='/nonexistent', FAKE=str(self.f), T_HOME='6', T_ALL='30', T_SETTLE='0', T_PRODUCT='4', T_BOOT='4',
                    T_POLL='0.2', T_AGAIN='3', T_SURE='3', T_LOST='3', T_CHECK='1', T_SILENT='1', T_GRACE='2')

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
        for verb in ('silent', 'check'):
            rc, out = lab.run(verb)
            check(rc == 2 and want in out and lab.calls() == '', f'{verb}: {text}', out + lab.calls())
    lab = Lab()
    rc, out = lab.run('check')
    check(rc == 0 and out.count('ok   ') == 3 and 'ready' in out and lab.calls() == '', 'check: ready', out)
    refused('no record', lambda l: (l.r / RECORD).unlink(), 'MISSING record')
    refused('pending', lambda l: put(l.r / RECORD, l.paper.replace('approved', 'pending')), 'MISSING approval')
    refused('two lines', lambda l: put(l.r / RECORD, l.paper + 'Approval: approved\n'), 'MISSING approval')
    refused('inside a line', lambda l: put(l.r / RECORD, l.paper.replace('Approval:', 'x Approval:')), 'MISSING approval')
    refused('another image', lambda l: put(l.r / RECORD, l.paper.replace('`8e86', '`9e86')), 'MISSING image sum')
    refused('another kit', lambda l: put(l.r / RECORD, l.paper.replace('SHA256SUMS` | `', 'SHA256SUMS` | `0')), 'MISSING kit')
    refused('an edited script', lambda l: put(l.r / K / 'phone/silent17.py', '#\n'), 'a sum is wrong')
    refused('another firmware file', lambda l: put(l.r / K / 'firmware/cs35l41-dsp1-spk-prot.bin', 'x'), 'a sum is wrong')

    def image(lab):
        o = lab.r / K / 'out'
        o.unlink()
        shutil.copytree(KIT / 'out/accept', o / 'accept')
        for n in ('build', 'modules-7.1.3-riverX17.tar'):
            (o / n).symlink_to(KIT / 'out' / n)
        with open(o / f'accept/ramboot-{X17}.img', 'r+b') as f:
            f.write(b'x')
    refused('a damaged image', image, 'MISSING image')
    refused('an old backup', lambda l: os.rename(l.backup, l.backup.with_name(f'{date.today() - timedelta(days=5)}-rootfs')), 'MISSING fresh')
    refused('an unfinished backup', lambda l: os.rename(l.backup, l.backup.with_name(l.backup.name + '.partial')), 'MISSING root filesystem')
    refused('a damaged backup', lambda l: put(l.backup / 'BAD', ''), 'fails its check')
    for a in ((), ('go',), ('run',), ('silent', 'x')):
        check(Lab().run(*a)[0] == 2, f'usage {a}')

    def busy(text, want, change=lambda l: None, left=False, **phone):
        lab = Lab(**phone)
        change(lab)
        rc, out = lab.run('silent')
        check(rc == 2 and want in out and 'reboot' not in lab.calls() and lab.pending() == left, 'refused: ' + text, out + lab.calls())
    busy('riverX12 runs', 'does not run riverX15', release=X12)
    busy('no phone', 'does not run riverX15', mode='gone')
    busy('charger module', 'charging.sh off', state=['module qcom_smbx Y'])
    busy('charging switched on', 'charging.sh off', state=['charging switched-on'])
    busy('charge enable 01', 'does not read 00', enable='01')
    busy('another unit', 'another run owns', state=['unit river-battguard.service'])
    for script, tool in (('build/feel/feel.py', 'python3'), ('build/lowbatt-install/lowbatt-install.sh', 'bash')):
        lab = Lab()
        put(lab.r / script, 'import time; time.sleep(60)\n' if tool == 'python3' else 'sleep 60; exit\n')
        other = subprocess.Popen([tool, str(lab.r / script)], cwd=lab.r, start_new_session=True)
        time.sleep(0.3)
        rc, out = lab.run('silent')
        check(rc == 2 and 'another phone run is active' in out and lab.calls() == '', f'{script} runs', out)
        os.killpg(other.pid, signal.SIGKILL)
        other.wait()
    busy('battery', 'battery', change=lambda l: put(l.f / 'battery', 'battery: REFUSE\n'))
    busy('an unproven run before, ', 'run.sh home first', left=True, change=lambda l: put(l.r / K / 'state/PENDING', 'x\n'))
    lab = Lab()
    with open(lab.r / LOCK, 'w') as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        for verb in ('silent', 'home'):
            rc, out = lab.run(verb)
            check(rc == 2 and 'another command holds the phone' in out and lab.calls() == '', f'{verb} while a charge runs', out)
    put(lab.r / 'build/mobian/start.sh', 'sleep 60; exit\n')
    other = subprocess.Popen(['bash', str(lab.r / 'build/mobian/start.sh')], cwd=lab.r, start_new_session=True)
    time.sleep(0.3)
    rc, out = lab.run('silent')
    check(rc == 2 and 'another phone run is active' in out and lab.calls() == '', 'another kit runs', out)
    os.killpg(other.pid, signal.SIGKILL)
    other.wait()


def runs():
    lab = Lab(awake=True)
    rc, out = lab.run('silent')
    print(out, flush=True)
    check(rc == 0 and 'RESULT 0: PASSED' in out and 'helper runs again' in out and lab.load()['awake'], 'a whole run', out + lab.calls())
    check(lab.reboots() == 1, 'exactly one fastboot reboot after the stop in fastboot', lab.calls())
    lab.at_home('a whole run', out)
    check(len(list((lab.r / K / 'logs').glob('*/silent/dmesg.txt'))) == 1 and 'NOTE' not in out, "the test's own files are copied", out)
    c = lab.calls()
    order = [c.index(w) for w in ('--unit=x17-alone', '/tmp/x17/fw/cs35l41-dsp1-spk-prot.wmfw', '/tmp/x17/fw/cs35l41-dsp1-spk-prot.bin', 'unit=x17-boot', 'unit=x17-silent', 'unit=x17-after')]
    check(order == sorted(order), 'the phone can go home by itself before anything is tried', order)

    def goes_home(text, faults, code, want):
        lab = Lab(faults=faults)
        rc, out = lab.run('silent')
        check(rc == code and want in out, f'{text}: exit {rc}', out + lab.calls())
        lab.at_home(text, out)
        check(lab.reboots() <= 1, f'{text}: at most one fastboot reboot', lab.calls())
        if faults.get('boot') in ('stop', 'endless', 'traceback') or 'alone' in faults:
            check('x17-silent' not in lab.calls(), f'{text}: no silent test', lab.calls())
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
            ('the silent test fails', {'silent': 'fail'}, 1, 'NOT PASSED'),
            ('the silent test never ends', {'silent': 'endless'}, 1, 'no end in time'),
            ('the silent test leaves something on', {'silent': 'left on'}, 1, 'FAIL the silent test'),
            ('the silent test ends without its last line', {'silent': 'no end'}, 1, 'FAIL the silent test'),
            ('a FAIL line with exit 0', {'silent': 'fail inside'}, 1, 'silent: FAIL not put back'),
            ('an error inside the silent test', {'silent': 'traceback'}, 1, 'FAIL the silent test'),
            ('crash in the silent test, stops in fastboot', {'silent': 'crash'}, 1, 'NOT PASSED'),
            ('crash in the silent test, starts by itself', {'silent': 'crash-clean'}, 1, 'restarted by itself'),
            ('the link is lost and comes back', {'silent': 'cable'}, 1, 'stopped answering'),
            ('a new warning after the test', {'after': 'fail'}, 1, 'FAIL after the test'),
            ('no way home of its own', {'alone': 'lost'}, 1, 'own way home'),
            ('a lost restart request', {'reboot#1': 'lost'}, 0, 'request 2'),
            ('an unarmed charger module appears', {'after': 'module'}, 0, 'unloading it'),
            ('a failed service on riverX15', {'home': 'fail'}, 1, 'RESULT 1: the protection firmware runs in silence, but a check on riverX15 failed; riverX15 runs'),
            ('a failed service on riverX15, charging switched on', {'home': 'own'}, 1, 'RESULT 1: the protection firmware runs in silence, but a check on riverX15 failed; riverX15 runs'),
            ('the proof is lost once', {'home#1': 'lost'}, 0, 'PASSED')))
    for text, phone, want in (('the helper does not start again', dict(awake=True, faults={'awake': 'lost'}), 'RESULT 1: the protection firmware runs in silence, but the stay-awake helper did not start; riverX15 runs'),
                              ('a service had failed before', dict(state=['failed old.service'], faults={'home': 'fail'}), 'NOTE already failed on riverX15 before the run: old.service')):
        lab = Lab(**phone)
        rc, out = lab.run('silent')
        check(rc == 1 and want in out and 'RESULT 1: PASSED' not in out, f'{text}: exit {rc}', out + lab.calls())
        lab.at_home(text, out)
    lab = Lab(slot='b')
    rc, out = lab.run('silent')
    check(rc == 1 and 'slot is not a' in out and 'fastboot boot' not in lab.calls(), 'slot b', out)
    lab.at_home('slot b', out)

    # Not home: said so, and "home" does the rest
    def not_home(text, faults, want):
        lab = Lab(faults=faults)
        rc, out = lab.run('silent')
        check(rc == 4 and want in out and lab.pending(), f'{text}: exit {rc}', out + lab.calls())
        lab.clean(text)
        p = lab.load()
        lab.save(faults={}, module='', **({'mode': 'up', 'release': X15, 'boot_id': 'by hand', 'ready': 0} if p['mode'] == 'gone' else {}))
        rc, out = lab.run('home')
        check(rc == 0, f'{text}, then home: exit {rc}', out)
        lab.at_home(text + ', then home', out)
    each(not_home, (('riverX17 hangs at the start', {'ram': 'hang'}, 'Never both volume keys'), ('riverX17 dies in the test', {'silent': 'dead'}, 'Never both volume keys'),
                               ('riverX15 hangs', {'disk': 'hang'}, 'install.sh undo'), ('three lost requests', {'reboot': 'lost'}, 'after three restart requests'),
                               ('fastboot does not let go', {'fastboot reboot': 'stuck'}, 'after two'), ('charging not shown off on riverX15', {'home': 'stop'}, 'pull the cable'),
                               ('an armed charger module', {'after': 'armed'}, 'no restart'),
                               ('an error inside the proof', {'home': 'traceback'}, 'pull the cable'), ('charge enable not read on riverX15', {'home': 'unread'}, 'pull the cable'),
                               ('another release at the proof', {'home': 'release'}, 'pull the cable')))


def homes():
    def from_there(text, phone):
        lab = Lab(**phone)
        (lab.r / RECORD).unlink()          # needs no approval
        rc, out = lab.run('home')
        check(rc == 0, f'home from {text}: exit {rc}', out + lab.calls())
        lab.at_home('home from ' + text, out)
        check(lab.reboots() == (phone.get('mode') in ('fastboot', 'lk2nd') or 'reason' in phone), f'home from {text}: fastboot reboots', lab.calls())
    each(from_there, (('riverX15 already', {}), ('riverX17', dict(release=X17)), ('riverX17 with a stop', dict(release=X17, reason=1)), ('riverX12', dict(release=X12)),
                        ('Motorola fastboot', dict(mode='fastboot')), ('lk2nd', dict(mode='lk2nd')), ('late start', dict(release=X17, ready=time.time() + 6))))
    # The PC died just after asking for fastboot: riverX15 still answers, and must not count as home
    lab = Lab(crash=time.time() + 2.5, reason=1)
    put(lab.r / K / 'state/PENDING', 'first\n')
    rc, out = lab.run('home')
    check(rc == 0 and lab.reboots() == 1, 'an old start that is going down is not home', out + lab.calls())
    lab.at_home('going down', out)


def signals():
    def stopped(word, sig):
        lab = Lab(awake=True, faults={'reboot bootloader': 'slow'} if word == 'reboot bootloader' else {})
        p = lab.start('silent')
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
    each(stopped, [(w, s) for w in ('reboot bootloader', 'forcefastboot', f'ramboot-{X17}', 'x17-boot', 'x17-silent', 'fastboot reboot')
                   for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)])
    lab = Lab()                             # killed for good, then home
    p = lab.start('silent')
    while 'x17-silent' not in lab.calls():
        time.sleep(0.02)
    check(lab.load()['units'] == ['x17-alone', 'x17-awake'], 'the phone would go home without the PC')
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
    put(b / 'systemctl', '#!/bin/sh\ncase "$*" in "is-active --quiet "*) grep -qx "$3" "$W/active" ;; "is-active "*) cat "$W/$2" 2>/dev/null || { echo inactive; exit 3; } ;; --failed*) cat "$W/failed" ;; esac\n')
    put(b / 'systemd-run', '#!/bin/sh\nfor a; do printf "[%s]" "$a"; done; echo\n')
    put(b / 'dd', '#!/bin/sh\necho "$*" > "$W/dd"; cat "$W/enable"\n')
    transient = Path('/run/systemd/transient')
    text = (KIT / 'run.sh').read_text().split('\n[[ $# == 1 ]] || usage')[0].replace('self=$(readlink -f "$0")', f'self={KIT}/run.sh')
    put(work / 'shell/functions.sh', text + """
root() { PATH=$W/bin:$PATH dash -c "$1"; }
phone() { PATH=$W/bin:$PATH dash -c "$1"; }
""")
    alone = (KIT / 'run.sh').read_text().split('T=30 root "sh -c \'systemd-run --quiet --collect --unit=x17-alone')[1].split(' > /dev/null 2>&1 ||')[0]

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
    rc, out = bash('T=30 root "sh -c \'systemd-run --quiet --collect --unit=x17-alone' + alone)
    check(rc == 0 and out == '[--quiet][--collect][--unit=x17-alone][--on-active=1800][sh][-c][test -d /sys/module/qcom_smbx || systemctl reboot]\n'
          '[--quiet][--collect][--unit=x17-awake][-p][RuntimeMaxSec=2100][systemd-inhibit][--what=sleep:idle][--who=riverX17][--why=test][--mode=block][sleep][2100]\n', "the phone's own way home", out)
    job = next(x for x in (KIT / 'run.sh').read_text().splitlines() if 'unit=x17-$1' in x).split(' > /dev/null 2>&1 ||')[0]
    rc, out = bash('f() { local f=/tmp/x17/$1.txt; ' + job + '; }; f silent 9 "python3 -I -B /tmp/x17/silent17.py silent"')
    check(out == '[--quiet][--collect][--unit=x17-silent][-p][RuntimeMaxSec=9][-p][TimeoutStopSec=30][sh][-c]'
          '[python3 -I -B /tmp/x17/silent17.py silent > /tmp/x17/silent.txt 2>&1; echo job-exit $? >> /tmp/x17/silent.txt]\n', 'a job', out)


def seen_from_outside(stop, seen):
    """What pc_side_free of the kits would take for a run at the real phone, once /proc/PID/cwd is gone: python or a shell with a kit's script as a relative path."""
    like = re.compile(r'^([^ ]*/)?((ba|da)?sh|python3)( -[^ ]+)* (build/(river[^ /]*|handson|roadmap|overnight|mobian|short-unplugged|saturday-outdoor)/[^ ]*\.(sh|py)|scripts/river-(rootfs-backup|packages|apps|apply-fixes)\.sh)( |$)')
    while not stop.wait(0.02):
        for f in Path('/proc').glob('[0-9]*/cmdline'):
            try:
                cmd = f.read_bytes().replace(b'\0', b' ').decode(errors='replace')
            except OSError:
                continue
            if like.match(cmd):
                seen.add(cmd[:120])


stop, seen = threading.Event(), set()
watcher = threading.Thread(target=seen_from_outside, args=(stop, seen), daemon=True)
watcher.start()
parts = {'shell': shell, 'gates': gates, 'runs': runs, 'homes': homes, 'signals': signals}
for name in sys.argv[2:] or parts:
    parts[name]()
    print(f'{name}: {passed} passed, {failed} failed so far', flush=True)
stop.set()
watcher.join()
check(not seen, 'nothing looks like a run at the real phone', '\n'.join(sorted(seen)))
sys.exit(1 if failed else 0)
