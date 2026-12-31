#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Two real T-Beams on this computer: the robot's brain and its partner on the ground. No motors, hands-free.
  pair_test.py ROBOT REMOTE run MINUTES     wishes, answers, radio, record and the balancing loop all at once
  pair_test.py ROBOT REMOTE silent [N]      the ground's board says nothing; then River falls silent instead
  pair_test.py ROBOT REMOTE hang [N]        the robot's processor hangs: the guarded output must fall"""
import os
import re
import sys
import time

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from board_test import Host, value  # noqa: E402


def last(h, name, seconds=3):
    return h.wait("^%s," % name, seconds, time.monotonic())


def ready(robot, remote):
    robot.wait("^T,", 10)
    remote.ask("WISH,20,0,0", "^ACK,WISH")
    time.sleep(1.5)
    return robot.ask("ON", "^(ACK|NAK),ON")


def run(robot, remote, minutes):
    print("output:", ready(robot, remote))
    time.sleep(3)
    robot.ask("CLEAR", "^ACK,CLEAR")
    a0, b0, t = last(robot, "L"), last(remote, "L"), time.monotonic()
    s0 = last(robot, "S")
    while time.monotonic() - t < minutes * 60:
        time.sleep(min(60, max(1, minutes * 60 - (time.monotonic() - t))))
        for h in robot, remote:
            del h.got[:-50]
    a, b, w, s, x = last(robot, "L"), last(remote, "L"), last(robot, "T"), last(robot, "S"), last(robot, "A")
    wishes, answers = value(a, "heard") - value(a0, "heard"), value(b, "heard") - value(b0, "heard")
    lost_w, lost_a = value(a, "lost") - value(a0, "lost"), value(b, "lost") - value(b0, "lost")
    print("%.1f minutes: wishes heard %d, lost %d (%.2f %%); answers heard %d, lost %d" % (
        minutes, wishes, lost_w, 100 * lost_w / max(1, wishes + lost_w), answers, lost_a))
    print("there and back: %.1f ms on average, %.1f at worst; over 20 ms %d, over 50 ms %d; signal %d dBm" % (
        value(b, "avg") / 1000, value(b, "max") / 1000, value(b, "late20"), value(b, "late50"), value(b, "rssi")))
    print("loop: %d steps, %d missed, latest %.2f ms, over 0.5/1/2 ms: %d/%d/%d, work at most %.2f ms, bad readings %d" % (
        value(w, "steps"), value(w, "missed"), value(w, "late") / 1000, value(w, "over500"), value(w, "over1000"), value(w, "over2000"),
        value(w, "work") / 1000, value(w, "badread")))
    print("output %d, stops %d, holds %d, angle %.2f, radio packets %d, record errors %d, longest erase %d ms" % (
        value(s, "out"), value(s, "stops") - value(s0, "stops"), value(a, "holds") - value(a0, "holds"), value(w, "angle"), value(x, "sent"),
        value(x, "recfail"), value(x, "erase")))
    return value(w, "over2000") == 0 and value(w, "missed") == 0 and value(s, "out") == 1 and value(a, "holds") == value(a0, "holds")


def silent(robot, remote, n):
    ok = 0
    ready(robot, remote)
    for how in "radio", "River":
        for i in range(n):
            remote.ask("WISH,20,0,0", "^ACK,WISH")
            time.sleep(1)
            went = value(last(robot, "L"), "go") == 1
            t = time.monotonic()
            if how == "radio":
                remote.n.send("MUTE,1500")
            else:
                remote.on = False
            m = robot.wait("^HOLD,", 3, t)
            at = next((x for x, b in robot.got if x >= t and b == m), 0)
            ms = (at - t) * 1000 - int(m.split(",")[2]) if m else -1    # the line says how old its news is
            time.sleep(.5)
            s = last(robot, "S")
            remote.on = True
            time.sleep(1.5)
            # After a gap in the radio it goes on: River never stopped wishing. After River's own silence it must
            # wait for a new wish.
            back = value(last(robot, "L"), "go") == 1
            good = went and m and ms < 500 and value(s, "out") == 1 and back == (how == "radio")
            ok += bool(good)
            print("%s silent %2d: hold after %d ms, output still %d, goes on by itself: %s %s" % (
                how, i + 1, ms, value(s, "out"), bool(back), "ok" if good else "WRONG"), flush=True)
    return ok == 2 * n


def hang(robot, remote, n):
    ok = 0
    for i in range(n):
        on = ready(robot, remote)
        t = time.monotonic()
        robot.n.send("HANG,cpu")
        time.sleep(.5)
        hello = robot.wait("^HELLO", 15, t)
        good = on == "ACK,ON" and value(hello, "wasout") == 1 and 0 < value(hello, "fell") <= 40
        ok += bool(good)
        print("hang %2d: %s, output off %d ms after the last step %s" % (i + 1, on, value(hello, "fell"), "ok" if good else "WRONG"), flush=True)
    return ok == n


if __name__ == "__main__":
    robot, remote = Host(os.path.realpath(sys.argv[1]), beats=False), Host(os.path.realpath(sys.argv[2]))
    what, n = sys.argv[3], float(sys.argv[4]) if len(sys.argv) > 4 else 20
    r = {"run": lambda: run(robot, remote, n), "silent": lambda: silent(robot, remote, int(n)), "hang": lambda: hang(robot, remote, int(n))}[what]()
    robot.close()
    remote.close()
    print("PASS" if r else "FAIL")
    sys.exit(not r)
