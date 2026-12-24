#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The files that get installed: the boot menu, the kernel files, the initramfs of the image that was never started, the module
folder, the block list and the near level rule. Only reads the real files. Start it through run.sh."""
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
KIT = REPO / 'build/riverX15-daily'
FILES = KIT / 'files'
work = Path(sys.argv[1])
assert os.getpid() < 200, 'start it with run.sh'
sys.path.insert(0, str(REPO / 'build/roadmap/install-x12'))
import lk2nd_model  # noqa: E402

R12, R15 = '7.1.3-riverX12-g91c551eeacd7', '7.1.3-riverX15-gdfd7223a42f1'
TREE = 'sdm632-motorola-river.dtb'
passed = failed = 0


def check(ok, text, detail=''):
    global passed, failed
    if ok:
        passed += 1
        print('ok  ', text, flush=True)
    else:
        failed += 1
        print('FAIL', text, '\n' + str(detail)[-3000:], flush=True)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def run(*cmd, **kw):
    return subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, **kw)


def entries(text):
    head, *rest = re.split(r'(?m)^(?=label )', text)
    return head, {re.match(r'label (\S+)', e)[1]: e.rstrip('\n') for e in rest}


def options(entry):
    return re.search(r'(?m)^\tappend (.*)$', entry)[1].split()


# --- the menu
old, menu = (REPO / 'artifacts/river/riverX12/boot/extlinux.conf').read_text(), (FILES / 'extlinux.conf').read_text()
(h12, e12), (h15, e15) = entries(old), entries(menu)
check(list(e15) == ['riverX15', 'riverX12', 'postmarketOS'] and h15 == h12.replace('riverX12', 'riverX15'), 'riverX15, riverX12, postmarketOS')
check(e15['riverX12'] == e12['riverX12'] and e15['postmarketOS'] == e12['postmarketOS'], "riverX12's and Nura's entries are today's, byte for byte")
new = set(options(e15['riverX15'])) ^ set(options(e12['riverX12']))
check(new == {'oops=panic', 'aw8695.aw8691_drive=2', 'modprobe.blacklist=qcom_stats,radio_wcnss_fm', 'modprobe.blacklist=qcom_stats,radio_wcnss_fm,qcom_smbx'},
      'options: oops=panic, the vibration start and the charger on the block list are the only differences', new)
check('river_arm' not in menu and 'smbx.' not in menu, 'nothing arms the charger')
root = work / 'boot'
for d, source in (('riverX15', FILES), ('riverX12', REPO / 'artifacts/river/riverX12/boot')):
    (root / d).mkdir(parents=True)
    for n in ('vmlinuz', 'initramfs', TREE):
        (root / d / n).symlink_to(source / n)
(root / 'extlinux').mkdir()
for text, want in ((menu, 'riverX15'), (old, 'riverX12'), (menu.replace('default riverX15', 'default riverX12'), 'riverX12')):
    (root / 'extlinux/extlinux.conf').write_text(text)
    got, why = lk2nd_model.decide(root)
    check(got and got['label'] == want and got['tree'].name == TREE and got['tree'].parent.name == want, f'lk2nd would start {want}', why)

# --- the image that was never started
image = REPO / f'build/riverX15/out/img/ramboot-{R15}.img'
un = work / 'un'
text = run('unpack_bootimg', '--boot_img', str(image), '--out', str(un)).stdout
tested = run('unpack_bootimg', '--boot_img', str(REPO / f'build/riverX15/out/accept/ramboot-{R15}.img'), '--out', str(work / 'un2')).stdout
kernel = (un / 'kernel').read_bytes()
check(kernel == (FILES / 'vmlinuz').read_bytes() + (FILES / TREE).read_bytes() and (un / 'ramdisk').read_bytes() == (FILES / 'initramfs').read_bytes(),
      "the installed kernel, device tree and initramfs are the image's")
check(kernel == (work / 'un2/kernel').read_bytes(), 'kernel and device tree are also those of the image that passed the acceptance')
line = [re.search(r'(?m)^command line args: (.*)$', t)[1] for t in (text, tested)]
check(line[0] == line[1] and set(options(e15['riverX15'])) - set(line[0].split()) == {'aw8695.aw8691_drive=2'}, 'the menu has the tested options, plus the vibration start')
for f in ('un/kernel', 'un2/kernel', 'un2/ramdisk'):
    (work / f).unlink()


def cpio(path):
    """name -> (mode, sum) of an initramfs made of zstd parts"""
    data, out, p = subprocess.run(['zstd', '-dcq', str(path)], check=True, stdout=subprocess.PIPE).stdout, {}, 0
    while p < len(data):
        if data[p] == 0:
            p += 1
            continue
        assert data[p:p + 6] == b'070701', data[p:p + 6]
        v = [int(data[p + 6 + 8 * i:p + 14 + 8 * i], 16) for i in range(13)]
        name = data[p + 110:p + 109 + v[11]].decode()
        q = (p + 110 + v[11] + 3) & ~3
        if name != 'TRAILER!!!':
            out[name] = (v[1], sha(data[q:q + v[6]]))
        p = (q + v[6] + 3) & ~3
    return out


a = {n.replace(R12, 'R'): v for n, v in cpio(REPO / 'artifacts/river/riverX12/boot/initramfs').items()}
b = {n.replace(R15, 'R'): v for n, v in cpio(FILES / 'initramfs').items()}
differ = [n for n in a if n in b and a[n] != b[n]]
check(a.keys() == b.keys() and len(a) > 500, f"the initramfs has the {len(a)} names of riverX12's, which starts every day", a.keys() ^ b.keys())
check(all(n.startswith('usr/lib/modules/R/') and (n.endswith('.ko') or n.endswith('/modules.order')) for n in differ), f'only its {len(differ)} rebuilt modules differ', differ)
check(not any('smbx' in n for n in b), 'the charger module is not in it')

# --- the module folder
stage = REPO / f'build/riverX15/out/modstage/lib/modules/{R15}'
rows = dict(reversed(x.split('  ./')) for x in (FILES / 'modules.sums').read_text().splitlines())
with tarfile.open(REPO / f'build/riverX15/out/modules-{R15}.tar') as t:
    members = [m for m in t if not m.isdir()]
    got = {m.name.split(R15 + '/', 1)[1]: sha(t.extractfile(m).read()) for m in members}
check(got == rows and len(rows) == 874, f"the archive holds the {len(rows)} listed files")
check({n: sha((stage / n).read_bytes()) for n in rows} == rows, "and they are the build's")
accepted = dict(reversed(x.split('  ')) for x in (REPO / 'build/riverX15/out/accept/modules.sha256').read_text().splitlines())
check(all(rows[n] == s for n, s in accepted.items()) and len(accepted) == 183, 'the 183 modules of the acceptance are among them')
charged = (REPO / 'build/riverX15-charge/SHA256SUMS').read_text()
smbx = rows['kernel/drivers/power/supply/qcom_smbx.ko']
check(smbx in charged and smbx in (REPO / 'devices/river/approvals/riverX15.md').read_text(), 'the charger module is the one of the acceptance and of the charge')
m12 = {str(p.relative_to(q)) for q in [REPO / f'build/riverX12/out/modstage/lib/modules/{R12}'] for p in q.rglob('*') if p.is_file()}
check(rows.keys() - m12 == {'kernel/drivers/power/supply/qcom_smbx.ko'} and not m12 - rows.keys(), "riverX12's names plus the charger module")
check('qcom_smbx' not in re.sub(r'(?m)^kernel/drivers/power/supply/qcom_smbx.ko:.*$', '', (stage / 'modules.dep').read_text()), 'no other module pulls the charger module in')

# --- how the installed system resolves it: dry runs of modprobe on the whole folder, with the menu's block list
(work / 'root/lib').mkdir(parents=True)
(work / 'root/lib/modules').symlink_to(stage.parent)
for d in ('conf', 'none'):
    (work / d).mkdir()
block = next(o for o in options(e15['riverX15']) if o.startswith('modprobe.blacklist=')).split('=')[1].split(',')
(work / 'conf/menu.conf').write_text(''.join(f'blacklist {n}\n' for n in block))


def ask(conf, name):
    return run('modprobe', '-n', '-v', '-d', str(work / 'root'), '-S', R15, '-C', str(work / conf), '-b', name).stdout


device = 'of:NchargerT(null)Cqcom,pmi632-charger'
check(ask('conf', device) == '' and 'qcom_smbx.ko' in ask('none', device), 'the block list, and nothing else, keeps the charger module out')
check(all(m not in ask('conf', p.name) for m in ['qcom_smbx'] for p in [Path('aw8695'), Path('qcom_qg'), Path('tmd3702')]) and
      'aw8695.ko' in ask('conf', 'aw8695'), 'gauge, vibration and proximity load without it')
check('parm:           aw8691_drive:' in run('modinfo', str(stage / 'kernel/drivers/input/misc/aw8695.ko')).stdout, 'the vibration driver has the option')

# --- the near level, evaluated by the PC's udev on a harmless device with each kernel's name
text = (FILES / '61-river-proximity.rules').read_text()
check('Success: 1' in run('udevadm', 'verify', str(FILES / '61-river-proximity.rules')).stdout, 'udev accepts the rule')
check(text.count('ATTR{name}=="tmd3702"') == 2 and text.count('SUBSYSTEM!="iio"') == 1, 'the rule is for the proximity chip only')
rules = work / 'rules'
rules.mkdir()
(rules / '61-t.rules').write_text(text.replace('"iio"', '"mem"').replace('KERNEL=="iio*", ATTR{name}=="tmd3702"', 'KERNEL=="null"'))
levels = {}
for r in (R12, '7.1.3-river29-g8437cb0261ec', '7.1.3-riverX07-gf0fabe2762f9', '7.1.3-riverX13-g5d3b9cbe9efd', '7.1.3-riverX14-g372bf99ac0a7', R15, '7.1.3-riverX16-g1'):
    (work / 'osrelease').write_text(r + '\n')
    out = run('unshare', '--mount', 'bash', '-c', f'mount --bind {rules} /etc/udev/rules.d && mount --bind {work}/osrelease /proc/sys/kernel/osrelease && '
              'exec udevadm test /sys/class/mem/null').stdout
    levels[r.split('-')[1]] = re.findall(r'(?m)^PROXIMITY_NEAR_LEVEL=(\d+)$', out)
check(levels == {'riverX12': ['150'], 'river29': ['150'], 'riverX07': ['150'], 'riverX13': ['150'], 'riverX14': ['500'], 'riverX15': ['500'], 'riverX16': ['500']},
      'near level 150 on riverX12 and older, 500 from riverX14 on', levels)
# --- the prepared change of the tracked files: fits today's files, and their own tests pass with it (on a copy)
patch = KIT / 'daily-files.patch'
names = re.findall(r'(?m)^\+\+\+ b/(.*)$', patch.read_text())
copy = work / 'copy'
for n in names + ['scripts/river-packages.sh', 'devices/river/apps/packages.list', 'devices/river/apps/packages.expected', 'devices/river/fixes/rmtfs-slot.conf']:
    (copy / n).parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(REPO / n, copy / n)
done = 'DAILY=riverX15' in (copy / 'scripts/river-phone-lib.sh').read_text()      # after the install
p = run('git', 'apply', *(['--check', '-R'] if done else []), str(patch), cwd=copy, env=dict(os.environ, GIT_CEILING_DIRECTORIES=str(work)))
check(p.returncode == 0 and len(names) == 6, 'daily-files.patch fits the tracked files', p.stdout)
for n in ('tests/river-upgrade/test_upgrade_check.py', 'tests/river-apps/test_packages.py'):
    p = run('python3', '-B', str(copy / n), cwd=copy)
    check(p.returncode == 0 and 'Ran 15 tests' in p.stdout, f'{n} passes with it', p.stdout)
guide = (copy / 'docs/guides/upgrading-river.md').read_text()
check(re.findall(r'(?m)^ +sudo cp .*', guide) == [
    '       sudo cp -p /boot/extlinux/extlinux.conf /boot/extlinux/extlinux.conf.riverX15 && sync',
    '       sudo cp /boot/extlinux/extlinux.conf.riverX15 /boot/extlinux/extlinux.conf && sync'] and
    'Never write to `extlinux.conf.riverX12`' in guide and sha(old.encode()).startswith('f97b9c8b') and 'starts with `f97b9c8b`' in guide,
    "with it the upgrade guide never writes over riverX12's saved menu", guide)
print(f'files: {passed} checks passed, {failed} failed')
sys.exit(1 if failed else 0)
