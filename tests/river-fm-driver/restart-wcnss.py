#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Silent River WCNSS restart check for a separately approved USB run."""
import argparse
import errno
import os
from pathlib import Path
import queue
import runpy
import threading
import time

fm = runpy.run_path(str(Path(__file__).with_name('disconnect.py')), run_name='fm_checks')
RELEASES = ('7.1.3-riverX05-gad7c829c7ae1', '7.1.3-riverX06-g530c641776f4')


def channel_for(remote):
    devices = fm['BUS'] / 'devices'
    matches = [p for p in devices.glob('*.APPS_FM.*')
               if remote in p.resolve().parents]
    fm['require'](len(matches) <= 1, 'multiple WCNSS FM channels')
    return matches[0] if matches else None


def run(release):
    require, check, wait_for = (fm[name] for name in ('require', 'check', 'wait_for'))
    require(os.uname().release == release and os.geteuid() == 0, 'requires root on the selected River test kernel')
    check()
    remote, = [p.resolve() for p in Path('/sys/class/remoteproc').glob('remoteproc*')
               if (p / 'name').read_text().strip() == 'a204000.remoteproc']
    state = remote / 'state'
    require(state.read_text().strip() == 'running', 'WCNSS is not running')
    channel = channel_for(remote)
    require(channel is not None, 'no WCNSS FM channel')
    driver = fm['DRIVER'].resolve(strict=True)
    require((channel / 'driver').resolve(strict=True) == driver, 'wrong driver')
    old = wait_for(lambda: fm['discover'](channel), 4, 'radio missing')
    stats = Path('/sys/kernel/debug') / channel.name / 'stats'
    require('receiver off, users 0' in stats.read_text(), 'receiver busy')
    with old.open('r+b', buffering=0) as radio:
        fd = radio.fileno()
        fm['tune'](fd, 87500)
        result = queue.Queue()
        reader = threading.Thread(target=fm['read_once'], args=(fd, result), daemon=True)
        reader.start()
        reader.join(1)
        check()
        require(reader.is_alive(), 'RDS read was not blocked')
        require('receiver on, users 1' in stats.read_text(), 'unexpected active handles')
        require(state.read_text().strip() == 'running' and channel_for(remote) == channel
                and (channel / 'driver').resolve(strict=True) == driver, 'binding changed')
        print('Stopping WCNSS with a blocked FM reader', flush=True)
        start = time.monotonic()
        state.write_text('stop\n')
        wait_for(lambda: state.read_text().strip() == 'offline', 4, 'WCNSS did not stop')
        wait_for(lambda: channel_for(remote) is None, 4, 'old FM endpoint remains')
        reader.join(4)
        require(not reader.is_alive() and result.get_nowait() == errno.ENODEV,
                'old reader did not return ENODEV')
        fm['check_old_fd'](fd)
        print(f'WCNSS offline and old handle disconnected in {time.monotonic() - start:.3f} s',
              flush=True)
    check()
    require(state.read_text().strip() == 'offline', 'WCNSS state changed before start')
    state.write_text('start\n')
    wait_for(lambda: state.read_text().strip() == 'running', 10, 'WCNSS did not start')
    channel = wait_for(lambda: channel_for(remote), 12, 'new FM endpoint missing')
    wait_for(lambda: (channel / 'driver').resolve() == driver, 5, 'FM did not rebind')
    new = wait_for(lambda: fm['discover'](channel), 5, 'new radio missing')
    check()
    with new.open('r+b', buffering=0) as radio:
        fm['tune'](radio.fileno())
    stats = Path('/sys/kernel/debug') / channel.name / 'stats'
    wait_for(lambda: 'receiver off, users 0' in stats.read_text(), 5, 'receiver remains active')
    check()
    print('PASS WCNSS restart, 97.7 MHz and receiver shutdown', new, flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--restart', action='store_true', required=True)
    parser.add_argument('--release', choices=RELEASES, default=RELEASES[0])
    run(parser.parse_args().release)
