#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Back up a phone's small partitions from the Nura/postmarketOS initramfs debug shell.

Usage: scripts/debugshell-backup.py <codename> [--host 172.16.42.1] [--list-only]

The phone must be in the debug shell (hold Volume Down at the Nura boot splash);
it then answers telnet on port 23. Everything this script runs on the phone only
reads: cat of /sys files, sha256sum and dd *from* partitions, nc to send them.

For each partition except the big ones (userdata, system, vendor, oem) it:
  1. hashes the partition on the phone,
  2. streams it with `dd | nc -l` and reads exactly the partition size,
  3. hashes the received file and compares.
Output: backups/<codename>/<UTC time>-debugshell/<name>.img, SHA256SUMS,
partitions.txt. An existing folder is never reused. Files end up read-only.
"""
import argparse, datetime, hashlib, os, re, socket, sys, time
import warnings
warnings.filterwarnings("ignore", category=DeprecationWarning)
import telnetlib  # noqa: E402  (deprecated, still in Python 3.12)

SKIP = re.compile(r"^(userdata|system(_[ab])?|vendor(_[ab])?|oem(_[ab])?)$")
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORT = 5555


class Shell:
    def __init__(self, host):
        self.t = telnetlib.Telnet(host, 23, timeout=15)
        time.sleep(1.5)
        self.t.read_very_eager()
        self.n = 0

    def run(self, cmd, timeout=60):
        """Run a command; return (exit status, output). Markers are split so the
        echoed command line never contains them."""
        self.n += 1
        start, end = f"__B{self.n}__", f"__E{self.n}__"
        line = (f"printf '%s\\n' '__B''{self.n}__'; {cmd}; "
                f"printf '%s%s\\n' '__E''{self.n}__' \"$?\"\n")
        self.t.write(line.encode())
        data = self.t.read_until(f"{end}".encode(), timeout).decode(errors="replace")
        if end not in data:
            raise RuntimeError(f"no answer from phone for: {cmd}")
        data += self.t.read_until(b"\n", 5).decode(errors="replace")
        body = data.split(start, 1)[-1]
        out, status = body.rsplit(end, 1)
        lines = [l.rstrip("\r") for l in out.splitlines()]
        # drop the echoed command line fragments and empty lines
        lines = [l for l in lines if l and "__B" not in l and "__E" not in l]
        return int(status.strip() or 1), "\n".join(lines)


def die(msg):
    print(f"ERROR: {msg}", file=sys.stderr)
    sys.exit(1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("codename")
    ap.add_argument("--host", default="172.16.42.1")
    ap.add_argument("--list-only", action="store_true")
    a = ap.parse_args()

    sh = Shell(a.host)
    st, out = sh.run("cat /README 2>/dev/null | head -5; echo; uname -r")
    print(out)
    if st != 0 or "debug shell" not in out:
        die("this does not look like the initramfs debug shell")

    # name -> (device, bytes), from sysfs: does not depend on udev links
    st, out = sh.run(
        "for d in /sys/class/block/*; do "
        "n=$(sed -n 's/^PARTNAME=//p' $d/uevent); [ -n \"$n\" ] || continue; "
        "echo \"$n $(basename $d) $(cat $d/size)\"; done")
    if st != 0 or not out:
        die("could not list partitions")
    parts = {}
    for l in out.splitlines():
        f = l.split()
        if len(f) == 3 and f[2].isdigit():
            parts[f[0]] = (f[1], int(f[2]) * 512)
    if "modemst1" not in parts or "persist" not in parts:
        die(f"modemst1/persist not found; got {sorted(parts)}")

    todo = [(n, d, s) for n, (d, s) in sorted(parts.items()) if not SKIP.match(n)]
    total = sum(s for _, _, s in todo)
    print(f"{len(parts)} partitions on the phone; backing up {len(todo)}, "
          f"{total / 2**20:.1f} MiB")
    if a.list_only:
        for n, d, s in todo:
            print(f"  {n:14} {d:12} {s:>12}")
        return

    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")  # date only
    out_dir, n = os.path.join(REPO, "backups", a.codename, f"{stamp}-debugshell"), 1
    while os.path.exists(out_dir):
        n += 1
        out_dir = os.path.join(REPO, "backups", a.codename, f"{stamp}-debugshell-{n}")
    os.makedirs(out_dir)  # fails if it exists: never reuse a folder
    with open(os.path.join(out_dir, "partitions.txt"), "w") as fp:
        for n, (d, s) in sorted(parts.items()):
            fp.write(f"{n} {d} {s}\n")

    sums, problems = [], []
    for n, d, size in todo:
        st, out = sh.run(f"sha256sum /dev/{d}", timeout=600)
        m = re.match(r"^([0-9a-f]{64})\s", out.splitlines()[-1] if out else "")
        if st != 0 or not m:
            die(f"{n}: sha256sum on the phone failed: {out!r}")
        phone_hash = m.group(1)

        # phone listens, PC connects (the PC firewall is active)
        sh.t.write(f"dd if=/dev/{d} bs=65536 2>/dev/null | nc -l -p {PORT}\n".encode())
        data, h = bytearray(), hashlib.sha256()
        for attempt in range(40):
            try:
                s = socket.create_connection((a.host, PORT), timeout=5)
                break
            except OSError:
                time.sleep(0.25)
        else:
            die(f"{n}: could not connect to nc on the phone")
        s.settimeout(60)
        while len(data) < size:
            chunk = s.recv(min(1 << 20, size - len(data)))
            if not chunk:
                break
            data += chunk
        s.close()
        sh.t.read_very_eager()
        if len(data) != size:
            die(f"{n}: received {len(data)} of {size} bytes")
        h.update(data)
        if h.hexdigest() != phone_hash:
            die(f"{n}: hash mismatch (phone {phone_hash}, PC {h.hexdigest()})")
        path = os.path.join(out_dir, f"{n}.img")
        with open(path, "xb") as fp:
            fp.write(data)
        os.chmod(path, 0o444)
        sums.append(f"{phone_hash}  {n}.img")
        if not data.strip(b"\x00"):
            problems.append(f"{n} is all zeros")
        print(f"  ok {n:14} {size:>12} bytes")
        time.sleep(0.3)

    with open(os.path.join(out_dir, "SHA256SUMS"), "w") as fp:
        fp.write("\n".join(sums) + "\n")
    print(f"\nBacked up {len(sums)} partitions to {out_dir}")
    for p in problems:
        print(f"  note: {p}")
    print("Copy this folder to a second disk.")


if __name__ == "__main__":
    main()
