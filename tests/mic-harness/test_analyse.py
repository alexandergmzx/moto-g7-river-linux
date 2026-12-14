#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Tests for scripts/mic-analyse.py and scripts/mic-manifest-check.py (desktop only).

Run with: python3 -I tests/mic-harness/test_analyse.py
Synthetic WAVs are generated in a temporary folder. Existing recordings are used when
present in the folder MIC_TEST_RECORDINGS (r22sweep/, r9-loop.wav, r9-txtone.wav): the river22 sweep
(IN1L:B unconnected, IN1L:A/IN2L/IN2R/IN1R:A connected, IN1R:B carrying bias-dependent noise
that must never be read as 'alive'), the river9 bit-exact loopback and the river9
tone-generator capture. Missing recordings are reported as SKIP, not as a pass.
"""
import importlib.util
import os
import shutil
import struct
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
REC = os.environ.get("MIC_TEST_RECORDINGS", "")
PLAYED = os.path.join(REPO, "artifacts", "river", "river9", "sine997_-20dBFS_48k_s16_5s.wav")
RATE = 48000


def load(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), os.path.join(REPO, "scripts", name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ma = load("mic-analyse")
mc = load("mic-manifest-check")
passed, failed, skipped = 0, 0, 0


def check(desc, cond, detail=""):
    global passed, failed
    if cond:
        passed += 1
        print(f"  ok   {desc}")
    else:
        failed += 1
        print(f"  FAIL {desc} {detail}")


def skip(desc):
    global skipped
    skipped += 1
    print(f"  SKIP {desc}")


def write_wav(path, left, right):
    data = np.stack((left, right), axis=1)
    data = np.clip(np.round(data * 32768.0), -32768, 32767).astype("<i2").tobytes()
    hdr = b"RIFF" + struct.pack("<I", 36 + len(data)) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 2, RATE, RATE * 4, 4, 16)
    with open(path, "wb") as f:
        f.write(hdr + b"data" + struct.pack("<I", len(data)) + data)


def tone(secs, amp_db, start=0.0, length=None, delay=0.0, f=997.0):
    t = np.arange(int(secs * RATE)) / RATE
    y = 10 ** (amp_db / 20) * np.sin(2 * np.pi * f * (t - start - delay))
    end = start + (length if length is not None else secs)
    y[(t < start + delay) | (t >= end + delay)] = 0
    return y


rng = np.random.default_rng(20261211)


def noise(secs, rms_db):
    return rng.standard_normal(int(secs * RATE)) * 10 ** (rms_db / 20)


COLS = ma.MANIFEST_COLS


def make_run(d, mode, takes):
    """takes: list of (name, input, bias, play, secs, t_on_ms, t_off_ms, L, R)."""
    os.makedirs(d)
    import hashlib
    rows, sums = [], []
    for name, inp, bias, play, secs, ton, toff, L, R in takes:
        p = os.path.join(d, name + ".wav")
        write_wav(p, L, R)
        size = os.path.getsize(p)
        rows.append([name, mode, inp, bias, play, "2026-12-11T00:00:00Z", "2026-12-11T00:00:05Z", str(secs), str(size),
                     str(44 + RATE * 4 * secs), "0", "0" if play != "none" else "-", "1", "0", "0", ton, toff,
                     "1000" if play != "none" else "-", "-", "0200: 0005", "MICVDD 1 1 0 2800mV"])
        sums.append((hashlib.sha256(open(p, "rb").read()).hexdigest(), name + ".wav"))
    with open(os.path.join(d, "manifest.tsv"), "w") as f:
        f.write("#" + "\t".join(COLS) + "\n")
        for r in rows:
            f.write("\t".join(r) + "\n")
        for s, n in sums:
            f.write(f"sha256\t{s}\t{n}\n")
        f.write(f"END\t{len(rows)}\t{mode}\t2026-12-11T00:01:00Z\n")
    with open(os.path.join(d, "SHA256SUMS"), "w") as f:
        for s, n in sums:
            f.write(f"{s}  {n}\n")
    with open(os.path.join(d, "status"), "w") as f:
        f.write(f"state=DONE step={len(rows)}/{len(rows)} name=x t=2026-12-11T00:01:00Z rc=0\n")


tmp = tempfile.mkdtemp(prefix="mic-analyse-tests.")
try:
    # ------------------------------------------------------------ classify() rules
    print("== decision rules")
    good = {"snr": 40.0, "phase_spread": 2.0}  # a steady tone well over its local noise
    check("alive when all margins hold", ma.classify(-60, -100, -110, -100, **good)[0] == "alive")
    check("unclear under -70 dBFS", ma.classify(-75, -110, -120, -110, **good)[0] == "unclear")
    check("unclear with only 15 dB over bias off", ma.classify(-60, -75, -110, -100, **good)[0] == "unclear")
    check("unclear with only 25 dB over IN1L:B", ma.classify(-60, -100, -85, -100, **good)[0] == "unclear")
    check("unclear with only 15 dB over amp None", ma.classify(-60, -100, -110, -75, **good)[0] == "unclear")
    check("none within 6 dB of every control", ma.classify(-100, -104, -103, -105, **good)[0] == "none")
    check("unclear when one control is far below (tone with and without bias)", ma.classify(-60, -61, -120, -110, **good)[0] == "unclear")
    check("none when the tone is not above its own noise", ma.classify(-60, -100, -110, -100, snr=3.0, phase_spread=2.0)[0] == "none")
    check("a missing control prevents 'alive'", ma.classify(-60, -100, None, -100, **good)[0] == "unclear")
    check("tone_snr 15 dB (under 20) prevents 'alive'", ma.classify(-60, -100, -110, -100, snr=15.0, phase_spread=2.0)[0] == "unclear")
    check("phase spread 60 deg (noise) prevents 'alive'", ma.classify(-60, -100, -110, -100, snr=40.0, phase_spread=60.0)[0] == "unclear")
    check("no phase spread (no reference) prevents 'alive'", ma.classify(-60, -100, -110, -100, snr=40.0)[0] == "unclear")
    check("no tone_snr prevents 'alive'", ma.classify(-60, -100, -110, -100, phase_spread=2.0)[0] == "unclear")

    # ------------------------------------------------------------ synthetic acoustic run
    print("== synthetic acoustic run (tone in noise, reference channel)")
    S = 5
    ref = tone(S, -20, start=1.0, length=2.5)
    d = 0.25e-3  # 0.25 ms acoustic delay: 12 samples

    def mic(level, present):
        y = noise(S, -80)
        if present:
            y = y + tone(S, level, start=1.0, length=2.5, delay=d)
        return y

    takes = [("a01-in1lb-none", "IN1L:B", "none", "spk", S, "-", "-", noise(S, -95), ref)]
    k = 2
    cases = {  # input: (level, tone in on, tone in off, tone in ampnone)
        "IN1L:A": (-60, True, False, False),
        "IN2L": (-90, True, False, False),
        "IN2R": (-110, True, False, False),
        "IN1R:B": (-60, True, True, False),   # bias makes no difference: not a biased mic
        "IN1R:A": (-60, True, False, True),   # present without the speaker: electrical pickup
    }
    for inp, (lvl, on, off, an) in cases.items():
        lab = inp.lower().replace(":", "")
        takes.append((f"a{k:02d}-{lab}-stock", inp, "stock", "spk", S, "-", "-", mic(lvl, on), ref))
        takes.append((f"a{k + 1:02d}-{lab}-none", inp, "none", "spk", S, "-", "-", mic(lvl, off), ref))
        takes.append((f"a{k + 2:02d}-{lab}-stock-ampnone", inp, "stock", "spk-ampnone", S, "-", "-", mic(lvl, an), ref))
        k += 3
    rd = os.path.join(tmp, "acoustic")
    make_run(rd, "acoustic", takes)
    rows, errs = mc.check(rd)
    check("synthetic run passes the manifest check", not errs, errs)
    rep, lines = ma.analyse_run(rd, os.path.join(tmp, "acoustic-out"))
    got = {i["input"]: i["verdict"] for i in rep["inputs"]}
    want = {"IN1L:A": "alive", "IN2L": "unclear", "IN2R": "none", "IN1R:B": "unclear", "IN1R:A": "unclear"}
    for inp, v in want.items():
        check(f"{inp} ({cases[inp][0]} dBFS{', also with bias off' if inp == 'IN1R:B' else ''}"
              f"{', also with amp None' if inp == 'IN1R:A' else ''}) -> {v}", got.get(inp) == v, f"got {got.get(inp)}")
    a = next(i for i in rep["inputs"] if i["input"] == "IN1L:A")
    check("lock-in L relative to R = -40 dB +-0.5", abs(a["rel_db"] + 40) <= 0.5, a["rel_db"])
    exp_phase = -360 * 997 * d
    check(f"phase = {exp_phase:.1f} deg +-3", abs(a["phase_deg"] - exp_phase) <= 3, a["phase_deg"])
    check("cross-correlation delay 0.25 ms +-0.03", a["delay_ms"] is not None and abs(a["delay_ms"] - 0.25) <= 0.03, a["delay_ms"])
    t1 = next(t for t in rep["takes"] if t["name"] == "a02-in1la-stock")
    check("tone window found from the reference (about 1.05..3.45 s)",
          abs(t1["win_s"][0] - 1.05) < 0.1 and abs(t1["win_s"][1] - 3.45) < 0.1, t1["win_s"])
    check("reference tone level -20 dBFS", abs(t1["R"]["lockin"] + 20) < 0.2, t1["R"]["lockin"])
    check("steady tone: phase spread under 5 deg", a["phase_spread_deg"] is not None and a["phase_spread_deg"] < 5, a["phase_spread_deg"])
    check("report files written", all(os.path.exists(os.path.join(tmp, "acoustic-out", f)) for f in ("report.json", "takes.tsv", "summary.txt")))

    # a broken manifest is caught
    bad = os.path.join(tmp, "acoustic-bad")
    shutil.copytree(rd, bad)
    with open(os.path.join(bad, "a01-in1lb-none.wav"), "r+b") as f:
        f.seek(1000)
        f.write(b"\x01\x02")
    os.remove(os.path.join(bad, "a03-in1la-none.wav"))
    _, errs = mc.check(bad)
    check("manifest check catches a changed and a missing WAV",
          any("sha256 differs" in e for e in errs) and any("missing" in e for e in errs), errs)
    with open(os.path.join(bad, "manifest.tsv")) as f:
        txt = f.read()
    with open(os.path.join(bad, "manifest.tsv"), "w") as f:
        f.write("\n".join(l for l in txt.split("\n") if not l.startswith("END")))
    _, errs = mc.check(bad)
    check("manifest check catches a missing END", any("no END" in e for e in errs), errs)

    # narrowband noise at f0 (random phase), quiet in every control: tone_snr is high, so only
    # the phase rule keeps it from 'alive'
    spec = np.fft.rfft(rng.standard_normal(S * RATE))
    fr = np.fft.rfftfreq(S * RATE, 1.0 / RATE)
    spec[(fr < 990) | (fr > 1004)] = 0
    nb = np.fft.irfft(spec, S * RATE)
    nb *= 10 ** (-60 / 20) / np.sqrt(np.mean(nb * nb))
    nbf = os.path.join(tmp, "narrowband.wav")
    write_wav(nbf, nb + noise(S, -95), tone(S, -20))
    nm = ma.metrics(nbf)
    v, why = ma.classify(nm["L"]["tone"], nm["L"]["tone"] - 30, -120, nm["L"]["tone"] - 30, nm["L"]["tone_snr"], nm["phase_spread_deg"])
    check(f"narrowband noise at 997 Hz (snr {nm['L']['tone_snr']}, spread {nm['phase_spread_deg']} deg): not 'alive'",
          v != "alive" and nm["phase_spread_deg"] >= ma.PHASE_SPREAD_MAX, (v, why))

    # ------------------------------------------------------------ synthetic matrix
    print("== synthetic matrix takes (bias toggles at 1 s and 3 s)")
    S = 4
    flat = noise(S, -90)
    t = np.arange(S * RATE) / RATE
    stepsig = np.where((t >= 1.0) & (t < 3.0), 0.01, 0.0)
    a_hp = np.exp(-2 * np.pi * 40 / RATE)  # the codec's 40 Hz high-pass, one pole
    y = np.zeros_like(stepsig)
    prev_x = prev_y = 0.0
    for i, xv in enumerate(stepsig):
        prev_y = a_hp * (prev_y + xv - prev_x)
        prev_x = xv
        y[i] = prev_y
    stepped = noise(S, -90) + y
    noisier = noise(S, -90) + np.where((t >= 1.0) & (t < 3.0), noise(S, -80), 0.0)
    zero = np.zeros(S * RATE)
    rd = os.path.join(tmp, "matrix")
    make_run(rd, "matrix", [("m01-in1la-1a", "IN1L:A", "1a", "none", S, "1000", "3000", flat, zero),
                            ("m02-in1la-2a", "IN1L:A", "2a", "none", S, "1000", "3000", stepped, zero),
                            ("m03-in1la-2b", "IN1L:A", "2b", "none", S, "1000", "3000", noisier, zero),
                            ("m04-in1la-none", "IN1L:A", "none", "none", S, "-", "-", flat, zero)])
    _, errs = mc.check(rd)
    check("matrix run passes the manifest check", not errs, errs)
    bad = os.path.join(tmp, "matrix-bad")
    shutil.copytree(rd, bad)
    with open(os.path.join(bad, "manifest.tsv")) as f:
        txt = f.read()
    with open(os.path.join(bad, "manifest.tsv"), "w") as f:
        f.write(txt.replace("\t1000\t3000\t", "\t4100\t3000\t", 1))
    os.makedirs(os.path.join(bad, "files"))
    with open(os.path.join(bad, "files", "spk-997-m20-2s.wav"), "wb") as f:
        f.write(b"not the tone")
    _, errs = mc.check(bad)
    check("manifest check catches a toggle time outside the take and a wrong tone copy in files/",
          any("not inside the 4 s take" in e for e in errs) and any("files/spk-997-m20-2s.wav" in e for e in errs), errs)
    rep, _ = ma.analyse_run(rd)
    r = {x["name"]: x for x in rep["takes"]}
    check("flat take: no reaction", r["m01-in1la-1a"]["reacts"] is False, r["m01-in1la-1a"])
    check("-40 dBFS bias step through the 40 Hz HPF: reacts (step >= 10 dB)",
          r["m02-in1la-2a"]["reacts"] and r["m02-in1la-2a"]["step_on_db"] >= 10, r["m02-in1la-2a"].get("step_on_db"))
    check("noise +10 dB while biased: reacts (level change about +10 dB)",
          r["m03-in1la-2b"]["reacts"] and 8 <= r["m03-in1la-2b"]["on_minus_off_db"] <= 12, r["m03-in1la-2b"].get("on_minus_off_db"))
    check("take without toggles: no step values", r["m04-in1la-none"].get("step_on_db") is None)

    # ------------------------------------------------------------ synthetic digital loop
    print("== synthetic digital loop")
    if os.path.exists(PLAYED):
        _, p = ma.read_wav(PLAYED)
        cap = np.zeros((7 * RATE, 2), dtype=np.int64)
        cap[50000:50000 + len(p)] = p
        good = os.path.join(tmp, "loop-good.wav")
        write_wav(good, cap[:, 0] / 32768.0, cap[:, 1] / 32768.0)
        v = ma.loop_verdict(good, PLAYED)
        check("exact copy at an offset: PASS", v["pass"], v)
        check("  ... lag 50000 found", v["checks"]["L==played"]["lag"] == 50000, v["checks"]["L==played"])
        cap2 = cap.copy()
        cap2[120000, 0] += 3
        badf = os.path.join(tmp, "loop-3lsb.wav")
        write_wav(badf, cap2[:, 0] / 32768.0, cap2[:, 1] / 32768.0)
        v = ma.loop_verdict(badf, PLAYED)
        check("one sample off by 3 LSB: FAIL", not v["pass"], v)
        cap3 = cap.copy()
        cap3[120000, :] += 1
        onef = os.path.join(tmp, "loop-1lsb.wav")
        write_wav(onef, cap3[:, 0] / 32768.0, cap3[:, 1] / 32768.0)
        check("one sample off by 1 LSB in both channels: PASS (tolerance 1 LSB)", ma.loop_verdict(onef, PLAYED)["pass"])
        half = os.path.join(tmp, "loop-half.wav")
        write_wav(half, cap[:, 0] / 65536.0, cap[:, 1] / 65536.0)
        v = ma.loop_verdict(half, PLAYED)
        check("6 dB low: FAIL (level and content)", not v["pass"] and not v["checks"]["level"]["pass"], v)
    else:
        skip(f"synthetic loop (no {PLAYED})")

    # ------------------------------------------------------------ existing recordings
    print("== existing recordings")
    sweep = os.path.join(REC, "r22sweep")
    if REC and os.path.isdir(sweep):
        m = {f[:-4]: ma.metrics(os.path.join(sweep, f)) for f in sorted(os.listdir(sweep)) if f.endswith(".wav")}
        unc = [v for k, v in m.items() if k.startswith("sw-IN1LB-")]
        con = [(k, v) for k, v in m.items() if k.split("-")[1] in ("IN1LA", "IN2L", "IN2R", "IN1RA") and not k.endswith("IN1RB")]
        lb = max(v["L"]["rms"] for v in unc)
        check(f"IN1L:B (unconnected) floor about -95 dBFS RMS (measured {lb:.1f})", all(-96.5 <= v["L"]["rms"] <= -94 for v in unc))
        check("IN1L:A/IN2L/IN2R/IN1R:A floors -93.5..-86 dBFS RMS and >= 2.5 dB over IN1L:B",
              all(-93.5 <= v["L"]["rms"] <= -86 and v["L"]["rms"] >= lb + 2.5 for _, v in con),
              [(k, v["L"]["rms"]) for k, v in con])
        lbl = max(v["L"]["bands"]["20-100"] for v in unc)
        check("20-100 Hz: connected inputs >= 8 dB over IN1L:B",
              all(v["L"]["bands"]["20-100"] >= lbl + 8 for _, v in con), [(k, v["L"]["bands"]["20-100"]) for k, v in con])
        noref = [v for v in m.values()]
        check("no reference tone detected in any sweep file (R = another input)", not any(v["ref_tone"] for v in noref))
        verdicts = {k: ma.classify(v["L"]["tone"], unconnected=max(u["L"]["tone"] for u in unc), snr=v["L"]["tone_snr"])[0]
                    for k, v in con}
        check("sweep inputs classify 'none' at 997 Hz (nothing played)", set(verdicts.values()) == {"none"}, verdicts)
        # IN1R:B (review A3): bias-dependent noise around f0. Put the played tone on R, as an
        # acoustic take would have it, assume every control quiet (the worst case for the old
        # rules), and it must not come out 'alive': on tone_snr (< 20 dB) and on phase spread.
        rb = sorted(k for k in m if k.startswith("sw-IN1RB-"))
        check("three IN1R:B sweep files present", len(rb) == 3, rb)
        unc_tone = max(u["L"]["tone"] for u in unc)
        for k in rb:
            rate, x = ma.read_wav(os.path.join(sweep, k + ".wav"))
            f = os.path.join(tmp, k + "-ref.wav")
            write_wav(f, x[:, 0] / 32768.0, tone(len(x) / RATE, -20))
            mm = ma.metrics(f)
            on, snr, sp = mm["L"]["tone"], mm["L"]["tone_snr"], mm["phase_spread_deg"]
            v, why = ma.classify(on, on - 30, unc_tone, on - 30, snr, sp)
            check(f"{k}: IN1R:B noise (tone {on}, snr {snr}, spread {sp} deg) with quiet controls: not 'alive'",
                  v != "alive", (v, why))
            check(f"  ... not even with a perfect phase (snr {snr} < {ma.ALIVE_SNR_MIN:g})",
                  ma.classify(on, on - 30, unc_tone, on - 30, snr, 0.0)[0] != "alive")
            check(f"  ... nor with a perfect snr (spread {sp} >= {ma.PHASE_SPREAD_MAX:g} deg)",
                  sp is not None and sp >= ma.PHASE_SPREAD_MAX and ma.classify(on, on - 30, unc_tone, on - 30, 40.0, sp)[0] != "alive")
            check(f"  ... and as recorded (no reference tone): spread None, not 'alive'",
                  m[k]["phase_spread_deg"] is None
                  and ma.classify(m[k]["L"]["tone"], m[k]["L"]["tone"] - 30, unc_tone, m[k]["L"]["tone"] - 30,
                                  m[k]["L"]["tone_snr"], m[k]["phase_spread_deg"])[0] != "alive")
    else:
        skip(f"river22 sweep ({sweep} absent)")
    loop = os.path.join(REC, "r9-loop.wav")
    if REC and os.path.exists(loop) and os.path.exists(PLAYED):
        v = ma.loop_verdict(loop, PLAYED)
        check("river9 loop: PASS (bit-exact, -20.0 dBFS)", v["pass"], v)
        check("  ... L == played exactly (0 LSB)", v["checks"]["L==played"]["max_diff_lsb"] == 0)
    else:
        skip("river9 loop recording absent")
    txt = os.path.join(REC, "r9-txtone.wav")
    if REC and os.path.exists(txt):
        m = ma.metrics(txt)
        check("river9 tone generator: 1000 Hz, 0 dBFS amplitude, L == R",
              abs(m["f0"] - 1000) < 1 and abs(m["L"]["lockin"]) < 0.3 and m["lr_corr"] > 0.9999 and abs(m["rel_db"]) < 0.01, m)
        v = ma.loop_verdict(txt)
        check("  ... loop verdict FAILS it (level 0 dBFS, not -20)", not v["pass"] and v["checks"]["L==R"]["pass"])
    else:
        skip("river9 tone recording absent")
finally:
    shutil.rmtree(tmp)

print(f"\ntest_analyse: {passed} passed, {failed} failed, {skipped} skipped")
sys.exit(1 if failed else 0)
