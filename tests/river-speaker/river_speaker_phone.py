#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Phone side of the riverX11 speaker test. Runs on the phone as root, only under
devices/river/approvals/riverX11.md. The PC side (sitting_speaker.py) calls it.

  river_speaker_phone.py prepare             checks, no sleep, sound servers off, 25 min reboot timer
  river_speaker_phone.py gates               silent: the kernel refuses what it must refuse
  river_speaker_phone.py confirm CAP         the person at the phone agreed to this cap
  river_speaker_phone.py load CAP            sound card reloaded with this speaker cap, silent
  river_speaker_phone.py play CAP FILE OUT   one sound through the speaker, recorded by the
                                             top (left) and back (right) microphones
  river_speaker_phone.py quiet               stops a sound, speaker path off, default cap

CAP is 'SPK Analog PCM Volume': 8 = 8.5 dB (the default) to 17 = 17.5 dB (stock).
Above 8 nothing is loaded for playing or played without a "confirm" for that same cap, which
is good for 180 s, one burst file and one noise file. Each "play" ends with the speaker
path off, whatever happened. Nothing is installed; a reboot returns to the default.
No GPIO, pin, regmap or I2C access: only mixer controls, sound devices and module loading.

The last line is "RESULT {json}". Exit 0 = done, 1 = refused or bad usage, 3 = stop.
"""
import array
import fcntl
import glob
import json
import os
import re
import signal
import subprocess
import sys
import time
import wave
from pathlib import Path

RELEASE = re.compile(r'7\.1\.3-riverX11-g[0-9a-f]{12}$')
QG = '/sys/class/power_supply/qcom-qg'
MODULE, CARD = 'snd_soc_river_madera', 'rivercs47l35'
PARAMS = f'/sys/module/{MODULE}/parameters'
WORK = Path('/tmp/x11')
DEFAULT, HARD = 8, 17
STEPS = (8, 10, 12, 13, 14, 15, 16, 17)     # the sitting's caps: 2 dB steps first, then 1 dB
DIGITAL = 817                               # 0 dB, the unchanged digital cap
CONFIRM_S, REBOOT_S = 180, 1500
MAX_PEAK, MAX_SECONDS = 0.7125, 7.0         # a file may peak at -3 dBFS at most
REST = {'burst': 6, 'noise': 20}            # seconds after a sound before the next one
# Every other cap of river29, which must read the same with any speaker cap
OTHER_CAPS = {
    'SPK Digital PCM Volume': 817, 'HPOUT1 Digital Volume': 120, 'Speaker Digital Volume': 104,
    **{f'IN{n} Volume': 18 for n in ('1L', '1R', '2L', '2R')},
    **{f'IN{n} Digital Volume': 128 for n in ('1L', '1R', '2L', '2R')},
    **{f'AIF1TX{t} Input {i} Volume': 32 for t in (1, 2) for i in (1, 2, 3, 4)},
    **{f'SPKOUT Input {i} Volume': 32 for i in (1, 2, 3, 4)}}
ROUTE = (                                   # as the installed sound profile, levels first
    ('SLIMBUS_0_RX Audio Mixer MultiMedia1', 'on'), ('HPOUT1 Digital Switch', 'off,off'),
    ('HPOUT1L Input 1', 'None'), ('HPOUT1R Input 1', 'None'), ('SPKOUT Input 1', 'None'),
    ('SPKOUT Input 2', 'None'), ('SPK PCM Source', 'ASP'), ('LHPF1 Mode', 'High-pass'),
    ('LHPF1 Coefficients', '0xf0,0xc4'), ('LHPF1 Input 1 Volume', '26'),
    ('LHPF1 Input 2 Volume', '26'), ('AIF1TX1 Input 1 Volume', '32'),
    ('LHPF1 Input 1', 'SLIMRX1'), ('LHPF1 Input 2', 'SLIMRX2'),
    ('MultiMedia2 Mixer SLIMBUS_0_TX', '1'), ('IN HPF Cutoff Frequency', '40Hz'),
    ('IN2L HPF Switch', 'on'), ('IN2R HPF Switch', 'on'), ('IN2L Volume', '12'), ('IN2R Volume', '0'),
    ('IN2L Digital Volume', '128'), ('IN2R Digital Volume', '128'),
    ('SLIMTX1 Input 1 Volume', '32'), ('SLIMTX2 Input 1 Volume', '32'),
    ('SLIMTX1 Input 1', 'IN2L'), ('SLIMTX2 Input 1', 'IN2R'))
QUIET = (                                   # speaker first
    ('AIF1TX1 Input 1', 'None'), ('SPK Analog PCM Volume', '0'), ('SPK Digital PCM Volume', '577'),
    ('LHPF1 Input 1', 'None'), ('LHPF1 Input 2', 'None'), ('SLIMTX1 Input 1', 'None'),
    ('SLIMTX2 Input 1', 'None'), ('IN2L Volume', '0'), ('IN2R Volume', '0'))


class Stop(Exception):
    """A limit of the record was reached."""


class Refused(Exception):
    """Not done, nothing wrong with the phone."""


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
    return ('runuser', '-u', 'user', '--', 'env', 'LC_ALL=C', 'XDG_RUNTIME_DIR=/run/user/10000',
            'DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/10000/bus', *cmd)


def boottime():
    return time.clock_gettime(time.CLOCK_BOOTTIME)


def state():
    try:
        return json.loads(read(WORK / 'state.json', '{}'))
    except ValueError:
        raise Stop('the state file is damaged') from None


def save(**changes):
    new = {**state(), **changes}
    tmp = WORK / 'state.tmp'
    tmp.write_text(json.dumps(new))
    tmp.replace(WORK / 'state.json')


# --- limits ----------------------------------------------------------------------------------
def battery():
    v, i, t = (number(f'{QG}/{n}') for n in ('voltage_now', 'current_now', 'temp'))
    vest = v + abs(i) // 4
    if vest < 3750000:
        raise Stop(f'battery V_est {vest} uV is below 3.75 V')
    if t > 420:
        raise Stop(f'battery at {t / 10} C')
    return {'vest_uv': vest, 'temp': t}


def temperatures():
    """Board zones in C; processor zones follow the load and say nothing about the speaker."""
    zones = {}
    for z in sorted(glob.glob('/sys/class/thermal/thermal_zone*')):
        kind = read(f'{z}/type')
        if kind and not re.match(r'cpu|gpu|chg', kind):
            try:
                zones[kind] = int(read(f'{z}/temp')) / 1000
            except ValueError:
                pass
    if not zones:
        raise Stop('no temperature zone can be read')
    return zones


def check_temperatures():
    now, first = temperatures(), state().get('temperatures', {})
    for kind, before in first.items():
        if kind not in now:
            raise Stop(f'temperature zone {kind} is gone')
        if now[kind] - before > 5:
            raise Stop(f'{kind} rose from {before:.1f} to {now[kind]:.1f} C')
    return now


def kernel_log():
    rc, text = run('dmesg')
    if rc:
        raise Stop('cannot read the kernel log')
    return text.splitlines()


def new_lines(before):
    """Kernel lines after the last one of `before`, also if the ring buffer has moved on."""
    now = kernel_log()
    if before and before[-1] in now:
        return now[len(now) - now[::-1].index(before[-1]):]
    return now


def kernel_faults(lines):
    """Lines that end the test. The display clock warning at panel power-on is known on river29."""
    bad = []
    for line in lines:
        if 'WARNING:' in line and 'clk-rcg2.c' in line:
            continue
        if re.search(r'WARNING:|Oops|BUG:|Kernel panic|SError|i2c.*(error|timed? ?out)|crash detected|fatal error|'
                     r'amp short|over temperature|VBST|LBST|\bOTP\b|ASoC: error|Enable\(\d\) failed|'
                     r'(cs35l41|madera|cs47l35|slim|q6afe|q6asm|adsp).*(error|fail|timeout|overrun|underrun|cannot)', line, re.I):
            bad.append(line)
    return bad


def amp_interrupts():
    """Count of the amplifier's interrupt line (TLMM 63): it fires on its protection events."""
    for line in read('/proc/interrupts').splitlines():
        if re.search(r'msmgpio +63 ', line):
            return sum(int(n) for n in re.findall(r'(?<=\s)\d+(?=\s)', line.split('msmgpio')[0]))
    raise Stop("the amplifier's interrupt is not there")


# --- mixer -----------------------------------------------------------------------------------
def cget(name):
    """(current value as text, highest value, enum item names)"""
    rc, text = run('amixer', '-c0', 'cget', f'name={name}')
    value = re.search(r': values=(.*)', text)
    if rc or not value:
        raise Stop(f'cannot read {name!r}')
    top = re.search(r',max=(\d+)', text)
    items = dict(re.findall(r"; Item #(\d+) '([^']*)'", text))
    return items.get(value[1], value[1]), int(top[1]) if top else None, items


def cset(name, value):
    rc, text = run('amixer', '-q', '-c0', 'cset', f'name={name}', str(value))
    if rc:
        raise Stop(f'{name} = {value}: {text}')


def set_and_check(name, value):
    cset(name, value)
    got = cget(name)[0]
    if got != str(value):
        raise Stop(f'{name} reads {got}, not {value}')


def make_quiet():
    """Speaker path off. Tries every control; returns what did not work."""
    problems = []
    if not card_present():
        return problems
    for name, value in QUIET:
        try:
            set_and_check(name, value)
        except Stop as exc:
            problems.append(str(exc))
    return problems


def card_present():
    return CARD in read('/proc/asound/cards') and os.path.exists('/dev/snd/controlC0')


def holders():
    """Names of the processes that hold a sound device open."""
    found = set()
    for fd in glob.glob('/proc/[0-9]*/fd/*'):
        try:
            if os.readlink(fd).startswith('/dev/snd/'):
                found.add(read(f"/proc/{fd.split('/')[2]}/comm", '?'))
        except OSError:
            pass
    return sorted(found)


# --- sound servers ---------------------------------------------------------------------------
def servers_off():
    """PulseAudio restarts itself whenever a client asks. An empty program mounted over it, in
    memory only, keeps it off until the reboot; no file is changed."""
    for unit in ('pipewire.socket', 'pipewire.service', 'wireplumber.service'):
        run(*in_session('systemctl', '--user', 'stop', unit))
    if ' /usr/bin/pulseaudio ' not in read('/proc/mounts'):
        rc, text = run('mount', '--bind', '/bin/false', '/usr/bin/pulseaudio')
        if rc:
            raise Refused(f'cannot hold PulseAudio off: {text}')
    run('pkill', '-x', 'pulseaudio')
    for _ in range(20):
        if not holders():
            return
        time.sleep(0.5)
    raise Refused(f'the sound card is held by {holders()}')


# --- sound card module -----------------------------------------------------------------------
def unload():
    if not os.path.exists(f'/sys/module/{MODULE}'):
        return
    if holders():
        raise Stop(f'the sound card is held by {holders()}')
    rc, text = run('rmmod', MODULE)
    if rc or os.path.exists(f'/sys/module/{MODULE}'):
        raise Stop(f'the sound card module does not unload: {text}')


def insert(*options):
    """modprobe with the given parameters; True if the module is loaded afterwards."""
    run('modprobe', MODULE, *options)
    return os.path.exists(f'/sys/module/{MODULE}')


def load_card(cap):
    """Unload the card, load it with this cap and check every cap. Nothing is routed."""
    if cap not in range(DEFAULT, HARD + 1):
        raise Refused(f'cap {cap} is outside {DEFAULT}..{HARD}')
    before = kernel_log()
    problems = make_quiet()
    if problems:
        raise Stop(f'the speaker path did not go quiet: {problems[0]}')
    save(loaded=None)
    unload()
    if not insert(*((f'spk_ana_cap={cap}', 'spk_unprotected=1') if cap > DEFAULT else ())):
        raise Stop(f'the sound card module did not load with cap {cap}')
    for _ in range(60):
        if card_present():
            break
        time.sleep(0.5)
    else:
        raise Stop('the sound card did not come back')
    run('udevadm', 'settle', '--timeout=10')        # alsactl may still be restoring values
    problems = make_quiet()
    if problems:
        raise Stop(f'the speaker path did not go quiet: {problems[0]}')
    check_caps(cap)
    lines = new_lines(before)
    faults = kernel_faults(lines)
    if faults:
        raise Stop(f'kernel: {faults[0]}')
    if not any(f'speaker caps: digital {DIGITAL}, analog {cap}, AIF1TX inputs 32' in x for x in lines):
        raise Stop('no matching "speaker caps" line in the kernel log')
    save(loaded=cap)


def check_caps(cap):
    if read(f'{PARAMS}/spk_ana_cap') != str(cap):
        raise Stop(f"spk_ana_cap reads {read(f'{PARAMS}/spk_ana_cap')!r}, not {cap}")
    if read(f'{PARAMS}/spk_unprotected') != ('Y' if cap > DEFAULT else 'N'):
        raise Stop('spk_unprotected is not as loaded')
    for name, top in {'SPK Analog PCM Volume': cap, **OTHER_CAPS}.items():
        if cget(name)[1] != top:
            raise Stop(f'{name}: highest value is {cget(name)[1]}, must be {top}')


# --- commands --------------------------------------------------------------------------------
def cmd_prepare():
    power = battery()
    if run('systemctl', 'is-active', '--quiet', 'river-speaker-end.timer')[0]:
        rc, text = run('systemd-run', '--quiet', '--unit=river-speaker-end', f'--on-active={REBOOT_S}',
                       '--timer-property=AccuracySec=1s', 'systemctl', 'reboot')
        if rc:
            raise Refused(f'cannot set the reboot timer: {text}')
    # Asleep, the phone would drop the link and the reboot timer would stand still
    if run('systemctl', 'is-active', '--quiet', 'river-speaker-awake.service')[0]:
        rc, text = run('systemd-run', '--quiet', '--unit=river-speaker-awake', 'systemd-inhibit', '--what=sleep:idle',
                       '--who=river-speaker', '--why=test', 'sleep', str(REBOOT_S + 60))
        if rc:
            raise Refused(f'cannot keep the phone awake: {text}')
    servers_off()
    problems = make_quiet()
    if problems:
        raise Stop(f'the speaker path did not go quiet: {problems[0]}')
    check_caps(DEFAULT)
    save(loaded=DEFAULT, temperatures=temperatures(), interrupts=amp_interrupts(), began=boottime(),
         confirm=None, sound=None)
    return {'battery': power, 'temperatures': state()['temperatures'], 'interrupts': state()['interrupts']}


def cmd_gates():
    """No sound: which parameters the kernel refuses, and that a reload is clean."""
    if state().get('loaded') is None:
        raise Refused('run "prepare" first')
    seen = []
    save(loaded=None)
    make_quiet()
    unload()
    for options in ((f'spk_ana_cap={DEFAULT + 1}',), (f'spk_ana_cap={HARD}',), (f'spk_ana_cap={HARD + 1}', 'spk_unprotected=1'),
                    (f'spk_ana_cap={DEFAULT - 1}', 'spk_unprotected=1'), ('spk_ana_cap=-1', 'spk_unprotected=1')):
        if insert(*options):
            unload()
            raise Stop(f'the kernel accepted {options}')
        seen.append('refused: ' + ' '.join(options))
    for cap in (DEFAULT, HARD, DEFAULT):
        load_card(cap)
        seen.append(f'cap {cap}: reload clean, all caps as written')
    return {'gates': seen}


def cmd_confirm(cap):
    cap = int(cap)
    if cap not in STEPS:
        raise Refused(f'cap {cap} is not a step of the record')
    save(confirm={'cap': cap, 'at': boottime(), 'left': ['burst', 'noise']})
    return {'confirm': cap}


def need_confirm(cap, kind=None):
    """Above the default every load and sound needs the person's yes for this cap."""
    if cap <= DEFAULT:
        return
    yes = state().get('confirm')
    if not yes or yes['cap'] != cap:
        raise Refused(f'no confirmation for cap {cap}')
    if not 0 <= boottime() - yes['at'] <= CONFIRM_S:
        raise Refused(f'the confirmation for cap {cap} is too old')
    if kind:
        if kind not in yes['left']:
            raise Refused(f'the {kind} file was already played for this confirmation')
        yes['left'].remove(kind)
        save(confirm=yes)


def cmd_load(cap):
    cap = int(cap)
    need_confirm(cap)
    if state().get('loaded') is None:
        raise Refused('run "prepare" first')
    battery()
    load_card(cap)
    return {'loaded': cap}


def check_file(path):
    """Seconds of the file. Refuses anything louder or longer than the record allows."""
    with wave.open(str(path), 'rb') as w:
        if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (48000, 2, 2):
            raise Refused(f'{path}: not 48 kHz stereo 16 bit')
        seconds = w.getnframes() / 48000
        data = array.array('h', w.readframes(w.getnframes()))
    if sys.byteorder == 'big':
        data.byteswap()
    if not data or max(max(data), -min(data)) > MAX_PEAK * 32768 or seconds > MAX_SECONDS:
        raise Refused(f'{path}: louder or longer than allowed')
    return seconds


def cmd_play(cap, file, out):
    cap, kind = int(cap), Path(file).stem
    if kind not in REST:
        raise Refused('only burst.wav and noise.wav are played')
    if state().get('loaded') != cap:
        raise Refused(f"the card is loaded with cap {state().get('loaded')}, not {cap}")
    seconds = check_file(file)
    last = state().get('sound')
    if last:
        time.sleep(max(0, last['end'] + REST[last['kind']] - boottime()))
    need_confirm(cap, kind)
    power = battery()
    check_temperatures()
    if holders():
        raise Stop(f'the sound card is held by {holders()}')
    check_caps(cap)
    before, fired = kernel_log(), amp_interrupts()
    if fired != state()['interrupts']:
        raise Stop(f"the amplifier's interrupt fired: {state()['interrupts']} -> {fired}")
    record = None
    try:
        for name, value in ROUTE:
            cset(name, value)
        set_and_check('SPK Digital PCM Volume', DIGITAL)
        set_and_check('SPK Analog PCM Volume', cap)
        set_and_check('AIF1TX1 Input 1', 'LHPF1')
        length = int(seconds + 2.5)
        record = subprocess.Popen(('arecord', '-q', '-D', 'hw:0,1', '-f', 'S16_LE', '-r', '48000', '-c', '2', '-d',
                                   str(length), str(out)), stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(0.8)
        if record.poll() is not None:
            raise Stop('the recording did not start')
        rc, text = run('aplay', '-q', '-D', 'hw:0,0', str(file), timeout=int(seconds) + 4)
        save(sound={'kind': kind, 'end': boottime()})
        if rc:
            raise Stop(f'aplay ended with {rc}: {text}')
        try:
            if record.wait(timeout=length + 5):
                raise Stop(f'arecord ended with {record.returncode}')
        except subprocess.TimeoutExpired:
            raise Stop('arecord did not end') from None
    finally:
        ignore_signals()            # a second signal must not cut this short
        if record and record.poll() is None:
            record.kill()
        problems = make_quiet()
    if problems:
        raise Stop(f'the speaker path did not go quiet: {problems[0]}')
    faults = kernel_faults(new_lines(before))
    if faults:
        raise Stop(f'kernel: {faults[0]}')
    if amp_interrupts() != fired:
        raise Stop("the amplifier's interrupt fired during the sound")
    return {'cap': cap, 'kind': kind, 'battery': power, 'temperatures': check_temperatures()}


def cmd_quiet():
    """End of the sitting. Must work from any state, so it does not stop at the first problem."""
    problems = make_quiet()
    save(confirm=None)
    if card_present() and read(f'{PARAMS}/spk_ana_cap') != str(DEFAULT):
        try:
            load_card(DEFAULT)
        except (Stop, Refused) as exc:
            problems.append(str(exc))
    if problems:
        raise Stop('; '.join(problems))
    return {'quiet': True}


def preflight():
    release = os.uname().release
    if not RELEASE.match(release):
        raise Refused(f'not riverX11: {release}')
    if any(re.search(r'smb(x|2|chg)', m) for m in os.listdir('/sys/module')):
        raise Refused('a charger module is loaded')
    for unit in ('river-unplugged', 'river-battguard', 'river-handson', 'river-vibration'):
        if run('systemctl', 'is-active', '--quiet', unit)[0] == 0:
            raise Refused(f'{unit} is active: another run owns the phone')


SIGNALS = (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)


def ignore_signals():
    for s in SIGNALS:
        signal.signal(s, signal.SIG_IGN)


def interrupted(_signal, _frame):
    raise Stop('interrupted')


def end_running():
    """Ask a command that is still running to stop: it turns the speaker path off at once."""
    pid = read(WORK / 'lock')
    if pid.isdigit() and int(pid) != os.getpid() and 'river_speaker_phone' in read(f'/proc/{pid}/cmdline'):
        try:
            os.kill(int(pid), signal.SIGTERM)
        except ProcessLookupError:
            pass


COMMANDS = {'prepare': (cmd_prepare, 0), 'gates': (cmd_gates, 0), 'confirm': (cmd_confirm, 1),
            'load': (cmd_load, 1), 'play': (cmd_play, 3), 'quiet': (cmd_quiet, 0)}


def main(argv):
    if not argv or argv[0] not in COMMANDS or len(argv) - 1 != COMMANDS[argv[0]][1]:
        print(__doc__)
        return 1
    code, result = 0, {}
    try:
        preflight()
        lock = open(WORK / 'lock', 'a+', encoding='utf-8')      # one command at a time
        if argv[0] == 'quiet':
            end_running()
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | (0 if argv[0] == 'quiet' else fcntl.LOCK_NB))
        except BlockingIOError:
            raise Refused('another command is still running') from None
        lock.truncate(0)
        lock.write(str(os.getpid()))
        lock.flush()
        result = COMMANDS[argv[0]][0](*argv[1:])
    except (Refused, ValueError, EOFError, wave.Error) as exc:
        code, result = 1, {'refused': str(exc)}
    except (Stop, OSError) as exc:
        code, result = 3, {'stop': str(exc)}
    if code == 3 and argv[0] != 'quiet':
        ignore_signals()
        problems = make_quiet()
        if problems:
            result['not quiet'] = problems
    print('RESULT ' + json.dumps(result), flush=True)
    return code


if __name__ == '__main__':
    for s in SIGNALS:
        signal.signal(s, interrupted)
    sys.exit(main(sys.argv[1:]))
