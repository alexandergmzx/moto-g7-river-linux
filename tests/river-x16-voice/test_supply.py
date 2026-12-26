#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""phone/mic-supply.sh with made-up tools, under dash: the module goes in while the card is out, and each single fault stops it with
PulseAudio's program uncovered again. Start it through run.sh of this folder. No sound card is opened."""
import os
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / 'build/riverX16-voice/phone/mic-supply.sh'
work = Path(sys.argv[1]) / 'supply'
assert os.getpid() < 200, 'start it with run.sh'
passed = failed = 0
FAKE = r'''#!/bin/dash
W=${0%/*}/.. n=${0##*/}
echo "$n $*" >> "$W/calls"
is() { [ -e "$W/fault-$1" ]; }
V=$W/sys/kernel/debug/regulator/regulator_summary L='    cs47l35-codec-MICVDD   0   0mA 0mV 0mV'
case $n in
uname) if is release; then echo 7.1.3-riverX15-gdfd7223a42f1; else echo made-up-kernel; fi ;;
python3) [ ! -e "$W/uncovered" ] || echo "TOO LATE" >> "$W/calls"; ! is deaf ;;
umount) is stuck && exit 1; touch "$W/uncovered" ;;
id) echo 0 ;;
dmesg) cat "$W/log" ;;
mount) ! is mount ;;
rmmod) is held && exit 1; rmdir "$W/sys/module/$1"; rm "$W/card" ;;
insmod) [ ! -e "$W/card" ] || echo "TOO EARLY" >> "$W/calls"; is insmod && exit 1; mkdir "$W/sys/module/arizona_micsupp" ;;
modprobe) is modprobe && exit 1; mkdir "$W/sys/module/$1"; is card || touch "$W/card"
	if [ -d "$W/sys/module/arizona_micsupp" ] && ! is dummy && ! is quiet-dummy; then printf ' regulator-dummy 10 41 0 unknown 0mV\n%s\n   MICVDD  0 1 1 unknown 1800mV\n%s\n' "$L" "$L" > "$V"
	else is quiet-dummy || echo "x: supply MICVDD not found, using dummy regulator" >> "$W/log"; fi ;;
esac
'''


def check(ok, text, detail=''):
    global passed, failed
    passed, failed = passed + bool(ok), failed + (not ok)
    if not ok:
        print('FAIL', text, '\n' + str(detail)[-2500:], flush=True)


def one(fault, prepare=None):
    w = work / (fault or 'good')
    v = w / 'sys/kernel/debug/regulator/regulator_summary'
    for d in (w / 'bin', w / 'box', w / 'sys/module/snd_soc_river_madera', v.parent):
        d.mkdir(parents=True)
    for t in 'uname id dmesg mount umount pkill rmmod insmod modprobe udevadm sleep python3'.split():
        (w / 'bin' / t).write_text(FAKE)
        (w / 'bin' / t).chmod(0o755)
    (w / 'card').touch()
    (w / 'log').write_text('x: supply MICVDD not found, using dummy regulator\n')
    v.write_text(' regulator-dummy 10 41 0 unknown 0mV\n    cs47l35-codec-MICVDD 0 0mA\n   MICVDD  0 0 1 unknown 1800mV\n')
    (w / 'box/arizona-micsupp.ko').write_text('ko')
    (w / 'box/mic-supply.sh').write_text(SCRIPT.read_text())
    if fault:
        (w / f'fault-{fault}').touch()
    if prepare:
        prepare(w)
    p = subprocess.run(['/bin/dash', str(w / 'box/mic-supply.sh')], env=dict(KERNELS='made-up-kernel', PATH=f'{w}/bin:/usr/bin:/bin', S='0', SYS=str(w / 'sys'), PULSE='/made-up/pulseaudio', CARD=str(w / 'card')),
                       stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=30)
    return p.returncode, p.stdout, (w / 'calls').read_text()


rc, out, calls = one('')
check(rc == 0 and out.endswith('END microphone supply in place\n'), 'all right', out + calls)
order = [calls.index(x) for x in ('mount --bind /bin/false', 'pkill -x pulseaudio', 'rmmod snd_soc_river_madera', 'insmod ', 'modprobe snd_soc_river_madera', 'mic-proof.py', 'umount /made-up')]
check(order == sorted(order) and 'TOO' not in calls, 'the module goes in while the card is out', calls)
for fault, want in (('release', 'not one of'), ('mount', 'cannot be held off'), ('held', 'does not unload'), ('insmod', 'the module does not load'), ('modprobe', 'the sound card does not load'),
                    ('card', 'did not come back'), ('dummy', 'still got no supply'), ('quiet-dummy', 'does not hold the supply'), ('deaf', 'a microphone does not hear'), ('stuck', 'PulseAudio stays covered')):
    rc, out, calls = one(fault)
    check(rc == 3 and f'STOP microphone supply: ' in out and want in out and 'END' not in out, fault, out + calls)
    check(('umount /made-up' in calls) == (fault not in ('release', 'mount')), f'{fault}: PulseAudio uncovered again', calls)
rc, out, calls = one('no-file', lambda w: (w / 'box/arizona-micsupp.ko').unlink())
check(rc == 3 and 'no module next to' in out and 'rmmod' not in calls, 'no module file', out + calls)


def fine(w):
    (w / 'log').write_text('')
    (w / 'sys/kernel/debug/regulator/regulator_summary').write_text('   MICVDD  0 1 1 unknown 1800mV\n    cs47l35-codec-MICVDD 0 0mA\n')
    (w / 'box/arizona-micsupp.ko').unlink()


rc, out, calls = one('fine', fine)
check(rc == 0 and 'from the start' in out and 'END' in out and 'rmmod' not in calls and 'insmod' not in calls and 'mic-proof.py' in calls, 'the driver is in the image: only the proof', out + calls)
check(subprocess.run(['busybox', 'ash', '-n', str(SCRIPT)]).returncode == 0, 'BusyBox ash reads it')
print(f'supply: {passed} passed, {failed} failed')
sys.exit(1 if failed else 0)
