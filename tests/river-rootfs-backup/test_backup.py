#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""scripts/river-rootfs-backup.sh and river-rootfs-listing.py against a made-up phone.

"ssh" is a fake: it opens a private user and mount namespace, builds a small root filesystem
there (own /boot, /proc, /dev, /run, /tmp and a bound /usr, as separate mounts) and runs the
script's command in it unchanged, through a fake sudo. The script runs from a temporary copy
of the repo. No phone, no network.
"""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import stat
import subprocess
import tempfile
import time
import unittest

REPO = Path(__file__).resolve().parents[2]
PIN = "not-a-real-pin"

SSH = r"""#!/bin/bash
# The last argument is the command. The state folder T decides what goes wrong.
for a; do cmd=$a; done
echo "$cmd" | head -c 300 | tr '\n' ' ' >>"$T/calls"; echo >>"$T/calls"
[[ ! -e $T/ssh-down ]] || { echo "connection refused" >&2; exit 255; }
phone() { unshare -Urm --propagation private bash "$T/enter" "$1"; }
[[ $cmd == *"tar --one-file-system"* ]] || { phone "$cmd"; exit; }
[[ ! -e $T/on-tar ]] || bash "$T/on-tar"
[[ ! -e $T/omit ]] || cmd=${cmd/--anchored/--anchored --exclude=$(cat "$T/omit")}
if [[ -e $T/hang ]]; then phone "$cmd" | head -c 20000; touch "$T/hanging"; sleep 30; exit 255; fi
[[ -e $T/cut ]] || { phone "$cmd"; exit; }
read -r bytes rc marker <"$T/cut"
phone "$cmd" 2>/dev/null | head -c "$bytes"
[[ -z $marker ]] || echo "river-rootfs-backup: tar exit $rc" >&2
exit "$rc"
"""
# Only folders that this user owns can be the top of a mount: tar opens those with O_NOATIME,
# which the kernel allows to the owner and to the real root.
ENTER = r"""set -e
m=$T/mnt
mount --bind "$PHONE" "$m"
mount --bind "$BOOT" "$m/boot"
mount --bind "$CARD" "$m/media/card"
for d in usr proc dev run tmp; do mount -t tmpfs -o mode=755 none "$m/$d"; done
for d in /usr/*/; do mkdir "$m$d"; mount --bind "$d" "$m$d"; done
touch "$m/dev/null"; mount --bind /dev/null "$m/dev/null"
echo secret >"$m/run/volatile"; echo secret >"$m/tmp/volatile"
echo "a command line" >"$m/proc/cmdline"
sed -n "s# $m # / #p; s# $m/# /#p" /proc/self/mounts >"$m/proc/mounts"
exec env -i PATH=/opt/fake:/usr/bin:/usr/sbin chroot "$m" sh -c "$1"
"""
SUDO = f"""#!/bin/sh
[ "$1" = -S ] && [ "$2" = -p ] && [ -z "$3" ] || {{ echo "fake sudo: refused: $*" >&2; exit 99; }}
read -r pin; [ "$pin" = {PIN} ] || {{ echo "sudo: incorrect password" >&2; exit 1; }}
shift 3; exec "$@"
"""
INHIBIT = """#!/bin/sh
while case $1 in --*) true ;; *) false ;; esac; do shift; done
exec "$@"
"""
ODD = [b"new\nline", b"-rf", b"back\\slash\\n", b"latin1-\xe9\xff", b"quote'\"$(x)`", b" space ",
       b"a -> b", b"c link to d", b"star*[x]?", "ni\u00f1o \u2603".encode(), b"tab\tcr\r",
       b"x\n81a4 0 0 1 1 1 1 .", b"end", b"n" * 200]


def sh(*cmd, **kw):
    return subprocess.run(cmd, check=True, capture_output=True, text=True, **kw).stdout


def can_unshare():
    return subprocess.run(["unshare", "-Urm", "mount", "-t", "tmpfs", "none", "/mnt"],
                          capture_output=True).returncode == 0


def script(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(0o755)


@unittest.skipUnless(can_unshare(), "this PC does not allow user namespaces")
class Backup(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="rootfs-test-")
        # tar and find tell filesystems apart by device number: the phone's root has to be on
        # another device than its /usr (this PC's) and its /boot.
        self.boot = tempfile.TemporaryDirectory(prefix="rootfs-test-")
        root = tempfile.TemporaryDirectory(prefix="rootfs-test-", dir="/dev/shm")
        # a card is a disk: /tmp can be a tmpfs, which the backup leaves out without a word
        card = tempfile.TemporaryDirectory(prefix="rootfs-test-", dir="/var/tmp")
        self.addCleanup(root.cleanup)
        self.addCleanup(card.cleanup)
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(self.boot.cleanup)
        self.t = t = Path(self.tmp.name)
        self.repo, self.phone = t / "repo", Path(root.name)
        (self.repo / "scripts").mkdir(parents=True)
        (self.repo / "devices/river").mkdir(parents=True)
        for f in ("river-rootfs-backup.sh", "river-rootfs-listing.py"):
            shutil.copy2(REPO / "scripts" / f, self.repo / "scripts" / f)
        (self.repo / ".gitignore").write_text("/backups/\n")
        sh("git", "init", "-q", str(self.repo))
        script(t / "bin/ssh", SSH)
        script(t / "bin/pgrep", '#!/bin/sh\n[ ! -e "$T/busy" ] || { echo "1 await-unplugged.py"; exit 0; }\nexit 1\n')
        (t / "enter").write_text(ENTER)
        (t / "pin").write_text(PIN + "\n")
        (t / "pin").chmod(0o600)
        (t / "mnt").mkdir()
        (Path(card.name) / "photo").write_text("x")
        self.make_phone()
        self.env = dict(os.environ, T=str(t), BOOT=self.boot.name, CARD=card.name, PHONE=str(self.phone), SSH=str(t / "bin/ssh"),
                        SUDO_PIN_FILE=str(t / "pin"), PATH=f"{t}/bin:{os.environ['PATH']}")

    def make_phone(self):
        p = self.phone
        for d in "boot dev proc run sys tmp usr var/tmp var/log etc home/user/odd opt/fake media/card".split():
            (p / d).mkdir(parents=True)
        for link in ("bin", "sbin", "lib", "lib64"):
            (p / link).symlink_to(f"usr/{link}")
        script(p / "opt/fake/sudo", SUDO)
        script(p / "opt/fake/systemd-inhibit", INHIBIT)
        # as on the phone; the PC's own may be the uutils one, which rounds times up and changes odd names
        script(p / "opt/fake/stat", '#!/bin/sh\nexec busybox stat "$@"\n')
        script(p / "opt/fake/df", '#!/bin/sh\necho head\necho "/dev/x 50000 9000 41000 18% $2"\n')
        (p / "etc/passwd").write_text("root:x:0:0::/:/bin/sh\n")
        (p / "etc/empty").touch()
        for name, ns in (("late", 1_700_000_000_999_999_999), ("old", -1_500_000_000)):
            (p / "etc" / name).touch()
            os.utime(p / "etc" / name, ns=(ns, ns))
        (p / "etc/link").symlink_to("no where\nat all")
        os.link(p / "etc/passwd", p / "etc/hard")
        (p / "var/tmp/volatile").write_text("secret")
        (p / "var/tmp/.hidden").write_text("secret")
        (p / "sys/not-mounted").write_text("secret")
        (p / "var/log/log").write_text("one\n")
        (p / "var/log/big").write_bytes(os.urandom(3_000_000))
        os.truncate(p / "var/log/big", 5_000_000)
        os.mkfifo(p / "home/user/fifo")
        for n in ODD:
            Path(os.fsdecode(os.fsencode(p / "home/user/odd") + b"/" + n)).write_bytes(n)
        deep = p / "home/user" / ("d" * 120) / ("e" * 120)
        deep.mkdir(parents=True)
        (deep / ("f" * 120)).write_text("deep")
        (p / "opt/suid").write_text("x")
        (p / "opt/suid").chmod(0o6755)
        (p / "home/user").chmod(0o1700)
        (p / "opt/capable").write_text("x")
        sh("unshare", "-Ur", "setcap", "cap_net_raw,cap_net_admin+ep", str(p / "opt/capable"))
        os.setxattr(p / "etc/empty", "user.odd", b"\x00\xffbin=\n")
        with socket.socket(socket.AF_UNIX) as s:
            here = os.getcwd()
            os.chdir(p / "home/user")
            s.bind("sock")
            os.chdir(here)
        (Path(self.boot.name) / "vmlinuz").write_bytes(b"kernel" * 1000)
        (Path(self.boot.name) / "dtbs").mkdir()

    def run_it(self, *args, **env):
        r = subprocess.run([str(self.repo / "scripts/river-rootfs-backup.sh"), *args],
                           capture_output=True, text=True, env={**self.env, **env}, timeout=120)
        self.out = r.stdout + r.stderr
        return r.returncode

    def folders(self):
        base = self.repo / "backups/river"
        return sorted(base.iterdir()) if base.exists() else []

    def good(self):
        self.assertEqual(self.run_it("--run"), 0, self.out)
        return [f for f in self.folders() if not f.name.endswith(".partial")][-1]

    def bad(self, text, *args):
        """The run fails with this message and leaves no folder that looks finished."""
        self.assertNotEqual(self.run_it(*(args or ("--run",))), 0, self.out)
        self.assertIn(text, self.out)
        self.assertEqual([f for f in self.folders() if not f.name.endswith(".partial")], [])

    def calls(self):
        f = self.t / "calls"
        return f.read_text().splitlines() if f.exists() else []

    def snapshot(self):
        out = {}
        for base in (self.phone, Path(self.boot.name)):
            for d, dirs, files in os.walk(os.fsencode(base)):
                for n in [b"."] + dirs + files:
                    s = os.lstat(os.path.join(d, n))
                    # access times: of files only, and not of the fake tools that were run
                    atime = s.st_atime_ns if stat.S_ISREG(s.st_mode) and b"/opt/fake" not in d else None
                    out[os.path.join(d, n)] = (s.st_ino, s.st_mode, s.st_size, s.st_mtime_ns, s.st_ctime_ns, atime)
        return out

    def entries(self, folder):
        lines = (folder / "listing.jsonl").read_text().splitlines()
        return {os.fsencode(e["path"]): e for e in map(json.loads, lines)}

    def test_good_run(self):
        os.utime(self.phone / "etc/passwd", (1, 1_700_000_000))     # an old access time
        before = self.snapshot()
        folder = self.good()
        self.assertEqual(self.snapshot(), before, "the phone was changed")
        self.assertRegex(folder.name, r"^\d{4}-\d\d-\d\d-rootfs$")
        self.assertEqual(folder.stat().st_mode & 0o777, 0o700)
        self.assertEqual({f.stat().st_mode & 0o777 for f in folder.iterdir()}, {0o400})
        self.assertIn("PRIVATE", (folder / "README.txt").read_text())
        self.assertNotIn(PIN, (self.t / "calls").read_text() + self.out)
        self.assertNotIn(PIN.encode(), b"".join(f.read_bytes() for f in folder.iterdir() if f.suffix != ".zst"))
        e = self.entries(folder)
        for n in ODD:
            self.assertIn(b"./home/user/odd/" + n, e)
        volatile = [p for p in e if b"volatile" in p or b".hidden" in p or b"not-mounted" in p]
        self.assertEqual(volatile, [])
        for d in (b"./proc", b"./dev", b"./run", b"./sys", b"./tmp", b"./var/tmp", b"./boot", b"boot"):
            self.assertEqual(e[d]["type"], "dir")
        self.assertEqual([p for p in e if p.startswith((b"./proc/", b"./dev/", b"./boot/", b"./usr/"))], [])
        self.assertIn(b"boot/vmlinuz", e)
        self.assertIn("NOT in this backup:\n/media/card (", self.out)
        self.assertNotIn(b"./media/card/photo", e)
        self.assertEqual(e[b"./opt/suid"]["mode"], "6755")
        self.assertIn("cap_net_admin,cap_net_raw", e[b"./opt/capable"]["capabilities"])
        self.assertIn(" effective", e[b"./opt/capable"]["capabilities"])
        self.assertEqual(bytes.fromhex(e[b"./etc/empty"]["xattrs"]["user.odd"]), b"\x00\xffbin=\n")
        self.assertEqual({e[b"./etc/hard"]["type"], e[b"./etc/passwd"]["type"]}, {"file", "hardlink"})
        self.assertEqual(e[b"./etc/late"]["mtime"], "1700000000.999999999")
        self.assertEqual(e[b"./etc/link"]["link"], "no where\nat all")
        self.assertIn("socket, not archived: './home/user/sock'", (folder / "differences.txt").read_text())
        self.assertEqual(self.run_it("--verify", str(folder)), 0, self.out)
        n = len(self.calls())
        self.assertEqual(self.run_it("--verify", os.path.relpath(folder)), 0, self.out)
        self.assertEqual(len(self.calls()), n, "--verify contacted the phone")

    def test_content_comes_back(self):
        folder = self.good()
        back = self.t / "back"
        back.mkdir()
        sh("sh", "-c", 'zstd -dcq "$1" | tar -x -C "$2" -f -', "_", str(folder / "rootfs-and-boot.tar.zst"), str(back))
        for n in ODD:
            self.assertEqual(Path(os.fsdecode(os.fsencode(back / "home/user/odd") + b"/" + n)).read_bytes(), n)
        self.assertEqual((back / "var/log/big").read_bytes(), (self.phone / "var/log/big").read_bytes())
        self.assertEqual((back / "boot/vmlinuz").read_bytes(), b"kernel" * 1000)

    def test_busybox_find_and_stat(self):
        for tool in ("find", "xargs", "stat"):
            script(self.phone / "opt/fake" / tool, f'#!/bin/sh\nexec busybox {tool} "$@"\n')
        e = self.entries(self.good())
        self.assertIn(b"./home/user/odd/" + ODD[0], e)

    def test_acls_are_recorded(self):
        sh("setfacl", "-m", f"u:{os.getuid()}:r", str(self.phone / "etc/passwd"))
        e = self.entries(self.good())
        self.assertIn("user:", e[b"./etc/passwd"].get("acls", {}).get("access", "") +
                      e[b"./etc/hard"].get("acls", {}).get("access", ""))

    def test_broken_list_fails(self):
        script(self.phone / "opt/fake/find", '#!/bin/sh\n/usr/bin/find "$@"\n'
               'echo "find: ./etc: Input/output error" >&2\n')
        self.bad("list of the phone's files is incomplete")

    def test_inhibit_that_does_not_work(self):
        script(self.phone / "opt/fake/systemd-inhibit", '#!/bin/sh\necho "Failed to inhibit" >&2; exit 1\n')
        self.good()

    def test_second_run_gets_its_own_folder(self):
        first = self.good()
        second = self.good()
        self.assertEqual(second.name, first.name + "-2")

    def test_changes_during_the_copy(self):
        (self.phone / "etc/goes").write_text("x")
        (self.t / "on-tar").write_text('cd "$PHONE"; echo two >>var/log/log; rm etc/goes; echo x >etc/comes\n')
        text = (self.good() / "differences.txt").read_text()
        for p in ("./var/log/log", "./etc/goes", "./etc/comes"):
            self.assertRegex(text, rf"changed while copying.*: '{p}'")
        self.assertNotIn("etc/passwd", text)

    def test_interrupted_transfer(self):
        (self.t / "cut").write_text("100000 255\n")
        self.bad("the copy was cut short")
        left, = self.folders()
        self.assertTrue(left.name.endswith(".partial"))
        self.assertIn("NOT a usable backup", self.out)
        self.assertNotEqual(self.run_it("--verify", str(left)), 0)
        self.assertIn("unfinished", self.out)
        (self.t / "cut").unlink()
        self.assertTrue(self.good().name.endswith("-rootfs-2"))

    def test_cut_stream_with_exit_zero(self):
        (self.t / "cut").write_text("100000 0\n")
        self.bad("the copy was cut short")

    def test_cut_stream_that_claims_to_be_complete(self):
        (self.t / "cut").write_text("100000 0 marker\n")
        self.bad("truncated")

    def test_cut_between_entries(self):
        """Cut exactly after the last entry: only the end-of-archive marker is missing."""
        folder = self.good()
        raw = subprocess.run(["zstd", "-dcq", str(folder / "rootfs-and-boot.tar.zst")],
                             capture_output=True, check=True).stdout
        spec = importlib.util.spec_from_file_location("listing", REPO / "scripts/river-rootfs-listing.py")
        listing = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(listing)
        end = (len(raw.rstrip(b"\0")) + 511) // 512 * 512
        for data, ok in ((raw, True), (raw[:end], False), (raw[:end + 512], False), (raw[:end + 1024], True),
                         (raw[:end - 1024], False), (raw[:end] + b"\0" * 512 + b"x" + b"\0" * 1023, False)):
            f = self.t / "cut-archive"
            f.mkdir(exist_ok=True)
            sh("zstd", "-qf", "-", "-o", str(f / listing.ARCHIVE), input=None, stdin=self.file(data))
            with self.subTest(size=len(data) - end):
                if ok:
                    self.assertGreater(len(list(listing.entries(f))), 20)
                else:
                    with self.assertRaises(listing.Bad):
                        list(listing.entries(f))
        whole = (folder / listing.ARCHIVE).read_bytes()
        (f / listing.ARCHIVE).write_bytes(whole[:-50])
        with self.assertRaises(listing.Bad):
            list(listing.entries(f))

    def file(self, data):
        f = tempfile.TemporaryFile()
        self.addCleanup(f.close)
        f.write(data)
        f.seek(0)
        return f

    def test_interrupted_by_a_signal(self):
        (self.t / "hang").touch()
        p = subprocess.Popen([str(self.repo / "scripts/river-rootfs-backup.sh"), "--run"], env=self.env,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, start_new_session=True)
        for _ in range(300):
            if (self.t / "hanging").exists():
                break
            time.sleep(0.1)
        os.killpg(p.pid, signal.SIGINT)
        out, _ = p.communicate(timeout=20)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("NOT a usable backup", out)
        self.assertTrue(all(f.name.endswith(".partial") for f in self.folders()))

    def test_file_silently_left_out(self):
        (self.t / "omit").write_text("./etc/empty")
        self.bad("missing from the archive: './etc/empty'")

    def test_unreadable_file_fails(self):
        (self.phone / "etc/locked").write_text("x")
        script(self.phone / "opt/fake/tar", '#!/bin/sh\n/usr/bin/tar "$@"; rc=$?\n[ "$1" = --version ] && exit $rc\n'
               'echo "tar: ./etc/locked: Cannot open: Input/output error" >&2; exit 2\n')
        self.bad("tar failed on the phone (exit 2)")

    def test_lost_xattrs_fail(self):
        script(self.phone / "opt/fake/tar", '#!/bin/sh\n/usr/bin/tar "$@"; rc=$?\n[ "$1" = --version ] && exit $rc\n'
               'echo "tar: XATTR support is not available" >&2; exit 0\n')
        self.bad("unexpected")

    def test_full_disk_here(self):
        script(self.t / "bin/zstd", '#!/bin/sh\nhead -c 1000 >/dev/null; echo "No space left" >&2; exit 1\n')
        self.bad("zstd failed")

    def test_refusals_before_copying(self):
        script(self.t / "bin/df", '#!/bin/sh\necho h; echo "x 10 5 5 50% /"\n')
        self.bad("not enough free space")
        (self.t / "bin/df").unlink()
        script(self.phone / "opt/fake/tar", '#!/bin/sh\necho "tar (busybox)"\n')
        self.bad("not GNU tar")
        (self.phone / "opt/fake/tar").unlink()
        (self.t / "ssh-down").touch()
        self.bad("ssh to")
        self.assertEqual(self.folders(), [])
        self.assertFalse([c for c in self.calls() if "tar --one" in c])

    def test_refusals_without_contacting_the_phone(self):
        (self.t / "busy").touch()
        self.bad("another program is using the phone")
        (self.t / "busy").unlink()
        (self.t / "pin").chmod(0o644)
        self.bad("readable by you only")
        (self.t / "pin").chmod(0o600)
        (self.repo / ".gitignore").write_text("")
        self.bad("Git does not ignore")
        self.assertNotEqual(self.run_it(), 0)
        self.assertNotEqual(self.run_it("--run", "--verify", "x"), 0)
        self.assertEqual(self.calls(), [])

    def test_wrong_password(self):
        (self.t / "pin").write_text("wrong\n")
        self.bad("listing the phone's files failed")

    def test_preflight_copies_nothing(self):
        self.assertEqual(self.run_it("--preflight"), 0, self.out)
        self.assertEqual(self.folders(), [])
        self.assertEqual(len(self.calls()), 1)

    def test_verify_finds_damage(self):
        folder = self.good()
        for f in folder.iterdir():
            f.chmod(0o600)
        listing = folder / "listing.jsonl"
        whole = listing.read_text()
        listing.write_text(whole.replace('"mode":"6755"', '"mode":"0755"'))
        self.assertNotEqual(self.run_it("--verify", str(folder)), 0)
        self.assertIn("does not match SHA256SUMS", self.out)
        cases = [(whole.replace('"mode":"6755"', '"mode":"0755"'), "differs from the archive"),
                 (whole + whole.splitlines()[-1] + "\n", "more entries than the archive"),
                 ("".join(whole.splitlines(True)[:-1]), "differs from the archive")]
        for text, message in cases:       # sums made again, so only the comparison can tell
            listing.write_text(text)
            files = sorted(f.name for f in folder.iterdir() if f.name != "SHA256SUMS")
            (folder / "SHA256SUMS").write_text(sh("sha256sum", *files, cwd=folder))
            self.assertNotEqual(self.run_it("--verify", str(folder)), 0)
            self.assertIn(message, self.out)


if __name__ == "__main__":
    unittest.main()
