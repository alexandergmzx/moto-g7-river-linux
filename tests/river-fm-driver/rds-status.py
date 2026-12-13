#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Report original WCNSS RDS status bytes from an X05 dynamic-debug trace."""
from collections import Counter
import re
import sys

RX = re.compile(r'\bradio-wcnss-fm\b[^\n]*?: rx ([0-9a-f]{2}(?: [0-9a-f]{2})*)\s*$', re.I)


def inspect(lines):
    counters = Counter()
    statuses = [Counter() for _ in range(4)]
    pi_counts = Counter()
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
            for block, frequency in enumerate(statuses):
                frequency[frame[offset + 3 * block + 2]] += 1
            pi_counts[int.from_bytes(frame[offset:offset + 2], 'big')] += 1
    return counters, statuses, pi_counts


def main():
    counters, statuses, pis = inspect(sys.stdin)
    for key in ('frames', 'groups', 'unlogged_groups', 'other_layout', 'overlength', 'short'):
        print(f'{key} {counters[key]}')
    for block, status in zip('ABCD', statuses):
        values = ' '.join(f'0x{k:02x}={n}' for k, n in sorted(status.items()))
        print(f'{block} {values or "no data"}')
    if pis:
        print(f'PI candidates {len(pis)}, leading count {max(pis.values())}/{counters["groups"]}')
    return 0 if counters['groups'] else 2


if __name__ == '__main__':
    sys.exit(main())
