#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Listing and checks for a folder made by scripts/river-rootfs-backup.sh. PC only: this
program never contacts a phone.

Usage: river-rootfs-listing.py make  <folder>   write listing.jsonl and differences.txt
       river-rootfs-listing.py check <folder>   compare the archive with both; write nothing

listing.jsonl has one JSON object per archive entry, in archive order: path, type, mode, uid,
gid, size, mtime (text, all decimals), link target, SHA-256 of the content, xattrs (hex), ACLs, capabilities.
Bytes of a name that are not UTF-8 appear as \\udcXX (Python's surrogateescape), and
json.loads gives them back unchanged.

Both commands also compare the archive with the lists that `find | stat` took on the phone
before and after the copy. An entry that did not change between the two lists (same inode,
change time, size, owner, mode) must be in the archive with the same values. Entries that did
change are normal on a running system: they go to differences.txt.
"""
from decimal import Decimal, ROUND_FLOOR
import hashlib
import json
from pathlib import Path
import re
import stat
import struct
import subprocess
import sys
import tarfile

ARCHIVE = "rootfs-and-boot.tar.zst"
TYPES = {tarfile.DIRTYPE: "dir", tarfile.SYMTYPE: "symlink", tarfile.LNKTYPE: "hardlink",
         tarfile.CHRTYPE: "char", tarfile.BLKTYPE: "block", tarfile.FIFOTYPE: "fifo"}
FMT = {stat.S_IFREG: "file", stat.S_IFDIR: "dir", stat.S_IFLNK: "symlink",
       stat.S_IFCHR: "char", stat.S_IFBLK: "block", stat.S_IFIFO: "fifo",
       stat.S_IFSOCK: "socket"}
CAPS = ("chown dac_override dac_read_search fowner fsetid kill setgid setuid setpcap "
        "linux_immutable net_bind_service net_broadcast net_admin net_raw ipc_lock ipc_owner "
        "sys_module sys_rawio sys_chroot sys_ptrace sys_pacct sys_admin sys_boot sys_nice "
        "sys_resource sys_time sys_tty_config mknod lease audit_write audit_control setfcap "
        "mac_override mac_admin syslog wake_alarm block_suspend audit_read perfmon bpf "
        "checkpoint_restore").split()
RECORD = re.compile(rb"([0-9a-f]+) (\d+) (\d+) (\d+) (-?\d+) (-?\d+) (\d+) (.+)", re.S)


class Bad(Exception):
    """The archive or a list cannot be trusted."""


class Tap:
    """Pass a stream on, counting its bytes and keeping the last ones."""
    def __init__(self, f):
        self.f, self.total, self.tail = f, 0, b""

    def read(self, n):
        data = self.f.read(n)
        self.total += len(data)
        self.tail = (self.tail + data)[-65536:]
        return data


def capabilities(raw):
    """Readable form of a security.capability value (linux/capability.h, v2 and v3)."""
    if len(raw) not in (20, 24):
        return "unknown format"
    magic, p0, i0, p1, i1 = struct.unpack("<5I", raw[:20])
    def names(bits):
        return ",".join(f"cap_{CAPS[b]}" if b < len(CAPS) else f"cap_{b}"
                        for b in range(64) if bits >> b & 1) or "none"
    text = f"permitted={names(p0 | p1 << 32)} inheritable={names(i0 | i1 << 32)}"
    return text + (" effective" if magic & 1 else "")


def whole_seconds(text):
    """Seconds as stat %Y gives them: rounded down, also before 1970."""
    return int(Decimal(text).to_integral_value(ROUND_FLOOR))


def entries(folder):
    """Yield one dict per archive entry; raise Bad unless the archive ends as tar ends it."""
    proc = subprocess.Popen(["zstd", "-dcq", "--", str(folder / ARCHIVE)], stdout=subprocess.PIPE)
    tap, end = Tap(proc.stdout), 0
    try:
        with tarfile.open(fileobj=tap, mode="r|", bufsize=1 << 20) as tf:
            for ti in tf:
                kind = "file" if ti.isreg() else TYPES.get(ti.type)
                if kind is None:
                    raise Bad(f"unknown entry type {ti.type!r}: {ti.name!r}")
                e = {"path": ti.name, "type": kind, "mode": f"{ti.mode & 0o7777:04o}",
                     "uid": ti.uid, "gid": ti.gid, "size": ti.size,
                     # tar's own text: a float would round 1.999999999 up to 2
                     "mtime": ti.pax_headers.get("mtime", str(ti.mtime))}
                end = ti.offset_data
                if kind == "file":
                    h, got, src = hashlib.sha256(), 0, tf.extractfile(ti)
                    while block := src.read(1 << 20):
                        h.update(block)
                        got += len(block)
                    if got != ti.size:
                        raise Bad(f"archive is truncated inside {ti.name!r}")
                    e["sha256"] = h.hexdigest()
                    end += (ti.size + 511) // 512 * 512
                elif kind in ("symlink", "hardlink"):
                    e["link"] = ti.linkname
                elif kind in ("char", "block"):
                    e["device"] = [ti.devmajor, ti.devminor]
                for key, value in sorted(ti.pax_headers.items()):
                    if key.startswith("SCHILY.xattr."):
                        raw = value.encode("utf-8", "surrogateescape")
                        name = key[len("SCHILY.xattr."):]
                        e.setdefault("xattrs", {})[name] = raw.hex()
                        if name == "security.capability":
                            e["capabilities"] = capabilities(raw)
                    elif key.startswith("SCHILY.acl."):
                        e.setdefault("acls", {})[key[len("SCHILY.acl."):]] = value
                yield e
        while tap.read(1 << 20):
            pass
    except (tarfile.TarError, EOFError) as err:
        raise Bad(f"archive is truncated or damaged: {err}") from err
    finally:
        proc.stdout.close()
        rc = proc.wait()
    if rc != 0:
        raise Bad(f"zstd could not read the archive to its end (exit {rc})")
    # tar ends an archive with two zero blocks, then pads with zeros. Python's reader accepts
    # an archive without them, so look at the bytes after the last entry.
    rest = tap.total - end
    if not 1024 <= rest <= len(tap.tail) or any(tap.tail[-rest:]):
        raise Bad("archive is truncated: no end-of-archive marker after the last entry")


def phone_list(path):
    """{entry path: (mode, uid, gid, size, mtime, ctime, inode)} from a list of the phone."""
    records = path.read_bytes().split(b"//\n")
    if records[-2:] != [b"end", b""]:
        raise Bad(f"{path.name} is truncated: no end line")
    out = {}
    for rec in records[:-2]:
        m = RECORD.fullmatch(rec)
        if not m:
            raise Bad(f"{path.name}: cannot read the record {rec[:120]!r}")
        out[m[8].decode("utf-8", "surrogateescape")] = (int(m[1], 16), *map(int, m.groups()[1:7]))
    return out


def against_phone(folder, archive):
    """Compare with both lists; return (errors, notes)."""
    before = phone_list(folder / "phone-before.lst")
    after = phone_list(folder / "phone-after.lst")
    excluded = tuple(f"./{x}/" for x in (folder / "excluded.txt").read_text().split())
    errors = [f"excluded but in the archive: {p!r}" for p in archive if p.startswith(excluded)]
    notes, unknown = [], 0
    for path in sorted(before.keys() | after.keys()):
        if path.startswith(excluded):
            continue
        b, a, e = before.get(path), after.get(path), archive.get(path)
        st = a or b
        kind = FMT.get(stat.S_IFMT(st[0]))
        if kind == "socket":
            if e is None:
                notes.append(f"socket, not archived: {path!r}")
                continue
        wrong = []
        if e is None:
            wrong.append("missing from the archive")
        else:
            if e["type"] not in (kind, "hardlink"):
                wrong.append(f"type {e['type']}, phone {kind}")
            for name, got, want in (("mode", int(e["mode"], 8), stat.S_IMODE(st[0])),
                                    ("uid", e["uid"], st[1]), ("gid", e["gid"], st[2]),
                                    ("mtime", whole_seconds(e["mtime"]), st[4])):
                if got != want:
                    wrong.append(f"{name} {got}, phone {want}")
            if e["type"] == "file" and e["size"] != st[3]:
                wrong.append(f"size {e['size']}, phone {st[3]}")
        if a == b:
            errors += [f"{w}: {path!r}" for w in wrong]
        else:
            notes.append("changed while copying"
                         + (f" ({'; '.join(wrong)})" if wrong else "") + f": {path!r}")
    for path in archive:
        if path not in before and path not in after:
            unknown += 1
            notes.append(f"in the archive only, came and went while copying: {path!r}")
    if unknown > max(200, len(archive) // 100):
        errors.append(f"{unknown} archive entries are in neither list of the phone: lists incomplete?")
    return errors, notes


def line_of(e):
    return json.dumps(e, separators=(",", ":")) + "\n"


def run(command, folder):
    listing, errors, archive = folder / "listing.jsonl", [], {}
    with open(listing, "x" if command == "make" else "r", encoding="ascii") as f:
        for e in entries(folder):
            if e["path"] in archive:
                errors.append(f"twice in the archive: {e['path']!r}")
            archive[e["path"]] = e
            if command == "make":
                f.write(line_of(e))
            elif f.readline() != line_of(e):
                errors.append(f"listing.jsonl differs from the archive at entry {len(archive)}: {e['path']!r}")
                break   # every later line would differ as well
        else:
            if command == "check" and f.readline():
                errors.append("listing.jsonl has more entries than the archive")
    if not archive:
        raise Bad("the archive is empty")
    if not errors:
        errors, notes = against_phone(folder, archive)
        text = "".join(n + "\n" for n in notes)
        if command == "make":
            with open(folder / "differences.txt", "x", encoding="utf-8") as f:
                f.write(text)
        elif (folder / "differences.txt").read_text(encoding="utf-8") != text:
            errors.append("differences.txt does not match the archive and the lists")
    for e in errors[:20]:
        print(f"PROBLEM {e}", file=sys.stderr)
    if len(errors) > 20:
        print(f"... and {len(errors) - 20} more", file=sys.stderr)
    if errors:
        return 1
    with_x = sum("xattrs" in e for e in archive.values())
    with_c = sum("capabilities" in e for e in archive.values())
    with_a = sum("acls" in e for e in archive.values())
    print(f"{len(archive)} entries, complete to the end marker; {with_x} with xattrs, {with_c} "
          f"with capabilities, {with_a} with ACLs; {len(notes)} line(s) in differences.txt")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("make", "check"):
        sys.exit(__doc__)
    try:
        sys.exit(run(sys.argv[1], Path(sys.argv[2])))
    except (Bad, OSError) as err:
        sys.exit(f"ERROR: {err}")
