#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Desktop dry test for scripts/river-radio.py (daemon role and client requests). Never touches a
# phone: the real river-fm.py is loaded, but its Fm class is replaced by FakeFm, whose fd is one
# end of a SOCK_SEQPACKET pair; a fake firmware thread answers on the other end. The unchanged
# Fm.cmd() / read_events() / must() / station() of river-fm.py run against it, so the whitelist
# check and the CC/CS parsing are the real ones.
#
# Usage: python3 tests/river-radio/test_daemon.py      (exit 0 when every test passes)
import contextlib, importlib.util, io, os, shutil, signal, socket, stat, struct, subprocess, sys
import tempfile, threading, time, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, '..', '..', 'scripts', 'river-radio.py')


def load_radio():
    spec = importlib.util.spec_from_file_location('river_radio', SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ---- child: the daemon against a fake firmware ----

STATIONS = [91300, 97700, 107300]


def firmware(sock, mode, sent):
    freq = 0
    cc = lambda op, st=0, extra=b'': bytes([0x0F, 4 + len(extra), 1]) + struct.pack('<H', op) + bytes([st]) + extra
    tune_status = lambda f: struct.pack('<I', f) + bytes([1, 176, 1, 1, 0, 17, 0])
    while True:
        try:
            pkt = sock.recv(512)
        except OSError:
            return
        if not pkt:
            return
        op = struct.unpack_from('<H', pkt)[0]
        sent.append(op)
        print(f'FW got {op:#06x}', flush=True)
        if mode == f'fail-{op:x}':
            sock.send(cc(op, 3))
        elif op == 0x5401:
            freq = struct.unpack_from('<I', pkt, 3)[0]
            sock.send(bytes([0x10, 4, 0, 1]) + struct.pack('<H', op))
            sock.send(bytes([0x01, 12, 0]) + tune_status(freq))
        elif op == 0x4C0E:
            sock.send(bytes([0x10, 4, 0, 1]) + struct.pack('<H', op))
            if mode != 'seek-hang':
                up = pkt[5] == 0
                cand = [s for s in STATIONS if (s > freq if up else s < freq)]
                freq = (min(cand) if up else max(cand)) if cand else (STATIONS[0] if up else STATIONS[-1])
                time.sleep(0.2)
                sock.send(bytes([0x05, 1, 0]))
                sock.send(bytes([0x12, 1, 0]))
        elif op == 0x4C0A:
            sock.send(cc(op, 0, tune_status(freq)))
        elif op == 0x4C03:
            sock.send(cc(op, 0, bytes(12)))
        else:
            sock.send(cc(op))
        if op == 0x4C0A and mode == 'chatty' and sent.count(0x4C0A) == 2:
            threading.Timer(0.3, lambda: sock.send(bytes([0x02, 1, 1]))).start()   # unsolicited RDS lock


def child(sock_path, mode, minutes):
    radio = load_radio()
    rf = radio.load_fm()
    radio.SEEK_TIMEOUT = 0.5
    sent = []

    class FakeFm(rf.Fm):
        def __init__(self):
            a, self.fw = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
            self._a = a
            self.fd = a.fileno()
            self.events = []
            threading.Thread(target=firmware, args=(self.fw, mode, sent), daemon=True).start()
            rf.say('fake endpoint open')

        def close(self):
            self._a.close()
            rf.say('closed')

    rf.Fm = FakeFm
    try:
        rc = radio.run_daemon(rf, 107300, sock_path, minutes, os.getuid())
    finally:
        time.sleep(0.1)
        print('SENT ' + ' '.join(f'{o:x}' for o in sent), flush=True)
    sys.exit(rc)


# ---- parent: the tests ----

class Daemon:
    def __init__(self, mode='normal', minutes=5):
        self.dir = tempfile.mkdtemp(prefix='river-radio-test.')
        self.sock = os.path.join(self.dir, 'radio.sock')
        self.out = open(os.path.join(self.dir, 'out.txt'), 'w+')
        self.p = subprocess.Popen([sys.executable, __file__, '--child', self.sock, mode, str(minutes)],
                                  stdout=self.out, stderr=subprocess.STDOUT)
        end = time.monotonic() + 10
        while not os.path.exists(self.sock) and self.p.poll() is None and time.monotonic() < end:
            time.sleep(0.05)

    def wait(self, timeout=15):
        rc = self.p.wait(timeout)
        self.out.seek(0)
        self.log = self.out.read()
        self.out.close()
        if os.environ.get('RIVER_RADIO_TEST_SHOW'):
            print(self.log)
        shutil.rmtree(self.dir, ignore_errors=True)
        self.sent = self.log.split('SENT ')[-1].split()
        return rc


class Base(unittest.TestCase):
    def setUp(self):
        self.radio = load_radio()

    def ask(self, d, line):
        self.radio.SOCK = d.sock
        return self.radio.request(line, timeout=10)

    def client(self, d, *argv):
        self.radio.SOCK = d.sock
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = self.radio.main(list(argv))
        return rc, buf.getvalue().strip()


class TestParsing(Base):
    def test_khz(self):
        k = self.radio.khz
        self.assertEqual(k('97.7', mhz=True), 97700)
        self.assertEqual(k('107.3', mhz=True), 107300)
        self.assertEqual(k('87.5', mhz=True), 87500)
        self.assertEqual(k('108', mhz=True), 108000)
        self.assertEqual(k('91300'), 91300)
        for bad in ('87.4', '108.1', '97.75', 'nan', 'inf', 'x', ''):
            self.assertRaises(ValueError, k, bad, mhz=True)
        for bad in ('97750', '120000', '97.7', '-1'):
            self.assertRaises(ValueError, k, bad)

    def test_describe(self):
        p = struct.pack('<I', 97700) + bytes([1, 176, 1, 1, 0, 17, 0])
        self.assertEqual(self.radio.describe(p), '97.7 MHz  signal -80 dBm?  SINR 17  stereo  RDS')
        p = struct.pack('<I', 91300) + bytes([0, 174, 0, 0, 0, 11, 0])
        self.assertEqual(self.radio.describe(p), '91.3 MHz  signal -82 dBm?  SINR 11  mono')

    def test_set_antenna_refused(self):
        class Dummy:
            def cmd(self, *a):
                raise AssertionError('cmd must not be reached')
        r = self.radio.Radio(None, Dummy())
        self.assertRaises(self.radio.FmError, r.send, 0x4C07, b'\x00', 'antenna')

    def test_not_running(self):
        self.radio.SOCK = '/nonexistent/river-radio.sock'
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(self.radio.main(['status']), 1)
            self.assertEqual(self.radio.main(['tune', '200']), 2)
        self.assertIn('not running', buf.getvalue())


class TestDaemon(Base):
    INIT = ['4c01', '4c05', '4c06', '4c16', '4c03', '4c04', '5401', '4c0a']

    def test_session(self):
        d = Daemon('chatty')
        st = os.stat(d.sock)
        self.assertTrue(stat.S_ISSOCK(st.st_mode))
        self.assertEqual(stat.S_IMODE(st.st_mode), 0o660)
        self.assertEqual(self.ask(d, 'status'), 'OK 107.3 MHz  signal -80 dBm?  SINR 17  stereo  RDS')
        time.sleep(1.0)                               # an unsolicited event arrives while idle
        self.assertEqual(self.client(d, 'tune', '97.7'), (0, '97.7 MHz  signal -80 dBm?  SINR 17  stereo  RDS'))
        self.assertEqual(self.ask(d, 'tune 97750')[:4], 'ERR ')
        self.assertEqual(self.ask(d, 'tune 120000')[:4], 'ERR ')
        self.assertEqual(self.ask(d, 'tune')[:4], 'ERR ')
        self.assertEqual(self.ask(d, 'bogus')[:4], 'ERR ')
        self.assertEqual(self.ask(d, 'seek sideways')[:4], 'ERR ')
        self.assertEqual(self.client(d, 'seek', 'up'), (0, '107.3 MHz  signal -80 dBm?  SINR 17  stereo  RDS'))
        self.assertTrue(self.ask(d, 'seek up').startswith('OK 91.3 MHz'))       # wraps
        self.assertTrue(self.ask(d, 'seek down').startswith('OK 107.3 MHz'))    # wraps
        time.sleep(0.3)
        # a client that connects and sends nothing must not block the daemon
        s = socket.socket(socket.AF_UNIX); s.connect(d.sock); s.close()
        # a second daemon on the same socket is refused before touching the FM endpoint
        with self.assertRaises(SystemExit):
            self.radio.bind_socket(d.sock, os.getuid())
        self.assertEqual(self.ask(d, 'stop'), 'OK stopping')
        self.assertEqual(d.wait(), 0)
        self.assertEqual(d.sent[:8], self.INIT)
        self.assertEqual(d.sent[-1], '4c02')
        self.assertEqual(d.sent.count('4c02'), 1)
        self.assertNotIn('4c07', d.sent)
        self.assertIn('event 02 01 01', d.log)                 # unsolicited event drained and logged
        self.assertIn('seek up (dwell 7): CS status 0 OK', d.log)
        self.assertIn('cmd 0x4c0e 0e 4c 03 00 07 01', d.log)    # seek down: dir 1
        self.assertIn('disable receiver: CC status 0 OK', d.log)
        self.assertFalse(os.path.exists(d.sock))

    def test_sigterm(self):
        for sg in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
            d = Daemon()
            self.assertTrue(self.ask(d, 'status').startswith('OK '))
            d.p.send_signal(sg)
            self.assertEqual(d.wait(), 143)
            self.assertEqual(d.sent[-1], '4c02')
            self.assertFalse(os.path.exists(d.sock))

    def test_seek_timeout_cancels(self):
        d = Daemon('seek-hang')
        r = self.ask(d, 'seek up')
        self.assertTrue(r.startswith('OK seek timed out, cancelled; now 107.3 MHz'), r)
        self.ask(d, 'stop')
        self.assertEqual(d.wait(), 0)
        self.assertEqual(d.sent[-4:], ['4c0e', '4c11', '4c0a', '4c02'])

    def test_fm_failure_stops(self):
        d = Daemon('fail-4c0a')
        self.assertEqual(d.wait(), 1)                 # the start-up station read fails
        self.assertEqual(d.sent[-1], '4c02')
        d = Daemon('fail-4c0e')
        r = self.ask(d, 'seek down')
        self.assertTrue(r.startswith('ERR fm: seek down'), r)
        self.assertEqual(d.wait(), 1)
        self.assertEqual(d.sent[-1], '4c02')
        self.assertFalse(os.path.exists(d.sock))
        d = Daemon('fail-4c01')
        self.assertEqual(d.wait(), 1)
        self.assertEqual(d.sent, ['4c01', '4c02'])

    def test_time_limit(self):
        d = Daemon(minutes=0.02)                       # 1.2 s
        self.assertEqual(d.wait(), 0)
        self.assertIn('time limit reached', d.log)
        self.assertEqual(d.sent[-1], '4c02')

    def test_stale_socket_refused(self):
        # a stale socket means a killed daemon: the FM core may still be on, so refuse (reboot first)
        tmp = tempfile.mkdtemp(prefix='river-radio-test.')
        path = os.path.join(tmp, 'radio.sock')
        s = socket.socket(socket.AF_UNIX); s.bind(path); s.close()        # stale, nobody listening
        with self.assertRaises(SystemExit) as cm:
            self.radio.bind_socket(path, os.getuid())
        self.assertIn('reboot', str(cm.exception))
        self.assertTrue(os.path.lexists(path))
        shutil.rmtree(tmp)


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == '--child':
        child(sys.argv[2], sys.argv[3], float(sys.argv[4]))
    unittest.main()
