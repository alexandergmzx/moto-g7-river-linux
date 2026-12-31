#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""river-doze in a made-up world: its clock moves only when the program waits or sleeps. Events are (second, name, value)."""
import json, os, shutil, subprocess, tempfile, unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parents[2] / "devices/river/fixes/doze/river-doze"
SHELL = ["sh"]      # not "busybox sh": that one has its own sleep and pgrep and would not take ours
# One program plays all the others; the name it is called by says which
WORLD = r'''#!/usr/bin/python3 -IS
import json, os, signal, sys, time
R = os.environ["RIVER_ROOT"]
if os.path.basename(sys.argv[0]) == "systemd-inhibit":      # a process of its own, as in life: the blocker holds while it lives
    def end(*a): os.unlink(R + "/blocker"); os._exit(0)
    signal.signal(signal.SIGTERM, end); open(R + "/blocker", "w").close()
    while True: time.sleep(9)
F = R + "/world.json"; w = json.load(open(F)); me = os.path.basename(sys.argv[0]); a = sys.argv[1:]
def write(p, v):
    with open(R + p, "w") as f: f.write(str(v))
def until(t, asleep):
    """as life goes on, the page gives a sign of life every 20 s, but only while River is awake"""
    a = w["t"]; r = forward(t, asleep)
    if not asleep and w["open"] and w["conn"]:
        w["page"] += w["t"] - a
        while w["page"] >= 20: w["page"] -= 20; w["sent"] += 78; w["bytes"] += 80
def forward(t, asleep):
    """moves the clock to t, or only to the first event that ends a sleep"""
    while w["ev"] and w["ev"][0][0] <= t:
        at, name, v = w["ev"].pop(0); w["t"] = max(w["t"], at)
        if name in ("wa", "packet"):
            if name == "wa": w["bytes"] += v
            if asleep: return
        elif name == "light": write("/sys/class/backlight/x/bl_power", v)
        elif name == "cable": write("/sys/kernel/debug/regmap/0-02/registers", "\n".join("%04x: %02x" % (i, (0x10 if v else 0) if i == 0x1310 else 0) for i in range(0x1311)) + "\n")
        elif name == "volt": write("/sys/class/power_supply/qcom-qg/voltage_now", v)
        else: w[name] = v
        if asleep and name in ("light", "cable"): return
    w["t"] = max(w["t"], t)
rc = 0
if me == "sleep": until(w["t"] + float(a[0]), False)
elif me == "freeze":
    w["log"].append(["sleep", w["t"], bool(w["armed"]) and os.path.exists(R + "/blocker")])
    if w.get("refuse"): rc = 1
    else: until(w["t"] + (w["alarm"] or 99999), True); w["log"].append(["wake", w["t"]])
elif me == "rtcwake": w["alarm"] = 0 if "disable" in a else int(a[-1])
elif me == "iw":
    if a == ["dev"]: print("phy#0\n\tInterface wlan0")
    else: rc = w.get("iw_rc", 0); w["armed"] = a[3] == "enable" and not rc
elif me == "pgrep":
    if w["open"]: print(41); print(42)
    else: rc = 1
elif me == "su": w["dear"] = w.get("dear", 0) + 1; print("1\tx\tmodule\ts16le\t" + ("RUNNING" if w["sound"] else "SUSPENDED")); rc = w.get("su_rc", 0)
elif me == "ss":
    if "-tnH" in a: print("0 0 ip:22 ip:5" if w["ssh"] else "", end="\n" if w["ssh"] else "")
    else:
        print('0 0 ip:5 ip:443 users:(("firefox-esr",pid=77,fd=3))\n\t cubic bytes_sent:5 bytes_received:%d' % (w["t"] * 9))      # the normal Firefox: not ours
        if w["conn"]: print('0 0 ip:4 ip:443 users:(("firefox-esr",pid=42,fd=3))\n\t cubic rto:204 bytes_sent:%d bytes_acked:5 bytes_received:%d segs_out:3' % (w["sent"], w["bytes"]))
elif me == "systemctl": w["normal"].append([w["t"], os.path.exists(R + "/blocker")])
elif me == "busctl": print('{"type":"a(ssssuu)","data":[[["sleep","user","user session inhibited","block-weak",10000,2596],["handle-power-key:handle-suspend-key","user","GNOME","block",10000,3],["sleep","NetworkManager","turn off networks","delay",0,2],["sleep","river-doze","WhatsApp waits","block",0,9]' + (',["%s","x","y","block",0,7]' % w["blocked"] if w["blocked"] else "") + "]]}"); rc = w.get("bus_rc", 0); until(w["t"] + 1, False)      # the questions take time
elif me == "id": print(10000)
write("/proc/uptime", "%.2f 1.0" % w["t"]); json.dump(w, open(F, "w"))
if w["t"] >= w["end"]: os.kill(os.getppid(), 15) if me != "freeze" else None
sys.exit(rc)
'''


class Doze(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.r = Path(d.name)
        for p in ("proc", "sys/power", "sys/class/backlight/x", "sys/class/power_supply/qcom-qg", "sys/class/net/wlan0", "sys/kernel/debug/regmap/0-02", "sys/module/wcn36xx/parameters", "run", "bin"):
            (self.r / p).mkdir(parents=True)
        for p, v in (("proc/uptime", "0.00 1"), ("sys/class/backlight/x/bl_power", 4), ("sys/class/power_supply/qcom-qg/voltage_now", 3900000), ("sys/class/net/wlan0/operstate", "up"), ("sys/module/wcn36xx/parameters/suspend_filter", 0)):
            (self.r / p).write_text(f"{v}\n")
        (self.r / "sys/kernel/debug/regmap/0-02/registers").write_text("".join("%04x: 00\n" % i for i in range(0x1311)))
        for n in ("sleep", "freeze", "rtcwake", "iw", "pgrep", "su", "ss", "busctl", "id", "systemctl", "systemd-inhibit"):
            (self.r / "bin" / n).write_text(WORLD)
            (self.r / "bin" / n).chmod(0o755)

    def live(self, seconds, events=(), **world):
        w = dict(t=0.0, end=seconds, ev=sorted(events), alarm=0, armed=False, open=1, sound=0, ssh=0, blocked="", bytes=1000, sent=500, conn=1, page=0.0, normal=[], log=[]) | world
        (self.r / "world.json").write_text(json.dumps(w))
        p = subprocess.run([*SHELL, TOOL], env={**os.environ, "RIVER_ROOT": str(self.r), "PATH": f"{self.r}/bin:/usr/bin:/bin", "FREEZE": str(self.r / "bin/freeze")}, capture_output=True, text=True, timeout=110)
        self.w = json.loads((self.r / "world.json").read_text())
        self.sleeps = [(a[1], b[1]) for a, b in zip(self.w["log"], self.w["log"][1:]) if a[0] == "sleep" and b[0] == "wake"]
        self.said = p.stdout + p.stderr
        # Whatever happened: afterwards nothing is armed
        self.assertFalse(self.w["armed"], self.said)
        self.assertFalse((self.r / "blocker").exists(), "a sleep blocker is left")
        self.assertEqual(self.w["alarm"], 0)
        self.assertEqual((self.r / "sys/module/wcn36xx/parameters/suspend_filter").read_text().strip(), "0")
        return sum(b - a for a, b in self.sleeps)

    @unittest.skipUnless(shutil.which("busybox"), "no BusyBox here")
    def test_grammar(self):
        self.assertEqual(subprocess.run(["busybox", "sh", "-n", TOOL]).returncode, 0)

    def test_still_night(self):
        asleep = self.live(1800)
        self.assertGreater(asleep, 1480, self.said)                     # of 30 minutes: the first one awake, and about 20 s for each sign of life
        self.assertGreaterEqual(self.sleeps[0][0], 60)                  # not before the screen was dark for a minute
        self.assertLessEqual(max(b - a for a, b in self.sleeps), 240)   # a sign of life every 4 minutes
        self.assertTrue(all(x[2] for x in self.w["log"] if x[0] == "sleep"))     # never without the wake over Wi-Fi and the blocker
        self.assertRegex((self.r / "run/river-doze/now").read_text(), r"whatsapp 0\b")     # signs of life are not messages

    def test_page_speaks_at_every_alarm(self):
        self.live(1800)
        long = [b for a, b in self.sleeps if b - a >= 237]
        self.assertGreater(len(long), 4)
        self.assertGreaterEqual((self.w["sent"] - 500) // 78, len(long) - 1)

    def test_what_comes_during_the_questions(self):
        for t in range(296, 306):       # a harmless packet wakes it at 300; the call comes at any moment after that
            with self.subTest(t):
                self.live(340, [(300, "packet", 0), (t + 0.5, "wa", 400)])
                after = [a for a, b in self.sleeps if a > t + 0.5]
                self.assertTrue(not after or after[0] >= t + 0.5 + 8, (t, self.sleeps))
                self.setUp()

    def test_closed_or_low_lets_the_normal_sleep_through(self):
        for event in ((300, "open", 0), (300, "volt", 3700000), (300, "conn", 0)):
            with self.subTest(event):
                self.live(1100, [event])
                self.assertFalse([a for a, b in self.sleeps if a > 310], self.sleeps)
                self.assertTrue(self.w["normal"], self.said)
                self.assertFalse(self.w["normal"][0][1], "the blocker was still held")
                self.assertGreaterEqual(self.w["normal"][0][0], 890)
                self.setUp()
        self.live(1100, [(300, "open", 0), (301, "cable", 1)])
        self.assertEqual(self.w["normal"], [])

    def test_other_packets_cost_little(self):
        asleep = self.live(1200, [(t, "packet", 0) for t in range(100, 1200, 20)])
        self.assertGreater(asleep, 850, self.said)

    def test_false_wakes_in_a_row(self):
        """calls of other devices every 8 s: short looks, and sound and blockers are asked for only now and then"""
        asleep = self.live(900, [(t, "packet", 0) for t in range(100, 900, 8)])
        self.assertGreater(asleep, 0.8 * (900 - 100), self.said)
        self.assertLess(self.w["dear"], 60 / 5 * 2 + 2 * (900 / 120 + 2), self.sleeps[:9])      # every 5 s in the first minute, two questions each

    def test_small_things_from_the_server(self):
        """its own sign of life, 24 bytes, and the answers to ours: no reason to stay up"""
        self.live(900, [(t + 0.5, "wa", 24) for t in range(150, 900, 30)])
        ups = [a - b for (_, b), (a, _) in zip(self.sleeps, self.sleeps[1:])]
        self.assertLessEqual(sorted(ups)[len(ups) // 2], 3, ups)
        self.assertRegex((self.r / "run/river-doze/now").read_text(), r"whatsapp 0\b")

    def test_what_changes_between_false_wakes(self):
        for event, late in (((301, "ssh", 1), 8), ((301, "conn", 0), 8), ((301, "sound", 1), 130), ((301, "blocked", "sleep"), 130)):
            with self.subTest(event):
                self.live(520, [(t, "packet", 0) for t in range(100, 520, 8)] + [event])
                self.assertFalse([a for a, b in self.sleeps if a > 301 + late], self.sleeps[-3:])
                self.assertTrue([a for a, b in self.sleeps if 200 < a < 300])
                self.setUp()

    def test_message_keeps_it_up(self):
        self.live(600, [(200, "wa", 300), (203, "wa", 500), (209, "wa", 90)])
        wake = [b for a, b in self.sleeps if b == 200]
        self.assertEqual(len(wake), 1, self.sleeps)
        following = [a for a, b in self.sleeps if a > 200][0]
        self.assertGreaterEqual(following, 209 + 8)                     # 8 s after the last of it
        self.assertLess(following, 230)          # a sign of life of its own may fall into the wait and lengthen it once
        self.assertRegex((self.r / "run/river-doze/now").read_text(), r"whatsapp 1\b")

    def test_call_lights_the_screen(self):
        self.live(900, [(300.5, "wa", 400), (302, "sound", 1), (305, "light", 0), (420, "sound", 0), (425, "light", 4)])
        self.assertIn(300.5, [b for a, b in self.sleeps])
        self.assertFalse([a for a, b in self.sleeps if 300.5 < a < 425 + 60], self.sleeps)     # awake in the call, and a minute after
        self.assertTrue([a for a, b in self.sleeps if a > 485])

    def test_reasons_to_stay_awake(self):
        for world in (dict(open=0), dict(conn=0), dict(sound=1), dict(ssh=1), dict(blocked="sleep"), dict(blocked="sleep:idle"), dict(blocked="idle:sleep"), dict(bus_rc=1), dict(su_rc=1), dict(iw_rc=1)):
            with self.subTest(world):
                self.assertEqual(self.live(130, **world), 0, self.said)
        for event in ((0, "light", 0), (0, "cable", 1), (0, "volt", 3700000)):
            with self.subTest(event):
                self.assertEqual(self.live(130, [event]), 0, self.said)
                self.setUp()

    def test_unreadable_is_a_no(self):
        for f in ("sys/kernel/debug/regmap/0-02/registers", "sys/class/power_supply/qcom-qg/voltage_now", "sys/class/backlight/x/bl_power", "sys/class/net/wlan0/operstate"):
            with self.subTest(f):
                (self.r / f).unlink()
                self.assertEqual(self.live(130), 0, self.said)
                self.setUp()

    def test_cable_in_the_middle(self):
        self.live(900, [(300, "cable", 1)])
        self.assertFalse([a for a, b in self.sleeps if a > 300], self.sleeps)

    def test_knocked_all_the_time(self):
        self.live(1000, [(t, "packet", 0) for t in range(60, 1000)])
        self.assertIn("woken too often", self.said)
        self.assertFalse([a for a, b in self.sleeps if 720 < a < 1000], self.sleeps[-5:])

    def test_kernel_refuses(self):
        self.live(900, refuse=1)
        self.assertIn("giving up", self.said)
        self.assertEqual(len([x for x in self.w["log"] if x[0] == "sleep"]), 5)


if __name__ == "__main__":
    unittest.main()
