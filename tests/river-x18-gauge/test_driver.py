#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The gauge driver with follow_volt, compiled for the PC (gauge.py), against riverX18's driver.

Every protection is also taken out of a copy of the driver, and the named test must then fail.
Usage: tests/river-x18-gauge/test_driver.py [-k WORD]     exit 77 without the kernel tree
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import random
import sys
import tempfile

import gauge as g

READINGS = ("vnow", "inow", "vavg", "iavg", "temp", "vocv", "design", "status", "health")
OLD = None      # riverX18's driver, compiled


def check(reads):
    """What must hold in every single reading with follow_volt."""
    for r in reads:
        assert 0 <= r["cap"] <= 100, r["cap"]
        assert r["full"] == r["volt_full_mah"] * 1000 == r["charge_full_used_uah"]
        assert int(100 * r["charge"] / r["full"] + 0.5) == r["cap"], ("charge and percentage differ", r["charge"], r["cap"])
        assert r["capacity"] == r["volt_shown"] == r["cap"]
    return reads


class Battery(g.Gauge):
    """A battery of a known size behind the gauge: 0.35 ohm, 2500 mAh unless told otherwise."""
    def __init__(self, soc, start=None, mah=2500, ohm=0.35, **more):
        super().__init__(g.TABLE.volts(soc if start is None else start), **more)
        self.soc, self.mah, self.ohm, self.truth = soc, mah, ohm, []

    def use(self, ua, minutes, seconds=30):
        for _ in range(round(minutes * 60 / seconds)):
            self.soc += ua * seconds / 36000 / self.mah
            self.window(g.TABLE.volts(self.soc) + ua * self.ohm, ua, seconds).read()
            self.truth.append(self.soc)
        return self


def random_play(seed, volt):
    rng = random.Random(seed)
    p = g.Gauge(rng.randrange(3300000, 4400000), rng.choice((0, 3900000)), rng.uniform(-5, 50), volt, rng.random() < 0.85)
    for _ in range(250):
        uv, ua = rng.randrange(3200000, 4400000), rng.randrange(-1500000, 900000)
        what = rng.random()
        if what < 0.55:
            p.window(uv, ua, rng.choice((3, 11, 13, 30, 30, 61)), rng.choice(("poll", "poll", "fifo")))
        elif what < 0.75:
            p.sleep(uv, ua, rng.choice((15, 120, 800, 9000)), rng.random() < 0.6)
        elif what < 0.85:
            p.add("latch", g.raw_v(uv), rng.random() < 0.7)
        elif what < 0.9:
            p.add("fail", 1).window(uv, ua).add("fail", 0)
        elif what < 0.95:
            p.add("temp", rng.randrange(-15000, 60000), rng.random() < 0.2)
        else:
            p.add("time", 40000).add("acc", 0).add("slots", 0).add("poll")
        p.read()
    return p


def test_switched_off(b):
    """follow_volt=0: every property, every debugfs line and every notification as in riverX18's driver"""
    for seed in range(25):
        p = random_play(seed, 0)
        assert p.output(b) == p.output(OLD), f"seed {seed}"


def test_readings(b):
    """follow_volt=1: voltage, current, averages and temperature as in riverX18's driver"""
    for seed in range(25):
        p = random_play(seed, 1)
        old, new = p.run(OLD), p.run(b)
        for n, (x, y) in enumerate(zip(old, new)):
            assert all(x[k] == y[k] for k in READINGS), (seed, n, x, y)
        if "volt_shown" in new[0]:
            check(new)


def test_suspend_books(b):
    """What was used awake is booked although the suspend takes the sample"""
    p = g.Gauge(3900000).read()
    for _ in range(40):
        p.add("time", 23000).sleep(3600000, -900000, 60, samples=False).read()
    r = check(p.run(b))
    used = r[0]["counter"] - r[-1]["counter"]
    assert used == 40 * 25 * 900 / 3.6 or abs(used - 250000) < 600, used
    assert abs(r[0]["volt_soc_m"] - r[-1]["volt_soc_m"] - used / 25) < 30, (r[0]["volt_soc_m"], r[-1]["volt_soc_m"], used)
    assert r[-1]["cap"] < r[0]["cap"] - 8


def test_two_polls(b):
    """A second poll within 12 s neither books charge again nor uses the voltage again"""
    p = g.Gauge(3900000).load(3500000, -800000, 5)
    p.window(3500000, -800000, 5, "fifo").read().window(3500000, -800000, 5).read()
    r = check(p.run(b))
    assert r[-1]["skipped"] - r[-3]["skipped"] == 2
    for key in ("volt_soc_m", "volt_windows", "counter", "cap"):
        assert r[-1][key] == r[-2][key] == r[-3][key], key


def test_failed_windows(b):
    """Failed reads and a sleep without samples change nothing by themselves; the next voltage mends the gap"""
    p = Battery(60).use(-300000, 5).add("fail", 1)
    for _ in range(10):
        p.window(3300000, -900000).read()
    p.add("fail", 0)
    r = check(p.run(b))
    assert r[9]["volt_soc_m"] == r[-1]["volt_soc_m"] and r[-1]["errors"] == 10 and abs(r[-1]["cap"] - r[9]["cap"]) <= 1
    p = Battery(60).use(-300000, 5).sleep(3300000, -900000, 5000, samples=False).read()
    r = check(p.run(b))
    assert r[-1]["volt_windows"] == r[-2]["volt_windows"] and r[-1]["empty"] == 1
    assert 0 <= r[-2]["volt_soc_m"] - r[-1]["volt_soc_m"] < 60, "a window that does not exist was used"
    p.soc -= 6
    r = check(p.use(-300000, 1).run(b))
    assert abs(r[-1]["volt_soc_m"] / 1000 - p.truth[-1]) < 2


def test_start_too_high(b):
    """Start value 12 points too high, and 4 too high, which is kept at first"""
    p = Battery(60, start=72)
    r = check(p.use(-500000, 40).run(b))
    assert r[0]["cap"] == 72 and r[-1]["volt_start"] == 2
    assert all(abs(x["cap"] - t) < 1.6 for x, t in list(zip(r, p.truth))[2:]), [(x["cap"], t) for x, t in zip(r, p.truth)][:5]
    p = Battery(60, start=64)
    r = check(p.use(-500000, 40).run(b))
    assert r[2]["volt_start"] == 1 and r[2]["cap"] >= 63
    assert abs(r[-1]["cap"] - p.truth[-1]) < 1.6


def test_start_too_low(b):
    """Start value 14 points too low: right after a minute, also without a cable"""
    p = Battery(60, start=46)
    r = check(p.use(-500000, 40).run(b))
    assert r[0]["cap"] == 46 and r[1]["volt_start"] == 2
    assert all(abs(x["cap"] - t) < 1.6 for x, t in list(zip(r, p.truth))[1:])


def test_2026_12_28(b):
    """The restart after heavy use: 8 % by the power-on voltage, 17 to 21 % by the readings after it"""
    p = g.Gauge(3683200).window(3527017, -623627).read().window(3527017, -623627).read()
    for _ in range(4):
        p.window(3554655, -495453).read()
    r = check(p.run(b))
    assert r[0]["cap"] == 8, r[0]["cap"]
    assert all(17 <= x["cap"] <= 21 for x in r[1:]), [x["cap"] for x in r]
    assert 17 <= g.Gauge(3683200).window(3554655, -495453).window(3554655, -495453).read().run(b)[0]["cap"] <= 18


def test_never_up(b):
    """No rise without charging current, whatever the voltage says; with it, it rises"""
    p = Battery(60, ohm=0.5).use(-500000, 30)       # more sag than the driver allows for: reads low
    p.ohm = 0.35
    p.use(-30000, 180).use(15000, 60)
    n = len(p.truth)
    p.use(300000, 60)
    r = check(p.run(b))
    caps = [x["cap"] for x in r]
    assert all(y <= x for x, y in zip(caps[10:n], caps[11:n])), caps
    assert r[n - 1]["volt_soc_m"] / 1000 > caps[n - 1] + 2, "the case does not show anything"
    assert caps[-1] > caps[n - 1] + 5 and abs(caps[-1] - p.truth[-1]) < 3, (caps[n - 1:], p.truth[-1])
    assert all(abs(y - x) <= 1 for x, y in zip(caps[2:], caps[3:]))


def test_never_up_random(b):
    """The same in random play with sleeps, failures and good OCVs; only the start value and the 3 % floor may lift it"""
    for seed in range(60):
        p = random_play(seed, 1)
        if "param 0 0 0" in p.cmds:     # follow_current=0
            continue
        r = check(p.run(b))
        for x, y in zip(r, r[1:]):
            if "volt_start" in y and y["cap"] > x["cap"] and y["ms"] > 320000 and y["volt_start"] == x["volt_start"]:
                assert y["iavg"] > 20000 or (y["v_rule"] == 1 and y["cap"] == 3), (seed, x["cap"], y["cap"], y["iavg"])


def test_one_point(b):
    """Awake: one point at a time, 20 s apart. After a sleep: all of it at once"""
    p = Battery(60).use(-300000, 5).add("fail", 1)
    for _ in range(60):
        p.window(3700000, -300000)
    p.add("fail", 0)
    p.soc -= 15
    r = check(p.use(-300000, 10, 15).run(b))
    late = r[10:]
    assert late[0]["volt_soc_m"] < r[9]["volt_soc_m"] - 9000, "the case does not show anything"
    last, at = r[9]["cap"], r[9]["ms"] + 30 * 60 * 1000
    for x in late:
        assert last - x["cap"] <= 1, (last, x["cap"])
        if x["cap"] != last:
            assert x["ms"] - at >= 20000, "two points within 20 s"
            last, at = x["cap"], x["ms"]
    assert late[-1]["cap"] <= r[9]["cap"] - 9
    p = Battery(60).use(-300000, 5)
    p.sleep(g.TABLE.volts(48) - 350 * 30, -30000, 9000).read()
    r = check(p.run(b))
    assert r[-2]["cap"] - r[-1]["cap"] >= 8 and abs(r[-1]["cap"] - r[-1]["volt_soc_m"] / 1000) < 0.6, (r[-2]["cap"], r[-1]["cap"])


def test_weight(b):
    """One voltage counts for at most half an hour, however long the sleep before it was"""
    p = Battery(60).use(-300000, 5).sleep(g.TABLE.volts(40), 0, 36000).read()
    r = check(p.run(b))
    left = (r[-1]["volt_soc_m"] / 1000 - 40) / (r[-2]["volt_soc_m"] / 1000 - 40)
    assert 0.2 < left < 0.3, left


def test_near_empty(b):
    """Not below 3 % before the start is judged, nor above 3.55 V; 0 % below 3.40 V, and then up only by charging"""
    r = check(g.Gauge(g.TABLE.volts(2)).read().load(3300000, -500000, 0.5).load(3300000, -500000, 1).run(b))
    assert [x["cap"] for x in r[:2]] == [3, 3], "upower would power off on the power-on voltage"
    assert r[-1]["cap"] == 2, "3.475 V is 2 %"
    r = check(g.Gauge(g.TABLE.volts(1)).load(3552000, 0, 0.5).sleep(3500000, 0, 300, samples=False).read().run(b))
    assert [x["cap"] for x in r] == [3, 3] and r[-1]["v_rule"] == 1
    # 3.48 V is 2 % for the estimate (no resistance here), but 3.58 V for the rule with its 0.25 ohm
    p = g.Gauge(g.TABLE.volts(5), r=0).load(3480000, -400000, 60).sleep(3480000, -400000, 300, samples=False).read()
    r = check(p.run(b))
    assert r[-2]["volt_soc_m"] < 2500 and r[-2]["cap"] == 3 and r[-2]["v_rule"] == 1, r[-2]
    assert r[-1]["cap"] == 3, "the floor was lost by a sleep without samples"
    p = g.Gauge(g.TABLE.volts(20)).load(3650000, -200000, 6).load(3200000, -500000, 0.5).load(3500000, -100000, 3)
    n = len(r := check(p.run(b)))
    assert r[12]["cap"] == 0 and r[12]["charge"] == 0 and r[12]["v_rule"] == 2 and r[11]["cap"] > 10
    assert all(x["cap"] == 0 for x in r[12:n]), [x["cap"] for x in r]
    r = check(p.load(3750000, 300000, 2).run(b))
    assert r[-1]["cap"] >= 3


def test_good_ocv(b):
    """A good OCV is one more voltage: the counter runs on and the value does not jump to it"""
    p = Battery(60).use(-300000, 20).add("time", 5000).add("latch", g.raw_v(g.TABLE.volts(40)), 1).read()
    r = check(p.run(b))
    assert r[-1]["anchors"] == 1 and r[-1]["counter"] == r[-2]["counter"] < -90000, "the counter was zeroed"
    assert r[-1]["cap"] == r[-2]["cap"] and 0 < r[-2]["volt_soc_m"] - r[-1]["volt_soc_m"] < 400
    assert r[-1]["volt_ocvs"] == 1
    p.add("time", 5000).add("acc", 0).add("fifo").read()
    r = p.run(b)
    assert r[-1]["volt_ocvs"] == 1 and r[-1]["volt_soc_m"] == r[-2]["volt_soc_m"], "the same OCV twice"


def test_rest_mends(b):
    """After 10 min at rest a value that is too low is mended quickly, before that slowly"""
    p = Battery(60, start=57).use(-300000, 1)
    n = len(p.use(-40000, 60).truth)
    r = check(p.run(b))
    err = [t - x["volt_soc_m"] / 1000 for x, t in zip(r, p.truth)]
    assert err[20] > 2.2 and err[n - 1] < 0.4, (err[20], err[n - 1])


def test_full(b):
    """100 % is the end of the scale, and nothing is saved up beyond it"""
    p = Battery(97).use(300000, 60)
    r = check(p.run(b))
    assert r[-1]["cap"] == 100 and r[-1]["volt_soc_m"] == 100000
    p.soc = 100
    r = check(p.use(-500000, 20).run(b))
    assert abs(r[-1]["cap"] - p.truth[-1]) < 1.6


def test_limits(b):
    """Integer limits: 60 days at 3 A, the largest parameters, absurd voltages, an hour's gap (UBSan stops the program)"""
    for ua in (-3000000, 3000000, -4900000):
        for more in ({}, {"full": 6000, "r": 1000, "down": 86400, "up": 86400}, {"full": 1000, "r": 0, "down": 60, "up": 60}):
            p = g.Gauge(3900000, **more).load(4400000, ua, 2)
            for uv in (4400000, 200, 12700000, 3900000):
                p.sleep(uv, ua, 15 * 86400).read().window(uv, ua, 3600).read()
            check(p.run(b))


def test_parameters(b):
    """Values outside the limits are not used; follow_volt without follow_current is ignored"""
    for name, bad, good in (("full", (0, 999, 6001, 4294967295), 2500), ("r", (1001, 4294967295), 350),
                            ("down", (0, 59, 86401), 600), ("up", (0, 59, 86401), 3600)):
        key = {"full": "volt_full_mah", "r": "volt_r_mohm", "down": "volt_down_s", "up": "volt_up_s"}[name]
        for v in bad:
            p = g.Gauge(3900000, **{name: v}).load(3700000, -300000, 1)
            assert p.run(b)[-1][key] == good, (name, v)
            assert "is not within" in p.stderr
    p = g.Gauge(3900000, current=0).load(3700000, -300000, 2)
    assert p.output(b) == p.output(OLD) and "ignored" in (p.run(b) and p.stderr)


def test_temperature(b):
    """Without a thermistor reading 25 degC; no jump where the next table begins"""
    def at(celsius, broken=0):
        return g.Gauge(3950000, temp=25).add("temp", round(celsius * 1000), broken).load(3950000, 0, 1.5).run(b)[-1]["volt_sv_m"]
    assert at(47, 1) == at(25) != at(47)
    assert abs(at(32.4) - at(32.6)) < 100
    for c in (-20, -5, 25, 31, 44, 60):
        assert abs(at(c) / 1000 - g.TABLE.percent(3950000, c)) < 0.15, c


def test_removal(b):
    """Taking the driver out: the battery data outlives the supply, so that a reader cannot meet freed memory"""
    assert "REMOVED freed 1" in g.Gauge(3900000).load(3700000, -300000, 1).add("remove").output(b)


TESTS = {name[5:]: f for name, f in list(globals().items()) if name.startswith("test_")}

# (what is taken out, the test that must notice, replacements)
OUT = [
    ("charge booked by the change of the counter", "suspend_books",
     [("booked = div_s64(f->uams - v->seen_uams, per);", "booked = f->have_mean ? div_s64(f->mean_ua * f->elapsed_ms, per) : 0;")]),
    ("the same, for a skipped poll", "two_polls",
     [("booked = div_s64(f->uams - v->seen_uams, per);", "booked = f->have_mean ? div_s64(f->mean_ua * f->elapsed_ms, per) : 0;")]),
    ("each window used once", "two_polls", [("f->have_mean && f->n_samples != v->seen_samples", "f->have_mean")]),
    ("only real windows", "failed_windows", [("f->have_mean && f->n_samples != v->seen_samples", "f->n_samples != v->seen_samples")]),
    ("start value replaced, too high", "start_too_high", [("abs(v->err) <= QG_VOLT_START_PCT * QG_VOLT_PCT", "true")]),
    ("start value replaced, too low", "start_too_low", [("abs(v->err) <= QG_VOLT_START_PCT * QG_VOLT_PCT", "true")]),
    ("start value replaced, 2026-12-28", "2026_12_28", [("abs(v->err) <= QG_VOLT_START_PCT * QG_VOLT_PCT", "true")]),
    ("start value kept when near", "start_too_high", [("abs(v->err) <= QG_VOLT_START_PCT * QG_VOLT_PCT", "false")]),
    ("the pull of the voltage", "start_too_high", [("v->soc += v->step;", "")]),
    ("never up without charging", "never_up", [("else if (charging ||", "else if (true || charging ||")]),
    ("the same, in random play", "never_up_random", [("else if (charging ||", "else if (true || charging ||")]),
    ("20 mA for charging", "never_up", [("#define QG_VOLT_CHARGING_UA\t\t20000", "#define QG_VOLT_CHARGING_UA\t\t0")]),
    ("one point at a time", "one_point", [("v->shown -= min_t(s64, steps, v->shown - target);", "v->shown = target;")]),
    ("20 s between points", "one_point", [("#define QG_VOLT_STEP_MS\t\t\t20000", "#define QG_VOLT_STEP_MS\t\t\t10000")]),
    ("catching up after a sleep", "one_point", [("v->shown -= min_t(s64, steps, v->shown - target);", "v->shown--;")]),
    ("3 % before the first window", "near_empty", [("max(qg_volt_round(v->soc), QG_FOLLOW_FLOOR_PCT)", "qg_volt_round(v->soc)")]),
    ("3 % before the start is judged", "near_empty", [("floor = !empty && (floor || !v->settled);", "floor = !empty && floor;")]),
    ("3 % above 3.55 V", "near_empty", [("\t\tfloor = vbat_uv >= QG_FOLLOW_FLOOR_UV;\n\t} else {\n\t\tfloor = f->v_rule == 1;\n\t}\n\t/* Before",
                                        "\t} else {\n\t\tfloor = f->v_rule == 1;\n\t}\n\t/* Before")]),
    ("3 % over a sleep without samples", "near_empty", [("\t\tfloor = f->v_rule == 1;\n\t}\n\t/* Before", "\t}\n\t/* Before")]),
    ("0 % below 3.40 V", "near_empty", [("\t\tempty = vbat_uv < QG_FOLLOW_EMPTY_UV;", "")]),
    ("counter runs on over a good OCV", "good_ocv", [("\t\tif (qg->volt_en)\n\t\t\treturn 0;\n\t\tqg->follow.uams = 0;", "\t\tqg->follow.uams = 0;")]),
    ("each good OCV once", "good_ocv", [("v->seen_anchors = f->n_anchor;\n\n", "")]),
    ("quick after a rest", "rest_mends", [("v->err < 0 || v->low_ms >= QG_VOLT_REST_MS ?", "v->err < 0 ?")]),
    ("slow without a rest", "rest_mends", [("v->err < 0 || v->low_ms >= QG_VOLT_REST_MS ?", "true ?")]),
    ("end of the scale", "full", [("clamp_t(s64, v->soc + booked, 0, 100LL * QG_VOLT_PCT)", "v->soc + booked")]),
    ("limits of the parameters", "parameters", [("if (val >= lo && val <= hi)", "if (true)")]),
    ("follow_volt needs follow_current", "parameters", [("if (!qg->follow_en) {\n\t\tdev_warn", "if (false) {\n\t\tdev_warn")]),
    ("weight of one voltage", "weight", [("#define QG_VOLT_MAX_DT_MS\t\t1800000", "#define QG_VOLT_MAX_DT_MS\t\t(1 << 30)")]),
    ("charge that belongs to the percentage", "readings", [("soc = clamp_t(s64, v->soc, soc - QG_VOLT_PCT / 2 + 1,", "soc = clamp_t(s64, v->soc, 0,")]),
    ("nothing changes with follow_volt=0", "switched_off", [("\t\tif (qg->volt_en)\n\t\t\treturn 0;\n\t\tqg->follow.uams = 0;", "\t\treturn 0;\n\t\tqg->follow.uams = 0;")]),
    ("voltage readings untouched", "readings", [("\tint target, per = v->full_mah * 36;", "\tint target, per = v->full_mah * 36;\n\tif (f->vavg_uv) f->vavg_uv++;")]),
]


def attempt(test, binary):
    try:
        TESTS[test](binary)
    except AssertionError as e:
        return str(e) or repr(e)
    return None


def main():
    global OLD
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-k", default="", help="only tests whose name contains this")
    ap.add_argument("-v", action="store_true", help="also say how each missing protection was noticed")
    ap.add_argument("--source", type=Path, default=g.NEW)
    args = ap.parse_args()
    if not args.source.is_file() or not g.OLD.is_file():
        print("SKIP: no driver or kernel tree in build/")
        return 77
    failed = 0
    with tempfile.TemporaryDirectory() as temp, ThreadPoolExecutor(8) as pool:
        OLD = g.build(g.OLD, f"{temp}/old")
        new = g.build(args.source, f"{temp}/new")
        names = [n for n in TESTS if args.k in n]
        broken = set()
        for name, why in zip(names, pool.map(lambda n: attempt(n, new), names)):
            print(f"{'FAIL' if why else 'PASS'}: {TESTS[name].__doc__}" + (f": {why}" if why else ""))
            failed += bool(why)
            broken |= {name} if why else set()
        assert attempt("removal", OLD), "riverX18's driver should show the fault in the cleanup order"
        cases = [c for c in OUT if args.k in c[1]]

        def without(n):
            return attempt(cases[n][1], g.build(args.source, f"{temp}/out{n}", cases[n][2]))
        for (what, test, _), why in zip(cases, pool.map(without, range(len(cases)))):
            good = why and test not in broken
            print(f"{'PASS' if good else 'FAIL'}: noticed by {test} when taken out: {what}" + (f" ({why[:150]})" if args.v and why else ""))
            failed += not good
    print(f"{len(names) + len(cases) - failed} passed, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
