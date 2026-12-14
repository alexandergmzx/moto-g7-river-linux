#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Summarize block output from fm-radio rds and validate repeated station names."""
from collections import Counter, defaultdict
import re
import sys

RECORD = re.compile(r'block=([0-7]) data=([0-9a-f]{4}) flags=([0-9a-f]{2})\s*$')


def summarize(lines):
    counts = Counter()
    segments = defaultdict(lambda: [Counter() for _ in range(4)])
    group = []
    for line in lines:
        match = RECORD.fullmatch(line)
        if not match:
            continue
        kind, data, flags = (int(value, base) for value, base in zip(match.groups(), (10, 16, 16)))
        counts['blocks'] += 1
        bad = bool(flags & 0x80) or kind == 7 or flags & 7 != kind
        counts['errors'] += bad
        counts['corrected'] += bool(flags & 0x40) and not bad
        if kind == 0:
            group = []
        expected = (0,), (1,), (2, 4), (3,)
        if bad or kind not in expected[len(group)]:
            group = []
            continue
        group.append((kind, data))
        if len(group) != 4:
            continue
        (_, pi), (_, info), (c, ca), (_, pair) = group
        group = []
        if (c == 4) != bool(info & 0x800):
            continue
        counts['valid_groups'] += 1
        if pi and not info & 0xf000 and (c != 4 or ca == pi):
            segments[pi][info & 3][pair.to_bytes(2, 'big')] += 1
    names = {}
    for pi, parts in segments.items():
        if all(len(part) == 1 and next(iter(part.values())) >= 2 for part in parts):
            name = b''.join(next(iter(part)) for part in parts)
            if name.strip() and all(32 <= byte <= 126 for byte in name):
                names[pi] = name.decode('ascii').rstrip()
    return counts, names


if __name__ == '__main__':
    counts, names = summarize(sys.stdin)
    print(f'{counts["blocks"]} blocks, {counts["errors"]} flagged errors, '
          f'{counts["corrected"]} corrected, {counts["valid_groups"]} valid groups')
    for pi, name in sorted(names.items()):
        print(f'Repeated PS for PI {pi:04x}: {name}')
