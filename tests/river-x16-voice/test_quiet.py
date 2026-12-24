#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""phone/quiet-profile.sh with a made-up sound server, under dash (this PC's BusyBox would run its own tools, not the made-up ones): the profile lies over the installed one, only then the
server starts again, and each single fault stops it. Start it through run.sh of this folder. No sound card is opened."""
import itertools
import os
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
KIT = REPO / 'build/riverX16-voice'
INSTALLED = REPO / 'devices/river/fixes/ucm-drafts/mics-spk-ep/usr/share/alsa/ucm2/Motorola/river/HiFi.conf'
work = Path(sys.argv[1]) / 'quiet'
assert os.getpid() < 200, 'start it with run.sh'
passed = failed = 0
number = itertools.count()
FAKE = r'''#!/bin/sh
W=${0%/*}/..
n=${0##*/}
echo "$n $*" >> "$W/calls"
is() { [ -e "$W/fault-$1" ]; }
start() { echo "$1" > "$W/pid"; mkdir -p "$W/proc/$1/root$F0"; rmdir "$W/proc/$1/root$F0"; cp "$F" "$W/proc/$1/root$F0"; ! is old-view || cp "$W/installed" "$W/proc/$1/root$F0"
	echo "0::/user.slice/user@.service/session.slice" > "$W/proc/$1/cgroup"; ! is ours || echo "0::/system.slice/x16-quiet.service" > "$W/proc/$1/cgroup"; }
speaker() { if grep -q "SPK Digital PCM Volume' 577" "$F" && ! grep -q "SPK Digital PCM Volume' 817" "$F" && ! is loud; then echo 577/0; else echo 817/8; fi; }
F0=/HiFi.conf
case $n in
uname) if is release; then echo 7.1.3-riverX15-gdfd7223a42f1; else echo 7.1.3-riverX16; fi ;;
id) echo 0 ;;
sleep) if [ -e "$W/respawn" ]; then rm "$W/respawn"; start 200; fi ;;
mount) is mount || cp "$2" "$3" ;;
stat) if [ "${3##*/}" = 90 ]; then echo 101; else echo 10000; fi ;;
pgrep) [ "$*" = "-x pulseaudio" ] || exit 2; echo 90; cat "$W/pid" 2> /dev/null ;;
runuser) shift 4; while case $1 in env | *=*) true ;; *) false ;; esac; do case $1 in PULSE_SERVER=*) export PULSE_SERVER="${1#*=}" ;; esac; shift; done; exec "$@" ;;
timeout) shift; exec "$@" ;;
pulseaudio) [ "$1" = --kill ] || exit 2; is stuck || { rm -f "$W/pid"; is nobody || touch "$W/respawn"; } ;;
systemctl) case "$*" in
	*"--user is-active"*pulseaudio.service) is unit ;;
	*"--user stop pulseaudio.service") rm "$W/pid" ;;
	*"--user start pulseaudio.service") start 200 ;;
	"is-active --quiet q6voiced") ! is helper ;;
	*) exit 3 ;;
	esac ;;
systemd-run) is dead || start 200 ;;
amixer) c=${3#name=}
	case $c in
	*Voice*) if is routes; then v=off; else v=on; fi ;;
	"AIF1TX1 Input 1") case $(cat "$W/profile") in *Speaker*) v=24 ;; *) v=0 ;; esac ;;
	"SPK Digital PCM Volume") case $(cat "$W/profile") in *Speaker*) v=$(speaker); v=${v%/*} ;; *) v=577 ;; esac ;;
	"SPK Analog PCM Volume") case $(cat "$W/profile") in *Speaker*) v=$(speaker); v=${v#*/} ;; *) v=0 ;; esac ;;
	esac
	echo "  : values=$v" ;;
pactl) [ -n "$PULSE_SERVER" ] || { echo "pactl without a named server" >> "$W/calls"; exit 1; }
	[ -e "$W/pid" ] || exit 1
	case $1 in
	list) printf 'Card #0\n\tName: bluez_card.x\n\tActive Profile: a2dp\nCard #1\n\tName: alsa_card.platform-sound\n\tProfiles:\n'
		for p in "Earpiece, Mic2" "Earpiece, Mic" "Mic2, Speaker" "Mic, Speaker" "Headphones, Mic"; do printf '\t\tHiFi (%s): x\n' "$p"; done
		printf '\tActive Profile: %s\n' "$(cat "$W/profile")" ;;
	set-card-profile) is choose || echo "$3" > "$W/profile" ;;
	esac ;;
esac
'''
TOOLS = 'uname id sleep mount stat pgrep runuser timeout pulseaudio systemctl systemd-run amixer pactl'.split()


def check(ok, text, detail=''):
    global passed, failed
    passed, failed = passed + bool(ok), failed + (not ok)
    if not ok:
        print('FAIL', text, '\n' + str(detail)[-3000:], flush=True)


def one(shell, faults, profile, change):
    w = work / str(next(number))
    (w / 'bin').mkdir(parents=True)
    (w / 'box').mkdir()
    for t in TOOLS:
        (w / 'bin' / t).write_text(FAKE)
        (w / 'bin' / t).chmod(0o755)
    shutil.copy(INSTALLED, w / 'HiFi.conf')
    shutil.copy(INSTALLED, w / 'installed')
    shutil.copy(KIT / 'ucm/HiFi-calltest.conf', w / 'box')
    (w / 'profile').write_text(profile + '\n')
    (w / 'pid').write_text('100\n')
    (w / 'proc').mkdir()
    for f in faults:
        (w / f'fault-{f}').touch()
    if change:
        change(w)
    text = (KIT / 'phone/quiet-profile.sh').read_text()
    assert text.count('root$F') == 1
    (w / 'quiet.sh').write_text(text.replace('root$F', 'root/HiFi.conf'))
    p = subprocess.run([*shell, str(w / 'quiet.sh')], env=dict(PATH=f'{w}/bin:/usr/bin:/bin', B=str(w / 'box'), RUN=str(w / 'run'), S='0', PROC=str(w / 'proc'), F=str(w / 'HiFi.conf')),
                       stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=60)
    return w, p.returncode, p.stdout, (w / 'calls').read_text()


HP, SPK = 'HiFi (Headphones, Mic)', 'HiFi (Mic, Speaker)'


def good(shell, faults=(), profile=HP, change=None, want=''):
    w, rc, out, calls = one(shell, faults, profile, change)
    name = f'{shell[-1]}, {faults or "all right"}, {profile}'
    check(rc == 0 and out.endswith('END quiet profile in place\n') and 'STOP' not in out and want in out, name, out + calls)
    check((w / 'profile').read_text() == profile + '\n', name + ': the output is as before', calls)
    check((w / 'installed').read_bytes() == INSTALLED.read_bytes(), name + ': nothing installed')
    check('without a named server' not in calls, name + ': no client starts a server of its own', calls)
    check(all(x not in calls for x in ('paplay', 'aplay', 'pipewire', 'wireplumber')), name + ': no sound, other servers left alone', calls)
    end = 'pulseaudio --kill' if not faults or faults[0] != 'unit' else '--user stop pulseaudio.service'
    check('mount --bind' in calls and end in calls and calls.index('mount --bind') < calls.index(end), name + ': profile first, then the server', calls)


def bad(shell, faults, want, change=None):
    _, rc, out, calls = one(shell, faults, HP, change)
    check(rc == 3 and want in out and 'END' not in out, f'{shell[-1]}, {faults or want}: exit {rc}', out + calls)


jobs = []
for sh in (['dash'],):
    jobs += [(good, sh), (good, sh, (), SPK), (good, sh, ('nobody',), HP, None, "starting it in the user's session"), (good, sh, ('unit',)),
             (good, sh, (), HP, lambda w: (w / 'HiFi.conf').write_text('another\n'), 'not the known one')]
    jobs += [(bad, sh, (f,), want) for f, want in (
        ('release', 'not riverX16'), ('mount', 'does not read back'), ('stuck', 'the old PulseAudio does not end'), ('old-view', 'sees another profile'), ('ours', 'belongs to this test'),
        ('routes', 'call routes are off'), ('helper', 'q6voiced does not run'), ('choose', 'cannot be chosen'), ('loud', 'loudspeaker levels 817/8'))]
    jobs += [(bad, sh, ('nobody', 'dead'), 'does not show the sound card'), (bad, sh, (), 'PulseAudio does not run', lambda w: (w / 'pid').unlink()),
             (bad, sh, (), 'not the reviewed one', lambda w: (w / 'box/HiFi-calltest.conf').write_text('x\n'))]
with ThreadPoolExecutor(6) as pool:
    for f in [pool.submit(j[0], *j[1:]) for j in jobs]:
        f.result()
check(subprocess.run(['busybox', 'ash', '-n', str(KIT / 'phone/quiet-profile.sh')]).returncode == 0, 'BusyBox ash reads it')
print(f'quiet: {passed} passed, {failed} failed')
sys.exit(1 if failed else 0)
