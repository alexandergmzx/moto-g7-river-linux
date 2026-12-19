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
import signal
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
SPEAKER TEST. About 10 minutes, 15 at most.

STOP NOW if you hear a rattle, a buzz or scratching, if you feel warmth, or if it is too loud.
To stop: press Ctrl-C. The sound ends and nothing louder plays.

Before Ready: Sit at this keyboard, next to the phone.
Before Ready: Make the room quiet.
Before Ready: Take loose things off the desk. They can rattle.
Before Ready: Lay the phone on the desk, screen up.
Before Ready: Leave the cable in.
Before Ready: Touch the phone, front and back. Remember how warm it feels.

This screen tells you each step. Each step is a little louder.
Answer y if all is fine. Any other answer ends the test.
Answer within a minute.
The phone records the room while it plays. The recordings stay on this PC."""
LISTEN = {
    'burst': '7 short beeps are coming. This can take half a minute. Hands off the phone.',
    'noise': '4 seconds of noise are coming. Hands off the phone.'}
ALL_CLEAN, FINISHED, TIME_OVER = 'all steps clean', 'finished by the person', 'the time is over'
CTRL_C = 'Rattle or warmth: STOP NOW, press Ctrl-C.'
TOUCH = """
Touch the phone where the sound comes out.
Count to 3.
Take your hand away.
Is it as cool as before the test? y or n:"""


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
        said = self.answer(f'\nStep {cap}, {cap + 0.5} dB{more}.\nType {cap} to play it. Type s to finish.')
        self.note(kind='confirm', cap=cap, said=said)
        if said != str(cap):
            raise Stopped(FINISHED)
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
        if not self.rehearsal:
            print(f'\n{LISTEN[kind]}\n{CTRL_C}')
            if cap == phone.DEFAULT and kind == 'burst':
                print('Notice where the sound comes out. You touch that place later.')
        self.phone('play', cap, f'/tmp/x11/{kind}.wav', f'/tmp/x11/{name}')
        self.link.fetch(name, self.folder / name)
        verdict, reasons, now = analyse.judge(kind, cap, self.folder / name, self.earlier)
        numbers = analyse.describe(cap, kind, now) if now else name
        self.note(kind='sound', sound=kind, cap=cap, file=name, verdict=verdict, reasons=reasons, numbers=numbers)
        if self.rehearsal:
            print(numbers)
        print('  microphones:', verdict, *reasons)
        if verdict == 'STOP':
            raise Stopped(f'step {cap}: {reasons[0]}')
        if verdict == 'OK' and kind == 'burst':
            self.pending = now
        return verdict == 'OK'

    def step(self, cap):
        for attempt in (1, 2):
            if self.clock() - self.began > LAST_START:
                raise Stopped(TIME_OVER)
            self.confirm(cap)
            self.phone('load', cap)
            if self.sound(cap, 'burst'):
                self.asked(cap, 'Were the beeps clean? y or n:')
                if self.sound(cap, 'noise'):
                    self.asked(cap, 'Was the noise clean? y or n:')
                    self.asked(cap, TOUCH)
                    self.earlier[cap], self.clean = self.pending, cap
                    return
            if attempt == 1:
                print('\nThe microphones could not judge that. The same step comes once more.\nKeep quiet. Do not move the phone.')
        raise Stopped(f'step {cap}: could not be judged twice')

    def run(self):
        """Return (exit code, why it ended)."""
        self.began, why, code = self.clock(), ALL_CLEAN, 0
        try:
            self.phone('prepare')
            for name in ('burst', 'noise'):
                self.link.push(self.folder / f'{name}.wav', f'{name}.wav')
            for cap in REHEARSAL if self.rehearsal else phone.STEPS:
                self.step(cap)
        except Stopped as exc:
            why, code = str(exc), 0 if str(exc) in (FINISHED, TIME_OVER) else 3
        except (KeyboardInterrupt, OSError, subprocess.SubprocessError) as exc:
            why, code = f'interrupted: {exc!r}', 3
        # From here on Ctrl-C must not keep the speaker path from being turned off
        before = signal.signal(signal.SIGINT, signal.SIG_IGN)
        if code and not self.rehearsal:
            print('\nSTOP NOW. The test is over. Nothing louder will play.\nHands off the phone.', flush=True)
        ended, result = self.link.call('quiet')
        signal.signal(signal.SIGINT, before)
        self.note(kind='quiet', code=ended, result=result)
        if ended == 0:
            print('The speaker is off.')
        else:
            print('The speaker did not answer "off". A sound ends by itself within 6 s.')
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
    if not (sitting.rehearsal or why.startswith('interrupted')) and sitting.clean > phone.DEFAULT:
        try:
            said = sitting.answer(f'Try step {sitting.clean} with longer music another day? y or n:')
        except (Stopped, KeyboardInterrupt, OSError):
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
            while ask('\nType ready when all this is done. To leave, press Ctrl-C.') != 'ready':
                pass
        except (Stopped, KeyboardInterrupt, OSError):
            print('\nNot started. Nothing was played.')
            return 1
    code, why = sitting.run()
    result = finish(sitting, why)
    if not sitting.rehearsal:
        print('\nYour part is done. Leave the cable in until this screen says "river29 is back".')
    return max(code, result)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
