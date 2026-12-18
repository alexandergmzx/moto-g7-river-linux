#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Judge a riverX08 proximity run. Usage: analyse_prox.py prox.jsonl

The emitter is called alive when the reading follows its drive current: median at 14 mA minus
median at 2 mA, in both passes, at least 20 counts and six times the scatter. The electrical
offset of the chip (about 100 counts) does not depend on what is in front of the phone.
This needs something to reflect the light: the phone lying face down.

Exit 0 = the question is answered (either way), 1 = not answered, 2 = unusable file.
"""
import json
import statistics as st
import sys
from pathlib import Path

MIN_STEP = 20
REQUIRED = ('off-d5', 'off-d0', 'off-d6', 'on30-d5', 'on30-d0', 'on30-d6', 'after-d5')
# What the registers must read back for the defaults (river29's settings)
EXPECT = {'cfg1': 0x25, 'cfg4': 0x3d, 'test3': 0xc4, 'cfg6': 0x3f, 'intenab': 0,
          'pcfg0': 0xaf, 'prate': 0x1f}


def enabled(ldo):
    """True or False from the enable bit; None if the block was not readable."""
    value = (ldo or {}).get('enable')
    return None if value is None else bool(value & 0x80)


def describe(ldo):
    if enabled(ldo) is None:
        return 'not readable'
    return (f"{'ON' if enabled(ldo) else 'off'} (enable 0x{ldo['enable']:02x}, status "
            f"0x{ldo.get('status') or 0:02x}, range 0x{ldo.get('range') or 0:02x}, "
            f"vset 0x{ldo.get('vset') or 0:02x}, mode 0x{ldo.get('mode') or 0:02x})")


def scatter(values):
    mid = st.median(values)
    return 1.4826 * st.median(abs(v - mid) for v in values)


def step(table, number, low, high):
    """(difference of the medians, clear enough?)"""
    a, b = table[number, low], table[number, high]
    diff = st.median(b) - st.median(a)
    return diff, diff >= max(MIN_STEP, 6 * max(scatter(a), scatter(b)))


def follows_drive(table, state):
    """True in both passes, False in both, or None if they disagree."""
    clear = {step(table, n, f'{state}-d0', f'{state}-d6')[1] for n in (1, 2)}
    return clear.pop() if len(clear) == 1 else None


def judge(records):
    """Return (code, verdict, notes)."""
    variants = [r for r in records if r['kind'] == 'variant']
    table = {(r['number'], r['name']): [s['prox'] for s in r['samples']] for r in variants}
    start = next((r for r in records if r['kind'] == 'start'), {})
    first = next((r['rails'] for r in records if r['kind'] == 'rails'), {})
    stopped = next((r['reason'] for r in records if r['kind'] == 'stop'), None)
    notes = []

    if stopped:
        notes.append(f'stopped early: {stopped}')
    restored = next((r for r in records if r['kind'] == 'restored'), None)
    if restored is None or restored['problems']:
        notes.append(f"the sensor was not put back: {restored['problems'] if restored else 'no record'}")
    missing = [f'{n} {name}' for n in (1, 2) for name in REQUIRED if not table.get((n, name))]
    if missing:
        return 1, 'INCONCLUSIVE: missing variants: ' + ', '.join(missing), notes

    # A variant that ran with other settings than its name says would spoil the comparison
    wrong = []
    for r in variants:
        p = r['params']
        want = (p.get('pgain', 0) << 6 | p.get('drive', 5), p.get('vled_mode', 0))
        if any((s.get('pcfg1'), s.get('vled_mode')) != want for s in r['samples']):
            wrong.append(f"{r['number']} {r['name']}")
    if wrong:
        return 1, 'INCONCLUSIVE: the settings read back differ from the variant: ' + ', '.join(wrong), notes

    for r in variants:
        if r['name'] == 'off-d5':
            for key, want in EXPECT.items():
                got = {s.get(key) for s in r['samples']}
                if got != {want}:
                    notes.append(f"pass {r['number']}: {key} reads {sorted(got, key=str)}, expected 0x{want:02x}")
        if any(s.get('cal_ret') for s in r['samples']):
            notes.append(f"pass {r['number']} {r['name']}: offset calibration failed")
        flags = [s['status'] & 0x43 for s in r['samples']]
        if any(flags):
            notes.append(f"pass {r['number']} {r['name']}: saturated in {sum(map(bool, flags))} of {len(flags)}")
    # If this one does not read as expected, the enable bit cannot be trusted for L10 either
    trusted = True
    if enabled(first.get('l6')) is not True:
        notes.append('reference rail L6 does not read as on')
        trusted, first = False, {}
    before = enabled(first.get('l10'))
    during = [trusted and enabled(r['rails']['l10']) for r in variants if r['name'].startswith('on30-d')]
    after = [enabled(r['rails']['l10']) for r in variants if r['name'] == 'after-d5']
    off, on = follows_drive(table, 'off'), follows_drive(table, 'on30')
    rise = all(step(table, n, 'off-d5', 'on30-d5')[1] for n in (1, 2))
    fall = all(step(table, n, 'after-d5', 'on30-d5')[1] for n in (1, 2))

    if off is None or on is None:
        return 1, 'INCONCLUSIVE: the two passes disagree; repeat with the phone left still', notes
    if off:
        return 0, ('NOT L10: the reading follows the drive current without it, so the emitter has '
                   'power; look at offset, gain and the near level'), notes
    if on and rise and fall:
        if before is False and all(during):
            return 0, ('L10 FEEDS THE EMITTER: no response without it, clear response with it, '
                       'and the PMIC shows the rail off before and on during'), notes
        return 0, ('L10 MATTERS: no response without the request and a clear one with it, but the '
                   'PMIC readings do not show the rail going from off to on'), notes
    if on:
        return 1, 'INCONCLUSIVE: the drive current shows, but not against the runs without L10', notes
    moved = [abs(st.median(table[n, 'on30-d5']) - st.median(table[n, 'off-d5'])) for n in (1, 2)]
    if rise or min(moved) >= MIN_STEP:
        return 1, ('INCONCLUSIVE: L10 changes the reading, but the reading does not follow the drive '
                   'current; look for saturation in the table'), notes
    if start.get('pose') != 'face-down':
        return 1, ('INCONCLUSIVE: no response with L10 on, and the phone was not confirmed face '
                   'down: there may have been nothing to reflect'), notes
    if during and all(during):
        if before and not any(after):
            notes.append('L10 was on at boot and off after the first release')
        return 0, ('NOT L10 ALONE: the rail reads on and the emitter still shows no response; '
                   'another supply or a setting'), notes
    return 1, 'INCONCLUSIVE: no response, and the PMIC does not confirm that L10 was on', notes


def main():
    try:
        records = [json.loads(line) for line in Path(sys.argv[1]).read_text(encoding='utf-8').splitlines()]
    except (IndexError, OSError, ValueError) as exc:
        print(f'unusable: {exc}')
        return 2
    for r in records:
        if r['kind'] == 'start':
            print(f"{r['release']}, pose {r['pose']}")
        elif r['kind'] == 'rails':
            for name in ('l10', 'l6', 'l22'):
                print(f"before the test, {name}: {describe(r['rails'].get(name))}")
            print(f"regulator summary: {r['rails'].get('summary', 'not readable')}")
        elif r['kind'] == 'variant' and r['samples']:
            v = [s['prox'] for s in r['samples']]
            s = r['samples'][-1]
            status = 0
            for x in r['samples']:
                status |= x['status']
            offset = s['poffl'] * (-1 if s['poffh'] & 1 else 1)
            print(f"{r['number']} {r['name']:11s} n={len(v):2d} median {st.median(v):6.1f} range {min(v)}-{max(v)} "
                  f"status 0x{status:02x} offset {offset:+d} light {r['light']} L10 {describe(r['rails'].get('l10'))}")
    code, verdict, notes = judge(records)
    for note in notes:
        print('note:', note)
    print('VERDICT:', verdict)
    return code


if __name__ == '__main__':
    sys.exit(main())
