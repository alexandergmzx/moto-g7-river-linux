#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Builds build/riverX18-wall, the automatic charge that also takes wall chargers, from the installed set build/riverX18-92.
Every change against that set is in this file; a set that is not the recorded one is refused. Record: devices/river/approvals/riverX18-wall.md."""
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
FROM, TO = ROOT / "build/riverX18-92", ROOT / "build/riverX18-wall"
DRIVER = ROOT / "build/riverX18-steps/qcom_smbx.ko"          # the driver with current steps, which ran at the Dell on 2026-12-31
DRIVER_SUM = "efd1206f3ce0dcc8fb1302e728d109f44a92384985ece4c6af20a51f2bdd81e9"
OLD_DRIVER_SUM = "5889827184ac829fc98b69698e3f47b977e15a1dd118071830e5b1a94916e236"


def swap(text, *pairs):
    for a, b in pairs:
        assert text.count(a) == 1, (text.count(a), a)
        text = text.replace(a, b)
    return text


def controller(text):
    return swap(text,
        ('"""Charge river\'s battery from a PC USB port by itself, up to about 92 % or about 75 %.\n',
         '"""Charge river\'s battery from a PC USB port or a 5 V wall charger by itself, up to about 92 % or about 75 %.\n'),
        ("Design: docs/research/river-charge-controller-design.md; 92 %: devices/river/approvals/riverX18-92.md.\n",
         "Design: docs/research/river-charge-controller-design.md; 92 %: devices/river/approvals/riverX18-92.md; wall chargers:\n"
         "devices/river/approvals/riverX18-wall.md. A PC gives 300 mA. A wall charger with the Type-C offer of 3 A gives up to 2000 mA, in steps;\n"
         "any other plain wall charger (DCP) 300 mA.\n"),
        ('GUARD_PAUSE = "river_confirm 0" ', '''# A wall charger. The driver's steps, mA; 0 is its 300 mA. Up when the last one flows and the voltage is not held yet, down when warm
WALL_STEPS, STEP_S, HELD_UV = (0, 500, 1000, 1500, 2000), 20, 4_335_000
LOOKS = 3                   # rounds in a row with the same wall charger before a charge
# Battery there, 0.1 C: a step down, off for a while, a fault, the highest start. Motorola charges up to 45 C. The board, 0.001 C: a step down
WALL_EASE, WALL_WARM, WALL_FAULT, WALL_START, BOARD_EASE = 410, 430, 450, 400, 50_000
BOARD = {"chg-thermal", "msm-thermal", "pa-thermal", "xo-thermal"}
GUARD_PAUSE = "river_confirm 0" '''),
        ('Reading = collections.namedtuple("Reading", "uv ua temp plugged enable chip pc port drv fv")\n',
         'Reading = collections.namedtuple("Reading", "uv ua temp plugged enable chip pc port drv fv wall step", defaults=(None, None))\n'),
        ("    def read(self):\n", '''    def wall(self):
        """A wall charger at 5 V: "fast" with the Type-C offer of 3 A, "slow" without it; None if it is none, or not known for sure.

        Type 02 was seen at a PC port too: it counts only with the offer. A PC on the data lines, awake or asleep, is never one.
        """
        try:
            code = self.reg(0x1308) & 0x7F
            if code not in (0x02, 0x08) or self.reg(0x1310) & 0x18 != 0x10 or self.reg(0x1362) & 0x64:     # over-voltage, Quick Charge
                return None
            for udc in self.sys.glob("class/udc/*"):
                if (udc / "state").read_text().strip() in ("configured", "addressed", "default"):
                    return None
            if self.reg(0x1506) & 0x0F == 0x02:
                return "fast"
            return "slow" if code == 0x08 else None
        except (ReadError, OSError):
            return None

    def step(self):
        """The driver's current step in mA, or None with a driver that has none."""
        try:
            text = (self.control.parent / "river_current").read_text()
        except FileNotFoundError:
            return None
        except OSError as e:
            raise ReadError(f"river_current: {e}") from None
        word = text.split()[0] if text.split() else ""
        if not word.startswith("step=") or not word[5:].isdigit():
            raise ReadError(f"river_current: got {text[:40]!r}")
        return int(word[5:])

    def set_step(self, ma):
        fd = os.open(self.control.parent / "river_current", os.O_WRONLY)
        try:
            os.write(fd, str(ma).encode())
        finally:
            os.close(fd)

    def board(self):
        """The warmest of the four board sensors, 0.001 C, or None if one is missing."""
        found = {}
        for zone in (self.sys / "class/thermal").glob("thermal_zone*"):
            try:
                kind = (zone / "type").read_text().strip()
                if kind in BOARD:
                    found[kind] = int((zone / "temp").read_text())
            except (OSError, ValueError):
                return None
        return max(found.values()) if len(found) == len(BOARD) else None

    def read(self):
'''),
        ("self.pc(), self.port(), self.driver(), self.reg(0x1070))\n", "self.pc(), self.port(), self.driver(), self.reg(0x1070))\n"
         "        if r.plugged and not r.pc and r.port != \"unknown\":\n            r = r._replace(wall=self.wall())\n"
         "        if r.drv is not None:\n            r = r._replace(step=self.step())\n"),
        ('        self.last_end = "none since this program started"\n', '''        self.last_end = "none since this program started"
        self.gave_up = None                 # when a charger went away soon after a high step
        self.tried = 0                      # when the step in use began, whatever was asked since
        self.source, self.looks = None, 0   # "pc", "fast" or "slow", and for how many rounds in a row
        self.from_source, self.step, self.was, self.step_at, self.astray = None, 0, 0, 0, 0     # of the charge that runs
'''),
        ("        self.short = self.warm = 0\n        self.full = False               # charged,", "        self.short = self.warm = 0\n"
         "        if self.gave_up is None or self.p.now() - self.gave_up > 60:\n            self.cap = WALL_STEPS[-1]       # the highest step at this charger\n        self.refusals = 0\n        self.full = False               # charged,"),
        ("            return self.end(\"unplugged\")\n        d = r.drv\n", "            soon = self.step > 500 and now - self.step_at < 120     # the charger may have given up at this step\n"
         "            self.gave_up = now if soon else None\n            return self.end(\"unplugged\", broken=soon)\n        d = r.drv\n"),
        ("        now = self.p.now()\n        ok = self.off()\n        self.last_end = why\n", '''        now = self.p.now()
        ok = self.off()
        if broken and self.step > 500:      # perhaps more than this charger or its cable can give
            self.cap = WALL_STEPS[WALL_STEPS.index(self.step) - 1]
            say(f"at most the {self.cap} mA step until the cable is plugged in again")
        self.step = self.was = 0
        self.last_end = why
'''),
        ("        self.over = 0\n        refused = self.confirm(first=True)\n",
         "        self.over = 0\n        self.from_source, self.step, self.was, self.step_at, self.astray, self.tried = self.source, 0, 0, now, 0, now\n        refused = self.confirm(first=True)\n"),
        ('''        say(f"charging on, {self.why}, {r.temp / 10} C")\n''',
         '''        say(f"charging on, {self.why}, {r.temp / 10} C" + ("" if self.from_source == "pc" else f", wall charger ({self.from_source})"))\n'''),
        ("            error = str(e)\n        try:\n            if self.charging:\n", '''            error = str(e)
        r = self.reading
        source = None if not r or not r.plugged else "pc" if r.pc and r.port == "other" else r.wall
        self.looks = self.looks + 1 if source == self.source else 1
        self.source = source
        try:
            if self.charging:
'''),
        ('''        if not r.pc or r.port != "other":
            return self.end(f"no PC on the port, or the PC sleeps (detected: {r.port})", broken=True)
''', '''        wall = self.from_source != "pc"
        if not wall and (not r.pc or r.port != "other"):
            return self.end(f"no PC on the port, or the PC sleeps (detected: {r.port})", broken=True)
        self.astray = self.astray + 1 if wall and self.source != self.from_source else 0
        if self.astray >= 2:                # the driver itself goes back to 300 mA at the first sign
            return self.end(f"not the same wall charger any more (now: {self.source})", broken=True)
'''),
        ("        if r.ua > MAX_UA:\n", '''        # Just after a step down the gauge may still show the old current
        most = max(self.step, r.step or 0, self.was if now - self.step_at < 12 else 0)
        if r.ua > (most * 1100 + 100_000 if most else MAX_UA):
'''),
        ("            if d[\"last_pause\"] == GUARD_PAUSE:\n", "            if d[\"last_pause\"] == GUARD_PAUSE and self.source == self.from_source:\n"),
        ("        if not COLD_FAULT <= r.temp <= WARM_FAULT:\n", "        if not COLD_FAULT <= r.temp <= (WALL_FAULT if wall else WARM_FAULT):\n"),
        ("        if not COLD <= r.temp <= (WARM_HIGH if r.uv >= HIGH_UV else WARM) or r.temp > self.temp_from + RISE:\n",
         "        warm = WALL_WARM if wall else min(WARM_HIGH if r.uv >= HIGH_UV else WARM, self.temp_from + RISE)\n        if not (COLD + 10 if wall else COLD) <= r.temp <= warm:     # at a raised step the driver stops for good below 15.0 C\n"),
        ("        self.total_uas += max(r.ua, 0) * gap\n", "        self.total_uas = max(self.total_uas + r.ua * gap, 0)\n"),
        ("        r = self.reading\n        self.store()\n", "        r = self.reading\n        if r and gap <= GAP_S:              # what the phone uses in a pause can be charged again\n"
         "            self.total_uas = max(self.total_uas + min(r.ua, 0) * gap, 0)\n        self.store()\n"),
        ("            if age >= MEASURE_S and self.rest < MEASURE_BELOW_UV:\n", "            if age >= MEASURE_S and self.rest < MEASURE_BELOW_UV and not wall:\n"),
        ('''        self.why = f"about {self.rest // 1000} mV at rest"

    def too_warm(''', '''        self.why = f"about {self.rest // 1000} mV at rest"
        if wall:
            if self.from_source == "fast" and r.step is not None:
                self.climb(r, now)
            self.why += f", wall charger, {self.step or 300} mA step"

    def climb(self, r, now):
        """One step up or down, if it is time for one. The driver looks at the charger and at its own heat again, and may refuse."""
        if r.step != self.step:
            say(f"the driver went from the {self.step} to the {r.step} mA step by itself")
            self.was, self.step, self.step_at, self.tried = self.step, r.step, now, now
            return
        if now - self.step_at < STEP_S or self.step not in WALL_STEPS or self.astray:
            return
        at, hot = WALL_STEPS.index(self.step), self.p.board()
        if self.step > 500 and (r.temp >= WALL_EASE or hot is None or hot >= BOARD_EASE):
            want = WALL_STEPS[at - 1]
        elif (self.step < self.cap and r.uv < HELD_UV and r.ua >= max(self.step * 800, 200_000) and
              r.temp < WALL_EASE - 20 and hot is not None and hot < BOARD_EASE - 4_000):
            want = WALL_STEPS[at + 1]
        else:
            return
        self.step_at = now
        try:
            self.p.set_step(want)
        except OSError as e:
            if e.errno != errno.EBUSY or now - self.tried > 60:     # the input limit may take half a minute to follow a step
                self.refusals += 1
            if self.refusals >= 3:
                self.cap = self.step
            say(f"the driver refused the {want} mA step: {e.strerror}")
            return
        say(f"the {want} mA step, from {r.ua // 1000} mA at {r.uv // 1000} mV, {r.temp / 10} C, board {hot} x 0.001 C")
        self.was, self.step, self.refusals, self.tried = self.step, want, 0, now

    def too_warm('''),
        ('''        if r.port == "wall" or not r.pc:
            return "wait", "not a PC port, or the PC sleeps"
''', '''        if self.source is None:
            return "wait", "not a PC port, or the PC sleeps"
        wall = self.source != "pc"
        if wall and self.looks < LOOKS:
            return "wait", "a wall charger, looking again"
'''),
        ('''        if not COLD_START <= r.temp <= WARM_START:
            return "wait", f"battery at {r.temp / 10} C, starts between {COLD_START / 10} and {WARM_START / 10} C"
''', '''        warm = WALL_START if wall else WARM_START
        if not COLD_START <= r.temp <= warm:
            return "wait", f"battery at {r.temp / 10} C, starts between {COLD_START / 10} and {warm / 10} C"
'''),
        ("and r.temp > WARM_START_HIGH and limits.ceiling is None:", "and r.temp > WARM_START_HIGH and limits.ceiling is None and not wall:"),
    )


def guard(text):
    return swap(text,
        ("ALONE_S = 30  ", '''# At a wall charger the driver may charge with more, in steps: its own settings and limits. No limits there on how far and how fast a
# sensor rises, on jumps and on differences: 1 to 2 A warm the board beside the charger first. Motorola charges up to 45 C
WALL_STEPS = (500, 1000, 1500, 2000)
WALL_BATTERY, WALL_BOARD = 435, 55_000      # a pause: 0.1 C, 0.001 C, twice in a row
ALONE_S = 30  '''),
        ('CTL = SYS / "class/power_supply/pmi632-charger/device/river_confirm"\n', 'CTL = SYS / "class/power_supply/pmi632-charger/device/river_confirm"\nSTEP = CTL.with_name("river_current")\n'),
        ("def zones():\n", '''def step_now():
    """The driver's current step in mA; 0 is its 300 mA, also with a driver that has no steps."""
    try:
        words = STEP.read_text().split()
    except FileNotFoundError:
        return 0
    except OSError as e:
        raise Bad(f"river_current: {e}") from None
    if not words or not re.fullmatch(r"step=\\d+", words[0]):
        raise Bad(f"river_current: got {words[:1]}")
    return int(words[0][5:])


def unseen_ua():
    """What may have flowed while nobody looked."""
    return WALL_STEPS[-1] * 1100 + 100_000 if STEP.exists() else MAX_UA


def at_wall():
    """A wall charger and no PC on the data lines. "fast": it offers 3 A, at 5 V."""
    code = reg(0x1308) & 0x7F
    if code not in (0x02, 0x08) or reg(0x1310) & 0x18 != 0x10:
        return None
    try:
        for udc in (SYS / "class/udc").glob("*"):
            if (udc / "state").read_text().strip() in ("configured", "addressed", "default"):
                return None
    except OSError as e:
        raise Bad(f"USB device state: {e}") from None
    return "fast" if reg(0x1506) & 0x0F == 0x02 and not reg(0x1362) & 0x64 else "slow"


def zones():
'''),
        ("            self.mah += MAX_UA * LOST_S / 3.6e6\n            self.high_s += LOST_S\n            self.high_mah += MAX_UA * LOST_S / 3.6e6\n",
         "            self.mah += unseen_ua() * LOST_S / 3.6e6\n            self.high_s += LOST_S\n            self.high_mah += MAX_UA * LOST_S / 3.6e6\n"),
        ("            mah = (max(ua, self.last[2], 0) if known else MAX_UA) * s / 3.6e6\n", "            mah = ((ua + self.last[2]) / 2 if known and on and self.last[1] else max(ua, self.last[2], 0) if known else unseen_ua()) * s / 3.6e6\n"),
        ("            self.mah += mah\n", "            self.mah = max(self.mah + mah, 0)\n"),
        ("                self.high_mah += mah\n", "                self.high_mah = max(self.high_mah + mah, 0)\n"),
        ("import collections\nimport os\n", "import collections\nimport fcntl\nimport os\n"),
        ("def fault(why):\n", '''def between_confirmations(do):
    """The controller asks "still charging?" and confirms under this lock: a 0 in between would become a new charge. Not had in 1 s: go on, off matters more."""
    try:
        lock = os.open(STATUS.with_name("lock"), os.O_RDWR | os.O_CREAT, 0o600)
    except OSError:
        return do()
    try:
        for _ in range(20):
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                time.sleep(0.05)
        return do()
    finally:
        os.close(lock)


def fault(why):
'''),
        ('            say(f"pause: {why}")\n            zero()\n', '            say(f"pause: {why}")\n            between_confirmations(zero)\n'),
        ("    def sensors(self, temp, hot, high):\n", "    def sensors(self, temp, hot, high, wall=None):\n"),
        ("        if len(self.temps) > 1 and abs(columns", "        if wall:\n            return None\n        if len(self.temps) > 1 and abs(columns"),
        ('''            for address, want in SETTINGS.items():
                got = reg(address)
                if got != want:
''', '''            for again in range(3):          # not in the middle of a step
                step = step_now()
                if step and step not in WALL_STEPS:
                    return "fault", f"a current step of {step} mA"
                settings = {0x1061: step // 50, 0x1370: (step + 200) // 50} if step else SETTINGS
                found = {address: reg(address) for address in settings}
                if found == settings and step_now() == step:
                    break
                time.sleep(0.2)
            for address, want in settings.items():
                got = found[address]
                if got != want:
'''),
        ('''            high = uv >= HIGH_UV
            if self.count.temp is None''', '''            high = uv >= HIGH_UV
            wall = at_wall()
            if self.count.temp is None'''),
        ("            self.count.add(True, ua, high)\n", "            self.count.add(True, ua, high and not wall)      # that part has its own limit at 300 mA only; the whole charge always has one\n"),
        ('self.twice("ua", ua > MAX_UA)', 'self.twice("ua", ua > (step * 1100 + 150_000 if step else MAX_UA))'),
        ('self.twice("board", hot[worst] > BOARD_MAX)', 'self.twice("board", hot[worst] > (WALL_BOARD if wall else BOARD_MAX))'),
        ("not BATTERY_MIN <= temp <= BATTERY_MAX)\n        board_high", "not BATTERY_MIN <= temp <= (WALL_BATTERY if wall else BATTERY_MAX))\n        board_high"),
        ('self.twice("board_high", high and hot', 'self.twice("board_high", high and not wall and hot'),
        ('self.twice("battery_high", high and temp', 'self.twice("battery_high", high and not wall and temp'),
        ("        odd = self.sensors(temp, hot, high)\n", '        odd = self.sensors(temp, hot, high, wall)\n        no_source = self.twice("source", step and wall != "fast")\n'),
        ('self.twice("risen", temp', 'self.twice("risen", not wall and temp'),
        ("        if self.count.slow():\n            return", '        if no_source:\n            return "pause", f"the {step} mA step without a wall charger that offers 3 A"\n        if self.count.slow():\n            return'),
    )


def loader(text):
    return swap(text,
        (f"FLOAT_SUM={OLD_DRIVER_SUM}\n", f"FLOAT_SUM={DRIVER_SUM}\nMAX_MA=2000                             # the highest current step at a wall charger; the driver above has them\n"),
        ("FLOAT_MV=river_float_mv=4330 WANT_FV=49\n", 'FLOAT_MV="river_float_mv=4330 river_current_max_ma=$MAX_MA" WANT_FV=49\n'),
        ('	put "$OWN/loaded" "$unclean" ||', '''	if [ -n "$FLOAT_MV" ]; then
		case $(cat "$SUPPLY/river_current" 2>/dev/null) in "step=0 max=$MAX_MA "*) ;; *) say "this driver shows no current steps: 300 mA at every charger" ;; esac
	fi
	put "$OWN/loaded" "$unclean" ||'''),
        ('''		settings > "$RUN/after"
''', '''		settings > "$RUN/after"
		# With the cable in this driver leaves Quick Charge off (1362) on purpose
		if grep -qx '1362: 08' "$RUN/after"; then sed 's/^1362: .*/1362: 08/' "$RUN/settings" > "$RUN/expected"; mv -f "$RUN/expected" "$RUN/settings"; fi
'''),
    )


def main():
    if hashlib.sha256(DRIVER.read_bytes()).hexdigest() != DRIVER_SUM:
        sys.exit("the driver with steps is not the recorded one")
    if subprocess.run(["sha256sum", "-c", "--quiet", "--strict", FROM / "SHA256SUMS"], cwd=ROOT).returncode:
        sys.exit("the installed set is not the recorded one: look at the change before building on it")
    for d in ("charge", "phone"):
        shutil.rmtree(TO / d, ignore_errors=True)
        shutil.copytree(FROM / d, TO / d)
    for path, change in ((TO / "charge/river-charge.py", controller), (TO / "phone/river-charge-guard", guard), (TO / "phone/river-charge-driver", loader)):
        path.write_text(change(path.read_text()))
    p = TO / "charge/river-charge.service"
    p.write_text(swap(p.read_text(), ("Description=Charge River from a PC USB port, up to about 92 or 75 percent", "Description=Charge River from a PC or a wall charger, up to about 92 or 75 percent")))
    shutil.copyfile(DRIVER, TO / "qcom_smbx-float.ko")
    kit = (FROM / "charging.sh").read_text().replace("build/riverX18-92", "build/riverX18-wall").replace("riverX18-92.md", "riverX18-wall.md")
    (TO / "charging.sh").write_text(kit)
    (TO / "charging.sh").chmod(0o755)
    sums = (FROM / "sums.sh").read_text().replace("build/riverX18-92", "build/riverX18-wall").replace("build/riverX18-95/driver", "build/riverX18-fast/driver")
    (TO / "sums.sh").write_text(sums)
    (TO / "state").mkdir(exist_ok=True)
    print(subprocess.run(["bash", TO / "sums.sh"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip())


if __name__ == "__main__":
    if not FROM.exists():
        sys.exit(print("skipped: the kit is not part of the repository"))
    main()
