#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The fast charge at the Dell on the made-up phone of tests/river-x18-steps, in BusyBox ash and dash. Contacts no phone.
It climbs as far as the battery takes it, stays there in the held voltage, and one odd look does not end it; each limit does.
With a limit taken out, its test must no longer pass. The made-up battery is no forecast for River's."""
from concurrent.futures import ThreadPoolExecutor
import importlib.util
import os
from pathlib import Path
import re
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("steps_phone", HERE.parent / "river-x18-steps/test_phone.py")
steps = importlib.util.module_from_spec(spec)
spec.loader.exec_module(steps)
old = steps.old
KIT = old.REPO / "build/river-dell-fast"
REAL = "v=3.80 size=3500 ohm=0.43 float=4.33 offset=26 ocp "
GOOD = "ohm=0.1 size=9000 "            # a battery that takes everything
RUN = {"max": 3000, "hold": 60, "secs": 2400, "cap": 1200, "rest": 60}
SHORT = {**RUN, "hold": 30, "secs": 400}
UP5 = [500, 1000, 1500, 2000, 3000]


def simulator(root):
    path = steps.simulator(root)
    text = path.read_text()
    for a, b in (
            # the driver: a stop 50 mV above its setting, and 3 A only below 4.25 V
            ('    if s["on"] and "deaf" not in SIM and s["now"] >= s["next"]:\n        s["next"] = s["now"] + 5\n', '''    if s["on"] and "deaf" not in SIM and s["now"] >= s["next"]:
        s["next"] = s["now"] + 5
        if s.get("step", 0) > 2000 and volts > 4.25:
            log(s, f"battery at {int(volts * 1e6)} uV: down to the 2000 mA step")
            s["step"] = 2000
        if volts > FLOAT + 0.05 and "noceil" not in SIM:
            log(s, f"safety check: battery at {int(volts * 1e6)} uV")
            off(s, "stop (safety check failed): charging disabled until the module is reloaded")
            return finish(s, volts, cable, temp, board)
'''),
            # a plug event for a moment, more than one pause, a battery that takes more later, a high reading
            ('    if since(s, "drop"):\n        s["step"] = 0', '    if since(s, "drop") and s["now"] - s["first"] < float(SIM["drop"]) + 2:\n        s["step"] = 0'),
            ('        if since(s, "pause") and s["now"] - s["first"] < float(SIM["pause"]) + 8:', '        if since(s, "pause") and (s["now"] - s["first"] < float(SIM["pause"]) + 8 or "always" in SIM):'),
            ('(0.04 if "high" in SIM and s["on"] else 0)', '(float(SIM["high"]) if since(s, "highat") and s["on"] else 0)'),
            # a charger that keeps Quick Charge off after a stop for good, as this driver does
            ('    if s["latched"]:\n        regs[0x1362] = 0xc', '    if s["latched"] and "keepqc" not in SIM:\n        regs[0x1362] = 0xc'),
            ('for word, r, x in (("quick"', 'for word, r, x in (("blink", 0x1308, 0x28 if since(s, "blink") and s["now"] - s["first"] < float(SIM["blink"]) + 5 else 2), ("quick"'),
            ('"configured" if since(s, "talks") or SIM.get("talks") == "now" else "not attached"', '"configured" if since(s, "talks") or SIM.get("talks") == "now" or "atpc" in SIM or ("back" in SIM and s["off_at"] and s["now"] - s["off_at"] > float(SIM["back"])) else SIM.get("side", "not attached")'),
            ('    # the driver\n', '''    # somebody else writes 0
    if since(s, "outside") and not s.get("outside"):
        s["outside"] = True
        off(s, "charging disabled: river_confirm 0", False)
    # the driver
'''),
            ('def step(s, dt):\n', '''def finish(s, volts, cable, temp, board):
    s["board"] = board
    regs = dict(REGS)
    regs[0x1006], regs[0x1042], regs[0x1070] = 0x47, 0, 0x49
    if "keepqc" not in SIM:
        regs[0x1362] = 0xc
    s["show"] = (int(volts * 1e6), 0, temp, {f"{k:04x}": v for k, v in regs.items()})


def step(s, dt):
    global OHM
    if since(s, "easier"):
        OHM = float(SIM["then"])
'''),
            ('    if since(s, "boardburst"):', '''    if since(s, "bjump"):
        board["chg"] += int(min(12000, (age - float(SIM["bjump"])) * 500))
    if since(s, "boardburst"):''')):
        assert text.count(a) == 1, (text.count(a), a)
        text = text.replace(a, b)
    path.write_text(text)
    return path


def words_of(faults, options=RUN):
    return " ".join({w.split("=")[0]: w for w in (REAL + f"max={options['max']} " + faults).split()}.values())


def at(word):
    return GOOD + word


CASES = [       # faults, options, status, words, the steps it must take (None: any)
    # how far it climbs, and that it stays
    ("", RUN, 0, "TOP 1500 mA: the voltage is held at 435", [500, 1000, 1500]), ("", RUN, 0, "ended TIME-LIMIT 2400 s", [500, 1000, 1500]), ("ohm=0.30", RUN, 0, "TOP 2000 mA: the voltage is held", UP5[:4]),
    ("size=2000", RUN, 0, "ended TIME-LIMIT 2400 s", [500, 1000, 1500]),                         # the current falls below 1 A, the session goes on
    (GOOD, RUN, 0, "ended CHARGE-LIMIT 1200 mAh", UP5), (GOOD, {**RUN, "max": 1000}, 0, "ended TIME-LIMIT", [500, 1000]), (GOOD, {**RUN, "max": 2000, "secs": 700}, 0, "ended TIME-LIMIT", UP5[:4]),
    ("ohm=0.1 size=2600", {**RUN, "cap": 1500}, 0, "highest step now: 2000 mA; the driver keeps 3000 mA only below", UP5), ("ohm=0.1 size=2600", {**RUN, "cap": 1500}, 0, "NOTE the driver went from 3000 to 2000 mA", UP5),
    ("ohm=0.2 size=9000", RUN, 0, "TOP 2000 mA: 3000 mA would give about 4", UP5[:4]), ("v=3.78 size=9000", RUN, 0, "TOP 1500 mA: the voltage is held", [500, 1000, 1500]),
    ("easier=900 then=0.28", RUN, 0, "LIFT 1500 mA", UP5[:4]), ("dip=178 for=5", RUN, 0, "TOP 1500 mA: the voltage is held", [500, 1000, 1500]), ("dip=118 for=5", RUN, 0, "TOP 1500 mA: the voltage is held", [500, 1000, 1500]),
    (at("fsw=0a"), SHORT, 0, "fsw=0a", UP5), (at("no=1000"), {**SHORT, "secs": 300}, 0, "TOP 1000 mA: the driver refused 1500 mA", [500, 1000]), (at("die=04 dieat=50"), SHORT, 0, "TOP 500 mA: the charger chip is warm", [500]),
    (at("die=01 dieat=50"), SHORT, 0, "ended TIME-LIMIT", UP5), (at("die=XX dieat=50"), SHORT, 0, "ended TIME-LIMIT", UP5), (at("gives=0.7"), SHORT, 0, "TOP 500 mA: only 350 mA of 500 come", [500]),
    ("", {**RUN, "mode": "dry", "secs": 180}, 0, "ended TIME-LIMIT", []),
    # odd things that do not end it
    (at("drop=200"), SHORT, 0, "NOTE the driver went from 3000 to 0 mA", None), (at("blink=200"), SHORT, 0, "ODD LOOK not the expected charger", UP5), (at("pause=200"), {**SHORT, "secs": 700}, 0, "PAUSE 1: ", None),
    (at("bjump=100"), SHORT, 0, "ended TIME-LIMIT", UP5), (at("jump=200"), SHORT, 0, "ended TIME-LIMIT", UP5), ("side=powered", SHORT, 0, "ended TIME-LIMIT", None), ("side=suspended", SHORT, 0, "ended TIME-LIMIT", None),
    (at("side=not_attached"), SHORT, 0, "ended TIME-LIMIT", UP5), ("v=3.72", SHORT, 0, "ended TIME-LIMIT", None), ("cold=11800", SHORT, 0, "ended TIME-LIMIT", None), ("still", RUN, 0, "ended TIME-LIMIT", None),
    # the rest: a PC cable ends it quietly, a stop for good is no cable alarm
    ("back=100", {**SHORT, "rest": 300}, 0, "PC cable in", None), (at("high=0.3 highat=200 keepqc"), SHORT, 1, "safety check: battery at", UP5), (at("high=0.3 highat=200 keepqc"), SHORT, 1, "rest complete", UP5),
    # not fit to begin
    ("v=3.98", SHORT, 1, "REFUSED battery", []), ("v=3.45", SHORT, 1, "REFUSED battery", []), ("cold=12600", SHORT, 1, "REFUSED too cold", []), ("cold=-13500", SHORT, 1, "REFUSED too cold or too warm", []), ("max=1000", SHORT, 1, "REFUSED the driver is not armed", []),
    ("pc=now", SHORT, 1, "REFUSED not the expected charger", []), ("quick=now", SHORT, 1, "REFUSED Quick Charge is on", []), ("weakoffer=now", SHORT, 1, "REFUSED not the expected charger", []), ("talks=now", SHORT, 1, "REFUSED a PC may be", []),
    ("side=addressed", SHORT, 1, "REFUSED a PC may be", []), ("side=default", SHORT, 1, "REFUSED a PC may be", []),
    # the charger, at a high step
    *((at(f"{word}=200"), SHORT, 1, "ended STOPPED " + words, UP5) for word, words in (("quick", "Quick Charge is on"), ("ov", "over-voltage"), ("qc", "not the expected"), ("undone", "the charger is not identified"),
        ("noreg", "the charger's registers"), ("weakoffer", "not the expected"), ("talks", "a PC may be"), ("refuse", ""), ("other", "a current setting changed: 1061 3c, 1370 3b"), ("fv", "the voltage setting reads 4b"), ("nocur", "a read failed"),
        ("stall", "no round for 17 s"))),
    (at("no=500 pause=250"), {**SHORT, "secs": 700}, 0, "pauses 1,", None), (at("pause=100 high=0.44 highat=200 keepqc"), SHORT, 1, "ended STOPPED charge enable reads 00; last driver line: ", None),
    (at("outside=200"), SHORT, 1, "ended STOPPED switched off from outside", UP5),
    (at("pull=200"), SHORT, 0, "", UP5), (at("pause=200 always"), {**SHORT, "secs": 900}, 1, "PAUSE 3: ", None), (at("pause=200 always"), {**SHORT, "secs": 900}, 1, "ended STOPPED the driver saw charger state 6", None),
    # current, heat, voltage
    (at("gives=1.4"), SHORT, 1, "ended STOPPED charge current", [500]), ("over=20", SHORT, 1, "ended STOPPED charge current 50", []),
    (at("heat=0 rate=6000"), {**RUN, "secs": 1500}, 1, "ended STOPPED battery temperature 440", None), (at("heat=0 rate=6000"), {**RUN, "secs": 1500}, 1, "DOWN 1500 mA: warm", None), (at("bheat=0 brate=8000"), {**RUN, "secs": 1500}, 1, "ended STOPPED board temperature 55", None),
    (at("bheat=0 brate=8000"), {**RUN, "secs": 1500}, 1, "DOWN 1000 mA: warm", None),
    (at("gone=200"), SHORT, 1, "a read failed", UP5), ("nocurrent", SHORT, 1, "no charge current after 60 s", []), (at("freeze=200"), SHORT, 4, "same values 12 times", UP5), (at("lost=200"), SHORT, 4, "a read failed", UP5),
    ("stuck deaf", {**SHORT, "secs": 100}, 4, "COULD NOT VERIFY", None), ("leak", SHORT, 4, "into the battery", None), ("creep", {**SHORT, "rest": 300}, 4, "the voltage rises again", None),
]
PC = [          # rehearsals at a PC: faults, mode, seconds, status, words
    ("atpc pc=now", "dry-pc", 30, 0, "ended TIME-LIMIT"), ("atpc pc=now no=0", "run-pc", 100, 0, "TOP 0 mA: the driver refused 500 mA"), ("atpc pc=now no=0", "run-pc", 100, 0, "rest complete"),
    ("atpc pc=now", "run-pc", 121, 2, ""), ("atpc pc=now", "run", 100, 1, "REFUSED not the expected charger"), ("atpc", "run", 100, 1, "REFUSED a PC may be"),
]
BROKEN = [      # a rule taken out: its words must be gone, or with "!" be there
    ("", RUN, '[ "$v" -ge 4335000 ]', "false", "TOP 1500 mA: the voltage"), ("ohm=0.2 size=9000", RUN, "[ $expect -gt 4240000 ]", "false", "would give about"), (at("die=04 dieat=50"), SHORT, "[ $((0x$die & 0x0c)) -ne 0 ]", "false", "chip is warm"),
    (at("gives=0.7"), SHORT, '[ $((i / 800)) -lt "$asked" ]', "false", "more is not to be had"), (at("other=200"), SHORT, '[ $differs -lt 2 ]', "true", "setting changed"),
    (at("gives=1.4"), SHORT, '[ "$i" -le $((most ? most * 1100 + 100000 : 450000)) ]', "true", "ended STOPPED charge current"), (at("heat=0 rate=6000"), {**RUN, "secs": 1500}, '[ "$t" -lt 440 ]', "true", "battery temperature 44"),
    (at("bheat=0 brate=8000"), {**RUN, "secs": 1500}, '[ "$hot" -lt 55000 ]', "true", "board temperature 55"), ("weakoffer=now", SHORT, "[ $((0x$c5 & 0x0f)) -eq 2 ]", "true", "not the expected"),
    (at("talks=200"), SHORT, "*configured* | *addressed*", "*addressed*", "a PC may be"), (GOOD, {**RUN, "max": 1000}, '[ "$asked" -lt "$max" ]', "true", "ended TIME-LIMIT 2400 s\nhighest step now: 1000"),
    (at("high=0.6 highat=200 noceil"), SHORT, '[ "$v" -le 4400000 ] || why="battery voltage $v"', "true", "battery voltage 4"), ("dip=178 for=5", RUN, "[ $strikes -ge 3 ]", "true", "!TOP 1000 mA: only"), ("easier=900 then=0.28", RUN, "[ $calm -ge 12 ]", "false", "LIFT"),
    (at("outside=200"), SHORT, "outside_off; then", "false; then", "!PAUSE 1"),
    (at("pause=200"), SHORT, "[ $again -lt 3 ]", "false", "PAUSE"), (at("blink=200"), SHORT, "[ $odd -ge 2 ]", "true", "ended TIME-LIMIT"), ("back=100", {**SHORT, "rest": 300}, '[ "$(data_lines)" = configured ]; then', "false; then", "PC cable in"),
]


def why(text):
    return "\n".join(re.findall(r"^(?:STEP|TOP|LIFT|DOWN|NOTE|ODD|PAUSE|ended|highest|above|REFUSED|WATCH|PULL|COULD|rest |session end)(?!t=).*", text, re.M))[-2500:]


def one(root, shell, case):
    faults, options, status, words, wanted = case
    t = steps.Tree(root, shell, words_of(faults, options))
    code, text = t.go(**options)
    kernel = (t.t / "dev/kmsg").read_text()
    took = [int(x) for x in re.findall(r"^STEP (\d+) mA", text, re.M)]
    starts, pauses = kernel.count("charger@1000: charging enabled;"), text.count("\nPAUSE ")
    top = max([int(x) for x in re.findall(r"^sample .*? v=(\d+)", text, re.M)] or [0])
    good = (code == status or "pull" in faults) and words in text and (wanted is None or took == wanted) and max(took or [0]) <= options["max"]
    good = good and (not t.on() or "stuck" in faults) and starts <= 1 + pauses <= 4 and (top < 4_380_000 or "high" in faults)
    if options.get("mode") == "dry" or "REFUSED" in words:
        good = good and not starts
    # minutes above 1 A as the log says it, against the samples
    m = re.search(r"^above 1000 mA for (\d+) s", text, re.M)
    if m and status == 0:
        rows = [(int(a), int(b)) for a, b in re.findall(r"^sample t=(\d+) .*? i=(-?\d+)", text, re.M)]
        good = good and abs(sum(b[0] - a[0] for a, b in zip(rows, rows[1:]) if b[1] > 1_000_000) - int(m[1])) <= 10
    return "" if good else f"{shell[0]} {case}: status {code}, steps {took}, starts {starts}, top {top}\n{why(text)}"


def pc(root, shell, case):
    faults, mode, secs, status, words = case
    t = steps.Tree(root, shell, words_of(faults))
    r = t.phone(mode, 3000, 30, secs, 50, 15, "ID")
    log = t.t / "tmp/x18-ceiling.log"
    text = log.read_text() if log.exists() else ""
    return "" if r.returncode == status and words in text and not t.on() and "STEP" not in text else f"{shell[0]} {case}: status {r.returncode}\n{why(text)}{r.stderr[-500:]}"


def broken(root, shell, case):
    faults, options, a, b, words = case
    code, text = steps.Tree(root, shell, words_of(faults, options), ((a, b),)).go(**options)
    return "" if (words[1:] in text if words[0] == "!" else words not in text) else f"{shell[0]} {faults}: {a} is out and the test still sees it\n{why(text)}"


def limits(root, shell):
    t = steps.Tree(root, shell, words_of(""))
    for args in ([3000, 29, 100, 100, 0, "ID"], [3000, 120, 3601, 100, 0, "ID"], [3000, 120, 100, 1501, 0, "ID"], [2500, 120, 100, 100, 0, "ID"], [4000, 120, 100, 100, 0, "ID"], [0, 120, 100, 100, 0, "ID"], [1000, 120, 100, 100, 0, "a b"], []):
        assert t.phone("run", *args).returncode == 2, args
    for f in ("phone.sh", "session.sh"):
        code = re.sub(r"(^|\s)#\s.*$", "", (KIT / f).read_text(), flags=re.M)
        assert not re.search(r"iio|in_voltage|usb_in|uevent|hwmon|quiet|reboot|poweroff|fastboot", code), f
    return ""


def main():
    with tempfile.TemporaryDirectory(dir="/dev/shm" if os.access("/dev/shm", os.W_OK) else None) as root:
        kit = Path(root) / "kit"
        kit.mkdir()
        (kit / "ceiling-phone.sh").write_text((KIT / "phone.sh").read_text())
        old.Tree.__init__.__globals__.update(SIM=simulator(root), KIT=kit)
        jobs = [(one, s, c) for s in old.SHELLS for c in CASES if s is old.SHELLS[0] or c[1]["secs"] < 1000]
        jobs += [(pc, s, c) for s in old.SHELLS for c in PC] + [(broken, old.SHELLS[0], c) for c in BROKEN] + [(limits, s) for s in old.SHELLS]
        if len(sys.argv) > 1:
            jobs = [j for j in jobs if sys.argv[1] in str(j)]
        bad = []
        with ThreadPoolExecutor(max(2, (os.cpu_count() or 2) * 3 // 4)) as pool:
            for job in [pool.submit(f, root, *a) for f, *a in jobs]:
                try:
                    bad.append(job.result())
                except Exception as e:
                    bad.append(f"{type(e).__name__}: {e}")
    bad = [x for x in bad if x]
    print("\n\n".join(bad))
    sys.exit(f"FAILED: {len(bad)} of {len(jobs)}" if bad else print(f"OK: {len(jobs)} tests of the fast charge"))


if __name__ == "__main__":
    if not (KIT / "phone.sh").exists():
        sys.exit(print("skipped: the kit is not part of the repository"))
    main()
