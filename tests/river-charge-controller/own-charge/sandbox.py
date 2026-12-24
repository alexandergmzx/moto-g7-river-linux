#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Where the tests of this kit run: a namespace without network, sound devices or the session's sockets.

  enter()   starts the calling program again inside bwrap. There it cannot reach a phone or make a sound: the real
            tools named here and the kit's alarm.sh cannot be opened, and /run, /tmp and /dev are private.
            All processes live in one PID namespace, so they end with the runner, also when it is killed.
  check()   refuses to go on anywhere else.
  end(root) kills every process of one made-up phone, also those with a session of their own, and checks that none is left.

This is the only test file that names sound tools. Nothing here runs one.
"""
import os
from pathlib import Path
import shutil
import signal
import sys
import time

REPO = Path(__file__).resolve().parents[3]
ALARM = REPO / "build/river-charge-own/alarm.sh"
SOUND = ("paplay aplay arecord pw-play pw-cat pacat parec ffplay mpv vlc cvlc mplayer play sox spd-say espeak espeak-ng festival pactl pacmd wpctl "
         "amixer alsactl speaker-test notify-send canberra-gtk-play beep zenity pulseaudio pipewire").split()
CONTACT = "dbus-send gdbus busctl qdbus ssh scp sftp rsync ping adb fastboot sudo su systemctl systemd-run reboot insmod rmmod modprobe".split()


def enter():
    if os.environ.get("RIVER_SANDBOX"):
        return check()
    if not shutil.which("bwrap"):
        sys.exit("REFUSED: these tests run only inside bwrap")
    hide = {os.path.realpath(p) for t in (*SOUND, *CONTACT) for d in os.environ["PATH"].split(":") + ["/usr/bin", "/usr/sbin"]
            if os.path.exists(p := f"{d}/{t}") and not os.path.realpath(p).endswith("/busybox")} | {str(ALARM)}
    args = ["bwrap", "--die-with-parent", "--unshare-pid", "--unshare-net", "--unshare-ipc", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc",
            "--tmpfs", "/run", "--tmpfs", "/tmp", "--tmpfs", "/dev/shm", "--chdir", "/tmp"]
    for p in sorted(hide):
        args += ["--ro-bind", "/dev/null", p]
    for name in ("DBUS_SESSION_BUS_ADDRESS", "DISPLAY", "WAYLAND_DISPLAY", "SSH_AUTH_SOCK", "PULSE_COOKIE"):
        args += ["--unsetenv", name]
    for name, value in {"RIVER_SANDBOX": "1", "PULSE_SERVER": "/dev/shm/nowhere/pulse", "PIPEWIRE_REMOTE": "/dev/shm/nowhere/pipewire",
                        "XDG_RUNTIME_DIR": "/dev/shm/nowhere", "TMPDIR": "/dev/shm", "HOME": "/dev/shm", "PATH": "/usr/bin:/bin"}.items():
        args += ["--setenv", name, value]
    sys.stdout.flush()
    os.execvp("bwrap", [*args, "--", sys.executable, "-B", os.path.realpath(sys.argv[0]), *sys.argv[1:]])


def check():
    assert os.environ.get("RIVER_SANDBOX") == "1" and not os.listdir("/run") and not os.path.exists("/dev/snd"), "not in the sandbox"
    assert [x.split(":")[0].strip() for x in Path("/proc/net/dev").read_text().splitlines()[2:]] == ["lo"], "there is a network"
    assert not os.path.exists(os.environ["XDG_RUNTIME_DIR"]) and not os.path.exists(os.environ["PULSE_SERVER"])
    for name in (*SOUND, *CONTACT):
        p = shutil.which(name, path="/usr/bin:/bin:/usr/sbin")
        assert p is None or os.path.realpath(p).endswith("/busybox"), f"{p} can run"
    try:
        ALARM.read_bytes()
    except PermissionError:
        return
    raise AssertionError("alarm.sh can be read")


def members(root):
    mark = f"RIVER_ROOT={root}\0".encode()
    for p in Path("/proc").glob("[0-9]*"):
        try:
            if int(p.name) != os.getpid() and mark in (p / "environ").read_bytes() + b"\0" and (p / "stat").read_text().rsplit(")", 1)[1].split()[0] != "Z":
                yield int(p.name)
        except (OSError, IndexError):
            pass


def end(root):
    for _ in range(100):
        left = list(members(root))
        if not left:
            return
        for pid in left:
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        time.sleep(0.05)
    raise AssertionError(f"processes left: {left}")
