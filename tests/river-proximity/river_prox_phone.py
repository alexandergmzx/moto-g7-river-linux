#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Phone side of the riverX08 proximity test. Runs on the phone as root, only under
devices/river/approvals/riverX08.md.

  river_prox_phone.py run OUT [--pose face-down|unknown]   every variant, two passes, about 10 min
  river_prox_phone.py load VARIANT                         load one variant and leave it loaded

Nobody has to be there: no sound, no buzz, no light that can be seen. For each variant the light
sensor module is reloaded with other parameters and 40 proximity readings are taken, each with
the chip's registers. The state of the L10 supply is read from the PMIC before and after.
Changes: the tmd3702 module is reloaded, iio-sensor-proxy is stopped meanwhile. Both are put
back at every exit. Nothing is written to disk outside OUT and nothing survives a reboot.
Read for the PMIC: single registers of three LDO blocks. No GPIO, pin or I2C scan reads.

Exit 0 = all variants measured, 1 = not started or bad usage, 3 = stopped by a limit.
"""
import argparse
import glob
import json
import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

RELEASE = re.compile(r'7\.1\.3-riverX08-g[0-9a-f]{12}$')
QG = '/sys/class/power_supply/qcom-qg'
REGMAP = '/sys/kernel/debug/regmap/0-01/registers'      # PM8953, second slave: the LDOs
READS = 40

# PM8953 LDO blocks (drivers/regulator/qcom_spmi-regulator.c). L6 is always on and L22 is off
# while no camera runs: they show what "on" and "off" look like.
LDO = {'l10': 0x4900, 'l6': 0x4500, 'l22': 0x5500}
LDO_REGS = {'type': 0x04, 'subtype': 0x05, 'status': 0x08, 'range': 0x40, 'vset': 0x41,
            'mode': 0x45, 'enable': 0x46}
LDO_TYPES = (0x04, 0x21)

# drive: 0 = 2 mA, 5 = 12 mA (as river29 and stock), 6 = 14 mA. The "off" variants never ask
# for the supply. Names are used by the analyser.
VARIANTS = {
    'off-d5': {},
    'off-d0': {'drive': 0},
    'off-d6': {'drive': 6},
    'off-ecal': {'offset_cal': 1},
    'on28-d5': {'vled_mode': 1, 'vled_uv': 2800000},
    'on30-d5': {'vled_mode': 1},
    'on30-d0': {'vled_mode': 1, 'drive': 0},
    'on30-d6': {'vled_mode': 1, 'drive': 6},
    'on30-long': {'vled_mode': 1, 'prate': 255},
    'on30-gain4': {'vled_mode': 1, 'pgain': 2},
    'on30-ecal': {'vled_mode': 1, 'offset_cal': 1},
    'on30-cont': {'vled_mode': 1, 'continuous': 1},
    'off-cont': {'continuous': 1},
    'perread-d5': {'vled_mode': 2},
    'after-d5': {},
}


class Stop(Exception):
    """A limit of the record was reached."""


def read(path, default=''):
    try:
        return Path(path).read_text(errors='replace').strip()
    except OSError:
        return default


def number(path):
    try:
        return int(read(path))
    except ValueError:
        raise Stop(f'cannot read {path}') from None


def run(*cmd, timeout=60):
    try:
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                           errors='replace', timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        return 124, f'{cmd[0]} did not finish in {timeout} s'
    return p.returncode, p.stdout.strip()


def battery():
    """Same limits as the riverX07 acceptance run."""
    v, i, t = (number(f'{QG}/{n}') for n in ('voltage_now', 'current_now', 'temp'))
    vest = v + abs(i) // 4
    if vest < 3750000:
        raise Stop(f'battery V_est {vest} uV is below 3.75 V')
    if t > 420:
        raise Stop(f'battery at {t / 10} C')
    return {'vest_uv': vest, 'temp': t}


def pmic_reg(addr):
    """One register through regmap debugfs. Each line has 9 bytes: 'aaaa: vv\\n'."""
    try:
        with open(REGMAP, 'rb', buffering=0) as f:
            f.seek(addr * 9)
            line = f.read(9).decode('ascii', 'replace')
    except OSError:
        return None
    m = re.fullmatch(r'([0-9a-f]{4}): ([0-9a-f]{2})\n', line)
    return int(m[2], 16) if m and int(m[1], 16) == addr else None


def ldo(name):
    base = LDO[name]
    out = {'type': pmic_reg(base + LDO_REGS['type'])}
    if out['type'] not in LDO_TYPES:        # not an LDO, or not readable: read nothing more
        return out
    for key, offset in LDO_REGS.items():
        out[key] = pmic_reg(base + offset)
    return out


def rails(first=None):
    """State of the three LDOs. A block that was refused in the first reading is not asked again:
    each refusal leaves a kernel error line, which would end the run at the first variant."""
    out = {name: ldo(name) if first is None or first[name]['type'] in LDO_TYPES else {'type': None}
           for name in LDO}
    for line in read('/sys/kernel/debug/regulator/regulator_summary').splitlines():
        if re.match(r'\s*l10\s', line):
            out['summary'] = ' '.join(line.split())
            break
    return out


def remoteprocs():
    return {read(p + '/name'): read(p + '/state')
            for p in sorted(glob.glob('/sys/class/remoteproc/remoteproc*'))}


def kernel_log():
    rc, text = run('dmesg')
    if rc:
        raise Stop('cannot read the kernel log')
    return text.splitlines()


def kernel_faults(lines):
    """Lines that end the run. The display clock warning at panel power-on is known on river29."""
    bad = []
    for line in lines:
        if 'WARNING:' in line and 'clk-rcg2.c' in line:
            continue
        if re.search(r'WARNING:|Oops|BUG:|Kernel panic|transaction (failed|denied)|'
                     r'i2c.*(error|timed? ?out)|(crash detected|fatal error)', line, re.I):
            bad.append(line)
    return bad


def new_lines(before):
    """Kernel lines after the last one of `before`, also if the ring buffer has moved on."""
    now = kernel_log()
    if before and before[-1] in now:
        return now[len(now) - now[::-1].index(before[-1]):]
    return now


def device():
    for d in glob.glob('/sys/bus/iio/devices/iio:device*'):
        if read(d + '/name') == 'tmd3702':
            return d
    return None


def unload():
    if not os.path.isdir('/sys/module/tmd3702'):
        return
    rc, text = run('rmmod', 'tmd3702')
    if rc:
        raise Stop(f'rmmod tmd3702: {text}')


def load(params):
    unload()
    rc, text = run('modprobe', 'tmd3702', *(f'{k}={v}' for k, v in params.items()))
    if rc:
        raise Stop(f'modprobe tmd3702: {text}')
    for _ in range(30):
        if device():
            return device()
        time.sleep(0.1)
    raise Stop('the sensor did not come up')


def detail(dev):
    """One measurement: {'prox': .., 'status': .., registers ..}; OSError if the chip fails."""
    text = Path(dev, 'proximity_detail').read_text()
    return {k: int(v, 0) for k, v in (item.split('=') for item in text.split())}


def measure(name, params, emit, number_of_pass, first):
    before = kernel_log()
    dev = load(params)
    time.sleep(0.3)
    gap = 0.3 if params.get('continuous') else 0.05
    samples, light = [], [number(dev + '/in_illuminance_raw')]
    for _ in range(READS):
        try:
            samples.append(detail(dev))
        except (OSError, ValueError) as exc:
            raise Stop(f'{name}: reading failed: {exc}') from None
        time.sleep(gap)
    supply = rails(first)       # while the variant is still loaded
    light.append(number(dev + '/in_illuminance_raw'))
    lines = new_lines(before)
    emit(kind='variant', name=name, number=number_of_pass, params=params, samples=samples,
         light=light, rails=supply, battery=battery(),
         kernel=[line for line in lines if 'tmd3702' in line])
    faults = kernel_faults(lines)
    if faults:
        raise Stop(f'{name}: kernel: {faults[0]}')


def preflight():
    release = os.uname().release
    if not RELEASE.match(release):
        sys.exit(f'not riverX08: {release}')
    if not glob.glob('/sys/module/tmd3702/parameters/vled_mode'):
        sys.exit('the riverX08 sensor module is not loaded')
    if any(re.search(r'smb(x|2|chg)', m) for m in os.listdir('/sys/module')):
        sys.exit('a charger module is loaded')
    for unit in ('river-unplugged', 'river-battguard', 'river-handson'):
        if run('systemctl', 'is-active', '--quiet', unit)[0] == 0:
            sys.exit(f'{unit} is active: another run owns the phone')


def proxy(on):
    """A runtime mask, so that a D-Bus request does not start the proxy half way."""
    if on:
        run('systemctl', 'unmask', '--runtime', 'iio-sensor-proxy')
        return run('systemctl', 'start', 'iio-sensor-proxy')[0] == 0
    run('systemctl', 'mask', '--runtime', 'iio-sensor-proxy')
    run('systemctl', 'stop', 'iio-sensor-proxy')
    return None


def cmd_run(out, pose):
    preflight()
    out.mkdir(parents=True, exist_ok=False)
    began = time.monotonic()
    with open(out / 'prox.jsonl', 'w', encoding='utf-8') as f:
        def emit(**record):
            record['t'] = round(time.monotonic() - began, 1)
            f.write(json.dumps(record) + '\n')
            f.flush()
            if record['kind'] == 'variant':
                values = sorted(s['prox'] for s in record['samples'])
                print(f"{record['number']} {record['name']:11s} median {values[len(values) // 2]}", flush=True)

        code, processors, first = 0, remoteprocs(), None
        try:
            emit(kind='start', release=os.uname().release, pose=pose, reads=READS,
                 battery=battery(), remoteprocs=processors)
            # Before anything is changed: is L10 really off under Linux?
            first = rails()
            emit(kind='rails', rails=first)
            print('L10 before the test:', first['l10'], flush=True)
            proxy(False)
            for n in (1, 2):
                for name, params in VARIANTS.items():
                    battery()
                    measure(name, params, emit, n, first)
                    if remoteprocs() != processors:
                        raise Stop('a remote processor changed state')
            emit(kind='done')
        except Stop as exc:
            code = 3
            emit(kind='stop', reason=str(exc))
            print('STOP', exc, flush=True)
        finally:
            ignore_signals()        # a second signal must not cut the restore short
            problems = []
            try:
                load({})
            except Stop as exc:
                problems.append(str(exc))
            if not proxy(True):
                problems.append('iio-sensor-proxy did not start')
            emit(kind='restored', problems=problems, rails=rails(first))
            print('restored' if not problems else f'NOT restored: {problems}', flush=True)
            if problems:
                code = 3
    return code


def cmd_load(name):
    preflight()
    battery()
    proxy(False)
    code = 0
    try:
        print(detail(load(VARIANTS[name])))
    except (Stop, OSError, ValueError) as exc:
        print('STOP', exc)
        code = 3
        try:
            load({})
        except Stop as again:
            print('STOP', again)
    if not proxy(True):
        print('iio-sensor-proxy did not start')
        code = 3
    return code


SIGNALS = (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)


def ignore_signals():
    for s in SIGNALS:
        signal.signal(s, signal.SIG_IGN)


def interrupted(_signal, _frame):
    raise Stop('interrupted')


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest='command', required=True)
    r = sub.add_parser('run')
    r.add_argument('out', type=Path)
    r.add_argument('--pose', choices=('face-down', 'unknown'), default='unknown')
    sub.add_parser('load').add_argument('variant', choices=VARIANTS)
    a = p.parse_args()
    for s in SIGNALS:
        signal.signal(s, interrupted)
    return cmd_run(a.out, a.pose) if a.command == 'run' else cmd_load(a.variant)


if __name__ == '__main__':
    sys.exit(main())
