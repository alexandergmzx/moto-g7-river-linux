#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Host test of build/riverX18-sound/run.sh and session.py with their real files, a made-up phone (fake.py) and a made-up person (person.py).
Start it through run.sh of this folder."""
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
K = 'build/riverX18-sound'
KIT = REPO / K
work = Path(sys.argv[1])
assert os.getpid() < 200, 'start it with run.sh'
X12, X15, X17 = '7.1.3-riverX12-g91c551eeacd7', '7.1.3-riverX15-gdfd7223a42f1', '7.1.3-riverX18'
IMAGE = next(x[10:74] for x in (KIT / 'run.sh').read_text().splitlines() if x.startswith('image_sum='))
RECORD = 'devices/river/approvals/riverX18-sound.md'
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


def each(do, cases, half=None):
    """half 0 or 1: every second case, so that a suite takes about a minute and its files fit into the memory file system"""
    cases = cases if half is None else cases[half::2]
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(lambda c: do(*c), cases))


class Lab:
    def __init__(self, person=None, **phone):
        global count
        with mutex:
            count += 1
            n = count
        self.r, self.f = work / f'{n}/repo', work / f'{n}/fake'
        r, f = self.r, self.f
        (r / K).mkdir(parents=True)
        for n in KIT.iterdir():
            if n.name in ('out', 'linux', 'riverX18.patch'):
                (r / K / n.name).symlink_to(n)
            elif n.name in ('phone', 'firmware'):
                shutil.copytree(n, r / K / n.name)
            elif n.is_file():
                shutil.copy(n, r / K / n.name)
        for n in ('artifacts', 'build/riverX15/phone.py', 'build/riverX12/accept-phone.py', 'build/riverX15-daily/check-phone.py', 'build/river-charger/bite-sudo.py', 'build/riverX17/phone', 'build/riverX18/phone', 'build/riverX18/riverX18.patch', 'build/riverX18/build.sh', 'build/riverX18/pack-test-image.sh', 'build/handson/phone', 'tests/river-speaker', 'devices/river/fixes'):
            (r / n).parent.mkdir(parents=True, exist_ok=True)
            (r / n).symlink_to(REPO / n)
        (f / 'bin').mkdir(parents=True)
        (f / 'bin/made-up-sh').symlink_to('/bin/dash')
        # The two scripts that would talk to a phone or read the real backups are stand-ins, with their sums in the kit's list
        put(r / 'scripts/river-battery-check.sh', f'#!{f}/bin/made-up-sh\ncat "$FAKE/battery" 2>/dev/null && exit 1\ncat "$FAKE/volts" 2>/dev/null || echo "battery: V 3.975 V, I 0 mA, V_est 3.975 V, temp 30.0 C"\necho "battery: OK ($1)"\n')
        put(r / 'scripts/river-rootfs-backup.sh', f'#!{f}/bin/made-up-sh\n[ "$1" = --verify ] && [ ! -e "$2/BAD" ]\n')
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
        put(f / 'bin/python3', '#!/bin/bash\ncase "$*" in *"/window.py "*) set -- "$PERSON" "${@: -2}" ;; esac\nexec -a made-up-python /usr/bin/python3 "$@"\n')
        put(f / 'bin/bash', '#!/bin/bash\ncase $1 in build/* | scripts/*) exec -a made-up-bash /bin/bash "$@" ;; esac\nexec -a bash /bin/bash "$@"\n')
        put(f / 'bin/systemd-inhibit', '#!/bin/bash\nwhile [[ $1 == --* ]]; do shift; done\nexec "$@"\n')
        self.phone = {'mode': 'up', 'release': X15, 'reason': 0, 'ready': 0, 'boot_id': 'first', 'n': {}, 'faults': {}, 'state': [], 'enable': '00', 'jobs': {}, 'units': []}
        put(f / 'person.json', json.dumps(person or {}))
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
                    T_POLL='0.2', T_AGAIN='3', T_SURE='3', T_LOST='3', T_CHECK='1', T_GRACE='2', T_AWAY='2', T_ANSWER='2', T_SESSION='90', T_REST='0', PERSON=str(HERE / 'person.py'), MEASURE=str(KIT / 'measure.py'))

    def start(self, verb):
        return subprocess.Popen([self.r / K / 'run.sh', verb], env=self.env(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, start_new_session=True,
                                preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL))     # a background job starts with it ignored

    def run(self, *args):
        p = subprocess.run([self.r / K / 'run.sh', *args], env=self.env(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=150)
        return p.returncode, p.stdout

    def calls(self):
        c = self.f / 'calls'
        return c.read_text() if c.exists() else ''

    def summary(self):
        return ''.join(x.read_text() for x in (self.r / K / 'logs').glob('*/summary.txt'))

    def pages(self):
        f = self.f / 'pages'            # the person looks at the last page a moment after run.sh has ended
        for _ in range(60):
            if f.exists() and '", -1, "' in f.read_text():
                break
            time.sleep(0.05)
        return [json.loads(x) for x in f.read_text().splitlines()] if f.exists() else []

    def heard(self):
        f = self.f / 'heard'
        return [x.split() for x in f.read_text().splitlines()] if f.exists() else []

    def pending(self):
        return (self.r / K / 'state/PENDING').exists()

    def at_home(self, text, out=''):
        p = self.load()
        c = self.calls()
        check(p['mode'] == 'up' and p['release'] == X15 and not p.get('crash') and not self.pending(), text + ': back', f'{out}\n{p}\n{c}')
        self.clean(text)

    def clean(self, text):
        c = self.calls()
        check('FORBIDDEN' not in c and not any(w in c for w in ('flash:', ' erase', 'set_active', 'fastboot flash', 'river_arm=', 'modprobe', 'insmod', 'aplay', 'spk_ana_cap')), text + ': nothing forbidden', c)

    def reboots(self):
        return self.calls().count('fastboot reboot\n')


def gates():
    def refused(text, change, want):
        lab = Lab()
        change(lab)
        for verb in ('session', 'check'):
            rc, out = lab.run(verb)
            check(rc == 2 and want in out and lab.calls() == '', f'{verb}: {text}', out + lab.calls())
    lab = Lab()
    rc, out = lab.run('check')
    check(rc == 0 and out.count('ok   ') == 3 and 'ready' in out and lab.calls() == '', 'check: ready', out)
    refused('no record', lambda l: (l.r / RECORD).unlink(), 'MISSING record')
    refused('pending', lambda l: put(l.r / RECORD, l.paper.replace('approved', 'pending')), 'MISSING approval')
    refused('two lines', lambda l: put(l.r / RECORD, l.paper + 'Approval: approved\n'), 'MISSING approval')
    refused('inside a line', lambda l: put(l.r / RECORD, l.paper.replace('Approval:', 'x Approval:')), 'MISSING approval')
    refused('another image', lambda l: put(l.r / RECORD, l.paper.replace('`' + IMAGE, '`' + '0' * 64)), 'MISSING image sum')
    refused('another kit', lambda l: put(l.r / RECORD, l.paper.replace('SHA256SUMS` | `', 'SHA256SUMS` | `0')), 'MISSING kit')
    refused('an edited script', lambda l: put(l.r / K / 'phone/sound17.py', '#\n'), 'a sum is wrong')
    refused('another firmware file', lambda l: put(l.r / K / 'firmware/cs35l41-dsp1-spk-prot.bin', 'x'), 'a sum is wrong')

    def image(lab):
        o = lab.r / K / 'out'
        o.unlink()
        shutil.copytree(KIT / 'out/accept', o / 'accept')
        for n in ('build', 'modules-7.1.3-riverX18.tar'):
            (o / n).symlink_to(KIT / 'out' / n)
        with open(o / f'accept/ramboot-{X17}.img', 'r+b') as f:
            f.write(b'x')
    refused('a damaged image', image, 'MISSING image')
    refused('an edited measurement', lambda l: put(l.r / K / 'measure.py', '#\n'), 'a sum is wrong')
    refused('an old backup', lambda l: os.rename(l.backup, l.backup.with_name(f'{date.today() - timedelta(days=5)}-rootfs')), 'MISSING fresh')
    refused('an unfinished backup', lambda l: os.rename(l.backup, l.backup.with_name(l.backup.name + '.partial')), 'MISSING root filesystem')
    refused('a damaged backup', lambda l: put(l.backup / 'BAD', ''), 'fails its check')
    for a in ((), ('go',), ('run',), ('session', 'x')):
        check(Lab().run(*a)[0] == 2, f'usage {a}')

    def busy(text, want, change=lambda l: None, left=False, **phone):
        lab = Lab(**phone)
        change(lab)
        rc, out = lab.run('session')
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
        rc, out = lab.run('session')
        check(rc == 2 and 'another phone run is active' in out and lab.calls() == '', f'{script} runs', out)
        os.killpg(other.pid, signal.SIGKILL)
        other.wait()
    for word in ('close', 'away'):          # nothing contacts the phone before Start
        lab = Lab(person={'Loudspeaker and microphone': word})
        p = lab.start('session')
        time.sleep(4)
        check(lab.calls() == '' and (p.poll() is not None) == (word == 'close'), f'{word} before Start: the phone is left alone', lab.calls())
        if word == 'away':
            p.send_signal(signal.SIGTERM)
        out = p.communicate(timeout=20)[0]
        check(lab.calls() == '' and not lab.pending() and p.returncode in (2, -signal.SIGTERM), f'{word} before Start: refused', out)
        check(word == 'away' or 'The phone was not contacted' in out, 'said so', out)
    busy('battery', 'battery', change=lambda l: put(l.f / 'battery', 'battery: REFUSE\n'))
    busy('an unproven run before, ', 'run.sh home first', left=True, change=lambda l: put(l.r / K / 'state/PENDING', 'x\n'))
    lab = Lab()
    with open(lab.r / LOCK, 'w') as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        for verb in ('session', 'home'):
            rc, out = lab.run(verb)
            check(rc == 2 and 'another command holds the phone' in out and lab.calls() == '', f'{verb} while a charge runs', out)
    put(lab.r / 'build/mobian/start.sh', 'sleep 60; exit\n')
    other = subprocess.Popen(['bash', str(lab.r / 'build/mobian/start.sh')], cwd=lab.r, start_new_session=True)
    time.sleep(0.3)
    rc, out = lab.run('session')
    check(rc == 2 and 'another phone run is active' in out and lab.calls() == '', 'another kit runs', out)
    os.killpg(other.pid, signal.SIGKILL)
    other.wait()


def whole():
    """One whole session, looked at closely"""
    lab = Lab(awake=True)
    rc, out = lab.run('session')
    print(out, flush=True)
    check(rc == 0 and 'RESULT 0: Finished' in out and 'helper runs again' in out and lab.load()['awake'], 'a whole session', out + lab.calls())
    for line in ('A1 PASS', 'A2 PASS', 'A3 PASS: through the firmware the tones are +2.0 dB', 'A4 PASS', 'A5 PASS: temperature 30.00 C before and 32.00 C during the noise, 30.50 C in the silence after it', 'A6 PASS: during the noise, CAL_R 2 % lower moved the reported temperature by +5.40 C; expected from copper (0.393 % per C): +5.4 C',
                 'the louder way is made 2.0 dB quieter', 'B1 ', ': of 4 pairs', 'B2 PASS: ', 'C1 PASS: the room rose by +12.0 dB', 'C2 PASS', 'C3 PASS', 'PASS everything off', 'PASS after the session'):
        check(line in lab.summary(), f'summary: {line}', lab.summary())
    lab.at_home('a whole session', out)
    check(lab.reboots() == 1, 'exactly one fastboot reboot after the stop in fastboot', lab.calls())
    c, pages = lab.calls(), lab.pages()
    order = [c.index(w) for w in ('uname -r', '--unit=x17-alone', '/tmp/x17s/fw/cs35l41-dsp1-spk-prot.bin', 'unit=x17-boot', 'sound17.py prepare', 'sound17.py play asp', 'sound17.py play dsp', 'sound17.py cal low', 'sound17.py mic', 'unit=x17-off', 'unit=x17-after')]
    check(order == sorted(order), 'the order of a session', order)
    check('-c \'{ sh /tmp/x17s/mic-supply.sh && python3 -I -B /tmp/x17s/check17.py boot' in c and c.index('cat > /tmp/x17s/mic-proof.py') < c.index('unit=x17-boot'), 'the microphone supply before the checks', c)
    heard = lab.heard()
    check([(h[0], h[2]) for h in heard[:6]] == [('asp', 'true'), ('dsp', 'true'), ('asp', 'true'), ('dsp', 'true'), ('dsp', 'low'), ('dsp', 'true')], 'part A: both ways, then the changed value and back', heard)
    blind = [h[0] for h in heard[7:15]]
    check(len(blind) == 8 and all({blind[i], blind[i + 1]} == {'asp', 'dsp'} for i in range(0, 8, 2)), 'four pairs, each with both ways', heard)
    check(all(h[2] == 'true' for h in heard[6:]), 'the person hears it with the true calibration only', heard)
    before = lab.summary().split('B1 ')[0].split('part B')[1]
    hidden = [p for p in pages if 'ound' in p[3] or 'Pair' in p[3]]
    check(hidden and not re.search('asp|dsp|firmware|today', before + json.dumps(hidden)), 'nothing on the screen gives the order away', before + json.dumps(hidden))
    ends = [p[0] for p in pages if p[2] < 0]
    check(ends == ['green'] and pages[0][1] == 'start=Start' and pages[-1][2] == -1 and [x.split(':')[0] for x in pages[-1][4].splitlines()] == ['Sound', 'Listening', 'Microphone', 'Details'] and 'the firmware uses our calibration' in pages[-1][4] and 'keep the room quiet' in json.dumps(pages), 'the first and the last page', pages[-1])
    ask = [p for p in pages if p[0] == 'blue'][1:]
    check(len(ask) >= 14 and all('wrong=Something is wrong' in p[1] for p in ask) and all('skip=Skip this' in p[1] for p in ask), 'every step can be skipped or stopped', ask)
    logs = next((lab.r / K / 'logs').glob('*-session-*'))
    wavs = sorted(x.name for x in logs.glob('*.wav'))
    check({'room-32.wav', 'room-44.wav', 'sentence-32.wav', 'sentence-44.wav', 'loud-44.wav', '01-tones-asp.wav', '02-tones-dsp.wav'} <= set(wavs), 'the recordings are kept', wavs)
    data = json.loads((logs / 'session.json').read_text())
    check([o['order'] for o in data['order']] == [blind[i:i + 2] for i in range(0, 8, 2)] and not re.search('firmware|cs35l41', ' '.join(wavs)), 'the order is written down at the end', data['order'])


def flows(half=0):
    """Sessions, with a person and without"""
    def flow(text, person, code, want, phone=None, then=None):
        lab = Lab(person=person, **(phone or {}))
        rc, out = lab.run('session')
        check(rc == code and all(w in lab.summary() for w in want), f'{text}: exit {rc}', out + lab.calls())
        lab.at_home(text, out)
        check('unit=x17-off' in lab.calls(), f'{text}: everything off before the way home', lab.calls())
        if then:
            check(then(lab), f'{text}: as it should be', out + str(lab.heard()) + str(lab.pages()))
    played = lambda n: lambda lab: len(lab.heard()) == n
    each(flow, (
        ('nobody comes for part B', {'Now you listen': 'away'}, 0, ('A6 PASS', 'nobody clicked in time'), None, lambda lab: len(lab.heard()) == 6 and 'sound17.py mic' not in lab.calls() and any(p[2] > 0 for p in lab.pages())),
        ('gone in the middle of the pairs', {'Pair 2 of 4': 'away'}, 0, ('nobody clicked in time',)),
        ('listening skipped', {'Now you listen': 'skip'}, 0, ('B SKIPPED', 'C1 PASS'), None, played(8)),
        ('microphone skipped', {'Last part': 'skip'}, 0, ('B1 ', 'C SKIPPED'), None, lambda lab: 'sound17.py mic' not in lab.calls()),
        ('one pair skipped', {'Pair 3 of 4': 'skip'}, 0, (': of 3 pairs',)),
        ('one pair only', {'Pair 2': 'skip', 'Pair 3': 'skip', 'Pair 4': 'skip', 'Which one sounds': 'same'}, 0, ('B1 NOT SHOWN: of 1 pairs', 'Too few pairs')),
        ('dropouts', {'Which one sounds': 'same'}, 0, ('B1 PASS', 'which can crackle'), dict(faults={'play#8': 'underrun'})),
        ('a rattle in both', {'rattle, buzz': 'both'}, 0, ('so not from the firmware', 'B2 NOT SHOWN: rattle, buzz or crackle: through the firmware in 4 of 4', "today's way in 4 of 4")),
        ('no difference', {'Which one sounds': 'same'}, 0, ('B1 PASS', 'no difference in 4')),
        ('every pair once more', {'Which one sounds': 'again'}, 0, (': of 4 pairs',), None, played(6 + 1 + 16 + 2)),
        ('quieter, as far as it goes', {'Is this volume good': 'less'}, 0, ('played 18 dB quieter',), None, played(6 + 4 + 8 + 2)),
        ('today\'s recording is better', {'better to understand': '32'}, 0, ('C3 NO',)),
        ('a click while a recording is copied', {'Silence, please': 'later-wrong'}, 1, ('STOPPED: the person clicked',), {'slow copy': 'room-32.wav'}, lambda lab: lab.calls().count('sound17.py mic') == 1),
        ('something is wrong before a pair', {'Pair 2 of 4': 'wrong'}, 1, ('STOPPED: the person clicked',)),
        ('something is wrong at the microphone', {'The same sentence, loud': 'wrong'}, 1, ('STOPPED: the person clicked',)),
        ('the window closed at a question', {'Which one sounds': 'close'}, 1, ('STOPPED: the window was closed',)),
    ), half)


def faults(half=0):
    def fault(text, what, code, want, person=None, forbidden=''):
        lab = Lab(person=person, **what)
        rc, out = lab.run('session')
        check(rc == code and all(w in lab.summary() for w in want), f'{text}: exit {rc}', out + lab.calls())
        lab.at_home(text, out)
        check(not forbidden or forbidden not in lab.calls(), f'{text}: no {forbidden}', lab.calls())
    f = lambda **kw: dict(faults={k.replace('_', ' '): v for k, v in kw.items()})
    each(fault, (
        ('distortion', f(play='distorted'), 1, ('A1 NO', 'STOPPED: today', 'distortion'), None, 'play dsp'),
        ('distortion by the firmware only', dict(faults={'play#2': 'distorted', 'play#3': 'distorted'}), 1, ('A1 PASS', 'A2 NO', 'STOPPED: through the firmware', 'twice'), None, 'cal low'),
        ('distortion once', dict(faults={'play#2': 'distorted'}), 0, ('NOTE recording 1: ', 'A2 PASS')),
        ('a knock during a tone', dict(faults={'play#2': 'knock3'}), 0, ('NOTE recording 1: 997 Hz at -3 dBFS: rattle', 'A2 PASS', 'B1 ')),
        ('a knock, then another one elsewhere', dict(faults={'play#2': 'knock3', 'play#3': 'knock5'}), 0, ('A2 NOT SHOWN', 'other tones', 'B1 ')),
        ('two knocks at the same tone', dict(faults={'play#2': 'knock3', 'play#3': 'knock3'}), 1, ('A2 NO', 'twice'), None, 'cal low'),
        ('distortion, then a loud room', dict(faults={'play#2': 'distorted', 'play#3': 'loud room'}), 1, ('A2 NO', 'could not clear it'), None, 'cal low'),
        ('a loud room, then a knock', dict(faults={'play#2': 'loud room', 'play#3': 'knock3'}), 0, ('cannot be judged', 'NOTE recording 2: ', 'A2 PASS')),
        ('the firmware is 15 dB louder', dict(faults={'play#2': 'louder'}), 1, ('A2 NO', "15.0 dB louder than today's way, limit 6"), None, 'cal low'),
        ('the firmware makes only the noise louder', dict(faults={'play#4': 'louder'}), 1, ('A2 PASS', 'A5 NO', 'the firmware made the noise 15'), None, 'cal low'),
        ('no usable recording at all', dict(faults={f'play#{i}': 'loud room' for i in range(1, 9)}), 0, ('the difference in loudness is not known', 'B NOT SHOWN: listening', 'C1 PASS', 'C3 PASS')),
        ('the temperature falls back in silence', dict(silent=True), 0, ('A5 PASS', 'start value being replaced, not heating', 'A6 PASS', 'for information: +0.00 C')),
        ('the temperature never moves', dict(stuck=True), 0, ('A5 NOT SHOWN', 'A6 NOT SHOWN')),
        ('another noise in the room', dict(faults={'mic#2': 'other room'}), 0, ('C1 NOT SHOWN: the room rose by +26',)),
        ('a short break of the link in a sound', dict(faults={'play#3': 'cable'}), 1, ('STOPPED: play: the phone gave no answer', 'PASS everything off')),
        ('silence', dict(faults={'play#2': 'mute'}), 1, ('A2 NO', 'silence'), None, 'cal low'),
        ('a loud room', dict(faults={'play#1': 'loud room'}), 0, ('NOTE recording 1 cannot be judged', 'A1 PASS')),
        ('a room that stays loud', dict(faults={f'play#{i}': 'loud room' for i in (1, 2, 3, 4)}), 0, ('A1 NOT SHOWN', 'A2 NOT SHOWN', 'A3 NOT SHOWN', 'B1 ')),
        ('an amplifier fault', dict(faults={'play#3': "stop:playback: kernel: amp short"}), 1, ('STOPPED: play: playback: kernel: amp short',), None, 'cal low'),
        ('the heartbeat stops', dict(faults={'play#8': "stop:the firmware's heartbeat stands still"}), 1, ('A6 PASS', 'STOPPED: play: the firmware')),
        ('the battery is low', dict(faults={'play#5': 'stop:battery V_est 3740000'}), 1, ('STOPPED: play: battery',)),
        ('the firmware does not follow the calibration', dict(deaf=True), 0, ('A6 NOT SHOWN: during the noise, CAL_R 2 % lower moved the reported temperature by +0.00 C', 'not a fault of the phone')),
        ('the firmware refuses the changed value', dict(guards=True), 0, ('A6 NOT SHOWN: the firmware did not accept', 'B1')),
        ('prepare fails', f(prepare='stop:no line'), 1, ('STOPPED: prepare: no line',), None, 'sound17.py play'),
        ('an answer that is none', f(prepare='garbage'), 1, ('the phone gave no answer',), None, 'sound17.py play'),
        ('refused by the phone', dict(faults={'play#2': 'refuse'}), 1, ('STOPPED: play: x',)),
        ('a shout is cut off', dict(faults={'mic#5': 'shout'}), 0, ('C1 PASS', 'C2 NO')),
        ('a recording that is too loud to play', dict(faults={'mic#4': 'too loud'}), 0, ('C3 SKIPPED: a recording is above',)),
        ('nobody speaks at first', dict(faults={'mic#3': 'nobody speaks'}), 0, ('hardly any voice', 'C1 PASS')),
        ('the phone restarts in a sound', dict(faults={'play#4': 'crash'}), 1, ('STOPPED: play', 'FAIL')),
        ('not put back', f(off='stop'), 1, ('FAIL everything off', 'not put back: x')),
        ('a new warning after the session', f(after='fail'), 1, ('FAIL after the session',)),
        ('closed while it plays', dict(faults={'play#8': 'long'}), 1, ('STOPPED: the window was closed',), {'Sound 1 of pair 1': 'close'}),
        ('wrong while it plays', dict(faults={'play#8': 'long'}), 1, ('STOPPED: the person clicked',), {'Sound 1 of pair 1': 'wrong'}),
        ('wrong during part A', dict(faults={'play#1': 'long'}), 1, ('STOPPED: the person clicked',), {'Nobody touches': 'wrong'}, 'play dsp'),
        ('wrong during the start', {}, 1, ('Something is wrong',), {'The phone starts the test system': 'later-wrong'}, 'sound17.py prepare')), half)


def runs():
    lab = Lab(person={'The phone starts the test system': 'wrong'})
    rc, out = lab.run('session')
    check(rc == 2 and 'REFUSED' in out and 'reboot' not in lab.calls() and not lab.pending(), '"Something is wrong" at once: nothing changed', out)

    def goes_home(text, faults, code, want):
        lab = Lab(faults=faults, person={'Now you listen': 'skip', 'Last part': 'skip'})
        rc, out = lab.run('session')
        check(rc == code and want in out, f'{text}: exit {rc}', out + lab.calls())
        lab.at_home(text, out)
        last = lab.pages()[-1]
        if faults.get('boot') == 'fail' or faults.get('home') == 'fail':        # a check beside the session: finished, two chimes, and one line about it
            check(last[0] == 'green' and last[3].startswith('Finished') and 'One check needs a look: ' in last[4] and 'Sound: ' in last[4], f'{text}: the last page', last)
        else:
            check(last[0] == ('green' if code == 0 else 'grey') and 'needs a look' not in last[4], f'{text}: the last page', last)
        check(lab.reboots() <= 1, f'{text}: at most one fastboot reboot', lab.calls())
        if faults.get('boot') in ('stop', 'endless', 'traceback') or 'alone' in faults:
            check('sound17.py prepare' not in lab.calls(), f'{text}: no sound', lab.calls())
    each(goes_home, (
            ('hang into fastboot, then a second try', {'reboot bootloader#1': 'hang'}, 0, 'RESULT 0'),
            ('hang into fastboot twice', {'reboot bootloader': 'hang'}, 1, 'did not start'),
            ('the restart into fastboot is lost', {'reboot bootloader': 'lost'}, 1, 'did not start'),
            ('stuck in Motorola fastboot', {'loader': 'stuck'}, 1, 'lk2nd did not come up'),
            ('crash at the start', {'ram': 'crash'}, 1, 'did not stay up'),
            ('a check fails', {'boot': 'fail'}, 1, 'RESULT 1: Finished'),
            ('a check says stop', {'boot': 'stop'}, 1, 'the checks after the start'),
            ('an error inside the checks', {'boot': 'traceback'}, 1, 'did not reach the speaker ceilings'),
            ('the checks never end', {'boot': 'endless'}, 1, 'no end in time'),
            ('no way home of its own', {'alone': 'lost'}, 1, 'own way home'),
            ('a lost restart request', {'reboot#1': 'lost'}, 0, 'request 2'),
            ('an unarmed charger module appears', {'after': 'module'}, 0, 'unloading it'),
            ('a failed service on riverX15', {'home': 'fail'}, 1, 'but a check on riverX15 failed; riverX15 runs'),
            ('the proof is lost once', {'home#1': 'lost'}, 0, 'RESULT 0')))
    lab = Lab(slot='b')
    rc, out = lab.run('session')
    check(rc == 1 and 'slot is not a' in out and 'fastboot boot' not in lab.calls(), 'slot b', out)
    lab.at_home('slot b', out)

    # Not home: said so, and "home" does the rest
    def not_home(text, faults, want):
        lab = Lab(faults=faults, person={'Now you listen': 'skip', 'Last part': 'skip'})
        rc, out = lab.run('session')
        check(rc == 4 and want in out and lab.pending(), f'{text}: exit {rc}', out + lab.calls())
        lab.clean(text)
        p = lab.load()
        lab.save(faults={}, module='', **({'mode': 'up', 'release': X15, 'boot_id': 'by hand', 'ready': 0} if p['mode'] == 'gone' else {}))
        rc, out = lab.run('home')
        check(rc == 0, f'{text}, then home: exit {rc}', out)
        lab.at_home(text + ', then home', out)
    each(not_home, (('riverX17 hangs at the start', {'ram': 'hang'}, 'Never both volume keys'), ('riverX18 dies in the session', {'play#3': 'dead'}, 'Never both volume keys'),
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
        p = lab.start('session')
        until = time.time() + 90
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
        check('sound17' not in word or ('sound17.py stop' in lab.calls() and 'unit=x17-off' in lab.calls()), f'{sig.name} at "{word}": the sound ends and everything goes off', lab.calls())
    each(stopped, [(w, s) for w in ('reboot bootloader', 'forcefastboot', f'ramboot-{X17}', 'x17-boot', 'sound17.py play asp', 'sound17.py mic', 'fastboot reboot')
                   for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)])
    lab = Lab()                             # killed for good, then home
    p = lab.start('session')
    while 'sound17.py play' not in lab.calls():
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
    check(rc == 0 and out == '[--quiet][--collect][--unit=x17-alone][--on-active=3900][sh][-c][test -d /sys/module/qcom_smbx || systemctl reboot]\n'
          '[--quiet][--collect][--unit=x17-awake][-p][RuntimeMaxSec=4200][systemd-inhibit][--what=sleep:idle][--who=riverX18][--why=test][--mode=block][sleep][4200]\n', "the phone's own way home", out)
    job = next(x for x in (KIT / 'run.sh').read_text().splitlines() if 'unit=x17-$1' in x).split(' > /dev/null 2>&1 ||')[0]
    rc, out = bash('f() { local f=/tmp/x17s/$1.txt; ' + job + '; }; f off 9 "python3 -I -B /tmp/x17s/sound17.py off"')
    check(out == '[--quiet][--collect][--unit=x17-off][-p][RuntimeMaxSec=9][-p][TimeoutStopSec=30][sh][-c]'
          '[{ python3 -I -B /tmp/x17s/sound17.py off; } > /tmp/x17s/off.txt 2>&1; echo job-exit $? >> /tmp/x17s/off.txt]\n', 'a job', out)
    # The window is not taken for a run at the phone by the other kits, and the session is
    other = (REPO / 'build/riverX17/run.sh').read_text()
    seen = re.search(r"pgrep -af '([^']*)'", other)[1]
    check(not re.search(seen.replace('(ba|da)?', '(?:ba|da)?'), f'river-window -I -B {KIT}/window.py {KIT}/logs/x 1') and re.search(seen, f'python3 -I -B {KIT}/session.py x 1 2'), 'names as other kits see them')
    check('exec -a river-window python3 -I -B "$k/window.py"' in (KIT / 'run.sh').read_text(), 'the name of the window')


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
parts = {'shell': shell, 'gates': gates, 'whole': whole, 'flows': flows, 'flows2': lambda: flows(1), 'faults': faults, 'faults2': lambda: faults(1), 'runs': runs, 'homes': homes, 'signals': signals}
for name in sys.argv[2:] or parts:
    parts[name]()
    print(f'{name}: {passed} passed, {failed} failed so far', flush=True)
stop.set()
watcher.join()
check(not seen, 'nothing looks like a run at the real phone', '\n'.join(sorted(seen)))
sys.exit(1 if failed else 0)
