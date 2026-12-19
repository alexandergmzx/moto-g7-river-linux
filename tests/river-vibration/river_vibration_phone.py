#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Phone side of the riverX10 vibration test. Runs on the phone as root, only under
devices/river/approvals/riverX10.md.

  river_vibration_phone.py run OUT      hands-free measurement, about 7 minutes
  river_vibration_phone.py feel ORDER   one pair for the feel check, 3 s; ORDER is 02 or 20

The phone records its own motor with the back and the bottom microphone while it plays short
pulses with rests: 40 ms taps and 250 ms pulses, at today's level, at half of it, with the 8 V
kick, with the 8.75 V kick, and at today's level again. Nothing is played on the speaker.
Before that it records three pulses at today's level as a reference (wav/reference.wav): the
analyser needs them to see that the microphones hear the motor at all.
Changes: the module parameter aw8691_drive (0 at every exit) and the sound card profile with its
volume (put back). Nothing is installed and nothing survives a reboot.
The chip's state is read only through the driver's drive_status file, which leaves out the
registers 0x00 and 0x02. No regmap debugfs, GPIO, pin or I2C scan reads; no module reload.

Exit 0 = all recorded, 1 = not started or bad usage, 3 = stopped by a limit.
"""
import argparse
import fcntl
import glob
import json
import os
import re
import signal
import struct
import subprocess
import sys
import time
from pathlib import Path

RELEASE = re.compile(r'7\.1\.3-riverX10-g[0-9a-f]{12}$')
QG = '/sys/class/power_supply/qcom-qg'
DRIVE = '/sys/module/aw8695/parameters/aw8691_drive'
CARD = 'alsa_card.platform-sound'
FULL, HALF = 0xFFFF, 0x8000
# (name, aw8691_drive, magnitude), weakest first; today's level again at the end of each take
SETTINGS = (('today-1', 0, FULL), ('half', 0, HALF), ('kick-8V', 1, FULL), ('kick-8V75', 2, FULL), ('today-2', 0, FULL))
TAKES = ('Mic3', 'Mic', 'Mic3', 'Mic')      # back, bottom
TAP_MS, LONG_MS = 40, 250
TAPS, LONGS = 8, 3
TAP_RESTS = (1.10, 1.32, 1.18, 1.40)        # uneven, so that the analyser finds the one right alignment
LONG_REST = 1.9
PRE, POST = 3.0, 1.0
REF_MIC, REF_SECONDS, REF_PRE, REF_RESTS = 'Mic', 8, 2.5, (1.35, 1.65, 0)     # three long pulses, uneven rests
NO_SUPPLY = 'supply MICVDD not found, using dummy regulator'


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


def run(*cmd, timeout=30):
    try:
        p = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           text=True, errors='replace', timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        return 124, f'{cmd[0]} did not finish in {timeout} s'
    return p.returncode, p.stdout.strip()


def in_session(*cmd):
    """The command line that runs cmd in the desktop session, where the sound server lives."""
    return ('runuser', '-u', 'user', '--', 'env', 'LC_ALL=C', 'XDG_RUNTIME_DIR=/run/user/10000',
            'DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/10000/bus', *cmd)


def pactl(*args):
    return run(*in_session('pactl', *args))


def boottime():
    return time.clock_gettime(time.CLOCK_BOOTTIME)


def battery():
    """Same limits as the riverX07 acceptance run."""
    v, i, t = (number(f'{QG}/{n}') for n in ('voltage_now', 'current_now', 'temp'))
    vest = v + abs(i) // 4
    if vest < 3750000:
        raise Stop(f'battery V_est {vest} uV is below 3.75 V')
    if t > 420:
        raise Stop(f'battery at {t / 10} C')
    return {'vest_uv': vest, 'temp': t}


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
        if re.search(r'WARNING:|Oops|BUG:|Kernel panic|i2c.*(error|timed? ?out)|(crash detected|fatal error)|'
                     r'aw8695.*(fault|fail|held in reset|time limit)', line, re.I):
            bad.append(line)
    return bad


def new_lines(before):
    """Kernel lines after the last one of `before`, also if the ring buffer has moved on."""
    now = kernel_log()
    if before and before[-1] in now:
        return now[len(now) - now[::-1].index(before[-1]):]
    return now


# --- vibration -------------------------------------------------------------------------------
def set_drive(value):
    try:
        Path(DRIVE).write_text(f'{value}\n')
    except OSError as exc:
        raise Stop(f'aw8691_drive={value}: {exc}') from None
    if read(DRIVE) != str(value):
        raise Stop(f'aw8691_drive reads {read(DRIVE)!r}, not {value}')


def drive_status():
    """The driver's register view as numbers."""
    paths = glob.glob('/sys/bus/i2c/drivers/aw8695/*/drive_status')
    try:
        return {k: int(v, 0) for k, v in (x.split('=') for x in Path(paths[0]).read_text().split())}
    except (IndexError, OSError, ValueError) as exc:
        raise Stop(f'drive_status: {exc!r}') from None


def check_status(s):
    """SYSST bit 2 is over current, bit 1 over temperature."""
    if s['sysst'] & 0x06 or s['fault']:
        raise Stop(f"the vibration chip reports a fault: sysst 0x{s['sysst']:02x}, fault {s['fault']}")
    return s


class Motor:
    """Rumble pulses through the input device. The kernel ends each pulse by itself 20 ms after
    its time, should this script stall; closing the device stops the motor as well."""

    def __init__(self):
        node = None
        for p in glob.glob('/sys/class/input/input*/name'):
            if read(p) == 'aw8691':
                node = next((e for e in os.listdir(os.path.dirname(p)) if e.startswith('event')), None)
        if not node:
            raise Stop('no aw8691 input device')
        self.fd = os.open('/dev/input/' + node, os.O_RDWR)
        self.effects = {}

    def effect(self, ms, magnitude):
        if (ms, magnitude) not in self.effects:
            e = bytearray(48)
            struct.pack_into('<HhHHHHH', e, 0, 0x50, -1, 0, 0, 0, ms + 20, 0)       # FF_RUMBLE
            struct.pack_into('<HH', e, 16, magnitude, 0)
            fcntl.ioctl(self.fd, 0x40304580, e, True)                               # EVIOCSFF
            self.effects[ms, magnitude] = struct.unpack_from('<h', e, 2)[0]
        return self.effects[ms, magnitude]

    def event(self, effect, value):
        os.write(self.fd, struct.pack('<qqHHi', 0, 0, 0x15, effect, value))         # EV_FF

    def pulse(self, ms, magnitude, reads=()):
        """Play one pulse; return its start and the status read at each time of `reads` (ms)."""
        effect, seen = self.effect(ms, magnitude), []
        began = boottime()
        self.event(effect, 1)
        for at in reads:
            time.sleep(max(0, began + at / 1000 - boottime()))
            seen.append({'at_ms': round((boottime() - began) * 1000, 1), **drive_status()})
        time.sleep(max(0, began + ms / 1000 - boottime()))
        self.event(effect, 0)
        return began, seen

    def close(self):
        os.close(self.fd)


# --- sound card ------------------------------------------------------------------------------
class Microphones:
    """Switches the card to a microphone and puts profile, default sink and volume back."""

    def __init__(self):
        self.profile = self.card()[0]
        self.sink = pactl('get-default-sink')[1]
        self.volume = re.findall(r'(\d+) /', pactl('get-sink-volume', self.sink)[1])
        self.mute = 'yes' in pactl('get-sink-mute', self.sink)[1]
        if not self.profile or not self.volume:
            raise Stop('cannot read the sound settings')
        self.record = None

    @staticmethod
    def card():
        """(active profile, all HiFi profiles) of the phone's own sound card."""
        text = pactl('list', 'cards')[1]
        part = next((p for p in re.split(r'^Card #', text, flags=re.M) if f'Name: {CARD}\n' in p), '')
        active = re.search(r'^\s*Active Profile: (.*)$', part, re.M)
        return active and active[1], re.findall(r'^\s*(HiFi \([^)]*\)): ', part, re.M)

    def select(self, mic):
        for p in self.card()[1]:
            if set(p[6:-1].split(', ')) == {'Headphones', mic}:
                break
        else:
            raise Stop(f'no sound profile with {mic}')
        rc, text = pactl('set-card-profile', CARD, p)
        if rc or self.card()[0] != p:
            raise Stop(f'sound profile {p}: {text}')
        for line in pactl('list', 'short', 'sources')[1].splitlines():
            if line.split()[1].startswith('alsa_input.platform-sound.'):
                return line.split()[1]
        raise Stop('no microphone source')

    def start(self, path, seconds, source):
        """Record; return the start time. Raises if the file does not grow."""
        began = boottime()
        self.record = subprocess.Popen(
            in_session('env', f'PULSE_SOURCE={source}', 'arecord', '-q', '-D', 'pulse', '-f', 'S16_LE', '-r', '48000',
                       '-c', '2', '-d', str(seconds), str(path)), stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(20):
            time.sleep(0.2)
            if path.exists() and path.stat().st_size > 96044:       # header and 0.5 s
                return began
        raise Stop('the recording did not start')

    def finish(self, seconds):
        try:
            if self.record.wait(timeout=seconds):
                raise Stop(f'arecord ended with {self.record.returncode}')
        except subprocess.TimeoutExpired:
            raise Stop('arecord did not end') from None

    def restore(self):
        """Return a list of problems."""
        if self.record and self.record.poll() is None:
            self.record.terminate()
            try:
                self.record.wait(5)
            except subprocess.TimeoutExpired:
                self.record.kill()
        pactl('set-card-profile', CARD, self.profile)
        time.sleep(0.5)
        pactl('set-default-sink', self.sink)
        pactl('set-sink-volume', self.sink, *self.volume)
        pactl('set-sink-mute', self.sink, '1' if self.mute else '0')
        now = (self.card()[0], pactl('get-default-sink')[1], re.findall(r'(\d+) /', pactl('get-sink-volume', self.sink)[1]),
               'yes' in pactl('get-sink-mute', self.sink)[1])
        want = (self.profile, self.sink, self.volume, self.mute)
        return [] if now == want else [f'sound settings are {now}, were {want}']


# --- run -------------------------------------------------------------------------------------
def take_seconds():
    """Length of one recording, rounded up with room for slow steps between the settings."""
    taps = sum(TAP_RESTS[n % len(TAP_RESTS)] + TAP_MS / 1000 for n in range(TAPS))
    longs = (LONGS + 1) * (LONG_REST + LONG_MS / 1000)
    return int(PRE + len(SETTINGS) * (taps + longs + 1.5) + POST) + 1


def play_setting(motor, take, name, drive, magnitude, emit):
    """All pulses of one setting. The last long pulse is the one with register reads."""
    before = kernel_log()
    set_drive(drive)
    check_status(drive_status())
    for n in range(TAPS):
        t, _ = motor.pulse(TAP_MS, magnitude)
        emit(kind='pulse', take=take, name=name, type='tap', start=t)
        time.sleep(TAP_RESTS[n % len(TAP_RESTS)])
    for _ in range(LONGS):
        t, _ = motor.pulse(LONG_MS, magnitude)
        emit(kind='pulse', take=take, name=name, type='long', start=t)
        time.sleep(LONG_REST)
    t, seen = motor.pulse(LONG_MS, magnitude, reads=(40, 180))
    emit(kind='pulse', take=take, name=name, type='status', start=t, status=seen)
    for s in seen:
        check_status(s)
    time.sleep(LONG_REST)
    faults = kernel_faults(new_lines(before))
    if faults:
        raise Stop(f'{name}: kernel: {faults[0]}')


def check_microphone_supply():
    """Without the module arizona-micsupp the microphones record noise only."""
    if any(NO_SUPPLY in line for line in kernel_log()):
        raise Stop(f'the microphones have no supply ({NO_SUPPLY}): is arizona-micsupp missing in the image?')


def record_reference(motor, mics, out, emit):
    """Three long pulses at today's level in the bottom microphone."""
    set_drive(0)
    power = battery()
    source, path = mics.select(REF_MIC), out / 'wav/reference.wav'
    began = mics.start(path, REF_SECONDS, source)
    emit(kind='reference', mic=REF_MIC, file=path.name, start=began, seconds=REF_SECONDS, battery=power)
    time.sleep(max(0, began + REF_PRE - boottime()))
    for rest in REF_RESTS:
        t, _ = motor.pulse(LONG_MS, FULL)
        emit(kind='reference-pulse', start=t)
        time.sleep(rest)
    mics.finish(max(5, began + REF_SECONDS + 10 - boottime()))
    print(f'reference ({REF_MIC}) recorded', flush=True)


def cmd_run(out):
    preflight()
    out.mkdir(parents=True, exist_ok=False)
    (out / 'wav').mkdir()
    run('chown', 'user', str(out), str(out / 'wav'))
    with open(out / 'vibration.jsonl', 'w', encoding='utf-8') as f:
        def emit(**record):
            f.write(json.dumps(record) + '\n')
            f.flush()

        code, motor, mics, problems = 0, None, None, []
        try:
            emit(kind='start', release=os.uname().release, battery=battery(), drive=read(DRIVE),
                 status=check_status(drive_status()))
            check_microphone_supply()
            motor, mics = Motor(), Microphones()
            record_reference(motor, mics, out, emit)
            # The first kick after a boot loads its waveforms, which takes part of a second:
            # do that before anything is measured.
            set_drive(1)
            motor.pulse(TAP_MS, FULL)
            time.sleep(1.5)
            set_drive(0)
            for take, mic in enumerate(TAKES, 1):
                power = battery()
                source, path, seconds = mics.select(mic), out / f'wav/take{take}.wav', take_seconds()
                began = mics.start(path, seconds, source)
                emit(kind='take', take=take, mic=mic, file=path.name, start=began, seconds=seconds, battery=power)
                time.sleep(max(0, began + PRE - boottime()))
                for name, drive, magnitude in SETTINGS:
                    play_setting(motor, take, name, drive, magnitude, emit)
                mics.finish(max(5, began + seconds + 10 - boottime()))
                print(f'take {take} of {len(TAKES)} ({mic}) recorded', flush=True)
            emit(kind='done')
        except (Stop, OSError) as exc:
            code = 3
            emit(kind='stop', reason=str(exc))
            print('STOP', exc, flush=True)
        finally:
            ignore_signals()        # a second signal must not cut the restore short
            if motor:
                motor.close()
            try:
                set_drive(0)
            except Stop as exc:
                problems.append(str(exc))
            if mics:
                problems += mics.restore()
            emit(kind='restored', problems=problems)
            print('restored' if not problems else f'NOT restored: {problems}', flush=True)
    return 3 if problems else code


def cmd_feel(order):
    """Two groups of three taps, 1.2 s apart. 0 = today's level, 2 = the 8.75 V kick."""
    preflight()
    code, motor = 0, None
    try:
        battery()
        before = kernel_log()
        motor = Motor()
        for n, drive in enumerate(order):
            if n:
                time.sleep(1.2)
            set_drive(int(drive))
            for _ in range(3):
                motor.pulse(TAP_MS, FULL)
                time.sleep(0.35)
        check_status(drive_status())
        faults = kernel_faults(new_lines(before))
        if faults:
            raise Stop(f'kernel: {faults[0]}')
    except (Stop, OSError) as exc:
        print('STOP', exc)
        code = 3
    finally:
        ignore_signals()
        if motor:
            motor.close()
        try:
            set_drive(0)
        except Stop as exc:
            print('STOP', exc)
            code = 3
    return code


def preflight():
    release = os.uname().release
    if not RELEASE.match(release):
        sys.exit(f'not riverX10: {release}')
    if not os.path.exists(DRIVE):
        sys.exit('the riverX10 vibration module is not loaded')
    if any(re.search(r'smb(x|2|chg)', m) for m in os.listdir('/sys/module')):
        sys.exit('a charger module is loaded')
    for unit in ('river-unplugged', 'river-battguard', 'river-handson'):
        if run('systemctl', 'is-active', '--quiet', unit)[0] == 0:
            sys.exit(f'{unit} is active: another run owns the phone')


SIGNALS = (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)


def ignore_signals():
    for s in SIGNALS:
        signal.signal(s, signal.SIG_IGN)


def interrupted(_signal, _frame):
    raise Stop('interrupted')


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest='command', required=True)
    sub.add_parser('run').add_argument('out', type=Path)
    sub.add_parser('feel').add_argument('order', choices=('02', '20'))
    a = p.parse_args()
    for s in SIGNALS:
        signal.signal(s, interrupted)
    return cmd_run(a.out) if a.command == 'run' else cmd_feel(a.order)


if __name__ == '__main__':
    sys.exit(main())
