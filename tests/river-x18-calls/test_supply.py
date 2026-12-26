#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""phone/mic-supply.sh with made-up tools, under dash: PulseAudio lets go of the card, the microphones are proven, and it takes the card back;
each single fault stops the script. Start it through run.sh of this folder. No sound card is opened."""
import os
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / 'build/riverX18/phone/mic-supply.sh'
work = Path(sys.argv[1]) / 'supply'
assert os.getpid() < 200, 'start it with run.sh'
passed = failed = 0
FAKE = r'''#!/bin/dash
W=${0%/*}/.. n=${0##*/}
echo "$n $*" >> "$W/calls"
is() { [ -e "$W/fault-$1" ]; }
case $n in
uname) if is release; then echo 7.1.3-riverX15-gdfd7223a42f1; else echo made-up-kernel; fi ;;
id) if is user; then echo 10000; else echo 0; fi ;;
dmesg) ! is dummy || echo "x: supply MICVDD not found, using dummy regulator" ;;
runuser) while [ "$1" != pactl ]; do shift; done; shift
	case $1 in
	list) is no-pulse && exit 1; printf 'Card #0\n\tName: other\n\tActive Profile: wrong\nCard #1\n\tName: alsa_card.platform-sound\n\tActive Profile: %s\n' "$(cat "$W/profile")" ;;
	set-card-profile) [ "$3" = off ] && is keeps && exit 1; [ "$3" != off ] && is lost && exit 1
		echo "$3" > "$W/profile"; if [ "$3" = off ]; then is busy || echo closed > "$W/pcm/pcm0p/sub0/status"; else echo "state: RUNNING" > "$W/pcm/pcm0p/sub0/status"; fi ;;
	esac ;;
python3) echo "profile $(cat "$W/profile")" >> "$W/calls"; ! is deaf ;;
esac
'''


def check(ok, text, detail=''):
    global passed, failed
    passed, failed = passed + bool(ok), failed + (not ok)
    if not ok:
        print('FAIL', text, '\n' + str(detail)[-2500:], flush=True)


def one(fault):
    w = work / (fault or 'good')
    v = w / 'sys/kernel/debug/regulator/regulator_summary'
    for d in (w / 'bin', w / 'box', w / 'pcm/pcm0p/sub0', v.parent):
        d.mkdir(parents=True)
    for t in 'uname id dmesg runuser sleep python3'.split():
        (w / 'bin' / t).write_text(FAKE)
        (w / 'bin' / t).chmod(0o755)
    if fault != 'no-card':
        (w / 'card').touch()
    (w / 'pcm/pcm0p/sub0/status').write_text('state: RUNNING\n')
    (w / 'profile').write_text('off' if fault == 'was-off' else 'HiFi (Mic, Speaker)')
    codec = '    cs47l35-codec-MICVDD 0 0mA\n'
    v.write_text(' regulator-dummy 10 41 0 unknown 0mV\n' + (codec if fault == 'quiet-dummy' else '') + '   MICVDD  0 1 1 unknown 1800mV\n' + ('' if fault == 'quiet-dummy' else codec))
    (w / 'box/mic-supply.sh').write_text(SCRIPT.read_text())
    (w / f'fault-{fault}').touch()
    p = subprocess.run(['/bin/dash', str(w / 'box/mic-supply.sh')], env=dict(KERNELS='made-up-kernel', PATH=f'{w}/bin:/usr/bin:/bin', S='0', SYS=str(w / 'sys'), PCM=str(w / 'pcm'), CARD=str(w / 'card')),
                       stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=30)
    return p.returncode, p.stdout, (w / 'calls').read_text(), (w / 'profile').read_text().strip()


rc, out, calls, profile = one('')
check(rc == 0 and out.endswith('END microphone supply in place\n') and 'from the start' in out, 'all right', out + calls)
check('profile off' in calls and profile == 'HiFi (Mic, Speaker)', 'proven while PulseAudio is off the card, which it has back afterwards', calls + profile)
check('kill' not in SCRIPT.read_text().split('set -u')[-1].split('\npass()')[1], 'PulseAudio is never ended')
for fault, want, proven in (('release', 'not one of', 0), ('user', 'not root', 0), ('no-card', 'no sound card', 0), ('dummy', 'does not hold MICVDD', 0), ('quiet-dummy', 'does not hold MICVDD', 0),
                            ('no-pulse', 'does not show the sound card', 0), ('was-off', 'is switched off', 0), ('keeps', 'does not let go', 0), ('busy', 'still uses the sound card', 0),
                            ('deaf', 'a microphone does not hear', 1), ('lost', 'does not take the card back', 1)):
    rc, out, calls, profile = one(fault)
    check(rc == 3 and 'STOP microphone supply: ' in out and want in out and 'END' not in out, fault, out + calls)
    check(('mic-proof.py' in calls) == bool(proven), f'{fault}: proof only when it means something', calls)
    if fault not in ('lost', 'was-off'):
        check(profile == 'HiFi (Mic, Speaker)', f'{fault}: PulseAudio has the card', profile)
check(subprocess.run(['busybox', 'ash', '-n', str(SCRIPT)]).returncode == 0, 'BusyBox ash reads it')
print(f'supply: {passed} passed, {failed} failed')
sys.exit(1 if failed else 0)
