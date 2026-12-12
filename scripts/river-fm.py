#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# FM receiver probe for river (WCN3660B FM core in Pronto/WCNSS), run ON THE PHONE as root, only
# under an approved sheet. Talks to the firmware's SMD channel "APPS_FM" through rpmsg_char
# (/dev/rpmsg_ctrlN of the "pronto" edge, needs rpmsg_ctrl + rpmsg_char loaded). Protocol from
# docs/research/river-fm-2026-12-12.md: commands [opcode LE16][plen][params], events
# [evt][plen][payload]; one command in flight, each waits for Command Complete (0x0F) or
# Command Status (0x10). Only whitelisted opcodes can be sent; the never-send list is refused
# in code.
#
# Usage: river-fm.py open-test            create + open + 2 s listen + close + destroy; sends nothing
#        river-fm.py rx <kHz>[,<kHz>...]   enable receiver, Mexico band, tune each frequency,
#                                         read station parameters, one upward seek, disable
#        river-fm.py listen <kHz> <s>      enable receiver, Mexico band, tune one frequency, hold it
#                                         <s> seconds (max 3600, station read every 5 s), disable.
#                                         Run under `timeout` (TERM), never kill -9.
# Environment FM_ANTENNA=0|1 (optional): send SET_ANTENNA 0x4C07 with that value after the band
# config (added 2026-12-12 with Alexander's yes). The value PERSISTS in the FM core after the
# receiver is disabled, until the WCNSS restarts (reboot); never send 1 on river (no input).
# Exit: 0 pass, 1 fail, 2 refused/usage. Prints one line per step.
import errno, fcntl, glob, os, select, signal, struct, sys, time

WHITELIST = {0x4C01, 0x4C02, 0x4C03, 0x4C04, 0x4C05, 0x4C06, 0x4C07, 0x4C09, 0x4C0A, 0x4C0B, 0x4C0C,
             0x4C0D, 0x4C0E, 0x4C10, 0x4C11, 0x4C12, 0x4C13, 0x4C16, 0x4C18, 0x4C1C, 0x5401,
             0x5405}
NEVER = {0x5001, 0x5002, 0x5004, 0x5008, 0x5009, 0x5403, 0x5404, 0x5406, 0x5407, 0x5408,
         0xFC02, 0xFC03, 0xFC04, 0xFC05, 0xFC08}
RPMSG_CREATE_EPT = 0x4028B501      # _IOW(0xb5, 1, struct rpmsg_endpoint_info) (40 bytes)
RPMSG_DESTROY_EPT = 0xB502         # _IO(0xb5, 2)
CHAN = 'APPS_FM'
T0 = time.monotonic()


def say(*a):
    try:
        print(f'{time.monotonic() - T0:7.3f}', *a, flush=True)
    except OSError:
        pass                      # a dropped terminal must not stop the cleanup


def ctrl_for_edge(edge='pronto'):
    for c in sorted(glob.glob('/sys/class/rpmsg/rpmsg_ctrl*')):
        p = os.path.realpath(c)
        while p != '/':
            f = os.path.join(p, 'rpmsg_name')
            if os.path.exists(f) and open(f).read().strip() == edge:
                return '/dev/' + os.path.basename(c)
            p = os.path.dirname(p)
    return None


def eptdev(name):
    for d in glob.glob('/sys/class/rpmsg/rpmsg[0-9]*'):
        try:
            if open(d + '/name').read().strip() == name:
                return '/dev/' + os.path.basename(d)
        except OSError:
            pass
    return None


def dmesg_tail(n=6):
    try:
        return [l.strip() for l in os.popen('dmesg | tail -n %d' % n)]
    except Exception:
        return []


class Fm:
    def __init__(self):
        self.ctrl = ctrl_for_edge()
        if not self.ctrl:
            raise SystemExit('no rpmsg_ctrl on the pronto edge (rpmsg_ctrl loaded?)')
        self.cfd = os.open(self.ctrl, os.O_RDWR)
        info = struct.pack('32sII', CHAN.encode(), 0xFFFFFFFF, 0xFFFFFFFF)
        fcntl.ioctl(self.cfd, RPMSG_CREATE_EPT, info)
        dev = None
        for _ in range(30):
            dev = eptdev(CHAN)
            if dev and os.path.exists(dev):
                break
            time.sleep(0.1)
        if not dev or not os.path.exists(dev):
            raise SystemExit('endpoint device for APPS_FM did not appear')
        self.dev = dev
        say(f'ctrl {self.ctrl}, endpoint device {dev}; opening (the channel open happens here)')
        self.fd = os.open(dev, os.O_RDWR)
        say('open OK')
        self.events = []

    def read_events(self, timeout, until=None):
        # until=None: return 0.3 s after the last event; until=<evt>: wait for that event
        out = []
        end = time.monotonic() + timeout
        while True:
            left = end - time.monotonic()
            if left <= 0:
                break
            r, _, _ = select.select([self.fd], [], [], left)
            if not r:
                break
            b = os.read(self.fd, 4096)
            out.append(b)
            say('event', b.hex(' '))
            if until is None:
                end = min(end, time.monotonic() + 0.3)
            elif b and b[0] == until:
                break
        return out

    def cmd(self, opcode, params=b'', timeout=3.0):
        if opcode in NEVER or opcode not in WHITELIST:
            raise SystemExit(f'opcode {opcode:#06x} refused (not whitelisted)')
        pkt = struct.pack('<HB', opcode, len(params)) + params
        os.write(self.fd, pkt)
        say(f'cmd {opcode:#06x}', pkt.hex(' '))
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            r, _, _ = select.select([self.fd], [], [], end - time.monotonic())
            if not r:
                break
            b = os.read(self.fd, 4096)
            say('  <-', b.hex(' '))
            if len(b) >= 5 and b[0] == 0x0F and struct.unpack_from('<H', b, 3)[0] == opcode:
                st = b[5] if len(b) > 5 else None
                return ('CC', st, b[6:])
            if len(b) >= 6 and b[0] == 0x10 and struct.unpack_from('<H', b, 4)[0] == opcode:
                return ('CS', b[2], b'')
            self.events.append(b)
        return ('TIMEOUT', None, b'')

    def close(self):
        try:
            fcntl.ioctl(self.fd, RPMSG_DESTROY_EPT)      # on the endpoint fd, not the ctrl fd
        except OSError as e:
            say('destroy failed', e)
        os.close(self.fd)
        os.close(self.cfd)
        say('closed')


def station(b):
    if len(b) < 11:
        return f'short reply {b.hex(" ")}'
    freq = struct.unpack_from('<I', b, 0)[0]
    serv, rssi, stereo, rds, mute, sinr = b[4], b[5], b[6], b[7], b[8], b[9]
    s8 = lambda x: x - 256 if x > 127 else x
    return (f'freq {freq} kHz service {serv} rssi {rssi} (s8 {s8(rssi)}) stereo {stereo} '
            f'rds {rds} mute {mute} sinr {sinr} (s8 {s8(sinr)})')


def must(fm, res, what):
    kind, st, _ = res
    ok = (kind == 'CC' and st == 0) or (kind == 'CS' and st == 0)
    say(f'{what}: {kind} status {st}', 'OK' if ok else 'FAIL')
    return ok


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in ('open-test', 'rx', 'listen'):
        print(__doc__ or 'usage: river-fm.py open-test | rx <kHz>[,...]'); return 2
    if os.geteuid() != 0:
        print('run as root'); return 2
    freqs = []
    hold = 0
    if sys.argv[1] in ('rx', 'listen'):
        try:
            freqs = [int(x) for x in sys.argv[2].split(',')] if len(sys.argv) > 2 else []
            if sys.argv[1] == 'listen':
                hold = int(sys.argv[3])
        except (ValueError, IndexError):
            print('frequencies in kHz, comma separated; listen needs <kHz> <seconds>'); return 2
        if sys.argv[1] == 'rx' and not freqs:
            print('rx: give at least one frequency'); return 2
        if sys.argv[1] == 'listen' and (len(freqs) != 1 or not 1 <= hold <= 3600):
            print('listen: one frequency and 1..3600 seconds'); return 2
        if not all(87500 <= f <= 108000 and (f - 87500) % 100 == 0 for f in freqs):
            print('frequencies must be 87500..108000 kHz on a 100 kHz grid'); return 2
    for sg in (signal.SIGTERM, signal.SIGHUP):          # make finally run on a kill
        signal.signal(sg, lambda *a: sys.exit(143))
    fm = Fm()
    try:
        if sys.argv[1] == 'open-test':
            fm.read_events(2.0)
            say('open-test PASS: APPS_FM opened; nothing was sent')
            return 0
        try:
            if not must(fm, fm.cmd(0x4C01, timeout=10.0), 'enable receiver (sent once, no retry)'):
                return 1
            fm.read_events(1.0)
            ok = must(fm, fm.cmd(0x4C05, bytes([0, 1])), 'mute: hard 0, soft 1')
            ok &= must(fm, fm.cmd(0x4C06, bytes([0, 1, 1, 1])), 'stereo auto')
            ok &= must(fm, fm.cmd(0x4C16, bytes([0x07])), 'event mask 0x07')
            r = fm.cmd(0x4C03); ok &= must(fm, r, 'get recv conf')
            say('  recv conf', r[2].hex(' '))
            conf = bytes([0, 0, 0, 0]) + struct.pack('<II', 87500, 108000)
            ok &= must(fm, fm.cmd(0x4C04, conf), 'recv conf: 75 us, 200 kHz, RBDS, 87.5-108 MHz')
            ant = os.environ.get('FM_ANTENNA')
            if ant is not None:
                if ant not in ('0', '1'):
                    say('FM_ANTENNA must be 0 or 1'); return 2
                ok &= must(fm, fm.cmd(0x4C07, bytes([int(ant)])), f'set antenna {ant}')
            if not ok:
                return 1
            if sys.argv[1] == 'listen':
                f = freqs[0]
                ok &= must(fm, fm.cmd(0x5401, struct.pack('<I', f)), f'tune {f} kHz')
                end = time.monotonic() + hold
                while ok and time.monotonic() < end:
                    fm.read_events(min(5.0, end - time.monotonic()), until=0xFF)
                    r = fm.cmd(0x4C0A)
                    ok &= must(fm, r, 'station read')
                    say(f'  holding {f}:', station(r[2]) if r[0] == 'CC' else r)
                return 0 if ok else 1
            for f in freqs:
                ok &= must(fm, fm.cmd(0x5401, struct.pack('<I', f)), f'tune {f} kHz')
                fm.read_events(1.5)
                r = fm.cmd(0x4C0A)
                say(f'  station {f}:', station(r[2]) if r[0] == 'CC' else r)
            if ok:
                ok &= must(fm, fm.cmd(0x4C0E, bytes([0, 7, 0])), 'seek up (dwell 7)')
                ev = fm.read_events(20.0, until=0x12)
                if not ev or ev[-1][0] != 0x12:
                    say('seek did not complete in 20 s: cancel')
                    must(fm, fm.cmd(0x4C11), 'cancel search')
                r = fm.cmd(0x4C0A)
                say('  after seek:', station(r[2]) if r[0] == 'CC' else r)
            return 0 if ok else 1
        finally:
            for sg in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
                signal.signal(sg, signal.SIG_IGN)
            try:
                must(fm, fm.cmd(0x4C02, timeout=10.0), 'disable receiver')
            except OSError as e:
                say('disable receiver failed (endpoint gone?):', e)
    finally:
        fm.close()
        for l in dmesg_tail(8):
            say('dmesg', l)


if __name__ == '__main__':
    sys.exit(main())
