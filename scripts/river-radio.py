#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# FM radio with tune and seek on river (river31 kernel, booted from RAM), run ON THE PHONE.
# Two roles in one file:
#   daemon <kHz> [--max-minutes N]   run as root by the systemd unit river-radio: enables the FM
#       receiver with the init sequence of river-fm.py's listen mode, tunes <kHz>, then serves
#       line commands on /run/river-radio.sock (one at a time) until 'stop', a signal, an error
#       or the time limit (default and maximum 120 min); always disables the receiver on exit.
#       The FM machinery (Fm, cmd() with its WHITELIST/NEVER checks, must, station) is imported
#       from river-fm.py in the same folder. SET_ANTENNA (0x4C07) is never sent.
#   client, as the phone's user:
#       start <MHz> [--speaker] [--minutes N]   start the daemon unit, then the audio user unit
#                                               river-radio-audio (river-radio-audio.sh)
#       tune <MHz> | seek up|down | status      one request each, prints one line
#       stop                                    stop the audio unit first, then the daemon
# Socket protocol: one line per connection, 'tune <kHz>', 'seek up|down', 'status' or 'stop';
# the reply is one line, 'OK <text>' or 'ERR <text>'. Logs: /tmp/radio/daemon.txt, audio.txt.
import argparse, importlib.util, os, pwd, select, shlex, signal, socket, struct, subprocess, sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SOCK = '/run/river-radio.sock'
LOGDIR = '/tmp/radio'
UNIT, AUDIO_UNIT = 'river-radio', 'river-radio-audio'
PIN_ENV = 'RIVER_PIN'              # the phone's sudo PIN comes from the environment, never from git
SET_ANTENNA = 0x4C07
EV_TUNE, EV_SEARCH_DONE = 0x01, 0x12
SEEK_TIMEOUT = 20.0
MAX_MINUTES = 120


class FmError(Exception):
    pass


def load_fm(path=os.path.join(HERE, 'river-fm.py')):
    spec = importlib.util.spec_from_file_location('river_fm', path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def khz(text, mhz=False):
    """'97.7' (MHz) or '97700' (kHz) -> 97700; ValueError off 87.5-108 MHz or the 100 kHz grid."""
    try:
        f = round(float(text) * 1000) if mhz else int(text)
    except (ValueError, OverflowError):
        raise ValueError(f'bad frequency {text!r}')
    if not (87500 <= f <= 108000 and f % 100 == 0):
        raise ValueError(f'{text}: must be 87.5-108.0 MHz on a 100 kHz grid')
    return f


def describe(p):
    """GET_STATION_PARAM return params (after the status byte) as one short line."""
    if len(p) < 10:
        return f'short reply {p.hex(" ")}'
    s8 = lambda x: x - 256 if x > 127 else x
    freq = struct.unpack_from('<I', p, 0)[0]
    return (f'{freq / 1000:.1f} MHz  signal {s8(p[5])} dBm?  SINR {s8(p[9])}  '
            f'{"stereo" if p[6] else "mono"}{"  RDS" if p[7] else ""}')


class Radio:
    def __init__(self, rf, fm):
        self.rf, self.fm = rf, fm

    def send(self, opcode, params=b'', what='', timeout=3.0):
        if opcode == SET_ANTENNA:
            raise FmError('SET_ANTENNA is never sent by river-radio')
        r = self.fm.cmd(opcode, params, timeout)         # refuses non-whitelisted opcodes
        self.fm.events.clear()                          # cmd() has logged them already
        if not self.rf.must(self.fm, r, what):
            raise FmError(f'{what}: {r[0]} status {r[1]}')
        return r

    def init(self):                                     # as river-fm.py listen, without antenna
        self.send(0x4C01, what='enable receiver (sent once, no retry)', timeout=10.0)
        self.fm.read_events(1.0)
        self.send(0x4C05, bytes([0, 1]), 'mute: hard 0, soft 1')
        self.send(0x4C06, bytes([0, 1, 1, 1]), 'stereo auto')
        self.send(0x4C16, bytes([0x07]), 'event mask 0x07')
        r = self.send(0x4C03, what='get recv conf')
        self.rf.say('  recv conf', r[2].hex(' '))
        conf = bytes([0, 0, 0, 0]) + struct.pack('<II', 87500, 108000)
        self.send(0x4C04, conf, 'recv conf: 75 us, 200 kHz, RBDS, 87.5-108 MHz')

    def status(self):
        r = self.send(0x4C0A, what='station read')
        self.rf.say('  station:', self.rf.station(r[2]))
        return describe(r[2])

    def tune(self, f):
        self.send(0x5401, struct.pack('<I', f), f'tune {f} kHz')
        self.fm.read_events(2.0, until=EV_TUNE)
        return self.status()

    def seek(self, up):
        self.send(0x4C0E, bytes([0, 7, 0 if up else 1]), f'seek {"up" if up else "down"} (dwell 7)')
        ev = self.fm.read_events(SEEK_TIMEOUT, until=EV_SEARCH_DONE)
        if any(b[:1] == bytes([EV_SEARCH_DONE]) for b in ev):
            return self.status()
        self.rf.say(f'seek did not complete in {SEEK_TIMEOUT:g} s: cancel')
        self.send(0x4C11, what='cancel search')
        self.fm.read_events(2.0, until=EV_SEARCH_DONE)
        return 'seek timed out, cancelled; now ' + self.status()

    def handle(self, line):
        """One request line -> (reply, stop). FmError propagates (the daemon then stops)."""
        w = line.split()
        if w == ['status']:
            return 'OK ' + self.status(), False
        if w == ['stop']:
            return 'OK stopping', True
        if len(w) == 2 and w[0] == 'tune':
            try:
                f = khz(w[1])
            except ValueError as e:
                return f'ERR {e}', False
            return 'OK ' + self.tune(f), False
        if len(w) == 2 and w[0] == 'seek' and w[1] in ('up', 'down'):
            return 'OK ' + self.seek(w[1] == 'up'), False
        return 'ERR commands: tune <kHz> | seek up|down | status | stop', False


def bind_socket(path, uid):
    if os.path.lexists(path):
        probe = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            probe.connect(path)
            raise SystemExit(f'another river-radio daemon is serving {path}')
        except (ConnectionRefusedError, FileNotFoundError):
            raise SystemExit(f'stale {path}: a previous daemon was killed and the FM core may still be '
                             'on; reboot the phone (/run is cleared) before starting again')
        finally:
            probe.close()
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    old = os.umask(0o177)
    try:
        srv.bind(path)
    finally:
        os.umask(old)
    try:
        gid = pwd.getpwuid(uid).pw_gid
    except KeyError:
        gid = uid
    os.chown(path, -1, gid)
    os.chmod(path, 0o660)
    srv.listen(4)
    return srv


def recv_line(conn, limit=256):
    end = time.monotonic() + 2.0                        # one deadline for the whole line
    buf = b''
    try:
        while b'\n' not in buf and len(buf) < limit:
            conn.settimeout(max(0.01, end - time.monotonic()))
            b = conn.recv(limit)
            if not b:
                break
            buf += b
    except OSError:
        return None
    return buf.split(b'\n')[0].decode('ascii', 'replace').strip() if b'\n' in buf else None


def serve(radio, srv, deadline):
    rf, fm = radio.rf, radio.fm
    while True:
        left = deadline - time.monotonic()
        if left <= 0:
            rf.say('time limit reached: stop')
            return 0
        r, _, _ = select.select([srv, fm.fd], [], [], min(left, 5.0))
        if fm.fd in r:
            fm.read_events(0.05)                        # events between commands: logged, dropped
        if srv not in r:
            continue
        conn, _ = srv.accept()
        with conn:
            line = recv_line(conn)
            if line is None:
                continue
            rf.say('request:', line)
            try:
                reply, stop = radio.handle(line)
            except FmError as e:
                reply, stop = f'ERR fm: {e}', None
            rf.say('reply:', reply)
            try:
                conn.sendall(reply.encode() + b'\n')
            except OSError as e:
                rf.say('client gone:', e)
        if stop is None:
            rf.say('FM command failed: stop')
            return 1
        if stop:
            return 0


def run_daemon(rf, start_khz, sock_path=SOCK, max_minutes=MAX_MINUTES, uid=10000):
    for sg in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):    # make finally run on a kill
        signal.signal(sg, lambda *a: sys.exit(143))
    srv = bind_socket(sock_path, uid)
    fm = None
    try:
        fm = rf.Fm()
        radio = Radio(rf, fm)
        radio.init()
        rf.say('start:', radio.tune(start_khz))
        rf.say(f'serving {sock_path} for at most {max_minutes:g} min')
        return serve(radio, srv, time.monotonic() + max_minutes * 60)
    except FmError as e:
        rf.say('FM error:', e)
        return 1
    finally:
        signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGTERM, signal.SIGHUP, signal.SIGINT})
        for sg in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
            signal.signal(sg, signal.SIG_IGN)
        srv.close()
        try:
            os.unlink(sock_path)
        except OSError:
            pass
        if fm is not None:
            try:
                rf.must(fm, fm.cmd(0x4C02, timeout=10.0), 'disable receiver')
            except OSError as e:
                rf.say('disable receiver failed (endpoint gone?):', e)
            fm.close()


# ---- client ----

def request(line, timeout=45.0):
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.connect(SOCK)
        s.sendall(line.encode() + b'\n')
        buf = b''
        while b'\n' not in buf:
            b = s.recv(512)
            if not b:
                break
            buf += b
    except OSError:
        return None
    finally:
        s.close()
    return buf.decode('ascii', 'replace').strip() or None


def pin():
    v = os.environ.get(PIN_ENV, '')
    if not v:
        print(f'{PIN_ENV} is not set: export {PIN_ENV}=<the phone\'s sudo PIN> first', file=sys.stderr)
    return v


def sudo(args):
    p_ = pin()
    if not p_:
        return 1
    return subprocess.run(['sudo', '-S', '-p', '', *args], input=p_ + '\n', text=True,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode


def active(unit, user=False):
    return subprocess.run(['systemctl', *(['--user'] if user else []), 'is-active', '-q', unit]
                          ).returncode == 0


def tail(path, n=5):
    try:
        with open(path) as f:
            return [l.rstrip() for l in f.readlines()[-n:]]
    except OSError:
        return []


def start(mhz, speaker, minutes):
    f = khz(mhz, mhz=True)
    if not 1 <= minutes <= MAX_MINUTES:
        raise ValueError(f'--minutes 1..{MAX_MINUTES}')
    if request('status', timeout=5.0) is not None or active(UNIT):
        print('the radio is already running (river-radio.py stop first)'); return 1
    os.makedirs(LOGDIR, exist_ok=True)
    st = os.lstat(LOGDIR)
    import stat as _st
    if _st.S_ISLNK(st.st_mode) or st.st_uid != os.getuid():
        print(f'{LOGDIR} is a symlink or not owned by you: refusing'); return 1
    for n in ('daemon.txt', 'audio.txt'):
        p_ = os.path.join(LOGDIR, n)
        if os.path.islink(p_):
            print(f'{p_} is a symlink: refusing'); return 1
    log, alog = os.path.join(LOGDIR, 'daemon.txt'), os.path.join(LOGDIR, 'audio.txt')
    q = shlex.quote
    inner = (f'exec python3 -I {q(os.path.join(HERE, "river-radio.py"))} daemon {f} '
             f'--max-minutes {minutes} --uid {os.getuid()} > {q(log)} 2>&1')
    sudo(['systemctl', 'reset-failed', UNIT])
    if sudo(['systemd-run', '-q', '--collect', f'--unit={UNIT}', '-p', f'RuntimeMaxSec={minutes * 60 + 60}',
             '-p', 'SuccessExitStatus=143', '-p', 'UnsetEnvironment=FM_ANTENNA',
             '--setenv=PYTHONUNBUFFERED=1', 'sh', '-c', inner]):
        print('could not start the river-radio unit (sudo/systemd-run failed)'); return 1
    reply, end = None, time.monotonic() + 20
    while reply is None and time.monotonic() < end:
        time.sleep(0.5)
        reply = request('status', timeout=15.0)
        if reply is None and not active(UNIT):
            break
    if not reply or not reply.startswith('OK '):
        print('FM daemon did not come up:', reply or ''); print(*tail(log), sep='\n')
        stop(); return 1
    print(reply[3:])
    open(alog, 'w').close()                         # no stale ' live: ' from the last run
    subprocess.run(['systemctl', '--user', 'reset-failed', AUDIO_UNIT], stderr=subprocess.DEVNULL)
    rc = subprocess.run(['systemd-run', '--user', '-q', '--collect', f'--unit={AUDIO_UNIT}',
                         '-p', f'RuntimeMaxSec={minutes * 60 + 60}', '-p', 'KillMode=mixed',
                         '-p', f'ExecStopPost=/bin/sh {os.path.join(HERE, "river-radio-post.sh")}',
                         f'--setenv=FM_OUT={"speaker" if speaker else "headphones"}',
                         f'--setenv={PIN_ENV}',          # value taken from this environment
                         '/bin/sh', os.path.join(HERE, 'river-radio-audio.sh')]).returncode
    end = time.monotonic() + 15
    while rc == 0 and time.monotonic() < end:
        if any(' live: ' in l for l in tail(alog, 50)):
            print(f'playing to the {"loudspeaker" if speaker else "earphones"}; '
                  f'stops by itself after {minutes} min'); return 0
        if not active(AUDIO_UNIT, user=True):
            break
        time.sleep(0.5)
    print('audio did not start:'); print(*tail(alog), sep='\n')
    stop(); return 1


def stop():
    was = active(UNIT) or active(AUDIO_UNIT, user=True) or os.path.lexists(SOCK)
    log = os.path.join(LOGDIR, 'daemon.txt')
    n0 = len(tail(log, 10 ** 6))
    subprocess.run(['systemctl', '--user', 'stop', AUDIO_UNIT], stderr=subprocess.DEVNULL)
    request('stop')
    end = time.monotonic() + 20
    while active(UNIT) and time.monotonic() < end:
        time.sleep(0.5)
    if active(UNIT):
        sudo(['systemctl', 'stop', UNIT])               # SIGTERM: the daemon's finally runs
    if not was:
        print('the radio was not running'); return 0
    last = [l for l in tail(log, 10 ** 6)[n0:] if 'disable receiver' in l]
    print('radio stopped;', last[-1].strip() if last else 'no new receiver-off line in the log')
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(description='FM radio on river (river31 kernel only)')
    sub = p.add_subparsers(dest='cmd', required=True)
    d = sub.add_parser('daemon', help='root only, started by "start"')
    d.add_argument('khz', type=int)
    d.add_argument('--max-minutes', type=int, default=MAX_MINUTES)
    d.add_argument('--uid', type=int, default=10000, help='user allowed to use the socket')
    s = sub.add_parser('start')
    s.add_argument('mhz')
    s.add_argument('--speaker', action='store_true')
    s.add_argument('--minutes', type=int, default=30)
    sub.add_parser('tune').add_argument('mhz')
    sub.add_parser('seek').add_argument('direction', choices=('up', 'down'))
    sub.add_parser('status')
    sub.add_parser('stop')
    a = p.parse_args(argv)
    os.environ.setdefault('XDG_RUNTIME_DIR', f'/run/user/{os.getuid()}')
    os.environ.setdefault('DBUS_SESSION_BUS_ADDRESS', f'unix:path=/run/user/{os.getuid()}/bus')
    try:
        if a.cmd == 'daemon':
            if os.geteuid() != 0:
                print('daemon: run as root'); return 2
            if not 1 <= a.max_minutes <= MAX_MINUTES:
                print(f'--max-minutes 1..{MAX_MINUTES}'); return 2
            return run_daemon(load_fm(), khz(str(a.khz)), SOCK, a.max_minutes, a.uid)
        if os.geteuid() == 0 and a.cmd in ('start', 'stop'):
            print('run as the phone user, not root'); return 2
        if a.cmd == 'start':
            if not pin():
                return 2
            try:
                return start(a.mhz, a.speaker, a.minutes)
            except KeyboardInterrupt:
                print('interrupted: stopping'); stop(); return 130
        if a.cmd == 'stop':
            return stop()
        line = {'tune': lambda: f'tune {khz(a.mhz, mhz=True)}',
                'seek': lambda: f'seek {a.direction}', 'status': lambda: 'status'}[a.cmd]()
    except ValueError as e:
        print(e); return 2
    reply = request(line)
    if reply is None:
        print('the radio is not running (river-radio.py start <MHz>)'); return 1
    print(reply[3:] if reply.startswith('OK ') else reply)
    return 0 if reply.startswith('OK ') else 1


if __name__ == '__main__':
    sys.exit(main())
