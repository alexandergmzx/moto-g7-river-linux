#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Deterministic UAPI and process tests. No radio devices or sound server."""
import contextlib
import ctypes
import errno
import io
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

fm = runpy.run_path(str(Path(__file__).resolve().parents[2] / 'scripts/fm-radio'))
ns = fm['main'].__globals__


class Receiver(unittest.TestCase):
    def setUp(self):
        self.cap = [0] * 26
        self.cap[21:23] = [0x80000000, 0x50500]
        self.tuner = [0] * 21
        self.tuner[9:13] = [1, 0x109, 1400000, 1726400]
        self.calls = []
        self.patch = patch.dict(ns, call=self.call)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def call(self, fd, op, *fields):
        self.calls.append((op, fields))
        if op == fm['BAND']:
            if fields[-1]:
                raise OSError(errno.EINVAL, 'end')
            return [0, 1, 0, 1, 1400000, 1726400, 4]
        return {0: self.cap, 29: self.tuner, 27: [0, 1], 56: [0, 1, 1716800]}.get(op)

    def radio(self):
        return fm['Radio'](17)

    def test_units(self):
        for flags, num in [(1, 1716800), (4096, 107300000), (0, 1717)]:
            self.tuner[10:13] = [flags, 1, 200000000]
            self.radio().tune('107.3')
            self.assertEqual(self.calls[-1], (57, (0, 1, num)))

    def test_bounds(self):
        self.tuner[10] |= 0x400
        r = self.radio()
        for val in ['87.4', '108', 'NaN', 'Infinity']:
            with self.assertRaises(ValueError):
                r.tune(val)
        self.assertFalse(any(n == 57 for n, _ in self.calls))

    def test_capabilities(self):
        self.cap[22] = 0x50000
        r = self.radio()
        self.assertFalse(r.has_rds())
        with self.assertRaises(ValueError):
            r.seek('up')
        self.cap[22] = 0
        with self.assertRaises(ValueError):
            self.radio()

    def test_seek(self):
        for flags, wrap in [(8, True), (4, False)]:
            self.tuner[10] = flags
            self.radio().seek('down')
            self.assertEqual(self.calls[-1], (82, (0, 1, False, wrap)))

    def test_rds(self):
        poll = Mock()
        poll.poll.side_effect = [[(17, 1)], []]
        with patch('select.poll', return_value=poll), patch('os.set_blocking'), \
                patch('os.read', return_value=bytes([52, 18, 68])), \
                contextlib.redirect_stdout(io.StringIO()) as output:
            self.radio().rds(1)
        self.assertIn('block=4 data=1234 flags=44', output.getvalue())

    def test_read_firmware_text_control(self):
        def ioctl(fd, opcode, data):
            self.assertEqual(opcode, fm['GET_EXT_CONTROLS'])
            request = fm['ExtControls'].from_buffer(data)
            control = request.controls.contents
            self.assertEqual(request.count, 1)
            self.assertEqual(control.id, fm['RDS_TEXT_CONTROLS']['PS'])
            ctypes.memmove(control.value.string, b'TEST\x1bFM\x00', 8)

        with patch('fcntl.ioctl', side_effect=ioctl):
            self.assertEqual(fm['read_text_control'](17, fm['RDS_TEXT_CONTROLS']['PS']),
                             'TEST FM')

    def test_rds_text_deduplicates_firmware_output(self):
        self.tuner[10] |= 0x200
        radio = self.radio()
        with patch.dict(ns, read_text_control=Mock(side_effect=['TEST FM', '', 'TEST FM', 'A song'])), \
                patch('time.monotonic', side_effect=[0, 0, 0, 0.5, 0.5, 1]), \
                patch('time.sleep'), patch('os.set_blocking') as blocking, \
                patch('os.read', side_effect=[BlockingIOError(), bytes(12)]) as read, \
                contextlib.redirect_stdout(io.StringIO()) as output:
            fm['rds_text'](radio, 1)
        self.assertEqual(output.getvalue().splitlines(), ['PS: TEST FM', 'RadioText: A song'])
        blocking.assert_called_once_with(radio.fd, False)
        self.assertEqual(read.call_count, 2)

    def test_no_signal(self):
        with patch('select.poll') as poll, patch('os.set_blocking'):
            poll.return_value.poll.return_value = []
            with self.assertRaises(TimeoutError):
                self.radio().rds(1)

    def disconnected(self):
        fd, writer = os.pipe()
        self.addCleanup(os.close, fd)
        os.close(writer)
        return fm['Radio'](fd)

    def test_rds_hangup(self):
        with self.assertRaisesRegex(OSError, 'RDS receiver stopped'):
            self.disconnected().rds(1)

    def test_listen_disconnect_stops_audio(self):
        def gone(fd, op, *args):
            if op == fm['SET_CTRL'] and args[-1] == 1:
                raise OSError(errno.ENODEV, 'gone during mute restore')
            return self.call(fd, op, *args)

        player = Mock()
        player.poll.return_value = None
        with patch.dict(ns, call=gone), patch('subprocess.Popen', return_value=player):
            with self.assertRaisesRegex(OSError, 'receiver disconnected'):
                fm['listen'](self.disconnected(), fm['profile']('river'), 1)
        player.terminate.assert_called_once()
        player.wait.assert_called_once()

    def test_restore_error_after_clean_exit(self):
        with patch.dict(ns, call=Mock(side_effect=[[0, 1], None,
                                                   OSError(errno.ENODEV, 'gone')])):
            with self.assertRaisesRegex(OSError, 'gone'):
                with fm['unmuted'](17):
                    pass

    def test_restore_mute(self):
        with self.assertRaises(OSError), fm['unmuted'](17):
            raise OSError('disconnect')
        self.assertEqual([args[-1] for op, args in self.calls if op == 28], [0, 1])

    def test_routes(self):
        for mode, player in [('alsa', 'aplay'), ('pulse', 'paplay')]:
            cfg = dict(route=mode, capture='hw:1,0', playback='sink')
            source, sink = fm['audio_commands'](cfg)
            self.assertEqual((source[0], sink[0]), ('arecord', player))
            self.assertIn('hw:1,0', source)
            self.assertIn('sink', sink)

    def test_river_output(self):
        for name, output in [('river', 'headphones'), ('river-speaker', 'speaker')]:
            child = Mock()
            child.poll.return_value = 1
            with patch('subprocess.Popen', return_value=child) as launch:
                with self.assertRaises(OSError):
                    fm['listen'](self.radio(), fm['profile'](name), 1)
            self.assertEqual(launch.call_args.kwargs['env']['FM_OUT'], output)
            child.wait.assert_called_once()

    def test_partial_start(self):
        source = Mock()
        source.poll.return_value = None
        with patch('subprocess.Popen', side_effect=[source, OSError('missing player')]):
            with self.assertRaises(OSError):
                fm['listen'](self.radio(), dict(route='alsa', capture='in', playback='out'), 1)
        source.stdout.close.assert_called_once()
        source.terminate.assert_called_once()
        source.wait.assert_called_once()

    @unittest.skipUnless(shutil.which('cc') and Path('/usr/include/linux/videodev2.h').exists(),
                         'needs a C compiler and Linux headers')
    def test_linux_abi(self):
        names = 'QUERYCAP G_CTRL S_CTRL G_TUNER G_FREQUENCY S_FREQUENCY S_HW_FREQ_SEEK ENUM_FREQ_BANDS'
        src = '#include <stdio.h>\n#include <linux/videodev2.h>\nint main(void){\n'
        src += ''.join('printf("%lu ", (unsigned long)VIDIOC_' + n + ');\n' for n in names.split())
        src += 'printf("%lu", (unsigned long)VIDIOC_G_EXT_CTRLS);\n'
        with tempfile.TemporaryDirectory() as tmp:
            exe = tmp + '/abi'
            subprocess.run(['cc', '-x', 'c', '-', '-o', exe], input=src+'}', text=True, check=True)
            actual = list(map(int, subprocess.check_output([exe]).split()))
        self.assertEqual(actual, [fm['request'](op) for op in fm['SIZES']] + [fm['GET_EXT_CONTROLS']])


if __name__ == '__main__':
    unittest.main()
