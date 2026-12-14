#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Compare River packed firmware frames with the V4L2 blocks from the same capture."""
import argparse
from collections import Counter
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
trace = runpy.run_path(str(HERE / 'rds-status.py'))
client = runpy.run_path(str(HERE / 'summarize-rds.py'))


def compare(trace_lines, client_lines):
    expected = Counter()
    for row in trace['groups'](trace_lines, Counter()):
        c = 4 if row[10] & 7 == 4 else 2
        words = tuple(int.from_bytes(row[i:i+2], 'little') for i in range(0, 8, 2))
        expected[(words, c)] += 1
    observed = Counter()
    group = []
    unflagged = 0
    for line in client_lines:
        match = client['RECORD'].fullmatch(line)
        if not match:
            continue
        kind, word, flags = (int(value, 16) for value in match.groups())
        unflagged += not bool(flags & 0x80)
        if kind == 0:
            group = []
        positions = ((0,), (1,), (2, 4), (3,))
        if kind not in positions[len(group)] or flags & 7 != kind:
            group = []
            continue
        group.append((kind, word))
        if len(group) == 4:
            observed[(tuple(word for _, word in group), group[2][0])] += 1
            group = []
    return sum(expected.values()), sum(observed.values()), sum((expected & observed).values()), unflagged


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=argparse.FileType())
    parser.add_argument('blocks', type=argparse.FileType())
    args = parser.parse_args()
    expected, observed, matched, unflagged = compare(args.trace, args.blocks)
    print(f'Firmware groups {expected}, V4L2 groups {observed}, matched {matched}, '
          f'blocks missing conservative error flag {unflagged}')
    # Start and stop can leave a few groups in only one of the two streams.
    return int(not observed or matched < 0.9 * observed or unflagged != 0)


if __name__ == '__main__':
    raise SystemExit(main())
