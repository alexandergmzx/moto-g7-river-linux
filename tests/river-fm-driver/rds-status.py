#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Report original WCNSS RDS status bytes from an X05 dynamic-debug trace."""
from collections import Counter, defaultdict
import re
import struct
import sys

RX = re.compile(r'\bradio-wcnss-fm\b[^\n]*?: rx ([0-9a-f]{2}(?: [0-9a-f]{2})*)\s*$', re.I)


def frames(lines):
    for line in lines:
        hit = RX.search(line)
        if hit:
            yield bytes.fromhex(hit[1])


def groups(lines, counters):
    for frame in frames(lines):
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


def firmware_ps(lines):
    names = defaultdict(Counter)
    for frame in frames(lines):
        if len(frame) < 18 or frame[0] != 9 or frame[1] < 16 or not frame[9]:
            continue
        name = frame[10:18]
        if name.strip() and all(32 <= letter <= 126 for letter in name):
            names[frame[2:4].hex()][name.decode('ascii').rstrip()] += 1
    return names


def packed_evidence(lines):
    rows = list(groups(lines, Counter()))
    positions = [Counter(row[8 + i] & 7 for row in rows) for i in range(4)]
    # Report station-name slot agreement even if the programme service is
    # dynamic or the decoder has conflicting votes for a full station name.
    match_counts = defaultdict(Counter)
    independent = firmware_ps(lines)
    for row in rows:
        pi_bytes = row[:2].hex()
        info = int.from_bytes(row[2:4], 'little')
        if info >> 11 != 0 or pi_bytes not in independent:
            continue
        slot = info & 3
        text = row[6:8][::-1]
        for name in independent[pi_bytes]:
            expected = name.ljust(8).encode('ascii')[slot * 2:slot * 2 + 2]
            if text == expected:
                match_counts[(pi_bytes, name)][slot] += 1
    return positions, independent, match_counts


def radiotext_evidence(lines):
    events = defaultdict(Counter)
    for frame in frames(lines):
        if len(frame) < 8 or frame[0] != 10 or frame[1] < 6:
            continue
        text = frame[7:min(len(frame), frame[1] + 2, 71)].split(b'\r', 1)[0]
        if text.strip():
            events[(frame[2:4].hex(), frame[6] & 1)][text] += 1
    matched = defaultdict(set)
    for row in groups(lines, Counter()):
        _, info, third, fourth = (int.from_bytes(row[i:i + 2], 'little')
                                  for i in range(0, 8, 2))
        kind, slot = info >> 11, info & 15
        if kind not in (4, 5):
            continue
        key = row[:2].hex(), (info >> 4) & 1
        data = struct.pack('>HH', third, fourth) if kind == 4 else struct.pack('>H', fourth)
        offset = slot * len(data)
        for text in events.get(key, {}):
            prefix = text[offset:offset + len(data)]
            if len(prefix) == len(data) and prefix.strip() and prefix == data:
                matched[key, text].add(offset)
    return events, matched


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
    positions, independent, matches = packed_evidence(lines)
    for block, values in zip('ABCD', positions):
        print(f'Packed trailer {block}, low three bits {dict(sorted(values.items()))}')
    for pi, names in sorted(independent.items()):
        for name, count in names.most_common():
            slots = matches.get((pi, name), {})
            print(f'Firmware PS raw PI bytes {pi}, count {count}, '
                  f'raw matching slots {dict(sorted(slots.items()))}: {name!r}')
    events, matched = radiotext_evidence(lines)
    for (pi, ab), texts in sorted(events.items()):
        for value, count in texts.most_common():
            offsets = matched.get(((pi, ab), value), set())
            print(f'Firmware RT raw PI bytes {pi}, A/B {ab}, count {count}, '
                  f'packed matching offsets {sorted(offsets)}')
    return 0 if counters['groups'] else 2


if __name__ == '__main__':
    sys.exit(main())
