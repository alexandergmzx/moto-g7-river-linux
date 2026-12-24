#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Host tests for riverX15: kernel source, build and image, the phone helper, and acceptance.sh against stand-ins.

Usage: python3 tests/river-x15/test_x15.py [-v] [CLASS...]     about a minute
Runs in the closed namespace of tests/river-charge-controller/own-charge/sandbox.py: no network, no sound device, and the
real ssh, fastboot and sound tools cannot be opened. Needs the untracked kit in build/riverX15; skipped without it.
"""
import gzip
import hashlib
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
KIT = ROOT / 'build/riverX15'
SRC = KIT / 'linux'
OUT = KIT / 'out'


def load(path, name=None):
    spec = importlib.util.spec_from_file_location(name or Path(path).stem.replace('-', '_'), path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


sandbox = load(ROOT / 'tests/river-charge-controller/own-charge/sandbox.py')
if __name__ == '__main__':
    if not (KIT / 'lib.sh').exists() or not SRC.exists():
        print('SKIPPED: no kit or kernel worktree here')
        sys.exit(0)
    sandbox.enter()
sandbox.check()

x14 = load(ROOT / 'tests/river-x14/test_x14.py')
OWN = ROOT / 'tests/river-charge-controller/own-charge/test_modules.py'       # runs everything when loaded: only its functions here
own = {'__file__': str(OWN), '__name__': 'own'}
exec(OWN.read_text().rpartition('\nmain()')[0], own)       # pylint: disable=exec-used
X12, X13, X14, X15 = '91c551eeacd7', '5d3b9cbe9efd', '372bf99ac0a7', 'dfd7223a42f1'
CONTROLLER, DISPLAY = '641b5d01ca5a', '64ad6b759f0d'
RELEASE = f'7.1.3-riverX15-g{X15}'
DTS = 'arch/arm64/boot/dts/qcom/sdm632-motorola-river.dts'
SMBX, QG = 'drivers/power/supply/qcom_smbx.c', 'drivers/power/supply/qcom_qg.c'
MADERA = 'sound/soc/qcom/river-madera.c'
CHARGER = {'Documentation/devicetree/bindings/power/supply/qcom,pmi8998-charger.yaml', 'arch/arm64/boot/dts/qcom/pmi632.dtsi',
           'drivers/power/supply/Kconfig', 'drivers/power/supply/power_supply_core.c', SMBX, 'include/linux/power_supply.h'}
SENSORS = {'drivers/iio/light/tmd3702.c', 'drivers/input/misc/aw8695.c', MADERA}


def git(*args):
    return subprocess.run(['git', '-C', str(SRC), *args], check=True, capture_output=True, text=True).stdout


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def changed(text):
    """The added and removed lines of a diff, without the headers."""
    return [x for x in text.splitlines() if x[:1] in '+-' and not x.startswith(('+++', '---'))]


class Kernel(unittest.TestCase):
    def test_head_and_clean(self):
        self.assertTrue(git('rev-parse', 'HEAD').startswith(X15))
        self.assertEqual(git('status', '--porcelain'), '')

    def test_every_file_comes_from_one_side(self):
        self.assertEqual(set(git('diff', '--name-only', X14, X15).split()), CHARGER | {DTS, QG})
        self.assertEqual(set(git('diff', '--name-only', CONTROLLER, X15).split()), SENSORS | {DTS, QG})
        for files, side in ((CHARGER, CONTROLLER), (SENSORS, X14), ({QG}, DISPLAY)):
            for f in files:
                self.assertEqual(git('rev-parse', f'{X15}:{f}'), git('rev-parse', f'{side}:{f}'), f)
        self.assertEqual(changed(git('diff', X14, X15, '--', DTS)), changed(git('diff', X12, X13, '--', DTS)))
        self.assertEqual(changed(git('diff', X13, X15, '--', DTS)), changed(git('diff', X12, X14, '--', DTS)))

    def test_against_riverX13(self):
        """Beyond riverX14's parts: the controller's pause and the display fix, nothing else."""
        self.assertEqual(set(git('diff', '--name-only', X13, X15).split()), SENSORS | {DTS, SMBX, QG})
        self.assertEqual(changed(git('diff', X13, X15, '--', SMBX)), changed(git('diff', X13, CONTROLLER, '--', SMBX)))

    def test_the_display_patch_is_the_recorded_one(self):
        want = (ROOT / 'build/handson/display/gauge-status.patch').read_text()
        self.assertEqual(changed(git('diff', X14, X15, '--', QG)), changed(want[want.index('diff --git'):want.index('\n-- \n')]))

    def test_caps_are_riverX12s(self):
        cap = re.compile(r'VOL_MAX|_PGA_MAX|_DIG_MAX|limit_volume|cap_sx|COMPONENTS|river-.*cap')
        old, new = (git('show', f'{v}:{MADERA}') for v in (X12, X15))
        lines = [[x for x in s.splitlines() if cap.search(x)] for s in (old, new)]
        self.assertEqual(len(lines[0]), 39)
        self.assertEqual(*lines)
        for name in ('river_cap_sx_volume', 'river_amp_late_probe'):
            self.assertEqual(*(re.search(rf'^static int {name}\(.*?^}}', s, re.M | re.S)[0] for s in (old, new)))

    def test_the_real_proximity_and_vibration_drivers(self):
        """riverX14's own test on this commit: the proximity driver on a simulated chip; the vibration file is riverX10's."""
        with mock.patch.object(x14, 'X14', X15):
            for name in ('test_proximity_supply', 'test_the_tested_drivers_are_unchanged'):
                result = unittest.TestResult()
                x14.Kernel(name).run(result)
                self.assertEqual((result.testsRun, result.failures + result.errors + result.skipped), (1, []))

    def test_unarmed_probe_touches_nothing(self):
        own['unarmed'](git('show', f'{X15}:{SMBX}'))

    def test_registers_the_driver_cannot_reach(self):
        """Statically; the dead-man suite checks the same at every write of its scenarios."""
        s = git('show', f'{X15}:{SMBX}')
        offsets = {n: int(v, 16) for n, v in re.findall(r'^#define ([A-Z]\w+)\s+0x([0-9a-f]{2,3})$', s, re.M)}
        self.assertGreater(len(offsets), 35)
        self.assertLess(max(offsets.values()), 0x700)       # 0x4809 is 0x3809 above the driver's base of 0x1000
        # The JEITA block has one name, and nothing uses it
        self.assertEqual({n for n, v in offsets.items() if 0x90 <= v <= 0xa3}, {'JEITA_EN_CFG'})
        self.assertEqual(len(re.findall(r'\bJEITA_EN_CFG\b', s)), 1)
        # every write goes through the base plus a name, a table entry or a saved register
        calls = re.findall(r'regmap_(?:write|update_bits)\(\s*chip->regmap,\s*(.*?),\s', s)
        self.assertGreater(len(calls), 20)
        for a in calls:
            self.assertRegex(a, r'^chip->base \+ ([A-Z]\w+|saved->addr|init_seq\[i\]\.addr)$')
            if a.split()[-1].isupper():
                self.assertIn(a.split()[-1], offsets)
        self.assertEqual(len(re.findall(r'regmap_\w+\(', s)), len(calls) + len(re.findall(r'regmap_(?:read|bulk_read)\(', s)))
        # WD_CFG bit 7: the two bytes of the dead-man, and the start table, which only ever clears it
        self.assertRegex(s, r'PMI632_LOCAL_WDOG_ARMED\s+0x42\n')
        self.assertRegex(s, r'PMI632_LOCAL_WDOG_OFF\s+0x00\n')
        table = s[s.index('smb5_pmi632_init_seq[] = {'):]
        entry = re.search(r'\{ \.addr = WD_CFG,.*?\.val = (\w+) \}', table[:table.index('\n};')], re.S)
        self.assertEqual(entry[1], '0')


@unittest.skipUnless((OUT / 'accept/SHA256SUMS').exists(), 'not built and packed')
class Built(unittest.TestCase):
    MOD = OUT / f'modstage/lib/modules/{RELEASE}'

    def test_config(self):
        def config(p):
            return set(x for x in Path(ROOT, p, 'build/.config').read_text().splitlines() if x.startswith('CONFIG_') or 'is not set' in x)
        new = config('build/riverX15/out')
        self.assertEqual(new ^ config('build/riverX14/out'), {
            'CONFIG_LOCALVERSION="-riverX14"', 'CONFIG_LOCALVERSION="-riverX15"', '# CONFIG_CHARGER_QCOM_SMB2 is not set', 'CONFIG_CHARGER_QCOM_SMB2=m'})
        self.assertEqual(new ^ config('build/riverX13/out3'), {'CONFIG_LOCALVERSION="-riverX13"', 'CONFIG_LOCALVERSION="-riverX15"'})

    def fdt(self, node, name, kind='u'):
        return subprocess.run(['fdtget', '-t', kind, str(OUT / 'build/arch/arm64/boot/dts/qcom/sdm632-motorola-river.dtb'), node, name],
                              check=True, capture_output=True, text=True).stdout.strip()

    def test_device_tree(self):
        node = '/soc@0/spmi@200f000/pmic@2/charger@1000'
        self.assertEqual(self.fdt(node, 'status', 's'), 'okay')
        self.assertEqual(self.fdt(node, 'compatible', 's'), 'qcom,pmi632-charger')
        self.assertEqual(self.fdt('/battery', 'constant-charge-current-max-microamp'), '300000')
        self.assertEqual(self.fdt('/battery', 'constant-charge-voltage-max-microvolt'), '4200000')
        self.assertFalse(re.search('power-supplies', subprocess.run(
            ['fdtget', '-p', str(OUT / 'build/arch/arm64/boot/dts/qcom/sdm632-motorola-river.dtb'), '/soc@0/spmi@200f000/pmic@2/fuel-gauge@4800'],
            check=True, capture_output=True, text=True).stdout))

    def test_modules(self):
        def names(p):
            return {str(x.relative_to(p)) for x in Path(p).rglob('*.ko')}
        ours = names(self.MOD)
        old = names(ROOT / 'build/riverX14/out/modstage/lib/modules/7.1.3-riverX14-g372bf99ac0a7')
        self.assertEqual(ours ^ old, {'kernel/drivers/power/supply/qcom_smbx.ko'})
        self.assertEqual(ours, names(ROOT / 'build/riverX13/out3/modstage/lib/modules/7.1.3-riverX13-g5d3b9cbe9efd'))
        smbx = self.MOD / 'kernel/drivers/power/supply/qcom_smbx.ko'
        data = smbx.read_bytes()        # modinfo is one program with insmod, closed in here
        for text in (f'vermagic={RELEASE} ', 'alias=of:N*T*Cqcom,pmi632-charger', 'parmtype=river_arm:bool', 'river_last_pause'):  # the last: the controller's version
            self.assertIn(text.encode(), data)
        self.assertIn(b'pmi632-charger', (self.MOD / 'kernel/drivers/power/supply/qcom_qg.ko').read_bytes())     # the display fix

    def test_image(self):
        t = OUT / 'accept'
        img = t / f'ramboot-{RELEASE}.img'
        self.assertLess(img.stat().st_size, 32 << 20)
        with tempfile.TemporaryDirectory() as d:
            info = subprocess.run(['unpack_bootimg', '--boot_img', str(img), '--out', d], check=True, capture_output=True, text=True).stdout
            kernel = (OUT / 'build/arch/arm64/boot/Image.gz').read_bytes()
            self.assertEqual(Path(d, 'kernel').read_bytes(), kernel + (OUT / 'build/arch/arm64/boot/dts/qcom/sdm632-motorola-river.dtb').read_bytes())
            self.assertIn(f'Linux version {RELEASE} '.encode(), gzip.decompress(kernel))
            line = re.search('^command line args: (.*)$', info, re.M)[1]
            self.assertTrue(line.endswith(' qcom_qg.follow_current=1 oops=panic panic=10 modprobe.blacklist=qcom_stats,radio_wcnss_fm,qcom_smbx'))
            self.assertNotIn('river_arm', line)
            addon = Path(d, 'addon')
            addon.mkdir()
            data = subprocess.run(['zstd', '-dc', str(t / 'initramfs-addon.cpio.zst')], check=True, capture_output=True).stdout
            subprocess.run(['cpio', '-id', '--quiet'], input=data, cwd=addon, check=True)
            self.assertTrue(Path(d, 'ramdisk').read_bytes().endswith((t / 'initramfs-addon.cpio.zst').read_bytes()))
            late, early = addon / 'river-late-modules', addon / f'usr/lib/modules/{RELEASE}'
            self.assertEqual([str(x.relative_to(addon)) for x in addon.rglob('qcom_smbx.ko')],
                             ['river-late-modules/kernel/drivers/power/supply/qcom_smbx.ko'])
            # The initramfs index does not know the charger; the one for the running system does, so only the block list keeps it out
            self.assertNotIn('qcom_smbx', (early / 'modules.alias').read_text() + (early / 'modules.dep').read_text())
            self.assertRegex((late / 'modules.alias').read_text(), r'alias of:N\*T\*Cqcom,pmi632-charger qcom_smbx')
            # No other module pulls it in
            self.assertEqual([x for x in (late / 'modules.dep').read_text().splitlines() if 'qcom_smbx' in x.partition(':')[2]], [])
            self.assertNotIn('smbx', (late / 'modules.softdep').read_text())
            sums = dict(x.split()[::-1] for x in (t / 'modules.sha256').read_text().splitlines())
            for name, want in sums.items():
                self.assertEqual(sha(late / name if (late / name).exists() else early / name), want, name)
        self.assertEqual(sums.keys() - {x.split()[1] for x in (ROOT / 'build/riverX14/out/accept/modules.sha256').read_text().splitlines()},
                         {'kernel/drivers/power/supply/qcom_smbx.ko'})

    def test_recorded_sums(self):
        lib = (KIT / 'lib.sh').read_text()
        self.assertIn(f'release={RELEASE}\n', lib)
        self.assertIn(f'image_sum={sha(OUT / "accept" / f"ramboot-{RELEASE}.img")}\n', lib)
        self.assertIn(f'sums_sum={sha(OUT / "accept/modules.sha256")}\n', lib)
        record = (KIT / 'record-draft.md').read_text()
        self.assertRegex(record, r'(?m)^Approval: pending$')
        for p in (OUT / f'accept/ramboot-{RELEASE}.img', OUT / 'accept/modules.sha256', OUT / f'img/ramboot-{RELEASE}.img', OUT / f'modules-{RELEASE}.tar',
                  OUT / 'build/.config', OUT / 'build/arch/arm64/boot/dts/qcom/sdm632-motorola-river.dtb', KIT / 'SHA256SUMS',
                  self.MOD / 'kernel/drivers/power/supply/qcom_smbx.ko', self.MOD / 'kernel/drivers/power/supply/qcom_qg.ko'):
            self.assertIn(sha(p), record, p.name)


# --- the phone helper on a made-up phone ----------------------------------------------------------
class Phone(x14.PhoneSide):
    """riverX14's tests of the jack and the parts, on riverX15's helper, plus the charger."""
    test_vibration_round = test_volume_keys = None      # not part of this kit

    def module(self):
        d = Path(self.enterContext(tempfile.TemporaryDirectory()))
        shutil.copy(KIT / 'phone.py', d)
        shutil.copy(ROOT / 'build/riverX12/accept-phone.py', d / 'x12.py')
        shutil.copy(ROOT / 'build/handson/phone/plug_watch.py', d)
        return load(d / 'phone.py', 'x15_phone')

    def made_up(self, cmdline='quiet oops=panic modprobe.blacklist=qcom_stats,radio_wcnss_fm,qcom_smbx', loaded=False, armed='N', status='Discharging',
                current='-90000', on_load=None, on_unload=None, supply=False, insmod=0, rmmod=0, log='not armed (river_arm=1 not given); charger not touched',
                module=True, alias=True, start=None, bound=False, oops='1'):
        """Runs charger() with these files and registers. Returns (failed, stopped, calls, output, module)."""
        m = self.module()
        d = Path(self.enterContext(tempfile.TemporaryDirectory()))
        rel = os.uname().release
        regs = {a: '00' for a in m.SETTINGS + m.STATUS} | {'1006': '47'} | (start or {})
        base = f'/usr/lib/modules/{rel}'
        supplies = ['qcom-qg', 'tcpm-source-psy-x']
        def put(p, text):
            f = Path(f'{d}{p}')
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(text)
        def registers():
            text = bytearray(b'.' * (0x1700 * 9))
            for a, v in regs.items():
                text[int(a, 16) * 9:int(a, 16) * 9 + 9] = f'{a}: {v}\n'.encode()
            put('/sys/kernel/debug/regmap/0-02/registers', text.decode())
        registers()
        put('/proc/cmdline', cmdline)
        put('/proc/sys/kernel/panic_on_oops', oops)
        put('/sys/class/power_supply/qcom-qg/status', status)
        put('/sys/class/power_supply/qcom-qg/current_now', current)
        put(f'{base}/modules.alias', 'alias of:N*T*Cqcom,pmi632-charger qcom_smbx\n' if alias else '')
        if module:
            put(f'{base}/kernel/drivers/power/supply/qcom_smbx.ko', '')
        calls, dmesg = [], ['boot']
        def is_loaded(yes):
            gone = Path(f'{d}{m.SMBX}/parameters/river_arm')     # not rmtree: os.open is replaced meanwhile
            if gone.exists():
                gone.unlink()
                gone.parent.rmdir()
                gone.parent.parent.rmdir()
            if yes:
                put(f'{m.SMBX}/parameters/river_arm', armed)
        is_loaded(loaded)
        def run(*cmd, timeout=60):
            if cmd == ('dmesg',):
                return 0, '\n'.join(dmesg)
            calls.append(' '.join(cmd))
            if cmd[0] == 'insmod':
                if insmod:
                    return insmod, 'refused'
                is_loaded(True)
                dmesg.append(log)
                regs.update(on_load or {})
                if supply:
                    supplies.append('pmi632-charger')
            elif cmd[0] == 'rmmod':
                if rmmod:
                    return rmmod, 'in use'
                is_loaded(False)
                supplies[:] = [x for x in supplies if x != 'pmi632-charger']
                regs.update(on_unload or {})
            registers()
            return 0, ''
        def found(p):
            if 'power_supply' in p:
                return ['/sys/class/power_supply/' + x for x in supplies]
            return ['/sys/bus/platform/devices/x:charger@1000/driver'] if bound and 'platform' in p else []
        real_open, real_exists = os.open, os.path.exists
        lines, stopped = [], False
        with mock.patch.multiple(m, read=lambda p, _='': Path(f'{d}{p}').read_text().strip() if real_exists(f'{d}{p}') else '', glob=mock.Mock(glob=found)), \
                mock.patch.object(m.x12, 'run', run), mock.patch.object(m.time, 'sleep'), \
                mock.patch.object(m.os.path, 'exists', lambda p: real_exists(f'{d}{p}')), \
                mock.patch.object(m.os.path, 'isfile', lambda p: real_exists(f'{d}{p}')), \
                mock.patch.object(m.os, 'open', lambda p, *a: real_open(f'{d}{p}', *a)), \
                mock.patch('builtins.print', lambda *a, **k: lines.append(' '.join(map(str, a)))):
            try:
                m.charger()
            except SystemExit as e:
                self.assertEqual(e.code, 3)
                stopped = True
        return m.x12.failed, stopped, calls, '\n'.join(lines), real_exists(f'{d}{m.SMBX}')

    def test_charger_passes(self):
        failed, stopped, calls, text, loaded = self.made_up(on_load={'1310': '10'})
        self.assertFalse(failed or stopped, text)
        self.assertEqual(calls, [f'insmod /usr/lib/modules/{os.uname().release}/kernel/drivers/power/supply/qcom_smbx.ko', 'rmmod qcom_smbx'])
        self.assertIn('62 charger settings as before', text)
        self.assertIn('1310 00>10', text)
        self.assertFalse(loaded)

    def test_charger_does_not_load_when_something_is_wrong_before(self):
        for k in ({'cmdline': 'quiet'}, {'cmdline': 'modprobe.blacklist=qcom_smbx qcom_smbx.river_arm=1'}, {'cmdline': 'modprobe.blacklist=qcom_smbxx'},
                  {'loaded': True}, {'status': 'Charging'}, {'status': 'Not charging'}, {'module': False}, {'alias': False}, {'oops': '0'}):
            with self.subTest(k):
                failed, stopped, calls, text, _ = self.made_up(**k)
                self.assertTrue(failed, text)
                self.assertEqual(calls, [])
        for k in ({'start': {'1042': '01'}}, {'start': {'1006': '43'}}, {'current': '290000'}, {'current': ''}, {'start': {'1042': 'XX'}}):
            with self.subTest(k):
                failed, stopped, calls, text, _ = self.made_up(**k)
                self.assertTrue(stopped, text)
                self.assertEqual(calls, [])

    def test_charger_failures_unload_the_module(self):
        for k in ({'log': 'something else'}, {'supply': True}, {'bound': True}, {'on_unload': {'1070': '3d'}}, {'on_unload': {'1651': '80'}}, {'on_load': {'1090': '01'}}):
            with self.subTest(k):
                failed, stopped, calls, text, loaded = self.made_up(**k)
                self.assertTrue(failed and not stopped, text)
                self.assertEqual(calls[-1], 'rmmod qcom_smbx')
                self.assertFalse(loaded)
        for k in ({'armed': 'Y'}, {'armed': ''}, {'on_load': {'1042': '01'}}, {'on_load': {'1006': '43'}}):
            with self.subTest(k):
                failed, stopped, calls, text, loaded = self.made_up(**k)
                self.assertTrue(stopped, text)
                self.assertEqual(calls[-1], 'rmmod qcom_smbx')
                self.assertFalse(loaded)
        self.assertTrue(self.made_up(rmmod=1)[1])
        failed, stopped, calls, _, _ = self.made_up(insmod=1)
        self.assertTrue(failed and not stopped)
        self.assertEqual(len(calls), 1)

    def test_nothing_in_the_kit_can_arm(self):
        for f in ('phone.py', 'acceptance.sh', 'lib.sh', 'phone/lib.sh', 'phone/x15.sh', 'pack-acceptance.sh'):
            text = (KIT / f).read_text()
            for bad in ('river_arm=1\'', 'river_arm=1"', 'river_confirm', 'river_hw_deadman', "'river_arm=", 'modprobe qcom'):
                self.assertNotIn(bad, text, f)
        self.assertEqual(re.findall(r"run\('insmod'.*", (KIT / 'phone.py').read_text()), ["run('insmod', module)        # never a parameter here"])

    def test_register_list(self):
        m = self.module()
        text = (ROOT / 'tests/river-charger/watchdog-cutoff/river-wdog-cutoff-phone.sh').read_text()
        self.assertEqual(sorted(m.SETTINGS + m.STATUS), sorted(re.search(r'for a in ([\s\S]*?); do', text[text.index('\nregs)'):])[1].replace('\\', '').split()))

    def test_boot_expects_only_our_node(self):
        node = '/proc/device-tree/soc@0/spmi@200f000/pmic@2/charger@1000/compatible'
        for nodes, bad in (([node], False), ([], True), ([node, node.replace('pmic@2', 'pmic@0')], True), ([node.replace('1000', '1300')], True)):
            with self.subTest(nodes):
                m = self.module()
                def boot(_release, _sums):
                    m.x12.check(not m.x12.live_charger_nodes(), 'no enabled charger node in the device tree')
                with mock.patch.multiple(m.x12, live_charger_nodes=lambda: nodes, boot=boot), mock.patch.object(m, 'kept_out'), mock.patch('builtins.print'):
                    m.boot('r', 's')
                self.assertEqual(m.x12.failed, bad)


class Rounds(x14.Rounds):
    """The tone round on riverX14's made-up phone commands; only its tone test applies."""
    test_quiet = test_prox_puts_the_panel_back = test_unlock = test_plug_runs_with_the_new_cues = test_derived_files_differ_only_as_meant = None

    def run_round(self, shell, part, env=None, script='x15.sh'):
        hand, kit = x14.HANDSON, self.enterContext(tempfile.TemporaryDirectory())
        shutil.copytree(KIT / 'phone', Path(kit, 'phone'))
        for f in ('plug.sh', 'rotation.sh', 'x14.sh'):      # the shared harness copies them, nothing runs them
            Path(kit, 'phone', f).write_text('exit 9\n')
        shutil.copy(KIT / 'phone/x15.sh', Path(kit, 'phone/x14.sh'))
        with mock.patch.object(x14, 'KIT', Path(kit)), mock.patch.object(x14, 'HANDSON', hand):
            return super().run_round(shell, part, {'RELEASE': RELEASE, **(env or {})}, 'x14.sh')

    def test_refusals(self):
        self.assertIn('refused: not a riverX15', self.run_round(['dash'], 'tone', {'RELEASE': '7.1.3-riverX14-g1'})[1])

    def test_the_round_is_riverX14s(self):
        """riverX14's, but for the lines that save the volume."""
        def part(p):
            t = p.read_text()
            return t[t.index('\taudio_begin'):t.index('\n\t;;', t.index('\taudio_begin'))].replace('x14', 'x15').splitlines()
        new, old = part(KIT / 'phone/x15.sh'), part(ROOT / 'build/riverX14/phone/x14.sh')
        self.assertEqual([x for x in old if x not in new], ['\t[ "$HP" = "$S_DEF" ] || savevol "$HP"'])
        self.assertEqual([x for x in new if x not in old and not x.strip().startswith('#')],
                         ['\tkept || savevol "$HP" || savevol "$HP"', '\tkept || refuse "the volume to put back is not known"'])

    def test_volume_is_only_changed_when_it_can_be_put_back(self):
        """pactl gives no volume for the first calls. One failure costs nothing; three, and the sink is never touched."""
        stub = x14.STUB.replace('  get-sink-volume*) ', '  get-sink-volume*) echo x >> @D@/asked; [ $(wc -l < @D@/asked) -le ${NO_VOLUME:-0} ] && exit 1\n    ')
        self.assertNotEqual(stub, x14.STUB)
        with mock.patch.object(x14, 'STUB', stub):
            for sh in self.SHELLS:
                for misses, ok in ((0, True), (1, True), (2, True), (3, False), (99, False)):
                    with self.subTest(sh=sh, misses=misses):
                        rc, marks, _, d = self.run_round(sh, 'tone', {'NO_VOLUME': str(misses)})
                        calls = (d / 'calls').read_text()
                        self.assertEqual(rc, 0 if ok else 1, marks)
                        self.assertEqual(marks.count('savevol-failed'), min(misses, 3))
                        self.assertEqual('paplay' in calls, ok)
                        self.assertEqual(len(re.findall(r'^pactl set-sink-volume .*', calls, re.M)), 3 if ok else 0)     # 80 %, 100 %, back
                        self.assertEqual('refused: the volume to put back is not known' in marks, not ok)
                        if ok:
                            self.assertRegex(calls, r'pactl set-sink-volume \S+ 52429 52429\n(?![\s\S]*set-sink-volume)')


class Judge(x14.Judge):
    test_quiet = test_prox = test_vib = test_the_reused_analysers_on_earlier_rounds = None

    SINK = 'alsa_output.platform-sound.HiFi__Headphones__sink'
    AUDIO = x14.Judge.AUDIO.replace('default=s ', f'default={SINK} ').replace('volume=1 ', 'volume=52429 52429 ').replace(
        '2.0 volume 80', f'1.5 saved volume {SINK} 52429 52429  mute=0\n2.0 volume 80').replace(
        '17.0 restored', f'16.9 restored volume {SINK} 52429 52429 mute=0\n17.0 restored')

    def setUp(self):
        self.enterContext(mock.patch.object(x14, 'KIT', KIT))

    def altered(self, old, new):
        self.assertIn(old, self.AUDIO)
        with mock.patch.object(self, 'AUDIO', self.AUDIO.replace(old, new)):
            return self.tone(-42.8, -36)

    def test_volume_not_put_back(self):
        saved, back = f'1.5 saved volume {self.SINK} 52429 52429  mute=0\n', f'16.9 restored volume {self.SINK} 52429 52429 mute=0\n'
        failed = f'1.4 savevol-failed {self.SINK}\n'
        for old, new, why in ((back, '', 'volume not put back'), (saved, '', 'volume before the round not known'),
                              (saved, failed, 'volume before the round not known'), (saved, saved + '1.6 savevol-failed other\n', 'volume of other not known'),
                              (back, back.replace('52429 52429', '65536 65536'), 'volume not put back'),
                              (back, back.replace('mute=0', 'mute=1'), 'volume not put back'),
                              (back, f'16.9 restore-failed volume {self.SINK}\n', 'restore-failed'),
                              ('volume=52429 52429 ', 'volume=65536 65536 ', 'volume after the round'), ('volume=52429 52429 ', 'volume=', 'volume after the round'),
                              ('52429 mute=0\n18.0', '52429 mute=1\n18.0', 'volume after the round')):
            with self.subTest(old=old, new=new):
                self.assertRegex(self.altered(old, new), f'VERDICT: NOT PASSED: .*{why}')
        self.assertIn('VERDICT: PASS', self.altered(saved, failed + saved))        # the second try worked

    def test_real_recordings_of_riverX14(self):
        folders = [x.parent for x in (ROOT / 'build/riverX14').glob('accept-*/tone/linein.wav')]
        if not folders:
            self.skipTest('no recordings')
        for f in folders:
            self.assertIn('VERDICT: PASS', x14.judge('tone', f))
            d = Path(self.enterContext(tempfile.TemporaryDirectory()))
            shutil.copy(f / 'linein.wav', d)
            (d / 'marks.txt').write_text(''.join(x for x in (f / 'marks.txt').read_text().splitlines(True) if ' restored volume ' not in x))
            self.assertIn('VERDICT: NOT PASSED: volume not put back', x14.judge('tone', d))


# --- acceptance.sh, with ssh, fastboot and the line-in replaced -----------------------------------
# riverX14's stand-in, and a link that is gone for the next N calls: file "deaf", or "deaf-after-sleep" to start with the sleep
SSH = x14.SSH.replace('x14', 'x15').replace('case $cmd in\n', """if [[ -s $F/deaf ]]; then n=$(cat $F/deaf); if (( n > 0 )); then echo $((n - 1)) > $F/deaf; exit 255; fi; fi
[[ $cmd == *'phone.py sleep'* && -e $F/deaf-after-sleep ]] && mv $F/deaf-after-sleep $F/deaf
case $cmd in
""", 1)
LIB = (KIT / 'lib.sh').read_text() if (KIT / 'lib.sh').exists() else ''


@unittest.skipUnless(LIB and '@' not in re.search(r'^image_sum=.*$', LIB, re.M)[0], 'the kit is not finished')
class Desk(unittest.TestCase):
    def setUp(self):
        self.t = t = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.f = f = t / 'phone'
        kit = t / 'build/riverX15'
        for p in (f, t / 'bin', kit, t / 'devices/river/fixes/awake', t / 'build/river-charger', t / 'scripts', t / 'build/handson/pc'):
            p.mkdir(parents=True)
        self.home = re.search(r'^home=(.*)$', LIB, re.M)[1]
        stand_in = {
            'ssh': SSH, 'fastboot': x14.FASTBOOT,
            'sleep': '#!/bin/bash\n[[ $1 == 0* || $1 == 1 || $1 == 2 ]] && exec /bin/sleep 0.05\nexit 0\n',
            'date': '#!/bin/bash\necho "run-$(/bin/date +%s%N)"\n', 'pgrep': f'#!/bin/bash\ncat {f}/other 2>/dev/null\n',
            'systemctl': '#!/bin/bash\nexit 3\n', 'systemd-inhibit': '#!/bin/bash\nwhile [[ $1 == --* ]]; do shift; done\nexec "$@"\n',
            **{n: f'#!/bin/bash\necho {n} >> {f}/sound\nexit 1\n' for n in ('paplay', 'spd-say', 'parecord', 'pactl', 'aplay')}}
        for name, text in stand_in.items():
            (t / 'bin' / name).write_text(text.replace('@F@', str(f)).replace('@HOME@', self.home).replace('@RELEASE@', RELEASE))
            (t / 'bin' / name).chmod(0o755)
        for n in ('lib.sh', 'acceptance.sh', 'phone.py', 'SHA256SUMS'):
            shutil.copy(KIT / n, kit / n)
        (kit / 'judge.py').write_text(f'import os\np = "{f}/verdict-tone"\nprint("VERDICT: " + (open(p).read() if os.path.exists(p) else "PASS"))\n')
        (kit / 'out').symlink_to(KIT / 'out')
        (kit / 'phone').symlink_to(KIT / 'phone')
        sums = (kit / 'SHA256SUMS').read_text().splitlines(True)
        made_up = ('judge.py', 'linein-during.sh', 'pc-linein-record.sh', 'river-battery-check.sh')
        (kit / 'SHA256SUMS').write_text(''.join(x for x in sums if not x.strip().endswith(made_up)))
        (t / 'devices/river/approvals').mkdir()
        self.record = t / 'devices/river/approvals/riverX15.md'
        self.record.write_text(f'Approval: approved, test\n| `SHA256SUMS`, test | | `{sha(kit / "SHA256SUMS")}` |\n')
        for p in ('artifacts', 'backups', 'build/riverX12', 'build/handson/phone', 'build/handson/pc/audiolib.py'):
            (t / p).symlink_to(ROOT / p)
        shutil.copy(ROOT / 'build/river-charger/bite-sudo.py', t / 'build/river-charger')
        shutil.copy(ROOT / 'devices/river/fixes/awake/river-usb-awake.sh', t / 'devices/river/fixes/awake')
        (t / 'devices/river/private.md').write_text('- sudo PIN: `0000`\n')
        (t / 'scripts/river-battery-check.sh').write_text(f'#!/bin/bash\n[[ ! -e {f}/battery-low ]]\n')
        (t / 'scripts/pc-linein-record.sh').write_text('#!/bin/bash\necho line-in ok\n')
        (t / 'build/handson/pc/linein-during.sh').write_text(
            '#!/bin/bash\nmkdir -p $1; echo x > $1/linein.wav; echo x > $1/times.txt\nuntil [[ -e $1/stop ]]; do /bin/sleep 0.05; done\n')
        for p in ('scripts/river-battery-check.sh', 'scripts/pc-linein-record.sh', 'build/handson/pc/linein-during.sh'):
            (t / p).chmod(0o755)
        (f / 'kernel').write_text(self.home + '\n')
        (f / 'fastboot').write_text('none\n')

    def go(self, *args):
        p = subprocess.run([str(self.t / 'build/riverX15/acceptance.sh'), *args], capture_output=True, text=True, timeout=90, check=False,
                           stdin=subprocess.DEVNULL, env={**os.environ, 'PATH': f'{self.t}/bin:{os.environ["PATH"]}'})
        self.assertFalse((self.f / 'sound').exists(), 'a sound tool was called')
        return p.returncode, p.stdout + p.stderr

    def state(self):
        return (self.f / 'kernel').read_text().strip()

    def calls(self):
        return (self.f / 'calls').read_text() if (self.f / 'calls').exists() else ''

    def test_passes_and_comes_back(self):
        (self.f / 'awake').touch()
        (self.f / 'sticks').touch()     # the way back stops in Motorola's fastboot, as seen before
        rc, out = self.go()
        self.assertEqual(rc, 0, out)
        self.assertIn('RESULT: PASS', out)
        self.assertEqual(re.findall(r'^PASS (\S+) ', out, re.M), ['preflight', 'start', 'boot', 'sensors', 'jack', 'caps', 'sleep-60',
                                                                 'jack-after-sleep', 'sensors-after-sleep', 'tone', 'charger', 'return'])
        self.assertIn('one fastboot reboot', out)
        self.assertIn('stay-awake helper runs again', out)
        self.assertEqual(self.state(), self.home)
        self.assertNotRegex(self.calls(), r'river_arm|river_confirm')

    def test_stay(self):
        rc, out = self.go('--stay')
        self.assertEqual(rc, 0, out)
        self.assertIn('riverX15 left running', out)
        self.assertEqual(self.state(), RELEASE)

    def test_failures(self):
        for name, content, rc_want, text in (('fail-jack', '1', 1, 'FAIL jack '), ('fail-caps', '3', 3, 'STOP: the phone helper'),
                                             ('fail-charger', '1', 1, 'FAIL charger '), ('fail-charger', '3', 3, 'STOP: the phone helper'),
                                             ('fail-boot', '1', 3, 'FAIL boot'), ('dmesg', '[9.0] tmd3702 7-0049: no vled supply\n', 3, 'no vled'),
                                             ('dmesg', '[9.0] WARNING: drivers/power/supply/power_supply_core.c:1 at x\n', 3, 'power_supply_core'),
                                             ('verdict-tone', 'NOT PASSED: x', 1, 'FAIL tone')):
            with self.subTest(f'{name} {content}'):
                (self.f / name).write_text(content)
                rc, out = self.go('--stay')
                self.assertEqual(rc, rc_want, out)
                self.assertIn(text, out)
                self.assertIn('RESULT: FAIL', out)
                self.assertEqual(self.state(), self.home)       # also with --stay: a failed run comes back
                (self.f / name).unlink()

    def test_comes_back_when_the_link_returns_late(self):
        """The sleep stage gives up after 41 calls. The link is still gone for the first questions of the way home."""
        for calls in (41, 42, 45):
            with self.subTest(calls):
                (self.f / 'kernel').write_text(self.home + '\n')
                (self.f / 'calls').unlink(missing_ok=True)
                (self.f / 'deaf-after-sleep').write_text(f'{calls}\n')
                rc, out = self.go()
                self.assertEqual(rc, 3, out)
                self.assertIn('the phone did not come back after a 60 s sleep', out)
                self.assertIn('riverX12 is back', out)
                self.assertIn('RESULT: FAIL', out)
                self.assertEqual(self.state(), self.home)
                self.assertEqual(len(re.findall(r'^reboot$', self.calls(), re.M)), 1)
                (self.f / 'deaf').unlink()

    def home_run(self, answers, product=''):
        """go_home with virtual time. answers: bash that prints uname -r at second $SECONDS, $n restarts were sent."""
        p = subprocess.run(['bash', '-c', f"""set -euo pipefail
            cd {self.t}; . build/riverX15/lib.sh; SECONDS=0; echo 0 > n
            sleep() {{ SECONDS=$((SECONDS + ${{1%.*}})); }}
            phone() {{ local n; n=$(cat n); {answers}; }}
            root() {{ [[ $1 == reboot ]] || return 1; echo $(($(cat n) + 1)) > n; echo "sent at $SECONDS" >> sent; }}
            fastboot() {{ [[ $1 != devices || -z '{product}' ]] || echo x; }}
            product() {{ echo '{product}'; }}
            timeout() {{ shift; "$@"; }}
            rc=0; go_home || rc=$?; echo "rc $rc after $SECONDS s, $(cat n) restarts" """],
                           capture_output=True, text=True, timeout=60, check=False)
        return p.stdout + p.stderr

    def test_the_way_home(self):
        old, new = f'echo {RELEASE}', f'echo {self.home}'
        # already there: nothing is sent
        self.assertRegex(self.home_run(new), r'riverX12 is back\nrc 0 after \d s, 0 restarts')
        # answers at once, after 100 s, or takes only the second restart
        for answers, restarts in ((f'(( n == 0 )) && {old} || {new}', 1), (f'if (( SECONDS < 100 )); then return 255; elif (( n == 0 )); then {old}; else {new}; fi', 1),
                                  (f'(( n < 2 )) && {old} || {new}', 2)):
            with self.subTest(answers):
                self.assertRegex(self.home_run(answers), rf'riverX12 is back\nrc 0 after \d+ s, {restarts} restarts')
        # never leaves: three restarts, then it says so; another kernel or no answer: none
        self.assertRegex(self.home_run(old), r'still runs riverX15[^\n]*\nriverX12 is not back[^\n]*\nrc 1 after \d+ s, 3 restarts')
        for answers in ('return 255', 'echo 7.1.3-riverX14-g372bf99ac0a7'):
            with self.subTest(answers):
                self.assertRegex(self.home_run(answers), r'If the phone is not reachable: hold Power[^\n]*\nrc 1 after 1\d\d s, 0 restarts')

    def test_refuses_before_any_restart(self):
        for name, content, why in (('busy', 'qcom_smbx\n', 'busy on the phone: qcom_smbx'), ('battery-low', '', 'battery check refused'),
                                   ('busy', 'x14-hands.service\n', 'busy on the phone: x14-hands'),
                                   ('other', '77 bash build/river-charge-own/own.sh charge\n', 'another phone run is active'),
                                   ('other', '77 bash build/riverX14/hands.sh sitting\n', 'another phone run is active')):
            with self.subTest(content):
                (self.f / name).write_text(content)
                rc, out = self.go()
                self.assertEqual(rc, 3, out)
                self.assertIn(why, out)
                self.assertNotIn('reboot', self.calls())
                (self.f / name).unlink()

    def test_without_approval_nothing_is_contacted(self):
        text = self.record.read_text()
        self.record.write_text(text.replace('Approval: approved, test', 'Approval: pending'))
        rc, out = self.go()
        self.assertEqual(rc, 3, out)
        self.assertIn('is not approved', out)
        self.assertEqual(self.go('--check')[0], 0)
        self.record.rename(self.t / 'build/riverX15/record-draft.md')       # the draft in its place, as today
        self.assertIn('record-draft.md is not approved', self.go()[1])
        self.assertEqual(self.go('--check')[0], 0)
        self.assertEqual(self.calls(), '')

    def test_wrong_slot_boots_nothing(self):
        (self.f / 'slot').write_text('b')
        rc, out = self.go()
        self.assertEqual(rc, 3, out)
        self.assertIn('slot is not a', out)
        self.assertNotIn('fastboot boot', self.calls())
        self.assertEqual(self.state(), self.home)

    def test_a_changed_file_stops_the_kit(self):
        with (self.t / 'build/riverX15/phone.py').open('a') as f:
            f.write('#\n')
        rc, out = self.go('--check')
        self.assertEqual(rc, 1, out)
        self.assertIn('not the recorded one', out)
        self.assertEqual(self.calls(), '')

    def test_the_real_sums_and_record(self):
        lines = [x.split() for x in (KIT / 'SHA256SUMS').read_text().splitlines()]
        for want, name in lines:
            self.assertEqual(sha(ROOT / name), want, name)
        names = {n for _, n in lines}       # every script that the PC scripts name is in the list
        text = ''.join((KIT / n).read_text() for n in ('lib.sh', 'acceptance.sh'))
        for n in re.findall(r'(?<![\w/$])(?:build|scripts|tests|devices)/[\w./-]+\.(?:py|sh)', text):
            self.assertIn(n, names)


if __name__ == '__main__':
    unittest.main()
