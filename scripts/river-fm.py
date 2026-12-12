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
#        river-fm.py rds <kHz> <s>         as listen (no antenna command), then turn on raw RDS
#                                         groups (0x4C12) and firmware PS/RT decoding (0x4C13),
#                                         log every event raw for <s> seconds (10..120), ask
#                                         GET_PROGRAM_SERVICE / GET_RADIO_TEXT every 10 s, then
#                                         disable. Decode the log on the desktop with
#                                         scripts/fm-rds-decode.py. Refuses FM_ANTENNA.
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
# rds mode values. Downstream sources (LineageOS android_kernel_motorola_sdm632 lineage-20,
# drivers/media/radio/radio-iris.c = R, include/uapi/media/radio-iris.h = U; fm-commonsys
# lineage-20.0 qcom/fmradio/*.java), see docs/research/river-fm-2026-12-12.md:
# - 0x4C12 params = struct hci_fm_rds_grp_req {mask LE32, buf_size LE32, change_filter u8}
#   (U:296-300). buf_size 1 and change_filter 0 are what the driver always sends with a group
#   mask (R:4342-4343). Mask bit n = group type n in the order 0A 0B 1A 1B 2A 2B 3A ...
#   (R:2700-2707; FM_RDS_3A_GRP 0x40, U:110). Stock asks only for 3A (GRP_3A 64,
#   FmReceiver.java:58, :2284; FmRadioService.java:2584); all groups (0xFFFFFFFF) is the capture
#   plan of docs/research/river-fm-driver-2026-12-12.md section 5 step 0, so that 0A (PS) and
#   2A/2B (RT) arrive raw.
# - 0x4C13 param = LE32 bitmask (U:141; R:1064-1075, sent as a u32). 0x03 = RT (1) | PS (2)
#   (FM_RX_RDS_GRP_RT_EBL / _PS_EBL, FmReceiver.java:292-293), a subset of stock's 0xEF
#   (FmRadioService.java:2501-2507). Bit 0x10 is AF jump (RDS_AF_JUMP_OFFSET 4, U:609): the
#   firmware would retune by itself, so Fm.cmd() refuses any 0x4C13 with that bit, for every caller.
# - RDS off before DISABLE_RECV: 0x4C13 = 0, then 0x4C12 {0, 1, 0}, as downstream's
#   set_low_power_mode does (R:3155-3190); whether the firmware keeps both after 0x4C02 is
#   unknown (0x4C07 does keep its value).
RDS_GRP_MASK, RDS_BUF_SIZE, RDS_CHANGE_FILTER = 0xFFFFFFFF, 1, 0
RDS_PROC = 0x03
RDS_QUERY_EVERY = 10.0             # seconds between GET_PROGRAM_SERVICE / GET_RADIO_TEXT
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
    rds_on = False                      # set by rds_capture once RDS commands may have gone out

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
        if opcode == 0x4C13 and (len(params) < 4 or struct.unpack_from('<I', params)[0] & 0x10):
            raise SystemExit('0x4c13 refused: AF jump (0x10) or short params')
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


def rds_capture(fm, f, hold):
    """rds mode after the common start-up: tune, RDS on, log raw events, poll PS/RT."""
    utc = lambda: time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
    count = {}

    def tally(frames):
        for b in frames:
            if b:
                count[b[0]] = count.get(b[0], 0) + 1

    ok = must(fm, fm.cmd(0x5401, struct.pack('<I', f)), f'tune {f} kHz')
    fm.read_events(2.0, until=0x01)
    r = fm.cmd(0x4C0A)
    ok &= must(fm, r, 'station read')
    say(f'  tuned {f}:', station(r[2]) if r[0] == 'CC' else r)
    if not ok:
        return 1
    grp = struct.pack('<IIB', RDS_GRP_MASK, RDS_BUF_SIZE, RDS_CHANGE_FILTER)
    fm.rds_on = True                    # from here the finally turns RDS off before disabling
    ok &= must(fm, fm.cmd(0x4C12, grp), f'RDS groups: mask {RDS_GRP_MASK:#010x}, '
               f'buf_size {RDS_BUF_SIZE}, change_filter {RDS_CHANGE_FILTER}')
    ok &= must(fm, fm.cmd(0x4C13, struct.pack('<I', RDS_PROC)),
               f'RDS processing {RDS_PROC:#04x} (RT|PS, no AF jump)')
    if not ok:
        return 1
    fm.events.clear()                   # start-up frames were logged already; count from here
    count.clear()
    say(f'rds capture start {utc()} (wall clock, UTC), {hold} s on {f} kHz; every frame is '
        'logged as "event" or "<-" with its raw hex')
    start = time.monotonic()
    end = start + hold
    next_q = start + RDS_QUERY_EVERY
    while time.monotonic() < end:
        tally(fm.read_events(max(0.0, min(next_q, end) - time.monotonic()), until=0x100))
        now = time.monotonic()
        if now >= next_q and now < end:
            next_q += RDS_QUERY_EVERY
            say(f'rds query at {utc()}')
            for op, what in ((0x4C0B, 'get program service'), (0x4C0C, 'get radio text')):
                r = fm.cmd(op)
                say(f'  {what}: {r[0]} status {r[1]}, params {r[2].hex(" ") or "-"}')
                if r[0] == 'TIMEOUT':
                    say('  no reply: stop (one command in flight)')
                    return 1
        tally(fm.events)
        fm.events.clear()
    r = fm.cmd(0x4C0A)
    ok &= must(fm, r, 'station read')
    say('  after capture:', station(r[2]) if r[0] == 'CC' else r)
    tally(fm.events)
    fm.events.clear()
    say(f'rds capture end {utc()}; events by type:',
        ' '.join(f'{k:#04x}x{v}' for k, v in sorted(count.items())) or 'none')
    return 0 if ok else 1


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in ('open-test', 'rx', 'listen', 'rds'):
        print(__doc__ or 'usage: river-fm.py open-test | rx <kHz>[,...] | listen <kHz> <s> | '
              'rds <kHz> <s>'); return 2
    if os.geteuid() != 0:
        print('run as root'); return 2
    freqs = []
    hold = 0
    if sys.argv[1] in ('rx', 'listen', 'rds'):
        try:
            freqs = [int(x) for x in sys.argv[2].split(',')] if len(sys.argv) > 2 else []
            if sys.argv[1] in ('listen', 'rds'):
                hold = int(sys.argv[3])
        except (ValueError, IndexError):
            print('frequencies in kHz, comma separated; listen and rds need <kHz> <seconds>')
            return 2
        if sys.argv[1] == 'rx' and not freqs:
            print('rx: give at least one frequency'); return 2
        if sys.argv[1] == 'listen' and (len(freqs) != 1 or not 1 <= hold <= 3600):
            print('listen: one frequency and 1..3600 seconds'); return 2
        if sys.argv[1] == 'rds' and (len(freqs) != 1 or not 10 <= hold <= 120):
            print('rds: one frequency and 10..120 seconds'); return 2
        if sys.argv[1] == 'rds' and os.environ.get('FM_ANTENNA') is not None:
            print('rds: FM_ANTENNA is refused (no SET_ANTENNA in this mode)'); return 2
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
            if sys.argv[1] == 'rds':
                return rds_capture(fm, freqs[0], hold)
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
            if fm.rds_on:
                for op, prm, what in (
                        (0x4C13, struct.pack('<I', 0), 'RDS processing off (0x00)'),
                        (0x4C12, struct.pack('<IIB', 0, RDS_BUF_SIZE, RDS_CHANGE_FILTER),
                         'RDS groups off (mask 0)')):
                    try:
                        must(fm, fm.cmd(op, prm), what)
                    except OSError as e:
                        say(f'{what} failed (endpoint gone?):', e)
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
