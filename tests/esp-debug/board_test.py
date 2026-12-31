#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""esp-debug on a real board that runs companion/tbeam ("river").

board_test.py BOARD PROGRAM.elf     BOARD: the end of its serial number. Restarts the board once, writes nothing to it
"""
import os, pty, re, select, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
TOOL = os.environ.get("ESP_TOOL") or str(ROOT / "apps/esp-debug/esp-debug")
board, elf = sys.argv[1:]
bad = 0


def say(ok, what, more=""):
    global bad
    bad += not ok
    print("ok  " if ok else "FAIL", what, more if not ok else "", flush=True)


def gdb(commands, *args):
    with tempfile.NamedTemporaryFile("w", suffix=".gdb") as f:
        f.write(commands)
        f.flush()
        # "timeout" ends the tool softly, so that it cleans up; Python's own would kill it
        r = subprocess.run(["timeout", "20", TOOL, "run", "-b", board, *args, "-x", f.name, elf], capture_output=True, text=True, timeout=30)
    return r.stdout + r.stderr + ("\nTOO LONG" if r.returncode == 124 else "")


def uptime():
    """Seconds since the board's start, from its own lines."""
    tty = [l.split()[1] for l in subprocess.run([TOOL, "list"], capture_output=True, text=True).stdout.splitlines() if l.split()[0].endswith(board)][0]
    fd = os.open(tty, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
    subprocess.run(["stty", "-F", tty, "115200", "raw", "-echo", "-hupcl"])
    # The first line may be an old one that nobody has read: two seconds of lines, and the last one counts
    end, data = time.time() + 2.3, b""
    while time.time() < end:
        if select.select([fd], [], [], 0.3)[0]:
            data += os.read(fd, 4096)
    m = re.findall(rb"\$S,up=(\d+),", data)
    os.close(fd)
    return int(m[-1]) / 1000 if m else -1


def left():
    return subprocess.run(["pgrep", "-f", "openocd.*303a"], capture_output=True, text=True).stdout.split()


a, t = uptime(), time.time()
say(a > 0, "the board talks", a)
r = subprocess.run([TOOL, "check", "-b", board], capture_output=True, text=True)
say(r.returncode == 0, "check", r.stderr)

out = gdb("bt 1\n")
say(re.search(r"#0 .* at .*\.[cS]:\d+", out), "stopped where it runs, with the source line", out[-500:])

out = gdb("break main.c:96\ncontinue\nbt 3\nstepi\nstepi\nframe\nnext\nframe\nnext\nframe\ncontinue\nbt 1\n")
say(len(re.findall(r"hit (?:Hardware )?[Bb]reakpoint 1|Breakpoint 1, say", out)) >= 2, "a breakpoint on the first core, twice", out[-900:])
say(re.search(r"#1 .*app_main .*main\.c:\d+", out), "knows the caller", out[-900:])
frames = re.findall(r"^#0 +(?:0x\w+ in )?(\w+) .*main\.c:(\d+)", out, re.M)
# The second "next" goes over another call of say and stops at the breakpoint in it: that is right
say(len(frames) >= 4 and [f for f, _ in frames[:3]] == ["say", "say", "app_main"] and {f for f, _ in frames} == {"say", "app_main"}, "steps by instruction and by line, in its own task", (frames, out[-900:]))
out = gdb("info threads\n")
say(all(f'"{n}"' in out for n in ("main", "usb", "IDLE0")), "lists the tasks by name", out[-900:])

out = gdb("break usb_task\ninfo breakpoints\ndelete\nbreak main.c:216\ncontinue\nbt 2\n")
say(re.search(r"usb_task .*main\.c:\d+", out), "a breakpoint on the second core", out[-900:])

b = uptime()
say(b > a and abs((b - a) - (time.time() - t)) < 15, "all that without a restart", (a, b, time.time() - t))

# As a person does it: continue, Ctrl-C, look, quit
pid, fd = pty.fork()
if pid == 0:
    os.execv(TOOL, [TOOL, "run", "-b", board, elf])
seen = ""


def wait(what, seconds=15):
    global seen
    end = time.time() + seconds
    while time.time() < end:
        if select.select([fd], [], [], 0.2)[0]:
            try:
                seen += os.read(fd, 4096).decode(errors="replace")
            except OSError:
                break
        if re.search(what, seen):
            seen = ""
            return True
    return False


ok = wait(r"\(gdb\) ")
os.write(fd, b"continue\n")
ok = wait("Continuing") and ok
time.sleep(1)
os.write(fd, b"\x03")
ok = wait(r"(SIGINT|SIGTRAP|received signal|stopped)[\s\S]*\(gdb\) ") and ok
os.write(fd, b"info registers pc\n")
ok = wait(r"pc +0x4[\s\S]*\(gdb\) ") and ok
os.write(fd, b"quit\n")
wait("neverseen", 3)
os.waitpid(pid, 0)
say(ok, "Ctrl-C stops the program, not the tools", seen[-600:])
c = uptime()
say(c > b, "after quit the program runs on, not restarted", (b, c))

out = gdb("bt 1\n", "-r")
say(re.search(r"breakpoint 1, app_main", out), "-r: restarted and stopped at app_main", out[-900:])
d = uptime()
say(0 < d < 8, "it was a real restart, and the program starts normally", (c, d))
time.sleep(0.5)
say(not left(), "nothing is left running", left())
print("passed" if not bad else f"{bad} FAILED")
sys.exit(bool(bad))
