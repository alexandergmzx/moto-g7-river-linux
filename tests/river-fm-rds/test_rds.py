#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Desktop dry test for `river-fm.py rds` and scripts/fm-rds-decode.py. Never touches a phone:
# river-fm.py is loaded, its Fm class replaced by FakeFm (one end of a SOCK_SEQPACKET pair, a
# fake firmware thread on the other end), so the real cmd() whitelist and CC/CS parsing run.
# The fake firmware sends made-up RDS (PI 0x1234, PS "RIVER FM", RT "HELLO FROM THE TEST") in
# one of the two candidate raw layouts; the log is then fed to the decoder.
#
# Usage: python3 tests/river-fm-rds/test_rds.py      (exit 0 when every test passes; ~25 s)
import contextlib, importlib.util, io, os, socket, struct, subprocess, sys, tempfile, threading
import time, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(HERE, '..', '..', 'scripts')
PI, PS, RT = 0x1234, b'RIVER FM', b'HELLO FROM THE TEST\r'


def load_fm():
    spec = importlib.util.spec_from_file_location('river_fm', os.path.join(SCRIPTS, 'river-fm.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def rds_groups():
    g = []
    for a in range(4):                                  # 0A: PS, 2 chars per group
        g.append((PI, (0 << 12) | (5 << 5) | a, 0xE0CD, PS[2 * a] << 8 | PS[2 * a + 1]))
    rt = RT.ljust(24, b' ')
    for a in range(6):                                  # 2A: RT, 4 chars per group
        c = rt[4 * a:4 * a + 4]
        g.append((PI, (2 << 12) | (5 << 5) | a, c[0] << 8 | c[1], c[2] << 8 | c[3]))
    return g


def raw_event(blocks, layout):
    if layout == 'driver':
        p = bytes([1]) + b''.join(struct.pack('<H', x) for x in blocks)
    else:
        p = bytes([1]) + b''.join(bytes([x >> 8, x & 0xFF, 0]) for x in blocks)
    return bytes([0x08, len(p)]) + p


def firmware(sock, layout, sent):
    cc = lambda op, extra=b'': bytes([0x0F, 4 + len(extra), 1]) + struct.pack('<H', op) + b'\0' + extra
    rds_on = threading.Event()

    def feeder():
        rds_on.wait()
        i = 0
        groups = rds_groups()
        while True:
            try:
                sock.send(raw_event(groups[i % len(groups)], layout))
                if i % 20 == 0:
                    ps = struct.pack('<H', PI) + bytes([5, 0, 0, 0, 0, 1]) + PS
                    sock.send(bytes([0x09, len(ps)]) + ps)
                    rt = struct.pack('<H', PI) + bytes([5, 0, 0]) + RT
                    sock.send(bytes([0x0A, len(rt)]) + rt)
            except OSError:
                return
            i += 1
            time.sleep(0.05)
    threading.Thread(target=feeder, daemon=True).start()
    while True:
        try:
            pkt = sock.recv(512)
        except OSError:
            return
        if not pkt:
            return
        sent.append(pkt)
        op = struct.unpack_from('<H', pkt)[0]
        if op == 0x5401:
            f = struct.unpack_from('<I', pkt, 3)[0]
            sock.send(bytes([0x10, 4, 0, 1]) + struct.pack('<H', op))
            sock.send(bytes([0x01, 12, 0]) + struct.pack('<I', f) + bytes([1, 176, 1, 1, 0, 17, 0]))
        elif op == 0x4C0A:
            sock.send(cc(op, bytes([0, 0, 0, 0]) + bytes([1, 176, 1, 1, 0, 17, 0])))
        elif op == 0x4C03:
            sock.send(cc(op, bytes(12)))
        elif op == 0x4C0B:
            sock.send(cc(op, struct.pack('<H', PI) + bytes([5, 0, 0, 0, 0, 1]) + PS))
        elif op == 0x4C0C:
            sock.send(cc(op, struct.pack('<H', PI) + bytes([5, 0, 0]) + RT))
        else:
            sock.send(cc(op))
        if op == 0x4C13:
            rds_on.set()


def run_rds(layout, argv, env_antenna=None):
    rf = load_fm()
    rf.RDS_QUERY_EVERY = 3.0
    rf.dmesg_tail = lambda n=6: []
    sent = []

    class FakeFm(rf.Fm):
        def __init__(self):
            self._a, self.fw = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
            self.fd = self._a.fileno()
            self.events = []
            threading.Thread(target=firmware, args=(self.fw, layout, sent), daemon=True).start()

        def close(self):
            self._a.close()

    rf.Fm = FakeFm
    out = io.StringIO()
    old = sys.argv, os.geteuid, os.environ.get('FM_ANTENNA')
    sys.argv = ['river-fm.py'] + argv
    os.geteuid = lambda: 0
    if env_antenna is not None:
        os.environ['FM_ANTENNA'] = env_antenna
    try:
        with contextlib.redirect_stdout(out):
            rc = rf.main()
    finally:
        sys.argv, os.geteuid = old[0], old[1]
        os.environ.pop('FM_ANTENNA', None)
        if old[2] is not None:
            os.environ['FM_ANTENNA'] = old[2]
    return rc, out.getvalue(), sent


def decode(log):
    with tempfile.NamedTemporaryFile('w', suffix='.txt', delete=False) as f:
        f.write(log)
    try:
        return subprocess.run([sys.executable, os.path.join(SCRIPTS, 'fm-rds-decode.py'), f.name],
                              capture_output=True, text=True, timeout=30)
    finally:
        os.unlink(f.name)


class RdsMode(unittest.TestCase):
    def check(self, layout):
        rc, log, sent = run_rds(layout, ['rds', '97700', '10'])
        if os.environ.get('RIVER_FM_TEST_SHOW'):
            print(log)
        self.assertEqual(rc, 0, log[-2000:])
        ops = [struct.unpack_from('<H', p)[0] for p in sent]
        self.assertNotIn(0x4C07, ops)
        head = [p.hex(' ') for p in sent[:9]]
        self.assertEqual(head, [
            '01 4c 00', '05 4c 02 00 01', '06 4c 04 00 01 01 01', '16 4c 01 07', '03 4c 00',
            '04 4c 0c 00 00 00 00 cc 55 01 00 e0 a5 01 00', '01 54 04 a4 7d 01 00', '0a 4c 00',
            '12 4c 09 ff ff ff ff 01 00 00 00 00'])
        self.assertEqual(sent[9].hex(' '), '13 4c 04 03 00 00 00')
        self.assertEqual(ops[-4], 0x4C0A)                      # final read
        self.assertEqual([p.hex(' ') for p in sent[-3:]], [    # RDS off, then disable
            '13 4c 04 00 00 00 00', '12 4c 09 00 00 00 00 01 00 00 00 00', '02 4c 00'])
        self.assertEqual(ops[10:-4], [0x4C0B, 0x4C0C] * 3)     # at 3, 6, 9 s
        self.assertTrue(set(ops) <= load_fm().WHITELIST)
        d = decode(log)
        self.assertEqual(d.returncode, 0, d.stderr)
        self.assertIn(f'likely layout: {layout}', d.stdout, d.stdout)
        self.assertIn(f'[{layout}] groups', d.stdout)
        self.assertIn('PI 1234', d.stdout)
        self.assertIn('PS "RIVER FM"', d.stdout)
        self.assertIn('RT "HELLO FROM THE TEST', d.stdout)
        self.assertIn('event 0x09: PI le 1234', d.stdout)
        self.assertIn('CC 0x4c0c: PI le 1234 / be 3412, PTY 5, A/B 0, RT "HELLO FROM THE TEST"',
                      d.stdout)

    def test_driver_layout(self):
        self.check('driver')

    def test_uapi_layout(self):
        self.check('uapi')

    def test_refusals(self):
        for argv, env in ((['rds', '97700', '5'], None), (['rds', '97700', '121'], None),
                          (['rds', '97700,91300', '30'], None), (['rds', '97700', '30'], '0')):
            rc, log, sent = run_rds('driver', argv, env)
            self.assertEqual(rc, 2, (argv, env, log))
            self.assertEqual(sent, [])

    def test_af_jump_refused(self):
        rf = load_fm()
        for prm in (struct.pack('<I', 0x10), struct.pack('<I', 0xEF | 0x10), b'\x03'):
            with self.assertRaises(SystemExit):
                rf.Fm.cmd(None, 0x4C13, prm)               # refused before anything is written


if __name__ == '__main__':
    unittest.main(verbosity=2)
