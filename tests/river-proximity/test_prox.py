#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Host tests for the riverX08 proximity scripts, against a simulated phone. No hardware.

Usage: python3 tests/river-proximity/test_prox.py
"""
import contextlib
import io
import json
import random
import re
import signal
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import analyse_prox as analyse      # noqa: E402
import river_prox_phone as phone    # noqa: E402

MA = [2, 4, 6, 8, 10, 12, 14]


class FakePhone:
    """Stands in for everything the phone script reads or runs."""

    def __init__(self, rail='l10', l10_at_boot=False, target=True, seed=1):
        self.rail, self.boot, self.target = rail, l10_at_boot, target
        self.random = random.Random(seed)
        self.params, self.loaded = {}, True
        self.l10 = l10_at_boot
        self.proxy, self.masked = True, False
        self.log = ['[    1.0] boot']
        self.calls, self.temp, self.voltage = [], 270, 4000000
        self.fail_at = None             # (variant load number, action)
        self.loads = 0
        self.pmic_readable = True
        self.saturated = False

    # --- replacements -------------------------------------------------------------------
    def run(self, *cmd, timeout=60):
        self.calls.append(cmd)
        if cmd[0] == 'dmesg':
            return 0, '\n'.join(self.log)
        if cmd[0] == 'rmmod':
            if self.params.get('vled_mode') == 1:
                self.l10 = False
            self.loaded = False
            return 0, ''
        if cmd[0] == 'modprobe':
            self.loads += 1
            if self.fail_at and self.fail_at[0] == self.loads:
                if self.fail_at[1] == 'modprobe':
                    return 1, 'No such device'
                if self.fail_at[1] == 'warning':
                    self.log.append('[ 99.0] WARNING: CPU: 0 at kernel/somewhere.c:1')
                if self.fail_at[1] == 'hot':
                    self.temp = 430
                if self.fail_at[1] == 'signal':
                    raise phone.Stop('interrupted')
            self.params = {k: int(v) for k, v in (x.split('=') for x in cmd[2:])}
            self.loaded = True
            if self.params.get('vled_mode') == 1:
                self.l10 = True
            self.log.append(f'[ {self.loads + 10}.0] tmd3702 2-0049: ID 0x10')
            return 0, ''
        if cmd[0] == 'systemctl':
            if cmd[1] == 'is-active':
                return 3, ''
            if cmd[1] == 'start':
                self.proxy = not self.masked
                return 0 if self.proxy else 1, ''
            if cmd[1] == 'stop':
                self.proxy = False
            if cmd[1] in ('mask', 'unmask'):
                self.masked = cmd[1] == 'mask'
            return 0, ''
        raise AssertionError(cmd)

    def number(self, path):
        for end, value in (('voltage_now', self.voltage), ('current_now', -200000), ('temp', self.temp),
                           ('in_illuminance_raw', 3)):
            if path.endswith(end):
                return value
        raise AssertionError(path)

    def pmic_reg(self, addr):
        if not self.pmic_readable:      # as drivers/spmi/spmi-pmic-arb.c: every refusal is logged
            self.log.append(f'[ 50.{len(self.log)}] spmi 0-00: pmic_arb_wait_for_done: 0x1 {addr:#x}: transaction denied (0x5)')
            return None
        base, offset = addr & 0xff00, addr & 0xff
        on = {0x4900: self.l10, 0x4500: True, 0x5500: False}[base]
        return {0x04: 0x21, 0x05: 0x2a, 0x08: 0x80 * on, 0x40: 3, 0x41: 0x64, 0x45: 0, 0x46: 0x80 * on}[offset]

    def detail(self, _dev):
        assert self.loaded
        p = {'vled_mode': 0, 'drive': 5, 'pgain': 0, 'offset_cal': 0, 'prate': 31, 'continuous': 0, **self.params}
        powered = {'l10': self.l10 or p['vled_mode'] == 2, 'always': True, 'none': False}[self.rail]
        light = 40 * MA[p['drive']] if powered and self.target else 0
        base = 15 if p['offset_cal'] else 102
        if self.saturated:
            light = min(light, 60)
        value = round(base + light * 2 ** p['pgain'] + self.random.gauss(0, 2))
        return {'seq': 1, 'prox': value, 'status': 0, 'enable': 5, 'prate': p['prate'], 'cfg0': 0x40,
                'pcfg0': 0xaf, 'pcfg1': p['pgain'] << 6 | p['drive'], 'cfg1': 0x25, 'cfg3': 4, 'cfg4': 0x3d,
                'cfg6': 0x3f, 'poffl': 87 if p['offset_cal'] else 0, 'poffh': 0, 'calibcfg': 0x50,
                'calibstat': 0, 'intenab': 0, 'test3': 0xc4, 'vled_mode': p['vled_mode'],
                'vled_uv': 0, 'continuous': p['continuous'], 'cal': p['offset_cal'], 'cal_ret': 0}

    def go(self, pose='face-down'):
        """(exit code, records) of a whole run."""
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()), \
             mock.patch.multiple(phone, run=self.run, number=self.number, pmic_reg=self.pmic_reg, detail=self.detail,
                                 device=lambda: 'dev' if self.loaded else None, preflight=lambda: None,
                                 remoteprocs=lambda: {'adsp': 'running'}, ignore_signals=lambda: None,
                                 unload=lambda: self.run('rmmod', 'tmd3702')), \
             mock.patch.object(phone.time, 'sleep', lambda s: None):
            code = phone.cmd_run(Path(d) / 'run', pose)
            return code, [json.loads(x) for x in (Path(d) / 'run/prox.jsonl').read_text().splitlines()]


class PhoneScript(unittest.TestCase):
    def test_full_run_restores(self):
        p = FakePhone()
        code, records = p.go()
        self.assertEqual(code, 0)
        self.assertEqual(sum(r['kind'] == 'variant' for r in records), 2 * len(phone.VARIANTS))
        self.assertEqual((p.params, p.proxy, p.masked, p.l10), ({}, True, False, False))
        self.assertEqual(records[-1]['kind'], 'restored')
        self.assertEqual(records[-1]['problems'], [])

    def test_stops_and_restores(self):
        for action in ('modprobe', 'warning', 'hot', 'signal'):
            with self.subTest(action):
                p = FakePhone()
                p.fail_at = (6, action)
                code, records = p.go()
                self.assertEqual(code, 3)
                self.assertEqual([r['kind'] for r in records[-2:]], ['stop', 'restored'])
                self.assertEqual((p.params, p.proxy, p.masked, p.l10), ({}, True, False, False))
                self.assertEqual(analyse.judge(records)[0], 1)

    def test_low_battery_changes_nothing(self):
        p = FakePhone()
        p.voltage = 3600000
        code, records = p.go()
        self.assertEqual(code, 3)
        self.assertFalse([r for r in records if r['kind'] == 'variant'])

    def test_variants_stay_inside_the_driver_limits(self):
        source = HERE.parents[1] / 'build/riverX08/linux/drivers/iio/light/tmd3702.c'
        allowed = {'vled_mode': (0, 2), 'vled_uv': (2800000, 3000000), 'continuous': (0, 1), 'drive': (0, 6),
                   'pulses': (1, 64), 'pulse_len': (0, 2), 'pgain': (0, 3), 'prate': (31, 255), 'offset_cal': (0, 2)}
        for name, params in phone.VARIANTS.items():
            for key, value in params.items():
                self.assertTrue(allowed[key][0] <= value <= allowed[key][1], (name, key))
        if source.exists():     # the kernel worktree is not part of the repository
            self.assertEqual(set(re.findall(r'^module_param\((\w+),', source.read_text(), re.M)), set(allowed))

    def test_pmic_register_line(self):
        with tempfile.NamedTemporaryFile() as f:
            f.write(b''.join(b'%04x: %02x\n' % (a, a & 0xff) for a in range(0x200)))
            f.flush()
            with mock.patch.object(phone, 'REGMAP', f.name):
                self.assertEqual(phone.pmic_reg(0x146), 0x46)
                self.assertIsNone(phone.pmic_reg(0x900))
        with mock.patch.object(phone, 'pmic_reg', lambda a: None):
            self.assertEqual(phone.ldo('l10'), {'type': None})

    def test_only_ldo_registers(self):
        seen = []
        with mock.patch.object(phone, 'pmic_reg', lambda a: seen.append(a) or 0x21):
            for name in phone.LDO:
                phone.ldo(name)
        self.assertEqual({a >> 8 for a in seen}, {0x45, 0x49, 0x55})
        self.assertFalse({a & 0xff for a in seen} & set(range(0x10, 0x20)))     # no interrupt registers

    def test_kernel_lines(self):
        before = ['a', 'b']
        with mock.patch.object(phone, 'kernel_log', lambda: ['b', 'c']):
            self.assertEqual(phone.new_lines(before), ['c'])
        with mock.patch.object(phone, 'kernel_log', lambda: ['x', 'y']):
            self.assertEqual(phone.new_lines(before), ['x', 'y'])
        self.assertEqual(phone.kernel_faults(
            ['WARNING: CPU: 1 at drivers/clk/qcom/clk-rcg2.c:136 update_config', 'tmd3702 2-0049: ID 0x10']), [])
        self.assertEqual(len(phone.kernel_faults(['Internal error: Oops: 1', 'spmi: transaction denied (0x5)'])), 2)

    def test_second_signal_is_ignored(self):
        old = [signal.getsignal(s) for s in phone.SIGNALS]
        try:
            phone.ignore_signals()
            signal.raise_signal(signal.SIGTERM)
        finally:
            for s, handler in zip(phone.SIGNALS, old):
                signal.signal(s, handler)


class Verdicts(unittest.TestCase):
    def verdict(self, pose='face-down', readable=True, edit=None, **kwargs):
        p = FakePhone(**kwargs)
        p.pmic_readable = readable
        records = p.go(pose)[1]
        if edit:
            edit(records)
        return analyse.judge(records)

    def test_l10(self):
        code, text, notes = self.verdict()
        self.assertEqual((code, text.split(':')[0], notes), (0, 'L10 FEEDS THE EMITTER', []))

    def test_l10_but_pmic_not_readable(self):
        code, text, _ = self.verdict(readable=False)
        self.assertEqual((code, text.split(':')[0]), (0, 'L10 MATTERS'))

    def test_refused_pmic_does_not_end_the_run(self):
        p = FakePhone()
        p.pmic_readable = False
        code, records = p.go()
        self.assertEqual(code, 0)
        self.assertEqual(sum(r['kind'] == 'variant' for r in records), 2 * len(phone.VARIANTS))
        self.assertEqual(sum('transaction denied' in line for line in p.log), len(phone.LDO))

    def test_saturation_is_not_called_no_response(self):
        p = FakePhone()
        p.saturated = True
        code, text, _ = analyse.judge(p.go()[1])
        self.assertEqual(code, 1)
        self.assertIn('L10 changes the reading', text)

    def test_wrong_settings_give_no_verdict(self):
        def edit(records):
            for r in records:
                if r['kind'] == 'variant' and r['name'] == 'on30-d6':
                    for s in r['samples']:
                        s['pcfg1'] = 5
        code, text, _ = self.verdict(edit=edit)
        self.assertEqual(code, 1)
        self.assertIn('settings read back', text)

    def test_untrusted_reference_rail(self):
        def edit(records):
            for r in records:
                if r['kind'] == 'rails':
                    r['rails']['l6']['enable'] = 0
        self.assertEqual(self.verdict(rail='none', edit=edit)[0], 1)

    def test_emitter_always_powered(self):
        code, text, _ = self.verdict(rail='always')
        self.assertEqual((code, text.split(':')[0]), (0, 'NOT L10'))

    def test_other_rail(self):
        code, text, _ = self.verdict(rail='none')
        self.assertEqual((code, text.split(':')[0]), (0, 'NOT L10 ALONE'))

    def test_other_rail_needs_proof(self):
        self.assertEqual(self.verdict(rail='none', pose='unknown')[0], 1)
        self.assertEqual(self.verdict(rail='none', readable=False)[0], 1)

    def test_nothing_to_reflect(self):
        self.assertEqual(self.verdict(target=False, pose='unknown')[0], 1)

    def test_passes_disagree(self):
        def edit(records):
            for r in records:
                if r['kind'] == 'variant' and r['number'] == 2 and r['name'] == 'on30-d6':
                    for s in r['samples']:
                        s['prox'] = 100
        self.assertEqual(self.verdict(edit=edit)[0], 1)

    def test_wrong_readback_is_noted(self):
        def edit(records):
            for r in records:
                if r['kind'] == 'variant':
                    for s in r['samples']:
                        s['cfg1'] = 0x05
        self.assertTrue(any('cfg1' in n for n in self.verdict(edit=edit)[2]))

    def test_command_line(self):
        records = FakePhone().go()[1]
        with tempfile.NamedTemporaryFile('w', suffix='.jsonl') as f:
            f.write('\n'.join(map(json.dumps, records)))
            f.flush()
            out = io.StringIO()
            with mock.patch.object(sys, 'argv', ['analyse_prox.py', f.name]), contextlib.redirect_stdout(out):
                self.assertEqual(analyse.main(), 0)
        self.assertIn('VERDICT: L10 FEEDS THE EMITTER', out.getvalue())
        with mock.patch.object(sys, 'argv', ['analyse_prox.py', '/nonexistent']), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(analyse.main(), 2)


if __name__ == '__main__':
    unittest.main()
