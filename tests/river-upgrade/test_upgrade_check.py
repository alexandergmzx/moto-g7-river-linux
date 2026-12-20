#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""scripts/river-apply-fixes.sh --check and --upgrade-check against a made-up phone.

The script runs from a temporary copy of the repo with its own sums. "ssh" is a fake that runs
the probe under BusyBox sh, with the phone's paths pointing at a temporary folder, and with
a fake apk, uname and systemctl. No phone, no network.
"""
from pathlib import Path
import hashlib
import os
import shutil
import subprocess
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[2]
KPKG = "linux-postmarketos-qcom-msm8953"
HELD = f"{KPKG}=7.1.3-r2"
MENU = """timeout 1
default riverX12

label riverX12
\tkernel /riverX12/vmlinuz

label postmarketOS
\tkernel /vmlinuz
"""
NURA_MENU = "timeout 1\ndefault postmarketOS\n\nlabel postmarketOS\n\tkernel /vmlinuz\n"
HEADER = "Installed:                                Available:\n"
NV = "run/msm-firmware-loader/mnt/vendor_a/etc/wifi/WCNSS_qcom_wlan_nv.bin"
FW = "lib/firmware/qcom/msm8953/motorola/river/WCNSS_qcom_wlan_nv.bin"
KREL = "7.1.3-msm8953"

SSH = r"""#!/bin/sh
# Last two arguments: host and command. Only the read-only probe is accepted.
echo "$*" >> "$T/ssh-calls"
for a; do last=$a; done
[ "$last" = "sh -s" ] || { echo "fake ssh: refused: $last" >&2; exit 99; }
n=$(($(cat "$T/ssh-n" 2>/dev/null || echo 0) + 1)); echo $n > "$T/ssh-n"
[ "$n" = "$(cat "$T/ssh-fail" 2>/dev/null)" ] && exit 255
# a function, because BusyBox prefers its own uname to the one in PATH
{ echo 'uname() { echo 7.1.3-msm8953; }'; cat; } | sed -E "s#(^|[^A-Za-z0-9_.])/(boot/|run/|lib/(modules|firmware/q)|var/|etc/(apk|systemd))#\1$T/phone/\2#g" > "$T/probe"
PATH="$T/bin:$PATH" exec busybox sh "$T/probe"
"""
APK = r"""#!/bin/sh
echo "$*" >> "$T/apk-calls"
case "$*" in
"info -e -v linux-postmarketos-qcom-msm8953") cat "$T/kinst" ;;
"version -l <") [ ! -e "$T/apk-broken" ] || exit 1; cat "$T/pending" ;;
"info -L "*) cat "$T/files-$3" 2>/dev/null ;;
*) echo "fake apk: refused: $*" >&2; exit 99 ;;
esac
"""
SYSTEMCTL = r"""#!/bin/sh
case "$*" in "cat "*) exit 0 ;; "is-enabled "*) echo enabled ;; *) exit 99 ;; esac
"""


def sha(data):
    return hashlib.sha256(data.encode()).hexdigest()


class UpgradeCheck(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.t = t = Path(tmp.name)
        self.repo, self.phone = t / "repo", t / "phone"
        self.script = self.repo / "scripts/river-apply-fixes.sh"
        self.put(self.script, (REPO / "scripts/river-apply-fixes.sh").read_text(), 0o755)
        slot = (REPO / "devices/river/fixes/rmtfs-slot.conf").read_text()
        self.put(self.repo / "devices/river/fixes/rmtfs-slot.conf", slot)
        self.put(self.repo / "devices/river/.known_hosts", "")
        self.put(self.repo / "artifacts/SHA256SUMS",
                 f"{sha('dtb')}  river/sdm632-motorola-river.himax-hx83112a.dtb\n"
                 f"{sha('ko')}  river/himax_hx83112b-{KREL}.ko\n"
                 f"{sha(MENU)}  river/riverX12/boot/extlinux.conf\n")
        for name, text in (("ssh", SSH), ("apk", APK), ("systemctl", SYSTEMCTL)):
            self.put(t / "bin" / name, text, 0o755)
        # a phone with the four fixes, the daily menu, the hold and two harmless upgrades
        self.put(self.phone / NV, "nv")
        self.put(self.phone / FW, "nv")
        self.put(self.phone / "etc/systemd/system/rmtfs.service.d/slot.conf", slot)
        (self.phone / "var/lib/tqftpserv/mot_rfs").mkdir(parents=True)
        self.put(self.phone / "boot/sdm632-motorola-river.dtb", "dtb")
        self.put(self.phone / "boot/dtbs/qcom/sdm632-motorola-river.dtb", "dtb")
        self.put(self.phone / f"lib/modules/{KREL}/updates/himax_hx83112b.ko", "ko")
        self.menu = self.put(self.phone / "boot/extlinux/extlinux.conf", MENU)
        self.world = self.put(self.phone / "etc/apk/world", f"alpine-base\n{HELD}\nvim\n")
        self.index = self.put(self.phone / "var/cache/apk/APKINDEX.0123.tar.gz", "")
        self.put(t / "kinst", f"{KPKG}-7.1.3-r2\n")
        self.pending("libffi-3.4.7-r0 < 3.5.2-r0", "py3-foo-bar-1.0_rc1-r2 < 1.1-r0")

    def put(self, path, text, mode=0o644):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        path.chmod(mode)
        return path

    def pending(self, *lines):
        self.put(self.t / "pending", HEADER + "".join(x + "\n" for x in lines))

    def run_it(self, *args, rc=0):
        before = self.tree()
        p = subprocess.run([self.script, *args], text=True, capture_output=True, timeout=60,
                           stdin=subprocess.DEVNULL,
                           env={"PATH": os.environ["PATH"], "T": str(self.t),
                                "SSH": str(self.t / "bin/ssh")})
        self.assertEqual(p.returncode, rc, p.stdout + p.stderr)
        self.assertEqual(self.tree(), before, "the check changed something on the phone")
        return p.stdout

    def tree(self):
        return {str(p): (p.stat().st_mtime_ns, p.read_bytes() if p.is_file() else None)
                for p in self.phone.rglob("*")}

    def stops(self, text, *args):
        """--check reports it and exits 0; --upgrade-check exits 3."""
        out = self.run_it("--check")
        self.assertIn(text, out)
        self.assertTrue(out.endswith("Upgrade check: STOP\n"), out)
        self.assertEqual(self.run_it("--upgrade-check", rc=3), out)
        return out

    def test_all_good(self):
        out = self.run_it("--check")
        self.assertEqual(self.run_it("--upgrade-check"), out)
        fixes, upgrade = out.split("\nUpgrade check (read-only):\n")
        for n in "1234":
            self.assertRegex(fixes, rf"(?m)^{n}\. .* present *$")
        self.assertTrue(fixes.rstrip().endswith("/var/lib/tqftpserv/"), fixes)
        self.assertRegex(upgrade, r"boot menu default +ok +riverX12\n")
        self.assertRegex(upgrade, rf"boot menu content +ok +{sha(MENU)[:16]}\n")
        self.assertRegex(upgrade, r"kernel package held +ok +7\.1\.3-r2\n")
        self.assertRegex(upgrade, r"pending upgrades +ok +2, no kernel\n")
        self.assertIn("  libffi-3.4.7-r0 -> 3.5.2-r0\n", upgrade)
        self.assertNotIn("rewrites", upgrade)
        self.assertTrue(upgrade.endswith("Upgrade check: OK\n"))
        # names with dashes and odd versions are cut correctly
        self.assertIn("info -L py3-foo-bar\n", (self.t / "apk-calls").read_text())

    def test_nothing_pending(self):
        self.pending()
        self.assertRegex(self.run_it("--upgrade-check"), r"pending upgrades +ok +0, no kernel")

    def test_menu_rewritten_by_boot_deploy(self):
        self.menu.write_text(NURA_MENU)
        out = self.stops("it is 'postmarketOS', want riverX12: do not reboot")
        self.assertRegex(out, r"boot menu content +STOP")

    def test_menu_default_kept_but_content_changed(self):
        self.menu.write_text(MENU.replace("/riverX12/vmlinuz", "/vmlinuz"))
        out = self.stops("boot menu content")
        self.assertRegex(out, r"boot menu default +ok")
        self.assertRegex(out, r"boot menu content +STOP")

    def test_menu_default_without_its_entry(self):
        self.menu.write_text(MENU.replace("label riverX12", "label other"))
        self.stops("default riverX12, but 0 entries")

    def test_menu_two_defaults_or_none(self):
        self.menu.write_text(MENU + "default postmarketOS\n")
        self.stops("it is 'riverX12 postmarketOS', want riverX12")
        self.menu.write_text(MENU.replace("default riverX12\n", ""))
        self.stops("it is 'none', want riverX12")

    def test_menu_missing(self):
        self.menu.unlink()
        self.stops("extlinux.conf is missing")

    def test_kernel_not_held(self):
        for world, shown in ((f"{KPKG}\n", f"'{KPKG}'"), ("vim\n", "'no entry'"),
                             (f"{KPKG}~7.1\n", f"'{KPKG}~7.1'"),
                             (f"{KPKG}-dev=7.1.3-r2\n", "'no entry'"),
                             (f"{KPKG}=7.1.3-r20\n", "r20'")):
            with self.subTest(world=world):
                self.world.write_text(world)
                self.stops("has '" if world != "vim\n" else shown)
                self.assertIn(shown, self.run_it("--check"))

    def test_kernel_already_changed(self):
        (self.t / "kinst").write_text(f"{KPKG}-7.1.4-r0\n")
        self.stops(f"installed: '{KPKG}-7.1.4-r0'")

    def test_kernel_pending_stops_even_when_held(self):
        self.pending("libffi-3.4.7-r0 < 3.5.2-r0", f"{KPKG}-7.1.3-r2 < 7.1.4-r0")
        out = self.stops(f"2, the kernel among them ({KPKG}): do not upgrade")
        self.assertRegex(out, r"kernel package held +ok")

    def test_boot_deploy_triggers_are_named(self):
        self.pending("eudev-3.2.14-r5 < 3.2.14-r6", "foo-1-r0 < 2-r0",
                     "postmarketos-mkinitfs-2.12.2-r0 < 2.13.0-r0")
        (self.t / "files-eudev").write_text("eudev-3.2.14-r5 contains:\nusr/lib/udev/ata_id\n")
        (self.t / "files-foo").write_text("foo-1-r0 contains:\nusr/share/kernelfoo/x\n")
        out = self.run_it("--upgrade-check")
        self.assertIn("eudev-3.2.14-r5 -> 3.2.14-r6   (rewrites the boot menu)\n", out)
        self.assertIn("foo-1-r0 -> 2-r0\n", out)
        # it owns only usr/bin/mkinitfs, but its own upgrade runs its trigger
        self.assertIn("postmarketos-mkinitfs-2.12.2-r0 -> 2.13.0-r0   (rewrites the boot menu)\n", out)

    def test_no_index_or_broken_apk_is_not_ok(self):
        (self.t / "apk-broken").touch()
        self.stops("apk could not list them")
        (self.t / "apk-broken").unlink()
        self.index.unlink()
        self.stops("no package index on the phone")

    def test_phone_lost_between_the_probes(self):
        (self.t / "ssh-fail").write_text("2")
        out = self.run_it("--check")
        self.assertIn("the phone did not answer", out)
        (self.t / "ssh-n").unlink()
        self.run_it("--upgrade-check", rc=3)

    def test_phone_unreachable_fails_as_before(self):
        (self.t / "ssh-fail").write_text("1")
        self.run_it("--check", rc=1)

    def test_missing_fix_still_reported_and_exit_0(self):
        (self.phone / FW).unlink()
        self.assertRegex(self.run_it("--check"), r"(?m)^1\. Wi-Fi NV file +missing ")


if __name__ == "__main__":
    if not shutil.which("busybox"):
        raise SystemExit("busybox is needed for these tests")
    unittest.main()
