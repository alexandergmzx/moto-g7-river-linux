#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Host test of install.sh from the desk side, with the real files and a fake phone (fake.py). Start it through run.sh."""
import fcntl
import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
K = 'build/riverX15-daily'
KIT = REPO / K
work = Path(sys.argv[1])
assert os.getpid() < 200, 'start it with run.sh'
R12, X15 = '7.1.3-riverX12-g91c551eeacd7', '7.1.3-riverX15-gdfd7223a42f1'
TREE = 'sdm632-motorola-river.dtb'
RULE = '61-river-proximity.rules'
OLD_RULE = REPO / 'artifacts/river/river29/test-files' / RULE
CHARGE = 'build/riverX15-charge'
OWN = 'build/river-charge-own/state'
RECORD = 'devices/river/approvals/riverX15-daily.md'
ACCEPT = 'build/riverX15/accept-2026-12-24-105701'
ACC = ''.join(f'PASS {n} (9 s)\n' for n in 'preflight start boot sensors jack caps sleep-60 jack-after-sleep sensors-after-sleep tone '
              'charger return'.split()) + 'RESULT: PASS\nlogs: x\n'
passed = failed = 0


def check(ok, text, detail=''):
    global passed, failed
    if ok:
        passed += 1
    else:
        failed += 1
        print('FAIL', text, '\n' + str(detail)[-3000:], flush=True)


def put(path, text, mode=0o755):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(mode)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def link(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.symlink_to(REPO / path.relative_to(work / 'repo'))


class Lab:
    def __init__(self, boot_mb=328):
        while os.path.ismount(work / 'fake/root/boot'):
            subprocess.run(['umount', work / 'fake/root/boot'], check=True)
        for d in ('repo', 'fake'):
            shutil.rmtree(work / d, ignore_errors=True)
        self.r, self.f = work / 'repo', work / 'fake'
        r, f = self.r, self.f
        (r / K).mkdir(parents=True)
        for n in ('lib.sh', 'install.sh', 'phone.sh', 'check-phone.py', 'prepare.sh', 'daily-files.patch', RULE, 'SHA256SUMS'):
            shutil.copy(KIT / n, r / K / n)
        (r / K / 'files').symlink_to(KIT / 'files')
        (r / 'artifacts').symlink_to(REPO / 'artifacts')
        for n in ('phone.py', 'lib.sh', 'acceptance.sh', 'judge.py', 'SHA256SUMS', 'phone', 'out'):
            link(r / 'build/riverX15' / n)
        for n in ('build/riverX12/accept-phone.py', 'build/river-charger/bite-sudo.py', 'devices/river/fixes', 'build/handson',
                  'devices/river/approvals/riverX15.md', 'scripts/pc-linein-record.sh', f'{CHARGE}/SHA256SUMS'):
            link(r / n)
        put(r / ACCEPT / 'summary.txt', ACC)
        # The two scripts that would talk to a phone or read the real backups are stand-ins, with their sums in the kit's list
        put(r / 'scripts/river-battery-check.sh', '#!/bin/sh\ncat "$FAKE/battery" 2>/dev/null && exit 1\necho "battery: V_est 4.010 V"; echo "battery: OK"\n')
        put(r / 'scripts/river-rootfs-backup.sh', '#!/bin/sh\n[ "$1" = --verify ] && [ ! -e "$2/BAD" ]\n')
        put(r / 'devices/river/private.md', '- sudo PIN: `<PIN>`\n')
        for sums in (r / K / 'SHA256SUMS', r / 'build/riverX15/SHA256SUMS'):
            text = sums.read_text()
            for n in ('river-battery-check.sh', 'river-rootfs-backup.sh'):
                text = '\n'.join(sha(r / 'scripts' / n) + '  scripts/' + n if x.endswith('/' + n) else x for x in text.splitlines()) + '\n'
            sums.unlink()
            sums.write_text(text)
        acc = (REPO / 'devices/river/approvals/riverX15.md').read_text().replace(sha(REPO / 'build/riverX15/SHA256SUMS'), sha(r / 'build/riverX15/SHA256SUMS'))
        (r / 'devices/river/approvals/riverX15.md').unlink()
        put(r / 'devices/river/approvals/riverX15.md', acc)
        put(r / f'{CHARGE}/state/passed-charge', sha(REPO / CHARGE / 'SHA256SUMS') + '\n')
        put(r / f'{CHARGE}/state/charge.display', 'DISPLAY OK: charging 9, held 9\n')
        (r / OWN).mkdir(parents=True)
        self.paper = f'x\n\n| `SHA256SUMS` | `{sha(r / K / "SHA256SUMS")}` |\n\nApproval: approved by a test\n'
        put(r / RECORD, self.paper)
        day = date.today().isoformat()
        self.second = work / 'fake/second'
        for where in (r / 'backups/river', self.second):
            put(where / f'{day}-rootfs/listing.jsonl', '{}')
            put(where / f'{day}-rootfs/SHA256SUMS', 'a  b\n')
            put(where / '2026-12-19-fetch/modemst1.img', 'x')
            subprocess.run('sha256sum modemst1.img > SHA256SUMS', shell=True, cwd=where / '2026-12-19-fetch', check=True)
        self.day = day
        put(r / K / 'second-copy.path', f'{self.second}\n')
        b = f / 'bin'
        for n in ('ssh', 'fastboot'):
            b.mkdir(exist_ok=True)
            shutil.copy(HERE / 'fake.py', b / n)
            (b / n).chmod(0o755)
        put(b / 'systemd-inhibit', '#!/bin/bash\nwhile [[ $1 == --* ]]; do shift; done\nexec "$@"\n')
        put(b / 'findmnt', f'#!/bin/bash\ncase "$*" in *{self.second}*) [[ -e $FAKE/same-disk ]] && echo /dev/a1 || echo /dev/b1 ;; *) echo /dev/a1 ;; esac\n')
        put(b / 'lsblk', '#!/bin/bash\necho "${@: -1} part"; d=${@: -1}; d=${d#/dev/}; echo "${d%1} disk"\n')
        put(f / 'phonebin/uname', '#!/bin/sh\necho "$RELEASE"\n')
        put(f / 'phonebin/sync', '#!/bin/sh\n[ -z "${SLOW:-}" ] || [ ! -e "$ROOT/boot/extlinux/extlinux.conf.new" ] || sleep "$SLOW"\n')          # the real one would flush the PC's own disks
        root = f / 'root'
        (root / 'boot').mkdir(parents=True)
        subprocess.run(['mount', '-t', 'tmpfs', '-o', f'size={boot_mb}m', 'fake', root / 'boot'], check=True)
        for d in ('riverX12', 'river29'):
            shutil.copytree(REPO / f'artifacts/river/{d}/boot', root / 'boot' / d, ignore=shutil.ignore_patterns('extlinux.conf'))   # riverX12's comes below
        for n in ('vmlinuz', 'initramfs', TREE):
            put(root / 'boot' / n, 'nura ' + n, 0o644)
        (root / 'boot/extlinux').mkdir()
        self.conf = root / 'boot/extlinux/extlinux.conf'
        shutil.copy(REPO / 'artifacts/river/riverX12/boot/extlinux.conf', self.conf)
        self.menu12 = self.conf.read_bytes()
        (root / 'usr/lib/modules' / R12).mkdir(parents=True)
        (root / 'etc/udev/rules.d').mkdir(parents=True)
        self.rule = root / 'etc/udev/rules.d' / RULE
        shutil.copy(OLD_RULE, self.rule)
        (f / 'box').mkdir()
        self.phone = {'mode': 'up', 'release': R12, 'reason': 0, 'ready': 0, 'boot_id': 'first', 'n': {}, 'faults': {}}
        self.save()

    def save(self, **kw):
        self.phone.update(kw)
        (self.f / 'phone.json').write_text(json.dumps(self.phone))

    def load(self):
        self.phone = json.loads((self.f / 'phone.json').read_text())
        return self.phone

    def env(self):
        return dict(PATH=f"{self.f / 'bin'}:/usr/bin:/bin:/usr/sbin", HOME='/nonexistent', FAKE=str(self.f), KIT=str(REPO / 'build/roadmap/install-x12'),
                    T_HOME='6', T_SETTLE='0', T_PRODUCT='5', T_BOOT='5', T_POLL='0.2', T_LOOK='3', T_AGAIN='3', T_QUIET='6')

    def run(self, script, *args):
        p = subprocess.run([self.r / K / script, *args], env=self.env(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, text=True, timeout=200)
        return p.returncode, p.stdout

    def calls(self):
        c = self.f / 'calls'
        return c.read_text() if c.exists() else ''

    def home(self):
        """riverX12 runs, from its own menu, with its files unchanged"""
        p = self.load()
        same = all((self.f / 'root/boot/riverX12' / n).read_bytes() == (REPO / 'artifacts/river/riverX12/boot' / n).read_bytes()
                   for n in ('vmlinuz', 'initramfs', TREE))
        return p['mode'] == 'up' and p['release'] == R12 and self.conf.read_bytes() == self.menu12 and same

    def clean(self, text):
        c = self.calls()
        check('FORBIDDEN' not in c and not any(w in c for w in ('flash:', ' erase', 'set_active', 'fastboot flash', 'river_arm', 'modprobe', 'insmod')), text + ': forbidden command', c)


def gates():
    def refused(text, change, want):
        lab = Lab()
        change(lab)
        for verb in ('run', 'check'):
            rc, out = lab.run('install.sh', verb)
            check(rc == 2 and want in out and lab.calls() == '', f'{verb}: {text}', out + lab.calls())
    b = 'backups/river/'
    lab = Lab()
    rc, out = lab.run('install.sh', 'check')
    check(rc == 0 and out.count('ok   ') == 5 and 'ready' in out and lab.calls() == '', 'check: ready', out)

    def draft(lab):
        (lab.r / RECORD).unlink()
        put(lab.r / K / 'record-draft.md', lab.paper)
    refused('only a draft, even an approved one', draft, 'MISSING record')
    refused('pending record', lambda l: put(l.r / RECORD, l.paper.replace('Approval: approved', 'Approval: pending')), 'MISSING approval')
    refused('two approval lines', lambda l: put(l.r / RECORD, l.paper + 'Approval: pending\n'), 'MISSING approval')
    refused('approved only inside a line', lambda l: put(l.r / RECORD, l.paper.replace('Approval:', 'x Approval:')), 'MISSING approval')
    refused('a record of another kit', lambda l: put(l.r / RECORD, l.paper.replace('SHA256SUMS` | `', 'SHA256SUMS` | `0')), 'MISSING kit')
    refused('an edited script', lambda l: put(l.r / K / 'phone.sh', (KIT / 'phone.sh').read_text() + '#\n'), 'MISSING kit')
    refused('no acceptance', lambda l: shutil.rmtree(l.r / ACCEPT), 'MISSING acceptance')
    refused('a newer failed acceptance', lambda l: put(l.r / 'build/riverX15/accept-2026-12-24-200000/summary.txt', ACC.replace('PASS caps', 'FAIL caps').replace('RESULT: PASS', 'RESULT: FAIL')), 'MISSING acceptance')
    refused('a newer unfinished acceptance', lambda l: (l.r / 'build/riverX15/accept-2026-12-25-120000').mkdir(), 'MISSING acceptance')
    refused('a short acceptance', lambda l: put(l.r / ACCEPT / 'summary.txt', ACC.replace('PASS charger (9 s)\n', '')), 'no PASS for charger')
    refused('an acceptance record without a pass', lambda l: put(l.r / 'devices/river/approvals/riverX15.md', (l.r / 'devices/river/approvals/riverX15.md').read_text().replace('**Passed on', '**Failed on')), 'has no pass')
    refused('no charge', lambda l: (l.r / CHARGE / 'state/passed-charge').unlink(), 'MISSING charge')
    refused('a charge with other files', lambda l: put(l.r / CHARGE / 'state/passed-charge', '0' * 64 + '\n'), 'MISSING charge')
    refused('a wrong battery display', lambda l: put(l.r / CHARGE / 'state/charge.display', 'DISPLAY WRONG: x\n'), 'the battery display did not')
    refused('no word on the battery display', lambda l: (l.r / CHARGE / 'state/charge.display').unlink(), 'no verdict')
    refused('charging has ended', lambda l: put(l.r / OWN / 'stop', 'riverX15: not understood\n'), 'charging has ended')

    def other_driver(lab):
        f = lab.r / CHARGE / 'SHA256SUMS'
        text = f.read_text().replace('373e5f99', '00000000')
        f.unlink()
        f.write_text(text)
        put(lab.r / CHARGE / 'state/passed-charge', sha(f) + '\n')
    refused('a charge with another driver file', other_driver, 'another charger module')
    refused('no second copy', lambda l: (l.r / K / 'second-copy.path').unlink(), 'MISSING second copy')
    refused('second copy on the same disk', lambda l: put(l.f / 'same-disk', ''), 'same disk')
    refused('second copy of another backup', lambda l: put(l.second / f'{l.day}-rootfs/SHA256SUMS', 'other'), 'MISSING second copy of')
    refused('damaged second copy', lambda l: put(l.second / f'{l.day}-rootfs/BAD', ''), 'fails its check')
    refused('damaged partition copy', lambda l: put(l.second / '2026-12-19-fetch/modemst1.img', 'y'), 'fails its check')
    refused('old backup', lambda l: [os.rename(w / f'{l.day}-rootfs', w / f'{date.today() - timedelta(days=5)}-rootfs') for w in (l.r / b, l.second)], 'MISSING fresh')
    refused('unfinished backup', lambda l: os.rename(l.r / b / f'{l.day}-rootfs', l.r / b / f'{l.day}-rootfs.partial'), 'MISSING root filesystem')

    def busy(text, change, want):
        lab = Lab()
        change(lab)
        was = {x: x.read_bytes() for x in (lab.f / 'root').rglob('*') if x.is_file()}
        rc, out = lab.run('install.sh', 'run')
        now = {x: x.read_bytes() for x in (lab.f / 'root').rglob('*') if x.is_file()}
        check(rc in (1, 2) and want in out and 'reboot' not in lab.calls() and was == now, text, out + lab.calls())
    busy('an unattended step is running', lambda l: put(l.r / 'build/roadmap/unattended/state/RUNNING', 'wait pid 1\n'), 'wait pid 1')
    busy('battery', lambda l: put(l.f / 'battery', 'battery: REFUSE\n'), 'battery')
    busy('a test unit on the phone', lambda l: l.save(unit='river-battguard.service\n'), 'another run')
    busy('a charger module is loaded', lambda l: l.save(module='qcom_smbx\n'), 'a charger module is loaded')
    busy('charging is not off', lambda l: l.save(faults={'home riverX12': 'fail'}), 'not as expected')
    busy('riverX12 cannot be read', lambda l: l.save(faults={'rest riverX12': 'fail'}), 'could not be read')
    busy('another kernel runs', lambda l: l.save(release='7.1.3-other'), 'does not run riverX12')
    busy('the menu was rewritten', lambda l: l.conf.write_text('default postmarketOS\n'), 'boot menu')
    busy('riverX12 files differ', lambda l: (l.f / 'root/boot/riverX12/initramfs').write_text('x'), 'way back')
    busy('another file under the saved name', lambda l: put(l.conf.parent / 'extlinux.conf.riverX12', 'another file\n'), 'other content')
    busy('an unknown near level rule', lambda l: put(l.rule, 'x\n'), 'near level rule')
    busy('stage B is there already', lambda l: put(l.f / 'root/etc/systemd/system/river-charge.service', 'x\n'), 'stage A comes first')

    # One phone, one user: the lock of the charging kits, and another run of this repository
    lab = Lab()
    with open(lab.r / OWN / 'lock', 'w') as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        for verb in ('run', 'after', 'undo', 'remove'):
            rc, out = lab.run('install.sh', verb)
            check(rc == 2 and 'another command holds the phone' in out and lab.calls() == '', f'{verb} while a charge runs', out)
        check(lab.run('install.sh', 'check')[0] == 0, 'check needs no phone')
    put(lab.r / 'build/riverX15-charge/other.sh', 'sleep 60; exit\n')
    other = subprocess.Popen(['bash', 'build/riverX15-charge/other.sh'], cwd=lab.r, start_new_session=True)
    time.sleep(0.3)
    rc, out = lab.run('install.sh', 'undo')
    check(rc == 2 and 'another phone run is active' in out and lab.calls() == '', 'another kit runs', out)
    os.killpg(other.pid, signal.SIGKILL)
    other.wait()
    for a in ((), ('go',), ('run', 'x')):
        check(lab.run('install.sh', *a)[0] == 2, f'usage {a}')
    print('gates done', flush=True)


def signals():
    """TERM to the script at several moments; then the written way back"""
    for wait in ('phone.sh menu', 'lk2nd: ', 'ramboot-', 'phone.sh modules', 'phone.sh rule'):
        lab = Lab()
        p = subprocess.Popen([lab.r / K / 'install.sh', 'run'], env=lab.env(), stdin=subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        end = time.time() + 60
        while wait not in lab.calls() and time.time() < end:
            time.sleep(0.02)
        p.send_signal(signal.SIGTERM)
        out = p.communicate(timeout=120)[0]
        check(p.returncode in (1, 4), f'stopped at "{wait}": exit {p.returncode}', out)
        rc, out = lab.run('install.sh', 'undo')
        check(rc == 0, f'stopped at "{wait}": undo', out + lab.calls())
        check(lab.home(), f'stopped at "{wait}": home', out)
        lab.clean(wait)
    print('signals done', flush=True)


def left_behind():
    """The link drops during "menu" and the command goes on without it: what the script says must still be true later"""
    for bad, code in (('late', 1), ('slow', 4), ('stuck', 4)):
        lab = Lab()
        lab.save(faults={'menu': bad})
        rc, out = lab.run('install.sh', 'run')
        said = lab.conf.read_bytes()
        check(rc == code and ('the menu is unchanged' in out) == (code == 1), f'menu {bad}: exit {rc}', out)
        if bad == 'stuck':
            check('cannot show that no earlier command' in out and (lab.conf.parent / 'extlinux.conf.new').exists(), 'menu stuck: said so', out)
        else:
            time.sleep(4)
            check('ended' in lab.calls() and lab.conf.read_bytes() == said, f'menu {bad}: the menu does not change afterwards', out + lab.calls())
            check((said == lab.menu12) == (code == 1), f'menu {bad}: the words fit the menu', out)
        rc, out = lab.run('install.sh', 'undo')
        check(rc == 0 and lab.home(), f'menu {bad}: undo', out + lab.calls())
        if bad == 'stuck':
            check(f'ramboot-{R12}.img' in lab.calls().split('phone.sh menu')[1], 'menu stuck: undo goes through a restart', out)
        lab.load()
        lab.save(faults={}, n={})
        rc, out = lab.run('install.sh', 'run')
        check(rc == 0 and b'default riverX15' in lab.conf.read_bytes(), f'menu {bad}: run again', out)
        lab.clean('menu ' + bad)
    # TERM while the menu is being written, then an undo at once: the old command must not win afterwards
    lab = Lab()
    lab.save(faults={'menu': 'slow'})
    p = subprocess.Popen([lab.r / K / 'install.sh', 'run'], env=lab.env(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    end = time.time() + 60
    while 'phone.sh menu' not in lab.calls() and time.time() < end:
        time.sleep(0.02)
    p.send_signal(signal.SIGTERM)
    out = p.communicate(timeout=120)[0]
    check(p.returncode in (1, 4), f'TERM with a slow menu: exit {p.returncode}', out)
    rc, out = lab.run('install.sh', 'undo')
    time.sleep(3)
    check(rc == 0 and lab.home(), 'TERM with a slow menu: undo stays', out + lab.calls())
    print('left behind done', flush=True)


def damaged():
    """A file of the way back is damaged on the PC: named, and nothing is started from it"""
    loader = 'river/lk2nd-forcefastboot/lk2nd-23.1-forcefastboot-msm8953.img'
    for bad in (loader, f'river/riverX12/ramboot-{R12}.img'):
        for how in ('changed', 'missing'):
            lab = Lab()
            at, src = lab.r / 'artifacts', REPO / 'artifacts'
            at.unlink()
            for part in Path(bad).parts:                 # links to everything but the one file
                at.mkdir()
                for x in src.iterdir():
                    if x.name != part:
                        (at / x.name).symlink_to(x)
                at, src = at / part, src / part
            if how == 'changed':
                at.write_bytes(b'x' + src.read_bytes()[1:])
            lab.conf.write_bytes((KIT / 'files/extlinux.conf').read_bytes())
            lab.save(mode='lk2nd', release='')
            rc, out = lab.run('install.sh', 'undo')
            check(rc == 4 and f'artifacts/{bad} is missing or damaged' in out and 'The fault is on the PC' in out and 'hold Power' not in out and
                  'fastboot boot' not in lab.calls() and lab.load()['mode'] == 'lk2nd', f'undo with {Path(bad).name} {how}', out + lab.calls())
            if how == 'changed':
                at.unlink()
            at.symlink_to(src)
            rc, out = lab.run('install.sh', 'undo')
            check(rc == 0 and lab.home(), f'undo with a good {Path(bad).name} again', out)
            lab.clean('damaged')
    print('damaged done', flush=True)


def install():
    def default(lab):
        return lab.conf.read_text().split('default ')[1].split('\n')[0]
    lab = Lab()
    rc, out = lab.run('install.sh', 'run')
    print(out, flush=True)
    check(rc == 0 and default(lab) == 'riverX15' and lab.load()['release'] == X15, 'install', out + lab.calls())
    check('label riverX12' in lab.conf.read_text() and 'river29' not in lab.conf.read_text(), 'menu entries')
    check((lab.f / 'root/boot/river29/vmlinuz').exists(), "river29's files stay on the phone")
    check(lab.rule.read_bytes() == (KIT / 'files' / RULE).read_bytes(), 'near level rule')
    lab.clean('install')
    rc, out = lab.run('install.sh', 'after')
    check(rc == 0, 'after', out)
    rc, out = lab.run('install.sh', 'run')
    check(rc == 2, 'run on the installed kernel is refused', out)
    rc, out = lab.run('install.sh', 'remove')
    check(rc == 2, 'remove while installed is refused', out)
    rc, out = lab.run('install.sh', 'undo')
    check(rc == 0 and lab.home(), 'undo from the running riverX15', out)
    rc, out = lab.run('install.sh', 'remove')
    left = [x for x in (lab.f / 'root').rglob('*X15*')]
    check(rc == 0 and lab.home() and not left and lab.rule.read_bytes() == OLD_RULE.read_bytes(), 'remove', f'{out} {left}')

    lab = Lab()
    lab.save(awake=True)
    rc, out = lab.run('install.sh', 'run')
    check('not working on riverX12 either' in out and 'video-decoder' in out, 'a part that fails on riverX12 is named', out)
    check('stay-awake helper runs again' in out and lab.load()['awake'], 'the stay-awake helper runs again', out)
    # Stage B, charging: no restart, no change. Its units without the module: a note
    lab.load()
    lab.save(module='qcom_smbx\n')
    was = lab.conf.read_bytes()
    for verb in ('undo', 'after', 'remove'):
        rc, out = lab.run('install.sh', verb)
        check(rc == 2 and lab.conf.read_bytes() == was, f'{verb} while the charger module is loaded', out)
    lab.save(module='')
    put(lab.f / 'root/etc/systemd/system/river-charge.service', 'x\n')
    rc, out = lab.run('install.sh', 'undo')
    check(rc == 0 and lab.home() and 'NOTE charge units' in out and lab.load()['awake'], 'undo with charge units installed', out)
    rc, out = lab.run('install.sh', 'remove')
    check(rc == 2 and 'charge units' in out and (lab.f / 'root/boot/riverX15/vmlinuz').exists(), 'remove with charge units installed', out)
    lab.clean('stage B')

    # the restart into fastboot hangs once and the phone starts normally; and a lost restart request
    lab = Lab()
    lab.save(faults={'bootloader#1': 'hang', 'reboot#1': 'lost'})
    rc, out = lab.run('install.sh', 'run')
    check(rc == 0 and 'no Motorola fastboot' in out and 'asking for the restart again' in out, 'a hang into fastboot, a lost request', out)
    lab.clean('hang')

    # installed, then riverX15 stops starting: undo through riverX12 from RAM, from each state
    for mode in ('lk2nd', 'fastboot', 'gone'):
        lab = Lab()
        lab.run('install.sh', 'run')
        lab.load()
        lab.save(mode=mode, ready=0, release='')
        rc, out = lab.run('install.sh', 'undo')
        if mode == 'gone':
            check(rc == 4 and 'Never both volume keys' in out, 'undo: a person is needed', out)
            lab.load()
            lab.save(mode='fastboot', ready=0)
            rc, out = lab.run('install.sh', 'undo')
        check(rc == 0 and lab.home() and f'ramboot-{R12}.img' in lab.calls(), f'undo from {mode} through RAM-booted riverX12', out)
        lab.clean('undo ' + mode)

    for text, faults, code, ends in (
            ('near level rule lost', {'rule': 'lost'}, 1, 'home'),
            ('riverX12 is not as before after the RAM start', {'home riverX12#2': 'fail'}, 1, 'home'),
            ('modules lost', {'modules': 'lost'}, 1, 'home'),
            ('modules written, answer lost', {'modules': 'cable'}, 1, 'home'),
            ('riverX15 does not start from RAM', {'ram ' + X15: 'hang'}, 4, 'person'),
            ('a check fails from RAM', {'after riverX15': 'fail'}, 1, 'home'),
            ('Bluetooth missing from RAM', {'rest riverX15': 'no-bluetooth'}, 1, 'home'),
            ('kernel files lost', {'kernel': 'lost'}, 1, 'home'),
            ('menu lost', {'menu': 'lost'}, 1, 'home'),
            ('menu written, answer lost', {'menu': 'cable'}, 4, 'undo'),
            ('riverX15 hangs from the disk', {'start riverX15': 'hang'}, 4, 'person'),
            ('a check fails from the disk', {'after riverX15#2': 'fail'}, 1, 'undo')):
        lab = Lab()
        lab.save(faults=faults)
        rc, out = lab.run('install.sh', 'run')
        check(rc == code, f'install, {text}: exit {rc}', out)
        if ends == 'person':
            check('Never both volume keys' in out, f'install, {text}: asks for a person', out)
            lab.load()
            lab.save(mode='fastboot', ready=0)
        if ends != 'home':
            rc, out = lab.run('install.sh', 'undo')
            check(rc == 0, f'install, {text}: undo', out)
        check(lab.home(), f'install, {text}: home', out)
        lab.load()
        lab.save(faults={}, n={})
        if text in ('modules written, answer lost', 'kernel files lost', 'menu written, answer lost'):
            rc, out = lab.run('install.sh', 'run')
            check(rc == 0 and default(lab) == 'riverX15', f'install, {text}: run again', out)
        lab.clean(text)
    lab = Lab(boot_mb=110)
    rc, out = lab.run('install.sh', 'run')
    check(rc == 2 and 'not enough space' in out and lab.home() and not list((lab.f / 'root').rglob('*X15*')), 'too little space on /boot', out)
    print('install done', flush=True)


parts = {'gates': gates, 'install': install, 'left_behind': left_behind, 'damaged': damaged, 'signals': signals}
for name in sys.argv[2:] or parts:
    parts[name]()
print(f'desk side: {passed} checks passed, {failed} failed')
sys.exit(1 if failed else 0)
