#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""The modules of the riverX15 charge kit, PC only: is riverX15's driver the one that has charged on riverX13?

Compares the two finished qcom_smbx.ko, not their sources: every instruction, every table, and what each reference points to.
Local labels are numbered anew in each build, so a reference is compared by the text or symbol it leads to. This is the reason why the kit
does not repeat the test of the chip's own timer. Also: the switch-off module. Skipped without the kits.
"""
from pathlib import Path
import re
import struct
import subprocess
import sys

REPO = Path(__file__).resolve().parents[3]
KIT = REPO / "build/riverX15-charge"
RELEASE = "7.1.3-riverX15-gdfd7223a42f1"
OLD = REPO / "build/river-charge-controller/module/qcom_smbx.ko"
NEW = REPO / f"build/riverX15/out/modstage/lib/modules/{RELEASE}/kernel/drivers/power/supply/qcom_smbx.ko"
# The only texts that may differ: names of source files in kernel warnings. One module was built outside the kernel tree
PATHS = re.compile(r"^(/\S+/linux/)?(drivers/power/supply/qcom_smbx\.c|qcom_smbx\.c|include/linux/\S+\.h)$")
ALLOC, NOBITS, RELA = 2, 8, 4


def plain(text):
    m = PATHS.match(text)
    return "source " + m[2].rsplit("/", 1)[-1] if m else text


class Module:
    def __init__(self, path):
        self.b = b = Path(path).read_bytes()
        assert b[:6] == b"\x7fELF\x02\x01", path
        at, (count, names) = struct.unpack_from("<Q", b, 40)[0], struct.unpack_from("<HH", b, 60)
        heads = [struct.unpack_from("<IIQQQQIIQQ", b, at + 64 * n) for n in range(count)]
        self.sections = [(self.text(heads[names][4] + h[0]), h) for h in heads]
        table = next(h for _, h in self.sections if h[1] == 2)
        words = self.sections[table[6]][1][4]
        self.symbols = [(self.text(words + s[0]), *s[1:]) for s in struct.iter_unpack("<IBBHQQ", b[table[4]:table[4] + table[5]])]

    def text(self, at):
        return self.b[at:self.b.index(b"\0", at)].decode()

    def data(self, head):
        return b"" if head[1] == NOBITS else self.b[head[4]:head[4] + head[5]]

    def alloc(self):
        return {name: h for name, h in self.sections if h[2] & ALLOC and h[5] and not name.startswith((".note", ".modinfo"))}

    def target(self, number, plus):
        """What a reference leads to: a symbol's name, or for a nameless place its section and the text or bytes there."""
        name, info, _, section, value, _ = self.symbols[number]
        if section == 0:
            return "outside", name, plus
        where, head = self.sections[section]
        if name and not name.startswith((".L", "$")) and info & 15 != 3:
            return "symbol", name, plus
        if ".str" in name or where.startswith(".rodata"):
            text = self.data(head)[value + plus:].split(b"\0", 1)[0]
            if name.startswith(".Lswitch") or not re.fullmatch(rb"[\x01-\x08\n\r\t\x20-\x7e]*", text):
                return "bytes", where, self.data(head)[value + plus:value + plus + 4]
            return "text", where, plain(text.decode())
        return "place", where, value + plus

    def references(self, section):
        for _, h in self.sections:
            if h[1] == RELA and self.sections[h[7]][0] == section:
                for at, info, plus in struct.iter_unpack("<QQq", self.data(h)):
                    yield at, info & 0xffffffff, self.target(info >> 32, plus)

    def objects(self, section):
        """Named tables of a section: their bytes and their references, each at its place inside the table."""
        found = {}
        refs = list(self.references(section))
        for name, info, _, n, value, size in self.symbols:
            if info & 15 == 1 and n < len(self.sections) and self.sections[n][0] == section and not name.startswith(".L"):
                found[name] = (self.data(self.sections[n][1])[value:value + size], [(a - value, t, x) for a, t, x in refs if value <= a < value + size])
        return found

    def strings(self, section):
        head = self.alloc()[section]
        return {plain(s.decode()) for s in re.findall(rb"[\n\t\x20-\x7e]{4,}(?=\0)", self.data(head))}


def same_driver(old, new):
    a, b = Module(old), Module(new)
    first, second = a.alloc(), b.alloc()
    assert set(first) == set(second), set(first) ^ set(second)
    compared = 0
    for name in first:
        if name.startswith(".rela"):
            continue
        if not name.startswith(".rodata"):      # code, data, parameters: byte by byte, and each reference in its place
            assert first[name][5] == second[name][5] and a.data(first[name]) == b.data(second[name]), f"{name} differs"
            x, y = sorted(a.references(name), key=repr), sorted(b.references(name), key=repr)
            assert x == y, f"{name}: references differ: {[p for p in zip(x, y) if p[0] != p[1]][:2]}"
            compared += len(x)
        else:                                   # the constant part lies in another order: by name
            assert a.objects(name) == b.objects(name), f"{name}: tables differ"
            assert a.strings(name) == b.strings(name), a.strings(name) ^ b.strings(name)
    assert ".text" in first and compared > 800, compared
    return compared, first[".text"][5]


def modinfo(field, path):
    return subprocess.run(["modinfo", "-F", field, path], capture_output=True, text=True, check=True).stdout


def main():
    if not KIT.exists() or not NEW.exists():
        print("SKIPPED: no kit here")
        return
    compared, size = same_driver(OLD, NEW)
    print(f"ok    same driver: {size} bytes of code equal, {compared} references lead to the same things")
    # the comparison notices one changed instruction, one changed number in a table, and one changed text
    good = NEW.read_bytes()
    m = Module(NEW)
    text = dict(m.sections)[".text"][4]
    number = next(s for s in m.symbols if s[1] & 15 == 1 and s[5] >= 16 and m.sections[s[3]][0].startswith(".rodata") and not s[0].startswith(".L"))
    word = good.index(b"no confirmation from userspace")
    import tempfile
    for name, at in (("an instruction", text + 5000), (f"the table {number[0]}", m.sections[number[3]][1][4] + number[4] + 8), ("a text", word)):
        with tempfile.NamedTemporaryFile(suffix=".ko") as f:
            f.write(good[:at] + bytes([good[at] ^ 1]) + good[at + 1:])
            f.flush()
            try:
                same_driver(OLD, f.name)
            except AssertionError:
                print(f"ok    notices {name}")
                continue
            raise SystemExit(f"WRONG: {name} was changed and not noticed")
    assert modinfo("vermagic", NEW).startswith(RELEASE + " ") and modinfo("parm", NEW) == modinfo("parm", OLD)
    off = KIT / "off-x15/river_pmi632_off"
    source = REPO / "tests/river-charge-controller/own-charge/off/river_pmi632_off.c"
    assert off.with_suffix(".c").read_bytes() == source.read_bytes(), "off-x15 was built from another source"      # tested by ../own-charge/test_modules.py
    assert modinfo("vermagic", off.with_suffix(".ko")).startswith(RELEASE + " ")
    print("OK: riverX15's driver is the one of riverX13's charges; the switch-off module is for riverX15")


if __name__ == "__main__":
    sys.exit(main())
