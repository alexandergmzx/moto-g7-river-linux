#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""PC side of the riverX11 speaker sitting. Started by build/riverX11/run-speaker.sh only, with
the phone already on riverX11 from RAM. Record: devices/river/approvals/riverX11.md.

Usage: sitting_speaker.py gates FOLDER      silent: which caps the kernel refuses
       sitting_speaker.py rehearse FOLDER   three rounds at the default cap, nobody asked
       sitting_speaker.py sit FOLDER        the sitting, at most 15 minutes

One step: the person types the step's number; the card is reloaded with that cap; short tones;
the analyser judges the phone's own recording; the person says if it was clean; 4 s of noise;
judged and asked again, with the warmth of the phone's back. Only then is the next step offered.
Exit 0 = finished, 1 = no answer, 3 = stopped by a limit or a problem with the phone.
"""
import json
import subprocess
import sys
import termios
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))
import analyse_speaker as analyse       # noqa: E402
import river_speaker_phone as phone     # noqa: E402

HOST = 'user@172.16.42.1'
SSH = ('ssh', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=5', '-o', 'ServerAliveInterval=5', '-o', 'ServerAliveCountMax=3',
       '-o', 'StrictHostKeyChecking=yes', '-o', 'UpdateHostKeys=no',
       '-o', f'UserKnownHostsFile={REPO}/devices/river/.known_hosts', HOST)
LAST_START = 13 * 60                    # no step or repeat starts after this, so the sitting ends within 15 min
REHEARSAL = (8, 8, 8)
INTRO = """
Speaker test. About 10 minutes, 15 at most.

1. Lay the phone on the desk, screen up. Leave the cable in.
2. Do not move it while it plays.
3. Step 8 is today's level. Notice where the sound comes out: that is the place to touch later.

Each step is a little louder: first 7 short beeps, then 4 s of noise.
Rattle, buzz, scratching, warmth, or just too loud: answer "n". The test then ends.
Ctrl-C ends it at any moment."""


class Stopped(Exception):
    """The sitting ends here."""


class Link:
    """The phone helper over SSH. One command at a time."""

    def call(self, *args):
        command = "sh -c 'python3 -I /tmp/x11/river_speaker_phone.py " + ' '.join(str(a) for a in args) + "; echo helper-exit $?'"
        try:
            p = subprocess.run(['python3', 'build/river-charger/phone-sudo.py', command], cwd=REPO, text=True, timeout=180,
                               stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=False)
        except subprocess.TimeoutExpired:
            return None, {'stop': 'no answer from the phone'}
        code, result = None, {}
        for line in p.stdout.splitlines():
            if line.startswith('RESULT '):
                result = json.loads(line[7:])
            if line.startswith('helper-exit '):
                code = int(line[12:])
        return code, result if code is not None else {'stop': 'no answer from the phone'}

    def push(self, path, name):
        with open(path, 'rb') as f:
            subprocess.run([*SSH, f'umask 077; mkdir -p /tmp/x11; cat > /tmp/x11/{name}'], stdin=f, timeout=60, check=True)

    def fetch(self, name, path):
        with open(path, 'wb') as f:
            subprocess.run([*SSH, f'cat /tmp/x11/{name}'], stdin=subprocess.DEVNULL, stdout=f, timeout=60, check=True)


def ask(question):
    """One typed answer. Keys pressed before the question do not count."""
    try:
        termios.tcflush(sys.stdin, termios.TCIFLUSH)
    except (termios.error, ValueError):
        pass
    try:
        return input(question + ' ').strip().lower()
    except EOFError:
        raise Stopped('no more answers') from None


class Sitting:
    def __init__(self, link, folder, answer=ask, clock=time.monotonic, rehearsal=False):
        self.link, self.folder, self.answer, self.clock = link, folder, answer, clock
        self.rehearsal, self.earlier, self.clean, self.sounds = rehearsal, {}, None, 0
        self.pending, self.began = None, 0

    def note(self, **record):
        with open(self.folder / 'sitting.jsonl', 'a', encoding='utf-8') as f:
            f.write(json.dumps(record) + '\n')

    def phone(self, *args):
        code, result = self.link.call(*args)
        self.note(kind='phone', command=list(args), code=code, result=result)
        if code != 0:
            raise Stopped(f"{args[0]}: {result.get('stop') or result.get('refused') or 'failed'}")
        return result

    def confirm(self, cap):
        """The person types the number of the step. The default cap needs no yes on the phone."""
        if self.rehearsal:
            return
        more = ' (today\'s level)' if cap == phone.DEFAULT else ''
        said = self.answer(f'\nStep {cap}, {cap + 0.5} dB{more}. Type {cap} to play it, anything else to finish:')
        self.note(kind='confirm', cap=cap, said=said)
        if said != str(cap):
            raise Stopped('finished by the person')
        if cap > phone.DEFAULT:
            self.phone('confirm', cap)

    def asked(self, cap, question):
        if self.rehearsal:
            return
        said = self.answer(question)
        self.note(kind='answer', cap=cap, question=question, said=said)
        if said not in ('y', 'yes'):
            raise Stopped(f'step {cap}: the person did not say it was clean')

    def sound(self, cap, kind):
        """Play, fetch and judge one sound. True = OK, False = not judgeable."""
        self.sounds += 1
        name = f'{self.sounds:02d}-cap{cap}-{kind}.wav'
        self.phone('play', cap, f'/tmp/x11/{kind}.wav', f'/tmp/x11/{name}')
        self.link.fetch(name, self.folder / name)
        verdict, reasons, now = analyse.judge(kind, cap, self.folder / name, self.earlier)
        self.note(kind='sound', sound=kind, cap=cap, file=name, verdict=verdict, reasons=reasons)
        print(analyse.describe(cap, kind, now) if now else name)
        print('  microphones:', verdict, *reasons)
        if verdict == 'STOP':
            raise Stopped(f'step {cap}: {reasons[0]}')
        if verdict == 'OK' and kind == 'burst':
            self.pending = now
        return verdict == 'OK'

    def step(self, cap):
        for attempt in (1, 2):
            if self.clock() - self.began > LAST_START:
                raise Stopped('the time is over')
            self.confirm(cap)
            self.phone('load', cap)
            if self.sound(cap, 'burst'):
                self.asked(cap, 'Were the beeps clean, no rattle or buzz? y or n:')
                if self.sound(cap, 'noise'):
                    self.asked(cap, 'Was the noise clean, no rattle? y or n:')
                    self.asked(cap, 'Touch the phone where the sound comes out, 3 s, then take the hand away. As cool as before? y or n:')
                    self.earlier[cap], self.clean = self.pending, cap
                    return
            if attempt == 1:
                print('That could not be judged. Same step once more, in silence and without moving the phone.')
        raise Stopped(f'step {cap}: could not be judged twice')

    def run(self):
        """Return (exit code, why it ended)."""
        self.began, why, code = self.clock(), 'all steps clean', 0
        try:
            self.phone('prepare')
            for name in ('burst', 'noise'):
                self.link.push(self.folder / f'{name}.wav', f'{name}.wav')
            for cap in REHEARSAL if self.rehearsal else phone.STEPS:
                self.step(cap)
        except Stopped as exc:
            why, code = str(exc), 0 if str(exc) in ('finished by the person', 'the time is over') else 3
        except (KeyboardInterrupt, OSError, subprocess.SubprocessError) as exc:
            why, code = f'interrupted: {exc!r}', 3
        ended, result = self.link.call('quiet')
        self.note(kind='quiet', code=ended, result=result)
        if ended != 0:
            why, code = why + f'; the speaker was not confirmed quiet: {result}', 3
        self.note(kind='end', why=why, highest_clean=self.clean)
        return code, why


def finish(sitting, why):
    """The last clean step is the proposal. Nothing is stored on the phone."""
    print(f'\nEnded: {why}')
    if sitting.clean is None:
        print('RESULT: no step was clean, today\'s cap stays')
        return 1
    print(f'RESULT: highest clean step {sitting.clean} = {sitting.clean + 0.5} dB, today 8 = 8.5 dB')
    if not sitting.rehearsal and sitting.clean > phone.DEFAULT:
        try:
            said = sitting.answer(f'Take {sitting.clean} as the limit to try for longer sounds next? y or n:')
        except (Stopped, KeyboardInterrupt):
            said = ''
        sitting.note(kind='limit', cap=sitting.clean, said=said)
        print('noted:', said or 'no answer')
    return 0


def main(argv):
    if len(argv) != 2 or argv[0] not in ('gates', 'rehearse', 'sit'):
        print(__doc__)
        return 2
    folder, link = Path(argv[1]), Link()
    sitting = Sitting(link, folder, rehearsal=argv[0] == 'rehearse')
    if argv[0] == 'gates':
        try:
            sitting.phone('prepare')
            print(*sitting.phone('gates')['gates'], sep='\n')
        except Stopped as exc:
            print('STOP', exc)
            return 3
        finally:
            code, result = link.call('quiet')
            print('speaker path off' if code == 0 else f'NOT confirmed quiet: {result}')
        return 0 if code == 0 else 3
    analyse.main(['tones', str(folder)])
    if argv[0] == 'sit':
        if not sys.stdin.isatty():
            print('the sitting needs a person at this terminal')
            return 2
        print(INTRO)
        try:
            if ask('\nType ready when the phone lies on the desk:') != 'ready':
                print('not started')
                return 1
        except (Stopped, KeyboardInterrupt):
            return 1
    code, why = sitting.run()
    return max(code, finish(sitting, why))


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
