#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""check-phone.py, unmodified, with the real phone.py and accept-phone.py, on a made-up /sys, /proc, /dev and made-up tools: a right
phone passes, and each single thing that is wrong is found. Start it through run.sh."""
import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
KIT = REPO / 'build/riverX15-daily'
work = Path(sys.argv[1])
assert os.getpid() < 200, 'start it with run.sh'
R12, R15 = '7.1.3-riverX12-g91c551eeacd7', '7.1.3-riverX15-gdfd7223a42f1'
MENU = (KIT / 'files/extlinux.conf').read_text()
LINE = {r: next(x.split('append ')[1] for x in MENU.split('label ' + n + '\n')[1].splitlines() if 'append ' in x)
        for r, n in ((R12, 'riverX12'), (R15, 'riverX15'))}
CAMERAS = next(iter((REPO / 'devices/river/logs').glob('2026-12-17-cameras-sens*'))).read_text()
FRAMES = ''.join(f'781.{i} (25.7 fps) cam0-stream0 seq: {i:06} bytesused: 1228800\n' for i in range(10))
KNOWN = ('WARNING: drivers/clk/qcom/clk-rcg2.c:136 at update_config+0xc8/0xd8, CPU#1\n msm_dsi_host_power_on+0x1\n')
passed = failed = 0
CARD = 72          # offset of the value in the control's structure
WRAP = f'''
import os, runpy, sys, fcntl, struct
real = os.uname()
os.uname = lambda: os.uname_result((real[0], real[1], os.environ["RELEASE"], real[3], "aarch64"))
fcntl.ioctl = lambda fd, op, buf: struct.pack_into("=q", buf, {CARD}, int(os.environ["JACK"]))
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
'''


def check(ok, text, detail=''):
    global passed, failed
    if ok:
        passed += 1
    else:
        failed += 1
        print('FAIL', text, '\n' + str(detail)[-2500:], flush=True)


class Phone:
    def __init__(self, release):
        self.r, self.release = work / 'phone', release
        shutil.rmtree(self.r, ignore_errors=True)
        self.jack = '1'
        x15 = release == R15
        iio, qg = 'sys/bus/iio/devices/iio:device', 'sys/class/power_supply/qcom-qg/'
        for i, name in enumerate(('lsm6dsm_accel', 'lsm6dsm_gyro', 'mmc5603', 'tmd3702', 'adc')):
            self.put(f'{iio}{i}/name', name)
        self.put(iio + '2/in_magn_x_raw', '5278')
        self.put(iio + '3/in_illuminance_raw', '24')
        self.put(iio + '3/in_proximity_raw', '238' if x15 else '104')
        self.put(iio + '4/in_voltage_usb_in_v_div_16_input', '5012000')
        for n, v in (('voltage_now', '4056235'), ('current_now', '-1000'), ('temp', '268'), ('capacity', '72'), ('status', 'Discharging')):
            self.put(qg + n, v)
        self.put('sys/kernel/debug/qcom_qg/follow', 'capacity_v1 72\nocv_uv 4058181\n')
        self.put('sys/kernel/debug/regmap/0-02/registers', ''.join(f'{n:04x}: 00\n' for n in range(0x2000)))
        self.put('sys/module/qcom_qg/parameters/follow_current', 'Y')
        (self.r / 'sys/bus/i2c/devices/0-0048').mkdir(parents=True)
        (self.r / 'sys/bus/i2c/devices/0-0048/driver').symlink_to('../drivers/Himax-hx83112b-TS')
        for i, n in enumerate(('4080000.remoteproc', 'a204000.remoteproc', 'adsp')):
            self.put(f'sys/class/remoteproc/remoteproc{i}/name', n)
            self.put(f'sys/class/remoteproc/remoteproc{i}/state', 'running')
        for d in ('class/net/wlan0/phy80211', 'class/bluetooth/hci0', 'class/leds/white:flash', 'module/arizona_micsupp'):
            (self.r / 'sys' / d).mkdir(parents=True)
        self.put('sys/class/video4linux/video6/name', 'qcom-venus-decoder venus-dec')
        for n, where in ((1, 'rpm-requests'), (2, 'spmi')):
            d = f'sys/devices/platform/{where}/regulator.{n}'
            for k, v in (('name', 'l10'), ('state', 'enabled'), ('microvolts', '3000000'), ('num_users', '1')):
                self.put(f'{d}/{k}', v)
            (self.r / 'sys/class/regulator').mkdir(exist_ok=True)
            (self.r / f'sys/class/regulator/regulator.{n}').symlink_to(f'../../devices/platform/{where}/regulator.{n}')
        self.put('proc/cmdline', LINE[release])
        self.put('proc/mounts', '/dev/x / ext4 rw 0 0\n')
        self.put('proc/modules', 'aw8695 1\ntmd3702 1\n')
        self.put('proc/sys/kernel/panic_on_oops', '1')
        self.put('proc/bus/input/devices', 'N: Name="Himax touch"\n')
        self.put('proc/asound/cards', ' 0 [rivercs47l35 ]\n')
        self.put('proc/interrupts', ' 1: 0 hx83112a\n' + (' 2: 0 JACKDET rise\n 3: 0 JACKDET fall\n' if x15 else ''))
        self.log = 'river: speaker caps: digital 817, analog 8, AIF1TX inputs 32\n' + KNOWN
        if x15:
            self.put('proc/device-tree/soc@0/spmi/pmic@2/charger@1000/compatible', 'qcom,pmi632-charger\0')
            self.put('sys/module/aw8695/parameters/aw8691_drive', '2')
            self.put('sys/bus/i2c/drivers/aw8695/2-005a/drive_status', 'drive=2 playing=0 kicking=0 boosted=0 fault=0')
            self.put('sys/class/input/input3/name', 'river Headphone Jack')
            base = f'modules/{release}/'
            self.put(base + 'kernel/drivers/power/supply/qcom_smbx.ko', 'module')
            self.put(base + 'modules.alias', 'alias of:N*T*Cqcom,pmi632-charger qcom_smbx\n')
            self.put('box/modules.sums', ''.join(f'{hashlib.sha256((self.r / base / n).read_bytes()).hexdigest()}  ./{n}\n'
                                                 for n in ('kernel/drivers/power/supply/qcom_smbx.ko', 'modules.alias')))
        (self.r / 'dev').mkdir()
        self.put('dev/controlC0', '')
        for name, source in (('check-phone.py', KIT / 'check-phone.py'), ('x15.py', REPO / 'build/riverX15/phone.py'), ('x12.py', REPO / 'build/riverX12/accept-phone.py')):
            (self.r / 'box').mkdir(exist_ok=True)
            shutil.copy(source, self.r / 'box' / name)
        self.tools = {
            'systemctl': 'case "$*" in *is-system-running*) echo running ;; esac',
            'dmesg': 'cat "$P/log"', 'journalctl': 'cat "$P/log"',
            'upower': 'printf "Device: /x/battery_qcom_qg\\n  percentage:  72%%\\n  warning-level: none\\n"',
            'udevadm': 'echo "P: /devices/x"; echo "E: PROXIMITY_NEAR_LEVEL=%d"' % (500 if x15 else 150),
            'busctl': 'echo "b true"', 'bluetoothctl': 'printf "Controller X\\n\\tPowered: yes\\n"',
            'runuser': 'case "$*" in *"cam -l"*) cat "$P/cameras" ;; *) cat "$P/frames" ;; esac',
            'v4l2-ctl': 'echo "[0]: \'H264\' (x)"', 'sleep': ':',
            'insmod': 'echo LOADED > "$P/loaded"', 'modprobe': 'echo LOADED > "$P/loaded"'}
        self.put('cameras', CAMERAS)
        self.put('frames', FRAMES)

    def put(self, path, text):
        p = self.r / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    def run(self, *args):
        self.put('log', self.log)
        self.put('wrap.py', WRAP)
        for n, body in self.tools.items():
            self.put(f'bin/{n}', f'#!/bin/sh\n{body}\n')
            (self.r / f'bin/{n}').chmod(0o755)
        (self.r / 'modules').mkdir(exist_ok=True)
        script = ('mount --bind "$P/modules" /usr/lib/modules && mount --bind "$P/dev" /dev/snd && mount --bind "$P/sys" /sys && '
                  'mount --bind "$P/proc" /proc && exec python3 -I -B "$P/wrap.py" "$P/box/check-phone.py" "$@"')
        # python -I ignores the environment for itself only: PATH, RELEASE and JACK still reach os.environ
        p = subprocess.run(['unshare', '--mount', 'bash', '-c', script, '_', *(str(self.r / 'box/modules.sums') if a == 'SUMS' else a for a in args)],
                           env={'P': str(self.r), 'PATH': f'{self.r}/bin:/usr/bin:/bin:/usr/sbin', 'RELEASE': self.release, 'JACK': self.jack},
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=400)
        check(not (self.r / 'loaded').exists(), 'nothing loads a module')
        return p.returncode, p.stdout


AFTER = ('after', R15, 'SUMS', '2')
p = Phone(R15)
rc, out = p.run(*AFTER)
print(out, flush=True)
check(rc == 0 and 'FAIL' not in out and 'near level 500, expected 500' in out, 'a right riverX15 passes', out)
p.jack = '0'
check(p.run(*AFTER)[0] == 0, 'without a plug too')
p = Phone(R15)
p.put('sys/module/aw8695/parameters/aw8691_drive', '0')
p.put('proc/cmdline', LINE[R15].replace(' aw8695.aw8691_drive=2', ''))
rc, out = p.run('after', R15, 'SUMS', '0')
check(rc == 0, 'from RAM: vibration option 0', out)


def f(path, text):
    return lambda p: p.put(path, text)


def tool(name, body):
    return lambda p: p.tools.update({name: body})


def log(text):
    return lambda p: setattr(p, 'log', p.log + text)


def registers(p, address, value):
    p.put('sys/kernel/debug/regmap/0-02/registers', ''.join(f'{n:04x}: {value if n == address else "00"}\n' for n in range(0x2000)))


drive = 'sys/module/aw8695/parameters/aw8691_drive'
for text, change, want in (
        ('another kernel', lambda p: setattr(p, 'release', R12), 'release'),
        ('a failed service', tool('systemctl', 'case "$*" in *is-system-running*) echo degraded ;; *failed*) echo x.service failed ;; esac'), 'systemd state'),
        ('modules over the folder', f('proc/mounts', 'tmpfs /usr/lib/modules tmpfs rw 0 0\n'), 'installed folder'),
        ('another module file', f(f'modules/{R15}/kernel/drivers/power/supply/qcom_smbx.ko', 'other'), 'module files match'),
        ('the charger module is loaded', f('sys/module/qcom_smbx/x', ''), 'charger module not loaded'),
        ('a charger supply', f('sys/class/power_supply/pmi632-charger/status', 'x'), 'no charger supply'),
        ('charge enable is 01', lambda p: registers(p, 0x1042, '01'), 'STOP'),
        ('a charging state', lambda p: registers(p, 0x1006, '03'), 'STOP'),
        ('current into the battery', f('sys/class/power_supply/qcom-qg/current_now', '290000'), 'STOP'),
        ('the block list is missing', lambda p: p.put('proc/cmdline', LINE[R15].replace(',qcom_smbx', '')), 'blocked'),
        ('the driver would be armed', lambda p: p.put('proc/cmdline', LINE[R15] + ' qcom_smbx.river_arm=1'), 'river_arm'),
        ('an oops would not restart', f('proc/sys/kernel/panic_on_oops', '0'), 'oops'),
        ('no charger node', lambda p: shutil.rmtree(p.r / 'proc/device-tree'), 'charger node'),
        ('a second charger node', f('proc/device-tree/soc@0/x/charger@9/compatible', 'qcom,pmi8950-charger\0'), 'charger node'),
        ('the old near level', tool('udevadm', 'echo "E: PROXIMITY_NEAR_LEVEL=150"'), 'near level'),
        ('no near level', tool('udevadm', 'exit 1'), 'near level missing'),
        ('the vibration option is off', f(drive, '0'), 'vibration option 0'),
        ('the option was set by hand', lambda p: p.put('proc/cmdline', LINE[R15].replace(' aw8695.aw8691_drive=2', '')), 'from the boot menu'),
        ('a fault of the vibration chip', f('sys/bus/i2c/drivers/aw8695/2-005a/drive_status', 'fault=1'), 'vibration chip'),
        ('the proximity supply is off', f('sys/devices/platform/rpm-requests/regulator.1/state', 'disabled'), 'L10'),
        ('no touch', f('proc/bus/input/devices', ''), 'touch'),
        ('no sound card', f('proc/asound/cards', ''), 'sound card'),
        ('other speaker caps', lambda p: setattr(p, 'log', p.log.replace('817', '900')), 'speaker caps'),
        ('no jack device', lambda p: shutil.rmtree(p.r / 'sys/class/input'), 'jack input'),
        ('no jack interrupts', f('proc/interrupts', ' 1: 0 hx83112a\n'), '0 jack interrupts'),
        ('a dead remote processor', f('sys/class/remoteproc/remoteproc1/state', 'crashed'), 'remote processor'),
        ('a missing remote processor', lambda p: shutil.rmtree(p.r / 'sys/class/remoteproc/remoteproc2'), '2 of 3'),
        ('no sensor', lambda p: shutil.rmtree(p.r / 'sys/bus/iio/devices/iio:device0'), 'motion'),
        ('an oops in the log', log('Internal error: Oops: 1\n'), 'serious'),
        ('a new kernel warning', log('WARNING: drivers/x.c:1 at y+0x1\n'), 'serious'),
        ('the gauge option is off', f('sys/module/qcom_qg/parameters/follow_current', 'N'), 'gauge follows')):
    p = Phone(R15)
    change(p)
    rc, out = p.run(*AFTER)
    bad = [x for x in out.splitlines() if x.startswith(('FAIL', 'STOP'))]
    check(rc in (1, 3) and any(want in x or x.startswith(want) for x in bad), f'{text}: exit {rc}', out)

p = Phone(R15)          # days later the early lines have left the ring buffer: the journal has them
p.tools['dmesg'] = 'echo later'
rc, out = p.run(*AFTER)
check(rc == 0, 'a kernel log that has moved on', out)

p = Phone(R12)
rc, out = p.run('home', R12)
check(rc == 0 and 'near level 150' in out, 'riverX12 as it is', out)
for text, change in (('charging', lambda p: registers(p, 0x1042, '01')), ('near level 500', tool('udevadm', 'echo "E: PROXIMITY_NEAR_LEVEL=500"')),
                     ('a module is loaded', f('sys/module/qcom_smbx/x', '')), ('registers not readable', lambda p: (p.r / 'sys/kernel/debug/regmap/0-02/registers').write_text(''))):
    p = Phone(R12)
    change(p)
    rc, out = p.run('home', R12)
    check(rc in (1, 3), f'riverX12, {text}', out)


def parts(out):
    return {x.split()[1]: x.split()[2] for x in out.splitlines() if x.startswith('PART')}


p = Phone(R12)
rc, out = p.run('rest')
got = parts(out)
check(rc == 0 and len(got) == 10 and set(got.values()) == {'yes'} and 'MODULE aw8695' in out, 'every part is seen', out)
p.tools['runuser'] = 'case "$*" in *"cam -l"*) n=$(cat "$P/n" 2>/dev/null || echo 0); echo $((n+1)) > "$P/n"; [ $n -lt 2 ] || cat "$P/cameras" ;; *) cat "$P/frames" ;; esac'
got = parts(p.run('rest')[1])
check(got['camera-main'] == got['camera-depth'] == 'yes', 'the camera list comes at the third try', got)
p.tools.update(runuser='case "$*" in *"cam -l"*) cat "$P/cameras" ;; *) head -c 200 "$P/frames"; exit 124 ;; esac', busctl='echo "b false"', bluetoothctl=':')
shutil.rmtree(p.r / 'sys/class/leds')
got = parts(p.run('rest')[1])
check([got[n] for n in ('camera-main', 'flash-led', 'bluetooth-service', 'proximity-service')] == ['no'] * 4, 'missing parts are named', got)
print(f'checks on the phone: {passed} checks passed, {failed} failed')
sys.exit(1 if failed else 0)
