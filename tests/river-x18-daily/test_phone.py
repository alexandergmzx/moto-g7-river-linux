#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Host test of phone.sh on a fake /boot (small memory file systems), stopped at every command that
writes, and on full disks. Start it through run.sh, which gives it its own namespaces.
After each stop lk2nd_model.py says what the phone would start; then the same command runs again.

Three kinds of stop at the N-th writing command:
  before   killed just before it
  half     killed in the middle: a half copied file, a half unpacked archive, half deleted folder
  cut      power cut just after it: everything written since the last sync is lost (empty files)"""
import hashlib
import io
import os
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
KIT = REPO / 'build/riverX18-daily'
sys.path.insert(0, str(REPO / 'build/roadmap/install-x12'))
import lk2nd_model  # noqa: E402

REL = '7.1.3-riverX18'
TREE = 'sdm632-motorola-river.dtb'
RULE = '61-river-proximity.rules'
WRITERS = ('cp', 'mv', 'rm', 'mkdir', 'rmdir', 'chmod', 'sync', 'tar')
assert os.getpid() < 100, 'start it with run.sh'

SHIM = r'''#!/bin/bash
# counts the writing commands of phone.sh and stops it at number $STOP_AT
n=$(basename "$0"); real=$(cat "$SHIMS/real-$n")
c=$(( $(cat "$SHIMS/count") + 1 )); echo $c > "$SHIMS/count"; echo "$c $n $*" >> "$SHIMS/log"
stop() { [[ $1 != cut ]] || while read -r f; do [[ ! -f $f ]] || : > "$f"; done < "$SHIMS/dirty"; kill -9 $PPID; exit 9; }
if [[ $c == "${STOP_AT:-0}" ]]; then
  case $KIND in
    before) stop before ;;
    half)
      case $n in
        cp) head -c $(( $(stat -c %s "$1") / 2 )) "$1" > "$2" ;;
        tar) $real "$@"; find "$3" -type f | sed -n '1~2p' | xargs rm -f; ;;
        rm) [[ $1 != -r ]] || /usr/bin/find "$2" -type f | sed -n '1~2p' | xargs /usr/bin/rm -f ;;
      esac
      stop half ;;
  esac
fi
$real "$@"; rc=$?
case $n in
  cp) echo "${@: -1}" >> "$SHIMS/dirty" ;;
  tar) /usr/bin/find "$3" -type f >> "$SHIMS/dirty" ;;
  mv) a=${@: -2:1} b=${@: -1}; sed -i "s|^$a\$|$b|" "$SHIMS/dirty" ;;
  sync) : > "$SHIMS/dirty" ;;
esac
if [[ $c == "${STOP_AT:-0}" ]]; then stop cut; fi
exit $rc
'''
work = Path(sys.argv[1])          # a memory file system made by run.sh
passed = failed = 0


def sh(*cmd, **kw):
    return subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, **kw)


def sha(data):
    return hashlib.sha256(data).hexdigest()


class Phone:
    def __init__(self, shell, boot_kb=8192, root_kb=8192):
        for m in ('root/boot', 'root'):
            while os.path.ismount(work / m):
                subprocess.run(['umount', work / m], check=True)
        for d in ('root', 'up', 'shims', 'bin'):
            shutil.rmtree(work / d, ignore_errors=True)
            (work / d).mkdir()
        self.shell, self.root, self.boot = shell, work / 'root', work / 'root/boot'
        self.mount(self.root, root_kb)
        self.boot.mkdir()
        self.mount(self.boot, boot_kb)
        for d in ('usr/lib/modules/7.1.3-riverX15-gdfd7223a42f1', 'usr/lib/modules/7.1.3-riverX12-g91c551eeacd7',
                  'boot/extlinux', 'boot/riverX15', 'boot/riverX12', 'etc/udev/rules.d'):
            (self.root / d).mkdir(parents=True)
        self.keep = {}
        for d in ('riverX15', 'riverX12', '.'):
            for f in ('vmlinuz', 'initramfs', TREE):
                data = (d + f).encode() * 3000
                (self.boot / d / f).write_bytes(data)
                self.keep[self.boot / d / f] = data
        self.menu15 = (REPO / 'artifacts/river/riverX15/boot/extlinux.conf').read_bytes()
        self.conf = self.boot / 'extlinux/extlinux.conf'
        self.rule = self.root / 'etc/udev/rules.d' / RULE
        shutil.copyfile(KIT / 'files' / RULE, self.rule)      # on the phone since riverX15
        self.conf.write_bytes(self.menu15)
        up = work / 'up'
        self.new = {f: os.urandom(200_000) for f in ('vmlinuz', 'initramfs', TREE)}
        for f, data in self.new.items():
            (up / f).write_bytes(data)
        for f in ('extlinux.conf', RULE):
            shutil.copyfile(KIT / 'files' / f, up / f)
        (up / 'extlinux.conf.riverX15').write_bytes(self.menu15)
        text = (KIT / 'phone.sh').read_text()
        if shell == 'busybox':          # this shell takes its own applets before anything in PATH
            names = 'awk cat cut df dirname find grep sed sha256sum uname'.split() + list(WRITERS)
            text = ''.join(f'{n}() {{ {work}/bin/{n} "$@"; }}\n' for n in names) + text
        (up / 'phone.sh').write_text(text)
        sums = []
        with tarfile.open(up / 'modules.tar', 'w') as t:
            for i in range(12):
                data = os.urandom(30_000)
                info = tarfile.TarInfo(f'{REL}/kernel/d{i % 3}/m{i}.ko')
                info.size = len(data)
                t.addfile(info, io.BytesIO(data))
                sums.append(f'{sha(data)}  ./kernel/d{i % 3}/m{i}.ko\n')
        (up / 'modules.sums').write_text(''.join(sums))
        (up / 'SHA256SUMS').write_text(''.join(
            f'{sha((up / f).read_bytes())}  {f}\n' for f in ('vmlinuz', 'initramfs', TREE, 'extlinux.conf', RULE, 'modules.sums')))
        self.uname = '7.1.3-riverX15-gdfd7223a42f1'
        self.make_bin()

    @staticmethod
    def mount(where, kb):
        subprocess.run(['mount', '-t', 'tmpfs', '-o', f'size={kb}k,mode=755', 'fake', where], check=True)

    def size(self, where, kb):
        subprocess.run(['mount', '--options-source=disable', '-o', f'remount,size={kb}k', where], check=True)

    def make_bin(self):
        """PATH of the phone side: the shims, then BusyBox applets or the PC's tools"""
        b = work / 'bin'
        for t in 'awk cat cut df dirname find grep sed sha256sum uname'.split() + list(WRITERS):
            real = f'/usr/bin/busybox {t}' if self.shell == 'busybox' else shutil.which(t, path='/usr/bin:/bin')
            if t == 'tar':                  # GNU tar on the phone too (river-rootfs-backup.sh needs it)
                real = '/usr/bin/tar'
            if t == 'sync':                 # the real one would flush the PC's own disks every time
                real = '/usr/bin/true'
            if t in WRITERS:
                (work / f'shims/real-{t}').write_text(real)
                (b / t).write_text(SHIM)
            elif t == 'uname':
                (b / t).write_text(f'#!/bin/sh\necho {self.uname}\n')
            else:
                (b / t).write_text(f'#!/bin/sh\nexec {real} "$@"\n')
            (b / t).chmod(0o755)

    def run(self, *args, stop=0, kind=''):
        s = work / 'shims'
        (s / 'count').write_text('0')
        (s / 'dirty').write_text('')
        (s / 'log').write_text('')
        shell = ['/usr/bin/busybox', 'sh'] if self.shell == 'busybox' else ['/usr/bin/dash']
        env = {'PATH': f'{work}/bin:/usr/bin:/bin', 'ROOT': str(self.root), 'SHIMS': str(s),
               'STOP_AT': str(stop), 'KIND': kind}
        p = sh(*shell, str(work / 'up/phone.sh'), *args, env=env, timeout=60)
        self.count = int((s / 'count').read_text())
        return p.returncode, p.stdout

    def starts(self):
        """What lk2nd would do, with the content checked: 'riverX15', 'riverX18', 'fastboot: ...' or 'BROKEN ...'"""
        for path, data in self.keep.items():
            if path.read_bytes() != data:
                return f'BROKEN {path}'
        entry, why = lk2nd_model.decide(self.boot)
        if not entry:
            return 'fastboot: ' + why
        if entry['label'] == 'riverX18':
            for f in self.new:
                if (self.boot / 'riverX18' / f).read_bytes() != self.new[f]:
                    return f'BROKEN riverX18 {f}'
            if not self.modules_ok():
                return 'BROKEN riverX18 modules'
            if self.level() != 'new' or 'aw8695.aw8691_drive=2' not in entry['append'].split():
                return 'BROKEN option'
        return entry['label']

    def modules_ok(self):
        d = self.root / 'usr/lib/modules' / REL
        rows = [x.split('  ') for x in (work / 'up/modules.sums').read_text().splitlines()]
        return d.is_dir() and all((d / n).is_file() and sha((d / n).read_bytes()) == h for h, n in rows)

    def level(self):
        """Which near level rule is there: never a part of one"""
        data = self.rule.read_bytes()
        return 'new' if data == (KIT / 'files' / RULE).read_bytes() else 'BROKEN'

    def leftovers(self):
        return [str(p) for p in self.root.rglob('*') if p.name.endswith('.new')]


def check(ok, text, detail=''):
    global passed, failed
    if ok:
        passed += 1
    else:
        failed += 1
        print('FAIL', text, detail, flush=True)


X = 'extlinux.conf.riverX15'
MENU = ('menu',)
BEFORE = [('modules',), ('kernel',)]
# name, commands before, command under test, what may start after a stop, what must start at the end
STEPS = (
    ('modules', [], ('modules',), {'riverX15'}, 'riverX15'),
    ('kernel', BEFORE[:1], ('kernel',), {'riverX15'}, 'riverX15'),
    ('menu', BEFORE, MENU, {'riverX15', 'riverX18'}, 'riverX18'),
    ('undo', BEFORE + [MENU], ('back',), {'riverX15', 'riverX18'}, 'riverX15'),
    ('remove', BEFORE + [MENU, ('back',)], ('remove',), {'riverX15'}, 'riverX15'),
)


def prepared(shell, before, **kw):
    p = Phone(shell, **kw)
    for c in before:
        rc, out = p.run(*c)
        assert rc == 0, (c, out)
    return p


def stops(shell):
    for name, before, cmd, may, end in STEPS:
        p = prepared(shell, before)
        rc, out = p.run(*cmd)
        total, log = p.count, (work / 'shims/log').read_text()
        check(rc == 0 and p.starts() == end and not p.leftovers(), f'{shell} {name}: plain run', out + p.starts())
        rc, out = p.run(*cmd)
        check(rc == 0 and p.starts() == end, f'{shell} {name}: second run', out)
        seen = set()
        for n in range(1, total + 1):
            for kind in ('before', 'half', 'cut'):
                p = prepared(shell, before)
                rc, out = p.run(*cmd, stop=n, kind=kind)
                where = f'{shell} {name}: {kind} at {n}/{total} ({log.splitlines()[n - 1][:70]})'
                check(rc != 0, where + ': was not stopped', out)
                got = p.starts()
                seen.add(got)
                check(got in may and p.level() != 'BROKEN', where, f'would start: {got}, rule {p.level()}')
                rc, out = p.run(*cmd)
                check(rc == 0 and p.starts() == end and not p.leftovers(), where + ': repeat', f'{out} {p.starts()} {p.leftovers()}')
                check(p.level() == 'new', where + ': the near level rule is not touched', out)
                if name == 'menu':                          # and the way back from each of those
                    rc, out = p.run('back')
                    check(rc == 0 and p.conf.read_bytes() == p.menu15, where + ': undo', out)
        check(seen == may, f'{shell} {name}: states met {seen}, expected {may}')
        print(f'{shell} {name}: {total} writing commands, 3 stops at each', flush=True)


def full(shell):
    """The disk fills at every possible point: real "No space left on device" from a small tmpfs"""
    n = refused = 0
    for name, before, cmd, _, end in STEPS[:3]:
        where = 'root' if name == 'modules' else 'boot'
        for spare in range(0, 760, 24):
            p = prepared(shell, before)
            place = p.root if where == 'root' else p.boot
            s = os.statvfs(place)
            p.size(place, (s.f_blocks - s.f_bfree) * s.f_frsize // 1024 + spare)
            was = p.starts()
            rc, out = p.run(*cmd)
            n += 1
            if rc == 0:
                check(p.starts() == end, f'{shell} full {name} {spare} KB', out)
            else:
                refused += 1
                check('disk full' in out or 'cannot create' in out or 'No space' in out, f'{shell} full {name} {spare} KB: message', out)
                check(p.starts() == was and not p.leftovers(), f'{shell} full {name} {spare} KB', out + p.starts() + str(p.leftovers()))
                p.size(place, 8192)
                rc, out = p.run(*cmd)
                check(rc == 0 and p.starts() == end, f'{shell} full {name} {spare} KB: repeat with room', out)
    check(refused > 20, f'{shell}: the disk was really full in some cases ({refused})')
    print(f'{shell} full disk: {n} cases, {refused} of them ran out of space', flush=True)
    p = Phone(shell)
    check(p.run('space', '5000', '5000')[0] == 0, 'space: enough')
    for a, b in (('9000', '10'), ('10', '9000')):
        rc, out = p.run('space', a, b)
        check(rc == 1 and 'not enough space' in out and p.count == 0, 'space: refused', out)


def refusals(shell):
    def unchanged(p, before_bytes):
        return p.conf.read_bytes() == before_bytes
    p = Phone(shell)
    rc, out = p.run(*MENU)
    check(rc == 1 and unchanged(p, p.menu15), 'menu without kernel files', out)
    p = prepared(shell, BEFORE)
    p.rule.unlink()
    rc, out = p.run(*MENU)
    check(rc == 1 and unchanged(p, p.menu15) and 'near level' in out, 'menu without the near level rule', out)
    p = prepared(shell, BEFORE)
    p.conf.write_bytes(b'default other\n')
    rc, out = p.run(*MENU)
    check(rc == 1 and unchanged(p, b'default other\n'), 'menu over an unknown menu', out)
    rc, out = p.run('back')
    check(rc == 0 and unchanged(p, p.menu15), 'undo without a saved copy uses the uploaded one', out)
    (p.boot / 'extlinux' / X).write_bytes(b'x')
    rc, out = p.run(*MENU)
    check(rc == 1 and unchanged(p, p.menu15), 'another file under the saved name', out)
    p = prepared(shell, BEFORE)               # as on the phone since the everyday apps: the copy is there already
    (p.boot / 'extlinux' / X).write_bytes(p.menu15)
    rc, out = p.run(*MENU)
    check(rc == 0 and p.starts() == 'riverX18' and (p.boot / 'extlinux' / X).read_bytes() == p.menu15, 'the copy exists already', out)
    p = prepared(shell, BEFORE + [MENU])
    (p.boot / 'extlinux' / X).write_bytes(p.menu15[:100])
    p.conf.write_bytes(b'')
    check(p.starts().startswith('fastboot'), 'an empty menu leads to fastboot')
    rc, out = p.run('back')
    check(rc == 0 and unchanged(p, p.menu15), 'undo with a broken saved copy and an empty menu', out)
    p = prepared(shell, BEFORE)               # the PC gave up waiting: a late "menu" writes nothing, the way back still works
    (work / 'up/stop').write_text('')
    rc, out = p.run(*MENU)
    check(rc == 1 and 'stopped waiting' in out and p.count == 0 and unchanged(p, p.menu15), 'menu after the stop file', out)
    rc, out = p.run('back')
    check(rc == 0 and unchanged(p, p.menu15), 'back with the stop file', out)
    (work / 'up/stop').unlink()
    # ... also if the file comes while "menu" is at its first write (the saved copy)
    real = (work / 'shims/real-cp').read_text()
    (work / 'shims/slowcp').write_text(f'#!/bin/sh\n: > {work}/up/stop\nexec {real} "$@"\n')
    (work / 'shims/slowcp').chmod(0o755)
    (work / 'shims/real-cp').write_text(str(work / 'shims/slowcp'))
    rc, out = p.run(*MENU)
    check(rc == 1 and 'stopped waiting' in out and p.count > 0 and unchanged(p, p.menu15) and not p.leftovers(), 'the stop file comes during menu', out)
    p = prepared(shell, BEFORE + [MENU])
    rc, out = p.run('remove')
    check(rc == 1 and p.starts() == 'riverX18', 'remove while riverX18 is the default', out)
    p.run('back')
    p.uname = REL
    p.make_bin()
    rc, out = p.run('remove')
    check(rc == 1 and p.modules_ok(), 'remove while riverX18 runs', out)
    p = prepared(shell, [('modules',)])
    next((p.root / 'usr/lib/modules' / REL).rglob('*.ko')).write_bytes(b'x')
    rc, out = p.run('modules')
    check(rc == 1 and 'look first' in out, 'an altered module folder is not overwritten', out)
    for text in (b'somebody else', None):          # a near level rule that nobody here wrote, or none
        p = Phone(shell)
        p.rule.write_bytes(text) if text else p.rule.unlink()
        rc, out = p.run('state')
        check(('near-rule other' if text else 'near-rule missing') in out, 'state names it', out)
        rc, out = p.run('remove')
        check(rc == 0 and (p.rule.read_bytes() == text if text else not p.rule.exists()), 'remove leaves it', out)
    p = Phone(shell)
    (p.root / 'etc/systemd/system').mkdir(parents=True)
    (p.root / 'etc/systemd/system/river-charge.service').write_text('x')
    out = p.run('state')[1]
    check('charge-unit river-charge.service' in out and 'charge-switch on' in out, 'state: charge units, switched on', out)
    (p.root / 'var/lib/river-charging').mkdir(parents=True)
    (p.root / 'var/lib/river-charging/off').write_text('off')
    out = p.run('state')[1]
    check('charge-unit river-charge.service' in out and 'charge-switch off' in out, 'state: charge units, switched off', out)
    out = Phone(shell).run('state')[1]
    check('charge-unit' not in out and 'charge-switch off' in out, 'state: no charge units', out)
    p = prepared(shell, BEFORE)
    subprocess.run(['mount', '--options-source=disable', '-o', 'remount,ro', p.boot], check=True)
    for c in (('kernel',), MENU, ('back',)):
        rc, out = p.run(*c)
        check(rc == 1 and 'writable' in out, f'read-only /boot: {c}', out)
    p = Phone(shell)
    (work / 'up' / TREE).write_bytes(b'damaged')
    rc, out = p.run('kernel')
    check(rc == 1 and not (p.boot / 'riverX18' / TREE).exists(), 'a damaged upload', out)
    rc, out = p.run('state')
    check(rc == 0 and p.count == 0 and 'default riverX15' in out and 'near-rule new' in out, 'state writes nothing', out)
    for bad in ((), ('remove-all',), ('unsave', X), ('rule',)):
        rc, out = p.run(*bad)
        check(rc == 1 and p.count == 0, f'bad arguments {bad}', out)
    print(f'{shell} refusals done', flush=True)


for which in ('dash', 'busybox'):
    refusals(which)
    full(which)
    stops(which)
print(f'phone side: {passed} checks passed, {failed} failed')
sys.exit(1 if failed else 0)
