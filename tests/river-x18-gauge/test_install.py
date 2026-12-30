#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""river-gauge at the start of the phone, its service, and install and undo, with stand-ins for insmod, modprobe and systemctl.

Every protection is also taken out of a copy, and the named test must then fail. Exit 77 without build/riverX18-gauge.
"""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

REPO = Path(__file__).resolve().parents[2]
KIT = REPO / "build/riverX18-gauge"
PHONE = KIT / "phone"
SHELLS = (["dash"], ["busybox", "sh"])
X18 = "7.1.3-riverX18"

# One stand-in for all tools. The plan says what each driver does: ok, refused, silent (loads, but no gauge)
TOOL = r"""#!/bin/dash
name=${0##*/}
echo "$name $*" >> "$RIVER_ROOT/calls"
. "$RIVER_ROOT/plan"
M=$RIVER_ROOT/sys/module/qcom_qg P=$RIVER_ROOT/sys/class/power_supply/qcom-qg
load() { # HOW VOLT PARAMETERS
	how=$1 volt=$2; shift 2
	[ "$how" != refused ] || exit 1
	[ "$how" != crash ] || pkill -KILL -s 0
	mkdir -p "$M/parameters"
	for p; do case $p in follow_current=1) echo Y > "$M/parameters/follow_current" ;; esac; done
	[ -z "$volt" ] || for p; do case $p in follow_volt=1) echo Y > "$M/parameters/follow_volt" ;; esac; done
	[ "$how" != ok ] || { mkdir -p "$P"; echo 3900000 > "$P/voltage_now"; }
}
case $name in
insmod) [ ! -d "$M" ] || exit 1; shift; load "$new" volt "$@" ;;
modprobe) [ "$1" = qcom_qg ] || exit 1; [ -d "$M" ] || { shift; load "$old" "" "$@"; } ;;
rmmod) rm -r "$M"; [ ! -d "$P" ] || rm -r "$P" ;;
systemctl) [ "$1" != "${refuse:-}" ] || exit 1 ;;
esac
"""


class Phone:
    def __init__(self, base, kit, shell, new="ok", old="ok", kernel=X18, refuse="", adc=True, placed=True):
        self.root, self.kit, self.shell = Path(tempfile.mkdtemp(dir=base)), kit, shell
        r = self.root
        for d in ("proc/sys/kernel", "sys/module", "sys/class/power_supply", "sys/bus/iio/devices/iio:device0", "tools", "run",
                  f"usr/lib/modules/{X18}"):
            (r / d).mkdir(parents=True)
        (r / "proc/sys/kernel/osrelease").write_text(kernel + "\n")
        (r / f"usr/lib/modules/{X18}/qcom_qg.ko").write_text("the kernel's own")
        (r / "sys/bus/iio/devices/iio:device0/name").write_text("200f000.spmi:pmic@2:adc@3100\n" if adc else "other\n")
        (r / "plan").write_text(f"new={new} old={old} refuse={refuse}\n")
        (r / "calls").touch()
        for t in ("insmod", "modprobe", "rmmod", "systemctl", "systemd-run"):
            (r / "tools" / t).write_text(TOOL)
            (r / "tools" / t).chmod(0o755)
        if placed:
            self.lib.mkdir(parents=True)
            for f in ("qcom_qg.ko", "qcom_qg.ko.sha256"):
                shutil.copy(kit / f, self.lib)

    @property
    def lib(self):
        return self.root / "usr/local/lib/river-gauge"

    def sh(self, script, *args):
        env = {"PATH": f"{self.root}/tools:/usr/sbin:/usr/bin:/sbin:/bin", "RIVER_ROOT": str(self.root), "TICK": "0"}
        path = self.kit / script
        if self.shell[0] == "busybox":      # it takes its own insmod before PATH
            text = re.sub(r"\btimeout 20 (insmod|rmmod|modprobe) ", rf"timeout 20 {self.root}/tools/\1 ", path.read_text())
            assert not re.search(r"(?m)^[^#\n]*\d (insmod|rmmod|modprobe) ", text)
            path = path.with_name(f"{self.root.name}-{script}")
            path.write_text(text)
        run = subprocess.run([*self.shell, str(path), *args], env=env, capture_output=True, text=True, timeout=30, start_new_session=True)
        self.out = run.stdout + run.stderr
        return run.returncode

    def start(self, *args):
        return self.sh("river-gauge.sh", *args)

    def restart(self):
        for d in ("sys/module/qcom_qg", "sys/class/power_supply/qcom-qg", "run/river-gauge"):
            shutil.rmtree(self.root / d, ignore_errors=True)
        (self.root / "calls").write_text("")
        return self.start()

    @property
    def tries(self):
        f = self.root / "var/lib/river-gauge/tries"
        return int(f.read_text()) if f.exists() else 0

    def calls(self, name=""):
        return [c for c in (self.root / "calls").read_text().splitlines() if c.startswith(name)]

    def driver(self):
        return (self.root / "run/river-gauge/driver").read_text().strip()

    def has_gauge(self):
        return (self.root / "sys/class/power_supply/qcom-qg/voltage_now").exists()

    def param(self, name):
        p = self.root / "sys/module/qcom_qg/parameters" / name
        return p.exists() and p.read_text().strip()


def test_good(phone):
    """The new driver, with both settings; the old one is not touched"""
    p = phone()
    assert p.start() == 0 and p.driver() == "new" and p.has_gauge()
    assert p.param("follow_current") == "Y" and p.param("follow_volt") == "Y"
    assert p.calls("insmod") == [f"insmod {p.lib}/qcom_qg.ko follow_current=1 follow_volt=1"] and not p.calls("modprobe"), p.calls()


def test_crash(phone):
    """The phone goes down while the new driver loads: tried twice, then the kernel's own for good, until a new install"""
    p = phone(new="crash")
    assert p.start() < 0 and p.tries == 1 and not p.has_gauge()
    assert p.restart() < 0 and p.tries == 2
    for _ in range(2):
        assert p.restart() == 0 and not p.calls("insmod") and p.driver() == "old" and p.has_gauge() and p.tries == 2
        assert p.start("stop") == 0 and p.tries == 2, "an orderly restart brings the crashing driver back"
    (p.root / "var/lib/river-gauge/tries").write_text("")       # cut off while it was written
    assert p.restart() == 0 and not p.calls("insmod") and p.driver() == "old"


def test_later_crash(phone):
    """It crashes after the gauge has answered: counted as well"""
    p = phone()
    assert p.start() == 0 and p.tries == 1 and "--on-active=120" in p.calls("systemd-run")[0]
    assert p.restart() == 0 and p.driver() == "new" and p.tries == 2
    assert p.restart() == 0 and p.driver() == "old"


def test_settled(phone):
    """After 2 minutes or an orderly shutdown the count is gone; not if the gauge has fallen silent"""
    for verb in ("settled", "stop"):
        p = phone()
        for _ in range(4):
            assert p.restart() == 0 and p.driver() == "new" and p.tries == 1
            assert p.start(verb) == 0 and p.tries == 0
    p = phone()
    assert p.start() == 0
    (p.root / "sys/class/power_supply/qcom-qg/voltage_now").unlink()
    assert p.start("settled") == 0 and p.tries == 1


def test_crash_after_settling(phone):
    """It crashes each time after the 2 minutes, in its first sleep for one: five starts, then the kernel's own for good"""
    p = phone()
    for _ in range(7):      # orderly in between: no limit
        assert p.restart() == 0 and p.driver() == "new" and p.start("stop") == 0
    for n in range(5):
        assert p.restart() == 0 and p.driver() == "new" and p.start("settled") == 0 and p.tries == 0, n
    for _ in range(2):
        assert p.restart() == 0 and not p.calls("insmod") and p.driver() == "old" and p.has_gauge()
        assert p.start("stop") == 0
    p = phone()
    assert p.start() == 0
    (p.root / "var/lib/river-gauge/ends").write_text("")
    assert p.start("settled") == 0 and p.restart() == 0 and p.driver() == "old"


def test_no_note(phone):
    """A load that cannot be noted on disk does not happen"""
    p = phone()
    (p.root / "var/lib").mkdir(parents=True)
    (p.root / "var/lib/river-gauge").write_text("in the way")
    assert p.start() == 0 and not p.calls("insmod") and p.driver() == "old" and p.has_gauge()


def test_refused(phone):
    """The new driver does not load: the kernel's own, by name, with follow_current"""
    p = phone(new="refused")
    assert p.start() == 0 and p.driver() == "old" and p.has_gauge() and p.param("follow_current") == "Y" and p.tries == 0
    assert p.calls("modprobe") == ["modprobe qcom_qg follow_current=1"] and not p.calls("rmmod")


def test_silent(phone):
    """It loads but no gauge appears within 10 s: taken out, then the kernel's own"""
    p = phone(new="silent")
    assert p.start() == 0 and p.driver() == "old" and p.has_gauge() and not p.param("follow_volt")
    assert [c.split()[0] for c in p.calls()] == ["insmod", "rmmod", "modprobe"]


def test_wrong_file(phone):
    """A damaged or missing file is never loaded"""
    for change in (lambda f: f.write_bytes(f.read_bytes()[:-1] + b"x"), lambda f: f.unlink(), lambda f: Path(f"{f}.sha256").unlink(),
                   lambda f: shutil.rmtree(f.parent)):
        p = phone()
        change(p.lib / "qcom_qg.ko")
        assert p.start() == 0 and not p.calls("insmod") and p.driver() == "old" and p.has_gauge()


def test_other_kernel(phone):
    """On another kernel the blacklist file holds too: its own driver is loaded, the new file is not tried"""
    p = phone(kernel="7.1.3-riverX12-g91c551eeacd7")
    assert p.start() == 0 and not p.calls("insmod") and p.driver() == "old" and p.has_gauge()


def test_already(phone):
    """A driver loaded before, by the initramfs for one, is left alone"""
    p = phone()
    (p.root / "sys/module/qcom_qg/parameters").mkdir(parents=True)
    assert p.start() == 0 and not p.calls() and p.driver() == "old"
    (p.root / "sys/module/qcom_qg/parameters/follow_volt").write_text("Y\n")
    assert p.start() == 0 and not p.calls() and p.driver() == "new"


def test_none(phone):
    """No gauge at all is said loudly and fails the service"""
    p = phone(new="refused", old="silent")
    assert p.start() != 0 and p.driver() == "none" and "NO BATTERY GAUGE" in p.out


def test_no_adc(phone):
    """A missing ADC delays the start but does not stop it"""
    p = phone(adc=False)
    assert p.start() == 0 and p.driver() == "new" and "no ADC after 30 s" in p.out


def test_install(phone):
    """Install and undo: everything there, then everything gone; the kernel's own driver as before"""
    p = phone(placed=False)
    (p.root / "var/lib").mkdir(parents=True)
    before = sorted(x.relative_to(p.root) for x in p.root.rglob("*") if x.is_file())
    assert p.sh("river-gauge-setup.sh", "install") == 0, p.out
    assert p.calls() == ["systemctl daemon-reload", "systemctl enable river-gauge.service"]
    assert (p.root / "etc/modprobe.d/river-gauge.conf").read_text().splitlines()[-1] == "blacklist qcom_qg"
    assert os.access(p.root / "usr/local/sbin/river-gauge", os.X_OK) and p.start() == 0 and p.driver() == "new"
    assert p.sh("river-gauge-setup.sh", "status") == 0 and "missing" not in p.out and "follow_volt Y" in p.out
    assert p.tries == 1 and p.sh("river-gauge-setup.sh", "install") == 0 and p.tries == 0 and p.restart() == 0
    assert p.sh("river-gauge-setup.sh", "undo") == 0, p.out
    assert "systemctl disable river-gauge.service" in p.calls()
    after = sorted(x.relative_to(p.root) for x in p.root.rglob("*") if x.is_file() and "sys/" not in str(x) + "/" and "run" not in x.parts)
    assert after == [b for b in before if "sys/" not in str(b) + "/"], (before, after)
    assert p.sh("river-gauge-setup.sh", "undo") == 0, "undo twice"


def test_install_refuses(phone):
    """Nothing is blacklisted unless the service is enabled and both drivers are there"""
    def refused(p):
        assert p.sh("river-gauge-setup.sh", "install") != 0, p.out
        assert not (p.root / "etc/modprobe.d/river-gauge.conf").exists()
    refused(phone(placed=False, refuse="enable"))
    refused(phone(placed=False, kernel="7.1.3-riverX15"))
    p = phone(placed=False)
    (p.root / f"usr/lib/modules/{X18}/qcom_qg.ko").unlink()
    refused(p)
    p = phone(placed=False)
    p.kit = p.root / "kit"
    shutil.copytree(phone.kit, p.kit)
    (p.kit / "qcom_qg.ko").write_text("not this one")
    refused(p)


def test_undo_order(phone):
    """If undo stops half way, the blacklist file is the part that is gone"""
    p = phone(placed=False)
    assert p.sh("river-gauge-setup.sh", "install") == 0
    (p.root / "plan").write_text("new=ok old=ok refuse=disable\n")
    assert p.sh("river-gauge-setup.sh", "undo") != 0
    assert not (p.root / "etc/modprobe.d/river-gauge.conf").exists() and (p.root / "usr/local/sbin/river-gauge").exists()


def test_service(phone):
    """Before everything that needs a gauge, on every kernel, without a cycle, and with a last net"""
    text = (phone.kit / "river-gauge.service").read_text()
    before = " ".join(re.findall(r"^Before=(.*)$", text, re.M)).split()
    for unit in ("river-charge-driver.service", "river-charge-guard.service", "river-charge.service", "upower.service", "river-lowbatt.timer"):
        assert unit in before, unit
    # What it waits for is all over before sysinit.target, and everything it comes before starts after that: no cycle
    after = " ".join(re.findall(r"^After=(.*)$", text, re.M)).split()
    assert set(after) == {"local-fs.target", "systemd-modules-load.service", "systemd-udev-trigger.service"}, after
    assert "DefaultDependencies=no\n" in text
    assert "ConditionKernelVersion" not in text and "Type=oneshot" in text and "RemainAfterExit=yes" in text
    assert "ExecStart=/usr/local/sbin/river-gauge\n" in text and "ExecStop=-/usr/local/sbin/river-gauge stop\n" in text
    net = re.search(r"^ExecStopPost=/bin/sh -c '(.*)'$", text, re.M)
    assert net and "modprobe qcom_qg follow_current=1" in net[1]
    waits = sum(map(int, re.findall(r"(\d+) s ", re.search(r"^# Longer.*$", text, re.M)[0] + " ")))
    assert int(re.search(r"^TimeoutStartSec=(\d+)$", text, re.M)[1]) > waits >= 110
    units = Path(tempfile.mkdtemp(dir=phone.base))
    (units / "river-gauge.service").write_text(text.replace("/usr/local/sbin/river-gauge", "/bin/true"))
    for folder in ("lowbatt", "charging-daily", "charge"):
        for f in (REPO / "devices/river/fixes" / folder).glob("*.[st]*"):
            if f.suffix in (".service", ".timer"):
                (units / f.name).write_text(re.sub(r"^(Exec\w+)=.*$", r"\1=/bin/true", f.read_text(), flags=re.M))
    # Syntax and names only: this check does not find cycles
    run = subprocess.run(["systemd-analyze", "verify", "--man=no", "--recursive-errors=no", units / "river-gauge.service",
                          units / "river-lowbatt.timer", units / "river-charge-driver.service"],
                         env={**os.environ, "SYSTEMD_UNIT_PATH": f"{units}:"}, capture_output=True, text=True)
    bad = [x for x in run.stderr.splitlines() if "river-" in x]
    assert run.returncode == 0 and not bad, (run.returncode, run.stderr[-800:])


TESTS = {name[5:]: f for name, f in list(globals().items()) if name.startswith("test_")}

OUT = [
    ("the count before the load", "crash", "river-gauge.sh", "\tcount || {", "\ttrue || {"),
    ("the limit of the count", "crash", "river-gauge.sh", '[ "$tries" -lt $TRIES_MAX ] ||', "true ||"),
    ("a damaged count read as too many", "crash", "river-gauge.sh", '*) echo "$2" ;;', '*) echo 0 ;;'),
    ("the count beyond the gauge's first answer", "later_crash", "river-gauge.sh", "\tif gauge_within 10; then\n", "\tif gauge_within 10; then forget\n"),
    ("the look at the gauge after 2 minutes", "settled", "river-gauge.sh", 'follow_volt" ] && gauge; then settle', 'follow_volt" ]; then settle'),
    ("the count of starts beyond the 2 minutes", "crash_after_settling", "river-gauge.sh", ' && more "$ENDS" "$ends"', ""),
    ("the limit of the starts", "crash_after_settling", "river-gauge.sh", '[ "$ends" -lt $ENDS_MAX ] ||', "true ||"),
    ("the second count over the 2 minutes", "crash_after_settling", "river-gauge.sh", "gauge; then settle;", "gauge; then forget;"),
    ("the counts kept with the kernel's own driver", "crash", "river-gauge.sh", '[ ! -e "$MODULE/parameters/follow_volt" ] || forget', "forget"),
    ("the orderly shutdown", "settled", "river-gauge.sh", 'follow_volt" ] || forget\n', 'follow_volt" ] || true\n'),
    ("no load without a note", "no_note", "river-gauge.sh", "the new gauge driver is not tried\"; return 1;", "the new gauge driver is not tried\";"),
    ("both settings", "good", "river-gauge.sh", 'qcom_qg.ko" follow_current=1 follow_volt=1', 'qcom_qg.ko"'),
    ("the fallback", "refused", "river-gauge.sh", 'timeout 20 modprobe qcom_qg follow_current=1 ||', "true ||"),
    ("the 10 s for the gauge", "silent", "river-gauge.sh", "\tif gauge_within 10; then\n", "\tif true; then\n"),
    ("taking the silent driver out", "silent", "river-gauge.sh", "if timeout 20 rmmod qcom_qg;", "if true;"),
    ("the checksum", "wrong_file", "river-gauge.sh", "sha256sum -c qcom_qg.ko.sha256", "true"),
    ("the kernel's name", "other_kernel", "river-gauge.sh", '= "$KERNEL" ]', '!= "" ]'),
    ("leaving a loaded driver alone", "already", "river-gauge.sh", 'if [ -d "$MODULE" ]; then', "if false; then"),
    ("the failure without a gauge", "none", "river-gauge.sh", "result none\nexit 1", "result none\nexit 0"),
    ("the limit of the wait for the ADC", "no_adc", "river-gauge.sh", 'say "no ADC after 30 s, going on"; break;', "return 1;"),
    ("the blacklist file last", "install_refuses", "river-gauge-setup.sh", '|| die "the service could not be enabled; the blacklist file was not written"', ""),
    ("the kernel's name at the installation", "install_refuses", "river-gauge-setup.sh", '|| die "only on $KERNEL"', "|| true"),
    ("the kernel's own driver as the way back", "install_refuses", "river-gauge-setup.sh", '|| die "the kernel\'s own gauge driver is missing"', "|| true"),
    ("the checksum at the installation", "install_refuses", "river-gauge-setup.sh", '|| die "qcom_qg.ko is not the tested file"', "|| true"),
    ("the blacklist file first at the undo", "undo_order", "river-gauge-setup.sh", '\trm -f "$CONF"\n\t[ ! -e "$CONF" ] || die "could not remove $CONF; nothing else was removed"\n', ""),
    ("the order before the guard's timer", "service", "river-gauge.service", " river-lowbatt.timer", ""),
    ("an order without a cycle", "service", "river-gauge.service", "After=local-fs.target", "After=basic.target local-fs.target"),
    ("the last net of the service", "service", "river-gauge.service", "ExecStopPost=", "#ExecStopPost="),
]


def attempt(name, kit, base, shell):
    def phone(**more):
        return Phone(base, kit, shell, **more)
    phone.kit, phone.base = kit, base
    try:
        TESTS[name](phone)
    except AssertionError as e:
        return str(e) or repr(e)
    return None


def main():
    if not (KIT / "qcom_qg.ko").is_file():
        print("SKIP: no build/riverX18-gauge/qcom_qg.ko")
        return 77
    failed = 0
    with tempfile.TemporaryDirectory() as base, ThreadPoolExecutor(8) as pool:
        def kit(name, file=None, old=None, new=None):
            d = Path(base) / name
            shutil.copytree(PHONE, d)
            for f in ("qcom_qg.ko", "qcom_qg.ko.sha256"):
                shutil.copy(KIT / f, d)
            if file:
                text = (d / file).read_text()
                assert text.count(old) == 1, (file, old)
                (d / file).write_text(text.replace(old, new))
            return d
        whole = kit("whole")
        jobs = [(name, shell) for name in TESTS for shell in SHELLS]
        broken = set()
        for (name, shell), why in zip(jobs, pool.map(lambda j: attempt(j[0], whole, base, j[1]), jobs)):
            print(f"{'FAIL' if why else 'PASS'}: {shell[0]}: {TESTS[name].__doc__}" + (f": {why}" if why else ""))
            failed += bool(why)
            broken |= {name} if why else set()
        for n, (what, test, *change) in enumerate(OUT):
            why = attempt(test, kit(f"out{n}", *change), base, SHELLS[0])
            good = why and test not in broken
            print(f"{'PASS' if good else 'FAIL'}: noticed by {test} when taken out: {what}" + (f" ({why[:200]})" if "-v" in sys.argv and why else ""))
            failed += not good
    print(f"{len(jobs) + len(OUT) - failed} passed, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
