#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Two louder steps of riverX11 with nobody at the phone. Started by build/riverX11/run-speaker.sh
remote only. Record: devices/river/approvals/riverX11.md, "Steps without a person".

Usage: remote_speaker.py FOLDER

Steps 8, 10 and 12, nothing else. The owner agreed to 10 and 12 in advance; nobody listens or
feels for warmth. So it is stricter than the sitting: a recording that cannot be judged ends the
test, every sound is followed by a pause with temperature readings, and 2 C of rise ends it.
The sensors sit on the board and do not see the speaker's coil.
Exit 0 = all steps clean, 1 = bad usage or nothing clean, 3 = stopped.
"""
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import analyse_speaker as analyse       # noqa: E402
import sitting_speaker as base          # noqa: E402

AGREED = (10, 12)                       # above today's cap, agreed by the owner on 2026-12-20
STEPS = (8, *AGREED)
RISE = 2.0                              # C above the start, any board sensor or the battery
PAUSE_S, READ_EVERY_S = 60, 10          # after each sound
SETTLE_C, SETTLE_MAX = 0.3, 5           # C per minute; minutes to wait for that before the start
# On riverX11's device tree; without them the 2 C rule would watch almost nothing
NEED = {'msm-thermal', 'chg-thermal', 'pa-thermal', 'xo-thermal', 'quiet-thermal', 'pm8953-thermal', 'battery'}
READ = ('for z in /sys/class/thermal/thermal_zone*; do echo "$(cat $z/type) $(cat $z/temp)"; done; '
        'echo "battery $(cat /sys/class/power_supply/qcom-qg/temp)"')


class Remote(base.Sitting):
    first = None

    def phone(self, *args):
        try:
            return super().phone(*args)
        except (ValueError, KeyError) as exc:
            raise base.Stopped(f'unreadable answer: {exc!r}') from None

    def temperatures(self):
        p = subprocess.run([*base.SSH, READ], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                           text=True, timeout=30, check=False)
        zones = {k: int(v) / 1000 for k, v in re.findall(r'^(\S+) (-?\d+)$', p.stdout, re.M) if not re.match('cpu|gpu', k)}
        if 'battery' in zones:
            zones['battery'] *= 100         # tenths of a degree, not thousandths
        if p.returncode or not NEED <= set(zones):
            raise base.Stopped(f'the temperature sensors cannot be read: {zones}')
        return zones

    def check(self):
        now = self.temperatures()
        self.note(kind='temperatures', now=now)
        if set(now) != set(self.first):
            raise base.Stopped('a temperature sensor is gone')
        zone = max(now, key=lambda k: now[k] - self.first[k])
        if now[zone] - self.first[zone] > RISE:
            raise base.Stopped(f'{zone} rose from {self.first[zone]:.1f} to {now[zone]:.1f} C')
        return zone, now[zone] - self.first[zone]

    def settle(self):
        """The phone warms up after a boot. Start from a steady temperature."""
        old = self.temperatures()
        for _ in range(SETTLE_MAX):
            time.sleep(60)
            new = self.temperatures()
            if max(abs(new[k] - old.get(k, 999)) for k in new) <= SETTLE_C:
                break
            old = new
        self.first = new
        self.note(kind='start', temperatures=new)
        print('temperatures at the start:', ', '.join(f'{k} {v:.1f}' for k, v in sorted(new.items())))

    def confirm(self, cap):
        if cap not in STEPS:
            raise base.Stopped(f'step {cap} was not agreed')
        print(f'\nstep {cap}, {cap + 0.5} dB')
        if cap in AGREED:
            self.phone('confirm', cap)

    def step(self, cap):
        if self.first is None:
            self.settle()
        if self.clock() - self.began > base.LAST_START:
            raise base.Stopped(f'step {cap}: no time left')
        self.check()
        self.confirm(cap)
        self.phone('load', cap)
        for kind in ('burst', 'noise'):
            if not self.sound(cap, kind):
                raise base.Stopped(f'step {cap}: the {kind} could not be judged')
            worst = ('', -99.0)
            for _ in range(PAUSE_S // READ_EVERY_S):
                time.sleep(READ_EVERY_S)
                worst = max(worst, self.check(), key=lambda z: z[1])
            print(f'  temperature: at most {worst[1]:+.1f} C against the start ({worst[0]})')
        self.earlier[cap], self.clean = self.pending, cap


SIGNALS = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)


def told_to_stop(_signal, _frame):
    """Go straight to "quiet" in run(); a second signal must not cut that short."""
    for s in SIGNALS:
        signal.signal(s, signal.SIG_IGN)
    raise KeyboardInterrupt


def main(argv):
    if len(argv) != 1:
        print(__doc__)
        return 1
    folder = Path(argv[0])
    analyse.main(['tones', str(folder)])
    base.REHEARSAL = STEPS
    for s in SIGNALS:
        signal.signal(s, told_to_stop)
    remote = Remote(base.Link(), folder, rehearsal=True)
    code, why = remote.run()
    return max(code, base.finish(remote, why))


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
