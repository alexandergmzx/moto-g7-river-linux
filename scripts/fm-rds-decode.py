#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Desktop decoder for a `river-fm.py rds` log (or any river-fm.py / river-radio daemon log).
# Reads the raw frames printed as "<t> event <hex>" and "<t>   <- <hex>" and reports:
#  - raw RDS group events (0x08), parsed with both layouts that disagree downstream
#    (docs/research/river-fm-driver-2026-12-12.md section 4.6):
#      uapi:   payload[0] = num_rds_grps, then per group 4 x {msb, lsb, blockStatus}
#              (struct hci_ev_rds_rx_data, radio-iris.h U:448-461)
#      driver: blocks from payload[1], 2 bytes each, LSB first, no status
#              (hci_ev_raw_rds_group_data, radio-iris.c R:2667-2685); payload[0] is taken as a
#              group count when the length fits 1 + 8 x n, else one group
#    For each layout: groups, PI consistency, group-type histogram, and PI / PS / RT assembled
#    with a vote per character position. Score = PI share x share of printable PS/RT
#    characters; a wrong layout gives no stable PI or no readable text.
#  - firmware-decoded PS (event 0x09, CC of 0x4C0B) and RT (event 0x0A, CC of 0x4C0C), laid out
#    as hci_ev_prg_service / hci_ev_radio_text (U:463-480; R:2897-2950). The PI byte order is
#    itself unsettled (U: LE16; R: byte 0 = high), so both readings are printed.
#  - RDS lock events (0x02).
#
# Usage: fm-rds-decode.py <log> [<log> ...]   ('-' reads stdin). Exit 0 if any frame was parsed.
import collections, re, struct, sys

LINE = re.compile(r'^\s*\d+\.\d+\s+(?:event|<-)\s+((?:[0-9a-f]{2}\s*)+)$')
GROUP_NAMES = [f'{n}{v}' for n in range(16) for v in 'AB']


def frames(lines):
    for ln in lines:
        m = LINE.match(ln.rstrip('\n'))
        if m:
            yield bytes.fromhex(m.group(1))


def groups_uapi(p):
    if not p:
        return []
    n = p[0]
    if n == 0 or 1 + 12 * n > len(p):
        return []
    out = []
    for g in range(n):
        o = 1 + 12 * g
        blocks = [(p[o + 3 * i] << 8) | p[o + 3 * i + 1] for i in range(4)]
        status = [p[o + 3 * i + 2] for i in range(4)]
        out.append((blocks, status))
    return out


def groups_driver(p):
    n = p[0] if p else 0
    if n >= 1 and len(p) == 1 + 8 * n:
        count = n
    elif len(p) >= 9:
        count = 1
    else:
        return []
    out = []
    for g in range(count):
        o = 1 + 8 * g
        blocks = [p[o + 2 * i] | (p[o + 2 * i + 1] << 8) for i in range(4)]
        out.append((blocks, None))
    return out


def rds_char(c):
    return chr(c) if 0x20 <= c < 0x7F else ('.' if c else ' ')


class Assembler:
    """PI / PTY / PS / RT from whole groups, one vote per character position."""

    def __init__(self):
        self.pi = collections.Counter()
        self.types = collections.Counter()
        self.pty = collections.Counter()
        self.ps = [collections.Counter() for _ in range(8)]
        # RT kept apart per A/B flag (block B bit 4): a flag toggle means a new text
        self.rt = {ab: [collections.Counter() for _ in range(64)] for ab in (0, 1)}
        self.n = 0

    def add(self, blocks):
        a, b, c, d = blocks
        self.n += 1
        self.pi[a] += 1
        gtype, ver = b >> 12, (b >> 11) & 1
        self.types[GROUP_NAMES[gtype * 2 + ver]] += 1
        self.pty[(b >> 5) & 0x1F] += 1
        if gtype == 0:
            addr = b & 3
            for i, ch in enumerate((d >> 8, d & 0xFF)):
                self.ps[addr * 2 + i][ch] += 1
        elif gtype == 2:
            addr = b & 0xF
            chars = (c >> 8, c & 0xFF, d >> 8, d & 0xFF) if ver == 0 else (d >> 8, d & 0xFF)
            for i, ch in enumerate(chars):
                self.rt[(b >> 4) & 1][addr * len(chars) + i][ch] += 1

    @staticmethod
    def text(slots):
        s = ''
        for cnt in slots:
            if not cnt:
                s += '_'
                continue
            ch = cnt.most_common(1)[0][0]
            if ch == 0x0D:
                break
            s += rds_char(ch)
        return s.rstrip('_')

    def report(self, name):
        print(f'[{name}] groups {self.n}')
        if not self.n:
            return 0.0, 0
        pi, hits = self.pi.most_common(1)[0]
        share = hits / self.n
        print(f'  PI {pi:04X} in {hits}/{self.n} groups ({share:.0%}); other PIs '
              + (' '.join(f'{k:04X}x{v}' for k, v in self.pi.most_common(4)[1:]) or 'none'))
        print('  group types', ' '.join(f'{k}x{v}' for k, v in sorted(self.types.items())))
        print(f'  PTY {self.pty.most_common(1)[0][0]} (most common)')
        print(f'  PS "{self.text(self.ps)}"')
        for ab in (0, 1):
            rt = self.text(self.rt[ab])
            if rt or ab == 0:
                print(f'  RT "{rt}" (A/B {ab})' if rt else '  RT none (A/B 0)')
        votes = [c for slot in self.ps + self.rt[0] + self.rt[1] for c in slot.elements()]
        good = sum(1 for c in votes if 0x20 <= c < 0x7F or c == 0x0D)
        text_ok = (good + 1) / (len(votes) + 2)
        print(f'  printable PS/RT characters {good}/{len(votes)}')
        return share * text_ok, len(votes)


def fw_ps(p, src, out):
    if len(p) < 8:
        out.append(f'{src}: short PS payload {p.hex(" ")}')
        return
    n = p[7]
    name = p[8:8 + 8 * n]
    out.append(f'{src}: PI le {struct.unpack_from("<H", p)[0]:04X} / be {p[0] << 8 | p[1]:04X}, '
               f'PTY {p[2]}, ps_num {n}, PS "{"".join(map(rds_char, name))}"')


def fw_rt(p, src, out):
    if len(p) < 5:
        out.append(f'{src}: short RT payload {p.hex(" ")}')
        return
    txt = p[5:]
    if 0x0D in txt:
        txt = txt[:txt.index(0x0D)]
    out.append(f'{src}: PI le {struct.unpack_from("<H", p)[0]:04X} / be {p[0] << 8 | p[1]:04X}, '
               f'PTY {p[2]}, A/B {p[4]}, RT "{"".join(map(rds_char, txt)).rstrip()}"')


def main(paths):
    if not paths:
        print('usage: fm-rds-decode.py <log> [<log> ...]'); return 2
    lines = []
    for p in paths:
        lines += (sys.stdin if p == '-' else open(p, errors='replace')).readlines()
    asm = {'uapi': Assembler(), 'driver': Assembler()}
    status = collections.Counter()
    fw, locks, raw, bad = [], collections.Counter(), 0, 0
    total = 0
    for b in frames(lines):
        total += 1
        if len(b) < 2:
            continue
        evt, plen, p = b[0], b[1], b[2:]
        if len(p) != plen:
            bad += 1
        p = p[:plen]
        if evt == 0x08:
            raw += 1
            for blocks, st in groups_uapi(p):
                asm['uapi'].add(blocks)
                status.update(st)
            for blocks, _ in groups_driver(p):
                asm['driver'].add(blocks)
        elif evt == 0x09:
            fw_ps(p, 'event 0x09', fw)
        elif evt == 0x0A:
            fw_rt(p, 'event 0x0a', fw)
        elif evt == 0x02 and p:
            locks[p[0]] += 1
        elif evt == 0x0F and len(p) >= 4:
            op = struct.unpack_from('<H', p, 1)[0]
            if op in (0x4C0B, 0x4C0C):
                if p[3] != 0 or len(p) == 4:
                    fw.append(f'CC {op:#06x}: status {p[3]}, {len(p) - 4} bytes after it')
                elif op == 0x4C0B:
                    fw_ps(p[4:], 'CC 0x4c0b', fw)
                else:
                    fw_rt(p[4:], 'CC 0x4c0c', fw)
    print(f'frames {total}, raw RDS events (0x08) {raw}, length mismatches {bad}')
    print('RDS lock events (0x02):', ' '.join(f'{k}x{v}' for k, v in sorted(locks.items())) or 'none')
    scored = {k: a.report(k) for k, a in asm.items()}
    shares = {k: v[0] for k, v in scored.items()}
    if status:
        print('  uapi blockStatus bytes:', ' '.join(f'{k:#04x}x{v}' for k, v in sorted(status.items())))
    if raw:
        best = max(shares, key=shares.get)
        other = min(shares.values())
        if shares[best] - other < 0.05 or not scored[best][1]:
            print(f'likely layout: undecided (scores {shares["uapi"]:.2f} uapi, '
                  f'{shares["driver"]:.2f} driver; no PS/RT text or a tie); look at the hex by hand')
        elif shares[best] >= 0.5:
            print(f'likely layout: {best} (score {shares[best]:.2f} = PI share x printable text)')
        else:
            print('likely layout: neither scores >= 0.5 (stable PI and printable text); '
                  'look at the hex by hand')
    print(f'firmware-decoded PS/RT ({len(fw)}):')
    for line, n in collections.Counter(fw).most_common():
        print(f'  {n:4d}x {line}')
    return 0 if total else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
