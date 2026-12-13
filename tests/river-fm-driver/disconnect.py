#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""One silent, approved River FM driver unbind/rebind. Never run by tests/run.sh."""
import argparse
import errno
import fcntl
import os
from pathlib import Path
import queue
import re
import select
import struct
import subprocess
import threading
import time

RELEASES = ('7.1.3-riverX04-g6a644246c355', '7.1.3-riverX05-gad7c829c7ae1')
BUS = Path('/sys/bus/rpmsg')
DRIVER = BUS / 'drivers/radio-wcnss-fm'
VIDEO = Path('/sys/class/video4linux')
FAULT = re.compile(r'WARNING:|\bOops:|BUG:|Unbalanced enable|frames dropped|firmware crash|'
                   r'kernel panic|disable receiver failed|receiver start failed|no reply to|'
                   r'send 0x[0-9a-f]+ failed|did not enter')


def require(condition, reason):
    if not condition:
        raise RuntimeError(reason)


def power():
    q = Path('/sys/class/power_supply/qcom-qg')
    v, i, t = (int((q / f).read_text()) for f in ('voltage_now', 'current_now', 'temp'))
    usb = next(Path('/sys/bus/iio/devices').glob('*/in_voltage_usb_in_v_div_16_input'))
    require(int(usb.read_text()) >= 4500000 and v - i // 4 >= 3800000
            and v >= 3550000 and t <= 420, 'power check failed')


def check():
    power()
    log = subprocess.check_output(['dmesg'], text=True, timeout=4)
    require(not FAULT.search(log), 'kernel fault, stop and review log')


def discover(channel):
    nodes = [p for p in VIDEO.glob('radio[0-9]*')
             if (p / 'device').resolve() == channel.resolve()]
    require(len(nodes) <= 1, 'ambiguous FM nodes')
    if nodes:
        path = Path('/dev') / nodes[0].name
        if path.is_char_device():
            dev = path.stat().st_rdev
            if (nodes[0] / 'dev').read_text().strip() == f'{os.major(dev)}:{os.minor(dev)}':
                return path


def wait_for(predicate, seconds, reason):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        value = predicate()
        if value:
            return value
        time.sleep(0.05)
    raise TimeoutError(reason)


def tune(fd, khz=97700):
    # WCNSS uses V4L2_TUNER_CAP_LOW (16 units per kHz).
    freq = bytearray(44)
    struct.pack_into('=III', freq, 0, 0, 1, khz * 16)
    fcntl.ioctl(fd, 0x402c5639, freq)  # VIDIOC_S_FREQUENCY
    fcntl.ioctl(fd, 0xc02c5638, freq)  # VIDIOC_G_FREQUENCY
    require(struct.unpack_from('=I', freq, 8)[0] == khz * 16, 'wrong station')
    fcntl.ioctl(fd, 0xc054561d, bytearray(84))  # VIDIOC_G_TUNER


def read_once(fd, result):
    try:
        os.read(fd, 12)
    except OSError as exc:
        result.put(exc.errno)
    else:
        result.put(0)  # Data or EOF cannot prove a driver-disconnect wake.


def check_old_fd(fd):
    poller = select.poll()
    poller.register(fd, select.POLLIN)
    events = poller.poll(500)
    flags = select.POLLHUP | select.POLLERR
    require(events and events[0][1] & flags == flags, 'old descriptor missing HUP/ERR')
    try:
        fcntl.ioctl(fd, 0xc054561d, bytearray(84))
    except OSError as exc:
        require(exc.errno == errno.ENODEV, 'unexpected old descriptor error')
    else:
        raise RuntimeError('old descriptor still connected')


def run(release, block_khz):
    require(os.uname().release == release and os.geteuid() == 0,
            'requires root on the selected River test kernel')
    check()
    channel, = (BUS / 'devices').glob('*.APPS_FM.*')
    identity = channel.resolve(strict=True)
    binding = channel / 'driver'
    require(binding.resolve(strict=True) == DRIVER.resolve(strict=True), 'unexpected driver')
    require(all((DRIVER / f).is_file() for f in ('unbind', 'bind')), 'missing bind controls')
    stats = Path('/sys/kernel/debug') / channel.name / 'stats'
    require('receiver off, users 0' in stats.read_text(), 'receiver busy')
    old = wait_for(lambda: discover(channel), 4, 'missing radio')
    with old.open('r+b', buffering=0) as radio:
        fd = radio.fileno()
        tune(fd, block_khz)
        result = queue.Queue()
        reader = threading.Thread(target=read_once, args=(fd, result), daemon=True)
        reader.start()
        reader.join(1)
        check()
        require('receiver on, users 1' in stats.read_text(), 'unexpected active handles')
        require(channel.resolve(strict=True) == identity and binding.resolve() == DRIVER.resolve(),
                'binding changed')
        if not reader.is_alive():
            read_errno = result.get_nowait()
            detail = f'errno {read_errno}' if read_errno else 'data or EOF'
            raise RuntimeError(f'RDS read finished before disconnect ({detail})')
        print(f'Blocked reader on {old} at {block_khz} kHz', flush=True)
        start = time.monotonic()
        (DRIVER / 'unbind').write_text(channel.name)
        reader.join(4)
        elapsed = time.monotonic() - start
        require(elapsed < 4 and not reader.is_alive(), 'reader or unbind stalled')
        require(result.get_nowait() == errno.ENODEV, 'expected ENODEV')
        check_old_fd(fd)
        require(not binding.exists() and discover(channel) is None, 'node still registered')
        print(f'ENODEV, HUP and ERR verified in {elapsed:.3f} s', flush=True)

    wait_for(lambda: not old.exists(), 3, 'old node remains')
    time.sleep(1)  # Preserve the minimum off interval across driver instances.
    check()
    require(channel.resolve(strict=True) == identity and not binding.exists(), 'channel changed')
    (DRIVER / 'bind').write_text(channel.name)
    new = wait_for(lambda: discover(channel), 5, 'radio missing after rebind')
    require(binding.resolve(strict=True) == DRIVER.resolve(), 'wrong rebound driver')
    require('receiver off, users 0' in stats.read_text(), 'unexpected power after rebind')
    with new.open('r+b', buffering=0) as radio:
        tune(radio.fileno())
    wait_for(lambda: 'receiver off, users 0' in stats.read_text(), 5, 'shutdown stalled')
    check()
    print('PASS new handle, tune and shutdown', new, flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--unbind', action='store_true', required=True)
    parser.add_argument('--release', choices=RELEASES, default=RELEASES[0])
    parser.add_argument('--block-khz', type=int, default=97700,
                        help='frequency for the blocked read, in kHz')
    args = parser.parse_args()
    if not 87500 <= args.block_khz <= 107900 or (args.block_khz - 87500) % 200:
        parser.error('--block-khz must be on the 87.5–107.9 MHz tuning grid')
    run(args.release, args.block_khz)
