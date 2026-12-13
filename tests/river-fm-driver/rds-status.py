#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Report original WCNSS RDS status bytes from an X05 dynamic-debug trace."""
from collections import Counter, defaultdict
import re
import sys

RX = re.compile(r'\bradio-wcnss-fm\b[^\n]*?: rx ([0-9a-f]{2}(?: [0-9a-f]{2})*)\s*$', re.I)


def groups(lines, counters):
    for line in lines:
        hit = RX.search(line)
        if not hit:
            continue
        frame = bytes.fromhex(hit[1])
        if len(frame) < 3 or frame[0] != 0x08:
            continue
        plen, declared = frame[1:3]
        if not 1 <= declared <= 21 or plen not in (1 + 12 * declared, 253):
            counters['other_layout'] += 1
            continue
        if len(frame) > 2 + plen:
            counters['overlength'] += 1
            continue
        # fm_dispatch logs at most 64 bytes. Its length byte and count stay
        # intact, but the last group in the logged prefix may be incomplete.
        if len(frame) < 2 + plen and len(frame) != 64:
            counters['short'] += 1
            continue
        complete = min(declared, (len(frame) - 3) // 12)
        counters['frames'] += 1
        counters['groups'] += complete
        counters['unlogged_groups'] += declared - complete
        for n in range(complete):
            offset = 3 + 12 * n
            yield frame[offset:offset + 12]


def inspect(lines):
    counters = Counter()
    statuses = [Counter() for _ in range(4)]
    pi_counts = Counter()
    for group in groups(lines, counters):
        for block, frequency in enumerate(statuses):
            frequency[group[3 * block + 2]] += 1
        pi_counts[int.from_bytes(group[:2], 'big')] += 1
    return counters, statuses, pi_counts


def compare_layouts(lines):
    rows = list(groups(lines, Counter()))
    layouts = (
        ('interleaved big-endian', (0, 3, 6, 9), 'big'),
        ('packed little-endian', (0, 2, 4, 6), 'little'),
        ('packed big-endian', (0, 2, 4, 6), 'big'),
    )
    for label, offsets, byteorder in layouts:
        words = [tuple(int.from_bytes(row[i:i + 2], byteorder) for i in offsets)
                 for row in rows]
        if not words:
            continue
        pi, count = Counter(a for a, _, _, _ in words).most_common(1)[0]
        segments = defaultdict(Counter)
        group_types = Counter()
        for a, b, c, d in words:
            if a != pi:
                continue
            group_type = b >> 11
            group_types[group_type] += 1
            if group_type in (0, 1) and (group_type == 0 or c == pi):
                token = d.to_bytes(2, 'big')
                if all(32 <= letter <= 126 for letter in token):
                    segments[b & 3][token] += 1
        evidence = []
        for i in range(4):
            pair = segments[i].most_common(2)
            if not pair or pair[0][1] < 2 or (len(pair) == 2 and pair[1][1] == pair[0][1]):
                break
            evidence.append(pair[0][0])
        name = b''.join(evidence).decode('ascii').rstrip() if len(evidence) == 4 else None
        yield label, count, len(rows), group_types, len(segments), name


def main():
    lines = list(sys.stdin)
    counters, statuses, pis = inspect(lines)
    for key in ('frames', 'groups', 'unlogged_groups', 'other_layout', 'overlength', 'short'):
        print(f'{key} {counters[key]}')
    print('Candidate interleaved status offsets')
    for block, status in zip('ABCD', statuses):
        values = ' '.join(f'0x{k:02x}={n}' for k, n in sorted(status.items()))
        print(f'{block} {values or "no data"}')
    if pis:
        print(f'PI candidates {len(pis)}, leading count {max(pis.values())}/{counters["groups"]}')
    print('Payload comparison, without assessing block integrity')
    for label, count, total, types, coverage, name in compare_layouts(lines):
        print(f'{label}: leading PI {count}/{total}, types {dict(sorted(types.items()))}, printable PS segments {coverage}/4')
        if name:
            print(f'{label}: tentative station name {name!r}')
    return 0 if counters['groups'] else 2


if __name__ == '__main__':
    sys.exit(main())
